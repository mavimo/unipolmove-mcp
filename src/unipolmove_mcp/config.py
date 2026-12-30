"""Configuration and credential management for UnipolMove MCP."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

APP_NAME = "unipolmove-mcp"
KEYRING_SERVICE = "unipolmove-mcp"
CONFIG_DIR = Path.home() / ".config" / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class UnipolMoveCredentials:
    """Resolved credentials for UnipolMove."""

    username: str
    password: str
    contract_id: str
    intestatario: str = ""
    source: str = "config_file"

    def is_complete(self) -> bool:
        return bool(self.username and self.password and self.contract_id)


def _get_keyring():
    """Return keyring module if available and usable, otherwise None."""
    try:
        import keyring

        backend = keyring.get_keyring()
        if backend is None or "fail" in type(backend).__name__.lower():
            return None
        return keyring
    except Exception:
        return None


def read_config_file(config_path: Optional[Path] = None) -> dict:
    """Read raw config JSON file if present."""
    path = config_path or CONFIG_FILE
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def write_config_file(data: dict, config_path: Optional[Path] = None) -> Path:
    """Write config JSON file with restrictive 0600 permissions."""
    path = config_path or CONFIG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def load_credentials(config_path: Optional[Path] = None) -> Optional[UnipolMoveCredentials]:
    """Load credentials with priority: env vars -> config file (+ keyring password)."""
    env_username = os.getenv("UNIPOL_USERNAME", "").strip()
    env_password = os.getenv("UNIPOL_PASSWORD", "")
    env_contract_id = os.getenv("UNIPOL_CONTRACT_ID", "").strip()
    env_intestatario = os.getenv("UNIPOL_INTESTATARIO", "").strip()

    data = read_config_file(config_path)

    username = env_username or str(data.get("username", "")).strip()
    contract_id = env_contract_id or str(data.get("contract_id", "")).strip()
    intestatario = env_intestatario or str(data.get("intestatario", "")).strip()

    source_parts = []
    if env_username or env_contract_id:
        source_parts.append("env")
    elif data:
        source_parts.append("config_file")

    password = env_password
    if password:
        if "env" not in source_parts:
            source_parts.append("env")
    elif username:
        kr = _get_keyring()
        if kr is not None:
            try:
                kr_password = kr.get_password(KEYRING_SERVICE, username)
                if kr_password:
                    password = kr_password
                    source_parts.append("keyring")
            except Exception:
                pass
        if not password and data.get("password"):
            password = str(data["password"])
            if "config_file" not in source_parts:
                source_parts.append("config_file")

    if not username and not contract_id and not password:
        return None

    return UnipolMoveCredentials(
        username=username,
        password=password,
        contract_id=contract_id,
        intestatario=intestatario,
        source="+".join(source_parts) or "unknown",
    )


def save_credentials(
    username: str,
    password: str,
    contract_id: str,
    intestatario: str = "",
    use_keyring: bool = True,
    config_path: Optional[Path] = None,
) -> dict:
    """Persist credentials securely (keyring for password when available, 0600 file otherwise)."""
    username = username.strip()
    contract_id = contract_id.strip()
    intestatario = intestatario.strip()

    data = {
        "username": username,
        "contract_id": contract_id,
        "intestatario": intestatario,
    }

    password_storage = "config_file"
    if use_keyring:
        kr = _get_keyring()
        if kr is not None:
            try:
                kr.set_password(KEYRING_SERVICE, username, password)
                password_storage = "keyring"
            except Exception:
                password_storage = "config_file"

    if password_storage == "config_file":
        data["password"] = password

    saved_path = write_config_file(data, config_path)
    return {
        "config_path": str(saved_path),
        "password_storage": password_storage,
        "username": username,
        "contract_id": contract_id,
        "intestatario": intestatario,
    }


def clear_credentials(config_path: Optional[Path] = None) -> dict:
    """Delete saved config file and keyring entry if present."""
    path = config_path or CONFIG_FILE
    data = read_config_file(path)
    username = str(data.get("username", "")).strip()

    removed_file = False
    if path.exists():
        path.unlink()
        removed_file = True

    removed_keyring = False
    if username:
        kr = _get_keyring()
        if kr is not None:
            try:
                kr.delete_password(KEYRING_SERVICE, username)
                removed_keyring = True
            except Exception:
                pass

    return {
        "removed_config_file": removed_file,
        "removed_keyring_entry": removed_keyring,
        "config_path": str(path),
    }


def get_setup_status(config_path: Optional[Path] = None) -> dict:
    """Return non-sensitive onboarding status."""
    path = config_path or CONFIG_FILE
    creds = load_credentials(path)
    if creds is None:
        return {
            "configured": False,
            "missing": ["username", "password", "contract_id"],
            "source": None,
            "config_path": str(path),
            "username": None,
            "contract_id": None,
            "intestatario": None,
        }

    missing = []
    if not creds.username:
        missing.append("username")
    if not creds.password:
        missing.append("password")
    if not creds.contract_id:
        missing.append("contract_id")

    return {
        "configured": len(missing) == 0,
        "missing": missing,
        "source": creds.source,
        "config_path": str(path),
        "username": creds.username or None,
        "contract_id": creds.contract_id or None,
        "intestatario": creds.intestatario or None,
    }
