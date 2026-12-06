"""Publish approved Collections facts through the signed staff-workflow lifecycle."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_collections_evidence import staff_collection_reference
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import BootstrapMode, SearchAnchorSet, SearchRequest
from fyralis.semantic_loop import (
    RunMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateConflict
from fyralis.tools import PostgresToolAuthority, ToolConnection
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records


class _InvoiceState(NoModel):
    def deliberate(self, turn):
        assert turn.mode == RunMode.ASSIMILATE
        (source,) = [
            item
            for item in turn.context.visible_evidence
            if item.handle in turn.context.trigger.evidence_handles
        ]
        (invoice,) = source.bound_object_handles
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=invoice,
                    add=(
                        StateEntryAdd(
                            dimension="What is the posted overdue balance?",
                            statement="Tamarind T-940 has an overdue balance of NPR 1450000.",
                            epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                            basis_evidence_handles=(source.handle,),
                        ),
                    ),
                ),
            )
        )


def test_accepted_collections_rows_publish_once_and_keep_authorized_history(
    postgres_database_url,
    tmp_path,
):
    async def journey(connect):
        example = deepcopy(_CASES["collections"])
        tables = example["fresh"]
        tables["aged-bills.csv"].append(["Tamarind", "T-940", "1760000", "55", "sales"])
        tables["bank-allocations.csv"].append(["Tamarind", "T-940", "TR-60", "210000", "NPR"])
        clock = FrozenClock(datetime(2026, 12, 8, 10, tzinfo=UTC))
        roles = {"aged-bills.csv": "aging", "bank-allocations.csv": "bank"}

        def mount():
            return mount_staff_workflow_host(
                connect,
                tmp_path,
                clock=clock,
                ask_model=_InvoiceState(),
                work_model=NoModel(),
                author_model=NoModel(),
                sources=tuple(roles.values()),
                staff=("sales", "ceo", "outside"),
                staff_channel="web",
                workflow_evidence_readers=("ceo",),
                staff_workflow_presets={
                    "collections": StaffPresetInputs(
                        sources={
                            file: {"artifact_id": file, "resource_id": scope}
                            for file, scope in roles.items()
                        },
                        staff={"sales": "sales"},
                    )
                },
            )

        host = mount()
        owner = host.principals[host.owner]
        outsider = host.principals["outside"]
        ceo = host.principals["ceo"]
        manager = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == manager,
            publication_fence=host.work.authority.publication_fence,
        )
        base_grant = authority.grant(owner, PREVIEW)
        ceo_grant = base_grant.model_copy(
            update={
                "grant_id": "named-ceo",
                "principal_id": ceo.principal_id,
                "resource_ids": frozenset(roles.values()),
            }
        )
        authority.put_grant(manager, ceo_grant, expected=None)
        ceo_browser = await host.session("ceo", shaurya_workspace=True, company_ask_reader=True)
        outsider_browser = await host.session("outside", shaurya_workspace=True)
        for name, table in tables.items():
            host.source(roles[name], name, records(table))
        browser = await host.session(host.owner, shaurya_workspace=True)
        preview = (await _start(browser, "collections"))["staff_case_preview"]
        subscription = (
            await browser(
                "POST",
                "/api/work/staff-cases/confirm",
                {
                    "token": preview["token"],
                },
            )
        )[0]["subscription_id"]
        active_page = "/api/work/staff-cases/workspace/collections?" + urlencode(
            {
                "subscription_id": subscription,
            }
        )
        ledger = host.runtime.evidence

        def current():
            return host.work.staff_cases.collection_evidence.current(owner, "Tamarind", "T-940")

        assert current() is None
        host.work.staff_cases.poll(owner)
        rows = (await browser("GET", active_page))[0]["domain"]["records"]
        row = next(item for item in rows if item["key"] == ["Tamarind", "T-940"])
        assert row["in_current_cohort"]
        first = current()
        assert first is not None
        (section,) = first.sections
        item = ledger.get(owner.tenant_id, section.evidence_id, owner)
        assert "NPR 1550000" in item.candidate.content
        for ref in row["source_refs"]:
            assert ref["artifact_id"] in item.candidate.content
            assert ref["evidence_id"] in item.candidate.content
            assert f"rows {', '.join(map(str, ref['row_numbers']))}" in item.candidate.content
        assert ledger.get(owner.tenant_id, section.evidence_id, outsider) is None
        reference = staff_collection_reference("Tamarind", "T-940")
        assert (
            host.runtime.objects.resolve_source_reference(
                owner.tenant_id,
                reference,
                owner,
            ).canonical_name
            == "Invoice T-940 for Tamarind in NPR"
        )
        assert (
            host.runtime.objects.resolve_source_reference(
                owner.tenant_id,
                reference,
                outsider,
            )
            is None
        )

        recovered = mount()
        recovered.work.staff_cases.poll(owner)
        replayed = recovered.work.staff_cases.collection_evidence.current(
            owner, "Tamarind", "T-940"
        )
        assert replayed == first
        tables["bank-allocations.csv"].append(["Tamarind", "T-940", "TR-61", "100000", "NPR"])
        host.source(
            "bank",
            "bank-allocations.csv",
            records(tables["bank-allocations.csv"]),
            expected_revision=1,
        )
        host.work.staff_cases.poll(owner)
        changed = current()
        assert changed.revision_key != first.revision_key
        latest = ledger.get(owner.tenant_id, changed.sections[0].evidence_id, owner)
        assert "NPR 1450000" in latest.candidate.content
        assert "bank-allocations.csv, revision 2" in latest.candidate.content
        assert ledger.get(owner.tenant_id, section.evidence_id, owner) == item

        # Both signed CEO access and Search require current authority on both originals.
        evidence_path = f"/api/evidence/{latest.evidence_id}"
        await ceo_browser("GET", evidence_path)
        await outsider_browser("GET", evidence_path, status=(403, 404))
        await ceo_browser("GET", active_page, status=403)

        runtime = host.runtime

        def found(principal, snapshot):
            searched = runtime.retrieval.search(
                principal.tenant_id,
                principal,
                SearchRequest(
                    questions=("Tamarind T-940 overdue balance",),
                    snapshot=snapshot,
                    anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
                ),
            )
            exposed = runtime.retrieval.expose(principal.tenant_id, principal, searched.results)
            return {record.evidence_id for record in exposed.evidence}

        ceo_snapshot = runtime.retrieval.freeze_snapshot(ceo.tenant_id, ceo, RunId("ceo-search"))
        assert latest.evidence_id in found(ceo, ceo_snapshot)
        outside_snapshot = runtime.retrieval.freeze_snapshot(
            outsider.tenant_id,
            outsider,
            RunId("outside-search"),
        )
        assert latest.evidence_id not in found(outsider, outside_snapshot)

        # The ordinary document route releases exactly one committed observation.
        with connect() as conn:
            (event_id,) = conn.execute(
                "SELECT event_id FROM evidence.document_route_outbox "
                "WHERE tenant_id=%s AND document_key=%s AND revision_key=%s",
                (str(owner.tenant_id), changed.document_key, changed.revision_key),
            ).fetchone()
        assert runtime.document_routes.run_once(
            owner.tenant_id, "collections", event_ids=(event_id,)
        )
        assert not runtime.document_routes.run_once(
            owner.tenant_id,
            "collections-replay",
            event_ids=(event_id,),
        )
        (run,) = runtime.assimilation.run_once(
            owner.tenant_id,
            owner,
            "collections-state",
            limit=1,
            source_instance_id=changed.source_instance_id,
        )
        assert run.job.evidence_id == latest.evidence_id and run.acknowledged
        assert run.job.terminal_outcome.object_state_receipt
        invoice = runtime.objects.resolve_source_reference(owner.tenant_id, reference, owner)

        def state_entries():
            snapshot = runtime.retrieval.freeze_snapshot(
                owner.tenant_id, owner, RunId("state-read")
            )
            loaded = runtime.object_states.load(
                owner.tenant_id, owner, snapshot, (invoice.object_id,)
            )
            return [
                entry
                for target in loaded.targets
                if target.current
                for entry in target.current.active_entries
            ]

        (entry,) = state_entries()
        assert entry.basis_evidence_ids == (latest.evidence_id,)
        answer, _ = await browser(
            "POST",
            "/api/ask",
            {
                "request_id": "accepted-collections-state",
                "question": "What is the posted overdue balance?",
                "state_entry_version_id": entry.entry_version_id,
            },
        )
        assert answer["status"] == "completed", answer
        assert latest.evidence_id in {
            citation["evidence_id"]
            for segment in answer["segments"]
            for citation in segment["citations"]
        }

        one_source = ceo_grant.model_copy(update={"resource_ids": frozenset({"aging"})})
        authority.put_grant(manager, one_source, expected=ceo_grant)
        await ceo_browser("GET", evidence_path, status=(403, 404))
        assert latest.evidence_id not in found(ceo, ceo_snapshot)

        alternate = ToolConnection(
            tenant_id=owner.tenant_id,
            connection_id="separate-installation",
            provider="local_workspace",
            actor_id=manager.principal_id,
            generation=1,
        )
        authority.put_connection(manager, alternate)
        wrong_connection = ceo_grant.model_copy(update={"connection_id": alternate.connection_id})
        authority.put_grant(manager, wrong_connection, expected=one_source)
        await ceo_browser("GET", evidence_path, status=(403, 404))
        assert latest.evidence_id not in found(ceo, ceo_snapshot)
        authority.put_grant(manager, ceo_grant, expected=wrong_connection)
        await ceo_browser("GET", evidence_path)
        assert latest.evidence_id in found(ceo, ceo_snapshot)

        authority.put_grant(
            manager, base_grant.model_copy(update={"revoked": True}), expected=base_grant
        )
        assert ledger.get(owner.tenant_id, section.evidence_id, owner) is None
        assert ledger.get(owner.tenant_id, latest.evidence_id, owner) is None
        with pytest.raises(ObjectLocalStateConflict, match="identity is inaccessible"):
            state_entries()
        denied, _ = await browser("GET", "/api/ask/" + answer["conversation_id"], status=422)
        assert denied == {"error": "answer_unavailable"}

    with ConnectionPool(postgres_database_url, reset=reset_pool_connection) as pool:
        asyncio.run(journey(pool.connection))
