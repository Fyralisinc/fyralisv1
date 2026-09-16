import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, TypeAdapter

from fyralis.foundation import Contract


class ExpectedEffect(StrEnum):
    REMEMBER = "remember"
    SAME_AS = "same_as"
    REPLACE = "replace"
    RETIRE = "retire"
    NO_CHANGE = "no_change"
    ABSTAIN = "abstain"


class ScenarioCase(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    purpose: Annotated[str, Field(min_length=1)]
    evidence: tuple[Annotated[str, Field(min_length=1)], ...]
    existing_memory: tuple[Annotated[str, Field(min_length=1)], ...] = ()
    required_effects: frozenset[ExpectedEffect]
    forbidden_effects: frozenset[ExpectedEffect]
    acceptable_granularities: tuple[Annotated[str, Field(min_length=1)], ...]
    category: Annotated[str, Field(min_length=1)] = "general"
    permitted_delayed_effects: frozenset[ExpectedEffect] = frozenset()
    required_qualifiers: tuple[Annotated[str, Field(min_length=1)], ...] = ()
    required_objects: tuple[Annotated[str, Field(min_length=1)], ...] = ()
    minimum_basis_evidence: Annotated[int, Field(ge=0)] = 0


class DurableFactObservation(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    immediate_effects: frozenset[ExpectedEffect]
    eventual_effects: frozenset[ExpectedEffect] = frozenset()
    proposition_meanings: tuple[str, ...] = ()
    grounded_objects: tuple[str, ...] = ()
    basis_evidence_count: Annotated[int, Field(ge=0)] = 0


class DurableFactCaseScore(Contract):
    case_id: Annotated[str, Field(min_length=1)]
    immediate_effect_passed: bool
    eventual_effect_passed: bool
    qualifier_passed: bool
    object_passed: bool
    basis_passed: bool
    forbidden_effects_absent: bool
    passed: bool


class DurableFactReport(Contract):
    scores: tuple[DurableFactCaseScore, ...]
    immediate_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    eventual_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    false_positive_retention_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    passed: bool


class OpenScenarioSuite(Contract):
    version: Annotated[int, Field(ge=1)]
    cases: Annotated[tuple[ScenarioCase, ...], Field(min_length=1)]

    @classmethod
    def load(cls, path: Path) -> "OpenScenarioSuite":
        return cls.model_validate_json(path.read_text())

    def assert_oracle_effects(self, effects: dict[str, frozenset[ExpectedEffect]]) -> None:
        for case in self.cases:
            actual = effects.get(case.case_id)
            if actual is None:
                raise AssertionError(f"missing oracle result for {case.case_id}")
            if not case.required_effects <= actual:
                raise AssertionError(f"{case.case_id} missed required effects")
            forbidden = case.forbidden_effects & actual
            if forbidden:
                raise AssertionError(f"{case.case_id} produced forbidden effects: {forbidden}")


SCENARIO_SUITE_ADAPTER = TypeAdapter(OpenScenarioSuite)


def canonical_suite_digest(suite: OpenScenarioSuite) -> str:
    return json.dumps(suite.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))


def evaluate_durable_fact_observations(
    suite: OpenScenarioSuite,
    observations: tuple[DurableFactObservation, ...],
) -> DurableFactReport:
    """Score immediate and eventual retention separately without a model call."""

    by_id = {item.case_id: item for item in observations}
    if len(by_id) != len(observations):
        raise ValueError("durable-fact observation case IDs must be unique")
    scores: list[DurableFactCaseScore] = []
    expected_immediate = 0
    captured_immediate = 0
    expected_eventual = 0
    captured_eventual = 0
    false_positive_cases = 0
    false_positive_retained = 0
    for case in suite.cases:
        observation = by_id.get(case.case_id)
        if observation is None:
            raise ValueError(f"missing durable-fact observation for {case.case_id}")
        immediate = case.required_effects <= observation.immediate_effects
        eventual_allowed = case.required_effects | case.permitted_delayed_effects
        eventual = not observation.eventual_effects or bool(
            eventual_allowed & observation.eventual_effects
        )
        text = "\n".join(observation.proposition_meanings).casefold()
        qualifiers = all(item.casefold() in text for item in case.required_qualifiers)
        objects = set(observation.grounded_objects)
        object_passed = set(case.required_objects) <= objects
        basis = observation.basis_evidence_count >= case.minimum_basis_evidence
        all_effects = observation.immediate_effects | observation.eventual_effects
        forbidden_absent = not bool(case.forbidden_effects & all_effects)
        passed = (
            immediate and eventual and qualifiers and object_passed and basis and forbidden_absent
        )
        scores.append(
            DurableFactCaseScore(
                case_id=case.case_id,
                immediate_effect_passed=immediate,
                eventual_effect_passed=eventual,
                qualifier_passed=qualifiers,
                object_passed=object_passed,
                basis_passed=basis,
                forbidden_effects_absent=forbidden_absent,
                passed=passed,
            )
        )
        if ExpectedEffect.NO_CHANGE not in case.required_effects:
            expected_immediate += 1
            captured_immediate += int(immediate)
            expected_eventual += 1
            captured_eventual += int(eventual)
        else:
            false_positive_cases += 1
            false_positive_retained += int(
                bool(
                    all_effects
                    & {
                        ExpectedEffect.REMEMBER,
                        ExpectedEffect.REPLACE,
                        ExpectedEffect.SAME_AS,
                    }
                )
            )
    return DurableFactReport(
        scores=tuple(scores),
        immediate_recall_ppm=_ppm(captured_immediate, expected_immediate),
        eventual_recall_ppm=_ppm(captured_eventual, expected_eventual),
        false_positive_retention_ppm=_ppm(false_positive_retained, false_positive_cases),
        passed=all(item.passed for item in scores),
    )


def _ppm(numerator: int, denominator: int) -> int:
    return 0 if denominator == 0 else numerator * 1_000_000 // denominator
