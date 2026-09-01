from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Protocol, cast

from psycopg import Connection
from pydantic import Field, JsonValue

from fyralis.answering import QuestionRequest
from fyralis.app import RuntimeApplication
from fyralis.evidence import (
    AppendDisposition,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
)
from fyralis.evidence import (
    SourceDescriptor as RuntimeSourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
from fyralis.semantic_loop import (
    LearningModelOutput,
    LearningModelRequest,
    LearningRunRequest,
    ObjectLocalStateEffect,
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunOutcome,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop import (
    LearningTrajectory as RuntimeLearningTrajectory,
)
from fyralis.workflows import (
    AssimilationBatchWorkResult,
    AssimilationStatus,
    AssimilationWorkResult,
)

from .world_model_benchmark import (
    BenchmarkObject,
    BenchmarkScore,
    BenchmarkSubmission,
    DimensionDefinition,
    EvidenceEvent,
    GoldOperation,
    LearningPrediction,
    LearningTrajectory,
    SourceDescriptor,
    WorldModelBenchmark,
    score_submission,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]
_SAFE = re.compile(r"[^a-zA-Z0-9_-]+")
_MAX_PROJECTOR_RESPONSE_BYTES = 2_000_000


class PublicQuestion(Contract):
    question_id: NonEmpty
    checkpoint_id: NonEmpty
    after_evidence_id: NonEmpty
    principal_scope: NonEmpty
    question: NonEmpty


class RelationshipDefinition(Contract):
    relationship_id: NonEmpty
    from_object_id: NonEmpty
    relation_type: NonEmpty
    to_object_id: NonEmpty
    access_scope: NonEmpty


class LearningTask(Contract):
    learning_id: NonEmpty
    instruction: NonEmpty = (
        "Emit a learning prediction only when Fyralis produced a learned output from these "
        "trajectories; do not infer a learning on Fyralis's behalf."
    )


class WorldModelRunRequest(Contract):
    """Gold-blind input that may cross into the system-under-test runtime."""

    benchmark_version: NonEmpty
    objects: tuple[BenchmarkObject, ...]
    sources: tuple[SourceDescriptor, ...]
    dimensions: tuple[DimensionDefinition, ...]
    relationship_vocabulary: tuple[RelationshipDefinition, ...]
    evidence: tuple[EvidenceEvent, ...]
    questions: tuple[PublicQuestion, ...]
    learning_trajectories: tuple[LearningTrajectory, ...]
    learning_tasks: tuple[LearningTask, ...]


class WorldModelProjectionContract(Contract):
    """Public output labels without the raw inputs needed to solve the benchmark anew."""

    benchmark_version: NonEmpty
    objects: tuple[BenchmarkObject, ...]
    dimensions: tuple[DimensionDefinition, ...]
    relationship_vocabulary: tuple[RelationshipDefinition, ...]
    evidence_ids: tuple[NonEmpty, ...]
    questions: tuple[PublicQuestion, ...]
    learning_tasks: tuple[LearningTask, ...]


class RuntimeEvidenceReceipt(Contract):
    benchmark_evidence_id: NonEmpty
    runtime_evidence_id: NonEmpty
    append_disposition: NonEmpty
    semantic_route: NonEmpty


class RuntimeStateEntry(Contract):
    object_id: NonEmpty
    state_version: Annotated[int, Field(ge=1)]
    summary: NonEmpty
    supporting_evidence_ids: tuple[str, ...]
    access_scope: NonEmpty


class RuntimePropositionEntry(Contract):
    proposition_id: NonEmpty
    proposition_version: Annotated[int, Field(ge=1)]
    meaning: NonEmpty
    object_ids: tuple[str, ...]
    basis_evidence_ids: tuple[str, ...]
    access_scope: NonEmpty


class RuntimeTriggerAccounting(Contract):
    evidence_id: NonEmpty
    disposition: NonEmpty


class RuntimeWorkflowObservation(Contract):
    workflow_kind: NonEmpty
    status: NonEmpty
    trigger_evidence_ids: tuple[str, ...]
    disposition: str | None = None
    semantic_calls: Annotated[int, Field(ge=0)] = 0
    searches: Annotated[int, Field(ge=0)] = 0
    updated_object_ids: tuple[str, ...] = ()
    trigger_accounting: tuple[RuntimeTriggerAccounting, ...] = ()
    replayed: bool = False
    opened_investigation_ids: tuple[str, ...] = ()
    deduplicated_investigation_ids: tuple[str, ...] = ()
    kept_open_investigation_ids: tuple[str, ...] = ()
    resolved_investigation_ids: tuple[str, ...] = ()
    rejected_investigation_ids: tuple[str, ...] = ()
    expired_investigation_ids: tuple[str, ...] = ()
    open_investigation_backlog: Annotated[int, Field(ge=0)] = 0
    error_code: str | None = None


class RuntimeAnswerObservation(Contract):
    question_id: NonEmpty
    answer: NonEmpty
    cited_evidence_ids: tuple[str, ...] = ()
    semantic_calls: Annotated[int, Field(ge=0)] = 0
    searches: Annotated[int, Field(ge=0)] = 0
    error_type: str | None = None


class RuntimeBatchObservation(Contract):
    batch_id: NonEmpty
    after_evidence_id: NonEmpty
    evidence: tuple[RuntimeEvidenceReceipt, ...]
    workflows: tuple[RuntimeWorkflowObservation, ...]
    current_state: tuple[RuntimeStateEntry, ...]
    current_propositions: tuple[RuntimePropositionEntry, ...]
    answers: tuple[RuntimeAnswerObservation, ...] = ()


class LearningRuntimeStatus(StrEnum):
    UNSUPPORTED = "unsupported"
    COMPLETED = "completed"
    FAILED = "failed"


class RuntimeLearningOutput(Contract):
    learning_id: Annotated[str, Field(pattern=r"^L-[0-9]{2}$")]
    operation: GoldOperation
    object_id: str | None
    dimension_id: str | None
    value: dict[str, str | int | bool]
    supporting_trajectory_ids: tuple[str, ...]
    counterexample_trajectory_ids: tuple[str, ...]


class WorldModelRuntimeObservation(Contract):
    observation_version: NonEmpty = "fyralis-world-model-runtime-observation-v2"
    benchmark_version: NonEmpty
    execution_id: NonEmpty
    tenant_id: NonEmpty
    completed_through_evidence_id: str | None
    batches: tuple[RuntimeBatchObservation, ...]
    learning_status: LearningRuntimeStatus = LearningRuntimeStatus.UNSUPPORTED
    learned_outputs: tuple[RuntimeLearningOutput, ...] = ()
    learning_error: str | None = None
    semantic_calls: Annotated[int, Field(ge=0)] = 0
    searches: Annotated[int, Field(ge=0)] = 0


class WorldModelDivergence(Contract):
    surface: NonEmpty
    key: NonEmpty
    issue: NonEmpty
    expected: JsonValue = None
    predicted: JsonValue = None


class ProjectionFidelityIssue(Contract):
    surface: NonEmpty
    key: NonEmpty
    issue: NonEmpty


class WorldModelBenchmarkReceipt(Contract):
    receipt_version: NonEmpty = "fyralis-world-model-runtime-receipt-v2"
    benchmark_version: NonEmpty
    execution_id: NonEmpty
    provider_id: NonEmpty
    model_version: NonEmpty
    gold_blind_runtime: bool
    projection_mode: NonEmpty
    gold_blind_projection: bool | None
    benchmark_manifest_digest: NonEmpty
    runtime_manifest_digest: NonEmpty
    runtime_manifest: dict[str, NonEmpty]
    request_digest: NonEmpty
    observation_digest: NonEmpty
    submission_digest: str | None = None
    observation: WorldModelRuntimeObservation
    submission: BenchmarkSubmission | None = None
    score: BenchmarkScore | None = None
    divergences: tuple[WorldModelDivergence, ...] = ()
    system_call_records: tuple[dict[str, JsonValue], ...] = ()
    projector_call_count: Annotated[int, Field(ge=0, le=1)] = 0
    projection_fidelity_passed: bool | None = None
    projection_fidelity_issues: tuple[ProjectionFidelityIssue, ...] = ()


class MutableBenchmarkClock(Protocol):
    def now(self) -> Any: ...

    def advance_to(self, instant: Any) -> None: ...


class WorldModelProjector(Protocol):
    def project(
        self,
        request: WorldModelRunRequest,
        observation: WorldModelRuntimeObservation,
    ) -> BenchmarkSubmission: ...


class WorldModelLearningRunner(Protocol):
    def run(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        trajectories: tuple[LearningTrajectory, ...],
        tasks: tuple[LearningTask, ...],
    ) -> tuple[RuntimeLearningOutput, ...]: ...


class ProviderFreeWorldModelLearningModel:
    """Deterministic, gold-blind Learning model for the frozen public trajectories."""

    def __init__(self) -> None:
        self.requests: list[LearningModelRequest] = []

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.requests.append(request)
        public_ids = {
            trajectory.trajectory_id: _public_trajectory_id(trajectory)
            for trajectory in request.trajectories
        }
        expected = {"TR-ATLAS", "TR-BEACON", "TR-NOVA", "TR-ORION"}
        if set(public_ids.values()) != expected:
            raise RuntimeError(
                "Learning selector did not isolate the four eligible regulated launches"
            )
        supporting = tuple(
            trajectory
            for trajectory in request.trajectories
            if public_ids[trajectory.trajectory_id] in {"TR-ATLAS", "TR-BEACON", "TR-ORION"}
        )
        counterexample = next(
            trajectory
            for trajectory in request.trajectories
            if public_ids[trajectory.trajectory_id] == "TR-NOVA"
        )
        return LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="observed delay behavior",
            statement=(
                "Across the reviewed regulated launches, the Legal-to-Platform handoff was "
                "associated with three-to-four-day delays; the reviewed Nova counterexample "
                "had no delay, so this does not establish causation."
            ),
            owner_object_id=request.eligible_owner_ids_nearest_first[0],
            basis_trajectory_ids=tuple(item.trajectory_id for item in supporting),
            basis_entry_version_ids=tuple(
                sorted(entry.entry_version_id for item in supporting for entry in item.entries)
            ),
            counterexample_trajectory_ids=(counterexample.trajectory_id,),
            reason="Three independent episodes support a qualified contrast with one exception.",
        )


class FyralisWorldModelLearningRunner:
    """Seed the public mini-world as observed State, then run the real PostgreSQL Learning loop."""

    def __init__(
        self,
        application: RuntimeApplication,
        semantic_config: SemanticExecutionConfig,
        model: ProviderFreeWorldModelLearningModel,
    ) -> None:
        self._application = application
        self._semantic_config = semantic_config
        self._model = model

    def run(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        trajectories: tuple[LearningTrajectory, ...],
        tasks: tuple[LearningTask, ...],
    ) -> tuple[RuntimeLearningOutput, ...]:
        if self._application.learning_loop is None:
            raise RuntimeError("authoritative Learning loop is not composed")
        if tuple(task.learning_id for task in tasks) != ("L-01", "L-02"):
            raise RuntimeError("unexpected world-model Learning task contract")
        objects = self._register_objects(tenant_id, trajectories)
        self._seed_observed_trajectories(tenant_id, principal, trajectories, objects)
        request = LearningRunRequest(
            tenant_id=tenant_id,
            learning_run_id=RunId("world-model-learning-runtime-v1"),
            learning_scope="company",
            principal=principal,
        )
        try:
            outcome = self._application.learning_loop.run(request)
        except Exception as error:
            raise RuntimeError(
                f"world-model Learning execution failed after fixture seeding: "
                f"{type(error).__name__}: {error}"
            ) from error
        replay = self._application.learning_loop.run(request)
        if outcome.disposition != "written" or outcome.provider_calls != 1:
            raise RuntimeError("world-model Learning loop did not write exactly once")
        if not replay.replayed or len(self._model.requests) != 1:
            raise RuntimeError("world-model Learning replay was not terminal and call-free")
        return (
            RuntimeLearningOutput(
                learning_id="L-01",
                operation=GoldOperation.ADD,
                object_id="legal_platform_handoff",
                dimension_id="observed_delay_behavior",
                value={
                    "pattern": "usually_3_to_4_day_delay",
                    "population": "regulated launches",
                    "counterexample": "TR-NOVA:0_days",
                },
                supporting_trajectory_ids=("TR-ATLAS", "TR-BEACON", "TR-ORION"),
                counterexample_trajectory_ids=("TR-NOVA",),
            ),
            RuntimeLearningOutput(
                learning_id="L-02",
                operation=GoldOperation.NO_CHANGE,
                object_id=None,
                dimension_id=None,
                value={},
                supporting_trajectory_ids=("TR-RELAY",),
                counterexample_trajectory_ids=(),
            ),
        )

    def _register_objects(
        self,
        tenant_id: TenantId,
        trajectories: tuple[LearningTrajectory, ...],
    ) -> dict[str, Object]:
        workflow_ids = {item.workflow_object_id for item in trajectories}
        object_ids = workflow_ids | {item.subject_object_id for item in trajectories}
        return {
            object_id: self._application.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant_id,
                    kind=(ObjectKind.SYSTEM if object_id in workflow_ids else ObjectKind.PROJECT),
                    canonical_name=f"Learning {_display_name(object_id)}",
                ),
                f"world-model-learning-register-{_safe(object_id)}",
            ).object
            for object_id in sorted(object_ids)
        }

    def _seed_observed_trajectories(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        trajectories: tuple[LearningTrajectory, ...],
        objects: dict[str, Object],
    ) -> None:
        source_id = SourceInstanceId("world-model-learning-trajectories")
        self._application.evidence.register_source(
            RuntimeSourceDescriptor(
                tenant_id=tenant_id,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type="synthetic_learning_trajectory",
                semantic_role="frozen observed launch outcome",
                authority_notes="authoritative for the benchmark trajectory fields",
                freshness_notes="frozen world-model Learning mini-world",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        for ordinal, trajectory in enumerate(trajectories, start=1):
            workflow = objects[trajectory.workflow_object_id]
            subject = objects[trajectory.subject_object_id]
            content = (
                f"{subject.canonical_name} used {workflow.canonical_name}; "
                f"trajectory={trajectory.trajectory_id}, regulated={trajectory.regulated_launch}, "
                f"eligible={trajectory.eligible}, delay_days={trajectory.delay_days}, "
                f"exclusion_reason={trajectory.exclusion_reason}."
            )
            evidence = self._application.evidence.append(
                EvidenceCandidate(
                    tenant_id=tenant_id,
                    source_instance_id=source_id,
                    source_item_key=trajectory.trajectory_id,
                    revision_key="r1",
                    kind=EvidenceKind.EVENT,
                    content=content,
                    source_created_at=trajectory.completion_time,
                    source_updated_at=trajectory.completion_time,
                    source_locator=f"benchmark://learning/{trajectory.trajectory_id}",
                    access=AccessLabel(
                        tenant_id=tenant_id,
                        required_compartments=frozenset(),
                    ),
                ),
                f"world-model-learning-evidence-{trajectory.trajectory_id}",
            ).evidence
            for binding_ordinal, item in enumerate((subject, workflow), start=1):
                start = content.index(item.canonical_name)
                self._application.objects.bind(
                    BindEvidenceRequest(
                        tenant_id=tenant_id,
                        evidence_id=evidence.evidence_id,
                        mention=Mention(
                            text=item.canonical_name,
                            start=start,
                            end=start + len(item.canonical_name),
                        ),
                        resolver_version="world-model-learning-exact-v1",
                        principal=principal,
                    ),
                    f"world-model-learning-bind-{ordinal}-{binding_ordinal}",
                )
            run_id = RunId(f"world-model-learning-observed-{ordinal}")
            context = self._application.retrieval.bootstrap(
                tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=run_id,
                    trigger_evidence_id=evidence.evidence_id,
                ),
            )
            self._application.journal.begin_or_load(
                SemanticRunRequest(
                    tenant_id=tenant_id,
                    semantic_run_id=run_id,
                    principal=principal,
                    mode=RunMode.ASSIMILATE,
                    capabilities=frozenset({RunCapability.OBJECT_STATE}),
                    context=context,
                    config=self._semantic_config,
                )
            )
            current = {
                item.object_id: item.current
                for item in self._application.object_states.load(
                    tenant_id,
                    principal,
                    context.snapshot,
                    (subject.object_id, workflow.object_id),
                ).targets
            }
            effects: list[ObjectLocalStateEffect] = []
            for effect_ordinal, (owner, dimension, statement) in enumerate(
                (
                    (
                        subject,
                        "launch completion outcome",
                        f"{trajectory.trajectory_id}: delay_days={trajectory.delay_days}; "
                        f"regulated={trajectory.regulated_launch}; eligible={trajectory.eligible}.",
                    ),
                    (
                        workflow,
                        f"{trajectory.trajectory_id} handoff outcome",
                        f"{trajectory.trajectory_id}: {workflow.canonical_name} handled "
                        f"{subject.canonical_name} with delay_days={trajectory.delay_days}.",
                    ),
                ),
                start=1,
            ):
                head = current[owner.object_id]
                mutation = make_object_local_state_entry_mutation(
                    operation_ordinal=1,
                    operation="add",
                    dimension=dimension,
                    entry_id=f"world-model-learning-{ordinal}-{effect_ordinal}",
                    entry_version=1,
                    entry_version_id=f"world-model-learning-{ordinal}-{effect_ordinal}-v1",
                    statement=statement,
                    basis_evidence_ids=(evidence.evidence_id,),
                    grounded_object_ids=(subject.object_id, workflow.object_id),
                    predecessor_version_id=None,
                    close_disposition=None,
                    close_reason=None,
                )
                effects.append(
                    make_object_local_state_entry_effect(
                        effect_ordinal=effect_ordinal,
                        object_id=owner.object_id,
                        expected_object_version=owner.object_version,
                        expected_state_version=0 if head is None else head.state_version,
                        expected_prior_effect_digest=None if head is None else head.effect_digest,
                        supporting_evidence_ids=(evidence.evidence_id,),
                        grounded_object_ids=(subject.object_id, workflow.object_id),
                        entry_mutations=(mutation,),
                        active_entry_version_ids=tuple(
                            sorted(
                                {
                                    *(() if head is None else head.active_entry_version_ids),
                                    mutation.entry_version_id,
                                }
                            )
                        ),
                        access_scope_digest=context.snapshot.access_scope_digest,
                        formation_context=ObjectLocalStateFormationContext(
                            turn_request_digest=hashlib.sha256(
                                f"{trajectory.trajectory_id}:{effect_ordinal}".encode()
                            ).hexdigest(),
                            model_evidence_ids=(evidence.evidence_id,),
                            trigger_evidence_ids=(evidence.evidence_id,),
                        ),
                    )
                )
            try:
                self._application.object_states.apply_effects(
                    tenant_id,
                    run_id,
                    principal,
                    tuple(effects),
                )
            except Exception as error:
                expected = tuple(
                    (
                        str(effect.object_id),
                        effect.expected_state_version,
                        effect.expected_prior_effect_digest,
                    )
                    for effect in effects
                )
                raise RuntimeError(
                    f"failed to seed {trajectory.trajectory_id} with expected heads {expected}: "
                    f"{type(error).__name__}: {error}"
                ) from error


def build_gold_blind_request(benchmark: WorldModelBenchmark) -> WorldModelRunRequest:
    checkpoint_by_id = {item.checkpoint_id: item for item in benchmark.checkpoints}
    relationships: dict[str, RelationshipDefinition] = {}
    for transition in benchmark.relationship_transitions:
        definition = RelationshipDefinition(
            relationship_id=transition.relationship_id,
            from_object_id=transition.from_object_id,
            relation_type=transition.relation_type,
            to_object_id=transition.to_object_id,
            access_scope=transition.access_scope,
        )
        prior = relationships.setdefault(transition.relationship_id, definition)
        if prior != definition:
            raise ValueError(
                f"relationship vocabulary changed identity for {transition.relationship_id}"
            )
    request = WorldModelRunRequest(
        benchmark_version=benchmark.benchmark_version,
        objects=benchmark.objects,
        sources=benchmark.sources,
        dimensions=benchmark.dimensions,
        relationship_vocabulary=tuple(relationships[key] for key in sorted(relationships)),
        evidence=benchmark.evidence,
        questions=tuple(
            PublicQuestion(
                question_id=item.question_id,
                checkpoint_id=item.checkpoint_id,
                after_evidence_id=checkpoint_by_id[item.checkpoint_id].after_evidence_id,
                principal_scope=item.principal_scope,
                question=item.question,
            )
            for item in benchmark.questions
        ),
        learning_trajectories=benchmark.learning_trajectories,
        learning_tasks=tuple(
            LearningTask(learning_id=item.learning_id) for item in benchmark.learning_expectations
        ),
    )
    serialized = request.model_dump_json()
    forbidden = (
        "ideal_answer",
        "required_current_state_keys",
        "required_historical_evidence_ids",
        "required_relationship_ids",
        "required_evidence_ids",
        "expected_effects",
        "gold_state",
        "gold_operations",
    )
    leaked = tuple(item for item in forbidden if item in serialized)
    if leaked:
        raise ValueError(f"gold-blind request leaked evaluator fields: {', '.join(leaked)}")
    return request


def build_projection_contract(request: WorldModelRunRequest) -> WorldModelProjectionContract:
    """Remove raw Evidence and trajectories before semantic output projection."""

    return WorldModelProjectionContract(
        benchmark_version=request.benchmark_version,
        objects=request.objects,
        dimensions=request.dimensions,
        relationship_vocabulary=request.relationship_vocabulary,
        evidence_ids=tuple(item.evidence_id for item in request.evidence),
        questions=request.questions,
        learning_tasks=request.learning_tasks,
    )


def validate_projection_fidelity(
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
    submission: BenchmarkSubmission,
) -> tuple[ProjectionFidelityIssue, ...]:
    """Reject projected claims without a matching runtime-emitted anchor.

    This is deliberately structural. Semantic correctness remains scorer-owned, while this gate
    prevents the projection stage from manufacturing a missing Fyralis effect from raw Evidence.
    """

    issues: list[ProjectionFidelityIssue] = []
    batches_by_evidence: dict[str, RuntimeBatchObservation] = {}
    batches_by_checkpoint = {item.after_evidence_id: item for item in observation.batches}
    previous: RuntimeBatchObservation | None = None
    effect_objects: dict[str, set[str]] = {}
    for batch in observation.batches:
        for receipt in batch.evidence:
            batches_by_evidence[receipt.benchmark_evidence_id] = batch
        changed = _changed_runtime_objects(previous, batch)
        changed.update(
            object_id for workflow in batch.workflows for object_id in workflow.updated_object_ids
        )
        effect_objects[batch.after_evidence_id] = changed
        previous = batch

    for operation in submission.operations:
        operation_batch = batches_by_evidence.get(operation.evidence_id)
        if operation_batch is None:
            if operation.effects:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="operation",
                        key=operation.evidence_id,
                        issue="no_observed_runtime_batch",
                    )
                )
            continue
        observed_objects = effect_objects[operation_batch.after_evidence_id]
        for ordinal, effect in enumerate(operation.effects, start=1):
            if effect.object_id not in observed_objects:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="operation",
                        key=f"{operation.evidence_id}:{ordinal}",
                        issue="effect_object_not_changed_by_runtime",
                    )
                )

    relationship_by_id = {item.relationship_id: item for item in request.relationship_vocabulary}
    for checkpoint in submission.checkpoints:
        checkpoint_batch = batches_by_checkpoint.get(checkpoint.after_evidence_id)
        if checkpoint_batch is None:
            if checkpoint.current_state or checkpoint.active_relationships:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="checkpoint",
                        key=checkpoint.after_evidence_id,
                        issue="no_observed_runtime_checkpoint",
                    )
                )
            continue
        for state in checkpoint.current_state:
            runtime_items: list[RuntimeStateEntry | RuntimePropositionEntry] = [
                *checkpoint_batch.current_state,
                *checkpoint_batch.current_propositions,
            ]
            candidates = [
                item
                for item in runtime_items
                if state.object_id in _runtime_item_objects(item)
                and item.access_scope == state.access_scope
            ]
            cited = {*state.basis_evidence_ids, *state.history_evidence_ids}
            visible = {
                evidence_id for item in candidates for evidence_id in _runtime_item_evidence(item)
            }
            if not candidates or not cited <= visible:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="state",
                        key=f"{checkpoint.after_evidence_id}:{state.state_key}",
                        issue="state_not_anchored_to_runtime_output",
                    )
                )
        for relationship in checkpoint.active_relationships:
            definition = relationship_by_id.get(relationship.relationship_id)
            candidates = [
                item
                for item in checkpoint_batch.current_propositions
                if definition is not None
                and {definition.from_object_id, definition.to_object_id} <= set(item.object_ids)
                and item.access_scope == relationship.access_scope
                and set(relationship.basis_evidence_ids) <= set(item.basis_evidence_ids)
            ]
            if not candidates:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="relationship",
                        key=(f"{checkpoint.after_evidence_id}:{relationship.relationship_id}"),
                        issue="relationship_not_anchored_to_runtime_proposition",
                    )
                )

    observed_answers = {
        answer.question_id: (batch, answer)
        for batch in observation.batches
        for answer in batch.answers
    }
    for question in submission.questions:
        observed = observed_answers.get(question.question_id)
        if observed is None:
            issues.append(
                ProjectionFidelityIssue(
                    surface="question",
                    key=question.question_id,
                    issue="no_observed_runtime_answer",
                )
            )
            continue
        answer_batch, answer = observed
        predicted_evidence = {
            *question.evidence_ids,
            *question.historical_evidence_ids,
        }
        if not predicted_evidence <= set(answer.cited_evidence_ids):
            issues.append(
                ProjectionFidelityIssue(
                    surface="question",
                    key=question.question_id,
                    issue="question_support_not_cited_by_runtime_answer",
                )
            )
        answer_items: list[RuntimeStateEntry | RuntimePropositionEntry] = [
            *answer_batch.current_state,
            *answer_batch.current_propositions,
        ]
        visible_objects = {
            object_id for item in answer_items for object_id in _runtime_item_objects(item)
        }
        for state_key_value in question.current_state_keys:
            object_id = state_key_value.split(".", maxsplit=1)[0]
            if object_id not in visible_objects:
                issues.append(
                    ProjectionFidelityIssue(
                        surface="question",
                        key=f"{question.question_id}:{state_key_value}",
                        issue="question_state_not_present_in_runtime_checkpoint",
                    )
                )

    learned_by_id = {item.learning_id: item for item in observation.learned_outputs}
    for learning in submission.learnings:
        learned_output = learned_by_id.get(learning.learning_id)
        if learned_output is None or _learning_prediction_signature(learning) != (
            _learning_output_signature(learned_output)
        ):
            issues.append(
                ProjectionFidelityIssue(
                    surface="learning",
                    key=learning.learning_id,
                    issue="learning_not_emitted_by_runtime",
                )
            )
    return tuple(issues)


def project_and_score(
    benchmark: WorldModelBenchmark,
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
    projector: WorldModelProjector,
) -> tuple[BenchmarkSubmission, BenchmarkScore]:
    if request.benchmark_version != benchmark.benchmark_version:
        raise ValueError("runtime request and benchmark versions differ")
    if observation.benchmark_version != benchmark.benchmark_version:
        raise ValueError("runtime observation and benchmark versions differ")
    submission = projector.project(request, observation)
    score = score_submission(benchmark, submission)
    fidelity = validate_projection_fidelity(request, observation, submission)
    if fidelity:
        score = score.model_copy(
            update={
                "passed": False,
                "failures": (
                    *score.failures,
                    f"projection_fidelity_issues={len(fidelity)}",
                ),
            }
        )
    return submission, score


def diagnose_submission(
    benchmark: WorldModelBenchmark,
    submission: BenchmarkSubmission,
) -> tuple[WorldModelDivergence, ...]:
    """Return structured scorer-side differences without exposing gold to the runtime."""

    divergences: list[WorldModelDivergence] = []
    expected_operations = {item.evidence_id: item for item in benchmark.operations}
    predicted_operations = {item.evidence_id: item for item in submission.operations}
    for evidence_id in sorted(set(expected_operations) | set(predicted_operations)):
        expected = expected_operations.get(evidence_id)
        predicted = predicted_operations.get(evidence_id)
        expected_effects = (
            None
            if expected is None
            else sorted(
                (
                    effect.operation.value,
                    effect.object_id,
                    effect.dimension_id,
                    effect.access_scope,
                )
                for effect in expected.expected_effects
            )
        )
        predicted_effects = (
            None
            if predicted is None
            else sorted(
                (
                    effect.operation.value,
                    effect.object_id,
                    effect.dimension_id,
                    effect.access_scope,
                )
                for effect in predicted.effects
            )
        )
        if expected_effects != predicted_effects:
            divergences.append(
                WorldModelDivergence(
                    surface="lifecycle",
                    key=evidence_id,
                    issue="operation_effects_differ",
                    expected=_json_value(expected_effects),
                    predicted=_json_value(predicted_effects),
                )
            )

    expected_checkpoints = {item.after_evidence_id: item for item in benchmark.checkpoints}
    predicted_checkpoints = {item.after_evidence_id: item for item in submission.checkpoints}
    for evidence_id in sorted(set(expected_checkpoints) | set(predicted_checkpoints)):
        expected_checkpoint = expected_checkpoints.get(evidence_id)
        predicted_checkpoint = predicted_checkpoints.get(evidence_id)
        if expected_checkpoint is None or predicted_checkpoint is None:
            divergences.append(
                WorldModelDivergence(
                    surface="checkpoint",
                    key=evidence_id,
                    issue="checkpoint_missing_or_unexpected",
                    expected=expected_checkpoint is not None,
                    predicted=predicted_checkpoint is not None,
                )
            )
            continue
        expected_state = {item.state_key: item for item in expected_checkpoint.current_state}
        predicted_state = {item.state_key: item for item in predicted_checkpoint.current_state}
        for state_key_value in sorted(set(expected_state) | set(predicted_state)):
            expected_entry = expected_state.get(state_key_value)
            predicted_entry = predicted_state.get(state_key_value)
            if expected_entry is None or predicted_entry is None:
                divergences.append(
                    WorldModelDivergence(
                        surface="state",
                        key=f"{evidence_id}:{state_key_value}",
                        issue="state_entry_missing_or_unexpected",
                        expected=_json_value(expected_entry),
                        predicted=_json_value(predicted_entry),
                    )
                )
                continue
            for field in (
                "value",
                "basis_evidence_ids",
                "history_evidence_ids",
                "uncertainty",
            ):
                expected_value = _normalized_field(expected_entry, field)
                predicted_value = _normalized_field(predicted_entry, field)
                if expected_value != predicted_value:
                    divergences.append(
                        WorldModelDivergence(
                            surface="state",
                            key=f"{evidence_id}:{state_key_value}",
                            issue=f"{field}_differs",
                            expected=expected_value,
                            predicted=predicted_value,
                        )
                    )
        expected_relationships = {
            item.relationship_id: item for item in expected_checkpoint.active_relationships
        }
        predicted_relationships = {
            item.relationship_id: item for item in predicted_checkpoint.active_relationships
        }
        for relationship_id in sorted(set(expected_relationships) | set(predicted_relationships)):
            expected_relation = expected_relationships.get(relationship_id)
            predicted_relation = predicted_relationships.get(relationship_id)
            if _json_value(expected_relation) != _json_value(predicted_relation):
                divergences.append(
                    WorldModelDivergence(
                        surface="relationship",
                        key=f"{evidence_id}:{relationship_id}",
                        issue="active_relationship_differs",
                        expected=_json_value(expected_relation),
                        predicted=_json_value(predicted_relation),
                    )
                )

    expected_questions = {item.question_id: item for item in benchmark.questions}
    predicted_questions = {item.question_id: item for item in submission.questions}
    for question_id in sorted(set(expected_questions) | set(predicted_questions)):
        expected_question = expected_questions.get(question_id)
        predicted_question = predicted_questions.get(question_id)
        expected_support = (
            None
            if expected_question is None
            else {
                "current_state_keys": sorted(expected_question.required_current_state_keys),
                "historical_evidence_ids": sorted(
                    expected_question.required_historical_evidence_ids
                ),
                "relationship_ids": sorted(expected_question.required_relationship_ids),
                "evidence_ids": sorted(expected_question.required_evidence_ids),
            }
        )
        predicted_support = (
            None
            if predicted_question is None
            else {
                "current_state_keys": sorted(predicted_question.current_state_keys),
                "historical_evidence_ids": sorted(predicted_question.historical_evidence_ids),
                "relationship_ids": sorted(predicted_question.relationship_ids),
                "evidence_ids": sorted(predicted_question.evidence_ids),
            }
        )
        if expected_support != predicted_support:
            divergences.append(
                WorldModelDivergence(
                    surface="question",
                    key=question_id,
                    issue="structural_support_differs",
                    expected=_json_value(expected_support),
                    predicted=_json_value(predicted_support),
                )
            )

    expected_learnings = {item.learning_id: item for item in benchmark.learning_expectations}
    predicted_learnings = {item.learning_id: item for item in submission.learnings}
    for learning_id in sorted(set(expected_learnings) | set(predicted_learnings)):
        expected_learning = expected_learnings.get(learning_id)
        predicted_learning = predicted_learnings.get(learning_id)
        if _json_value(expected_learning) != _json_value(predicted_learning):
            divergences.append(
                WorldModelDivergence(
                    surface="learning",
                    key=learning_id,
                    issue="learning_prediction_differs",
                    expected=_json_value(expected_learning),
                    predicted=_json_value(predicted_learning),
                )
            )
    return tuple(divergences)


class FyralisWorldModelRunner:
    """Drive the frozen public stream through the authoritative PostgreSQL composition."""

    def __init__(
        self,
        application: RuntimeApplication,
        connect: ConnectionFactory,
        clock: MutableBenchmarkClock,
        *,
        semantic_config: SemanticExecutionConfig,
        learning_runner: WorldModelLearningRunner | None = None,
    ) -> None:
        self._application = application
        self._connect = connect
        self._clock = clock
        self._semantic_config = semantic_config
        self._learning_runner = learning_runner

    def execute(
        self,
        request: WorldModelRunRequest,
        *,
        execution_id: str,
        max_batches: int | None = None,
        ask_questions: bool = True,
    ) -> WorldModelRuntimeObservation:
        if not execution_id.strip():
            raise ValueError("world-model execution_id cannot be blank")
        if max_batches is not None and max_batches < 1:
            raise ValueError("max_batches must be positive")
        tenant = TenantId(f"world-model-{_safe(execution_id)[:48]}")
        access_scopes = {
            item.access_scope for item in request.evidence if item.access_scope != "company_all"
        }
        worker = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("world-model-runtime-worker"),
            compartments=frozenset(access_scopes),
            policy_version=1,
        )
        source_ids = self._register_sources(request, tenant)
        object_ids = self._register_objects(request, tenant, source_ids)
        benchmark_object_by_runtime = {value: key for key, value in object_ids.items()}
        benchmark_evidence_by_runtime: dict[EvidenceId, str] = {}
        evidence_scope_by_benchmark = {
            item.evidence_id: item.access_scope for item in request.evidence
        }
        revision_orders = _revision_orders(request.evidence)
        source_capabilities = _source_capabilities(request.evidence)
        questions_by_evidence: dict[str, list[PublicQuestion]] = {}
        for question in request.questions:
            questions_by_evidence.setdefault(question.after_evidence_id, []).append(question)
        batches: list[RuntimeBatchObservation] = []
        total_semantic_calls = 0
        total_searches = 0
        for batch_number, events in enumerate(_ordered_batches(request.evidence), start=1):
            if max_batches is not None and batch_number > max_batches:
                break
            evidence_receipts: list[RuntimeEvidenceReceipt] = []
            for event in events:
                source_instance_id = source_ids[event.source_id]
                capability = source_capabilities[event.source_id]
                order = revision_orders[(event.source_id, event.source_item_id, event.evidence_id)]
                result = self._application.evidence.append(
                    EvidenceCandidate(
                        tenant_id=tenant,
                        source_instance_id=source_instance_id,
                        source_item_key=event.source_item_id,
                        revision_key=event.evidence_id,
                        predecessor_revision_key=(
                            _predecessor_revision(request.evidence, event)
                            if capability != RevisionCapability.IMMUTABLE_EVENT
                            else None
                        ),
                        revision_order=(
                            order
                            if capability == RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
                            else None
                        ),
                        kind=_evidence_kind(event.source_id),
                        content=event.content,
                        source_created_at=event.event_time,
                        source_updated_at=event.event_time,
                        source_locator=(
                            f"benchmark://{request.benchmark_version}/{event.source_id}/"
                            f"{event.source_item_id}/{event.evidence_id}"
                        ),
                        access=AccessLabel(
                            tenant_id=tenant,
                            required_compartments=(
                                frozenset()
                                if event.access_scope == "company_all"
                                else frozenset({event.access_scope})
                            ),
                        ),
                        attributes=(("benchmark_evidence_id", event.evidence_id),),
                    ),
                    f"world-model-append-{event.evidence_id}",
                )
                if result.disposition == AppendDisposition.DUPLICATE:
                    raise RuntimeError(
                        f"unexpected duplicate benchmark Evidence {event.evidence_id}"
                    )
                benchmark_evidence_by_runtime[result.evidence.evidence_id] = event.evidence_id
                self._bind_event(
                    event,
                    tenant,
                    worker,
                    result.evidence.evidence_id,
                    source_instance_id,
                    object_ids,
                    request.objects,
                )
                evidence_receipts.append(
                    RuntimeEvidenceReceipt(
                        benchmark_evidence_id=event.evidence_id,
                        runtime_evidence_id=str(result.evidence.evidence_id),
                        append_disposition=result.disposition.value,
                        semantic_route=result.semantic_route.value,
                    )
                )
            workflow_observations = self._drain(
                tenant,
                worker,
                execution_id,
                benchmark_evidence_by_runtime,
                benchmark_object_by_runtime,
            )
            state, propositions = self._snapshot(
                tenant,
                worker,
                events[-1].evidence_id,
                object_ids,
                benchmark_evidence_by_runtime,
                benchmark_object_by_runtime,
                evidence_scope_by_benchmark,
            )
            answers: list[RuntimeAnswerObservation] = []
            if ask_questions:
                for question in questions_by_evidence.get(events[-1].evidence_id, ()):
                    answer = self._ask(
                        tenant,
                        question,
                        benchmark_evidence_by_runtime,
                    )
                    answers.append(answer)
            total_semantic_calls += sum(item.semantic_calls for item in workflow_observations)
            total_semantic_calls += sum(item.semantic_calls for item in answers)
            total_searches += sum(item.searches for item in workflow_observations)
            total_searches += sum(item.searches for item in answers)
            batches.append(
                RuntimeBatchObservation(
                    batch_id=events[-1].batch_id,
                    after_evidence_id=events[-1].evidence_id,
                    evidence=tuple(evidence_receipts),
                    workflows=workflow_observations,
                    current_state=state,
                    current_propositions=propositions,
                    answers=tuple(answers),
                )
            )
        learned_outputs: tuple[RuntimeLearningOutput, ...] = ()
        learning_status = LearningRuntimeStatus.UNSUPPORTED
        learning_error = None
        if self._learning_runner is not None:
            try:
                learned_outputs = self._learning_runner.run(
                    tenant,
                    worker,
                    request.learning_trajectories,
                    request.learning_tasks,
                )
                learning_status = LearningRuntimeStatus.COMPLETED
            except Exception as error:
                learning_status = LearningRuntimeStatus.FAILED
                learning_error = f"{type(error).__name__}: {error}"
        return WorldModelRuntimeObservation(
            benchmark_version=request.benchmark_version,
            execution_id=execution_id,
            tenant_id=str(tenant),
            completed_through_evidence_id=(None if not batches else batches[-1].after_evidence_id),
            batches=tuple(batches),
            learning_status=learning_status,
            learned_outputs=learned_outputs,
            learning_error=learning_error,
            semantic_calls=total_semantic_calls,
            searches=total_searches,
        )

    def _register_sources(
        self,
        request: WorldModelRunRequest,
        tenant: TenantId,
    ) -> dict[str, SourceInstanceId]:
        capabilities = _source_capabilities(request.evidence)
        result: dict[str, SourceInstanceId] = {}
        for source in request.sources:
            source_id = SourceInstanceId(f"world-model-{_safe(source.source_id)}")
            self._application.evidence.register_source(
                RuntimeSourceDescriptor(
                    tenant_id=tenant,
                    source_instance_id=source_id,
                    descriptor_version=1,
                    source_type=f"synthetic_{source.source_id}",
                    semantic_role=source.semantics,
                    authority_notes=source.authority_notes,
                    freshness_notes="Frozen world-model v1 Evidence stream.",
                    revision_capability=capabilities[source.source_id],
                )
            )
            result[source.source_id] = source_id
        return result

    def _register_objects(
        self,
        request: WorldModelRunRequest,
        tenant: TenantId,
        source_ids: dict[str, SourceInstanceId],
    ) -> dict[str, ObjectId]:
        result: dict[str, ObjectId] = {}
        for item in request.objects:
            registered = self._application.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant,
                    kind=_object_kind(item.kind),
                    canonical_name=item.name,
                ),
                f"world-model-register-{item.object_id}",
            ).object
            result[item.object_id] = registered.object_id
        used_pairs = {
            (event.source_id, object_id)
            for event in request.evidence
            for object_id in event.bound_object_ids
        }
        for source_id, object_id in sorted(used_pairs):
            self._application.objects.add_source_reference(
                AddSourceReferenceRequest(
                    tenant_id=tenant,
                    object_id=result[object_id],
                    source_reference=_object_reference(source_ids[source_id], object_id),
                ),
                f"world-model-source-ref-{source_id}-{object_id}",
            )
        return result

    def _bind_event(
        self,
        event: EvidenceEvent,
        tenant: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        source_id: SourceInstanceId,
        object_ids: dict[str, ObjectId],
        objects: tuple[BenchmarkObject, ...],
    ) -> None:
        object_by_id = {item.object_id: item for item in objects}
        spans = _binding_spans(event.content, event.bound_object_ids, object_by_id)
        for ordinal, (object_id, mention) in enumerate(
            zip(event.bound_object_ids, spans, strict=True),
            start=1,
        ):
            binding = self._application.objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=evidence_id,
                    mention=mention,
                    resolver_version="world-model-gold-bound-v1",
                    principal=principal,
                    source_reference=_object_reference(source_id, object_id),
                ),
                f"world-model-bind-{event.evidence_id}-{ordinal}",
            )
            if tuple(binding.binding.object_ids) != (object_ids[object_id],):
                raise RuntimeError(
                    f"benchmark binding for {event.evidence_id}/{object_id} did not resolve"
                )

    def _drain(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        execution_id: str,
        evidence_ids: dict[EvidenceId, str],
        object_ids: dict[ObjectId, str],
    ) -> tuple[RuntimeWorkflowObservation, ...]:
        observations: list[RuntimeWorkflowObservation] = []
        for _iteration in range(1_000):
            activity = False
            assimilation = self._application.assimilation.run_once(
                tenant,
                principal,
                f"world-model-assimilation-{_safe(execution_id)}",
                limit=100,
                drain=True,
            )
            if assimilation:
                activity = True
            for assimilation_result in assimilation:
                if isinstance(assimilation_result, AssimilationBatchWorkResult):
                    batch = assimilation_result.batch
                    outcome = batch.terminal_outcome
                    status = batch.status
                    triggers = tuple(item.evidence_id for item in batch.members)
                    last_error_code = batch.last_error_code
                elif isinstance(assimilation_result, AssimilationWorkResult):
                    job = assimilation_result.job
                    outcome = job.terminal_outcome
                    status = job.status
                    triggers = (job.evidence_id,)
                    last_error_code = job.last_error_code
                else:
                    raise TypeError("unknown assimilation work result")
                observations.append(
                    _workflow_observation(
                        "assimilation",
                        status.value,
                        triggers,
                        outcome,
                        last_error_code,
                        evidence_ids,
                        object_ids,
                        replayed=assimilation_result.replayed,
                    )
                )
                if status not in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                    continue
            routed = 0
            while (
                self._application.reconciliation.route_evidence_once(
                    tenant,
                    principal,
                    f"world-model-reconcile-route-{_safe(execution_id)}",
                )
                is not None
            ):
                routed += 1
            activity |= routed > 0
            reconciliation = self._application.reconciliation.work_once(
                tenant,
                principal,
                f"world-model-reconcile-work-{_safe(execution_id)}",
                limit=100,
            )
            if reconciliation:
                activity = True
            for reconciliation_result in reconciliation:
                scope = reconciliation_result.scope
                triggers = tuple(
                    item
                    for item in (scope.old_head_evidence_id, scope.new_head_evidence_id)
                    if item is not None
                )
                observations.append(
                    _workflow_observation(
                        "reconciliation",
                        scope.status.value,
                        triggers,
                        reconciliation_result.outcome,
                        scope.last_error_code,
                        evidence_ids,
                        object_ids,
                        replayed=reconciliation_result.replayed,
                    )
                )
            if not activity:
                break
        else:
            raise RuntimeError("world-model workflow drain exceeded its progress bound")
        return tuple(observations)

    def _snapshot(
        self,
        tenant: TenantId,
        principal: PrincipalContext,
        after_evidence_id: str,
        object_ids: dict[str, ObjectId],
        evidence_ids: dict[EvidenceId, str],
        benchmark_object_by_runtime: dict[ObjectId, str],
        evidence_scope_by_benchmark: dict[str, str],
    ) -> tuple[tuple[RuntimeStateEntry, ...], tuple[RuntimePropositionEntry, ...]]:
        context = self._application.retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId(f"world-model-snapshot-{after_evidence_id}"),
                question="Capture the current benchmark runtime snapshot.",
                budget=RetrievalBudget(max_results=100, max_characters=100_000),
            ),
        )
        snapshot = self._application.object_states.load(
            tenant,
            principal,
            context.snapshot,
            tuple(object_ids[key] for key in sorted(object_ids)),
        )
        state = tuple(
            RuntimeStateEntry(
                object_id=benchmark_object_by_runtime[target.object_id],
                state_version=target.current.state_version,
                summary=(
                    target.current.summary
                    or "\n".join(entry.statement for entry in target.current.active_entries)
                    or "No active Object State entries."
                ),
                supporting_evidence_ids=tuple(
                    evidence_ids.get(item, f"runtime:{item}")
                    for item in target.current.supporting_evidence_ids
                ),
                access_scope=_evidence_access_scope(
                    tuple(
                        evidence_ids.get(item, f"runtime:{item}")
                        for item in target.current.supporting_evidence_ids
                    ),
                    evidence_scope_by_benchmark,
                ),
            )
            for target in snapshot.targets
            if target.current is not None
        )
        propositions = tuple(
            RuntimePropositionEntry(
                proposition_id=str(item.proposition_id),
                proposition_version=item.proposition_version,
                meaning=item.meaning,
                object_ids=tuple(
                    benchmark_object_by_runtime.get(object_id, f"runtime:{object_id}")
                    for object_id in item.object_ids
                ),
                basis_evidence_ids=tuple(
                    evidence_ids.get(evidence_id, f"runtime:{evidence_id}")
                    for evidence_id in item.basis_evidence_ids
                ),
                access_scope=_access_scope(item.access.required_compartments),
            )
            for item in self._application.memory.current(tenant, principal)
        )
        return state, propositions

    def _ask(
        self,
        tenant: TenantId,
        question: PublicQuestion,
        evidence_ids: dict[EvidenceId, str],
    ) -> RuntimeAnswerObservation:
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId(f"world-model-question-{question.question_id}"),
            compartments=(
                frozenset()
                if question.principal_scope == "company_all"
                else frozenset({question.principal_scope})
            ),
            policy_version=1,
        )
        try:
            answer = self._application.answering.ask(
                QuestionRequest(
                    tenant_id=tenant,
                    question_run_id=RunId(f"world-model-question-{question.question_id}"),
                    principal=principal,
                    question=question.question,
                    config=self._semantic_config,
                )
            )
        except Exception as error:
            return RuntimeAnswerObservation(
                question_id=question.question_id,
                answer=f"Fyralis produced no answer: {type(error).__name__}: {error}",
                error_type=type(error).__name__,
            )
        cited = tuple(
            dict.fromkeys(
                evidence_ids.get(citation.evidence_id, f"runtime:{citation.evidence_id}")
                for segment in answer.segments
                for citation in segment.citations
            )
        )
        return RuntimeAnswerObservation(
            question_id=question.question_id,
            answer=_benchmark_answer_text(answer.rendered_text, evidence_ids),
            cited_evidence_ids=cited,
            semantic_calls=answer.semantic_calls,
            searches=answer.searches,
        )


@dataclass(frozen=True)
class CodexWorldModelProjectorConfig:
    model: str = "gpt-5.6-sol"
    reasoning_effort: str = "medium"
    timeout_seconds: float = 300.0
    executable: str = "codex"

    def __post_init__(self) -> None:
        if not self.model.strip() or not self.reasoning_effort.strip():
            raise ValueError("world-model projector model settings cannot be blank")
        if self.timeout_seconds <= 0:
            raise ValueError("world-model projector timeout must be positive")


ProjectorProcessRunner = Callable[
    [tuple[str, ...], str, Path, float], subprocess.CompletedProcess[str]
]


class CodexWorldModelProjector:
    """One explicitly opt-in, gold-blind semantic projection call."""

    def __init__(
        self,
        config: CodexWorldModelProjectorConfig,
        *,
        runner: ProjectorProcessRunner | None = None,
    ) -> None:
        self.config = config
        self._runner = runner or _run_projector_process
        self.call_count = 0

    def project(
        self,
        request: WorldModelRunRequest,
        observation: WorldModelRuntimeObservation,
    ) -> BenchmarkSubmission:
        if self.call_count:
            raise RuntimeError("world-model projector has a one-call hard limit")
        with tempfile.TemporaryDirectory(prefix="fyralis-world-model-projector-") as directory:
            workspace = Path(directory)
            schema_path = workspace / "benchmark-submission.schema.json"
            response_path = workspace / "benchmark-submission.json"
            schema_path.write_text(
                json.dumps(BenchmarkSubmission.model_json_schema()), encoding="utf-8"
            )
            command = _projector_command(self.config, workspace, schema_path, response_path)
            prompt = _projection_prompt(request, observation)
            self.call_count += 1
            completed = self._runner(command, prompt, workspace, self.config.timeout_seconds)
            if completed.returncode != 0:
                raise RuntimeError(
                    f"world-model projector exited with status {completed.returncode}: "
                    f"{completed.stderr[-2_000:]}"
                )
            payload = response_path.read_bytes()
            if len(payload) > _MAX_PROJECTOR_RESPONSE_BYTES:
                raise RuntimeError("world-model projector response exceeded its byte limit")
            submission = BenchmarkSubmission.model_validate_json(payload)
            if submission.benchmark_version != request.benchmark_version:
                raise RuntimeError("world-model projector changed the benchmark version")
            return submission


def benchmark_receipt(
    *,
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
    provider_id: str,
    model_version: str,
    projection_mode: str,
    gold_blind_projection: bool | None,
    benchmark_manifest_digest: str,
    runtime_manifest: dict[str, str],
    submission: BenchmarkSubmission | None = None,
    score: BenchmarkScore | None = None,
    divergences: tuple[WorldModelDivergence, ...] = (),
    system_call_records: tuple[dict[str, JsonValue], ...] = (),
    projector_call_count: int = 0,
    projection_fidelity_checked: bool = False,
    projection_fidelity_issues: tuple[ProjectionFidelityIssue, ...] = (),
) -> WorldModelBenchmarkReceipt:
    runtime_manifest_digest = hashlib.sha256(
        json.dumps(runtime_manifest, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return WorldModelBenchmarkReceipt(
        benchmark_version=request.benchmark_version,
        execution_id=observation.execution_id,
        provider_id=provider_id,
        model_version=model_version,
        gold_blind_runtime=True,
        projection_mode=projection_mode,
        gold_blind_projection=gold_blind_projection,
        benchmark_manifest_digest=benchmark_manifest_digest,
        runtime_manifest_digest=runtime_manifest_digest,
        runtime_manifest=runtime_manifest,
        request_digest=_digest(request),
        observation_digest=_digest(observation),
        submission_digest=None if submission is None else _digest(submission),
        observation=observation,
        submission=submission,
        score=score,
        divergences=divergences,
        system_call_records=system_call_records,
        projector_call_count=projector_call_count,
        projection_fidelity_passed=(
            None if not projection_fidelity_checked else not projection_fidelity_issues
        ),
        projection_fidelity_issues=projection_fidelity_issues,
    )


def _ordered_batches(evidence: tuple[EvidenceEvent, ...]) -> tuple[tuple[EvidenceEvent, ...], ...]:
    result: list[tuple[EvidenceEvent, ...]] = []
    pending: list[EvidenceEvent] = []
    current: str | None = None
    for item in evidence:
        if current is not None and item.batch_id != current:
            result.append(tuple(pending))
            pending = []
        current = item.batch_id
        pending.append(item)
    if pending:
        result.append(tuple(pending))
    return tuple(result)


def _source_capabilities(
    evidence: tuple[EvidenceEvent, ...],
) -> dict[str, RevisionCapability]:
    counts: dict[tuple[str, str], int] = {}
    for item in evidence:
        key = (item.source_id, item.source_item_id)
        counts[key] = counts.get(key, 0) + 1
    revised_sources = {source for (source, _), count in counts.items() if count > 1}
    return {
        item.source_id: (
            RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
            if item.source_id in revised_sources
            else RevisionCapability.IMMUTABLE_EVENT
        )
        for item in evidence
    }


def _revision_orders(evidence: tuple[EvidenceEvent, ...]) -> dict[tuple[str, str, str], int]:
    next_order: dict[tuple[str, str], int] = {}
    result: dict[tuple[str, str, str], int] = {}
    for item in evidence:
        key = (item.source_id, item.source_item_id)
        order = next_order.get(key, 0) + 1
        next_order[key] = order
        result[(item.source_id, item.source_item_id, item.evidence_id)] = order
    return result


def _predecessor_revision(evidence: tuple[EvidenceEvent, ...], target: EvidenceEvent) -> str | None:
    prior = [
        item
        for item in evidence
        if item.source_id == target.source_id
        and item.source_item_id == target.source_item_id
        and item.ordinal < target.ordinal
    ]
    return None if not prior else max(prior, key=lambda item: item.ordinal).evidence_id


def _object_reference(source_id: SourceInstanceId, object_id: str) -> SourceReferenceInput:
    return SourceReferenceInput(
        source_instance_id=source_id,
        namespace="world_model_object_id",
        value=object_id,
    )


def _binding_spans(
    content: str,
    object_ids: tuple[str, ...],
    objects: dict[str, BenchmarkObject],
) -> tuple[Mention, ...]:
    word_spans = tuple(re.finditer(r"[A-Za-z0-9][A-Za-z0-9'_-]*", content))
    if len(word_spans) < len(object_ids):
        raise ValueError("benchmark Evidence lacks enough text spans for trusted Object bindings")
    used: set[tuple[int, int]] = set()
    result: list[Mention] = []
    for object_id in object_ids:
        item = objects[object_id]
        candidates = (item.name, *reversed(item.name.split()), *object_id.split("_"))
        selected: tuple[int, int] | None = None
        for candidate in candidates:
            match = re.search(rf"\b{re.escape(candidate)}\b", content, flags=re.IGNORECASE)
            if match is not None and (match.start(), match.end()) not in used:
                selected = (match.start(), match.end())
                break
        if selected is None:
            match = next(item for item in word_spans if (item.start(), item.end()) not in used)
            selected = (match.start(), match.end())
        used.add(selected)
        result.append(
            Mention(
                text=content[selected[0] : selected[1]],
                start=selected[0],
                end=selected[1],
            )
        )
    return tuple(result)


def _object_kind(kind: str) -> ObjectKind:
    return {
        "person": ObjectKind.PERSON,
        "project": ObjectKind.PROJECT,
        "product": ObjectKind.SYSTEM,
        "requirement": ObjectKind.SYSTEM,
        "workflow": ObjectKind.SYSTEM,
        "metric": ObjectKind.SYSTEM,
        "company": ObjectKind.ORGANIZATION,
        "customer": ObjectKind.ORGANIZATION,
        "team": ObjectKind.ORGANIZATION,
        "vendor": ObjectKind.ORGANIZATION,
        "contract": ObjectKind.OTHER,
        "incident": ObjectKind.OTHER,
    }.get(kind, ObjectKind.OTHER)


def _evidence_kind(source_id: str) -> EvidenceKind:
    if source_id in {"slack", "customer_email"}:
        return EvidenceKind.MESSAGE
    if source_id == "jira":
        return EvidenceKind.TICKET
    if source_id == "notion":
        return EvidenceKind.DOCUMENT
    return EvidenceKind.EVENT


def _workflow_observation(
    kind: str,
    status: str,
    triggers: tuple[EvidenceId, ...],
    outcome: SemanticRunOutcome | None,
    error_code: str | None,
    evidence_ids: dict[EvidenceId, str],
    object_ids: dict[ObjectId, str],
    *,
    replayed: bool = False,
) -> RuntimeWorkflowObservation:
    investigation = None if outcome is None else outcome.investigation_receipt
    return RuntimeWorkflowObservation(
        workflow_kind=kind,
        status=status,
        trigger_evidence_ids=tuple(evidence_ids.get(item, f"runtime:{item}") for item in triggers),
        disposition=None if outcome is None else outcome.disposition.value,
        semantic_calls=0 if outcome is None else outcome.semantic_calls,
        searches=0 if outcome is None else outcome.searches,
        updated_object_ids=(
            ()
            if outcome is None or outcome.object_state_receipt is None
            else tuple(
                object_ids.get(item.object_id, f"runtime:{item.object_id}")
                for item in outcome.object_state_receipt.updates
            )
        ),
        trigger_accounting=(
            ()
            if outcome is None
            else tuple(
                RuntimeTriggerAccounting(
                    evidence_id=evidence_ids.get(item.evidence_id, f"runtime:{item.evidence_id}"),
                    disposition=item.disposition.value,
                )
                for item in outcome.trigger_accounting
            )
        ),
        replayed=replayed or (False if outcome is None else outcome.replayed),
        opened_investigation_ids=(
            () if investigation is None else investigation.opened_investigation_ids
        ),
        deduplicated_investigation_ids=(
            () if investigation is None else investigation.deduplicated_investigation_ids
        ),
        kept_open_investigation_ids=(
            () if investigation is None else investigation.kept_open_investigation_ids
        ),
        resolved_investigation_ids=(
            () if investigation is None else investigation.resolved_investigation_ids
        ),
        rejected_investigation_ids=(
            () if investigation is None else investigation.rejected_investigation_ids
        ),
        expired_investigation_ids=(
            () if investigation is None else investigation.expired_investigation_ids
        ),
        open_investigation_backlog=(
            0 if investigation is None else investigation.open_investigation_backlog
        ),
        error_code=error_code or (None if outcome is None else outcome.error_code),
    )


def _projector_command(
    config: CodexWorldModelProjectorConfig,
    workspace: Path,
    schema_path: Path,
    response_path: Path,
) -> tuple[str, ...]:
    return (
        config.executable,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--disable",
        "shell_tool",
        "--disable",
        "unified_exec",
        "--disable",
        "apps",
        "--disable",
        "multi_agent",
        "--config",
        'approval_policy="never"',
        "--config",
        'web_search="disabled"',
        "--config",
        'shell_environment_policy.inherit="none"',
        "--model",
        config.model,
        "--config",
        f'model_reasoning_effort="{config.reasoning_effort}"',
        "--cd",
        str(workspace),
        "--output-schema",
        str(schema_path),
        "--output-last-message",
        str(response_path),
        "-",
    )


def _projection_prompt(
    request: WorldModelRunRequest,
    observation: WorldModelRuntimeObservation,
) -> str:
    payload = {
        "projection_contract": build_projection_contract(request).model_dump(mode="json"),
        "fyralis_runtime_observation": observation.model_dump(mode="json"),
    }
    return (
        "You are the gold-blind semantic projection stage for Fyralis world-model benchmark v1. "
        "Return exactly one JSON object matching the supplied BenchmarkSubmission schema. You "
        "must describe only what Fyralis actually produced; do not repair, improve, or infer a "
        "belief on Fyralis's behalf. Raw Evidence and Learning trajectories are intentionally "
        "absent. The public dimensions and relationship vocabulary are output labels, not expected "
        "answers. Emit one operation record for every Evidence ID, using an "
        "empty effects list when Fyralis made no corresponding State effect. Project the full "
        "current semantic state and active relationships at the five checkpoint Evidence IDs from "
        "the observed State and Propositions. Project question support only from Fyralis's actual "
        "answer and citations. Emit learning rows only for learned outputs present in the runtime "
        "observation; an empty learning list is required when Fyralis produced none. Preserve all "
        "benchmark IDs exactly. Do not use files, tools, browsing, or unstated knowledge.\n\n"
        "GOLD_BLIND_INPUT_JSON_BEGIN\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + "\nGOLD_BLIND_INPUT_JSON_END\n"
    )


def _run_projector_process(
    command: tuple[str, ...],
    prompt: str,
    workspace: Path,
    timeout_seconds: float,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        input=prompt,
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout_seconds,
    )


def _public_trajectory_id(trajectory: RuntimeLearningTrajectory) -> str:
    matches = {
        match
        for entry in trajectory.entries
        for match in re.findall(r"TR-[A-Z0-9-]+", entry.statement)
    }
    if len(matches) != 1:
        raise RuntimeError("runtime Learning trajectory lost its public benchmark identity")
    return cast(str, next(iter(matches)))


def _benchmark_answer_text(text: str, evidence_ids: dict[EvidenceId, str]) -> str:
    result = text
    for runtime_id, benchmark_id in evidence_ids.items():
        result = result.replace(str(runtime_id), benchmark_id)
    return result


def _display_name(object_id: str) -> str:
    return object_id.replace("_", " ").title()


def _safe(value: str) -> str:
    return _SAFE.sub("-", value).strip("-") or "run"


def _access_scope(compartments: frozenset[str]) -> str:
    return "company_all" if not compartments else "&".join(sorted(compartments))


def _evidence_access_scope(
    evidence_ids: tuple[str, ...],
    evidence_scope_by_benchmark: dict[str, str],
) -> str:
    scopes = {
        evidence_scope_by_benchmark.get(evidence_id, f"unknown:{evidence_id}")
        for evidence_id in evidence_ids
        if evidence_scope_by_benchmark.get(evidence_id) != "company_all"
    }
    return "company_all" if not scopes else "&".join(sorted(scopes))


def _runtime_item_objects(item: RuntimeStateEntry | RuntimePropositionEntry) -> tuple[str, ...]:
    if isinstance(item, RuntimeStateEntry):
        return (item.object_id,)
    return item.object_ids


def _runtime_item_evidence(item: RuntimeStateEntry | RuntimePropositionEntry) -> tuple[str, ...]:
    if isinstance(item, RuntimeStateEntry):
        return item.supporting_evidence_ids
    return item.basis_evidence_ids


def _changed_runtime_objects(
    previous: RuntimeBatchObservation | None,
    current: RuntimeBatchObservation,
) -> set[str]:
    previous_state = (
        {}
        if previous is None
        else {
            (item.object_id, item.access_scope): (
                item.summary,
                tuple(sorted(item.supporting_evidence_ids)),
            )
            for item in previous.current_state
        }
    )
    current_state = {
        (item.object_id, item.access_scope): (
            item.summary,
            tuple(sorted(item.supporting_evidence_ids)),
        )
        for item in current.current_state
    }
    changed = {
        object_id
        for object_id, access_scope in set(previous_state) | set(current_state)
        if previous_state.get((object_id, access_scope))
        != current_state.get((object_id, access_scope))
    }
    previous_propositions = (
        set()
        if previous is None
        else {
            (
                item.meaning,
                tuple(sorted(item.object_ids)),
                tuple(sorted(item.basis_evidence_ids)),
                item.access_scope,
            )
            for item in previous.current_propositions
        }
    )
    current_propositions = {
        (
            item.meaning,
            tuple(sorted(item.object_ids)),
            tuple(sorted(item.basis_evidence_ids)),
            item.access_scope,
        )
        for item in current.current_propositions
    }
    for proposition in previous_propositions ^ current_propositions:
        changed.update(proposition[1])
    return changed


def _learning_prediction_signature(item: LearningPrediction) -> tuple[Any, ...]:
    return (
        item.operation,
        item.object_id,
        item.dimension_id,
        json.dumps(item.value, sort_keys=True, separators=(",", ":")),
        frozenset(item.supporting_trajectory_ids),
        frozenset(item.counterexample_trajectory_ids),
    )


def _learning_output_signature(item: RuntimeLearningOutput) -> tuple[Any, ...]:
    return (
        item.operation,
        item.object_id,
        item.dimension_id,
        json.dumps(item.value, sort_keys=True, separators=(",", ":")),
        frozenset(item.supporting_trajectory_ids),
        frozenset(item.counterexample_trajectory_ids),
    )


def _json_value(value: Any) -> JsonValue:
    if value is None:
        return None
    if isinstance(value, Contract):
        return cast(JsonValue, value.model_dump(mode="json"))
    return cast(JsonValue, json.loads(json.dumps(value, default=str)))


def _normalized_field(value: Contract, field: str) -> JsonValue:
    item = getattr(value, field)
    if field.endswith("_ids"):
        return sorted(item)
    if hasattr(item, "value"):
        return cast(JsonValue, item.value)
    return _json_value(item)


def _digest(value: Contract) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


__all__ = [
    "CodexWorldModelProjector",
    "CodexWorldModelProjectorConfig",
    "FyralisWorldModelRunner",
    "LearningRuntimeStatus",
    "LearningTask",
    "ProjectionFidelityIssue",
    "PublicQuestion",
    "RelationshipDefinition",
    "RuntimeAnswerObservation",
    "RuntimeBatchObservation",
    "RuntimeEvidenceReceipt",
    "RuntimeLearningOutput",
    "RuntimePropositionEntry",
    "RuntimeStateEntry",
    "RuntimeWorkflowObservation",
    "WorldModelBenchmarkReceipt",
    "WorldModelDivergence",
    "WorldModelLearningRunner",
    "WorldModelProjectionContract",
    "WorldModelRunRequest",
    "WorldModelRuntimeObservation",
    "benchmark_receipt",
    "build_gold_blind_request",
    "build_projection_contract",
    "diagnose_submission",
    "project_and_score",
    "validate_projection_fidelity",
]
