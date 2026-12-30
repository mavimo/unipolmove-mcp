"""Interactive CLI onboarding wizard for UnipolMove MCP."""

from __future__ import annotations

import getpass
import json
import sys

from unipolmove_mcp.client import UnipolMoveClient
from unipolmove_mcp.config import (
    CONFIG_FILE,
    clear_credentials,
    get_setup_status,
    load_credentials,
    save_credentials,
)


def run_setup_wizard() -> int:
    """Interactively prompt the user for UnipolMove credentials and save them."""
    print("UnipolMove MCP - Setup Wizard")
    print("=" * 40)
    print(f"Non-secret config will be saved to: {CONFIG_FILE}")
    print("Your password will be stored in your OS keyring when available")
    print("(otherwise in the config file with 0600 permissions).\n")

    existing = load_credentials()
    default_user = existing.username if existing else ""
    default_contract = existing.contract_id if existing else ""
    default_name = existing.intestatario if existing else ""

    prompt_user = f"UnipolMove Email [{default_user}]: " if default_user else "UnipolMove Email: "
    username = input(prompt_user).strip() or default_user
    if not username:
        print("Error: username/email is required.", file=sys.stderr)
        return 1

    password_prompt = (
        "UnipolMove Password (hidden, leave empty to keep existing): "
        if (existing and existing.password)
        else "UnipolMove Password (hidden): "
    )
    password = getpass.getpass(password_prompt)
    if not password and existing and existing.password:
        password = existing.password
    if not password:
        print("Error: password is required.", file=sys.stderr)
        return 1

    prompt_contract = (
        f"Contract ID (e.g. P000000000) [{default_contract}]: "
        if default_contract
        else "Contract ID (e.g. P000000000): "
    )
    contract_id = input(prompt_contract).strip() or default_contract
    if not contract_id:
        print("Error: contract ID is required.", file=sys.stderr)
        return 1

    prompt_name = (
        f"Report recipient name / intestatario (optional) [{default_name}]: "
        if default_name
        else "Report recipient name / intestatario (optional): "
    )
    intestatario = input(prompt_name).strip() or default_name

    verify_input = input("\nTest login now? [Y/n]: ").strip().lower()
    if verify_input not in ("n", "no"):
        print("Testing login against UnipolMove...")
        client = UnipolMoveClient(contract_id=contract_id, username=username, password=password)
        try:
            ok = client.login()
            if ok:
                print("Login successful!")
            else:
                print("Warning: login did not return expected session cookies.")
                cont = input("Save credentials anyway? [y/N]: ").strip().lower()
                if cont not in ("y", "yes"):
                    print("Aborted without saving.")
                    return 1
        except Exception as exc:
            print(f"Warning: login failed ({exc})")
            cont = input("Save credentials anyway? [y/N]: ").strip().lower()
            if cont not in ("y", "yes"):
                print("Aborted without saving.")
                return 1

    result = save_credentials(
        username=username,
        password=password,
        contract_id=contract_id,
        intestatario=intestatario,
    )
    print("\nConfiguration saved!")
    print(f"  Config file:      {result['config_path']}")
    print(f"  Password storage: {result['password_storage']}")
    print(f"  Username:         {result['username']}")
    print(f"  Contract ID:      {result['contract_id']}")
    if result["intestatario"]:
        print(f"  Intestatario:     {result['intestatario']}")
    print("\nYou can now ask Antigravity about your UnipolMove spending!")
    return 0


def run_status_command() -> int:
    """Print non-sensitive setup status as JSON."""
    status = get_setup_status()
    print(json.dumps(status, indent=2))
    return 0 if status["configured"] else 1


def run_logout_command() -> int:
    """Remove saved credentials."""
    result = clear_credentials()
    print(json.dumps(result, indent=2))
    return 0
