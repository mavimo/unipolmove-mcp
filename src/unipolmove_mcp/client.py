"""UnipolMove API client based on nanomad/unipolmove-python."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import requests

DEFAULT_TIMEOUT = 20


class UnipolMoveError(Exception):
    """Base exception for UnipolMove API errors."""


class UnipolMoveAuthError(UnipolMoveError):
    """Raised when authentication fails or credentials are missing."""


class UnipolMoveClient:
    """Client for the UnipolMove web API.

    Lazy-loads public IBM API Gateway client headers from UnipolMove's
    environment.json and handles session-cookie login plus automatic
    re-authentication when a session expires.
    """

    BASE_URL = "https://www.unipolmove.it"
    ENV_ENDPOINT = "/app/config/environment.json"
    MOVEMENTS_ENDPOINT = (
        "/api/ut/prv/unipolmove/portale-tlpd/servizi-mobilita/v6"
        "/contratti/{contract_id}/movimenti"
    )
    PDF_ENDPOINT = (
        "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1"
        "/contratti/{contract_id}/movimenti/stampa"
    )
    EXPORT_XLS_ENDPOINT = (
        "/api/us/prv/tpd/telepedaggio-us/post-vendita/v1"
        "/contratti/{contract_id}/movimenti/esporta"
    )
    LOGIN_ENDPOINT = "/login"

    def __init__(
        self,
        contract_id: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        mrh_session: Optional[str] = None,
        last_mrh_session: Optional[str] = None,
        session_id: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self.contract_id = contract_id
        self.username = username
        self.password = password
        self.mrh_session = mrh_session
        self.last_mrh_session = last_mrh_session
        self.session_id = session_id or str(uuid.uuid4())
        self.timeout = timeout
        self._http = requests.Session()
        self._env_config: Optional[Dict[str, Any]] = None

    def _ensure_env_config(self) -> Dict[str, Any]:
        """Lazy-load IBM API Gateway client headers from environment.json."""
        if self._env_config is None:
            resp = self._http.get(
                self.BASE_URL + self.ENV_ENDPOINT,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            self._env_config = resp.json()
        return self._env_config

    def _movements_credentials(self) -> tuple[str, str]:
        cfg = self._ensure_env_config()["apiConnect"]["headers_ut_prv_mobility_service"]
        return cfg["x-ibm-client-id"], cfg["x-ibm-client-secret"]

    def _pdf_credentials(self) -> tuple[str, str]:
        cfg = self._ensure_env_config()["apiConnect"]["headers_us"]
        return cfg["x-ibm-client-id"], cfg["x-ibm-client-secret"]

    def _get_headers(
        self,
        client_id: str,
        client_secret: str,
        referer: Optional[str] = None,
    ) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Accept-Language": "it-IT,it;q=0.8,en-US;q=0.5,en;q=0.3",
            "X-UNIPOL-REQUESTID": str(uuid.uuid4()),
            "X-UNIPOL-SEQUENCEID": "0",
            "X-UNIPOL-SESSIONID": self.session_id,
            "x-ibm-client-id": client_id,
            "x-ibm-client-secret": client_secret,
            "X-UNIPOL-CANALE": "WEB",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        }
        if referer:
            headers["Referer"] = referer
        return headers

    def _get_cookies(self) -> Dict[str, str]:
        cookies: Dict[str, str] = {"isLogged": "true"}
        if self.mrh_session:
            cookies["MRHSession"] = self.mrh_session
        if self.last_mrh_session:
            cookies["LastMRH_Session"] = self.last_mrh_session
        return cookies

    def login(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Authenticate with UnipolMove and store session cookies in memory."""
        user = username if username is not None else self.username
        pwd = password if password is not None else self.password
        if not user or not pwd:
            raise UnipolMoveAuthError("Username and password are required to log in.")

        login_url = f"{self.BASE_URL}{self.LOGIN_ENDPOINT}"
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "it-IT,it;q=0.8,en-US;q=0.5,en;q=0.3",
            "X-UNIPOL-REQUESTID": str(uuid.uuid4()),
            "X-UNIPOL-SEQUENCEID": "0",
            "X-UNIPOL-SESSIONID": self.session_id,
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.unipolmove.it/app/login",
        }
        response = self._http.post(
            login_url,
            headers=headers,
            data={"username": user, "password": pwd},
            timeout=self.timeout,
        )
        response.raise_for_status()

        # Check both response cookies and session cookie jar (handles redirects).
        mrh = response.cookies.get("MRHSession") or self._http.cookies.get("MRHSession")
        last_mrh = response.cookies.get("LastMRH_Session") or self._http.cookies.get(
            "LastMRH_Session"
        )
        if mrh and last_mrh:
            self.mrh_session = mrh
            self.last_mrh_session = last_mrh
            self.username = user
            self.password = pwd
            return True
        return False

    def _ensure_authenticated(self) -> None:
        if not self.mrh_session or not self.last_mrh_session:
            if not self.login():
                raise UnipolMoveAuthError(
                    "UnipolMove login failed: invalid credentials or missing session cookies."
                )

    def fetch_movements(
        self,
        offset: int = 1,
        limit: int = 100,
        interval: str = "ULTIMO_ANNO",
        order_by: str = "date-D",
        payment_status: str = "0,1,3,4",
        _retry_auth: bool = True,
    ) -> Dict[str, Any]:
        """Fetch a single page of toll movements."""
        self._ensure_authenticated()
        client_id, client_secret = self._movements_credentials()
        url = self.BASE_URL + self.MOVEMENTS_ENDPOINT.format(contract_id=self.contract_id)
        params = {
            "offset": offset,
            "limite": limit,
            "intervallo": interval,
            "ordinaPer": order_by,
            "statoPagamento": payment_status,
        }
        response = self._http.get(
            url,
            headers=self._get_headers(
                client_id,
                client_secret,
                "https://www.unipolmove.it/app/post-vendita/homepage/movements",
            ),
            cookies=self._get_cookies(),
            params=params,
            timeout=self.timeout,
        )
        if response.status_code in (401, 403) and _retry_auth and self.username and self.password:
            self.mrh_session = None
            self.last_mrh_session = None
            if self.login():
                return self.fetch_movements(
                    offset=offset,
                    limit=limit,
                    interval=interval,
                    order_by=order_by,
                    payment_status=payment_status,
                    _retry_auth=False,
                )
        response.raise_for_status()
        return response.json()

    def fetch_all_movements_with_meta(
        self,
        batch_size: int = 200,
        interval: str = "ULTIMO_ANNO",
        payment_status: str = "0,1,3,4",
    ) -> Dict[str, Any]:
        """Fetch all toll movements with automatic pagination plus device metadata."""
        all_movements: List[Dict[str, Any]] = []
        dispositivi: List[Dict[str, Any]] = []
        offset = 1

        while True:
            response = self.fetch_movements(
                offset=offset,
                limit=batch_size,
                interval=interval,
                payment_status=payment_status,
            )
            if not dispositivi and response.get("dispositivi"):
                dispositivi = response["dispositivi"]

            movements = response.get("listaMovimenti", [])
            if not movements:
                break

            all_movements.extend(movements)

            pagination = response.get("paginazione") or {}
            total_elements_raw = pagination.get("totaleElementi")
            if total_elements_raw is not None:
                try:
                    if len(all_movements) >= int(total_elements_raw):
                        break
                except (ValueError, TypeError):
                    pass

            if len(movements) < batch_size:
                break
            # UnipolMove API uses 1-based page numbers for `offset`, not item counts.
            offset += 1

        return {
            "dispositivi": dispositivi,
            "listaMovimenti": all_movements,
        }

    def fetch_all_movements(
        self,
        batch_size: int = 200,
        interval: str = "ULTIMO_ANNO",
        payment_status: str = "0,1,3,4",
    ) -> List[Dict[str, Any]]:
        """Fetch all toll movements with automatic pagination."""
        result = self.fetch_all_movements_with_meta(
            batch_size=batch_size,
            interval=interval,
            payment_status=payment_status,
        )
        return result["listaMovimenti"]

    def _post_movements_export(
        self,
        endpoint_template: str,
        movements: List[Dict[str, Any]],
        intestatario: str,
        output_filename: Optional[str] = None,
        _retry_auth: bool = True,
    ) -> bytes:
        """POST selected movements to a UnipolMove export endpoint (PDF or XLS)."""
        self._ensure_authenticated()
        client_id, client_secret = self._pdf_credentials()
        url = self.BASE_URL + endpoint_template.format(contract_id=self.contract_id)

        movements_with_check = []
        for idx, movement in enumerate(movements):
            movement_copy = movement.copy()
            movement_copy["checked"] = True
            movement_copy["id"] = str(idx)
            movements_with_check.append(movement_copy)

        payload = {
            "intestatario": intestatario,
            "listaMovimenti": movements_with_check,
        }
        response = self._http.post(
            url,
            headers=self._get_headers(
                client_id,
                client_secret,
                "https://www.unipolmove.it/app/post-vendita/homepage/movements",
            ),
            cookies=self._get_cookies(),
            json=payload,
            timeout=self.timeout,
        )
        if response.status_code in (401, 403) and _retry_auth and self.username and self.password:
            self.mrh_session = None
            self.last_mrh_session = None
            if self.login():
                return self._post_movements_export(
                    endpoint_template=endpoint_template,
                    movements=movements,
                    intestatario=intestatario,
                    output_filename=output_filename,
                    _retry_auth=False,
                )
        response.raise_for_status()

        if output_filename:
            with open(output_filename, "wb") as f:
                f.write(response.content)

        return response.content

    def generate_pdf_report(
        self,
        movements: List[Dict[str, Any]],
        intestatario: str,
        output_filename: Optional[str] = None,
        _retry_auth: bool = True,
    ) -> bytes:
        """Generate an official UnipolMove PDF expense report for selected movements."""
        return self._post_movements_export(
            endpoint_template=self.PDF_ENDPOINT,
            movements=movements,
            intestatario=intestatario,
            output_filename=output_filename,
            _retry_auth=_retry_auth,
        )

    def export_xls_report(
        self,
        movements: List[Dict[str, Any]],
        intestatario: str,
        output_filename: Optional[str] = None,
        _retry_auth: bool = True,
    ) -> bytes:
        """Export selected UnipolMove movements as an Excel (.xls) file."""
        return self._post_movements_export(
            endpoint_template=self.EXPORT_XLS_ENDPOINT,
            movements=movements,
            intestatario=intestatario,
            output_filename=output_filename,
            _retry_auth=_retry_auth,
        )

    @staticmethod
    def filter_movements_by_date(
        movements: List[Dict[str, Any]],
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        """Filter movements by inclusive date range."""
        if start_date is None and end_date is None:
            return list(movements)

        filtered: List[Dict[str, Any]] = []
        for movement in movements:
            movement_date = parse_movement_date(movement)
            if movement_date is None:
                continue
            if start_date and movement_date < start_date:
                continue
            if end_date and movement_date > end_date:
                continue
            filtered.append(movement)
        return filtered


def parse_movement_date(movement: Dict[str, Any]) -> Optional[date]:
    """Extract a date object from a movement dict."""
    date_str = movement.get("dataIngresso") or movement.get("dataUscita") or ""
    if not isinstance(date_str, str) or not date_str.strip():
        return None
    raw = date_str.strip()
    try:
        if "T" in raw:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        if len(raw) >= 10:
            if "-" in raw[:10]:
                return datetime.strptime(raw[:10], "%Y-%m-%d").date()
            if "/" in raw[:10]:
                return datetime.strptime(raw[:10], "%d/%m/%Y").date()
    except ValueError:
        return None
    return None
