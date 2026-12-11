"""Synthetic Kathmandu month-end stock balances and independent Finance controls."""

from datetime import date, timedelta
from decimal import Decimal

from fyralis.connectors.operations.local_formats import CSV, write_table


def rows(
    month: str = "2026-11-01",
    *,
    a_value: str = "1150",
    include_a: bool = True,
    include_a_control: bool = True,
) -> list[dict[str, str]]:
    closing_month = date.fromisoformat(month)
    result = []
    for sku, value, recent_days in (("A", a_value, 130), ("B", "1070", 5), ("C", "1050", 10)):
        shared = {"plant_id": "P1", "sku": sku, "month": month, "carrying_value_npr": value}
        if sku != "A" or include_a:
            result.append(
                {
                    "record_type": "stock",
                    **shared,
                    "holding_limit_npr": "",
                    "last_outbound_on": (closing_month - timedelta(days=recent_days)).isoformat(),
                }
            )
        if sku != "A" or include_a_control:
            result.append(
                {
                    "record_type": "control",
                    **shared,
                    "holding_limit_npr": "1000",
                    "last_outbound_on": "",
                }
            )
    return result


def expected_total(export: list[dict[str, str]]) -> dict[str, str]:
    totals: dict[str, Decimal] = {}
    for entry in export:
        if entry["record_type"] == "stock":
            month = entry["month"]
            totals[month] = totals.get(month, Decimal(0)) + Decimal(entry["carrying_value_npr"])
    return {month: format(value, "f") for month, value in totals.items()}


def csv_export(export: list[dict[str, str]]) -> bytes:
    return write_table(export, CSV)
