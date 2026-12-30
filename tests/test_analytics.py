"""Unit tests for spending analytics helpers."""

from datetime import date

from unipolmove_mcp.analytics import (
    compute_monthly_comparison,
    compute_spending_summary,
    normalize_movement,
    parse_amount,
)


def test_parse_amount_variants():
    assert parse_amount({"importoAddebitato": 12.5}) == 12.5
    assert parse_amount({"saldo": "3,40"}) == 3.4
    assert parse_amount({"importo": "1.234,56 €"}) == 1234.56
    assert parse_amount({}) == 0.0


def test_normalize_movement():
    raw = {
        "dataIngresso": "2026-01-15T08:30:00Z",
        "dataUscita": "2026-01-15T09:10:00Z",
        "inizioTratta": "MILANO",
        "fineTratta": "BOLOGNA",
        "importoAddebitato": "14,20",
        "statoPagamento": 1,
        "targa": "AB123CD",
    }
    norm = normalize_movement(raw)
    assert norm["date"] == "2026-01-15"
    assert norm["route"] == "MILANO -> BOLOGNA"
    assert norm["amount_eur"] == 14.2
    assert norm["payment_status"] == "ADDEBITATO"


def test_spending_summary_and_monthly_comparison():
    movements = [
        {
            "dataIngresso": "2026-01-10T10:00:00Z",
            "inizioTratta": "A",
            "fineTratta": "B",
            "saldo": 10.0,
            "statoPagamento": 1,
        },
        {
            "dataIngresso": "2026-01-20T10:00:00Z",
            "inizioTratta": "A",
            "fineTratta": "B",
            "saldo": 10.0,
            "statoPagamento": 1,
        },
        {
            "dataIngresso": "2026-02-05T10:00:00Z",
            "inizioTratta": "C",
            "fineTratta": "D",
            "saldo": 30.0,
            "statoPagamento": 0,
        },
    ]
    summary = compute_spending_summary(
        movements,
        dispositivi=[{"id": "1"}],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 28),
    )
    assert summary["total_eur"] == 50.0
    assert summary["movement_count"] == 3
    assert summary["average_eur"] == 16.67
    assert summary["devices_count"] == 1
    assert summary["top_routes"][0] == {"route": "C -> D", "total_eur": 30.0, "count": 1}
    assert summary["by_payment_status"]["ADDEBITATO"] == {"total_eur": 20.0, "count": 2}
    assert summary["by_payment_status"]["DA_ADDEBITARE"] == {"total_eur": 30.0, "count": 1}

    comparison = compute_monthly_comparison(movements)
    assert len(comparison) == 2
    assert comparison[0]["month"] == "2026-01"
    assert comparison[0]["delta_vs_prev_eur"] is None
    assert comparison[1]["month"] == "2026-02"
    assert comparison[1]["delta_vs_prev_eur"] == 10.0
    assert comparison[1]["delta_vs_prev_pct"] == 50.0
