"""Read Sunday Finance through the signed brief inputs and neutral Company Ask."""

import re

from tests.support.shaurya_ceo_workflow_qualification import _record_path, _source_path, send_ask
from tests.support.shaurya_sunday_records import (
    MATCHED_POSTED_AT,
    MATCHED_POSTING,
    OPENING_POSTING,
    SUNDAY_CUTOFF,
)
from tests.support.shaurya_tamarind_qualification import DEALER, INVOICE

SUNDAY_ASK = (
    "At Sunday's latest Finance cutoff, what is verified for Tamarind invoice T-940? "
    "Show the bank posting and remaining overdue balance."
)
SUNDAY_THREAD = "ceo-sunday-finance"
INDEX = "/api/work/staff-cases/workspace"
THREAD_PATH = "/api/ask/threads/" + SUNDAY_THREAD


def interpret_sunday_ask(context):
    (record,) = [
        row for row in context["workspace_records"] if tuple(row["key"]) == (DEALER, INVOICE)
    ]
    assert record["finance_reporting_cutoff"] == SUNDAY_CUTOFF
    postings = {row["posting"]: row for row in record["finance_postings"]}
    balance = next(row["value"] for row in record["cells"] if row["id"] == "overdue_balance")
    assert OPENING_POSTING in postings and balance in {"0", "1550000"}
    matched = postings.get(MATCHED_POSTING)
    if matched:
        assert balance == "0" and matched["posted_at"] == MATCHED_POSTED_AT
        answer = (
            "At Sunday's 17:00 Kathmandu Finance cutoff, bank posting TR-61 for NPR 1,550,000 "
            "was matched to Tamarind T-940. It was posted Friday at 16:40 Kathmandu. "
            "The overdue balance is NPR 0."
        )
    else:
        assert balance == "1550000"
        answer = (
            "At Sunday's 17:00 Kathmandu Finance cutoff, the only matched posting for "
            "Tamarind T-940 is TR-60 for NPR 210,000. No new matching payment is recorded. "
            "NPR 1,550,000 remains overdue."
        )
    return {"route": "workspace_data", "reply": answer, "workspace_record_refs": [record["ref"]]}


async def _open_sources(ceo, outsider, reply, expected):
    citations = {entry["artifact_id"]: entry for entry in reply["workspace_sources"]}
    assert set(citations) == set(expected)
    received = {}
    for name, (ref, rows) in expected.items():
        item = citations[name]
        assert (
            item["evidence_id"] == ref["evidence_id"]
            and item["revision"] == ref["logical_revision"]
        )
        assert item["rows"] == rows
        path = _source_path(item["kind"], item["scope"], item["evidence_id"])
        original, _ = await ceo("GET", path)
        await outsider("GET", path, status=(403, 404))
        assert original["evidence_id"] == ref["evidence_id"]
        assert re.findall(r"(?m)^Row (\d+)$", original["content"]) == list(map(str, rows))
        assert INVOICE in original["content"] and "J-182" not in original["content"]
        received[name] = {"path": path, "source": original}
    return received


async def verify_sunday_ceo(ceo, outsider, *, subscription, aging, bank, matched, submit=send_ask):
    index, _ = await ceo("GET", INDEX)
    entry = next(row for row in index["workflows"] if row["kind"] == "collections")
    assert subscription in {item["subscription_id"] for item in entry["subscriptions"]}
    assert not entry["setup_available"]
    workspace, _ = await ceo("GET", _record_path("collections", subscription))
    assert workspace["read_only"] and workspace["finance_reporting_cutoff"] == SUNDAY_CUTOFF
    (record,) = [row for row in workspace["domain"]["records"] if row["key"] == [DEALER, INVOICE]]
    assert record["native_case_id"] and record["status"] == (
        "settled" if matched else "outstanding"
    )
    assert not record["reports"] and not record["work_ids"]
    assert not record.get("reviewed_promise") and not workspace.get("monitor")
    values = {cell["id"]: cell["value"] for cell in record["cells"]}
    assert values["overdue_balance"] == ("0" if matched else "1550000")
    assert values["net_posted"] == ("1760000" if matched else "210000")
    detail_path = _record_path("collections", subscription, record["id"])
    detail, _ = await ceo("GET", detail_path)
    await outsider("GET", detail_path, status=(403, 404))
    assert detail["selected_record"] == record
    thread_id = SUNDAY_THREAD
    response = await submit(ceo, SUNDAY_THREAD, SUNDAY_ASK, thread_id=thread_id)
    body = response["answer"]
    assert re.search(r"17:00|5(?::00)?\s*p\.?m\.?|11:15(?::00)?\s*(?:UTC|Z)", body, re.I), body
    assert not re.search(r"\bcutoff\s*(?:of|at|was|:)?\s*17:10\b", body, re.I), body
    assert INVOICE in body and "J-182" not in body, body
    outstanding = r"1[,\s]?550[,\s]?000|15[,\s]?50[,\s]?000|1\.55\s*(?:million|m\b)|15\.5\s*lakh"
    assert re.search(outstanding, body, re.I), body
    if matched:
        assert MATCHED_POSTING in body and re.search(
            r"\b(?:0(?:\.00)?|zero|cleared|settled|paid in full|nothing (?:is )?(?:still )?due|"
            r"no (?:remaining )?(?:overdue )?balance)\b",
            body,
            re.I,
        ), body
    else:
        assert OPENING_POSTING in body or re.search(r"210[,\s]?000|2\.1\s*lakh", body, re.I), body
        assert re.search(r"\b(?:no|not|only|remain\w*|outstanding|unpaid|overdue)\b", body, re.I), (
            body
        )
    expected = {
        aging["artifact_id"]: (aging, [2]),
        bank["artifact_id"]: (bank, [2, 3] if matched else [2]),
    }
    sources = await _open_sources(ceo, outsider, response, expected)
    return {
        "thread_path": THREAD_PATH,
        "question": SUNDAY_ASK,
        "reply": response,
        "workspace": workspace,
        "record": record,
        "detail_path": detail_path,
        "expected_sources": expected,
        "originals": sources,
    }


async def reopen_sunday_ceo(ceo, outsider, receipt):
    reopened, _ = await ceo("GET", receipt["thread_path"])
    await outsider("GET", receipt["thread_path"], status=(403, 404))
    (message,) = reopened["messages"]
    for key in ("conversation_id", "answer", "workspace_sources"):
        assert message[key] == receipt["reply"][key]
    originals = await _open_sources(ceo, outsider, message, receipt["expected_sources"])
    assert originals == receipt["originals"]
    return {"thread_path": receipt["thread_path"], "reply": message, "originals": originals}
