"""Small controlled cash snapshots for finance and Ask rehearsals."""

from collections.abc import Iterable
from datetime import date, timedelta

CASH_COLUMNS = (
    "kind",
    "account_id",
    "currency",
    "snapshot_date",
    "record_id",
    "date",
    "amount",
    "expected_count",
    "expected_inflow",
    "expected_outflow",
    "covered_through",
)


def cash_rows(
    snapshot: str,
    minimums: Iterable[tuple[str, int]] = (("A", 80), ("B", 95), ("C", 110)),
    *,
    currency: str = "NPR",
) -> list[dict[str, str]]:
    day = date.fromisoformat(snapshot)
    rows = []
    for account, minimum in minimums:

        def row(kind, amount, *, account_id=account, **fields):
            return {
                **dict.fromkeys(CASH_COLUMNS, ""),
                "kind": kind,
                "amount": str(amount),
                "account_id": account_id,
                "currency": currency,
                "snapshot_date": snapshot,
                **fields,
            }

        outgoing = 140 - minimum
        scheduled = (day + timedelta(days=3)).isoformat()
        rows.extend(
            [
                row("opening", 140),
                row("reserve", 100),
                row("collection", 25, record_id=f"{account}-receipt", date=scheduled),
                row(
                    "supplier_payment",
                    outgoing - 7,
                    record_id=f"{account}-supplier",
                    date=scheduled,
                ),
                row("payroll", 4, record_id=f"{account}-payroll", date=scheduled),
                row("debt_service", 3, record_id=f"{account}-debt", date=scheduled),
                row(
                    "control",
                    140,
                    expected_count="4",
                    expected_inflow="25",
                    expected_outflow=str(outgoing),
                    covered_through=(day + timedelta(days=30)).isoformat(),
                ),
            ]
        )
    return rows
