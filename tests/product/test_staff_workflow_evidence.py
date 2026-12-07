"""A signed workflow poll captures quiet records, omissions and restored measurements."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock, SourceInstanceId
from fyralis.objects import SourceReferenceInput
from fyralis.semantic_loop import (
    RunMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.tools import PostgresToolAuthority, canonical_json
from scripts.company_work_preview import FiniteWorkLoop
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records

SOURCE = SourceInstanceId("fyralis:staff-workflow-record:v1")


class _StockState(NoModel):
    def deliberate(self, turn):
        assert turn.mode == RunMode.ASSIMILATE
        (source,) = [
            item
            for item in turn.context.visible_evidence
            if item.handle in turn.context.trigger.evidence_handles
        ]
        (yard_cutoff,) = source.bound_object_handles
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=yard_cutoff,
                    add=(
                        StateEntryAdd(
                            dimension="What is the stock discrepancy at the reviewed cutoff?",
                            statement="Rewa D9 has a ledger-to-count shortage of 14 tonnes.",
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(source.handle,),
                        ),
                    ),
                ),
            ),
        )


def test_quiet_native_record_survives_an_omission_and_restoration(postgres_database_url, tmp_path):
    async def journey(connect):
        daily = deepcopy(_CASES["daily"])
        originals = daily["fresh"]
        originals["physical-survey.csv"][1][-1] = "377"
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=FrozenClock(datetime(2026, 12, 8, 10, tzinfo=UTC)),
            ask_model=_StockState(),
            work_model=NoModel(),
            author_model=NoModel(),
            sources=("company-records",),
            staff=("stores", "ceo"),
            staff_channel="web",
            workflow_evidence_readers=("ceo",),
            staff_workflow_presets={
                "daily": StaffPresetInputs(
                    sources={
                        file: {"artifact_id": file, "resource_id": "company-records"}
                        for file in originals
                    },
                    staff={"stores": "stores"},
                )
            },
        )
        for name, rows in originals.items():
            host.source("company-records", name, records(rows))
        owner = host.principals[host.owner]
        outsider = host.principals["stores"]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == host.principals[IMPORTER],
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(owner, PREVIEW)
        ceo = host.principals["ceo"]
        ceo_grant = grant.model_copy(
            update={"grant_id": "named-ceo", "principal_id": ceo.principal_id}
        )
        authority.put_grant(host.principals[IMPORTER], ceo_grant, expected=None)
        executive = await host.session("ceo", shaurya_workspace=True, company_ask_reader=True)
        signed = await host.session(host.owner, shaurya_workspace=True)
        employee = await host.session("stores", shaurya_workspace=True)
        preview = (await _start(signed, "daily"))["staff_case_preview"]
        subscription = (
            await signed("POST", "/api/work/staff-cases/confirm", {"token": preview["token"]})
        )[0]["subscription_id"]
        cases = host.work.staff_cases
        ledger = host.runtime.evidence

        def admissions(key, reader=owner):
            return {
                item.evidence_id: item
                for document_key in ledger.current_document_keys_by_attribute(
                    owner.tenant_id, SOURCE, "staff_record_key", canonical_json(key)
                )
                if (
                    manifest := ledger.document_manifest(
                        owner.tenant_id, SOURCE, document_key, reader
                    )
                )
                is not None
                for section in manifest.sections
                if (item := ledger.get(owner.tenant_id, section.evidence_id, reader)) is not None
            }

        d9, d8 = ("Rewa", "D9"), ("Rewa", "D8")
        assert not admissions(d9)
        cases.poll(owner)
        assert not cases.cases(owner, subscription), "Quiet records must never issue Work."
        first = admissions(d9)
        (before,) = first.values()
        assert "Ledger less physical count: 0 tonnes" in before.candidate.content
        assert "rows 2, 3, 4, 5" in before.candidate.content
        assert "physical-survey.csv, revision 1, rows 2" in before.candidate.content
        (incomplete,) = admissions(d8).values()
        assert "Reported physical count: unknown" in incomplete.candidate.content
        assert "Ledger less physical count: unknown" in incomplete.candidate.content
        assert not admissions(d9, outsider)
        await executive("GET", f"/api/evidence/{before.evidence_id}")
        await employee("GET", f"/api/evidence/{before.evidence_id}", status=(403, 404))

        ref = SourceReferenceInput(
            source_instance_id=SOURCE,
            namespace="erp.staff-workflow.daily",
            value=canonical_json(
                (
                    host.work.connection_id,
                    (
                        ("company-records", "yard-movements.csv"),
                        ("company-records", "physical-survey.csv"),
                    ),
                    d9,
                )
            ),
        )
        identity = host.runtime.objects.resolve_source_reference(owner.tenant_id, ref, owner)
        assert identity is not None
        cases.poll(owner)
        assert admissions(d9) == first

        movements = originals["yard-movements.csv"]
        host.source(
            "company-records",
            "yard-movements.csv",
            records([movements[0], movements[-1]]),
            expected_revision=1,
        )
        cases.poll(owner)
        (withdrawn,) = (item for key, item in admissions(d9).items() if key not in first)
        assert "no matching row in the current primary export" in withdrawn.candidate.content
        assert "Ledger less physical count: unknown" in withdrawn.candidate.content
        assert not cases.cases(owner, subscription)

        host.source(
            "company-records", "yard-movements.csv", records(movements), expected_revision=2
        )
        survey = originals["physical-survey.csv"]
        survey[1][-1] = "363"
        host.source("company-records", "physical-survey.csv", records(survey), expected_revision=1)
        cases.poll(owner)
        changed = admissions(d9)
        (restored,) = (
            item for key, item in changed.items() if key not in {*first, withdrawn.evidence_id}
        )
        assert "Ledger less physical count: 14 tonnes" in restored.candidate.content
        assert "physical-survey.csv, revision 2, rows 2" in restored.candidate.content
        assert changed[before.evidence_id] == before
        assert (
            host.runtime.objects.resolve_source_reference(owner.tenant_id, ref, owner) == identity
        )

        runtime = host.runtime
        (manifest,) = [
            item
            for key in ledger.current_document_keys_by_attribute(
                owner.tenant_id, SOURCE, "staff_record_key", canonical_json(d9)
            )
            if (item := ledger.document_manifest(owner.tenant_id, SOURCE, key, owner))
            and any(section.evidence_id == restored.evidence_id for section in item.sections)
        ]
        with connect() as conn:
            (event,) = conn.execute(
                "SELECT event_id FROM evidence.document_route_outbox "
                "WHERE tenant_id=%s AND source_instance_id=%s "
                "AND document_key=%s AND revision_key=%s",
                (str(owner.tenant_id), str(SOURCE), manifest.document_key, manifest.revision_key),
            ).fetchone()

        def released():
            with connect() as conn:
                return conn.execute(
                    "SELECT event_id, status, attempts FROM evidence.route_outbox "
                    "WHERE tenant_id=%s AND evidence_id=%s AND semantic_route='assimilate'",
                    (str(owner.tenant_id), str(restored.evidence_id)),
                ).fetchone()

        worker = FiniteWorkLoop(
            host.work, owner, seconds=20, join_timeout=5, document_sources=(SOURCE,)
        )
        (release_documents,) = worker.evidence_polls
        batch = release_documents()
        assert isinstance(batch, tuple) and len(batch) > 1
        assert event in {item.event_id for item in batch}
        ready = released()
        assert ready is not None
        event_id, status, attempts = ready
        assert (status, attempts) == ("pending", 0)
        assert not runtime.document_routes.run_once(
            owner.tenant_id, "stock-route-replay", event_ids=(event,)
        )
        settled = runtime.assimilation.run_frozen_batch(
            owner.tenant_id, owner, "stock-state", (event_id,)
        )
        assert settled.acknowledged and settled.batch.terminal_outcome
        received = settled.batch.terminal_outcome.object_state_receipt
        assert received and any(
            update.object_id == identity.object_id for update in received.updates
        )

        (case,) = cases.cases(owner, subscription)
        (work_id,) = case.work_ids
        for _ in range(12):
            frame = host.work.work.tick(owner, work_id)
            if frame.status == "waiting":
                break
        assert frame.status == "waiting"
        inbox, _ = await employee("GET", "/api/work/web-staff-questions")
        (question,) = inbox["questions"]
        thread = "/api/work/web-staff-questions/" + question["question_id"]
        await employee(
            "POST", thread, {"message_id": "stores-initial", "text": "I suspect a transfer."}
        )
        await employee(
            "POST",
            thread,
            {"message_id": "stores-correction", "text": "The transfer is unverified."},
        )
        cases.poll(owner)
        private = admissions(d9)
        (note,) = (
            item
            for key, item in private.items()
            if key not in changed and "stores-correction" in item.candidate.content
        )
        assert "Earlier staff report by" in note.candidate.content
        assert "Latest staff report by" in note.candidate.content
        assert "stores-correction" in note.candidate.content
        assert "Ledger less physical count: 14 tonnes" in note.candidate.content
        assert note.evidence_id not in admissions(d9, ceo)
        await executive("GET", f"/api/evidence/{note.evidence_id}", status=(403, 404))

        revoked = ceo_grant.model_copy(update={"revoked": True})
        authority.put_grant(host.principals[IMPORTER], revoked, expected=ceo_grant)
        assert not ledger.visible_ids(owner.tenant_id, [before.evidence_id], ceo)
        await executive("GET", f"/api/evidence/{before.evidence_id}", status=(403, 404))
        authority.put_grant(host.principals[IMPORTER], ceo_grant, expected=revoked)
        await executive("GET", f"/api/evidence/{before.evidence_id}")

    with ConnectionPool(postgres_database_url, reset=reset_pool_connection) as pool:
        asyncio.run(journey(pool.connection))
