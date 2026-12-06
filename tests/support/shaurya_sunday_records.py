"""Exact accepted Finance inputs for the two branches of the post-Kiran Sunday trial."""

from decimal import Decimal
from hashlib import sha256
from urllib.parse import quote, urlencode

from fyralis.connectors import CSV, read_table_with_rows
from tests.support.shaurya_tamarind_qualification import (
    AGING,
    AGING_SOURCE,
    BANK,
    BANK_SOURCE,
    DEALER,
    INVOICE,
    SALES,
    upload,
)

SUNDAY_CUTOFF = "2026-12-13T17:00:00+05:45"
SUNDAY_CLOCK = "2026-12-13T17:10:00+05:45"
SUNDAY_AGING_PREDECESSOR = 3
SUNDAY_BANK_PREDECESSOR = 1
OPENING_POSTING = "TR-60"
MATCHED_POSTING = "TR-61"
MATCHED_POSTED_AT = "2026-12-11T16:40:00+05:45"


def sunday_aging_rows():
    return [
        {
            "account": DEALER,
            "bill": INVOICE,
            "overdue_rupees": "1760000",
            "days_late": "61",
            "rep": SALES,
            "reporting_cutoff": SUNDAY_CUTOFF,
        }
    ]


def sunday_bank_rows(*, matched):
    def row(account, bill, posting, amount, posted_at):
        return {
            "account": account,
            "bill": bill,
            "posting": posting,
            "allocated_rupees": amount,
            "currency": "NPR",
            "reporting_cutoff": SUNDAY_CUTOFF,
            "posted_at": posted_at,
        }

    rows = [row(DEALER, INVOICE, OPENING_POSTING, "210000", "")]
    if matched:
        rows.append(row(DEALER, INVOICE, MATCHED_POSTING, "1550000", MATCHED_POSTED_AT))
    rows.append(row("Juniper", "J-182", "TR-90", "1550000", "2026-12-13T12:20:00+05:45"))
    return rows


async def _accept_and_replay(host, importer, source, artifact, rows, predecessor):
    accepted = await upload(host, importer, source, artifact, rows, predecessor)
    assert accepted["logical_revision"] == predecessor + 1 and accepted["evidence_id"], accepted
    assert await upload(host, importer, source, artifact, rows, predecessor) == accepted
    return accepted


async def accept_sunday_aging(host, importer, *, predecessor=SUNDAY_AGING_PREDECESSOR):
    return await _accept_and_replay(
        host,
        importer,
        AGING_SOURCE,
        AGING,
        sunday_aging_rows(),
        predecessor,
    )


async def accept_sunday_bank(host, importer, *, matched, predecessor=SUNDAY_BANK_PREDECESSOR):
    return await _accept_and_replay(
        host,
        importer,
        BANK_SOURCE,
        BANK,
        sunday_bank_rows(matched=matched),
        predecessor,
    )


def assert_sunday_case(case, baseline, aging, bank, *, matched):
    assert case["case_id"] == baseline["case_id"] and case["key"] == [DEALER, INVOICE], case
    assert case["status"] == ("verified" if matched else "open"), case
    assert Decimal(case["value"]) == (0 if matched else 1550000), case
    settlement = case["settlement"]
    assert [Decimal(amount) for amount in settlement["operands"]] == [
        Decimal(1760000),
        Decimal(1760000 if matched else 210000),
    ], settlement
    bank_rows = [2, 3] if matched else [2]
    assert settlement["source_rows"] == [[2], bank_rows], settlement
    assert case["sources"] == [aging, bank], case["sources"]
    progress = case["progress"]
    assert Decimal(progress["baseline"]) == 210000 and Decimal(progress["promised"]) == 1550000
    assert Decimal(progress["posted"]) == (1550000 if matched else 0), progress
    assert progress["status"] == ("kept" if matched else "missed"), progress
    assert progress["baseline_rows"] == [2] and progress["sources"] == [aging, bank], progress
    assert case["work_ids"][: len(baseline["work_ids"])] == baseline["work_ids"], case["work_ids"]
    new_work_ids = case["work_ids"][len(baseline["work_ids"]) :]
    assert len(new_work_ids) <= (0 if matched else 1), case["work_ids"]
    return new_work_ids


async def exact_sunday_originals(reader, denied, aging, bank, *, matched):
    observed = {}
    for ref, expected in ((aging, sunday_aging_rows()), (bank, sunday_bank_rows(matched=matched))):
        resource, artifact = (quote(ref[key], safe="") for key in ("resource_id", "artifact_id"))
        path = f"/api/artifacts/{resource}/{artifact}?" + urlencode(
            {"revision": ref["logical_revision"], "download": 1},
        )
        raw, _ = await reader("GET", path, raw=True)
        await denied("GET", path, status=403)
        assert sha256(raw).hexdigest() == ref["sha256"], ref
        assert [row for _, row in read_table_with_rows(raw, CSV)] == expected, raw
        observed[ref["artifact_id"]] = {"url": path, "ref": ref, "original_bytes": raw.decode()}
    return observed
