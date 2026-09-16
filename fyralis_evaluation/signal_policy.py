from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]
SIGNAL_POLICY_VERSION = "locality-provenance-v1"


class MeaningPattern(Contract):
    label: NonEmpty
    all_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_fragments(self) -> "MeaningPattern":
        if len(self.all_fragments) != len(set(self.all_fragments)):
            raise ValueError("meaning-pattern fragments must be unique")
        return self


class SignalLocalityPolicy(Contract):
    signal_id: NonEmpty
    forbidden_touched_targets: tuple[MeaningPattern, ...] = ()
    forbidden_same_as_targets: tuple[MeaningPattern, ...] = ()


class SignalPolicyFailure(Contract):
    code: NonEmpty
    label: NonEmpty
    proposition_indexes: tuple[Annotated[int, Field(ge=0)], ...]
    detail: NonEmpty


class SignalPolicyResult(Contract):
    signal_id: NonEmpty
    passed: bool
    touched_target_count: Annotated[int, Field(ge=0)]
    same_as_target_count: Annotated[int, Field(ge=0)]
    failures: tuple[SignalPolicyFailure, ...]

    @model_validator(mode="after")
    def coherent_result(self) -> "SignalPolicyResult":
        if self.passed == bool(self.failures):
            raise ValueError("signal-policy pass state must agree with failures")
        return self


def evaluate_signal_policy(
    policy: SignalLocalityPolicy,
    *,
    touched_target_meanings: tuple[str, ...],
    same_as_target_meanings: tuple[str, ...],
) -> SignalPolicyResult:
    """Evaluate predeclared locality and sameness constraints over an assay signal."""

    failures: list[SignalPolicyFailure] = []
    for pattern in policy.forbidden_touched_targets:
        indexes = _matching_indexes(pattern, touched_target_meanings)
        if indexes:
            failures.append(
                SignalPolicyFailure(
                    code="dependent_state_rewrite",
                    label=pattern.label,
                    proposition_indexes=indexes,
                    detail="the trigger touched a predeclared dependent target",
                )
            )
    for pattern in policy.forbidden_same_as_targets:
        indexes = _matching_indexes(pattern, same_as_target_meanings)
        if indexes:
            failures.append(
                SignalPolicyFailure(
                    code="unsupported_same_as",
                    label=pattern.label,
                    proposition_indexes=indexes,
                    detail="the trigger did not restate this target's complete useful meaning",
                )
            )
    return SignalPolicyResult(
        signal_id=policy.signal_id,
        passed=not failures,
        touched_target_count=len(touched_target_meanings),
        same_as_target_count=len(same_as_target_meanings),
        failures=tuple(failures),
    )


def _matching_indexes(pattern: MeaningPattern, meanings: tuple[str, ...]) -> tuple[int, ...]:
    fragments = tuple(_normalize(item) for item in pattern.all_fragments)
    return tuple(
        index
        for index, meaning in enumerate(meanings)
        if all(fragment in _normalize(meaning) for fragment in fragments)
    )


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())
