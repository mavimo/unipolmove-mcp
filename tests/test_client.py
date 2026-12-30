"""Unit tests for UnipolMoveClient pagination and export endpoints."""

from unittest.mock import MagicMock

from unipolmove_mcp.client import UnipolMoveClient


def _make_authenticated_client() -> UnipolMoveClient:
    client = UnipolMoveClient(
        contract_id="P000000000",
        username="user@example.com",
        password="secret",
        mrh_session="mrh",
        last_mrh_session="last_mrh",
    )
    client._env_config = {
        "apiConnect": {
            "headers_ut_prv_mobility_service": {
                "x-ibm-client-id": "mob-id",
                "x-ibm-client-secret": "mob-secret",
            },
            "headers_us": {
                "x-ibm-client-id": "us-id",
                "x-ibm-client-secret": "us-secret",
            },
        }
    }
    return client


def test_fetch_all_movements_uses_page_number_pagination():
    client = _make_authenticated_client()

    page1 = MagicMock()
    page1.status_code = 200
    page1.json.return_value = {
        "dispositivi": ["DEV1"],
        "listaMovimenti": [{"id": f"m{i}"} for i in range(200)],
        "paginazione": {"limite": "200", "offset": "1", "totaleElementi": "225"},
    }
    page1.raise_for_status.return_value = None

    page2 = MagicMock()
    page2.status_code = 200
    page2.json.return_value = {
        "dispositivi": ["DEV1"],
        "listaMovimenti": [{"id": f"m{i}"} for i in range(200, 225)],
        "paginazione": {"limite": "200", "offset": "2", "totaleElementi": "225"},
    }
    page2.raise_for_status.return_value = None

    client._http.get = MagicMock(side_effect=[page1, page2])

    result = client.fetch_all_movements_with_meta(batch_size=200)
    assert len(result["listaMovimenti"]) == 225
    assert result["dispositivi"] == ["DEV1"]

    offsets = [call.kwargs["params"]["offset"] for call in client._http.get.call_args_list]
    limits = [call.kwargs["params"]["limite"] for call in client._http.get.call_args_list]
    assert offsets == [1, 2]
    assert limits == [200, 200]


def test_export_xls_report_posts_to_esporta(tmp_path):
    client = _make_authenticated_client()
    fake_xls = b"\xd0\xcf\x11\xe0FAKE_XLS"

    resp = MagicMock()
    resp.status_code = 200
    resp.content = fake_xls
    resp.raise_for_status.return_value = None
    client._http.post = MagicMock(return_value=resp)

    out_file = tmp_path / "movements.xls"
    data = client.export_xls_report(
        movements=[{"dataIngresso": "2026-12-01", "saldo": "2.5"}],
        intestatario="MARIO ROSSI",
        output_filename=str(out_file),
    )

    assert data == fake_xls
    assert out_file.read_bytes() == fake_xls

    called_url = client._http.post.call_args.args[0]
    called_json = client._http.post.call_args.kwargs["json"]
    assert called_url.endswith("/contratti/P000000000/movimenti/esporta")
    assert called_json["intestatario"] == "MARIO ROSSI"
    assert called_json["listaMovimenti"][0]["checked"] is True
    assert called_json["listaMovimenti"][0]["id"] == "0"
