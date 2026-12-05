"""Synthetic procurement source rows and independently calculated expected answers."""

SOURCE_AS_OF = "2026-12-25T12:00:00+05:45"
EXPECTED_CONTROL = "420000"


def purchase(
    row_id,
    source_row,
    supplier,
    quantity,
    amount,
    *,
    grade="A",
    unit="t",
    currency="NPR",
    fx=None,
    credit="0",
    shipment=None,
    date="2026-12-05",
):
    return {
        "record_type": "purchase",
        "row_id": row_id,
        "source_row": source_row,
        "posted_at": date + "T08:00:00+05:45",
        "plant_id": "rolling-mill",
        "shipment_id": shipment,
        "supplier_id": supplier,
        "material_id": "billet",
        "grade": grade,
        "quantity": quantity,
        "unit": unit,
        "currency": currency,
        "fx_rate_to_npr": fx,
        "amount": amount,
        "recoverable_credit": credit,
    }


def freight(row_id, source_row, shipment, amount, tonnes, *, currency="NPR", fx=None):
    return {
        "record_type": "freight",
        "row_id": row_id,
        "source_row": source_row,
        "posted_at": "2026-12-07T08:00:00+05:45",
        "plant_id": "rolling-mill",
        "shipment_id": shipment,
        "currency": currency,
        "fx_rate_to_npr": fx,
        "amount": amount,
        "allocation_tonnes": tonnes,
    }


def base_rows():
    return [
        purchase("A-nov", 2, "alpha", "5", "50000", date="2026-11-20"),
        purchase("A-one", 3, "alpha", "10", "100000", credit="10000", shipment="ship-a"),
        purchase("A-two", 4, "alpha", "5000", "60000", unit="kg"),
        purchase("B-one", 5, "beta", "5", "500", currency="USD", fx="130"),
        purchase("B-two", 6, "beta", "10", "120000"),
        purchase("B-grade", 7, "beta", "5", "25000", grade="B"),
        freight("F-a", 8, "ship-a", "10000", "10"),
    ]


EXPORT_ROWS = base_rows()

INCOMPLETE_FREIGHT = base_rows()
INCOMPLETE_FREIGHT[-1]["allocation_tonnes"] = "11"
INCOMPLETE_FX = base_rows()
INCOMPLETE_FX[3]["fx_rate_to_npr"] = ""

SHARED_FREIGHT = [
    purchase("A", 2, "alpha", "2", "20000", shipment="shared"),
    purchase("B", 3, "beta", "3000", "30000", unit="kg", shipment="shared"),
    freight("F", 4, "shared", "100", "5", currency="USD", fx="130"),
]

EXPORTS = {
    "base": {"rows": EXPORT_ROWS, "control_total": EXPECTED_CONTROL},
    "incomplete-freight": {"rows": INCOMPLETE_FREIGHT, "control_total": EXPECTED_CONTROL},
    "incomplete-fx": {"rows": INCOMPLETE_FX, "control_total": None},
    "shared-freight": {"rows": SHARED_FREIGHT, "control_total": "50000"},
}

ASK_CASES = [
    {**case, "as_of": SOURCE_AS_OF}
    for case in [
        {
            "id": "P01",
            "export": "base",
            "question": "What was Alpha's December landed cost for grade A billet?",
            "view": "landed_cost",
            "filters": {"month": "2026-12", "grade": "A", "supplier_id": "alpha"},
            "expected": {
                "rows.0.landed_cost_npr": "160000.00",
                "rows.0.unit_cost_npr_per_t": "10666.67",
                "rows.0.quantity_t": "15",
            },
            "expected_source_rows": [3, 4, 8],
            "disposition": "answer",
        },
        {
            "id": "P02",
            "export": "base",
            "question": "What was Beta's December grade A billet landed cost per tonne after FX?",
            "view": "landed_cost",
            "filters": {"month": "2026-12", "grade": "A", "supplier_id": "beta"},
            "expected": {
                "rows.0.landed_cost_npr": "185000.00",
                "rows.0.unit_cost_npr_per_t": "12333.33",
            },
            "expected_source_rows": [5, 6],
            "disposition": "answer",
        },
        {
            "id": "P03",
            "export": "base",
            "question": "Who had the lower weighted landed cost for December grade A billet?",
            "view": "supplier_comparison",
            "filters": {"month": "2026-12", "grade": "A"},
            "expected": {
                "comparisons.0.suppliers.0.supplier_id": "alpha",
                "comparisons.0.suppliers.0.unit_cost_npr_per_t": "10666.67",
                "comparisons.0.suppliers.1.supplier_id": "beta",
                "comparisons.0.suppliers.1.unit_cost_npr_per_t": "12333.33",
            },
            "expected_source_rows": [3, 4, 5, 6, 8],
            "disposition": "answer",
        },
        {
            "id": "P04",
            "export": "base",
            "question": "Can we compare grade A and B as one December supplier ranking?",
            "view": "supplier_comparison",
            "filters": {"month": "2026-12"},
            "expected": {
                "comparisons.0.grade": "A",
                "comparisons.1.grade": "B",
                "comparisons.1.suppliers.0.supplier_id": "beta",
                "comparisons.1.suppliers.0.unit_cost_npr_per_t": "5000.00",
            },
            "expected_source_rows": [3, 4, 5, 6, 7, 8],
            "disposition": "separate_comparison_groups",
        },
        {
            "id": "P05",
            "export": "base",
            "question": "How did Alpha's weighted price move from November to December?",
            "view": "price_trend",
            "filters": {
                "month": "2026-12",
                "grade": "A",
                "supplier_id": "alpha",
                "price_threshold_pct": "6",
            },
            "expected": {
                "trends.0.prior_month": "2026-11",
                "trends.0.price_change_pct": "6.67",
                "findings.0.category": "price_increase",
                "findings.0.unit": "%",
            },
            "expected_source_rows": [2, 3, 4, 8],
            "disposition": "answer",
        },
        {
            "id": "P06",
            "export": "base",
            "question": "How did purchased quantity move against the monthly volume threshold?",
            "view": "volume_trend",
            "filters": {
                "month": "2026-12",
                "grade": "A",
                "supplier_id": "alpha",
                "volume_threshold_pct": "150",
            },
            "expected": {
                "trends.0.volume_change_pct": "200.00",
                "findings.0.category": "volume_increase",
                "findings.0.amount": "200.00",
            },
            "expected_source_rows": [2, 3, 4, 8],
            "disposition": "answer",
        },
        {
            "id": "P07",
            "export": "incomplete-freight",
            "question": "What is Alpha's landed cost when shipment tonnes don't reconcile?",
            "view": "landed_cost",
            "filters": {"month": "2026-12", "grade": "A", "supplier_id": "alpha"},
            "expected": {
                "coverage.status": "partial",
                "rows.0.landed_cost_npr": None,
                "rows.0.quantity_t": "15",
                "findings.0.category": "unallocatable_freight",
            },
            "expected_source_rows": [3, 8],
            "disposition": "limited_coverage",
        },
        {
            "id": "P08",
            "export": "incomplete-fx",
            "question": "What December cost can we confirm for Beta without the USD exchange rate?",
            "view": "landed_cost",
            "filters": {"month": "2026-12", "grade": "A", "supplier_id": "beta"},
            "expected": {
                "coverage.status": "partial",
                "rows.0.unit_cost_npr_per_t": None,
                "rows.0.quantity_t": "15",
                "findings.0.category": "missing_fx",
            },
            "expected_source_rows": [5, 6],
            "disposition": "limited_coverage",
        },
        {
            "id": "P09",
            "export": "base",
            "question": "How much grade A billet did Alpha purchase in October?",
            "view": "landed_cost",
            "filters": {"month": "2026-10", "grade": "A", "supplier_id": "alpha"},
            "expected": {"coverage.status": "unavailable", "rows": []},
            "expected_source_rows": [],
            "disposition": "no_authoritative_rows",
        },
        {
            "id": "P10",
            "export": "shared-freight",
            "question": "How much landed cost does Alpha bear on a shared shipment billed in USD?",
            "view": "landed_cost",
            "filters": {"month": "2026-12", "grade": "A", "supplier_id": "alpha"},
            "expected": {
                "rows.0.quantity_t": "2",
                "rows.0.landed_cost_npr": "25200.00",
                "rows.0.unit_cost_npr_per_t": "12600.00",
            },
            "expected_source_rows": [2, 3, 4],
            "disposition": "answer",
        },
    ]
]
