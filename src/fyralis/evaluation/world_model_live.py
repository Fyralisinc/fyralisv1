from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, model_validator

from fyralis.evaluation.world_model_benchmark import (
    BenchmarkObject,
    BenchmarkSubmission,
    CheckpointPrediction,
    DimensionDefinition,
    EvidenceEvent,
    GoldOperation,
    LearningPrediction,
    LearningTrajectory,
    OperationPrediction,
    PredictedStateEffect,
    QuestionPrediction,
    RelationshipEntry,
    StateEntry,
    Uncertainty,
    verify_freeze_manifest,
)
from fyralis.foundation import Contract

JsonScalar = str | int | bool


class RuntimeQuestionInput(Contract):
    """Question fields safe for the prediction process; gold support and answers are absent."""

    question_id: Annotated[str, Field(pattern=r"^Q-[0-9]{3}-[0-9]{2}$")]
    checkpoint_id: Annotated[str, Field(pattern=r"^CP-[0-9]{3}$")]
    principal_scope: Annotated[str, Field(min_length=1)]
    question: Annotated[str, Field(min_length=1)]


class RuntimeSourceInput(Contract):
    source_id: Annotated[str, Field(min_length=1)]
    name: Annotated[str, Field(min_length=1)]
    semantics: Annotated[str, Field(min_length=1)]
    authority_notes: Annotated[str, Field(min_length=1)]


@dataclass(frozen=True)
class WorldModelRuntimeInput:
    """Gold-blind files made available to the runtime and submission adapter."""

    benchmark_version: str
    objects: tuple[BenchmarkObject, ...]
    sources: tuple[RuntimeSourceInput, ...]
    dimensions: tuple[DimensionDefinition, ...]
    evidence: tuple[EvidenceEvent, ...]
    questions: tuple[RuntimeQuestionInput, ...]
    learning_trajectories: tuple[LearningTrajectory, ...]

    @classmethod
    def load(cls, root: Path) -> WorldModelRuntimeInput:
        # Hashing the frozen package is allowed; gold output files are never parsed here.
        verify_freeze_manifest(root)
        objects_document = _load_object(root / "objects.yaml")
        sources_document = _load_object(root / "sources.yaml")
        dimensions_document = _load_object(root / "dimensions.yaml")
        version = _required_string(objects_document, "benchmark_version")
        if _required_string(sources_document, "benchmark_version") != version:
            raise ValueError("source benchmark version differs from Objects")
        if _required_string(dimensions_document, "benchmark_version") != version:
            raise ValueError("dimension benchmark version differs from Objects")
        return cls(
            benchmark_version=version,
            objects=_models(objects_document, "objects", BenchmarkObject),
            sources=_models(sources_document, "sources", RuntimeSourceInput),
            dimensions=_models(dimensions_document, "dimensions", DimensionDefinition),
            evidence=_jsonl(root / "evidence.jsonl", EvidenceEvent),
            questions=tuple(
                RuntimeQuestionInput.model_validate(
                    {
                        "question_id": item["question_id"],
                        "checkpoint_id": item["checkpoint_id"],
                        "principal_scope": item["principal_scope"],
                        "question": item["question"],
                    }
                )
                for item in _jsonl_objects(root / "questions.jsonl")
            ),
            learning_trajectories=_jsonl(
                root / "learning" / "trajectories.jsonl", LearningTrajectory
            ),
        )


class ProjectionValueItem(Contract):
    key: Annotated[str, Field(min_length=1)]
    value: JsonScalar


class StateVersionProjection(Contract):
    entry_version_id: Annotated[str, Field(min_length=1)]
    dimension_id: Annotated[str, Field(min_length=1)]
    value_items: tuple[ProjectionValueItem, ...]
    uncertainty: Uncertainty

    @model_validator(mode="after")
    def unique_value_keys(self) -> StateVersionProjection:
        keys = tuple(item.key for item in self.value_items)
        if len(keys) != len(set(keys)):
            raise ValueError("projected State value keys must be unique")
        return self


class RelationshipProjection(Contract):
    after_evidence_id: Annotated[str, Field(pattern=r"^E[0-9]{3}$")]
    relationship_id: Annotated[str, Field(pattern=r"^REL-[A-Z0-9-]+$")]
    from_object_id: Annotated[str, Field(min_length=1)]
    relation_type: Annotated[str, Field(min_length=1)]
    to_object_id: Annotated[str, Field(min_length=1)]
    access_scope: Annotated[str, Field(min_length=1)]
    belief: Annotated[str, Field(min_length=1)]
    basis_evidence_ids: tuple[Annotated[str, Field(pattern=r"^E[0-9]{3}$")], ...]


class QuestionSupportProjection(Contract):
    question_id: Annotated[str, Field(pattern=r"^Q-[0-9]{3}-[0-9]{2}$")]
    current_entry_version_ids: tuple[Annotated[str, Field(min_length=1)], ...]
    historical_evidence_ids: tuple[Annotated[str, Field(pattern=r"^E[0-9]{3}$")], ...]
    relationship_ids: tuple[Annotated[str, Field(pattern=r"^REL-[A-Z0-9-]+$")], ...]
    evidence_ids: tuple[Annotated[str, Field(pattern=r"^E[0-9]{3}$")], ...]


class LearningProjection(Contract):
    learning_id: Annotated[str, Field(pattern=r"^L-[0-9]{2}$")]
    operation: GoldOperation
    object_id: str | None
    dimension_id: str | None
    value_items: tuple[ProjectionValueItem, ...]
    supporting_trajectory_ids: tuple[Annotated[str, Field(min_length=1)], ...]
    counterexample_trajectory_ids: tuple[Annotated[str, Field(min_length=1)], ...]


class WorldModelProjection(Contract):
    state_versions: tuple[StateVersionProjection, ...]
    relationships: tuple[RelationshipProjection, ...]
    questions: tuple[QuestionSupportProjection, ...]
    learnings: tuple[LearningProjection, ...]


def compile_runtime_projection(
    runtime_input: WorldModelRuntimeInput,
    raw: dict[str, Any],
) -> WorldModelProjection:
    """Compile only canonical runtime receipts; never reinterpret them with another model."""

    dimensions = {item.dimension_id: item for item in runtime_input.dimensions}
    object_kinds = {
        item["runtime_object_id"]: item["kind"] for item in raw["objects"]
    }
    state_versions: list[StateVersionProjection] = []
    seen_versions: set[str] = set()
    for operation in raw["operations"]:
        for effect in operation["effects"]:
            entry_version_id = effect["entry_version_id"]
            if entry_version_id in seen_versions:
                raise ValueError("runtime projection received a duplicate State-entry version")
            seen_versions.add(entry_version_id)
            runtime_dimension = str(effect["runtime_dimension"])
            definition = dimensions.get(runtime_dimension)
            object_kind = object_kinds.get(effect["runtime_object_id"])
            dimension_id = (
                runtime_dimension
                if definition is not None
                and object_kind in definition.applicable_object_kinds
                else _fallback_dimension(runtime_dimension)
            )
            statement = effect.get("statement") or effect.get("close_reason") or "closed"
            state_versions.append(
                StateVersionProjection(
                    entry_version_id=entry_version_id,
                    dimension_id=dimension_id,
                    value_items=(ProjectionValueItem(key="answer", value=str(statement)),),
                    uncertainty=_statement_uncertainty(str(statement)),
                )
            )
    return WorldModelProjection(
        state_versions=tuple(state_versions),
        relationships=(),
        questions=tuple(
            QuestionSupportProjection(
                question_id=item["question_id"],
                current_entry_version_ids=tuple(item["selected_entry_version_ids"]),
                historical_evidence_ids=(),
                relationship_ids=(),
                evidence_ids=tuple(item["cited_evidence_ids"]),
            )
            for item in raw["questions"]
        ),
        learnings=(),
    )


def assemble_submission(
    runtime_input: WorldModelRuntimeInput,
    raw: dict[str, Any],
    projection: WorldModelProjection,
) -> BenchmarkSubmission:
    """Translate actual runtime receipts and a gold-blind projection to the scorer shape."""

    state_projection = {item.entry_version_id: item for item in projection.state_versions}
    object_ids = {item["runtime_object_id"]: item["benchmark_object_id"] for item in raw["objects"]}
    evidence_ids = {
        item["runtime_evidence_id"]: item["benchmark_evidence_id"] for item in raw["evidence"]
    }
    operations: list[OperationPrediction] = []
    for operation in raw["operations"]:
        effects: list[PredictedStateEffect] = []
        for effect in operation["effects"]:
            mapped = state_projection.get(effect["entry_version_id"])
            dimension_id = (
                _fallback_dimension(effect["runtime_dimension"])
                if mapped is None
                else mapped.dimension_id
            )
            effects.append(
                PredictedStateEffect(
                    operation=GoldOperation(effect["operation"].upper()),
                    object_id=object_ids.get(
                        effect["runtime_object_id"], effect["runtime_object_id"]
                    ),
                    dimension_id=dimension_id,
                    access_scope=effect["access_scope"],
                )
            )
        operations.append(
            OperationPrediction(
                evidence_id=operation["benchmark_evidence_id"], effects=tuple(effects)
            )
        )

    relations_by_checkpoint: dict[str, list[RelationshipEntry]] = {}
    for relation in projection.relationships:
        relations_by_checkpoint.setdefault(relation.after_evidence_id, []).append(
            RelationshipEntry(
                relationship_id=relation.relationship_id,
                from_object_id=relation.from_object_id,
                relation_type=relation.relation_type,
                to_object_id=relation.to_object_id,
                access_scope=relation.access_scope,
                belief=relation.belief,
                basis_evidence_ids=relation.basis_evidence_ids,
            )
        )

    checkpoints: list[CheckpointPrediction] = []
    entry_key_by_checkpoint_and_version: dict[tuple[str, str], str] = {}
    for checkpoint in raw["checkpoints"]:
        entries: list[StateEntry] = []
        for entry in checkpoint["active_entries"]:
            mapped = state_projection.get(entry["entry_version_id"])
            dimension_id = (
                _fallback_dimension(entry["runtime_dimension"])
                if mapped is None
                else mapped.dimension_id
            )
            value = (
                {"statement": entry["belief"]}
                if mapped is None
                else {item.key: item.value for item in mapped.value_items}
            )
            uncertainty = Uncertainty.RESOLVED if mapped is None else mapped.uncertainty
            object_id = object_ids.get(entry["runtime_object_id"], entry["runtime_object_id"])
            state = StateEntry(
                object_id=object_id,
                dimension_id=dimension_id,
                access_scope=entry["access_scope"],
                belief=entry["belief"],
                value=value,
                basis_evidence_ids=tuple(
                    evidence_ids.get(item, item) for item in entry["basis_evidence_ids"]
                ),
                history_evidence_ids=tuple(
                    evidence_ids.get(item, item) for item in entry["history_evidence_ids"]
                ),
                uncertainty=uncertainty,
            )
            entries.append(state)
            entry_key_by_checkpoint_and_version[
                (checkpoint["after_evidence_id"], entry["entry_version_id"])
            ] = state.state_key
        checkpoints.append(
            CheckpointPrediction(
                after_evidence_id=checkpoint["after_evidence_id"],
                current_state=tuple(sorted(entries, key=lambda item: item.state_key)),
                active_relationships=tuple(
                    sorted(
                        relations_by_checkpoint.get(checkpoint["after_evidence_id"], []),
                        key=lambda item: item.relationship_id,
                    )
                ),
            )
        )

    projected_questions = {item.question_id: item for item in projection.questions}
    questions: list[QuestionPrediction] = []
    for observed in raw["questions"]:
        projected = projected_questions.get(observed["question_id"])
        current_keys: tuple[str, ...] = ()
        historical: tuple[str, ...] = ()
        relationships: tuple[str, ...] = ()
        cited = tuple(observed["cited_evidence_ids"])
        if projected is not None:
            current_keys = tuple(
                key
                for version_id in projected.current_entry_version_ids
                if (
                    key := entry_key_by_checkpoint_and_version.get(
                        (observed["after_evidence_id"], version_id)
                    )
                )
                is not None
            )
            historical = projected.historical_evidence_ids
            relationships = projected.relationship_ids
            cited = projected.evidence_ids
        questions.append(
            QuestionPrediction(
                question_id=observed["question_id"],
                current_state_keys=tuple(sorted(set(current_keys))),
                historical_evidence_ids=tuple(sorted(set(historical))),
                relationship_ids=tuple(sorted(set(relationships))),
                evidence_ids=tuple(sorted(set(cited))),
                answer=observed["answer"] or f"No answer: {observed['error_type'] or 'unknown'}",
            )
        )

    learnings = tuple(
        LearningPrediction(
            learning_id=item.learning_id,
            operation=item.operation,
            object_id=item.object_id,
            dimension_id=item.dimension_id,
            value={part.key: part.value for part in item.value_items},
            supporting_trajectory_ids=item.supporting_trajectory_ids,
            counterexample_trajectory_ids=item.counterexample_trajectory_ids,
        )
        for item in projection.learnings
    )
    return BenchmarkSubmission(
        benchmark_version=runtime_input.benchmark_version,
        operations=tuple(operations),
        checkpoints=tuple(checkpoints),
        questions=tuple(questions),
        learnings=learnings,
    )


def empty_projection() -> WorldModelProjection:
    return WorldModelProjection(state_versions=(), relationships=(), questions=(), learnings=())


def _statement_uncertainty(statement: str) -> Uncertainty:
    attributed_markers = (
        " according ",
        " assesses ",
        " believes ",
        " considers ",
        " expects ",
        " reports ",
    )
    normalized = f" {statement.casefold()} "
    return (
        Uncertainty.ATTRIBUTED
        if any(marker in normalized for marker in attributed_markers)
        else Uncertainty.RESOLVED
    )


def _fallback_dimension(value: object) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value).casefold()).strip("_")
    return f"unmapped_{normalized or 'dimension'}"


def _load_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _required_string(document: dict[str, Any], key: str) -> str:
    value = document.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _models[T: Contract](document: dict[str, Any], key: str, model: type[T]) -> tuple[T, ...]:
    values = document.get(key)
    if not isinstance(values, list):
        raise ValueError(f"{key} must be a list")
    return tuple(model.model_validate_json(json.dumps(item)) for item in values)


def _jsonl[T: Contract](path: Path, model: type[T]) -> tuple[T, ...]:
    return tuple(model.model_validate_json(json.dumps(item)) for item in _jsonl_objects(path))


def _jsonl_objects(path: Path) -> tuple[dict[str, Any], ...]:
    values: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path} JSONL entries must be objects")
        values.append(value)
    return tuple(values)
