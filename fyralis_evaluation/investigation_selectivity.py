"""Provider-hidden scoring for Investigation selectivity and durable Memory quality."""

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class ExpectedSemanticDisposition(StrEnum):
    RECORD = "record"
    CASE_MATERIAL = "case_material"
    DURABLE_HOLDING = "durable_holding"


class ActivationCase(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    ordinal: Annotated[int, Field(ge=1)]
    should_advance: bool
    rationale: Annotated[str, Field(min_length=1)]


class MemoryRegion(Contract):
    start_ordinal: Annotated[int, Field(ge=1)]
    end_ordinal: Annotated[int, Field(ge=1)]
    role_expectations: dict[str, ExpectedSemanticDisposition]

    @model_validator(mode="after")
    def valid_region(self) -> "MemoryRegion":
        if self.end_ordinal < self.start_ordinal:
            raise ValueError("Memory assay region must be ordered")
        if not self.role_expectations:
            raise ValueError("Memory assay region needs role expectations")
        return self


class DiscoveryCase(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    expected_distributed_arc: bool
    purpose_built: bool
    rationale: Annotated[str, Field(min_length=1)]


class InvestigationSelectivityManifest(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    activation_cases: Annotated[tuple[ActivationCase, ...], Field(min_length=1)]
    memory_region: MemoryRegion
    discovery_cases: Annotated[tuple[DiscoveryCase, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_cases(self) -> "InvestigationSelectivityManifest":
        activation_ids = [item.case_id for item in self.activation_cases]
        discovery_ids = [item.case_id for item in self.discovery_cases]
        if len(activation_ids) != len(set(activation_ids)):
            raise ValueError("Activation assay case IDs must be unique")
        if len(discovery_ids) != len(set(discovery_ids)):
            raise ValueError("Discovery assay case IDs must be unique")
        return self


class ActivationObservation(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    activated: bool
    made_progress: bool = False
    searches: Annotated[int, Field(ge=0)] = 0
    memory_actions: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def progress_requires_activation(self) -> "ActivationObservation":
        if self.made_progress and not self.activated:
            raise ValueError("Only an activated Investigation can make progress")
        return self


class MemoryObservation(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    expected: ExpectedSemanticDisposition
    canonical_actions: Annotated[int, Field(ge=0)] = 0
    source_local_copies: Annotated[int, Field(ge=0)] = 0
    multi_evidence_holdings: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def coherent_counts(self) -> "MemoryObservation":
        if self.source_local_copies > self.canonical_actions:
            raise ValueError("Source-local copies cannot exceed canonical actions")
        if self.multi_evidence_holdings > self.canonical_actions:
            raise ValueError("Multi-Evidence holdings cannot exceed canonical actions")
        return self


class DiscoveryObservation(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    evaluated: bool
    relationship_exposed: bool = False
    useful_investigation_opened: bool = False

    @model_validator(mode="after")
    def coherent_discovery(self) -> "DiscoveryObservation":
        if not self.evaluated and (self.relationship_exposed or self.useful_investigation_opened):
            raise ValueError("An unevaluated discovery case cannot have an outcome")
        if self.useful_investigation_opened and not self.relationship_exposed:
            raise ValueError("A useful Investigation requires an exposed relationship")
        return self


class SelectivityCost(Contract):
    physical_model_calls: Annotated[int, Field(ge=0)] = 0
    rendered_prompt_characters: Annotated[int, Field(ge=0)] = 0
    latency_milliseconds: Annotated[int, Field(ge=0)] = 0
    checkpoint_questions: Annotated[int, Field(ge=0)] = 0
    checkpoint_answers_passed: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def coherent_checkpoints(self) -> "SelectivityCost":
        if self.checkpoint_answers_passed > self.checkpoint_questions:
            raise ValueError("Passed checkpoints cannot exceed observed checkpoints")
        return self


class InvestigationSelectivityReport(Contract):
    manifest_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    activation_case_count: Annotated[int, Field(ge=1)]
    activation_precision_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    activation_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    no_progress_activation_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    memory_observation_count: Annotated[int, Field(ge=1)]
    record_or_case_action_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    source_local_copy_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    durable_holding_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    multi_evidence_holding_count: Annotated[int, Field(ge=0)]
    discovery_case_count: Annotated[int, Field(ge=1)]
    discovery_evaluated_count: Annotated[int, Field(ge=0)]
    distributed_arc_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    discovery_miss_count: Annotated[int, Field(ge=0)]
    cost: SelectivityCost
    provider_free: bool


def load_selectivity_manifest(path: Path) -> InvestigationSelectivityManifest:
    return InvestigationSelectivityManifest.model_validate_json(path.read_text(encoding="utf-8"))


def canonical_digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def evaluate_investigation_selectivity(
    manifest: InvestigationSelectivityManifest,
    *,
    activations: tuple[ActivationObservation, ...],
    memory: tuple[MemoryObservation, ...],
    discoveries: tuple[DiscoveryObservation, ...],
    cost: SelectivityCost,
) -> InvestigationSelectivityReport:
    """Score independent curiosity, case handling, Memory quality and product-cost families."""

    expected_activation = {item.case_id: item for item in manifest.activation_cases}
    observed_activation = _unique_by_case(activations, "activation")
    if set(observed_activation) != set(expected_activation):
        raise ValueError("Activation observations must exactly cover the hidden manifest")
    expected_discovery = {item.case_id: item for item in manifest.discovery_cases}
    observed_discovery = _unique_by_case(discoveries, "discovery")
    if set(observed_discovery) != set(expected_discovery):
        raise ValueError("Discovery observations must exactly cover the hidden manifest")
    expected_ordinals = set(
        range(
            manifest.memory_region.start_ordinal,
            manifest.memory_region.end_ordinal + 1,
        )
    )
    observed_memory = {item.ordinal: item for item in memory}
    if len(observed_memory) != len(memory) or set(observed_memory) != expected_ordinals:
        raise ValueError("Memory observations must exactly cover the hidden ordinal region")

    true_positives = sum(
        observation.activated and expected_activation[case_id].should_advance
        for case_id, observation in observed_activation.items()
    )
    activated = sum(item.activated for item in observed_activation.values())
    should_advance = sum(item.should_advance for item in expected_activation.values())
    no_progress = sum(
        item.activated and not item.made_progress for item in observed_activation.values()
    )

    record_or_case = tuple(
        item for item in memory if item.expected != ExpectedSemanticDisposition.DURABLE_HOLDING
    )
    durable = tuple(
        item for item in memory if item.expected == ExpectedSemanticDisposition.DURABLE_HOLDING
    )
    record_or_case_with_actions = sum(item.canonical_actions > 0 for item in record_or_case)
    source_local = sum(item.source_local_copies for item in record_or_case)
    durable_with_actions = sum(item.canonical_actions > 0 for item in durable)

    evaluated_discovery = tuple(item for item in discoveries if item.evaluated)
    expected_arcs = tuple(
        item
        for item in manifest.discovery_cases
        if item.expected_distributed_arc and observed_discovery[item.case_id].evaluated
    )
    exposed_arcs = sum(
        observed_discovery[item.case_id].relationship_exposed for item in expected_arcs
    )

    return InvestigationSelectivityReport(
        manifest_digest=canonical_digest(manifest.model_dump(mode="json")),
        activation_case_count=len(activations),
        activation_precision_ppm=_ratio_ppm(true_positives, activated),
        activation_recall_ppm=_ratio_ppm(true_positives, should_advance),
        no_progress_activation_ppm=_ratio_ppm(no_progress, activated),
        memory_observation_count=len(memory),
        record_or_case_action_ppm=_ratio_ppm(record_or_case_with_actions, len(record_or_case)),
        source_local_copy_ppm=_ratio_ppm(source_local, len(record_or_case)),
        durable_holding_recall_ppm=_ratio_ppm(durable_with_actions, len(durable)),
        multi_evidence_holding_count=sum(item.multi_evidence_holdings for item in durable),
        discovery_case_count=len(discoveries),
        discovery_evaluated_count=len(evaluated_discovery),
        distributed_arc_recall_ppm=_ratio_ppm(exposed_arcs, len(expected_arcs)),
        discovery_miss_count=len(expected_arcs) - exposed_arcs,
        cost=cost,
        provider_free=cost.physical_model_calls == 0,
    )


def _unique_by_case[T: ActivationObservation | DiscoveryObservation](
    values: tuple[T, ...], label: str
) -> dict[str, T]:
    result = {item.case_id: item for item in values}
    if len(result) != len(values):
        raise ValueError(f"{label.title()} observations must have unique case IDs")
    return result


def _ratio_ppm(numerator: int, denominator: int) -> int | None:
    if denominator == 0:
        return None
    return (numerator * 1_000_000) // denominator
