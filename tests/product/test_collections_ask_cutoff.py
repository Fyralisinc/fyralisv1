"""The signed workspace reply cites the recorded promise and the actual Finance cutoff."""

import asyncio
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.tools import PostgresToolAuthority, ToolRef
from tests.product.test_staff_workflow_presets import NoModel
from tests.support.shaurya_tamarind_qualification import (
    AGING,
    ASK_UNPAID,
    BANK,
    CASES,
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
    answer_sources,
    case_at,
    mount,
    publish_finance,
    signed_ask,
    upload,
)
from tests.support.staff_workflow_host import IMPORTER

_OBSERVED_AT = "2026-12-11T17:15:00+05:45"


def _original_path(source):
    scope = source["scope"]
    query = urlencode(
        {"subscription_id": scope["subscription_id"], "snapshot_id": scope["snapshot_id"]}
    )
    return (
        f"{CASES}/workspace/collections/cases/{scope['case_id']}"
        f"/evidence/{source['evidence_id']}?{query}"
    )


def test_signed_collections_ask_cites_reporting_cutoff_and_reviewed_sales_original(
    postgres_database_url,
    tmp_path,
):
    class Answer(NoModel):
        with_promise = True

        def interpret_ask_turn(self, *, message, context):
            (record,) = context["workspace_records"]
            assert tuple(record["key"]) == (DEALER, INVOICE)
            assert record["finance_reporting_cutoff"] == FRIDAY_CUTOFF
            assert record["observed_at"] == _OBSERVED_AT
            cells = {cell["id"]: cell["value"] for cell in record["cells"]}
            assert cells["overdue_balance"] == "1550000"
            answer = f"At the {record['finance_reporting_cutoff']} cutoff, NPR 1550000 is overdue."
            promise = record.get("reviewed_promise")
            if self.with_promise:
                assert promise["text"] == PROMISE and promise["staff"] == SALES
                assert promise["due_at"] == FRIDAY_CUTOFF and promise["status"] == "missed"
                assert promise["posted_since_baseline"] == "0"
                answer += f" Sales reported NPR {promise['amount']}; the promise was missed."
            else:
                assert promise is None
                assert cells.get("remaining_promise") is None
                assert cells.get("forecast_promise") is None
            return {
                "route": "workspace_data",
                "reply": answer,
                "workspace_record_refs": [record["ref"]],
            }

    async def journey(connect):
        answer_model = Answer()
        clock = Clock()
        host = mount(connect, tmp_path, answer_model, clock)
        owner = await host.session(OWNER, shaurya_workspace=True)
        outsider = await host.session(OUTSIDER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        principal = host.principals[OWNER]
        opening = await publish_finance(host, importer, OPENING_CUTOFF)
        original_row = {
            "account": DEALER,
            "bill": INVOICE,
            "currency": "NPR",
            "staff": SALES,
            "amount": "1550000",
            "due_at": FRIDAY_CUTOFF,
            "reported_at": "2026-12-07T17:05:00+05:45",
            "text": PROMISE,
        }
        sale = await upload(host, importer, NOTES_SOURCE, NOTES, [original_row])
        subscription = await activate(owner)
        native = host.work.staff_cases
        native.poll(principal)
        case = await case_at(owner, subscription)
        reviewed, _ = await owner(
            "POST",
            f"{CASES}/{subscription}/{case['case_id']}/promise-review",
            {"logical_revision": 1, "row_number": 2},
        )
        assert (
            reviewed["case"]["collection_promise"]["source"]["evidence_id"] == sale["evidence_id"]
        )
        clock.set("2026-12-11T17:10:00+05:45")
        friday = await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, bank=False)
        native.poll(principal)
        gap = native.collection_evidence.current(principal, DEALER, INVOICE)
        assert gap is not None
        original = host.runtime.evidence.get(
            principal.tenant_id,
            gap.sections[0].evidence_id,
            principal,
        )
        assert original is not None
        assert (
            f"Latest accepted bank allocation cutoff: {OPENING_CUTOFF}"
            in original.candidate.content
        )
        assert (
            f"Payment promised for {FRIDAY_CUTOFF} cannot be verified" in original.candidate.content
        )
        assert (await case_at(owner, subscription))["status"] == "unknown"

        await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, aging=False, paid=True)
        native.poll(principal)
        matched = native.collection_evidence.current(principal, DEALER, INVOICE)
        matching = host.runtime.evidence.get(
            principal.tenant_id,
            matched.sections[0].evidence_id,
            principal,
        )
        assert "Latest accepted bank allocation cutoff:" not in matching.candidate.content
        clock.set(_OBSERVED_AT)
        corrected = await publish_finance(host, importer, FRIDAY_CUTOFF, revision=2, aging=False)
        native.poll(principal)

        _, reply = await asyncio.wait_for(signed_ask(owner, "friday-cutoff", ASK_UNPAID), 30)
        assert FRIDAY_CUTOFF in reply["answer"] and "17:15" not in reply["answer"]
        originals = await answer_sources(owner, outsider, reply)
        ids = {ref["evidence_id"] for ref in (opening[BANK], friday[AGING], corrected[BANK], sale)}
        assert set(originals) == ids
        assert "Row 2" in originals[sale["evidence_id"]]["content"]
        assert PROMISE in originals[sale["evidence_id"]]["content"]
        assert OPENING_CUTOFF in originals[opening[BANK]["evidence_id"]]["content"]
        assert FRIDAY_CUTOFF in originals[corrected[BANK]["evidence_id"]]["content"]
        sales_path = _original_path(
            next(
                source
                for source in reply["workspace_sources"]
                if source["evidence_id"] == sale["evidence_id"]
            )
        )
        request_path = "/api/ask/" + reply["conversation_id"]

        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        tool = ToolRef(tool_id="artifact.preview", version=1)
        granted = authority.grant(principal, tool)
        withheld = granted.model_copy(
            update={"resource_ids": granted.resource_ids - {NOTES_SOURCE}}
        )
        authority.put_grant(issuer, withheld, expected=granted)
        monitor_path = f"{CASES}/workspace/monitor/{subscription}"
        monitor, _ = await owner("GET", monitor_path)
        assert monitor["available_actions"] == []
        await owner(
            "POST",
            monitor_path,
            {
                "action": "pause",
                "expected_revision": monitor["revision"],
                "command_id": "missing-sales-read-grant",
            },
            status=403,
        )
        await owner("GET", request_path, status=(403, 422))
        await owner("GET", sales_path, status=(403, 409))
        answer_model.with_promise = False
        _, finance = await asyncio.wait_for(signed_ask(owner, "finance-only", ASK_UNPAID), 30)
        assert {source["evidence_id"] for source in finance["workspace_sources"]} == (
            ids - {sale["evidence_id"], opening[BANK]["evidence_id"]}
        )
        authority.put_grant(issuer, granted, expected=withheld)
        recovered, _ = await owner("GET", request_path)
        assert recovered["workspace_sources"] == reply["workspace_sources"]

        replacement_row = dict(original_row, text="Sales corrected the reported promise.")
        await upload(host, importer, NOTES_SOURCE, NOTES, [replacement_row], 1)
        await owner("GET", request_path, status=(403, 422))
        await owner("GET", sales_path, status=(403, 409))
        _, fresh = await asyncio.wait_for(signed_ask(owner, "sales-changed", ASK_UNPAID), 30)
        assert {source["evidence_id"] for source in fresh["workspace_sources"]} == {
            source["evidence_id"] for source in finance["workspace_sources"]
        }

    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=12,
        reset=reset_pool_connection,
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
