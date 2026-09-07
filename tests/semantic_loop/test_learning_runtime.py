from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, ObjectId, PrincipalContext, RunId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import Object, ObjectKind, ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    LearningRunIndeterminate,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryKeep,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.learning import (
    LearningModelOutput,
    LearningModelRequest,
    LearningRunRequest,
    LearningStateEntryVersion,
    LearningTrajectory,
    PostgresLearningLoop,
    PostgresLearningStateWriter,
    ShadowLearningProposal,
    ShadowLearningReceipt,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


class ScriptedLearningModel:
    def __init__(self) -> None:
        self.requests: list[LearningModelRequest] = []

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.requests.append(request)
        basis = request.trajectories[:2]
        counterexample = request.trajectories[2]
        return LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="rollback ownership readiness pattern",
            statement=(
                "Across the reviewed release projects, missing rollback ownership is associated "
                "with readiness waits; the reviewed counterexample with assigned ownership had "
                "no wait, so this does not establish causation."
            ),
            owner_object_id=request.eligible_owner_ids_nearest_first[0],
            basis_trajectory_ids=tuple(sorted(item.trajectory_id for item in basis)),
            basis_entry_version_ids=tuple(
                sorted(entry.entry_version_id for item in basis for entry in item.entries)
            ),
            counterexample_trajectory_ids=(counterexample.trajectory_id,),
            reason="Two independent Projects support a qualified contrast.",
        )


def test_learning_model_output_canonicalizes_set_like_references() -> None:
    output = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension="qualified pattern",
        statement="A qualified pattern.",
        owner_object_id=ObjectId("workflow"),
        basis_trajectory_ids=("trajectory-z", "trajectory-a"),
        basis_entry_version_ids=("entry-z", "entry-a"),
        counterexample_trajectory_ids=("trajectory-y", "trajectory-b"),
        reason="Two independent episodes support the pattern.",
    )

    assert output.basis_trajectory_ids == ("trajectory-a", "trajectory-z")
    assert output.basis_entry_version_ids == ("entry-a", "entry-z")
    assert output.counterexample_trajectory_ids == ("trajectory-b", "trajectory-y")


def test_learning_model_output_still_rejects_duplicate_references() -> None:
    with pytest.raises(ValueError, match="references must be unique"):
        LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="qualified pattern",
            statement="A qualified pattern.",
            owner_object_id=ObjectId("workflow"),
            basis_trajectory_ids=("trajectory-a", "trajectory-a"),
            basis_entry_version_ids=("entry-a", "entry-b"),
            reason="Two independent episodes support the pattern.",
        )


def test_learning_contract_accepts_two_trajectories_and_twelve_basis_episodes() -> None:
    trajectories = tuple(
        LearningTrajectory(
            trajectory_id=f"trajectory-{ordinal:02d}",
            episode_id=f"episode-{ordinal:02d}",
            access_scope_digest="0" * 64,
            entries=(
                LearningStateEntryVersion(
                    object_id=ObjectId(f"project-{ordinal:02d}"),
                    state_version=1,
                    state_effect_digest=f"{ordinal:064x}",
                    entry_version_id=f"entry-{ordinal:02d}-v1",
                    dimension="current state",
                    statement=f"Project {ordinal} State.",
                ),
            ),
        )
        for ordinal in range(1, 13)
    )

    request = LearningModelRequest(
        learning_run_id=RunId("learning-two-trajectory-contract"),
        trajectories=trajectories[:2],
        eligible_owner_ids_nearest_first=(ObjectId("workflow"),),
    )
    output = LearningModelOutput(
        decision="transition",
        operation="add",
        dimension="qualified pattern",
        statement="A qualified pattern across twelve independent episodes.",
        owner_object_id=ObjectId("workflow"),
        basis_trajectory_ids=tuple(item.trajectory_id for item in trajectories),
        basis_entry_version_ids=tuple(item.entries[0].entry_version_id for item in trajectories),
        reason="All twelve independent episodes support the bounded pattern.",
    )

    assert len(request.trajectories) == 2
    assert len(output.basis_trajectory_ids) == 12
    assert (
        ShadowLearningProposal.model_json_schema()["properties"]["basis_trajectory_ids"][
            "maxItems"
        ]
        == 12
    )
    assert (
        ShadowLearningReceipt.model_json_schema()["properties"]["independent_episode_count"][
            "anyOf"
        ][0]["maximum"]
        == 12
    )


def _seed_connected_observed_states(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    *,
    compartments: tuple[str, ...] = (),
    connected: bool = True,
    paired: bool = True,
    owner_count: int = 3,
) -> tuple[PrincipalContext, Object, tuple[Object, ...], PostgresObjectLocalStateStore]:
    viewer = principal(tenant, *compartments)
    workflow = register_object(
        object_registry,
        tenant,
        "Release Readiness Workflow",
        "learning-runtime-workflow",
        kind=ObjectKind.SYSTEM,
    )
    projects = tuple(
        register_object(
            object_registry,
            tenant,
            name,
            f"learning-runtime-project-{index}",
        )
        for index, name in enumerate(
            ("Atlas", "Beacon", "Comet", "Delta", "Echo", "Foxtrot")[:owner_count], start=1
        )
    )
    connectors = (
        (workflow,) * len(projects)
        if connected
        else tuple(
            register_object(
                object_registry,
                tenant,
                f"Independent Workflow {index}",
                f"learning-runtime-independent-workflow-{index}",
                kind=ObjectKind.SYSTEM,
            )
            for index in range(1, len(projects) + 1)
        )
    )
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    for index, project in enumerate(projects, start=1):
        connector = connectors[index - 1]
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"learning-runtime-{index}",
            item="readiness",
            content=(f"{project.canonical_name} was reviewed through {connector.canonical_name}."),
            compartments=frozenset(compartments),
        )
        bind_objects(object_registry, evidence, (project, connector), viewer)
        run_id = RunId(f"learning-runtime-observed-{index}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        statement = f"{project.canonical_name} has " + (
            "assigned rollback ownership." if index == 3 else "no assigned rollback owner."
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension="rollback ownership",
            entry_id=f"learning-runtime-entry-{index}",
            entry_version=1,
            entry_version_id=f"learning-runtime-entry-{index}-v1",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, connector.object_id),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        project_effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=project.object_id,
            expected_object_version=project.object_version,
            expected_state_version=0,
            expected_prior_effect_digest=None,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, connector.object_id),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=str(index) * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        if not paired:
            store.apply_effects(tenant, run_id, viewer, (project_effect,))
            continue
        connector_head = (
            store.load(tenant, viewer, context.snapshot, (connector.object_id,)).targets[0].current
        )
        connector_mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=f"{project.canonical_name} review path",
            entry_id=f"learning-runtime-connector-entry-{index}",
            entry_version=1,
            entry_version_id=f"learning-runtime-connector-entry-{index}-v1",
            statement=(
                f"{connector.canonical_name} currently uses the "
                + ("pre-approved automated review path" if index == 3 else "manual review path")
                + f" for {project.canonical_name}."
            ),
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(connector.object_id, project.object_id),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        connector_effect = make_object_local_state_entry_effect(
            effect_ordinal=2,
            object_id=connector.object_id,
            expected_object_version=connector.object_version,
            expected_state_version=0 if connector_head is None else connector_head.state_version,
            expected_prior_effect_digest=(
                None if connector_head is None else connector_head.effect_digest
            ),
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(connector.object_id, project.object_id),
            entry_mutations=(connector_mutation,),
            active_entry_version_ids=tuple(
                sorted(
                    {
                        *(
                            ()
                            if connector_head is None
                            else connector_head.active_entry_version_ids
                        ),
                        connector_mutation.entry_version_id,
                    }
                )
            ),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=str(index) * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
            ),
        )
        store.apply_effects(tenant, run_id, viewer, (project_effect, connector_effect))
    return viewer, workflow, projects, store


def _append_connected_observed_states(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    viewer: PrincipalContext,
    workflow: Object,
    projects: tuple[Object, ...],
    store: PostgresObjectLocalStateStore,
) -> None:
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    for index, project in enumerate(projects, start=4):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"learning-runtime-later-{index}",
            item="readiness",
            content=f"{project.canonical_name} remains in the Release Readiness Workflow.",
        )
        bind_objects(object_registry, evidence, (project, workflow), viewer)
        run_id = RunId(f"learning-runtime-later-observed-{index}")
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        project_head = (
            store.load(tenant, viewer, context.snapshot, (project.object_id,)).targets[0].current
        )
        assert project_head is not None and len(project_head.active_entries) == 1
        workflow_head = (
            store.load(tenant, viewer, context.snapshot, (workflow.object_id,)).targets[0].current
        )
        assert workflow_head is not None
        predecessor = project_head.active_entries[0]
        statement = f"{project.canonical_name} still has " + (
            "assigned rollback ownership." if index == 6 else "no assigned rollback owner."
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="revise",
            dimension=predecessor.dimension,
            entry_id=predecessor.entry_id,
            entry_version=predecessor.entry_version + 1,
            entry_version_id=f"learning-runtime-later-entry-{index}-v2",
            statement=statement,
            basis_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, workflow.object_id),
            predecessor_version_id=predecessor.entry_version_id,
            close_disposition=None,
            close_reason=None,
        )
        project_effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=project.object_id,
            expected_object_version=project.object_version,
            expected_state_version=project_head.state_version,
            expected_prior_effect_digest=project_head.effect_digest,
            supporting_evidence_ids=(evidence.evidence_id,),
            grounded_object_ids=(project.object_id, workflow.object_id),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest=str(index) * 64,
                model_evidence_ids=(evidence.evidence_id,),
                trigger_evidence_ids=(evidence.evidence_id,),
                governing_synthesized_entry_version_ids=tuple(
                    sorted(
                        entry.entry_version_id
                        for entry in workflow_head.active_entries
                        if entry.formation_mode == "synthesized"
                    )
                ),
            ),
        )
        store.apply_effects(tenant, run_id, viewer, (project_effect,))


def test_incremental_learning_claim_selects_connected_cohort_writes_and_replays(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    model = ScriptedLearningModel()
    writer = PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant))
    learning = PostgresLearningLoop(
        connection_factory,
        model,
        writer,
        clock=FrozenClock(instant),
    )
    request = LearningRunRequest(
        tenant_id=tenant,
        learning_run_id=RunId("learning-runtime-first"),
        learning_scope="company",
        principal=viewer,
    )

    outcome = learning.run(request)

    assert outcome.disposition == "written"
    assert outcome.provider_calls == 1
    assert {
        "learning-runtime-entry-1-v1",
        "learning-runtime-entry-2-v1",
        "learning-runtime-entry-3-v1",
    } <= set(outcome.trigger_entry_version_ids)
    assert len(outcome.trigger_entry_version_ids) == 6
    assert len(model.requests) == 1
    assert len(model.requests[0].trajectories) == 3
    assert model.requests[0].eligible_owner_ids_nearest_first == (workflow.object_id,)
    assert outcome.state_write is not None
    workflow_version = outcome.state_write.object_state_receipt.updates[0].state_version
    workflow_state = store.load_version(tenant, viewer, workflow.object_id, workflow_version)
    assert workflow_state is not None
    synthesized = tuple(
        entry for entry in workflow_state.active_entries if entry.formation_mode == "synthesized"
    )
    assert len(synthesized) == 1
    selected_basis_objects = {
        entry.object_id
        for trajectory in model.requests[0].trajectories[:2]
        for entry in trajectory.entries
    }
    assert set(synthesized[0].grounded_object_ids) == {
        workflow.object_id,
        *selected_basis_objects,
    }

    replay = learning.run(request)
    assert replay.replayed
    assert replay.state_write == outcome.state_write
    assert len(model.requests) == 1

    no_work = learning.run(
        request.model_copy(update={"learning_run_id": RunId("learning-runtime-empty")})
    )
    assert no_work.disposition == "no_work"
    assert no_work.provider_calls == 0
    assert len(model.requests) == 1

    with connection_factory() as connection:
        checkpoint = connection.execute(
            """
            SELECT last_processed_learning_sequence
            FROM semantic_runs.learning_checkpoints
            WHERE tenant_id = %s AND learning_scope = 'company'
            """,
            (str(tenant),),
        ).fetchone()
        versions = connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s AND formation_mode = 'synthesized'
            """,
            (str(tenant),),
        ).fetchone()
    assert checkpoint is not None and checkpoint[0] >= 3
    assert versions == (1,)


def test_learned_state_is_read_only_context_with_exact_downstream_lineage(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer, workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    learning_model = ScriptedLearningModel()
    learning = PostgresLearningLoop(
        connection_factory,
        learning_model,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    learning_outcome = learning.run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-delivery"),
            learning_scope="company",
            principal=viewer,
        )
    )
    assert learning_outcome.state_write is not None
    workflow_version = learning_outcome.state_write.object_state_receipt.updates[0].state_version
    learned_state = store.load_version(tenant, viewer, workflow.object_id, workflow_version)
    assert learned_state is not None
    learned_entry_id = next(
        entry.entry_version_id
        for entry in learned_state.active_entries
        if entry.formation_mode == "synthesized"
    )

    delta = register_object(
        object_registry,
        tenant,
        "Delta",
        "learning-delivery-delta",
    )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        source="learning-delivery-future",
        item="readiness",
        content=(
            "Delta entered the Release Readiness Workflow without an assigned rollback owner."
        ),
    )
    bind_objects(object_registry, evidence, (delta, workflow), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("learning-delivery-future"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )

    class ConsequenceProvider:
        def __init__(self) -> None:
            self.requests: list[object] = []

        def deliberate(self, request):
            self.requests.append(request)
            learned = [
                entry
                for state in request.object_local_states
                for entry in state.entries
                if entry.formation_mode == "synthesized"
            ]
            assert len(learned) == 1
            assert learned[0].entry_version_id == learned_entry_id
            assert learned[0].learning_receipt_digest is not None
            delta_handle = next(
                item.handle
                for item in request.context.resolved_objects
                if item.canonical_name == "Delta"
            )
            required = set(request.required_state_review_entry_handles)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=delta_handle,
                        add=(
                            StateEntryAdd(

                                dimension="rollback ownership wait",
                                statement=(
                                    "Delta is waiting in the Release Readiness Workflow for "
                                    "rollback ownership."
                                ),
                                basis_evidence_handles=request.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                    *(
                        UpdateObjectStateCall(
                            object=state.object_handle,
                            keep=tuple(
                                StateEntryKeep(
                                    entry=entry.entry,
                                    reason=(
                                        "The Delta observation does not change this exact current "
                                        "answer."
                                    ),
                                )
                                for entry in state.entries
                                if entry.entry in required
                            ),
                        )
                        for state in request.object_local_states
                        if any(entry.entry in required for entry in state.entries)
                    ),
                )
            )

    provider = ConsequenceProvider()
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    ).run(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            context=context,
            config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            ),
        )
    )

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    delta_state = store.load_version(tenant, viewer, delta.object_id, 1)
    assert delta_state is not None and delta_state.formation_context is not None
    assert delta_state.active_entries[0].formation_mode == "observed"
    assert delta_state.formation_context.governing_synthesized_entry_version_ids == (
        learned_entry_id,
    )


def test_indeterminate_model_call_does_not_advance_checkpoint_and_fresh_run_recovers(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, _workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )

    class FailingModel:
        def learn(self, request: LearningModelRequest) -> LearningModelOutput:
            del request
            raise RuntimeError("simulated transport loss")

    request = LearningRunRequest(
        tenant_id=tenant,
        learning_run_id=RunId("learning-indeterminate"),
        learning_scope="company",
        principal=viewer,
    )
    failed = PostgresLearningLoop(
        connection_factory,
        FailingModel(),
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    try:
        failed.run(request)
    except RuntimeError as error:
        assert str(error) == "simulated transport loss"
    else:
        raise AssertionError("the injected provider failure must escape")
    with pytest.raises(LearningRunIndeterminate):
        failed.run(request)

    with connection_factory() as connection:
        checkpoint = connection.execute(
            """
            SELECT last_processed_learning_sequence
            FROM semantic_runs.learning_checkpoints
            WHERE tenant_id = %s AND learning_scope = 'company'
            """,
            (str(tenant),),
        ).fetchone()
    assert checkpoint == (0,)

    recovered_model = ScriptedLearningModel()
    recovered = PostgresLearningLoop(
        connection_factory,
        recovered_model,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(request.model_copy(update={"learning_run_id": RunId("learning-recovered")}))
    assert recovered.disposition == "written"
    assert recovered.provider_calls == 1
    assert len(recovered_model.requests) == 1


def test_disconnected_state_changes_advance_without_calling_the_model(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, _workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        connected=False,
    )

    class ForbiddenModel:
        def learn(self, request: LearningModelRequest) -> LearningModelOutput:
            del request
            raise AssertionError("a disconnected cohort must not reach the model")

    outcome = PostgresLearningLoop(
        connection_factory,
        ForbiddenModel(),
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-disconnected"),
            learning_scope="company",
            principal=viewer,
        )
    )

    assert outcome.disposition == "no_candidate"
    assert outcome.provider_calls == 0
    assert len(outcome.trigger_entry_version_ids) == 6
    assert outcome.through_learning_sequence > outcome.from_learning_sequence


def test_canonical_owner_states_reach_the_model_without_reciprocal_connector_state(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        paired=False,
    )

    model = ScriptedLearningModel()
    outcome = PostgresLearningLoop(
        connection_factory,
        model,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-canonical-owner-state"),
            learning_scope="company",
            principal=viewer,
        )
    )

    assert outcome.disposition == "written"
    assert outcome.provider_calls == 1
    assert len(outcome.trigger_entry_version_ids) == 3
    assert len(model.requests) == 1
    assert len(model.requests[0].trajectories) == 3
    assert model.requests[0].eligible_owner_ids_nearest_first == (workflow.object_id,)
    assert {
        entry.object_id
        for trajectory in model.requests[0].trajectories
        for entry in trajectory.entries
    } == {project.object_id for project in projects}


def test_two_canonical_owners_do_not_reach_the_model(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, _workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        paired=False,
        owner_count=2,
    )

    class ForbiddenModel:
        def learn(self, request: LearningModelRequest) -> LearningModelOutput:
            del request
            raise AssertionError("two independent owners must not reach Learning")

    outcome = PostgresLearningLoop(
        connection_factory,
        ForbiddenModel(),
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-two-canonical-owners"),
            learning_scope="company",
            principal=viewer,
            min_meaningful_transitions=2,
        )
    )

    assert outcome.disposition == "no_candidate"
    assert outcome.provider_calls == 0
    assert len(outcome.trigger_entry_version_ids) == 2


def test_learning_is_strictly_partitioned_by_access_scope(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    leadership, _workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        compartments=("leadership",),
    )
    public = principal(tenant)

    class ForbiddenModel:
        def learn(self, request: LearningModelRequest) -> LearningModelOutput:
            del request
            raise AssertionError("public scope must not receive leadership State")

    public_outcome = PostgresLearningLoop(
        connection_factory,
        ForbiddenModel(),
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-public-scope"),
            learning_scope="company",
            principal=public,
        )
    )
    assert public_outcome.disposition == "no_work"
    assert public_outcome.provider_calls == 0

    leadership_model = ScriptedLearningModel()
    leadership_outcome = PostgresLearningLoop(
        connection_factory,
        leadership_model,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    ).run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-leadership-scope"),
            learning_scope="company",
            principal=leadership,
        )
    )
    assert leadership_outcome.disposition == "written"
    assert len(leadership_model.requests) == 1


def test_duplicate_learning_is_rejected_without_creating_another_active_entry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, workflow, projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    model = ScriptedLearningModel()
    loop = PostgresLearningLoop(
        connection_factory,
        model,
        PostgresLearningStateWriter(connection_factory, store, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    first = loop.run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-duplicate-first"),
            learning_scope="company",
            principal=viewer,
        )
    )
    assert first.disposition == "written"
    _append_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        viewer,
        workflow,
        projects,
        store,
    )

    second = loop.run(
        LearningRunRequest(
            tenant_id=tenant,
            learning_run_id=RunId("learning-duplicate-second"),
            learning_scope="company",
            principal=viewer,
        )
    )
    assert second.disposition == "rejected"
    assert "duplicate_active_synthesized_meaning" in second.selection_reason
    assert first.state_write is not None
    workflow_version = first.state_write.object_state_receipt.updates[0].state_version
    workflow_state = store.load_version(tenant, viewer, workflow.object_id, workflow_version)
    assert workflow_state is not None
    assert (
        sum(entry.formation_mode == "synthesized" for entry in workflow_state.active_entries) == 1
    )
    assert len(model.requests) == 2


def test_crash_after_state_write_replays_writer_without_a_second_model_call(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    viewer, workflow, _projects, store = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    model = ScriptedLearningModel()
    durable_writer = PostgresLearningStateWriter(
        connection_factory, store, clock=FrozenClock(instant)
    )

    class CrashAfterWrite:
        def __init__(self) -> None:
            self.crashed = False

        def apply(self, transition):
            outcome = durable_writer.apply(transition)
            if not self.crashed:
                self.crashed = True
                raise RuntimeError("simulated crash after durable State write")
            return outcome

    loop = PostgresLearningLoop(
        connection_factory,
        model,
        CrashAfterWrite(),  # type: ignore[arg-type]
        clock=FrozenClock(instant),
    )
    request = LearningRunRequest(
        tenant_id=tenant,
        learning_run_id=RunId("learning-after-write"),
        learning_scope="company",
        principal=viewer,
    )
    with pytest.raises(RuntimeError, match="after durable State write"):
        loop.run(request)

    recovered = loop.run(request)
    assert recovered.disposition == "written"
    assert recovered.state_write is not None and recovered.state_write.replayed
    assert len(model.requests) == 1
    assert recovered.state_write is not None
    workflow_version = recovered.state_write.object_state_receipt.updates[0].state_version
    workflow_state = store.load_version(tenant, viewer, workflow.object_id, workflow_version)
    assert workflow_state is not None
    assert (
        sum(entry.formation_mode == "synthesized" for entry in workflow_state.active_entries) == 1
    )
