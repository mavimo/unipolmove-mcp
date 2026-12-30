"""FastMCP stdio server for UnipolMove."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Optional

from mcp.server.fastmcp import FastMCP

from unipolmove_mcp.analytics import (
    compute_monthly_comparison,
    compute_spending_summary,
    normalize_movement,
)
from unipolmove_mcp.client import UnipolMoveClient
from unipolmove_mcp.config import clear_credentials as _clear_credentials
from unipolmove_mcp.config import (
    get_setup_status,
    load_credentials,
    save_credentials,
)

mcp = FastMCP(
    "unipolmove",
    instructions=(
        "UnipolMove MCP server for inspecting toll movements, monthly spending summaries, "
        "route breakdowns, and PDF expense reports. If credentials are not configured yet, "
        "call check_setup first and guide the user through running `unipolmove-mcp setup` "
        "in their terminal (recommended to keep passwords out of chat) or using configure_account."
    ),
)

_cached_client: Optional[UnipolMoveClient] = None
_cached_client_key: Optional[tuple[str, str, str]] = None


def _reset_client_cache() -> None:
    global _cached_client, _cached_client_key
    _cached_client = None
    _cached_client_key = None


def _get_client() -> tuple[Optional[UnipolMoveClient], Optional[Dict[str, Any]]]:
    """Return an authenticated-capable client or a structured onboarding error dict."""
    global _cached_client, _cached_client_key

    creds = load_credentials()
    if creds is None or not creds.is_complete():
        status = get_setup_status()
        return None, {
            "error": "NOT_CONFIGURED",
            "message": (
                "UnipolMove credentials are not configured yet. "
                "Recommended: run `.venv/bin/unipolmove-mcp setup` in your terminal "
                "to enter your username, password, and contract ID securely "
                "(password stays out of chat). "
                "Alternatively, call the `configure_account` tool or set UNIPOL_USERNAME, "
                "UNIPOL_PASSWORD, and UNIPOL_CONTRACT_ID environment variables."
            ),
            "status": status,
        }

    key = (creds.contract_id, creds.username, creds.password)
    if _cached_client is None or _cached_client_key != key:
        _cached_client = UnipolMoveClient(
            contract_id=creds.contract_id,
            username=creds.username,
            password=creds.password,
        )
        _cached_client_key = key

    return _cached_client, None


def _parse_iso_date(value: str) -> Optional[date]:
    if not value or not value.strip():
        return None
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()


@mcp.tool()
def check_setup(verify_login: bool = False) -> Dict[str, Any]:
    """Check whether UnipolMove credentials are configured (never returns the password).

    Args:
        verify_login: If True and credentials are configured, attempt a live login test.
    """
    status = get_setup_status()
    if not status["configured"]:
        status["next_step"] = (
            "Run `.venv/bin/unipolmove-mcp setup` in your terminal (recommended), "
            "or call `configure_account` with username, password, and contract_id."
        )
        return status

    if verify_login:
        client, err = _get_client()
        if err:
            return err
        assert client is not None
        try:
            ok = client.login()
            status["login_verified"] = ok
            if not ok:
                status["login_error"] = "Login returned no session cookies."
        except Exception as exc:
            status["login_verified"] = False
            status["login_error"] = str(exc)

    return status


@mcp.tool()
def configure_account(
    username: str,
    password: str,
    contract_id: str,
    intestatario: str = "",
    verify_login: bool = True,
) -> Dict[str, Any]:
    """Save UnipolMove account credentials for this MCP server.

    Note: For maximum privacy, prefer running `.venv/bin/unipolmove-mcp setup`
    in your terminal so your password is never entered into chat history.

    Args:
        username: Your UnipolMove login email.
        password: Your UnipolMove password.
        contract_id: Your UnipolMove contract ID (e.g., P000000000).
        intestatario: Optional full name used as recipient header in PDF expense reports.
        verify_login: If True (default), test login before saving.
    """
    username = username.strip()
    contract_id = contract_id.strip()
    if not username or not password or not contract_id:
        return {
            "success": False,
            "error": "INVALID_INPUT",
            "message": "username, password, and contract_id are all required.",
        }

    login_verified: Optional[bool] = None
    if verify_login:
        test_client = UnipolMoveClient(
            contract_id=contract_id,
            username=username,
            password=password,
        )
        try:
            login_verified = test_client.login()
            if not login_verified:
                return {
                    "success": False,
                    "error": "LOGIN_FAILED",
                    "message": (
                        "Login did not return expected session cookies. "
                        "Credentials were not saved."
                    ),
                }
        except Exception as exc:
            return {
                "success": False,
                "error": "LOGIN_ERROR",
                "message": f"Login failed: {exc}. Credentials were not saved.",
            }

    saved = save_credentials(
        username=username,
        password=password,
        contract_id=contract_id,
        intestatario=intestatario,
    )
    _reset_client_cache()
    return {
        "success": True,
        "login_verified": login_verified,
        **saved,
    }


@mcp.tool()
def clear_credentials() -> Dict[str, Any]:
    """Remove saved UnipolMove credentials from keyring and local config file."""
    _reset_client_cache()
    return _clear_credentials()


@mcp.tool()
def get_spending_summary(
    interval: str = "ULTIMO_ANNO",
    start_date: str = "",
    end_date: str = "",
    top_n_routes: int = 10,
) -> Dict[str, Any]:
    """Get a spending summary for your UnipolMove toll movements.

    Args:
        interval: UnipolMove API interval (default: "ULTIMO_ANNO").
        start_date: Optional inclusive start date in YYYY-MM-DD format.
        end_date: Optional inclusive end date in YYYY-MM-DD format.
        top_n_routes: Number of top routes to include by total spend (default: 10).
    """
    client, err = _get_client()
    if err:
        return err
    assert client is not None

    try:
        parsed_start = _parse_iso_date(start_date)
        parsed_end = _parse_iso_date(end_date)
    except ValueError:
        return {
            "error": "INVALID_DATE",
            "message": "Dates must be formatted as YYYY-MM-DD.",
        }

    try:
        data = client.fetch_all_movements_with_meta(interval=interval)
    except Exception as exc:
        return {"error": "API_ERROR", "message": str(exc)}

    movements = client.filter_movements_by_date(
        data["listaMovimenti"],
        start_date=parsed_start,
        end_date=parsed_end,
    )
    return compute_spending_summary(
        movements=movements,
        dispositivi=data.get("dispositivi"),
        start_date=parsed_start,
        end_date=parsed_end,
        top_n_routes=max(1, top_n_routes),
    )


@mcp.tool()
def list_movements(
    interval: str = "ULTIMO_ANNO",
    start_date: str = "",
    end_date: str = "",
    limit: int = 50,
    offset: int = 0,
) -> Dict[str, Any]:
    """List normalized UnipolMove toll movements with optional date filtering and pagination.

    Args:
        interval: UnipolMove API interval (default: "ULTIMO_ANNO").
        start_date: Optional inclusive start date in YYYY-MM-DD format.
        end_date: Optional inclusive end date in YYYY-MM-DD format.
        limit: Maximum number of movements to return (default: 50).
        offset: Number of matching movements to skip (default: 0).
    """
    client, err = _get_client()
    if err:
        return err
    assert client is not None

    try:
        parsed_start = _parse_iso_date(start_date)
        parsed_end = _parse_iso_date(end_date)
    except ValueError:
        return {
            "error": "INVALID_DATE",
            "message": "Dates must be formatted as YYYY-MM-DD.",
        }

    try:
        raw_movements = client.fetch_all_movements(interval=interval)
    except Exception as exc:
        return {"error": "API_ERROR", "message": str(exc)}

    filtered = client.filter_movements_by_date(
        raw_movements,
        start_date=parsed_start,
        end_date=parsed_end,
    )
    safe_offset = max(0, offset)
    safe_limit = max(1, min(limit, 500))
    page = filtered[safe_offset : safe_offset + safe_limit]

    return {
        "total_matching": len(filtered),
        "offset": safe_offset,
        "limit": safe_limit,
        "returned": len(page),
        "movements": [normalize_movement(m) for m in page],
    }


@mcp.tool()
def compare_monthly_spending(interval: str = "ULTIMO_ANNO") -> Dict[str, Any]:
    """Compare UnipolMove spending month-over-month with EUR and percentage deltas.

    Args:
        interval: UnipolMove API interval (default: "ULTIMO_ANNO").
    """
    client, err = _get_client()
    if err:
        return err
    assert client is not None

    try:
        raw_movements = client.fetch_all_movements(interval=interval)
    except Exception as exc:
        return {"error": "API_ERROR", "message": str(exc)}

    return {
        "currency": "EUR",
        "months": compute_monthly_comparison(raw_movements),
    }


@mcp.tool()
def generate_expense_report_pdf(
    start_date: str,
    end_date: str,
    output_path: str,
    intestatario: str = "",
    interval: str = "ULTIMO_ANNO",
) -> Dict[str, Any]:
    """Generate an official UnipolMove PDF expense report for a date range.

    Args:
        start_date: Inclusive start date in YYYY-MM-DD format.
        end_date: Inclusive end date in YYYY-MM-DD format.
        output_path: Destination file path for the generated PDF.
        intestatario: Recipient name on the report (falls back to saved config).
        interval: UnipolMove API interval (default: "ULTIMO_ANNO").
    """
    client, err = _get_client()
    if err:
        return err
    assert client is not None

    try:
        parsed_start = _parse_iso_date(start_date)
        parsed_end = _parse_iso_date(end_date)
    except ValueError:
        return {
            "error": "INVALID_DATE",
            "message": "start_date and end_date must be formatted as YYYY-MM-DD.",
        }

    if not parsed_start or not parsed_end:
        return {
            "error": "INVALID_DATE",
            "message": "Both start_date and end_date are required.",
        }

    creds = load_credentials()
    recipient = intestatario.strip() or (creds.intestatario if creds else "")
    if not recipient:
        return {
            "error": "MISSING_INTESTATARIO",
            "message": "Please provide `intestatario` or set it during onboarding.",
        }

    try:
        raw_movements = client.fetch_all_movements(interval=interval)
        filtered = client.filter_movements_by_date(raw_movements, parsed_start, parsed_end)
        if not filtered:
            return {
                "success": False,
                "error": "NO_MOVEMENTS",
                "message": f"No movements found between {start_date} and {end_date}.",
            }
        target = Path(output_path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        pdf_bytes = client.generate_pdf_report(
            movements=filtered,
            intestatario=recipient,
            output_filename=str(target),
        )
        return {
            "success": True,
            "output_path": str(target),
            "size_bytes": len(pdf_bytes),
            "movements_included": len(filtered),
        }
    except Exception as exc:
        return {"error": "PDF_ERROR", "message": str(exc)}


@mcp.tool()
def export_movements_xls(
    start_date: str,
    end_date: str,
    output_path: str,
    intestatario: str = "",
    interval: str = "ULTIMO_ANNO",
    batch_size: int = 200,
) -> Dict[str, Any]:
    """Export UnipolMove toll movements as an official Excel (.xls) file.

    Fetches movements in batches of up to 200 entries (matching the UnipolMove UI)
    and exports the filtered movements via the `/movimenti/esporta` endpoint.

    Args:
        start_date: Inclusive start date in YYYY-MM-DD format.
        end_date: Inclusive end date in YYYY-MM-DD format.
        output_path: Destination file path for the generated .xls file.
        intestatario: Recipient name on the export (falls back to saved config).
        interval: UnipolMove API interval (default: "ULTIMO_ANNO").
        batch_size: Page size for fetching movements, 1 to 200 (default: 200).
    """
    client, err = _get_client()
    if err:
        return err
    assert client is not None

    try:
        parsed_start = _parse_iso_date(start_date)
        parsed_end = _parse_iso_date(end_date)
    except ValueError:
        return {
            "error": "INVALID_DATE",
            "message": "start_date and end_date must be formatted as YYYY-MM-DD.",
        }

    if not parsed_start or not parsed_end:
        return {
            "error": "INVALID_DATE",
            "message": "Both start_date and end_date are required.",
        }

    creds = load_credentials()
    recipient = intestatario.strip() or (creds.intestatario if creds else "")
    if not recipient:
        return {
            "error": "MISSING_INTESTATARIO",
            "message": "Please provide `intestatario` or set it during onboarding.",
        }

    safe_batch_size = max(1, min(batch_size, 200))
    try:
        raw_movements = client.fetch_all_movements(
            batch_size=safe_batch_size,
            interval=interval,
        )
        filtered = client.filter_movements_by_date(raw_movements, parsed_start, parsed_end)
        if not filtered:
            return {
                "success": False,
                "error": "NO_MOVEMENTS",
                "message": f"No movements found between {start_date} and {end_date}.",
            }
        target = Path(output_path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        xls_bytes = client.export_xls_report(
            movements=filtered,
            intestatario=recipient,
            output_filename=str(target),
        )
        return {
            "success": True,
            "output_path": str(target),
            "size_bytes": len(xls_bytes),
            "movements_included": len(filtered),
            "batch_size_used": safe_batch_size,
        }
    except Exception as exc:
        return {"error": "XLS_EXPORT_ERROR", "message": str(exc)}


@mcp.prompt()
def onboarding_guide() -> str:
    """Walk the user through setting up their UnipolMove MCP credentials."""
    return (
        "Check if UnipolMove is already configured by calling `check_setup`. "
        "If it is not configured, explain clearly that the user can either:\n"
        "1. Run `.venv/bin/unipolmove-mcp setup` in their terminal "
        "(recommended so the password stays out of chat), or\n"
        "2. Share their email, password, and contract ID here so I can call `configure_account`.\n"
        "Once configured, run `check_setup(verify_login=true)` "
        "and offer to show their spending summary."
    )


@mcp.prompt()
def spending_review() -> str:
    """Generate a concise review of the user's recent UnipolMove spending."""
    return (
        "Call `get_spending_summary` and `compare_monthly_spending` for the last year. "
        "Summarize total spend, average per trip, monthly trend, pending vs charged payments, "
        "and top routes clearly in a table."
    )


def run_server() -> None:
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")
