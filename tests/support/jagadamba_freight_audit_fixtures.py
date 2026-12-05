"""Controlled freight bills and approved shipment costs for Ask rehearsals."""

from datetime import date


def freight_rows(
    month: str,
    ratios: tuple[int, ...] = (115, 108, 104),
    *,
    credit: int = 0,
    approved_first: bool = True,
    source_start: int = 2,
) -> list[dict]:
    """One shipment worth 1,000 NPR of approved cost per carrier/route/month."""
    posting_date = date.fromisoformat(month).replace(day=12).isoformat()
    rows = []
    for index, ratio in enumerate(ratios):
        label = chr(ord("A") + index)
        group = dict(carrier_id=f"C-{label}", route_id="PL1-DEPOT", currency="NPR", month=month)
        ids = dict(shipment_id=f"shipment-{label}-{month}", posted_on=posting_date)
        bill = f"bill-{label}-{month}"
        amount = 10 * ratio
        applied_credit = credit if index == 0 else 0
        rows.extend(
            [
                dict(
                    group, kind="shipment", **ids, amount="1000" if approved_first or index else ""
                ),
                dict(group, kind="bill", **ids, posting_id=bill, amount=str(amount)),
            ]
        )
        if applied_credit:
            rows.append(
                dict(
                    group,
                    kind="credit",
                    **ids,
                    posting_id=f"credit-{label}-{month}",
                    bill_id=bill,
                    amount=str(applied_credit),
                )
            )
        rows.append(
            dict(
                group,
                kind="control",
                amount=str(amount - applied_credit),
                shipment_count="1",
                posting_count="2" if applied_credit else "1",
            )
        )
    return [dict(row, source_row=source_start + index) for index, row in enumerate(rows)]
