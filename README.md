# UnipolMove MCP Server

An MCP (Model Context Protocol) server for [UnipolMove](https://www.unipolmove.it), built on top of the API design from [nanomad/unipolmove-python](https://github.com/nanomad/unipolmove-python).

It provides a clean onboarding flow for your UnipolMove credentials and exposes tools to analyze your toll spending, list movements, compare monthly costs, and generate official PDF expense reports.

## Onboarding (Recommended: `uvx` + Terminal Wizard)

No local Python, `pyenv`, or virtualenv setup is required — install [`uv`](https://docs.astral.sh/uv/getting-started/installation/) once and run the server directly via `uvx`:

```bash
uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp setup
```

*(Once published to PyPI, this simplifies to `uvx unipolmove-mcp setup`.)*

The wizard stores your password securely in your OS keyring (macOS Keychain) so it never enters chat history. It will ask for:
- **UnipolMove email** (username)
- **Password** (hidden input)
- **Contract ID** (e.g., `P000000000`)
- **Report recipient name** (`intestatario`, optional — used for PDF reports)

And it will optionally test your login immediately.

### Useful CLI commands

```bash
# Run interactive setup
uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp setup

# Check setup status (non-sensitive)
uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp status

# Remove saved credentials
uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp logout
```

### Credential priority

1. Environment variables: `UNIPOL_USERNAME`, `UNIPOL_PASSWORD`, `UNIPOL_CONTRACT_ID`, `UNIPOL_INTESTATARIO`
2. OS Keyring (`keyring`, service `unipolmove-mcp`) for password + `~/.config/unipolmove-mcp/config.json` (permissions `0600`) for metadata

## Client Setup & Authentication

Run the onboarding wizard once (see above) and **every MCP client below will automatically reuse the saved credentials** from your OS keyring and `~/.config/unipolmove-mcp/config.json`. You can also override credentials per client using environment variables (`UNIPOL_USERNAME`, `UNIPOL_PASSWORD`, `UNIPOL_CONTRACT_ID`, `UNIPOL_INTESTATARIO`).

### Antigravity

Add to `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "unipolmove": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/mavimo/unipolmove-mcp",
        "unipolmove-mcp"
      ]
    }
  }
}
```

Run `/mcp` in Antigravity CLI to inspect or restart the server.

### Claude Code

Register the server via the CLI (uses your saved keyring/config credentials automatically):

```bash
claude mcp add unipolmove -- uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp
```

Add `--scope user` if you want it available across all projects.

Alternatively, pass credentials via environment variables (note `--transport stdio` between `--env` and the server name):

```bash
claude mcp add \
  --scope user \
  --env UNIPOL_USERNAME=your@email.com \
  --env UNIPOL_PASSWORD=yourpassword \
  --env UNIPOL_CONTRACT_ID=P000000000 \
  --env UNIPOL_INTESTATARIO="NAME SURNAME" \
  --transport stdio \
  unipolmove -- uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp
```

To verify authentication inside Claude Code, run `/mcp` to check the connection and ask:
> Check my UnipolMove setup with `check_setup` (with `verify_login=true`).

*(Or run `uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp setup` in your terminal first so your password is never placed in CLI history or config files.)*

### Codex

Register the server via the Codex CLI:

```bash
codex mcp add unipolmove -- uvx --from git+https://github.com/mavimo/unipolmove-mcp unipolmove-mcp
```

Or add it directly to `~/.codex/config.toml` (global) or `.codex/config.toml` (project):

```toml
[mcp_servers.unipolmove]
command = "uvx"
args = ["--from", "git+https://github.com/mavimo/unipolmove-mcp", "unipolmove-mcp"]
```

If you prefer environment variables instead of the keyring/setup wizard, add an `env` table (or pass `--env KEY=value` flags before `--` in `codex mcp add`):

```toml
[mcp_servers.unipolmove]
command = "uvx"
args = ["--from", "git+https://github.com/mavimo/unipolmove-mcp", "unipolmove-mcp"]

[mcp_servers.unipolmove.env]
UNIPOL_USERNAME = "your@email.com"
UNIPOL_PASSWORD = "yourpassword"
UNIPOL_CONTRACT_ID = "P000000000"
UNIPOL_INTESTATARIO = "NAME SURNAME"
```

Verify the server with `codex mcp list` or `/mcp` inside a Codex session, then confirm authentication by asking Codex to run `check_setup` with `verify_login=true`.

## Available MCP Tools

| Tool | Description |
| --- | --- |
| `check_setup` | Check onboarding status (never returns password) and optionally test login |
| `configure_account` | Save credentials from chat and optionally verify login |
| `clear_credentials` | Remove saved credentials from keyring and config file |
| `get_spending_summary` | Total spend, count, average, monthly breakdown, payment status totals, top routes |
| `list_movements` | Filterable, paginated list of normalized toll movements |
| `compare_monthly_spending` | Month-over-month spend comparison with EUR and % deltas |
| `generate_expense_report_pdf` | Export an official UnipolMove PDF expense report for a date range |
| `export_movements_xls` | Export UnipolMove toll movements as an official Excel (`.xls`) file (fetches up to 200 per page) |

## Development

Run tests:

```bash
.venv/bin/pytest
```

## Disclaimer

Unofficial project, not affiliated with or endorsed by UnipolMove or UnipolSai Assicurazioni S.p.A.
