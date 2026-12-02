"""Independently calculated Finance cases for the synthetic receivables export."""

from datetime import datetime

FIELDS = (
    "kind",
    "date",
    "dealer_id",
    "currency",
    "amount",
    "invoice_id",
    "invoice_date",
    "due_date",
    "allocation_id",
)
SNAPSHOT_CUTOFF = "2026-11-30T17:00:00+05:45"
TREND_CUTOFF = "2026-12-02T12:00:00+05:45"


def row(kind, date, dealer, currency, amount, *, invoice="", issued="", due="", allocation=""):
    return dict(
        zip(
            FIELDS,
            (kind, date, dealer, currency, amount, invoice, issued, due, allocation),
            strict=True,
        )
    )


def _balance(id, due, amount, *, dealer="D1", currency="NPR"):
    return row(
        "balance",
        "2026-11-30",
        dealer,
        currency,
        amount,
        invoice=id,
        issued="2026-08-01",
        due=due,
    )


EXPORT_ROWS = [
    _balance("N-01", "2026-11-30", "1000"),  # Row 2. Due today is current.
    _balance("N-02", "2026-10-31", "1200"),  # Row 3. Exactly 30 days overdue.
    _balance("N-03", "2026-10-30", "900"),  # Row 4. Exactly 31.
    _balance("N-04", "2026-10-01", "600"),  # Row 5. Exactly 60.
    _balance("N-05", "2026-09-30", "500"),  # Row 6. Exactly 61.
    _balance("N-06", "2026-09-01", "400"),  # Row 7. Exactly 90.
    _balance("N-07", "2026-08-31", "300"),  # Row 8. Exactly 91.
    row("control", "2026-11-30", "D1", "NPR", "4900"),  # Row 9.
    row("limit", "2026-11-01", "D1", "NPR", "4500"),  # Row 10.
    row("limit", "2026-12-01", "D1", "NPR", "5000"),  # Row 11. Later limit.
    row("allocation", "2026-10-14", "D1", "NPR", "3000", invoice="N-02", allocation="O-1"),
    row("allocation", "2026-11-10", "D1", "NPR", "500", invoice="N-02", allocation="N-1"),
    row("allocation", "2026-11-15", "D1", "NPR", "3500", invoice="N-01", allocation="N-2"),
    row("collection_control", "2026-10-31", "D1", "NPR", "3000"),  # Row 15.
    row("collection_control", "2026-11-30", "D1", "NPR", "4000"),  # Row 16.
    _balance("N-08", "2026-12-10", "2500", dealer="D2"),  # Row 17.
    row("control", "2026-11-30", "D2", "NPR", "2500"),
    row("allocation", "2026-11-12", "D2", "NPR", "300", invoice="N-08", allocation="N-3"),
    row("collection_control", "2026-11-30", "D2", "NPR", "300"),
    _balance("U-01", "2026-12-01", "1000", dealer="D3", currency="USD"),  # Row 21.
    row("control", "2026-11-30", "D3", "USD", "1000"),
    row("limit", "2026-11-30", "D3", "USD", "1200"),
]
EXPECTED_CONTROL = {"NPR": "7400", "USD": "1000"}


def case(id, question, filters, path, expected, source_rows, *, as_of=SNAPSHOT_CUTOFF):
    return {
        "id": id,
        "question": question,
        "filters": filters,
        "as_of": as_of,
        "path": path,
        "expected": expected,
        "source_rows": source_rows,
    }


# Each expected value is independently derived from the source rows above.
BENCHMARK_CASES = (
    case(
        "R01",
        "What is the total outstanding NPR balance?",
        {"currency": "NPR"},
        ("metrics", "outstanding_by_currency", "NPR"),
        "7400",
        [9, 18],
    ),
    case(
        "R02",
        "How much of dealer D1's NPR receivable is current?",
        {"dealer_id": "D1"},
        ("accounts", 0, "aging", "current"),
        "1000",
        [2, 9],
    ),
    case(
        "R03",
        "What is dealer D1's balance one to 30 days overdue?",
        {"dealer_id": "D1"},
        ("accounts", 0, "aging", "days_1_30"),
        "1200",
        [3, 9],
    ),
    case(
        "R04",
        "What is dealer D1's balance 31 to 60 days overdue?",
        {"dealer_id": "D1"},
        ("accounts", 0, "aging", "days_31_60"),
        "1500",
        [4, 5, 9],
    ),
    case(
        "R05",
        "What is dealer D1's balance 61 to 90 days overdue?",
        {"dealer_id": "D1"},
        ("accounts", 0, "aging", "days_61_90"),
        "900",
        [6, 7, 9],
    ),
    case(
        "R06",
        "What is dealer D1's balance more than 90 days overdue?",
        {"dealer_id": "D1"},
        ("accounts", 0, "aging", "days_91_plus"),
        "300",
        [8, 9],
    ),
    case(
        "R07",
        "How far is dealer D1 over its NPR credit limit?",
        {"dealer_id": "D1"},
        ("accounts", 0, "over_limit"),
        "400",
        [9, 10],
    ),
    case(
        "R08",
        "What remains due on invoice N-02 after the recorded payment?",
        {"dealer_id": "D1", "invoice_id": "N-02"},
        ("rows", 0, "outstanding"),
        "1200",
        [3, 9],
    ),
    case(
        "R09",
        "How did D1's collections change last month?",
        {"dealer_id": "D1"},
        ("trends", 0, "period_change"),
        "1000",
        [12, 13, 14, 15, 16],
        as_of=TREND_CUTOFF,
    ),
    case(
        "R10",
        "How did D2's collections change last month?",
        {"dealer_id": "D2"},
        ("trends", 0, "status"),
        "insufficient_history",
        [19, 20],
        as_of=TREND_CUTOFF,
    ),
)


ASK_CASES = tuple(
    {
        "id": entry["id"],
        "question": entry["question"],
        "filters": {
            **entry["filters"],
            "view": {
                "R07": "credit_limits",
                "R09": "collections_trend",
                "R10": "collections_trend",
            }.get(entry["id"], "aging"),
        },
        "as_of": entry["as_of"],
        "expected": {".".join(map(str, entry["path"])): entry["expected"]},
        "expected_source_rows": entry["source_rows"],
        "disposition": "abstention" if entry["id"] == "R10" else "answer",
    }
    for entry in BENCHMARK_CASES
)


def as_datetime(value):
    return datetime.fromisoformat(value)


def with_source_rows(rows):
    return [{**record, "source_row": index} for index, record in enumerate(rows, start=2)]
