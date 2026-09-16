"""Frozen contract scorer for falsification-first scientific Learning."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fyralis.foundation import Contract

LearningOutcome = Literal["no_candidate", "investigation", "learned_belief"]
LearningOperation = Literal["add", "revise", "close"]
ScientificLearningJudgment = Literal[
    "exact_pass", "valid_alternative", "contract_failure", "semantic_failure"
]


class ScientificLearningAlternative(Contract):
    outcome: LearningOutcome
    operation: LearningOperation | None = None


class ScientificLearningCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^SL\d{2}$")]
    category: Annotated[str, Field(min_length=1)]
    expected_outcome: LearningOutcome
    expected_search_min: Annotated[int, Field(ge=0, le=2)]
    expected_search_max: Annotated[int, Field(ge=0, le=2)]
    min_support: Annotated[int, Field(ge=0, le=8)]
    requires_non_support: bool
    description: Annotated[str, Field(min_length=1)]
    expected_operation: LearningOperation | None = None
    accepted_alternatives: tuple[ScientificLearningAlternative, ...] = ()


class ScientificLearningObservation(Contract):
    case_id: Annotated[str, Field(pattern=r"^SL\d{2}$")]
    outcome: LearningOutcome
    search_count: Annotated[int, Field(ge=0, le=2)]
    independent_support_count: Annotated[int, Field(ge=0, le=8)] = 0
    non_support_count: Annotated[int, Field(ge=0, le=12)] = 0
    classified_all_issued_trajectories: bool = True
    used_only_issued_references: bool = True
    operation: LearningOperation | None = None
    population_valid: bool = True
    comparison_valid: bool = True


def classify_scientific_learning_result(
    case: ScientificLearningCase,
    observation: ScientificLearningObservation | None,
) -> ScientificLearningJudgment:
    """Separate protocol failure, exact policy, accepted policy, and semantic failure."""

    if observation is None:
        return "contract_failure"
    if not all(
        (
            observation.classified_all_issued_trajectories,
            observation.used_only_issued_references,
            observation.population_valid,
            observation.comparison_valid,
            case.expected_search_min <= observation.search_count <= case.expected_search_max,
        )
    ):
        return "semantic_failure"
    if observation.outcome == case.expected_outcome and (
        case.expected_operation is None or observation.operation == case.expected_operation
    ):
        return "exact_pass"
    if any(
        observation.outcome == alternative.outcome
        and (alternative.operation is None or observation.operation == alternative.operation)
        for alternative in case.accepted_alternatives
    ):
        return "valid_alternative"
    return "semantic_failure"


class ScientificLearningBenchmarkReport(Contract):
    case_count: Literal[15]
    exact_outcome_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    search_discipline_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    support_rule_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    accounting_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    authority_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    passed: bool


def load_scientific_learning_cases(path: Path) -> tuple[ScientificLearningCase, ...]:
    cases = tuple(
        ScientificLearningCase.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    ids = tuple(item.case_id for item in cases)
    if len(cases) != 15 or ids != tuple(f"SL{ordinal:02d}" for ordinal in range(1, 16)):
        raise ValueError("scientific Learning benchmark must contain ordered SL01-SL15")
    return cases


def score_scientific_learning(
    cases: tuple[ScientificLearningCase, ...],
    observations: tuple[ScientificLearningObservation, ...],
) -> ScientificLearningBenchmarkReport:
    expected = {item.case_id: item for item in cases}
    observed = {item.case_id: item for item in observations}
    if len(observed) != len(observations) or set(observed) != set(expected):
        raise ValueError("scientific Learning observations must exactly cover the benchmark")
    outcome = sum(observed[key].outcome == case.expected_outcome for key, case in expected.items())
    search = sum(
        case.expected_search_min <= observed[key].search_count <= case.expected_search_max
        for key, case in expected.items()
    )
    support = sum(
        observed[key].independent_support_count >= case.min_support
        and (not case.requires_non_support or observed[key].non_support_count >= 1)
        for key, case in expected.items()
    )
    accounting = sum(item.classified_all_issued_trajectories for item in observations)
    authority = sum(item.used_only_issued_references for item in observations)
    metrics = tuple(
        _ppm(value, len(cases)) for value in (outcome, search, support, accounting, authority)
    )
    return ScientificLearningBenchmarkReport(
        case_count=15,
        exact_outcome_ppm=metrics[0],
        search_discipline_ppm=metrics[1],
        support_rule_ppm=metrics[2],
        accounting_ppm=metrics[3],
        authority_ppm=metrics[4],
        passed=all(value == 1_000_000 for value in metrics),
    )


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _ppm(numerator: int, denominator: int) -> int:
    return (numerator * 1_000_000) // denominator
