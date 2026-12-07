"""A same-cutoff replacement cannot be undone by a leased provisional observation."""

import asyncio
from datetime import timedelta
from threading import Event

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app import staff_collections_evidence
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.runtime_settings import RuntimeSettingsService
from fyralis.app.staff_collections_evidence import STAFF_COLLECTIONS_SOURCE
from fyralis.evidence import SemanticRoute
from fyralis.semantic_loop import ObjectLocalStateRevisionSupportMode, RunMode
from fyralis.semantic_loop.tools import (
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import SemanticTurnResponse
from tests.support.shaurya_sunday_records import (
    SUNDAY_CLOCK,
    SUNDAY_CUTOFF,
    accept_sunday_bank,
    sunday_aging_rows,
    sunday_bank_rows,
)
from tests.support.shaurya_tamarind_qualification import (
    AGING,
    AGING_SOURCE,
    BANK,
    BANK_SOURCE,
    CEO,
    DEALER,
    IMPORTER,
    INVOICE,
    LEARNING_SETTINGS,
    NOTES_SOURCE,
    OPENING_CUTOFF,
    OUTSIDER,
    OWNER,
    Clock,
    FixtureAsk,
    activate,
    mount,
    upload,
)
from tests.support.shaurya_three_role_pilot import set_ceo_source_access
from tests.support.staff_workflow_host import TENANT

FINANCE_DIMENSION = "What does the latest reviewed Finance cutoff establish for this invoice?"


class CollectionAssimilation(FixtureAsk):
    def __init__(self, *, pause, entered, resume):
        super().__init__()
        self.pause = pause
        self.entered, self.resume = entered, resume

    def deliberate(self, request):
        assert request.mode == RunMode.ASSIMILATE
        handles = request.context.trigger.evidence_handles
        (source,) = (entry for entry in request.context.visible_evidence if entry.handle in handles)
        if (
            self.pause
            and INVOICE in source.content
            and "Finance coverage is unknown" in source.content
        ):
            self.entered.set()
            assert self.resume.wait(timeout=15), "The concurrent signed import did not finish"
        (invoice,) = source.bound_object_handles
        current = [
            entry
            for state in request.object_local_states
            if state.object_handle == invoice
            for entry in state.entries
            if entry.dimension == FINANCE_DIMENSION
        ]
        answer = {
            "statement": source.content,
            "epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT,
            "basis_evidence_handles": (source.handle,),
        }
        if current:
            (entry,) = current
            update = UpdateObjectStateCall(
                object=invoice,
                revise=(
                    StateEntryRevision(
                        entry=entry.entry,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        **answer,
                    ),
                ),
            )
        else:
            update = UpdateObjectStateCall(
                object=invoice,
                add=(StateEntryAdd(dimension=FINANCE_DIMENSION, **answer),),
            )
        return SemanticTurnResponse(calls=(update,))


@pytest.mark.parametrize("prior", ["retry", "in-flight", "legacy-retry"])
def test_same_cutoff_replacement_blocks_stale_publication_without_hiding_other_invoice_history(
    postgres_database_url, tmp_path, monkeypatch, prior
):
    async def journey(connect):
        clock = Clock()
        settings = RuntimeSettingsService(
            tmp_path / "settings.json", TENANT, lambda _: False, defaults=LEARNING_SETTINGS
        )
        entered, resume = Event(), Event()
        model = CollectionAssimilation(pause=prior == "in-flight", entered=entered, resume=resume)
        host = mount(connect, tmp_path, model, clock, settings=settings)
        set_ceo_source_access(host, connect, (AGING_SOURCE, BANK_SOURCE, NOTES_SOURCE))
        principal = host.principals[OWNER]
        ceo = await host.session(CEO, shaurya_workspace=True)
        outsider = await host.session(OUTSIDER, shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        finance = await host.session(OWNER, shaurya_workspace=True)
        cases, runtime = host.work.staff_cases, host.runtime
        tenant, ledger = principal.tenant_id, runtime.evidence
        (tamarind,) = sunday_aging_rows()
        juniper = {**tamarind, "account": "Juniper", "bill": "J-182"}
        await upload(
            host,
            importer,
            AGING_SOURCE,
            AGING,
            [{**row, "reporting_cutoff": OPENING_CUTOFF} for row in (tamarind, juniper)],
        )
        await upload(
            host,
            importer,
            BANK_SOURCE,
            BANK,
            [
                {**row, "reporting_cutoff": OPENING_CUTOFF, "posted_at": ""}
                for row in sunday_bank_rows(matched=False)
            ],
        )
        await activate(finance)
        cases.poll(principal)
        opening = cases.collection_evidence.current(principal, DEALER, INVOICE)
        other_opening = cases.collection_evidence.current(principal, "Juniper", "J-182")
        opening_id = opening.sections[0].evidence_id

        def release(manifest):
            with connect() as connection:
                (event_id,) = connection.execute(
                    "SELECT event_id FROM evidence.document_route_outbox WHERE "
                    "tenant_id=%s AND source_instance_id=%s "
                    "AND document_key=%s AND revision_key=%s",
                    (
                        str(tenant),
                        str(STAFF_COLLECTIONS_SOURCE),
                        manifest.document_key,
                        manifest.revision_key,
                    ),
                ).fetchone()
            return runtime.document_routes.run_once(tenant, "release", event_ids=(event_id,))

        def assimilate(worker="current-finance"):
            return runtime.assimilation.run_once(
                tenant,
                principal,
                worker,
                limit=1,
                source_instance_id=STAFF_COLLECTIONS_SOURCE,
            )

        def assert_completed(outcomes, evidence_id):
            (outcome,) = outcomes
            assert outcome.acknowledged and outcome.job.evidence_id == evidence_id, outcome
            assert outcome.job.status == "complete", outcome

        assert release(opening)
        assert_completed(assimilate(), opening_id)
        assert release(other_opening)
        assert_completed(assimilate(), other_opening.sections[0].evidence_id)
        clock.set(SUNDAY_CLOCK)
        await upload(host, importer, AGING_SOURCE, AGING, [tamarind, juniper], 1)
        with monkeypatch.context() as previous:
            if prior == "legacy-retry":
                publish = staff_collections_evidence.publish_staff_observation

                def without_routing_order(*args, attributes, **kwargs):
                    if INVOICE not in kwargs["name"]:
                        return publish(*args, attributes=attributes, **kwargs)
                    legacy = tuple(
                        item for item in attributes if not item[0].startswith("route_ordering_")
                    )
                    return publish(*args, attributes=legacy, **kwargs)

                previous.setattr(
                    staff_collections_evidence, "publish_staff_observation", without_routing_order
                )
            cases.poll(principal)
        provisional = cases.collection_evidence.current(principal, DEALER, INVOICE)
        other_provisional = cases.collection_evidence.current(principal, "Juniper", "J-182")
        old_id = provisional.sections[0].evidence_id
        old_read, _ = await ceo("GET", f"/api/evidence/{old_id}")
        assert "Finance coverage is unknown" in old_read["content"]

        assert release(provisional)
        lease = clock.now() + timedelta(minutes=1)
        earlier = None
        earlier_outcome = None
        held = None
        if prior == "in-flight":
            earlier = asyncio.create_task(asyncio.to_thread(assimilate, "older-running"))
        else:
            (held,) = ledger.claim_outbox(
                tenant,
                "older-retry",
                1,
                lease,
                semantic_route=SemanticRoute.ASSIMILATE,
                source_instance_id=STAFF_COLLECTIONS_SOURCE,
                source_principal=principal,
            )
            assert held.evidence_id == old_id

        try:
            if earlier is not None:
                assert await asyncio.to_thread(entered.wait, 15)
            bank = await accept_sunday_bank(host, importer, matched=False)
            cases.poll(principal)
            newest = cases.collection_evidence.current(principal, DEALER, INVOICE)
            other = cases.collection_evidence.current(principal, "Juniper", "J-182")
            assert not release(newest), "The same invoice still has an unsettled predecessor"
            assert release(other_provisional)
            assert not assimilate()
            assert release(other)
            assert_completed(assimilate(), other.sections[0].evidence_id)
            assert not assimilate()
        finally:
            resume.set()
            if earlier is not None:
                earlier_outcome = await earlier
        if held is not None:
            ledger.release_outbox_batch(tenant, (held.event_id,), "older-retry")
        if earlier_outcome is None or not earlier_outcome[0].acknowledged:
            assert not release(newest)
            assert_completed(assimilate(), old_id)
        else:
            assert_completed(earlier_outcome, old_id)

        current_id = newest.sections[0].evidence_id
        other_id = other.sections[0].evidence_id
        assert release(newest)
        assert_completed(assimilate(), current_id)
        assert not release(provisional) and not assimilate()
        await ceo("GET", f"/api/evidence/{opening_id}")
        assert (await ceo("GET", f"/api/evidence/{old_id}"))[0] == old_read
        await ceo("GET", f"/api/evidence/{other_id}")
        await outsider("GET", f"/api/evidence/{other_id}", status=(403, 404))
        await outsider("GET", f"/api/evidence/{current_id}", status=(403, 404))
        current, _ = await ceo("GET", f"/api/evidence/{current_id}")
        assert f"Matched Finance reporting cutoff: {SUNDAY_CUTOFF}" in current["content"]
        assert bank["evidence_id"] in current["content"]
        with connect() as connection:
            states = connection.execute(
                "SELECT basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND dimension=%s AND entry_id IN ("
                "SELECT entry_id FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND %s=ANY(basis_evidence_ids)) ORDER BY entry_version",
                (str(tenant), FINANCE_DIMENSION, str(tenant), str(opening_id)),
            ).fetchall()
        assert states == [([opening_id],), ([old_id],), ([current_id],)]
        assert cases.collection_evidence.current(principal, DEALER, INVOICE) == newest

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=6, reset=reset_pool_connection
    ) as pool:
        asyncio.run(journey(pool.connection))
