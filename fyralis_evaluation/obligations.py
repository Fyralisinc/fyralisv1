from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis_evaluation.scenarios import ExpectedEffect

NonEmpty = Annotated[str, Field(min_length=1)]
AlternativeFragmentGroup = Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
OBLIGATION_EVALUATOR_VERSION = "set-aware-obligations-v3"


class ForbiddenScope(StrEnum):
    GLOBAL = "global"
    REQUIREMENT_MATCHES = "requirement_matches"


class MeaningRequirement(Contract):
    label: NonEmpty
    all_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    any_fragment_groups: tuple[AlternativeFragmentGroup, ...] = ()
    distinct_group: str | None = None

    @model_validator(mode="after")
    def unique_fragments(self) -> "MeaningRequirement":
        if len(self.all_fragments) != len(set(self.all_fragments)):
            raise ValueError("meaning requirement fragments must be unique")
        if any(len(group) != len(set(group)) for group in self.any_fragment_groups):
            raise ValueError("alternative fragment groups must contain unique values")
        if len(self.any_fragment_groups) != len(set(self.any_fragment_groups)):
            raise ValueError("alternative fragment groups must be unique")
        if self.distinct_group is not None and not self.distinct_group.strip():
            raise ValueError("distinct group cannot be blank")
        return self


class ForbiddenCurrentMeaning(Contract):
    label: NonEmpty
    all_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    any_fragment_groups: tuple[AlternativeFragmentGroup, ...] = ()
    unless_any_fragments: tuple[NonEmpty, ...] = ()
    scope: ForbiddenScope = ForbiddenScope.GLOBAL
    requirement_label: str | None = None

    @model_validator(mode="after")
    def coherent_scope(self) -> "ForbiddenCurrentMeaning":
        if len(self.all_fragments) != len(set(self.all_fragments)):
            raise ValueError("forbidden meaning fragments must be unique")
        if any(len(group) != len(set(group)) for group in self.any_fragment_groups):
            raise ValueError("forbidden alternative groups must contain unique values")
        if len(self.any_fragment_groups) != len(set(self.any_fragment_groups)):
            raise ValueError("forbidden alternative groups must be unique")
        if len(self.unless_any_fragments) != len(set(self.unless_any_fragments)):
            raise ValueError("forbidden meaning exceptions must be unique")
        if self.scope == ForbiddenScope.GLOBAL and self.requirement_label is not None:
            raise ValueError("global forbidden meaning cannot name a requirement")
        if self.scope == ForbiddenScope.REQUIREMENT_MATCHES and not self.requirement_label:
            raise ValueError("local forbidden meaning requires a requirement label")
        return self


class SemanticObligations(Contract):
    requirements: tuple[MeaningRequirement, ...] = ()
    forbidden_current: tuple[ForbiddenCurrentMeaning, ...] = ()
    allowed_effects: frozenset[ExpectedEffect] = frozenset()
    expected_mutable_target_count: Annotated[int, Field(ge=0)] | None = None

    @model_validator(mode="after")
    def coherent_labels(self) -> "SemanticObligations":
        labels = [item.label for item in self.requirements]
        if len(labels) != len(set(labels)):
            raise ValueError("semantic requirement labels must be unique")
        known = set(labels)
        for forbidden in self.forbidden_current:
            if (
                forbidden.scope == ForbiddenScope.REQUIREMENT_MATCHES
                and forbidden.requirement_label not in known
            ):
                raise ValueError("local forbidden meaning names an unknown requirement")
        return self


class ObligationMatch(Contract):
    requirement_label: NonEmpty
    proposition_indexes: tuple[Annotated[int, Field(ge=0)], ...]


class ObligationFailure(Contract):
    code: NonEmpty
    label: NonEmpty
    detail: NonEmpty


class SemanticObligationResult(Contract):
    passed: bool
    matches: tuple[ObligationMatch, ...]
    failures: tuple[ObligationFailure, ...]

    @model_validator(mode="after")
    def result_shape(self) -> "SemanticObligationResult":
        if self.passed == bool(self.failures):
            raise ValueError("obligation pass state must agree with failures")
        return self


def evaluate_semantic_obligations(
    obligations: SemanticObligations,
    current_meanings: tuple[str, ...],
    *,
    actual_effects: frozenset[ExpectedEffect] = frozenset(),
    mutable_target_count: int | None = None,
) -> SemanticObligationResult:
    """Evaluate predeclared obligations across the complete current Proposition set."""

    normalized = tuple(_normalize(item) for item in current_meanings)
    matches_by_label: dict[str, tuple[int, ...]] = {}
    failures: list[ObligationFailure] = []
    for requirement in obligations.requirements:
        fragments = tuple(_normalize(item) for item in requirement.all_fragments)
        alternative_groups = tuple(
            tuple(_normalize(item) for item in group) for group in requirement.any_fragment_groups
        )
        matches = tuple(
            index
            for index, meaning in enumerate(normalized)
            if all(fragment in meaning for fragment in fragments)
            and all(any(fragment in meaning for fragment in group) for group in alternative_groups)
        )
        matches_by_label[requirement.label] = matches
        if not matches:
            failures.append(
                ObligationFailure(
                    code="required_meaning_missing",
                    label=requirement.label,
                    detail=(
                        "no current Proposition contains every required fragment and one "
                        "alternative from each required group"
                    ),
                )
            )

    distinct_groups = {
        item.distinct_group for item in obligations.requirements if item.distinct_group is not None
    }
    for group in sorted(distinct_groups):
        labels = tuple(
            item.label for item in obligations.requirements if item.distinct_group == group
        )
        if not _has_distinct_assignment(labels, matches_by_label):
            failures.append(
                ObligationFailure(
                    code="independent_meanings_collapsed",
                    label=group,
                    detail="independent requirements do not match distinct current Propositions",
                )
            )

    for forbidden in obligations.forbidden_current:
        fragments = tuple(_normalize(item) for item in forbidden.all_fragments)
        alternative_groups = tuple(
            tuple(_normalize(item) for item in group) for group in forbidden.any_fragment_groups
        )
        exceptions = tuple(_normalize(item) for item in forbidden.unless_any_fragments)
        indexes = (
            tuple(range(len(normalized)))
            if forbidden.scope == ForbiddenScope.GLOBAL
            else matches_by_label.get(forbidden.requirement_label or "", ())
        )
        if any(
            all(fragment in normalized[index] for fragment in fragments)
            and all(
                any(fragment in normalized[index] for fragment in group)
                for group in alternative_groups
            )
            and not any(exception in normalized[index] for exception in exceptions)
            for index in indexes
        ):
            failures.append(
                ObligationFailure(
                    code="forbidden_current_meaning",
                    label=forbidden.label,
                    detail=f"forbidden fragments remain in {forbidden.scope.value} scope",
                )
            )

    disallowed = actual_effects - obligations.allowed_effects
    if disallowed:
        failures.append(
            ObligationFailure(
                code="lifecycle_effect_not_allowed",
                label="allowed_effects",
                detail=", ".join(sorted(item.value for item in disallowed)),
            )
        )
    if (
        obligations.expected_mutable_target_count is not None
        and mutable_target_count != obligations.expected_mutable_target_count
    ):
        failures.append(
            ObligationFailure(
                code="mutable_target_count_changed",
                label="mutable_targets",
                detail=(
                    f"expected {obligations.expected_mutable_target_count}, "
                    f"observed {mutable_target_count}"
                ),
            )
        )
    return SemanticObligationResult(
        passed=not failures,
        matches=tuple(
            ObligationMatch(
                requirement_label=item.label, proposition_indexes=matches_by_label[item.label]
            )
            for item in obligations.requirements
        ),
        failures=tuple(failures),
    )


def _has_distinct_assignment(
    labels: tuple[str, ...],
    matches_by_label: dict[str, tuple[int, ...]],
) -> bool:
    def assign(position: int, used: frozenset[int]) -> bool:
        if position == len(labels):
            return True
        return any(
            index not in used and assign(position + 1, used | {index})
            for index in matches_by_label[labels[position]]
        )

    return assign(0, frozenset())


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())
