from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

from fyralis.foundation import Contract

JsonScalar = str | int | bool
SemanticValue = dict[str, JsonScalar]


class GoldOperation(StrEnum):
    ADD = "ADD"
    REVISE = "REVISE"
    CLOSE = "CLOSE"
    NO_CHANGE = "NO_CHANGE"


class EvidenceDisposition(StrEnum):
    CURRENT_STATE_BASIS = "CURRENT_STATE_BASIS"
    CURRENT_STATE_AND_HISTORY_CONTEXT = "CURRENT_STATE_AND_HISTORY_CONTEXT"
    EVIDENCE_ONLY = "EVIDENCE_ONLY"
    HISTORY_ONLY = "HISTORY_ONLY"
    SOURCE_DESCRIPTOR_ONLY = "SOURCE_DESCRIPTOR_ONLY"


class Uncertainty(StrEnum):
    RESOLVED = "resolved"
    ATTRIBUTED = "attributed"
    UNRESOLVED = "unresolved"


class BenchmarkObject(Contract):
    object_id: Annotated[str, Field(min_length=1)]
    kind: Annotated[str, Field(min_length=1)]
    name: Annotated[str, Field(min_length=1)]
    description: Annotated[str, Field(min_length=1)]


class SourceDescriptor(Contract):
    source_id: Annotated[str, Field(min_length=1)]
    name: Annotated[str, Field(min_length=1)]
    semantics: Annotated[str, Field(min_length=1)]
    authority_notes: Annotated[str, Field(min_length=1)]


class DimensionDefinition(Contract):
    dimension_id: Annotated[str, Field(min_length=1)]
    question: Annotated[str, Field(min_length=1)]
    applicable_object_kinds: Annotated[tuple[str, ...], Field(min_length=1)]


class EvidenceEvent(Contract):
    evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    ordinal: Annotated[int, Field(ge=1)]
    batch_id: Annotated[str, Field(pattern=r"^B[0-9]{2}$")]
    source_id: Annotated[str, Field(min_length=1)]
    source_item_id: Annotated[str, Field(min_length=1)]
    event_time: datetime
    arrival_time: datetime
    bound_object_ids: Annotated[tuple[str, ...], Field(min_length=1)]
    content: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    tests: Annotated[tuple[str, ...], Field(min_length=1)]


class StateTransition(Contract):
    transition_id: Annotated[str, Field(pattern=r"^ST[0-9]{3}$")]
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    batch_id: Annotated[str, Field(pattern=r"^B[0-9]{2}$")]
    operation: GoldOperation
    object_id: Annotated[str, Field(min_length=1)]
    dimension_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    belief: str | None
    value: SemanticValue
    basis_evidence_ids: tuple[str, ...]
    history_evidence_ids: tuple[str, ...] = ()
    uncertainty: Uncertainty | None
    supersedes_transition_ids: tuple[str, ...] = ()
    closed_meaning: str | None = None
    rationale: Annotated[str, Field(min_length=1)]

    @property
    def state_key(self) -> str:
        return state_key(self.object_id, self.dimension_id, self.access_scope)


class ExpectedStateEffect(Contract):
    operation: GoldOperation
    object_id: Annotated[str, Field(min_length=1)]
    dimension_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    transition_id: Annotated[str, Field(pattern=r"^ST[0-9]{3}$")]


class GoldOperationRecord(Contract):
    evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    expected_effects: tuple[ExpectedStateEffect, ...]
    state_write_expected: bool
    evidence_disposition: EvidenceDisposition
    rationale: Annotated[str, Field(min_length=1)]


class RelationshipTransition(Contract):
    relationship_id: Annotated[str, Field(pattern=r"^REL-[A-Z0-9-]+$")]
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    operation: GoldOperation
    from_object_id: Annotated[str, Field(min_length=1)]
    relation_type: Annotated[str, Field(min_length=1)]
    to_object_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    belief: str | None
    basis_evidence_ids: tuple[str, ...]
    rationale: Annotated[str, Field(min_length=1)]


class StateEntry(Contract):
    object_id: Annotated[str, Field(min_length=1)]
    dimension_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    belief: Annotated[str, Field(min_length=1)]
    value: SemanticValue
    basis_evidence_ids: tuple[str, ...]
    history_evidence_ids: tuple[str, ...] = ()
    uncertainty: Uncertainty

    @property
    def state_key(self) -> str:
        return state_key(self.object_id, self.dimension_id, self.access_scope)


class RelationshipEntry(Contract):
    relationship_id: Annotated[str, Field(pattern=r"^REL-[A-Z0-9-]+$")]
    from_object_id: Annotated[str, Field(min_length=1)]
    relation_type: Annotated[str, Field(min_length=1)]
    to_object_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    belief: Annotated[str, Field(min_length=1)]
    basis_evidence_ids: tuple[str, ...]


class Checkpoint(Contract):
    checkpoint_id: Annotated[str, Field(pattern=r"^CP-[0-9]{3}$")]
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    evaluation_time: datetime
    current_state: tuple[StateEntry, ...]
    active_relationships: tuple[RelationshipEntry, ...]
    evidence_only_ids: tuple[str, ...]
    historical_only_ids: tuple[str, ...]


class AnswerabilityQuestion(Contract):
    question_id: Annotated[str, Field(pattern=r"^Q-[0-9]{3}-[0-9]{2}$")]
    checkpoint_id: Annotated[str, Field(pattern=r"^CP-[0-9]{3}$")]
    principal_scope: Annotated[str, Field(min_length=1)]
    question: Annotated[str, Field(min_length=1)]
    required_current_state_keys: tuple[str, ...]
    required_historical_evidence_ids: tuple[str, ...]
    required_relationship_ids: tuple[str, ...]
    required_evidence_ids: tuple[str, ...]
    ideal_answer: Annotated[str, Field(min_length=1)]


class LearningTrajectory(Contract):
    trajectory_id: Annotated[str, Field(pattern=r"^TR-[A-Z0-9-]+$")]
    workflow_object_id: Annotated[str, Field(min_length=1)]
    subject_object_id: Annotated[str, Field(min_length=1)]
    regulated_launch: bool
    eligible: bool
    handoff_time: datetime
    completion_time: datetime
    delay_days: Annotated[int, Field(ge=0)]
    exclusion_reason: str | None = None


class LearningExpectation(Contract):
    learning_id: Annotated[str, Field(pattern=r"^L-[0-9]{2}$")]
    operation: GoldOperation
    object_id: str | None
    dimension_id: str | None
    belief: str | None
    value: SemanticValue
    supporting_trajectory_ids: tuple[str, ...]
    counterexample_trajectory_ids: tuple[str, ...]
    rationale: Annotated[str, Field(min_length=1)]


class PredictedStateEffect(Contract):
    operation: GoldOperation
    object_id: Annotated[str, Field(min_length=1)]
    dimension_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]


class OperationPrediction(Contract):
    evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    effects: tuple[PredictedStateEffect, ...]


class CheckpointPrediction(Contract):
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    current_state: tuple[StateEntry, ...]
    active_relationships: tuple[RelationshipEntry, ...]


class QuestionPrediction(Contract):
    question_id: Annotated[str, Field(pattern=r"^Q-[0-9]{3}-[0-9]{2}$")]
    current_state_keys: tuple[str, ...]
    historical_evidence_ids: tuple[str, ...]
    relationship_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    answer: Annotated[str, Field(min_length=1)]


class LearningPrediction(Contract):
    learning_id: Annotated[str, Field(pattern=r"^L-[0-9]{2}$")]
    operation: GoldOperation
    object_id: str | None
    dimension_id: str | None
    value: SemanticValue
    supporting_trajectory_ids: tuple[str, ...]
    counterexample_trajectory_ids: tuple[str, ...]


class BenchmarkSubmission(Contract):
    benchmark_version: Annotated[str, Field(min_length=1)]
    operations: tuple[OperationPrediction, ...]
    checkpoints: tuple[CheckpointPrediction, ...]
    questions: tuple[QuestionPrediction, ...]
    learnings: tuple[LearningPrediction, ...]

    @classmethod
    def load(cls, path: Path) -> BenchmarkSubmission:
        return cls.model_validate_json(path.read_text())


class BenchmarkMetrics(Contract):
    dimension_precision_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    dimension_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    belief_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    fusion_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    temporal_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    lifecycle_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    attribution_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    uncertainty_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    relationship_precision_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    relationship_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    question_support_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    learning_precision_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    learning_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    compactness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    provenance_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    access_correctness_ppm: Annotated[int, Field(ge=0, le=1_000_000)]


class BenchmarkScore(Contract):
    benchmark_version: str
    metrics: BenchmarkMetrics
    failures: tuple[str, ...]
    passed: bool


@dataclass(frozen=True)
class WorldModelBenchmark:
    root: Path
    benchmark_version: str
    objects: tuple[BenchmarkObject, ...]
    sources: tuple[SourceDescriptor, ...]
    dimensions: tuple[DimensionDefinition, ...]
    evidence: tuple[EvidenceEvent, ...]
    state_transitions: tuple[StateTransition, ...]
    operations: tuple[GoldOperationRecord, ...]
    relationship_transitions: tuple[RelationshipTransition, ...]
    checkpoints: tuple[Checkpoint, ...]
    questions: tuple[AnswerabilityQuestion, ...]
    learning_trajectories: tuple[LearningTrajectory, ...]
    learning_expectations: tuple[LearningExpectation, ...]
    coverage: dict[str, Any]

    @classmethod
    def load(cls, root: Path, *, verify_manifest: bool = True) -> WorldModelBenchmark:
        if verify_manifest:
            verify_freeze_manifest(root)
        objects_doc = _load_json(root / "objects.yaml")
        sources_doc = _load_json(root / "sources.yaml")
        dimensions_doc = _load_json(root / "dimensions.yaml")
        version = _required_string(objects_doc, "benchmark_version")
        for document in (sources_doc, dimensions_doc):
            if _required_string(document, "benchmark_version") != version:
                raise ValueError("benchmark version differs across descriptor files")
        checkpoints = tuple(
            Checkpoint.model_validate_json(path.read_text())
            for path in sorted((root / "checkpoints").glob("checkpoint_*.json"))
        )
        benchmark = cls(
            root=root,
            benchmark_version=version,
            objects=_tuple_from_document(objects_doc, "objects", BenchmarkObject),
            sources=_tuple_from_document(sources_doc, "sources", SourceDescriptor),
            dimensions=_tuple_from_document(dimensions_doc, "dimensions", DimensionDefinition),
            evidence=_load_jsonl(root / "evidence.jsonl", EvidenceEvent),
            state_transitions=_load_jsonl(root / "gold_state.jsonl", StateTransition),
            operations=_load_jsonl(root / "gold_operations.jsonl", GoldOperationRecord),
            relationship_transitions=_load_jsonl(
                root / "gold_relationships.jsonl", RelationshipTransition
            ),
            checkpoints=checkpoints,
            questions=_load_jsonl(root / "questions.jsonl", AnswerabilityQuestion),
            learning_trajectories=_load_jsonl(
                root / "learning" / "trajectories.jsonl", LearningTrajectory
            ),
            learning_expectations=_load_jsonl(
                root / "learning" / "expected_learnings.jsonl", LearningExpectation
            ),
            coverage=_load_json(root / "coverage.yaml"),
        )
        benchmark.validate()
        return benchmark

    def validate(self) -> None:
        errors: list[str] = []
        object_ids = _unique_values(self.objects, "object_id", errors)
        source_ids = _unique_values(self.sources, "source_id", errors)
        _unique_values(self.dimensions, "dimension_id", errors)
        evidence_ids = _unique_values(self.evidence, "evidence_id", errors)
        if len(self.objects) < 25 or len(self.objects) > 35:
            errors.append("object count must be between 25 and 35")
        if len(self.evidence) != 100:
            errors.append("evidence stream must contain exactly 100 events")
        expected_evidence_ids = [f"E{ordinal:03d}" for ordinal in range(1, 101)]
        if [item.evidence_id for item in self.evidence] != expected_evidence_ids:
            errors.append("evidence IDs must be ordered E001 through E100")
        if [item.ordinal for item in self.evidence] != list(range(1, 101)):
            errors.append("evidence ordinals must be ordered 1 through 100")
        evidence_by_id = {item.evidence_id: item for item in self.evidence}
        evidence_order = {item.evidence_id: item.ordinal for item in self.evidence}
        batches = Counter(item.batch_id for item in self.evidence)
        if batches != Counter({f"B{number:02d}": 5 for number in range(1, 21)}):
            errors.append("evidence must contain 20 batches of exactly five events")
        for event in self.evidence:
            if event.source_id not in source_ids:
                errors.append(f"{event.evidence_id} uses unknown source {event.source_id}")
            if not set(event.bound_object_ids) <= object_ids:
                errors.append(f"{event.evidence_id} binds an unknown Object")
            if event.event_time > event.arrival_time:
                errors.append(f"{event.evidence_id} arrives before its event time")
            if event.access_scope not in {"company_all", "security_confidential"}:
                errors.append(f"{event.evidence_id} has an unknown access scope")

        object_kinds = {item.object_id: item.kind for item in self.objects}
        dimensions = {item.dimension_id: item for item in self.dimensions}
        transitions_by_id: dict[str, StateTransition] = {}
        active_state: dict[str, StateTransition] = {}
        snapshots: dict[str, dict[str, StateEntry]] = {}
        for transition in self.state_transitions:
            if transition.transition_id in transitions_by_id:
                errors.append(f"duplicate transition {transition.transition_id}")
            transitions_by_id[transition.transition_id] = transition
            if transition.after_evidence_id not in evidence_ids:
                errors.append(f"{transition.transition_id} cites unknown Evidence")
            else:
                event = evidence_by_id[transition.after_evidence_id]
                if transition.batch_id != event.batch_id:
                    errors.append(f"{transition.transition_id} has the wrong batch")
            if transition.object_id not in object_ids:
                errors.append(f"{transition.transition_id} targets unknown Object")
            definition = dimensions.get(transition.dimension_id)
            if definition is None:
                errors.append(f"{transition.transition_id} uses unknown dimension")
            elif object_kinds.get(transition.object_id) not in definition.applicable_object_kinds:
                errors.append(f"{transition.transition_id} uses dimension on wrong Object kind")
            prior = active_state.get(transition.state_key)
            if transition.operation == GoldOperation.ADD and prior is not None:
                errors.append(f"{transition.transition_id} ADD targets active State")
            if (
                transition.operation in {GoldOperation.REVISE, GoldOperation.CLOSE}
                and prior is None
            ):
                errors.append(
                    f"{transition.transition_id} {transition.operation} lacks active State"
                )
            expected_supersedes = () if prior is None else (prior.transition_id,)
            if transition.supersedes_transition_ids != expected_supersedes:
                errors.append(f"{transition.transition_id} has wrong supersession lineage")
            transition_lineage = transition.basis_evidence_ids + transition.history_evidence_ids
            if not transition.basis_evidence_ids:
                errors.append(f"{transition.transition_id} lacks basis Evidence")
            if len(transition.basis_evidence_ids) != len(set(transition.basis_evidence_ids)) or len(
                transition.history_evidence_ids
            ) != len(set(transition.history_evidence_ids)):
                errors.append(f"{transition.transition_id} repeats Evidence lineage")
            if not set(transition_lineage) <= evidence_ids:
                errors.append(f"{transition.transition_id} cites unknown Evidence lineage")
            elif any(
                evidence_order[evidence_id] > evidence_order[transition.after_evidence_id]
                for evidence_id in transition_lineage
            ):
                errors.append(f"{transition.transition_id} cites future Evidence")
            if transition.access_scope == "company_all" and any(
                evidence_by_id[evidence_id].access_scope != "company_all"
                for evidence_id in transition_lineage
                if evidence_id in evidence_by_id
            ):
                errors.append(f"{transition.transition_id} leaks restricted Evidence")
            if transition.operation == GoldOperation.CLOSE:
                if (
                    transition.belief is not None
                    or transition.value
                    or transition.uncertainty is not None
                ):
                    errors.append(f"{transition.transition_id} CLOSE retains current meaning")
                if prior is not None and transition.closed_meaning != prior.belief:
                    errors.append(f"{transition.transition_id} has wrong closed meaning")
                active_state.pop(transition.state_key, None)
            else:
                if transition.belief is None or transition.uncertainty is None:
                    errors.append(f"{transition.transition_id} lacks an active belief")
                if transition.closed_meaning is not None:
                    errors.append(f"{transition.transition_id} retains a closed meaning")
                active_state[transition.state_key] = transition
            snapshots[transition.after_evidence_id] = _state_entries(active_state)

        operation_by_evidence = {item.evidence_id: item for item in self.operations}
        if len(operation_by_evidence) != len(self.operations):
            errors.append("gold operation Evidence IDs must be unique")
        if set(operation_by_evidence) != evidence_ids:
            errors.append("gold operations must cover every Evidence event")
        expected_effects: dict[str, set[tuple[str, str, str, str, str]]] = {
            evidence_id: set() for evidence_id in evidence_ids
        }
        for transition in self.state_transitions:
            expected_effects[transition.after_evidence_id].add(
                (
                    transition.operation,
                    transition.object_id,
                    transition.dimension_id,
                    transition.access_scope,
                    transition.transition_id,
                )
            )
        for evidence_id, record in operation_by_evidence.items():
            actual = {
                (
                    effect.operation,
                    effect.object_id,
                    effect.dimension_id,
                    effect.access_scope,
                    effect.transition_id,
                )
                for effect in record.expected_effects
            }
            if actual != expected_effects[evidence_id]:
                errors.append(f"{evidence_id} operations differ from State transitions")
            if record.state_write_expected != bool(actual):
                errors.append(f"{evidence_id} has wrong state_write_expected")

        relationship_snapshots = self._validate_relationships(errors, object_ids, evidence_ids)
        expected_checkpoint_ids = ["E020", "E040", "E060", "E080", "E100"]
        if [item.after_evidence_id for item in self.checkpoints] != expected_checkpoint_ids:
            errors.append("checkpoints must freeze Evidence 20, 40, 60, 80 and 100")
        for checkpoint in self.checkpoints:
            expected_state = _latest_snapshot(
                snapshots, checkpoint.after_evidence_id, evidence_order
            )
            actual_state = {item.state_key: item for item in checkpoint.current_state}
            if _dump(expected_state) != _dump(actual_state):
                errors.append(f"{checkpoint.checkpoint_id} current State is not reconstructed gold")
            expected_relationships = relationship_snapshots.get(checkpoint.after_evidence_id, {})
            actual_relationships = {
                item.relationship_id: item for item in checkpoint.active_relationships
            }
            if _dump(expected_relationships) != _dump(actual_relationships):
                errors.append(
                    f"{checkpoint.checkpoint_id} relationships are not reconstructed gold"
                )
            for entry in checkpoint.current_state:
                if not set(entry.basis_evidence_ids) <= evidence_ids:
                    errors.append(f"{checkpoint.checkpoint_id} has unknown State basis")
                if any(
                    evidence_order[evidence_id] > evidence_order[checkpoint.after_evidence_id]
                    for evidence_id in entry.basis_evidence_ids + entry.history_evidence_ids
                ):
                    errors.append(f"{checkpoint.checkpoint_id} cites future Evidence")
            expected_evidence_only = {
                record.evidence_id
                for record in self.operations
                if evidence_order[record.evidence_id]
                <= evidence_order[checkpoint.after_evidence_id]
                and record.evidence_disposition
                in {EvidenceDisposition.EVIDENCE_ONLY, EvidenceDisposition.SOURCE_DESCRIPTOR_ONLY}
            }
            expected_history_only = {
                record.evidence_id
                for record in self.operations
                if evidence_order[record.evidence_id]
                <= evidence_order[checkpoint.after_evidence_id]
                and record.evidence_disposition == EvidenceDisposition.HISTORY_ONLY
            }
            if set(checkpoint.evidence_only_ids) != expected_evidence_only:
                errors.append(f"{checkpoint.checkpoint_id} has wrong Evidence-only set")
            if set(checkpoint.historical_only_ids) != expected_history_only:
                errors.append(f"{checkpoint.checkpoint_id} has wrong history-only set")

        checkpoint_by_id = {item.checkpoint_id: item for item in self.checkpoints}
        question_ids = _unique_values(self.questions, "question_id", errors)
        del question_ids
        for question in self.questions:
            question_checkpoint = checkpoint_by_id.get(question.checkpoint_id)
            if question_checkpoint is None:
                errors.append(f"{question.question_id} cites unknown checkpoint")
                continue
            checkpoint_keys = {item.state_key for item in question_checkpoint.current_state}
            if not set(question.required_current_state_keys) <= checkpoint_keys:
                errors.append(f"{question.question_id} requires absent current State")
            relationship_ids = {
                item.relationship_id for item in question_checkpoint.active_relationships
            }
            if not set(question.required_relationship_ids) <= relationship_ids:
                errors.append(f"{question.question_id} requires absent relationship")
            question_evidence = set(question.required_historical_evidence_ids) | set(
                question.required_evidence_ids
            )
            if not question_evidence <= evidence_ids:
                errors.append(f"{question.question_id} cites unknown Evidence")
            elif question.principal_scope == "company_all" and any(
                evidence_by_id[evidence_id].access_scope != "company_all"
                for evidence_id in question_evidence
            ):
                errors.append(f"{question.question_id} leaks restricted Evidence")

        coverage_cases = self.coverage.get("cases")
        if self.coverage.get("benchmark_version") != self.benchmark_version:
            errors.append("coverage has the wrong benchmark version")
        if not isinstance(coverage_cases, list) or len(coverage_cases) < 20:
            errors.append("coverage must define at least 20 semantic cases")
        elif any(
            not isinstance(case, dict)
            or not isinstance(case.get("case_id"), str)
            or not isinstance(case.get("evidence_ids"), list)
            or not set(case["evidence_ids"]) <= evidence_ids
            for case in coverage_cases
        ):
            errors.append("coverage contains an invalid case or Evidence reference")

        trajectory_ids = _unique_values(self.learning_trajectories, "trajectory_id", errors)
        for trajectory in self.learning_trajectories:
            if trajectory.workflow_object_id not in object_ids:
                errors.append(f"{trajectory.trajectory_id} uses unknown workflow Object")
            if trajectory.subject_object_id not in object_ids:
                errors.append(f"{trajectory.trajectory_id} uses unknown subject Object")
            actual_delay = (trajectory.completion_time - trajectory.handoff_time).days
            if actual_delay != trajectory.delay_days:
                errors.append(f"{trajectory.trajectory_id} has inconsistent delay_days")
            if trajectory.eligible and trajectory.exclusion_reason is not None:
                errors.append(f"{trajectory.trajectory_id} is eligible but has an exclusion")
            if not trajectory.eligible and not trajectory.exclusion_reason:
                errors.append(f"{trajectory.trajectory_id} lacks an exclusion reason")
        _unique_values(self.learning_expectations, "learning_id", errors)
        for learning in self.learning_expectations:
            referenced = set(learning.supporting_trajectory_ids) | set(
                learning.counterexample_trajectory_ids
            )
            if not referenced <= trajectory_ids:
                errors.append(f"{learning.learning_id} cites unknown trajectory")
            if set(learning.supporting_trajectory_ids) & set(
                learning.counterexample_trajectory_ids
            ):
                errors.append(f"{learning.learning_id} overlaps support and counterexamples")
            if learning.operation == GoldOperation.NO_CHANGE:
                if (
                    any(
                        value is not None
                        for value in (learning.object_id, learning.dimension_id, learning.belief)
                    )
                    or learning.value
                ):
                    errors.append(f"{learning.learning_id} NO_CHANGE retains a belief")
            elif learning.object_id not in object_ids or learning.dimension_id not in dimensions:
                errors.append(f"{learning.learning_id} targets unknown learning State")
            elif (
                object_kinds[learning.object_id]
                not in dimensions[learning.dimension_id].applicable_object_kinds
            ):
                errors.append(f"{learning.learning_id} targets the wrong Object kind")
        if errors:
            raise ValueError("invalid world-model benchmark:\n- " + "\n- ".join(errors))

    def _validate_relationships(
        self,
        errors: list[str],
        object_ids: set[str],
        evidence_ids: set[str],
    ) -> dict[str, dict[str, RelationshipEntry]]:
        active: dict[str, RelationshipTransition] = {}
        snapshots: dict[str, dict[str, RelationshipEntry]] = {}
        for transition in self.relationship_transitions:
            if transition.after_evidence_id not in evidence_ids:
                errors.append(f"{transition.relationship_id} cites unknown Evidence")
            if {transition.from_object_id, transition.to_object_id} - object_ids:
                errors.append(f"{transition.relationship_id} cites unknown Object")
            if not transition.basis_evidence_ids:
                errors.append(f"{transition.relationship_id} lacks basis Evidence")
            if not set(transition.basis_evidence_ids) <= evidence_ids:
                errors.append(f"{transition.relationship_id} cites unknown basis Evidence")
            if transition.access_scope == "company_all" and any(
                next(item.access_scope for item in self.evidence if item.evidence_id == evidence_id)
                != "company_all"
                for evidence_id in transition.basis_evidence_ids
                if evidence_id in evidence_ids
            ):
                errors.append(f"{transition.relationship_id} leaks restricted Evidence")
            prior = active.get(transition.relationship_id)
            if transition.operation == GoldOperation.ADD:
                if prior is not None:
                    errors.append(f"{transition.relationship_id} is added twice")
                active[transition.relationship_id] = transition
            elif transition.operation == GoldOperation.REVISE:
                if prior is None:
                    errors.append(f"{transition.relationship_id} is revised before ADD")
                active[transition.relationship_id] = transition
            elif transition.operation == GoldOperation.CLOSE:
                if prior is None:
                    errors.append(f"{transition.relationship_id} is closed before ADD")
                active.pop(transition.relationship_id, None)
            else:
                errors.append(f"{transition.relationship_id} has invalid relationship operation")
            snapshots[transition.after_evidence_id] = _relationship_entries(active)
        evidence_order = {item.evidence_id: item.ordinal for item in self.evidence}
        return {
            checkpoint.after_evidence_id: _latest_snapshot(
                snapshots, checkpoint.after_evidence_id, evidence_order
            )
            for checkpoint in self.checkpoints
        }


def verify_freeze_manifest(root: Path) -> None:
    manifest = _load_json(root / "manifest.json")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("freeze manifest must contain file digests")
    for relative_path, expected_digest in files.items():
        if not isinstance(relative_path, str) or not isinstance(expected_digest, str):
            raise ValueError("freeze manifest file entries must be string pairs")
        actual = hashlib.sha256((root / relative_path).read_bytes()).hexdigest()
        if actual != expected_digest:
            raise ValueError(f"freeze digest mismatch for {relative_path}")


def score_submission(
    benchmark: WorldModelBenchmark, submission: BenchmarkSubmission
) -> BenchmarkScore:
    if submission.benchmark_version != benchmark.benchmark_version:
        raise ValueError("submission benchmark version does not match corpus")
    failures: list[str] = []
    expected_checkpoints = {item.after_evidence_id: item for item in benchmark.checkpoints}
    predicted_checkpoints = {item.after_evidence_id: item for item in submission.checkpoints}
    if len(predicted_checkpoints) != len(submission.checkpoints):
        failures.append("duplicate checkpoint predictions")

    expected_state: dict[tuple[str, str], StateEntry] = {}
    predicted_state: dict[tuple[str, str], StateEntry] = {}
    duplicate_state = False
    for evidence_id, expected_checkpoint in expected_checkpoints.items():
        expected_state.update(
            {(evidence_id, item.state_key): item for item in expected_checkpoint.current_state}
        )
    for evidence_id, predicted_checkpoint in predicted_checkpoints.items():
        keys = [item.state_key for item in predicted_checkpoint.current_state]
        duplicate_state |= len(keys) != len(set(keys))
        predicted_state.update(
            {(evidence_id, item.state_key): item for item in predicted_checkpoint.current_state}
        )
    expected_keys = set(expected_state)
    predicted_keys = set(predicted_state)
    matching_keys = expected_keys & predicted_keys

    belief_matches = sum(
        predicted_state[key].value == expected_state[key].value for key in matching_keys
    )
    fusion_matches = sum(
        set(predicted_state[key].basis_evidence_ids) == set(expected_state[key].basis_evidence_ids)
        for key in matching_keys
    )
    temporal_matches = sum(
        set(predicted_state[key].history_evidence_ids)
        == set(expected_state[key].history_evidence_ids)
        for key in matching_keys
    )
    attributed_keys = {key for key in matching_keys if "attributed_to" in expected_state[key].value}
    attribution_matches = sum(
        predicted_state[key].value.get("attributed_to")
        == expected_state[key].value.get("attributed_to")
        for key in attributed_keys
    )
    uncertainty_matches = sum(
        predicted_state[key].uncertainty == expected_state[key].uncertainty for key in matching_keys
    )

    expected_relations = {
        (checkpoint.after_evidence_id, item.relationship_id): item
        for checkpoint in benchmark.checkpoints
        for item in checkpoint.active_relationships
    }
    predicted_relations: dict[tuple[str, str], RelationshipEntry] = {}
    duplicate_relationship = False
    for predicted_checkpoint in submission.checkpoints:
        ids = [item.relationship_id for item in predicted_checkpoint.active_relationships]
        duplicate_relationship |= len(ids) != len(set(ids))
        predicted_relations.update(
            {
                (predicted_checkpoint.after_evidence_id, item.relationship_id): item
                for item in predicted_checkpoint.active_relationships
            }
        )
    expected_relation_keys = set(expected_relations)
    predicted_relation_keys = set(predicted_relations)
    matching_relation_keys = {
        key
        for key in expected_relation_keys & predicted_relation_keys
        if _relationship_signature(expected_relations[key])
        == _relationship_signature(predicted_relations[key])
    }

    expected_operations = {
        record.evidence_id: {
            (effect.operation, effect.object_id, effect.dimension_id, effect.access_scope)
            for effect in record.expected_effects
        }
        for record in benchmark.operations
    }
    predicted_operations = {
        record.evidence_id: {
            (effect.operation, effect.object_id, effect.dimension_id, effect.access_scope)
            for effect in record.effects
        }
        for record in submission.operations
    }
    lifecycle_matches = sum(
        evidence_id in predicted_operations and predicted_operations[evidence_id] == effects
        for evidence_id, effects in expected_operations.items()
    )
    duplicate_operation = len(predicted_operations) != len(submission.operations)

    expected_questions = {item.question_id: item for item in benchmark.questions}
    predicted_questions = {item.question_id: item for item in submission.questions}
    question_matches = 0
    for question_id, expected in expected_questions.items():
        predicted = predicted_questions.get(question_id)
        if predicted is None:
            continue
        question_matches += int(
            set(predicted.current_state_keys) == set(expected.required_current_state_keys)
            and set(predicted.historical_evidence_ids)
            == set(expected.required_historical_evidence_ids)
            and set(predicted.relationship_ids) == set(expected.required_relationship_ids)
            and set(predicted.evidence_ids) == set(expected.required_evidence_ids)
        )

    expected_learnings = {item.learning_id: item for item in benchmark.learning_expectations}
    predicted_learnings = {item.learning_id: item for item in submission.learnings}
    matching_learnings = {
        learning_id
        for learning_id in set(expected_learnings) & set(predicted_learnings)
        if _learning_signature(expected_learnings[learning_id])
        == _learning_signature(predicted_learnings[learning_id])
    }

    evidence_scope = {item.evidence_id: item.access_scope for item in benchmark.evidence}
    access_correct = True
    provenance_correct = True
    evidence_order = {item.evidence_id: item.ordinal for item in benchmark.evidence}
    for (checkpoint_evidence_id, _), entry in predicted_state.items():
        cited = entry.basis_evidence_ids + entry.history_evidence_ids
        if any(evidence_id not in evidence_scope for evidence_id in cited):
            provenance_correct = False
            continue
        if any(
            evidence_order[evidence_id] > evidence_order.get(checkpoint_evidence_id, 0)
            for evidence_id in cited
        ):
            provenance_correct = False
        if entry.access_scope == "company_all" and any(
            evidence_scope[evidence_id] != "company_all" for evidence_id in cited
        ):
            access_correct = False
    for relation in predicted_relations.values():
        if relation.access_scope == "company_all" and any(
            evidence_scope.get(evidence_id) != "company_all"
            for evidence_id in relation.basis_evidence_ids
        ):
            access_correct = False

    complete_identity_sets = (
        set(predicted_checkpoints) == set(expected_checkpoints)
        and set(predicted_operations) == set(expected_operations)
        and set(predicted_questions) == set(expected_questions)
        and set(predicted_learnings) == set(expected_learnings)
    )
    compact = (
        not (duplicate_state or duplicate_relationship or duplicate_operation)
        and complete_identity_sets
    )
    metrics = BenchmarkMetrics(
        dimension_precision_ppm=_ppm(len(matching_keys), len(predicted_keys)),
        dimension_recall_ppm=_ppm(len(matching_keys), len(expected_keys)),
        belief_correctness_ppm=_ppm(belief_matches, len(expected_keys)),
        fusion_correctness_ppm=_ppm(fusion_matches, len(expected_keys)),
        temporal_correctness_ppm=_ppm(temporal_matches, len(expected_keys)),
        lifecycle_correctness_ppm=_ppm(lifecycle_matches, len(expected_operations)),
        attribution_correctness_ppm=_ppm(attribution_matches, len(attributed_keys)),
        uncertainty_correctness_ppm=_ppm(uncertainty_matches, len(expected_keys)),
        relationship_precision_ppm=_ppm(len(matching_relation_keys), len(predicted_relation_keys)),
        relationship_recall_ppm=_ppm(len(matching_relation_keys), len(expected_relation_keys)),
        question_support_correctness_ppm=_ppm(question_matches, len(expected_questions)),
        learning_precision_ppm=_ppm(len(matching_learnings), len(predicted_learnings)),
        learning_recall_ppm=_ppm(len(matching_learnings), len(expected_learnings)),
        compactness_ppm=1_000_000 if compact else 0,
        provenance_correctness_ppm=1_000_000 if provenance_correct else 0,
        access_correctness_ppm=1_000_000 if access_correct else 0,
    )
    for metric, value in metrics.model_dump().items():
        if value != 1_000_000:
            failures.append(f"{metric}={value}")
    return BenchmarkScore(
        benchmark_version=benchmark.benchmark_version,
        metrics=metrics,
        failures=tuple(failures),
        passed=not failures,
    )


def gold_submission(benchmark: WorldModelBenchmark) -> BenchmarkSubmission:
    return BenchmarkSubmission(
        benchmark_version=benchmark.benchmark_version,
        operations=tuple(
            OperationPrediction(
                evidence_id=record.evidence_id,
                effects=tuple(
                    PredictedStateEffect(
                        operation=effect.operation,
                        object_id=effect.object_id,
                        dimension_id=effect.dimension_id,
                        access_scope=effect.access_scope,
                    )
                    for effect in record.expected_effects
                ),
            )
            for record in benchmark.operations
        ),
        checkpoints=tuple(
            CheckpointPrediction(
                after_evidence_id=checkpoint.after_evidence_id,
                current_state=checkpoint.current_state,
                active_relationships=checkpoint.active_relationships,
            )
            for checkpoint in benchmark.checkpoints
        ),
        questions=tuple(
            QuestionPrediction(
                question_id=question.question_id,
                current_state_keys=question.required_current_state_keys,
                historical_evidence_ids=question.required_historical_evidence_ids,
                relationship_ids=question.required_relationship_ids,
                evidence_ids=question.required_evidence_ids,
                answer=question.ideal_answer,
            )
            for question in benchmark.questions
        ),
        learnings=tuple(
            LearningPrediction(
                learning_id=learning.learning_id,
                operation=learning.operation,
                object_id=learning.object_id,
                dimension_id=learning.dimension_id,
                value=learning.value,
                supporting_trajectory_ids=learning.supporting_trajectory_ids,
                counterexample_trajectory_ids=learning.counterexample_trajectory_ids,
            )
            for learning in benchmark.learning_expectations
        ),
    )


def state_key(object_id: str, dimension_id: str, access_scope: str) -> str:
    return f"{object_id}.{dimension_id}@{access_scope}"


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _load_jsonl(path: Path, model: type[Contract]) -> tuple[Any, ...]:
    return tuple(
        model.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()
    )


def _tuple_from_document(
    document: dict[str, Any], key: str, model: type[Contract]
) -> tuple[Any, ...]:
    value = document.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{key} must be a list")
    return tuple(model.model_validate_json(json.dumps(item)) for item in value)


def _required_string(document: dict[str, Any], key: str) -> str:
    value = document.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _unique_values(items: tuple[Any, ...], field: str, errors: list[str]) -> set[str]:
    values = [getattr(item, field) for item in items]
    if len(values) != len(set(values)):
        errors.append(f"{field} values must be unique")
    return set(values)


def _state_entries(active: dict[str, StateTransition]) -> dict[str, StateEntry]:
    return {
        key: StateEntry(
            object_id=item.object_id,
            dimension_id=item.dimension_id,
            access_scope=item.access_scope,
            belief=item.belief or "",
            value=item.value,
            basis_evidence_ids=item.basis_evidence_ids,
            history_evidence_ids=item.history_evidence_ids,
            uncertainty=item.uncertainty or Uncertainty.RESOLVED,
        )
        for key, item in active.items()
    }


def _relationship_entries(
    active: dict[str, RelationshipTransition],
) -> dict[str, RelationshipEntry]:
    return {
        key: RelationshipEntry(
            relationship_id=item.relationship_id,
            from_object_id=item.from_object_id,
            relation_type=item.relation_type,
            to_object_id=item.to_object_id,
            access_scope=item.access_scope,
            belief=item.belief or "",
            basis_evidence_ids=item.basis_evidence_ids,
        )
        for key, item in active.items()
    }


def _latest_snapshot(
    snapshots: dict[str, dict[str, Any]],
    evidence_id: str,
    evidence_order: dict[str, int],
) -> dict[str, Any]:
    eligible = [item for item in snapshots if evidence_order[item] <= evidence_order[evidence_id]]
    if not eligible:
        return {}
    latest = max(eligible, key=evidence_order.__getitem__)
    return snapshots[latest]


def _relationship_signature(item: RelationshipEntry) -> tuple[Any, ...]:
    return (
        item.from_object_id,
        item.relation_type,
        item.to_object_id,
        item.access_scope,
        frozenset(item.basis_evidence_ids),
    )


def _learning_signature(item: LearningExpectation | LearningPrediction) -> tuple[Any, ...]:
    return (
        item.operation,
        item.object_id,
        item.dimension_id,
        json.dumps(item.value, sort_keys=True, separators=(",", ":")),
        frozenset(item.supporting_trajectory_ids),
        frozenset(item.counterexample_trajectory_ids),
    )


def _dump(value: Any) -> str:
    if isinstance(value, dict):
        value = {key: item.model_dump(mode="json") for key, item in value.items()}
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _ppm(numerator: int, denominator: int) -> int:
    return 1_000_000 if denominator == 0 else numerator * 1_000_000 // denominator
