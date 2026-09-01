"""Read-only pressure signals for future Proposition synthesis work.

This module deliberately has no dependency on Memory writers or the Semantic Loop.  It identifies
places where a compact company model is becoming expensive to reconstruct, but it cannot mutate
canonical state.  A separate, accepted lifecycle meaning for subsumption is required before any
candidate may become an automatic canonical synthesis.
"""

from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]


class SynthesisPressureReason(StrEnum):
    PROPOSITION_DENSITY = "proposition_density"
    RECONSTRUCTION_SIZE = "reconstruction_size"
    PROPOSITION_LANE_OMISSION = "proposition_lane_omission"
    TOPOLOGY_FRAGMENTATION = "topology_fragmentation"
    PROMPT_SIZE = "prompt_size"
    BASIS_CLOSURE_SIZE = "basis_closure_size"


class SynthesisPressureThresholds(Contract):
    """Evaluation thresholds, not runtime or canonical policy."""

    max_current_propositions: Annotated[int, Field(ge=1)] = 12
    max_reconstruction_characters: Annotated[int, Field(ge=256)] = 12_000
    max_prompt_characters: Annotated[int, Field(ge=256)] = 60_000
    max_basis_closure_items: Annotated[int, Field(ge=1)] = 24


class SynthesisCandidateCluster(Contract):
    """One already-grouped semantic neighborhood measured by evaluation code."""

    cluster_key: NonEmpty
    proposition_handles: tuple[NonEmpty, ...]
    reconstruction_characters: Annotated[int, Field(ge=0)]
    proposition_lane_omissions: Annotated[int, Field(ge=0)] = 0
    topology_warning_count: Annotated[int, Field(ge=0)] = 0
    prompt_characters: Annotated[int, Field(ge=0)] = 0
    basis_closure_items: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def unique_handles(self) -> "SynthesisCandidateCluster":
        if len(set(self.proposition_handles)) != len(self.proposition_handles):
            raise ValueError("synthesis candidate Proposition handles must be unique")
        return self


class SynthesisPressureObservation(Contract):
    cluster_key: NonEmpty
    proposition_handles: tuple[NonEmpty, ...]
    reasons: tuple[SynthesisPressureReason, ...]
    triggered: bool

    @model_validator(mode="after")
    def coherent_trigger(self) -> "SynthesisPressureObservation":
        if self.triggered != bool(self.reasons):
            raise ValueError("synthesis pressure trigger must match its reasons")
        return self


def observe_synthesis_pressure(
    candidate: SynthesisCandidateCluster,
    thresholds: SynthesisPressureThresholds | None = None,
) -> SynthesisPressureObservation:
    """Return deterministic pressure reasons without reading or writing canonical state."""

    limits = thresholds or SynthesisPressureThresholds()
    reasons: list[SynthesisPressureReason] = []
    if len(candidate.proposition_handles) > limits.max_current_propositions:
        reasons.append(SynthesisPressureReason.PROPOSITION_DENSITY)
    if candidate.reconstruction_characters > limits.max_reconstruction_characters:
        reasons.append(SynthesisPressureReason.RECONSTRUCTION_SIZE)
    if candidate.proposition_lane_omissions:
        reasons.append(SynthesisPressureReason.PROPOSITION_LANE_OMISSION)
    if candidate.topology_warning_count:
        reasons.append(SynthesisPressureReason.TOPOLOGY_FRAGMENTATION)
    if candidate.prompt_characters > limits.max_prompt_characters:
        reasons.append(SynthesisPressureReason.PROMPT_SIZE)
    if candidate.basis_closure_items > limits.max_basis_closure_items:
        reasons.append(SynthesisPressureReason.BASIS_CLOSURE_SIZE)
    return SynthesisPressureObservation(
        cluster_key=candidate.cluster_key,
        proposition_handles=candidate.proposition_handles,
        reasons=tuple(reasons),
        triggered=bool(reasons),
    )
