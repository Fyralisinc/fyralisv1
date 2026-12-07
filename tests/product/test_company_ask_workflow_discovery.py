"""Company Ask reads a current workflow record and its originals through signed APIs."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from time import perf_counter
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records, upload_set

_QUESTION = (
    "What are the three things I should bring up at this "
    "morning\N{RIGHT SINGLE QUOTATION MARK}s meeting, and why?"
)


def test_signed_company_ask_cites_current_tamarind_collection(
    postgres_database_url,
    tmp_path,
    monkeypatch,
    record_property,
):
    class Answer(NoModel):
        def __init__(self):
            self.turns = []
            self.balance = "1550000"
            self.before_reply = None

        def interpret_ask_turn(self, *, message, context):
            if message == "Start collections":
                return {"route": "staff_preset", "staff_preset": "collections"}
            self.turns.append((message, context))
            if message == "Who wrote the safety manual?":
                return {"route": "clarify", "reply": "Which safety manual do you mean?"}
            if message == "What is still outstanding on invoice Z-104?":
                hidden = next(
                    (r for r in context.get("workspace_records", ()) if "Z-104" in r["key"]),
                    None,
                )
                if hidden is None:
                    return {"route": "clarify", "reply": "Which invoice do you mean?"}
                balance = next(
                    cell["value"] for cell in hidden["cells"] if cell["id"] == "overdue_balance"
                )
                return {
                    "route": "workspace_data",
                    "reply": f"Z-104 has NPR {balance} overdue.",
                    "workspace_record_refs": [hidden["ref"]],
                }
            if message == "Check the unissued invoice":
                return {
                    "route": "workspace_data",
                    "reply": "Hidden data",
                    "workspace_record_refs": [999],
                }
            if "workspace_records" not in context:
                return {"route": "clarify", "reply": "The dispatch review is still pending."}
            candidate = next(r for r in context["workspace_records"] if "T-940" in r["key"])
            cells = {cell["id"]: cell["value"] for cell in candidate["cells"]}
            assert candidate["domain"] == "collections"
            assert cells["overdue_balance"] == self.balance
            if self.before_reply is not None:
                self.before_reply()
            return {
                "route": "workspace_data",
                "reply": f"Tamarind invoice T-940 has NPR {self.balance} overdue.",
                "workspace_record_refs": [candidate["ref"]],
            }

    async def journey(connect):
        fixture = _CASES["collections"]
        exports = deepcopy(fixture["fresh"])
        exports["aged-bills.csv"].append(["Tamarind", "T-940", "1760000", "55", "sales"])
        exports["bank-allocations.csv"].append(["Tamarind", "T-940", "TR-60", "210000", "NPR"])
        meeting_rows = {filename: len(rows) for filename, rows in exports.items()}
        for number in range(105):
            dealer, invoice = f"Zest account {number:03}", f"Z-{number:03}"
            exports["aged-bills.csv"].append([dealer, invoice, "50", "55", "sales"])
            exports["bank-allocations.csv"].append([dealer, invoice, f"post-{number}", "1", "NPR"])
        provider = Answer()
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=FrozenClock(datetime(2026, 12, 8, 10, tzinfo=UTC)),
            ask_model=provider,
            work_model=NoModel(),
            author_model=NoModel(),
            sources=("company-records",),
            staff=tuple(fixture["staff"]),
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            name: {
                                "resource_id": "company-records",
                                "artifact_id": "meeting-" + name,
                            }
                            for name in exports
                        },
                        "staff": {
                            role: role for role in fixture["business_checks"]["required_roles"]
                        },
                    }
                )
            },
        )
        signed = await host.session(host.owner, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        principal = host.principals[host.owner]
        originals = await upload_set(host, importer, exports, "meeting")
        preview = (await _start(signed, "collections"))["staff_case_preview"]
        subscription, _ = await signed(
            "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
        )
        host.work.staff_cases.poll(principal)
        thread_id = "ceo-morning-company"
        reference_reads = []
        reference_reader = host.work.workflow_resource_references

        def count_references(person, tools):
            reference_reads.append(person)
            return reference_reader(person, tools)

        monkeypatch.setattr(host.work, "workflow_resource_references", count_references)

        async def ask(message, request_id, parent=None, *, thread=thread_id):
            body = {
                "thread_id": thread,
                "request_id": request_id,
                "question": message,
                "message_text": message,
                **({"parent_request_id": parent} if parent else {}),
            }
            answer, _ = await signed("POST", "/api/ask", body, status=(200, 202))
            async with asyncio.timeout(30):
                while answer.get("status") in {"pending", "running"}:
                    await asyncio.sleep(0.2)
                    answer, _ = await signed(
                        "GET", "/api/ask/" + answer["conversation_id"], status=(200, 202)
                    )
            return answer

        start = perf_counter()
        first = await ask(_QUESTION, "morning-priorities")
        elapsed = perf_counter() - start
        assert first["status"] == "completed", first
        record_property("company_ask_first_supported_elapsed_s", round(elapsed, 3))
        record_property("company_ask_first_workflow_reference_reads", len(reference_reads))
        assert reference_reads == [principal] * 3, (
            f"{len(reference_reads)} workflow reference reads in {elapsed:.3f}s"
        )
        assert first["answer"] == "Tamarind invoice T-940 has NPR 1550000 overdue."
        assert first.get("workspace_scope") is None
        assert first.get("message_receipt") is None

        cited = {item["evidence_id"]: item for item in first["workspace_sources"]}
        for filename, value in (("aged-bills.csv", "1760000"), ("bank-allocations.csv", "210000")):
            original = originals[filename]
            source = cited[original.evidence_id]
            scope = source["scope"]
            assert source["revision"] == original.logical_revision
            assert source["rows"] == [meeting_rows[filename]]
            query = urlencode(
                {
                    "subscription_id": scope["subscription_id"],
                    "snapshot_id": scope["snapshot_id"],
                }
            )
            path = (
                f"/api/work/staff-cases/workspace/collections/cases/{scope['case_id']}"
                f"/evidence/{original.evidence_id}?{query}"
            )
            native, _ = await signed("GET", path)
            assert "Tamarind" in native["content"] and value in native["content"]

        thread = "/api/ask/threads/" + thread_id
        reopened, _ = await signed("GET", thread)
        assert reopened["messages"][0]["workspace_sources"] == first["workspace_sources"]
        unrelated = await ask("Who wrote the safety manual?", "unrelated", first["conversation_id"])
        assert unrelated["answer"] == "Which safety manual do you mean?"
        assert "workspace_sources" not in unrelated

        bank = originals["bank-allocations.csv"]
        exports["bank-allocations.csv"].append(["Tamarind", "T-940", "TR-61", "50000", "NPR"])
        payload = host.source_payload(
            bank.resource_id,
            bank.artifact_id,
            records(exports["bank-allocations.csv"]),
            bank.logical_revision,
        )
        replacement, _ = await importer(
            "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
        )
        await signed("GET", "/api/ask/" + first["conversation_id"], status=422)
        await signed("GET", path, status=409)
        host.work.staff_cases.poll(principal)
        provider.balance = "1500000"
        correction = await ask(
            "Finance posted another payment against Tamarind. What balance should I bring up?",
            "updated-priority",
            unrelated["conversation_id"],
        )
        assert correction["status"] == "completed", correction
        assert correction["answer"] == "Tamarind invoice T-940 has NPR 1500000 overdue."
        assert bank.evidence_id not in {
            ref["evidence_id"] for ref in correction["workspace_sources"]
        }
        assert replacement["artifact"]["evidence_id"] in {
            ref["evidence_id"] for ref in correction["workspace_sources"]
        }
        reopened, _ = await signed("GET", thread)
        assert reopened["messages"][0]["saved_reply_unavailable"]
        assert "1550000" not in provider.turns[-1][1]["conversation"]

        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        revoked = grant.model_copy(
            update={"resource_ids": grant.resource_ids - {"company-records"}}
        )
        authority.put_grant(issuer, revoked, expected=grant)
        await signed("GET", "/api/ask/" + correction["conversation_id"], status=403)
        reopened, _ = await signed("GET", thread)
        assert reopened["messages"][-1]["saved_reply_unavailable"]
        authority.put_grant(issuer, grant, expected=revoked)
        recovered, _ = await signed("GET", "/api/ask/" + correction["conversation_id"])
        assert recovered["workspace_sources"] == correction["workspace_sources"]

        provider.before_reply = lambda: authority.put_grant(issuer, revoked, expected=grant)
        try:
            in_flight = await ask(
                "What is still overdue on Tamarind T-940?",
                "withdraw-during-interpretation",
                thread="authorization-race",
            )
            assert in_flight["status"] == "failed"
            assert "answer" not in in_flight and "workspace_sources" not in in_flight
            await signed("GET", "/api/ask/" + correction["conversation_id"], status=403)
        finally:
            provider.before_reply = None
            authority.put_grant(issuer, grant, expected=revoked)
        reference_reads.clear()
        recovered, _ = await signed("GET", "/api/ask/" + correction["conversation_id"])
        assert recovered["workspace_sources"] == correction["workspace_sources"]
        assert reference_reads == [principal]

        overview, _ = await signed(
            "GET",
            "/api/work/staff-cases/workspace/collections?"
            + urlencode({"subscription_id": subscription["subscription_id"]}),
        )
        assert "Z-104" not in {key for row in overview["domain"]["records"] for key in row["key"]}
        hidden = await ask(
            "What is still outstanding on invoice Z-104?",
            "named-record",
            correction["conversation_id"],
        )
        assert hidden["answer"] == "Z-104 has NPR 49 overdue."
        assert {source["rows"][0] for source in hidden["workspace_sources"]} == {
            meeting_rows["aged-bills.csv"] + 105,
            meeting_rows["bank-allocations.csv"] + 105,
        }

        forged = await ask("Check the unissued invoice", "unissued", hidden["conversation_id"])
        assert forged["status"] == "failed"
        assert "answer" not in forged and "workspace_sources" not in forged

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
