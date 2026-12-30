"""Unit tests for config and credential storage."""

from unipolmove_mcp.config import (
    clear_credentials,
    get_setup_status,
    load_credentials,
    save_credentials,
)


def test_save_load_clear_credentials_file(tmp_path, monkeypatch):
    monkeypatch.delenv("UNIPOL_USERNAME", raising=False)
    monkeypatch.delenv("UNIPOL_PASSWORD", raising=False)
    monkeypatch.delenv("UNIPOL_CONTRACT_ID", raising=False)
    monkeypatch.delenv("UNIPOL_INTESTATARIO", raising=False)

    cfg = tmp_path / "config.json"
    assert get_setup_status(cfg)["configured"] is False

    save_credentials(
        username="user@example.com",
        password="secret",
        contract_id="P123456789",
        intestatario="MARIO ROSSI",
        use_keyring=False,
        config_path=cfg,
    )

    creds = load_credentials(cfg)
    assert creds is not None
    assert creds.is_complete() is True
    assert creds.username == "user@example.com"
    assert creds.password == "secret"
    assert creds.contract_id == "P123456789"
    assert creds.intestatario == "MARIO ROSSI"

    status = get_setup_status(cfg)
    assert status["configured"] is True
    assert "password" not in status

    clear_credentials(cfg)
    assert not cfg.exists()
    assert load_credentials(cfg) is None


def test_env_overrides_config(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    save_credentials(
        username="file@example.com",
        password="file-password",
        contract_id="P000",
        use_keyring=False,
        config_path=cfg,
    )

    monkeypatch.setenv("UNIPOL_USERNAME", "env@example.com")
    monkeypatch.setenv("UNIPOL_PASSWORD", "env-password")
    monkeypatch.setenv("UNIPOL_CONTRACT_ID", "P999")

    creds = load_credentials(cfg)
    assert creds is not None
    assert creds.username == "env@example.com"
    assert creds.password == "env-password"
    assert creds.contract_id == "P999"
    assert "env" in creds.source
