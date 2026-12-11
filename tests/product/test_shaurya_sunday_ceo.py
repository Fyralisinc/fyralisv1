"""The independent CEO can read proved Sunday outcomes without Finance Work authority."""

import asyncio

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app import staff_workflow_records
from fyralis.app.database_scope import reset_pool_connection
from tests.product.test_staff_workflow_presets import NoModel
from tests.support.shaurya_ceo_workflow_qualification import _record_path
from tests.support.shaurya_sunday_ceo import (
    INDEX,
    SUNDAY_ASK,
    interpret_sunday_ask,
    reopen_sunday_ceo,
    verify_sunday_ceo,
)
from tests.support.shaurya_sunday_records import (
    SUNDAY_CLOCK,
    accept_sunday_aging,
    accept_sunday_bank,
)
from tests.support.shaurya_tamarind_qualification import (
    AGING_SOURCE,
    BANK_SOURCE,
    CASES,
    CEO,
    DEALER,
    FRIDAY_CUTOFF,
    INVOICE,
    NOTES,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    OWNER,
    PROMISE,
    SALES,
    Clock,
    activate,
    mount,
    publish_finance,
    upload,
)
from tests.support.shaurya_three_role_pilot import set_ceo_source_access
from tests.support.staff_workflow_host import IMPORTER


@pytest.mark.parametrize("matched", (True, False), ids=("paid", "no-match"))
def test_signed_independent_ceo_reads_sunday_and_reopens_pins(
    postgres_database_url,
    tmp_path,
    matched,
    monkeypatch,
):
    class Model(NoModel):
        calls = 0

        def interpret_ask_turn(self, *, message, context):
            assert message == SUNDAY_ASK
            self.calls += 1
            return interpret_sunday_ask(context)

    async def journey(connect):
        clock = Clock()
        model = Model()
        host = mount(connect, tmp_path, model, clock, human_learning=True)
        set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE))
        finance = await host.session(OWNER, shaurya_workspace=True)
        ceo = await host.session(CEO, shaurya_workspace=True, company_ask_reader=True)
        outsider = await host.session(OUTSIDER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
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
        service, owner = host.work.staff_cases, host.principals[OWNER]
        service.poll(owner)

        # Receiving shared permissions must leave the operator's own setup and monitor visible.
        with monkeypatch.context() as changed:
            changed.setattr(host.work, "workflow_workspace_owner", host.principals[CEO])
            changed.setattr(host.work, "workflow_workspace_readers", frozenset({OWNER}))
            changed.setattr(host.work, "workflow_evidence_readers", frozenset({OWNER}))
            own_index, _ = await finance("GET", INDEX)
            own_detail, _ = await finance("GET", _record_path("collections", sid))
            assert next(row for row in own_index["workflows"] if row["kind"] == "collections")[
                "setup_available"
            ]
            assert own_detail["monitor"] and not own_detail.get("read_only")

        clock.set(SUNDAY_CLOCK)
        aging = await accept_sunday_aging(host, importer, predecessor=1)
        service.poll(owner)
        interim, _ = await ceo("GET", _record_path("collections", sid))
        assert interim["coverage"] == "unknown" and interim["domain"] is None
        assert "finance_reporting_cutoff" not in interim
        bank = await accept_sunday_bank(host, importer, matched=matched, predecessor=1)
        service.poll(owner)
        receipt = await verify_sunday_ceo(
            ceo,
            outsider,
            subscription=sid,
            aging=aging,
            bank=bank,
            matched=matched,
        )
        assert model.calls == 1
        case_id = receipt["record"]["native_case_id"]
        await ceo("GET", f"{CASES}/{sid}/{case_id}/questions", status=403)
        # Metadata comes from originals already in the snapshot pin. Adding the display
        # fields must not change old receipt or case scope digests on unchanged bytes.
        with monkeypatch.context() as legacy_projection:
            legacy_projection.setattr(
                staff_workflow_records, "read_finance_postings", lambda *args: {}
            )
            overview, _ = await ceo("GET", _record_path("collections", sid))
            assert overview["snapshot_id"] == receipt["workspace"]["snapshot_id"]
            replayed = await reopen_sunday_ceo(ceo, outsider, receipt)
            assert replayed["reply"]["workspace_sources"] == receipt["reply"]["workspace_sources"]

        set_ceo_source_access(host, connect, (AGING_SOURCE,))
        blocked, _ = await ceo("GET", receipt["thread_path"])
        assert blocked["messages"][-1]["saved_reply_unavailable"]
        blocked_index, _ = await ceo("GET", INDEX)
        assert all(not row["subscriptions"] for row in blocked_index["workflows"])
        for original in receipt["originals"].values():
            await ceo("GET", original["path"], status=(403, 404))

        set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE))
        remounted = mount(connect, tmp_path, NoModel(), clock, human_learning=True)
        cold = await remounted.session(CEO, shaurya_workspace=True, company_ask_reader=True)
        assert (await reopen_sunday_ceo(cold, outsider, receipt))["originals"] == receipt[
            "originals"
        ]
        assert model.calls == 1

    with ConnectionPool(
        postgres_database_url, min_size=1, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
