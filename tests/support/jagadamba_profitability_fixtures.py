"""Synthetic NPR sale and Finance-control rows for the signed Ask journey."""

from datetime import date
from decimal import Decimal


def sample_rows(
    a_margin: int = 80,
    *,
    month: str = "2026-11",
    prior_margin: int | None = None,
) -> list[dict]:
    periods = [(month, a_margin)]
    if prior_margin is not None:
        current = date.fromisoformat(f"{month}-01")
        previous = (
            current.replace(month=current.month - 1)
            if current.month > 1
            else current.replace(year=current.year - 1, month=12)
        )
        periods.insert(0, (previous.strftime("%Y-%m"), prior_margin))
    rows = []
    for month, a_margin in periods:
        for dealer, margin in (("A", a_margin), ("B", 95), ("C", 120)):
            amounts = {
                "gross_npr": "4000",
                "discount_npr": "100",
                "freight_npr": "300",
                "credit_cost_npr": "200",
                "variable_cost_npr": str(Decimal(3400) - Decimal(margin) * 10),
            }
            dimensions = {"dealer_id": dealer, "product_id": "CEM", "region_id": "EAST"}
            posting = f"{dealer}-{month}"
            rows.extend(
                [
                    {
                        **amounts,
                        **dimensions,
                        "kind": "sale",
                        "date": f"{month}-12",
                        "posting_id": posting,
                        "order_id": f"ORDER-{posting}",
                        "tonnes": "10",
                        "posting_count": "",
                        "target_npr_per_tonne": "",
                    },
                    {
                        **amounts,
                        **dimensions,
                        "kind": "control",
                        "date": f"{month}-01",
                        "posting_id": "",
                        "order_id": "",
                        "tonnes": "10",
                        "posting_count": "1",
                        "target_npr_per_tonne": "100",
                    },
                ]
            )
    return rows
