"""Spending analytics helpers for UnipolMove toll movements."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

from unipolmove_mcp.client import parse_movement_date

PAYMENT_STATUS_LABELS: Dict[str, str] = {
    "0": "DA_ADDEBITARE",
    "1": "ADDEBITATO",
    "3": "IN_ELABORAZIONE_3",
    "4": "STATO_4",
}


def parse_amount(movement: Dict[str, Any]) -> float:
    """Extract EUR amount from a movement dict, supporting EU comma decimals."""
    for key in ("importoAddebitato", "saldo", "importo"):
        value = movement.get(key)
        if value is None or value == "":
            continue
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            cleaned = (
                value.strip()
                .replace("€", "")
                .replace("EUR", "")
                .replace(" ", "")
            )
            if "," in cleaned and "." in cleaned:
                cleaned = cleaned.replace(".", "").replace(",", ".")
            elif "," in cleaned:
                cleaned = cleaned.replace(",", ".")
            try:
                return float(cleaned)
            except ValueError:
                continue
    return 0.0


def format_status(movement: Dict[str, Any]) -> str:
    """Return a human-readable payment status label."""
    stato_saldo = movement.get("statoSaldo")
    if isinstance(stato_saldo, str) and stato_saldo.strip():
        return stato_saldo.strip()
    raw = movement.get("statoPagamento")
    if raw is None:
        return "UNKNOWN"
    key = str(raw).strip()
    return PAYMENT_STATUS_LABELS.get(key, f"STATO_{key}")


def normalize_movement(movement: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize raw UnipolMove movement fields into a stable JSON shape."""
    parsed_date = parse_movement_date(movement)
    entry = str(movement.get("inizioTratta") or "").strip() or None
    exit_point = str(movement.get("fineTratta") or "").strip() or None
    if entry and exit_point:
        route = f"{entry} -> {exit_point}"
    elif exit_point:
        route = exit_point
    elif entry:
        route = entry
    else:
        route = "Unknown route"

    return {
        "date": parsed_date.isoformat() if parsed_date else None,
        "entry_date": movement.get("dataIngresso"),
        "exit_date": movement.get("dataUscita"),
        "entry": entry,
        "exit": exit_point,
        "route": route,
        "amount_eur": round(parse_amount(movement), 2),
        "payment_status": format_status(movement),
        "raw_payment_status": movement.get("statoSaldo") or movement.get("statoPagamento"),
        "license_plate": movement.get("targa"),
        "device_id": (
            movement.get("dispositivo")
            or movement.get("pan")
            or movement.get("idDispositivo")
        ),
        "movement_type": movement.get("tipologia") or movement.get("tipo"),
    }


def compute_spending_summary(
    movements: List[Dict[str, Any]],
    dispositivi: Optional[List[Dict[str, Any]]] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    top_n_routes: int = 10,
) -> Dict[str, Any]:
    """Compute aggregate spending metrics and breakdowns for movements."""
    normalized = [normalize_movement(m) for m in movements]

    total = 0.0
    by_month: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total_eur": 0.0, "count": 0})
    by_status: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total_eur": 0.0, "count": 0})
    by_route: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total_eur": 0.0, "count": 0})
    dates: List[str] = []

    for item in normalized:
        amount = item["amount_eur"]
        total += amount
        if item["date"]:
            dates.append(item["date"])
            month_key = item["date"][:7]
        else:
            month_key = "unknown"

        by_month[month_key]["total_eur"] += amount
        by_month[month_key]["count"] += 1

        status_key = item["payment_status"]
        by_status[status_key]["total_eur"] += amount
        by_status[status_key]["count"] += 1

        route_key = item["route"]
        by_route[route_key]["total_eur"] += amount
        by_route[route_key]["count"] += 1

    monthly_breakdown = [
        {
            "month": month,
            "total_eur": round(vals["total_eur"], 2),
            "count": vals["count"],
            "average_eur": round(vals["total_eur"] / vals["count"], 2) if vals["count"] else 0.0,
        }
        for month, vals in sorted(by_month.items())
    ]

    status_breakdown = {
        status: {
            "total_eur": round(vals["total_eur"], 2),
            "count": vals["count"],
        }
        for status, vals in sorted(by_status.items())
    }

    top_routes = sorted(
        [
            {
                "route": route,
                "total_eur": round(vals["total_eur"], 2),
                "count": vals["count"],
            }
            for route, vals in by_route.items()
        ],
        key=lambda r: (-r["total_eur"], -r["count"]),
    )[:top_n_routes]

    count = len(normalized)
    return {
        "currency": "EUR",
        "period": {
            "requested_start_date": start_date.isoformat() if start_date else None,
            "requested_end_date": end_date.isoformat() if end_date else None,
            "earliest_movement": min(dates) if dates else None,
            "latest_movement": max(dates) if dates else None,
        },
        "total_eur": round(total, 2),
        "movement_count": count,
        "average_eur": round(total / count, 2) if count else 0.0,
        "by_payment_status": status_breakdown,
        "by_month": monthly_breakdown,
        "top_routes": top_routes,
        "devices_count": len(dispositivi or []),
    }


def compute_monthly_comparison(movements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Compute month-over-month spending deltas."""
    summary = compute_spending_summary(movements)
    months = [m for m in summary["by_month"] if m["month"] != "unknown"]

    comparison: List[Dict[str, Any]] = []
    prev_total: Optional[float] = None
    for row in months:
        curr_total = row["total_eur"]
        if prev_total is None:
            delta_eur = None
            delta_pct = None
        else:
            delta_eur = round(curr_total - prev_total, 2)
            delta_pct = round((delta_eur / prev_total) * 100, 1) if prev_total else None
        comparison.append(
            {
                **row,
                "delta_vs_prev_eur": delta_eur,
                "delta_vs_prev_pct": delta_pct,
            }
        )
        prev_total = curr_total
    return comparison
