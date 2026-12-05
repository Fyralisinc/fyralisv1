"""Provider-free signed proof of native invoice understanding and its original sources."""

import asyncio
import json
import re
from base64 import b64encode
from datetime import datetime, timedelta
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.receivables_case_evidence import SOURCE, observation_key
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import FrozenClock
from fyralis.product.workflow_workspace_analytics import WorkflowAnalyticsScope
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.jagadamba_receivables_fixtures import row
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import upload_set

ROOT = "/api/analytics/receivables"
WORKSPACE = "/api/work/staff-cases/workspace/collections"
DEALER = "FINANCE-APPROVED"
INVOICE = "IN-1"
EARLIER_REPORT = "Private report from Sales about the customer's cheque"
QUESTION = "What did Finance record for the payment toward this promise?"


class CollectionStateAuthor(NoModel):
    def deliberate(self, request):
        selected = [
            item
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
            and item.bound_object_handles
            and f"Invoice {INVOICE} for {DEALER} in NPR" in item.content
            and "ERP verified NPR" in item.content
        ]
        if not selected:
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No selected invoice observation."),)
            )
        (evidence,) = selected
        amount = re.search(r"ERP verified NPR ([0-9.]+) toward", evidence.content)
        assert amount is not None
        (owner,) = evidence.bound_object_handles
        fields = {
            "statement": f"Finance recorded NPR {amount.group(1)} toward the promise.",
            "basis_evidence_handles": (evidence.handle,),
            "epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT,
        }
        prior = [
            entry
            for state in request.object_local_states
            if state.object_handle == owner
            for entry in state.entries
            if entry.dimension == QUESTION
        ]
        if prior:
            update = UpdateObjectStateCall(
                object=owner,
                revise=(
                    StateEntryRevision(
                        entry=prior[0].entry,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        **fields,
                    ),
                ),
            )
        else:
            update = UpdateObjectStateCall(
                object=owner, add=(StateEntryAdd(dimension=QUESTION, **fields),)
            )
        return SemanticTurnResponse(calls=(update,))


def test_signed_invoice_understanding_tracks_finance_correction_and_privacy(
    postgres_database_url, tmp_path
):
    def evidence_path(path, evidence_id):
        location, query = path.split("?", 1)
        return f"{location}/evidence/{evidence_id}?{query}"

    async def journey(connect):
        example = _CASES["collections"]
        clock = FrozenClock(datetime.fromisoformat("2026-12-07T13:00:00+05:45"))
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=clock,
            ask_model=CollectionStateAuthor(),
            work_model=NoModel(),
            author_model=NoModel(),
            sources=("company-records", "erp-receivables"),
            staff=tuple(example["staff"]),
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            file: {"resource_id": "company-records", "artifact_id": "fresh-" + file}
                            for file in example["fresh"]
                        },
                        "staff": {
                            role: role for role in example["business_checks"]["required_roles"]
                        },
                    }
                )
            },
        )
        operator = host.principals[host.owner]
        runtime = host.runtime
        importer = await host.session(IMPORTER, analytics_access={"receivables": "import"})
        await upload_set(host, importer, example["fresh"], "fresh")
        owner = await host.session(
            host.owner, shaurya_workspace=True, analytics_access={"receivables": "read"}
        )
        preview = (await _start(owner, "collections"))["staff_case_preview"]
        installation, _ = await owner(
            "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
        )
        sid = installation["subscription_id"]
        scope = {sid: WorkflowAnalyticsScope(domain="receivables", dealer_ids=(DEALER,))}
        owner = await host.session(
            host.owner,
            shaurya_workspace=True,
            analytics_access={"receivables": "read"},
            workflow_analytics_scopes=scope,
        )
        outsider = await host.session(
            IMPORTER,
            shaurya_workspace=True,
            analytics_access={"receivables": "read"},
            workflow_analytics_scopes=scope,
        )

        async def upload(revision, payment):
            day = clock.now().date().isoformat()
            balance = 120 - payment
            rows = [
                row(
                    "balance",
                    day,
                    entity,
                    "NPR",
                    str(value),
                    invoice=inv,
                    issued="2026-10-15",
                    due="2026-11-15",
                )
                for entity, inv, value in (
                    (DEALER, INVOICE, balance),
                    (DEALER, "IN-2", 5),
                    ("NEIGHBOR", INVOICE, 600),
                )
            ]
            rows += [
                row("control", day, DEALER, "NPR", str(balance + 5)),
                row("control", day, "NEIGHBOR", "NPR", "600"),
            ]
            if revision:
                rows.extend(
                    [
                        row(
                            "allocation",
                            day,
                            DEALER,
                            "NPR",
                            str(payment),
                            invoice=INVOICE,
                            allocation="POST-1",
                        ),
                        row("payment_control", day, DEALER, "NPR", str(payment)),
                    ]
                )
            await importer(
                "POST",
                ROOT + "/import",
                {
                    "command_id": f"finance-{revision}",
                    "expected_revision": revision,
                    "expected_rows": len(rows),
                    "content_base64": b64encode(write_table(rows, CSV)).decode(),
                    "as_of": clock.now().isoformat(),
                    "media_type": CSV,
                    "expected_total": {"NPR": str(balance + 605)},
                },
                status=201,
            )

        async def open_understanding(client, invoice=INVOICE, expected_total=None):
            detail, _ = await client("GET", WORKSPACE + "?" + urlencode({"subscription_id": sid}))
            snapshot = detail["analytics"]["snapshot_id"]
            metric = WORKSPACE + "/metrics/erp-outstanding-NPR/records"
            query = urlencode({"subscription_id": sid, "snapshot_id": snapshot})
            contributors, _ = await client("GET", metric + "?" + query)
            assert {item["values"]["dealer_id"] for item in contributors["records"]} == {DEALER}
            if expected_total is not None:
                assert contributors["metric"]["value"] == expected_total
                assert sum(int(item["amount"]) for item in contributors["records"]) == int(
                    expected_total
                )
            (record,) = [
                item for item in contributors["records"] if item["values"]["invoice_id"] == invoice
            ]
            accepted, _ = await client("GET", f"{metric}/{record['id']}/original?{query}")
            assert accepted["source_revision"] == detail["analytics"]["source_revision"]
            assert {item["cells"]["dealer_id"] for item in accepted["rows"]} == {DEALER}
            (balance,) = [
                item["cells"] for item in accepted["rows"] if item["cells"]["kind"] == "balance"
            ]
            assert balance["invoice_id"] == invoice and balance["amount"] == record["amount"]
            (control,) = [
                item["cells"] for item in accepted["rows"] if item["cells"]["kind"] == "control"
            ]
            if invoice == INVOICE:
                assert int(control["amount"]) == int(record["amount"]) + 5
            path = f"{metric}/{record['id']}/understanding?{query}"
            result, _ = await client("GET", path)
            return path, result["understanding"]

        async def assimilate():
            key = json.dumps(
                (str(operator.principal_id), DEALER, "NPR", INVOICE), separators=(",", ":")
            )
            latest = runtime.evidence.document_manifest(operator.tenant_id, SOURCE, key, operator)
            dated = runtime.evidence.document_manifest(
                operator.tenant_id,
                SOURCE,
                observation_key(key, latest.revision_key),
                operator,
            )
            with connect() as conn:
                (event,) = conn.execute(
                    "SELECT event_id FROM evidence.document_route_outbox WHERE tenant_id=%s "
                    "AND source_instance_id=%s AND document_key=%s AND revision_key=%s",
                    (str(operator.tenant_id), str(SOURCE), dated.document_key, dated.revision_key),
                ).fetchone()
            assert runtime.document_routes.run_once(
                operator.tenant_id, "selected-case-document", event_ids=(event,)
            )
            dated_ids = {section.evidence_id for section in dated.sections}
            for _ in range(20):
                (job,) = runtime.assimilation.run_once(
                    operator.tenant_id, operator, "selected-case-state", limit=1
                )
                assert job.acknowledged, job.job.model_dump_json()
                if (
                    job.job.evidence_id in dated_ids
                    and job.job.terminal_outcome.object_state_receipt
                ):
                    return str(job.job.evidence_id)
            raise AssertionError("The selected invoice did not publish State.")

        await upload(None, 0)
        _, empty = await open_understanding(owner, expected_total="125")
        assert empty is None
        snapshot, _ = await owner("GET", ROOT)
        (finding,) = [
            item
            for item in snapshot["findings"]
            if f"Invoice {INVOICE} " in item["description"] and DEALER in item["description"]
        ]
        await owner(
            "POST",
            ROOT + "/preferences",
            {
                "operation": "promise",
                "command_id": "signed-promise",
                "expected_revision": 0,
                "snapshot_revision": 1,
                "finding_id": finding["finding_id"],
                "note": EARLIER_REPORT,
                "amount": "80",
                "due_date": "2026-12-08",
            },
        )
        assert (await open_understanding(owner, "IN-2"))[1] is None

        clock._instant += timedelta(days=1)
        await upload(1, 80)
        await owner("GET", ROOT + "/preferences")
        _, pending = await open_understanding(owner)
        assert pending["status"] == "awaiting_assimilation" and pending["entries"] == []
        original = await assimilate()
        prior_path, paid = await open_understanding(owner, expected_total="45")
        (earlier,) = paid["entries"]
        assert paid["status"] == "current" and paid["history"] == []
        assert "NPR 80" in earlier["statement"] and original in earlier["evidence_ids"]
        await owner("GET", f"/api/evidence/{original}", status=403)
        (scoped_original,) = paid["original_evidence_ids"]
        assert scoped_original == original
        source, _ = await owner("GET", evidence_path(prior_path, original))
        assert EARLIER_REPORT in source["content"]
        assert source["evidence_id"] == original
        await owner("GET", evidence_path(prior_path, "unrelated-evidence"), status=404)
        await outsider("GET", prior_path, status=403)
        prior_original_path = prior_path.replace("/understanding?", "/original?")
        await outsider("GET", prior_original_path, status=403)
        await outsider("GET", evidence_path(prior_path, original), status=403)

        await upload(2, 25)
        await owner("GET", prior_path, status=409)
        await owner("GET", prior_original_path, status=409)
        await owner("GET", evidence_path(prior_path, original), status=409)
        _, pending = await open_understanding(owner)
        assert pending["status"] == "awaiting_assimilation" and pending["entries"] == []
        assert pending["history"] == [earlier]
        await owner("GET", ROOT + "/preferences")
        correction = await assimilate()
        refreshed = await host.session(
            host.owner,
            shaurya_workspace=True,
            analytics_access={"receivables": "read"},
            workflow_analytics_scopes=scope,
        )
        latest_path, revised = await open_understanding(refreshed, expected_total="100")
        (latest,) = revised["entries"]
        assert revised["status"] == "current"
        assert revised["subject_object_id"] == paid["subject_object_id"]
        assert latest["entry_version_id"] != earlier["entry_version_id"]
        assert "NPR 25" in latest["statement"] and correction in latest["evidence_ids"]
        assert revised["history"] == [earlier]
        earlier_source, _ = await refreshed("GET", evidence_path(latest_path, original))
        assert earlier_source["content"] == source["content"]
        neighbor_path, _ = await open_understanding(refreshed, "IN-2")
        await refreshed("GET", evidence_path(neighbor_path, original), status=404)
        await outsider("GET", latest_path, status=403)

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
