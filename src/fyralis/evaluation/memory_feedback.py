"""Evaluation-only contracts for the fixed-context Memory-feedback ablation."""

import hashlib
import json
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class MemoryFeedbackArm(StrEnum):
    COMPACT = "compact_six"
    NOISY = "noisy_nineteen"
    EXCLUDED = "noisy_excluded"


class MemoryFeedbackArmObservation(Contract):
    arm: MemoryFeedbackArm
    known_proposition_count: Annotated[int, Field(ge=0)]
    visible_proposition_count: Annotated[int, Field(ge=0)]
    prompt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    prompt_characters: Annotated[int, Field(ge=1)]
    canonical_writes: Annotated[int, Field(ge=0)] = 0
    physical_model_calls: Annotated[int, Field(ge=0)] = 0
    responses: tuple[dict[str, object], ...] = ()


class MemoryFeedbackReport(Contract):
    observations: Annotated[tuple[MemoryFeedbackArmObservation, ...], Field(min_length=3)]
    invariant_context_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    prompts_distinct: bool
    provider_free: bool
    passed: bool

    @model_validator(mode="after")
    def one_observation_per_arm(self) -> "MemoryFeedbackReport":
        arms = tuple(item.arm for item in self.observations)
        if set(arms) != set(MemoryFeedbackArm) or len(arms) != len(set(arms)):
            raise ValueError("Memory-feedback report requires exactly one observation per arm")
        return self


def canonical_digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def evaluate_memory_feedback(
    observations: tuple[MemoryFeedbackArmObservation, ...],
    *,
    invariant_contexts: tuple[dict[str, object], ...],
) -> MemoryFeedbackReport:
    """Prove that the ablation changes only visible Memory and performs no writes."""

    if len(observations) != 3 or len(invariant_contexts) != 3:
        raise ValueError("Memory-feedback ablation requires exactly three arms")
    context_digests = tuple(canonical_digest(item) for item in invariant_contexts)
    invariant = len(set(context_digests)) == 1
    prompt_digests = {item.prompt_digest for item in observations}
    provider_free = all(item.physical_model_calls == 0 for item in observations)
    passed = (
        invariant
        and len(prompt_digests) == 3
        and all(item.canonical_writes == 0 for item in observations)
        and {item.arm: item.visible_proposition_count for item in observations}
        == {
            MemoryFeedbackArm.COMPACT: 6,
            MemoryFeedbackArm.NOISY: 19,
            MemoryFeedbackArm.EXCLUDED: 0,
        }
    )
    return MemoryFeedbackReport(
        observations=observations,
        invariant_context_digest=context_digests[0],
        prompts_distinct=len(prompt_digests) == 3,
        provider_free=provider_free,
        passed=passed,
    )
