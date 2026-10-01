from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, FrozenClock, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryKeep,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateSnapshot,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from fyralis.semantic_loop.runtime import (
    _ExecutionState,
    _mentioned_state_seed_ids,
    _object_local_state_contexts,
    _object_state_target_handles,
    _required_state_review_entry_handles,
)
from fyralis.semantic_loop.state_entry_routing import StateEntryRoutingObjectMetadata
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def test_unbound_exact_candidate_exposes_prior_state_on_first_turn(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    ledger = register_object(object_registry, tenant, "Ledger", "routing-ledger")
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="routing-unbound-source",
        item="status",
        content="Ledger discussed the borrowing integration.",
    )
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("routing-before-identity"),
            trigger_evidence_id=trigger.evidence_id,
            object_ids=(ledger.object_id,),
        ),
    )
    target = _target(
        object_id=ledger.object_id,
        canonical_name="Ledger",
        evidence_id=trigger.evidence_id,
        ordinal=0,
        instant=instant,
        write_scope="direct",
        synthesized=False,
    )
    state = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, context),
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=context.snapshot.access_scope_digest,
            targets=(target,),
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        direct_state_object_ids=(ledger.object_id,),
    )

    assert state.exposure.evidence[0].bound_object_ids == ()
    routed = _object_local_state_contexts(request, state)
    assert [(item.entry, item.presentation) for owner in routed for item in owner.entries] == [
        (target.current.active_entries[0].handle, "detailed")
    ]
    assert _mentioned_state_seed_ids(
        "The ledger records changed.",
        (ledger.object_id,),
        {
            ledger.object_id: StateEntryRoutingObjectMetadata(
                object_id=ledger.object_id, name="Ledger"
            )
        },
    ) == (ledger.object_id,)


@pytest.mark.parametrize("all_relevant", [False, True])
def test_runtime_routes_large_state_snapshot_without_changing_mutation_authority(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    all_relevant: bool,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    objects = tuple(
        register_object(
            object_registry,
            tenant,
            f"Project {ordinal:02d}",
            f"runtime-routing-project-{ordinal:02d}",
        )
        for ordinal in range(30)
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="runtime-routing-signal",
        item="status",
        content=(
            "Status changed for " + ", ".join(item.canonical_name for item in objects)
            if all_relevant
            else "Project 00 status changed."
        ),
    )
    bind_objects(object_registry, trigger, objects if all_relevant else (objects[0],), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("runtime-state-entry-routing"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    targets = tuple(
        _target(
            object_id=item.object_id,
            canonical_name=item.canonical_name,
            evidence_id=trigger.evidence_id,
            ordinal=ordinal,
            instant=instant,
            write_scope=(
                "affected_existing"
                if ordinal == 28
                else "referenced_close_only"
                if ordinal == 29
                else "direct"
            ),
            synthesized=ordinal == 27,
        )
        for ordinal, item in enumerate(objects)
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest=context.snapshot.access_scope_digest,
        targets=targets,
    )
    state = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, context),
        context=context,
        object_state_snapshot=snapshot,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        direct_state_object_ids=tuple(
            item.object_id for item in (objects if all_relevant else objects[:1])
        ),
        config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        ),
    )

    routed = _object_local_state_contexts(request, state)
    replayed = _object_local_state_contexts(request, state)
    entries = tuple(entry for item in routed for entry in item.entries)
    detailed = tuple(entry for entry in entries if entry.presentation == "detailed")
    catalog = tuple(entry for entry in entries if entry.presentation == "catalog")
    required = _required_state_review_entry_handles(snapshot, routed, frozenset())
    expected_required = set()  # No changed Evidence was supplied for mandatory review.

    assert routed == replayed
    assert len(entries) == (30 if all_relevant else 2)
    assert len(detailed) == (30 if all_relevant else 2)
    assert catalog == ()
    assert targets[27].current is not None
    assert targets[28].current is not None
    assert targets[29].current is not None
    hard_required = {targets[27].current.active_entries[0].handle}
    assert hard_required <= {entry.entry for entry in detailed}
    if not all_relevant:
        visible_handles = {entry.entry for entry in entries}
        assert targets[28].current.active_entries[0].handle not in visible_handles
        assert targets[29].current.active_entries[0].handle not in visible_handles
        support_only = snapshot.model_copy(
            update={
                "targets": (
                    *targets[:28],
                    targets[28].model_copy(update={"write_scope": "visible_support_only"}),
                    *targets[29:],
                )
            }
        )
        support_state = _ExecutionState(
            exposure=state.exposure,
            context=context,
            object_state_snapshot=support_only,
        )
        support_contexts = _object_local_state_contexts(request, support_state)
        support_handle = _object_state_target_handles(request, support_state)[28]
        support_context = next(
            item for item in support_contexts if item.object_handle == support_handle
        )
        assert support_context.write_scope == "visible_support_only"
        assert support_context.entries == ()
    assert set(required) == expected_required
    assert not {entry.entry for entry in catalog} & set(required)
    assert {entry.entry for entry in catalog} <= {entry.entry for entry in entries}
    assert len(_object_state_target_handles(request, state)) == 30

    # One hidden supporting source must not erase a trusted trigger link from review selection.
    primary = targets[0]
    raw_entry = primary.current.active_entries[0].model_copy(
        update={
            "basis_evidence_ids": (trigger.evidence_id, EvidenceId("unexposed-support")),
        }
    )
    partial = snapshot.model_copy(
        update={
            "targets": (
                primary.model_copy(
                    update={
                        "current": primary.current.model_copy(
                            update={"active_entries": (raw_entry,)}
                        )
                    }
                ),
                *targets[1:],
            )
        }
    )
    partial_state = _ExecutionState(
        exposure=state.exposure, context=context, object_state_snapshot=partial
    )
    partial_contexts = _object_local_state_contexts(request, partial_state)
    displayed = next(e for o in partial_contexts for e in o.entries if e.entry == raw_entry.handle)
    assert displayed.support_evidence_count == 2 and displayed.supporting_evidence_handles == ()
    assert raw_entry.handle in _required_state_review_entry_handles(
        partial, partial_contexts, frozenset((trigger.evidence_id,))
    )

    # Returning an owner from Evidence Search must not make all its State mandatory.
    # Initial holistic context still survives an unrelated Search.
    from types import SimpleNamespace

    search_request = request.model_copy(
        update={
            "prior_searches": (
                SimpleNamespace(replay=SimpleNamespace(object_ids=(objects[28].object_id,))),
            )
        }
    )
    promoted = snapshot.model_copy(
        update={
            "targets": tuple(
                target.model_copy(update={"write_scope": "direct"})
                if target.object_id == objects[28].object_id
                else target
                for target in snapshot.targets
            )
        }
    )
    # Search hydration exposes the reached object's identity independently of the trigger.
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import ExposedObject, make_run_handle

    exposure = state.exposure.model_copy(
        update={
            "objects": (
                *state.exposure.objects,
                ExposedObject(
                    handle=make_run_handle(
                        tenant, context.snapshot, HandleKind.OBJECT, str(objects[28].object_id)
                    ),
                    object_id=objects[28].object_id,
                ),
            )
        }
    )
    promoted_state = _ExecutionState(
        exposure=exposure, context=context, object_state_snapshot=promoted
    )
    after_search = _object_local_state_contexts(search_request, promoted_state)
    assert {entry.entry for entry in entries} <= {
        entry.entry for owner in after_search for entry in owner.entries
    }
    if not all_relevant:
        assert targets[28].current.active_entries[0].handle not in {
            entry.entry for owner in after_search for entry in owner.entries
        }

    question_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("runtime-state-entry-routing-question"),
            question="What is Project 00's current status?",
        ),
    )
    question_request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=question_context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=question_context,
    )
    question_state = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, question_context),
        context=question_context,
        object_state_snapshot=snapshot,
    )
    question_entries = tuple(
        entry
        for item in _object_local_state_contexts(question_request, question_state)
        for entry in item.entries
    )
    assert len(question_entries) == 30
    assert all(entry.presentation == "detailed" for entry in question_entries)


@pytest.mark.parametrize(
    "action", ["revise", "hidden_close", "hidden_close_repair", "duplicate_add"]
)
def test_selected_view_preserves_hidden_state_and_enforces_issued_handles(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    project = register_object(object_registry, tenant, "Project Cedar", "selective-state-project")
    from tests.support.semantic_loop_state_discovery import MeaningVectors

    class ApprovalVectors(MeaningVectors):
        def vector(self, text):
            key = 0 if "approval" in text.casefold() else 1
            return tuple(1.0 if i == key else 0.0 for i in range(512))

    store = PostgresObjectLocalStateStore(
        connection_factory, clock=FrozenClock(instant), embedding_transport=ApprovalVectors()
    )
    seed_answers = (
        ("approval", "Project Cedar approval is pending."),
        ("office location", "Project Cedar office is in Toronto."),
        ("retention period", "Project Cedar retention period is seven years."),
    )
    requests: list[SemanticTurnRequest] = []
    hidden: list[ObjectLocalStateEntryHandle] = []

    class Provider:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            requests.append(request)
            target = request.object_state_target_handles[0]
            if len(requests) == 1:
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=target,
                            add=tuple(
                                StateEntryAdd(
                                    dimension=dimension,
                                    statement=statement,
                                    basis_evidence_handles=request.context.trigger.evidence_handles,
                                )
                                for dimension, statement in seed_answers
                            ),
                        ),
                    )
                )
            entries = tuple(
                entry for state in request.object_local_states for entry in state.entries
            )
            assert len(entries) == 1
            assert entries[0].dimension == "approval"
            keep = tuple(
                StateEntryKeep(entry=entry, reason="Approval remains under review.")
                for entry in (
                    (entries[0].entry,)
                    if action == "hidden_close_repair"
                    else request.required_state_review_entry_handles
                )
            )
            if action == "revise":
                call = UpdateObjectStateCall(
                    object=target,
                    revise=(
                        StateEntryRevision(
                            entry=entries[0].entry,
                            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                            statement="Project Cedar approval is granted.",
                            basis_evidence_handles=request.context.trigger.evidence_handles,
                        ),
                    ),
                )
            elif action == "hidden_close_repair" and len(requests) == 3:
                call = UpdateObjectStateCall(object=target, keep=keep)
            elif action in {"hidden_close", "hidden_close_repair"}:
                call = UpdateObjectStateCall(
                    object=target,
                    keep=keep,
                    close=(
                        StateEntryClosure(
                            entry=hidden[0],
                            disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                            reason="The prior condition ended.",
                            basis_evidence_handles=request.context.trigger.evidence_handles,
                        ),
                    ),
                )
            else:
                call = UpdateObjectStateCall(
                    object=target,
                    keep=keep,
                    add=(
                        StateEntryAdd(
                            dimension="office location",
                            statement="Project Cedar office is in Toronto.",
                            basis_evidence_handles=request.context.trigger.evidence_handles,
                        ),
                    ),
                )
            return SemanticTurnResponse(calls=(call,))

    provider = Provider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    )
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="selective-state-source",
        item="seed",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        content=" ".join(statement for _, statement in seed_answers),
    )
    bind_objects(object_registry, seed, (project,), viewer)
    seed_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("selective-state-seed"),
            trigger_evidence_id=seed.evidence_id,
        ),
    )
    seed_request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=seed_context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=seed_context,
        config=SemanticExecutionConfig(
            max_semantic_repairs=1 if action == "hidden_close_repair" else 0,
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    assert loop.run(seed_request).disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    prior = store.load_version(tenant, viewer, project.object_id, 1)
    assert prior is not None
    hidden.extend(entry.handle for entry in prior.active_entries if entry.dimension != "approval")
    update = commit_evidence(
        evidence_ledger,
        tenant,
        source="selective-state-source",
        item="update",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        content="Project Cedar approval is granted.",
    )
    bind_objects(object_registry, update, (project,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("selective-state-update"),
            trigger_evidence_id=update.evidence_id,
        ),
    )
    # Exercise partial exposure with a small budget; storage still holds all three entries.
    monkeypatch.setattr("fyralis.semantic_loop.runtime._OBJECT_STATE_DETAILED_ENTRY_BUDGET", 1)
    request = seed_request.model_copy(
        update={
            "semantic_run_id": context.snapshot.scope_id,
            "context": context,
        }
    )
    outcome = loop.run(request)
    expected_calls = 3 if action == "hidden_close_repair" else 2
    assert len(requests) == expected_calls
    if action == "hidden_close_repair":
        assert requests[-1].repair_scope is not None
        assert "Repair only the invalid operations" in requests[-1].instructions
    else:
        assert "Missing entries are preserved" in requests[-1].instructions
    assert loop.run(request) == outcome.model_copy(update={"replayed": True})
    assert len(requests) == expected_calls
    current = store.load(tenant, viewer, context.snapshot, (project.object_id,)).targets[0].current
    assert current is not None
    assert len(current.active_entries) == 3
    assert {
        entry.entry_version_id for entry in current.active_entries if entry.dimension != "approval"
    } == {entry.entry_version_id for entry in prior.active_entries if entry.dimension != "approval"}
    if action == "revise":
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
        assert current.state_version == 2
        assert next(
            entry for entry in current.active_entries if entry.dimension == "approval"
        ).statement == ("Project Cedar approval is granted.")
    elif action == "hidden_close_repair":
        # The earlier accountable-repair contract forbids silently dropping the closure.
        assert outcome.disposition == SemanticDisposition.UNRESOLVED_NO_WRITE, outcome
        assert outcome.error_code == "repair_state_change_unresolved"
        assert current == prior
        assert requests[-1].repair_scope is not None
        assert requests[-1].repair_scope.issues[0].code == "object_state_entry_not_issued"
    else:
        assert outcome.disposition != SemanticDisposition.COMPLETED_WITH_WRITES
        assert current == prior
        assert outcome.error_code is not None
        assert outcome.error_code == "semantic_repair_exhausted"
        with connection_factory() as connection:
            errors = connection.execute(
                "SELECT error_code FROM semantic_runs.attempts "
                "WHERE tenant_id = %s AND semantic_run_id = %s",
                (str(tenant), str(request.semantic_run_id)),
            ).fetchall()
        expected = (
            "object_state_entry_not_issued"
            if action == "hidden_close"
            else "invalid_object_state_update"
        )
        assert any(expected in str(row[0]) for row in errors)


def test_search_owner_state_uses_question_budget_and_preserves_issued_and_governing_entries(
    connection_factory, evidence_ledger, object_registry, tenant, instant
):
    from types import SimpleNamespace

    from fyralis.foundation import HandleKind
    from fyralis.retrieval import ExposedObject, make_run_handle
    from fyralis.semantic_loop.runtime import _object_state_target_ids

    retrieval = PostgresRetrieval(connection_factory)
    viewer = principal(tenant)
    root = register_object(object_registry, tenant, "Root", "search-budget-root")
    owner = register_object(object_registry, tenant, "Harbor", "search-budget-owner")
    trigger = commit_evidence(
        evidence_ledger, tenant, source="search-budget", item="new", content="Root status changed."
    )
    bind_objects(object_registry, trigger, (root,), viewer)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("search-budget"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    targets = tuple(
        _target(
            object_id=owner.object_id,
            canonical_name="Harbor",
            evidence_id=trigger.evidence_id,
            ordinal=i,
            instant=instant,
            write_scope="visible_support_only",
            synthesized=i == 39,
        )
        for i in range(40)
    )
    entries = tuple(
        target.current.active_entries[0].model_copy(
            update={
                "statement": "Harbor delivery needs review. " * 20,
                "basis_evidence_ids": (EvidenceId("prior-source"),),
            }
        )
        for target in targets
    )
    target = targets[0].model_copy(
        update={"current": targets[0].current.model_copy(update={"active_entries": entries})}
    )
    exposure = retrieval.expose(tenant, viewer, context)
    exposure = exposure.model_copy(
        update={
            "objects": (
                *exposure.objects,
                ExposedObject(
                    handle=make_run_handle(
                        tenant, context.snapshot, HandleKind.OBJECT, str(owner.object_id)
                    ),
                    object_id=owner.object_id,
                ),
            )
        }
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        context=context,
        retained_state_entry_handles=(entries[38].handle,),
    ).model_copy(
        update={
            "prior_searches": (
                SimpleNamespace(replay=SimpleNamespace(object_ids=(owner.object_id,))),
            )
        }
    )
    state = _ExecutionState(
        exposure=exposure,
        context=context,
        object_state_snapshot=ObjectLocalStateSnapshot(
            access_scope_digest=context.snapshot.access_scope_digest,
            targets=(target,),
        ),
        searches=[
            SimpleNamespace(request=SimpleNamespace(questions=("What is Harbor delivery?",)))
        ],
    )
    selected = tuple(
        entry for item in _object_local_state_contexts(request, state) for entry in item.entries
    )
    assert 1 < len(selected) < 20
    assert {entries[38].handle, entries[39].handle} <= {entry.entry for entry in selected}
    assert sum(len(entry.dimension or "") + len(entry.statement) for entry in selected) <= (
        8_000 + len(entries[38].dimension or "") + len(entries[38].statement)
    )
    assert _object_state_target_ids(request, exposure) == (root.object_id,)
    assert selected == tuple(
        entry for item in _object_local_state_contexts(request, state) for entry in item.entries
    )
