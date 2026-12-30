"""CLI entrypoint for UnipolMove MCP."""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="unipolmove-mcp",
        description="MCP server and onboarding CLI for UnipolMove.",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("serve", help="Run the MCP server over stdio (default)")
    subparsers.add_parser("setup", help="Run the interactive onboarding wizard")
    subparsers.add_parser("status", help="Show credential configuration status")
    subparsers.add_parser("logout", help="Remove saved credentials")

    args = parser.parse_args(argv)
    command = args.command or "serve"

    if command == "setup":
        from unipolmove_mcp.onboarding import run_setup_wizard

        return run_setup_wizard()
    if command == "status":
        from unipolmove_mcp.onboarding import run_status_command

        return run_status_command()
    if command == "logout":
        from unipolmove_mcp.onboarding import run_logout_command

        return run_logout_command()
    if command == "serve":
        from unipolmove_mcp.server import run_server

        run_server()
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
