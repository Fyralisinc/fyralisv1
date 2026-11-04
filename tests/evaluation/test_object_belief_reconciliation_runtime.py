from collections.abc import Callable
from datetime import datetime

from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    InvestigateCall,
    InvestigationAssessment,
    InvestigationDurability,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationSemanticModel,
    RemovedBelief,
    ResolveInvestigationCall,
    RunCapability,
    SemanticDisposition,
    SemanticLoop,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryRevision,
    StateEntrySupport,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis_evaluation.companyyear import _companyyear_access_scope_digest, _state_meanings_at
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.evaluation_state_only_normal_assimilation import _state_only_request


class _UnexpectedFallback:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        raise AssertionError(f"reconciliation turn used fallback: {request.semantic_run_id}")


class _LifecycleReviewFallback:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        state = request.object_local_states[0]
        entry = state.entries[0]
        trigger = request.context.trigger.evidence_handles[0]
        content = next(
            item.content for item in request.context.visible_evidence if item.handle == trigger
        )
        if content == "Independent deployment review confirms Orion rollout is queued.":
            call = UpdateObjectStateCall(
                object=state.object_handle,
                support=(
                    StateEntrySupport(
                        entry=entry.entry,
                        evidence_handle=trigger,
                        reason="Independent trigger confirms the same queued rollout condition.",
                    ),
                ),
            )
        elif content == "Orion rollout is blocked by security review.":
            call = UpdateObjectStateCall(
                object=state.object_handle,
                revise=(
                    StateEntryRevision(
                        entry=entry.entry,
                        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                        statement="Orion rollout is blocked by security review.",
                        basis_evidence_handles=(trigger,),
                    ),
                ),
            )
        elif content == "Orion rollout was canceled.":
            call = UpdateObjectStateCall(
                object=state.object_handle,
                close=(
                    StateEntryClosure(
                        entry=entry.entry,
                        disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                        reason=(
                            "Orion rollout was canceled, so the Orion rollout execution belief "
                            "ended."
                        ),
                        basis_evidence_handles=(trigger,),
                    ),
                ),
            )
        else:
            raise AssertionError(f"unexpected direct-review fixture: {content}")
        return SemanticTurnResponse(calls=(call,))


class _WrongOwnerReviewFallback:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        trigger = request.context.trigger.evidence_handles[0]
        objects = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        wrong = next(
            item for item in request.object_local_states if item.write_scope == "affected_existing"
        )
        return SemanticTurnResponse(
            calls=(
                UpdateObjectStateCall(
                    object=wrong.object_handle,
                    close=(
                        StateEntryClosure(
                            entry=wrong.entries[0].entry,
                            disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                            reason="Acme's Orion status was attached to the wrong Object.",
                            basis_evidence_handles=(trigger,),
                        ),
                    ),
                ),
                UpdateObjectStateCall(
                    object=objects["Orion"],
                    add=(
                        StateEntryAdd(
                            dimension="execution status",
                            statement="Orion is blocked pending Security approval.",
                            basis_evidence_handles=(trigger,),
                        ),
                    ),
                ),
            )
        )


class _LifecycleReconciler:
    def __init__(self) -> None:
        self.requests: list[BeliefReconciliationRequest] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        self.requests.append(request)
        trigger = request.trigger_evidence_handles[0]
        content = next(item.content for item in request.evidence if item.handle == trigger)
        target = request.objects[0]
        assert target.canonical_name == "Orion"

        if content == "Orion rollout is queued.":
            assert target.beliefs == ()
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="rollout execution",
                                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                statement="Orion rollout is queued.",
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                ),
            )
        if content == "Independent deployment review confirms Orion rollout is queued.":
            belief = target.beliefs[0]
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=belief.belief,
                                topic=belief.topic,
                                lifecycle=None,
                                statement=belief.statement,
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                ),
            )
        if content == "Orion rollout is blocked by security review.":
            belief = target.beliefs[0]
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=belief.belief,
                                topic=belief.topic,
                                lifecycle=None,
                                statement="Orion rollout is blocked by security review.",
                                retains_existing_meaning=False,
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                ),
            )
        if content == "Orion rollout was canceled.":
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        remove=(
                            RemovedBelief(
                                belief=target.beliefs[0].belief,
                                disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                                reason=(
                                    "Orion rollout was canceled, so the Orion rollout execution "
                                    "belief ended."
                                ),
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                ),
            )
        if content == "Orion published its weekly newsletter.":
            assert target.beliefs == ()
            return BeliefReconciliationOutput(no_change_evidence_handles=(trigger,))
        raise AssertionError(f"unexpected reconciliation fixture: {content}")


class _InvestigationReconciler:
    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        trigger = request.trigger_evidence_handles[0]
        content = next(item.content for item in request.evidence if item.handle == trigger)
        target = request.objects[0]
        if content == "Orion may corrupt records above 50k concurrent writes.":
            assert request.activated_investigations == ()
            assert request.remaining_search_rounds == 2
            assert SemanticToolName.SEARCH_MEMORY in request.allowed_tools
            assert SemanticToolName.OPEN_INVESTIGATION in request.allowed_tools
            return BeliefReconciliationOutput(
                open_investigations=(
                    InvestigateCall(
                        focus_objects=(target.object,),
                        question="Will Orion corrupt records above 50k concurrent writes?",
                        materiality=(
                            "Record corruption would make the planned Orion scale unsafe."
                        ),
                        resolution_need=(
                            "An Orion load test showing whether records corrupt above 50k "
                            "concurrent writes."
                        ),
                        seed_evidence_handles=(trigger,),
                    ),
                ),
                investigation_assessment=InvestigationAssessment(
                    disposition="open",
                    reason="The possible corruption threshold requires a specific load test.",
                ),
                no_change_evidence_handles=(trigger,),
            )
        if content == "Orion load testing confirms record corruption above 50k concurrent writes.":
            investigation = request.activated_investigations[0]
            assert investigation.focus_object_handles == (target.object,)
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=target.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="write-capacity integrity risk",
                                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                                statement=("Orion corrupts records above 50k concurrent writes."),
                                admission_path="new_consequence",
                                consequence=(
                                    "The confirmed integrity limit makes planned Orion scale "
                                    "unsafe."
                                ),
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                ),
                investigation_decisions=(
                    ResolveInvestigationCall(
                        investigation=investigation.handle,
                        reason="The authoritative load test resolves the corruption question.",
                        evidence_handles=(trigger,),
                        durability=InvestigationDurability.REUSABLE_STRUCTURE,
                    ),
                ),
                investigation_assessment=InvestigationAssessment(
                    disposition="covered_existing",
                    reason="The activated Investigation already covers the corruption question.",
                    covered_investigation=investigation.handle,
                ),
            )
        raise AssertionError(f"unexpected Investigation fixture: {content}")


class _WrongOwnerRepairReconciler:
    def __init__(self) -> None:
        self.requests: list[BeliefReconciliationRequest] = []

    def reconcile_beliefs(self, request: BeliefReconciliationRequest) -> BeliefReconciliationOutput:
        self.requests.append(request)
        trigger = request.trigger_evidence_handles[0]
        content = next(item.content for item in request.evidence if item.handle == trigger)
        targets = {item.canonical_name: item for item in request.objects}
        if content == "The Acme record incorrectly carries Orion's blocked status.":
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=targets["Acme"].object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="execution status",
                                statement=(
                                    "Acme currently records Orion as blocked pending Security "
                                    "approval."
                                ),
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                )
            )
        if content == "Security confirms Orion remains blocked pending approval.":
            wrong = targets["Acme"]
            correct = targets["Orion"]
            assert wrong.write_scope == "referenced_close_only"
            assert correct.write_scope == "direct"
            assert len(wrong.beliefs) == 1
            assert wrong.beliefs[0].basis_evidence_handles
            basis_contents = {
                item.content
                for item in request.evidence
                if item.handle in wrong.beliefs[0].basis_evidence_handles
            }
            assert basis_contents == {"The Acme record incorrectly carries Orion's blocked status."}
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=wrong.object,
                        remove=(
                            RemovedBelief(
                                belief=wrong.beliefs[0].belief,
                                disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
                                reason="Acme's Orion status was attached to the wrong Object.",
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                    ReconciledObject(
                        object=correct.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=None,
                                topic="execution status",
                                statement="Orion is blocked pending Security approval.",
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                )
            )
        raise AssertionError(f"unexpected wrong-owner repair fixture: {content}")


def test_composed_runtime_selects_declarative_reconciliation_and_replays_without_a_call(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    viewer = principal(tenant)
    orion = register_object(registry, tenant, "Orion", "composed-reconciliation-orion")
    evidence = commit_evidence(
        ledger,
        tenant,
        source="composed-reconciliation-source",
        item="event",
        content="Orion rollout is queued.",
        attributes=(("native_signal_type", "monitoring.event.text"),),
    )
    bind_objects(registry, evidence, (orion,), viewer)
    reconciler = _LifecycleReconciler()
    application = compose_runtime(
        connection_factory,
        _UnexpectedFallback(),
        clock=FrozenClock(instant),
        belief_reconciliation_model=reconciler,
    )
    request = _state_only_request(
        application.retrieval,
        viewer,
        "composed-reconciliation-run",
        (evidence,),
    )

    outcome = application.semantic_loop.run(request)
    replay = application.semantic_loop.run(request)

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert replay == outcome.model_copy(update={"replayed": True})
    assert len(reconciler.requests) == 1
    assert _state_meanings_at(
        connection_factory,
        tenant,
        _companyyear_access_scope_digest(viewer),
        instant,
    ) == ("Orion rollout is queued.",)


def test_reconciliation_hydrates_referenced_basis_and_repairs_wrong_owner(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    acme = register_object(registry, tenant, "Acme", "reconciliation-repair-acme")
    orion = register_object(registry, tenant, "Orion", "reconciliation-repair-orion")
    evidence = (
        commit_evidence(
            ledger,
            tenant,
            source="reconciliation-repair-report",
            item="wrong-owner",
            content="The Acme record incorrectly carries Orion's blocked status.",
            attributes=(("native_signal_type", "logging.search_event._raw"),),
        ),
        commit_evidence(
            ledger,
            tenant,
            source="reconciliation-repair-security",
            item="authoritative-status",
            content="Security confirms Orion remains blocked pending approval.",
            attributes=(("native_signal_type", "monitoring.event.text"),),
        ),
    )
    bind_objects(registry, evidence[0], (acme, orion), viewer)
    bind_objects(registry, evidence[1], (orion,), viewer)
    reconciler = _WrongOwnerRepairReconciler()
    fallback = _WrongOwnerReviewFallback()

    for ordinal, item in enumerate(evidence, start=1):
        request = _state_only_request(
            retrieval,
            viewer,
            f"reconciliation-wrong-owner-{ordinal}",
            (item,),
        )
        outcome = SemanticLoop(
            ReconciliationSemanticModel(reconciler, fallback),
            retrieval,
            retrieval,
            TrustedAdmission(ledger, registry),
            None,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            object_state_store=PostgresObjectLocalStateStore(
                connection_factory,
                clock=FrozenClock(instant),
            ),
            evidence_hydrator=retrieval,
        ).run(request)
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES

    assert len(reconciler.requests) == 1
    assert len(fallback.requests) == 1
    assert fallback.requests[0].required_state_review_entry_handles
    with connection_factory() as connection:
        active = connection.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (object_id) object_id, active_entry_version_ids
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                ORDER BY object_id, state_version DESC
            )
            SELECT object.canonical_name, entry.statement
            FROM latest
            JOIN objects.objects AS object
              ON object.tenant_id = %s AND object.object_id = latest.object_id
            CROSS JOIN LATERAL unnest(latest.active_entry_version_ids) active(entry_version_id)
            JOIN semantic_runs.object_local_state_entry_versions AS entry
              ON entry.tenant_id = %s AND entry.entry_version_id = active.entry_version_id
            ORDER BY object.canonical_name, entry.statement
            """,
            (str(tenant), str(tenant), str(tenant)),
        ).fetchall()
    assert active == [("Orion", "Orion is blocked pending Security approval.")]


def test_reconciliation_runs_through_postgres_state_restart_and_replay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    orion = register_object(registry, tenant, "Orion", "reconciliation-runtime-orion")

    contents = (
        "Orion rollout is queued.",
        "Independent deployment review confirms Orion rollout is queued.",
        "Orion rollout is blocked by security review.",
        "Orion rollout was canceled.",
        "Orion published its weekly newsletter.",
    )
    evidence = tuple(
        commit_evidence(
            ledger,
            tenant,
            source=f"reconciliation-runtime-source-{ordinal}",
            item="event",
            content=content,
            attributes=(
                (
                    "native_signal_type",
                    "monitoring.event.text",
                ),
            ),
        )
        for ordinal, content in enumerate(contents, start=1)
    )
    for item in evidence:
        bind_objects(registry, item, (orion,), viewer)

    outcomes = []
    fallbacks: list[_LifecycleReviewFallback] = []
    first_request = None
    for ordinal, item in enumerate(evidence, start=1):
        reconciler = _LifecycleReconciler()
        fallback = _LifecycleReviewFallback()
        fallbacks.append(fallback)
        loop = SemanticLoop(
            ReconciliationSemanticModel(reconciler, fallback),
            retrieval,
            retrieval,
            TrustedAdmission(ledger, registry),
            None,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            object_state_store=PostgresObjectLocalStateStore(
                connection_factory,
                clock=FrozenClock(instant),
            ),
        )
        request = _state_only_request(
            retrieval,
            viewer,
            f"reconciliation-runtime-{ordinal}",
            (item,),
        )
        outcome = loop.run(request)
        outcomes.append(outcome)
        expected_reconciliation_calls = 1 if ordinal in {1, 5} else 0
        assert len(reconciler.requests) == expected_reconciliation_calls
        assert len(fallback.requests) == (0 if expected_reconciliation_calls else 1)
        if fallback.requests:
            assert fallback.requests[0].required_state_review_entry_handles
        assert (
            _state_meanings_at(
                connection_factory,
                tenant,
                _companyyear_access_scope_digest(viewer),
                instant,
            )
            == {
                1: ("Orion rollout is queued.",),
                2: ("Orion rollout is queued.",),
                3: ("Orion rollout is blocked by security review.",),
                4: (),
                5: (),
            }[ordinal]
        )
        if ordinal == 1:
            first_request = request

    assert [item.disposition for item in outcomes] == [
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_NO_CHANGE,
    ], [item.model_dump(mode="json") for item in outcomes]
    assert [len(item.requests) for item in fallbacks] == [0, 1, 1, 1, 0]

    assert first_request is not None
    replay_reconciler = _LifecycleReconciler()
    replay = SemanticLoop(
        ReconciliationSemanticModel(replay_reconciler, _UnexpectedFallback()),
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        None,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=PostgresObjectLocalStateStore(
            connection_factory,
            clock=FrozenClock(instant),
        ),
    ).run(first_request)
    assert replay == outcomes[0].model_copy(update={"replayed": True})
    assert replay_reconciler.requests == []

    restarted_store = PostgresObjectLocalStateStore(
        connection_factory,
        clock=FrozenClock(instant),
    )
    final_state = restarted_store.load_version(tenant, viewer, orion.object_id, 3)
    assert final_state is not None
    assert final_state.active_entries == ()
    with connection_factory() as connection:
        assert connection.execute(
            """
            SELECT operation, count(*)
            FROM semantic_runs.object_local_state_entry_versions
            GROUP BY operation
            ORDER BY operation
            """
        ).fetchall() == [("add", 1), ("close", 1), ("revise", 1)]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_support_edges"
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM memory.propositions").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM memory.memory_commits").fetchone() == (0,)


def test_state_only_reconciliation_opens_activates_and_resolves_investigation_into_state(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    orion = register_object(registry, tenant, "Orion", "reconciliation-investigation-orion")
    evidence = tuple(
        commit_evidence(
            ledger,
            tenant,
            source=f"reconciliation-investigation-{ordinal}",
            item="event",
            content=content,
            attributes=(("native_signal_type", "monitoring.event.text"),),
        )
        for ordinal, content in enumerate(
            (
                "Orion may corrupt records above 50k concurrent writes.",
                "Orion load testing confirms record corruption above 50k concurrent writes.",
            ),
            start=1,
        )
    )
    for item in evidence:
        bind_objects(registry, item, (orion,), viewer)

    outcomes = []
    for ordinal, item in enumerate(evidence, start=1):
        request = _state_only_request(
            retrieval,
            viewer,
            f"reconciliation-investigation-{ordinal}",
            (item,),
        )
        request = request.model_copy(
            update={
                "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
                "config": request.config.model_copy(
                    update={
                        "max_search_rounds": 2,
                        "max_new_investigations_per_run": 2,
                        "max_activated_investigations_per_run": 3,
                    }
                ),
            }
        )
        outcomes.append(
            SemanticLoop(
                ReconciliationSemanticModel(
                    _InvestigationReconciler(),
                    _UnexpectedFallback(),
                ),
                retrieval,
                retrieval,
                TrustedAdmission(ledger, registry),
                None,
                PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
                investigation_store=PostgresInvestigationStore(
                    connection_factory,
                    clock=FrozenClock(instant),
                ),
                object_state_store=PostgresObjectLocalStateStore(
                    connection_factory,
                    clock=FrozenClock(instant),
                ),
            ).run(request)
        )

    assert [item.disposition for item in outcomes] == [
        SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        SemanticDisposition.COMPLETED_WITH_WRITES,
    ]
    assert _state_meanings_at(
        connection_factory,
        tenant,
        _companyyear_access_scope_digest(viewer),
        instant,
    ) == ("Orion corrupts records above 50k concurrent writes.",)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status, count(*) FROM semantic_runs.investigations GROUP BY status"
        ).fetchall() == [("resolved", 1)]
