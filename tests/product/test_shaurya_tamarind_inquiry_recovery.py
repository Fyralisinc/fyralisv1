"""The native cutoff inquiry recovers admission without sending during settlement."""

import asyncio

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from scripts.serve_company_preview import NoModel
from tests.support.shaurya_tamarind_qualification import (
    BANK,
    BANK_SOURCE,
    CASES,
    DEALER,
    FRIDAY_CUTOFF,
    IMPORTER,
    INBOX,
    INVOICE,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OWNER,
    PROMISE,
    SALES,
    Clock,
    activate,
    case_at,
    inbox,
    mount,
    publish_finance,
    upload,
)


def test_cutoff_inquiry_recovers_committed_admission_without_sending_if_paid(
    postgres_database_url, tmp_path, monkeypatch
):
    async def exercise(connect):
        clock = Clock()
        host = mount(connect, tmp_path, NoModel(), clock)
        finance = await host.session(OWNER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        employee = await host.session(SALES, shaurya_workspace=True)
        principal = host.principals[OWNER]
        cases = host.work.staff_cases
        await publish_finance(host, importer, OPENING_CUTOFF)
        await upload(
            host,
            importer,
            NOTES_SOURCE,
            NOTES,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "currency": "NPR",
                    "staff": SALES,
                    "amount": "1550000",
                    "due_at": FRIDAY_CUTOFF,
                    "reported_at": "2026-12-07T17:05:00+05:45",
                    "text": PROMISE,
                }
            ],
        )
        sid = await activate(finance)
        cases.poll(principal)
        open_case = await case_at(finance, sid)
        await finance(
            "POST",
            f"{CASES}/{sid}/{open_case['case_id']}/promise-review",
            {
                "logical_revision": 1,
                "row_number": 2,
            },
        )
        clock.set("2026-12-11T17:10:00+05:45")
        assert (await case_at(finance, sid))["progress"]["status"] == "unknown"
        assert not await inbox(employee)
        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1)
        (command,) = cases._reserve(principal, sid)

        def interrupted_ack(*_):
            raise RuntimeError("lost case acknowledgement")

        with monkeypatch.context() as worker:
            worker.setattr(cases, "_save", interrupted_ack)
            with pytest.raises(RuntimeError, match="lost case acknowledgement"):
                cases._issue(principal, sid, command)
        assert host.work.work.read_saved(principal, command.command_id).status == "queued"
        assert not (await case_at(finance, sid))["work_ids"]

        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=2, paid=True, aging=False)
        for _ in range(2):
            cases.poll(principal)
            assert not await inbox(employee)
        paid = await case_at(finance, sid)
        assert paid["status"] == "verified" and paid["progress"]["status"] == "kept"
        assert paid["work_ids"] == [command.command_id]
        assert "collection_inquiry_work_id" not in paid
        assert host.work.work.read_saved(principal, command.command_id).status == "cancelled"

        # Reopen from the same matched bank posting corrected to a partial payment.
        await upload(
            host,
            importer,
            BANK_SOURCE,
            BANK,
            [
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-60",
                    "allocated_rupees": "210000",
                    "currency": "NPR",
                    "reporting_cutoff": FRIDAY_CUTOFF,
                },
                {
                    "account": DEALER,
                    "bill": INVOICE,
                    "posting": "TR-61",
                    "allocated_rupees": "550000",
                    "currency": "NPR",
                    "reporting_cutoff": FRIDAY_CUTOFF,
                },
            ],
            expected_revision=3,
        )
        cases.poll(principal)
        reopened = await case_at(finance, sid)
        assert reopened["case_id"] == open_case["case_id"] and reopened["value"] == "1000000"
        assert reopened["progress"]["posted"] == "550000"
        assert reopened["progress"]["status"] == "missed"
        active = reopened["collection_inquiry_work_id"]
        assert reopened["work_ids"] == [command.command_id, active]
        for _ in range(16):
            if host.work.work.tick(principal, active).status == "waiting":
                break
        (question,) = await inbox(employee)
        assert question["case_id"] == open_case["case_id"] and INVOICE in question["question"]
        for _ in range(2):
            cases.poll(principal)
            assert await inbox(employee) == [question]

        response = {
            "message_id": "partial-received",
            "text": "Our customer reported the remainder is on Monday.",
        }
        path = f"{INBOX}/{question['question_id']}"
        posted, _ = await employee("POST", path, response)
        host.work.staff_question_intake.poll(principal, active)
        for _ in range(16):
            if host.work.work.tick(principal, active).status == "completed":
                break
        assert host.work.work.read_saved(principal, active).status == "completed"
        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=4, paid=True, aging=False)
        cases.poll(principal)
        closed, _ = await employee("GET", path)
        assert closed["question"]["closed"] and not await inbox(employee)
        assert (await employee("POST", path, response))[0] == posted
        await employee("POST", path, {**response, "message_id": "late-new-reply"}, status=409)

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=10, reset=reset_pool_connection
    ) as pool:
        asyncio.run(exercise(pool.connection))
