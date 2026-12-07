"""Accepted staff originals advance an existing investigation through normal polling."""

import asyncio

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import (
    AssimilationSettings,
    AutomationSettings,
    RuntimeSettings,
    RuntimeSettingsService,
)
from fyralis.app.staff_collections_evidence import (
    STAFF_COLLECTIONS_SOURCE,
    staff_collection_reference,
)
from fyralis.semantic_loop import LearningDiscoveryOutput, LearningProposal, LearningSeedProposal
from fyralis.workflows import workflow_digest
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from scripts.company_work_preview import FiniteWorkLoop
from tests.support.semantic_loop_scientific_learning import ScientificModel
from tests.support.shaurya_tamarind_qualification import (
    DEALER,
    FRIDAY_CUTOFF,
    INVOICE,
    OPENING_CUTOFF,
    OWNER,
    Clock,
    FixtureAsk,
    activate,
    mount,
    publish_finance,
)
from tests.support.staff_workflow_host import IMPORTER, TENANT


class ScheduledLearning(ScientificModel):
    question = "Can Finance verify how the overdue balance changed at the current reporting cutoff?"

    def discover_learning(self, request):
        self.discovery_requests.append(request)
        prior = next(iter(request.resumable_investigations), None)
        return LearningDiscoveryOutput(
            seeds=(
                LearningSeedProposal(
                    ordinal=1,
                    hypothesis=prior.question if prior else self.question,
                    why_useful="A new dated Finance export can change the outstanding balance.",
                    focus_object_ids=prior.focus_object_ids
                    if prior
                    else tuple({item.object_id for item in request.frontier_entries}),
                    source_entry_version_ids=tuple(
                        item.entry_version_id for item in request.frontier_entries
                    ),
                    resume_investigation_id=prior.investigation_id if prior else None,
                ),
            )
        )

    def _scientific_output(self, request):
        self.hypothesis_requests.append(request)
        continued = request.investigation is not None
        return fixture_output(
            request,
            decision="investigation",
            grounding_trajectory_ids=tuple(t.trajectory_id for t in request.trajectories),
            basis_entry_version_ids=tuple(
                {
                    entry.entry_version_id
                    for trajectory in request.trajectories
                    for entry in trajectory.entries
                }
            ),
            proposal=LearningProposal(
                text=self.question,
                resolution_test=(
                    "Review the newly accepted allocation and its aging reconciliation."
                    if continued
                    else "Obtain the next matched aging and bank export."
                ),
            ),
            reason=(
                "The later accepted posting is available for review."
                if continued
                else "The accepted opening balance establishes the amount then outstanding."
            ),
        )


def test_finite_workers_reconsider_same_investigation_after_signed_export(
    postgres_database_url, tmp_path
):
    async def journey(connect):
        schedule = AutomationSettings(
            enabled=True,
            run_work=False,
            learning_every_batches=1,
            poll_seconds=0.1,
            lifetime_seconds=120,
        )
        settings = RuntimeSettingsService(
            tmp_path / "runtime.json",
            TENANT,
            lambda _: False,
            defaults=RuntimeSettings(
                automation=schedule,
                assimilation=AssimilationSettings(batch_size=1),
            ),
        )
        model, clock = ScheduledLearning(), Clock()
        host = mount(connect, tmp_path / "company", FixtureAsk(), clock, model, settings)
        runtime = host.runtime
        owner = host.principals[OWNER]
        company = host.policies[OWNER].capability_provider_object_id
        finance, importer = [
            await host.session(role, shaurya_workspace=True) for role in (OWNER, IMPORTER)
        ]
        await publish_finance(host, importer, OPENING_CUTOFF)
        await activate(finance)

        def admit_assimilation(principal, source):
            assert (principal, source) == (owner, STAFF_COLLECTIONS_SOURCE)

        def deny_learning(principal):
            assert principal == owner
            raise PermissionError("Reviewed stage proof or allowance unavailable")

        def admit_learning(principal):
            assert principal == owner

        work = FiniteWorkLoop(
            host.work,
            owner,
            seconds=120,
            join_timeout=20,
            document_sources=(STAFF_COLLECTIONS_SOURCE,),
            assimilation_admission=admit_assimilation,
        )
        denied = PilotAutomationLoop(
            runtime,
            owner,
            schedule,
            authorized=True,
            record=lambda _: None,
            learning_owner_object_id=company,
            learning_admission=deny_learning,
        )
        reports = []
        learning = PilotAutomationLoop(
            runtime,
            owner,
            schedule,
            authorized=True,
            record=reports.append,
            learning_owner_object_id=company,
            learning_admission=admit_learning,
        )

        async def completed(count):
            async with asyncio.timeout(45):
                while True:
                    assert learning.last["status"] not in {"failed", "needs_attention"}, (
                        learning.last
                    )
                    for report in reports:
                        result = report.get("learning", {})
                        if (
                            result.get("status") == "completed"
                            and result["through_batch_count"] == count
                        ):
                            return result
                    await asyncio.sleep(0.1)

        work.start()
        try:
            async with asyncio.timeout(20):
                while True:
                    with connect() as connection:
                        ready = connection.execute(
                            "SELECT 1 FROM workflow_assimilation.learning_pending_receipts "
                            "WHERE tenant_id=%s AND principal_digest=%s",
                            (owner.tenant_id, workflow_digest(owner)),
                        ).fetchone()
                    if ready:
                        break
                    await asyncio.sleep(0.1)
            denied.start()
            try:
                async with asyncio.timeout(5):
                    while denied.last["status"] != "failed":
                        await asyncio.sleep(0.05)
                assert denied.last["error"] == "PermissionError"
                assert not model.discovery_requests
                with connect() as connection:
                    pending = connection.execute(
                        "SELECT 1 FROM workflow_assimilation.learning_pending_receipts "
                        "WHERE tenant_id=%s AND principal_digest=%s",
                        (owner.tenant_id, workflow_digest(owner)),
                    ).fetchone()
                assert pending == ready
            finally:
                denied.close()

            learning.start()
            first = await completed(1)
            assert first["fallback_owner_object_id"] == company
            (opened,) = first["seed_outcomes"]
            (inquiry_id,) = opened["investigation_ids"]
            (prior,) = runtime.investigations.read_current(owner, (inquiry_id,))
            assert prior.status == "open"

            clock.set("2026-12-11T17:10:00+05:45")
            await publish_finance(host, importer, FRIDAY_CUTOFF, revision=1, paid=True)
            second = await completed(2)
            (reconsidered,) = second["seed_outcomes"]
            assert reconsidered["investigation_ids"] == [inquiry_id]
            (current,) = runtime.investigations.read_current(owner, (inquiry_id,))
            assert current.question == prior.question and current != prior
            invoice = runtime.objects.resolve_source_reference(
                owner.tenant_id,
                staff_collection_reference(DEALER, INVOICE),
                owner,
            )
            resumed = model.discovery_requests[-1].resumable_investigations
            assert invoice and any(
                item.investigation_id == inquiry_id and invoice.object_id in item.focus_object_ids
                for item in resumed
            )
        finally:
            learning.close()
            work.close()

    with ConnectionPool(postgres_database_url, reset=reset_pool_connection) as pool:
        asyncio.run(journey(pool.connection))
