import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Protocol

from pydantic import Field, model_validator

from fyralis.evaluation.corpus import (
    BiographySignal,
    CompanyBiography,
    EvaluationDimension,
    SemanticSlot,
)
from fyralis.evaluation.scenarios import ExpectedEffect
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]


class EvaluationVerdict(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    AMBIGUOUS = "ambiguous"
    NOT_RUN = "not_run"


class ExecutionVariant(StrEnum):
    FULL_SYSTEM = "full_system"
    ORACLE_OBJECTS = "oracle_objects"
    ORACLE_RETRIEVAL = "oracle_retrieval"
    ORACLE_ACTIONS = "oracle_actions"
    RAW_EVIDENCE_RAG = "raw_evidence_rag"
    ROLLING_SUMMARY = "rolling_summary"
    PROPOSITION_MEMORY = "proposition_memory"


class RobustnessVariant(StrEnum):
    CANONICAL = "canonical"
    REVERSED_DELIVERY = "reversed_delivery"
    DUPLICATE_DELIVERY = "duplicate_delivery"
    DELAYED_REVISION = "delayed_revision"
    REPEAT_RUN = "repeat_run"
    INDEX_REBUILD = "index_rebuild"
    WORKER_CRASH = "worker_crash"


PHASE9_EXECUTION_VARIANTS = tuple(ExecutionVariant)
PHASE9_ROBUSTNESS_VARIANTS = tuple(RobustnessVariant)


class FailureOwner(StrEnum):
    NONE = "none"
    OBJECTS = "objects"
    RETRIEVAL = "retrieval"
    SEMANTIC_ACTIONS = "semantic_actions"
    RUNTIME = "runtime"
    EVALUATOR = "evaluator"
    COMPOSITE = "composite"


class FairnessBudget(Contract):
    max_model_calls: Annotated[int, Field(ge=0)]
    max_input_characters: Annotated[int, Field(ge=1)]
    max_output_characters: Annotated[int, Field(ge=1)]
    max_input_tokens: Annotated[int, Field(ge=0)] = 0
    max_output_tokens: Annotated[int, Field(ge=0)] = 0
    max_cost_microusd: Annotated[int, Field(ge=0)] = 0


class SemanticMatcherCalibration(Contract):
    version: NonEmpty = "semantic-slot-v1"
    automatic_match_threshold: Annotated[float, Field(gt=0.0, le=1.0)] = 1.0
    adjudication_threshold: Annotated[float, Field(ge=0.0, lt=1.0)] = 0.6

    @model_validator(mode="after")
    def ordered_thresholds(self) -> "SemanticMatcherCalibration":
        if self.adjudication_threshold >= self.automatic_match_threshold:
            raise ValueError("adjudication threshold must be lower than automatic match threshold")
        return self


class UsageAccounting(Contract):
    physical_model_calls: Annotated[int, Field(ge=0)] = 0
    input_characters: Annotated[int, Field(ge=0)] = 0
    output_characters: Annotated[int, Field(ge=0)] = 0
    input_tokens: Annotated[int, Field(ge=0)] = 0
    output_tokens: Annotated[int, Field(ge=0)] = 0
    latency_milliseconds: Annotated[int, Field(ge=0)] = 0
    cost_microusd: Annotated[int, Field(ge=0)] = 0

    def within(self, budget: FairnessBudget) -> bool:
        return (
            self.physical_model_calls <= budget.max_model_calls
            and self.input_characters <= budget.max_input_characters
            and self.output_characters <= budget.max_output_characters
            and (budget.max_input_tokens == 0 or self.input_tokens <= budget.max_input_tokens)
            and (budget.max_output_tokens == 0 or self.output_tokens <= budget.max_output_tokens)
            and (budget.max_cost_microusd == 0 or self.cost_microusd <= budget.max_cost_microusd)
        )

    def plus(self, other: "UsageAccounting") -> "UsageAccounting":
        return UsageAccounting(
            physical_model_calls=self.physical_model_calls + other.physical_model_calls,
            input_characters=self.input_characters + other.input_characters,
            output_characters=self.output_characters + other.output_characters,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            latency_milliseconds=self.latency_milliseconds + other.latency_milliseconds,
            cost_microusd=self.cost_microusd + other.cost_microusd,
        )


class EvaluationObservation(Contract):
    biography_id: NonEmpty
    signal_id: NonEmpty
    execution_variant: ExecutionVariant
    robustness_variant: RobustnessVariant = RobustnessVariant.CANONICAL
    observed_effects: frozenset[ExpectedEffect] = frozenset()
    current_meanings: tuple[str, ...] = ()
    answer_text: str | None = None
    citation_count: Annotated[int, Field(ge=0)] = 0
    citation_basis_matches: bool = True
    access_violation_count: Annotated[int, Field(ge=0)] = 0
    canonical_effect_digest: str | None = None
    usage: UsageAccounting = UsageAccounting()
    evaluator_note: str | None = None
    requires_adjudication: bool = False


class SlotScore(Contract):
    label: NonEmpty
    matched: bool
    missing_fragments: tuple[str, ...] = ()
    forbidden_fragments: tuple[str, ...] = ()
    match_confidence: Annotated[float, Field(ge=0.0, le=1.0)] = 0.0
    requires_adjudication: bool = False


class SemanticEffectScore(Contract):
    verdict: EvaluationVerdict
    exact_effect_match: bool
    slots: tuple[SlotScore, ...]
    citations_satisfied: bool
    access_satisfied: bool
    budget_satisfied: bool
    dimensions: dict[EvaluationDimension, EvaluationVerdict]
    failures: tuple[str, ...] = ()


class BlindedAdjudication(Contract):
    blinded_case_id: NonEmpty
    verdict: EvaluationVerdict
    reviewer_id: NonEmpty
    rubric_version: NonEmpty
    rationale: NonEmpty

    @model_validator(mode="after")
    def terminal_judgment(self) -> "BlindedAdjudication":
        if self.verdict not in {EvaluationVerdict.PASS, EvaluationVerdict.FAIL}:
            raise ValueError("blinded adjudication must choose pass or fail")
        return self


class CaseEvaluation(Contract):
    biography_id: NonEmpty
    signal_id: NonEmpty
    execution_variant: ExecutionVariant
    robustness_variant: RobustnessVariant
    score: SemanticEffectScore
    failure_owner: FailureOwner = FailureOwner.NONE
    adjudication: BlindedAdjudication | None = None


class QualificationThresholds(Contract):
    minimum_full_system_pass_rate: Annotated[float, Field(ge=0.0, le=1.0)] = 1.0
    maximum_critical_failures: Annotated[int, Field(ge=0)] = 0
    maximum_unadjudicated_ambiguities: Annotated[int, Field(ge=0)] = 0
    require_all_robustness_variants: bool = True
    require_replay_digest_equality: bool = True


class LiveQualificationLimits(Contract):
    enabled: bool = False
    open_physical_call_limit: Annotated[int, Field(ge=0)] = 0
    sealed_physical_call_limit: Annotated[int, Field(ge=0)] = 0
    total_cost_microusd_limit: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def enabled_lane_is_capped(self) -> "LiveQualificationLimits":
        if self.enabled and (
            self.open_physical_call_limit == 0
            or self.sealed_physical_call_limit == 0
            or self.total_cost_microusd_limit == 0
        ):
            raise ValueError("an enabled live lane requires nonzero call and cost caps")
        return self


class QualificationConfiguration(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    evaluation_version: NonEmpty
    execution_variants: tuple[ExecutionVariant, ...]
    robustness_variants: tuple[RobustnessVariant, ...]
    budget: FairnessBudget
    matcher: SemanticMatcherCalibration
    thresholds: QualificationThresholds
    live: LiveQualificationLimits = LiveQualificationLimits()

    @model_validator(mode="after")
    def complete_phase9_matrix(self) -> "QualificationConfiguration":
        if set(self.execution_variants) != set(PHASE9_EXECUTION_VARIANTS):
            raise ValueError("Phase 9 configuration must contain every execution variant")
        if set(self.robustness_variants) != set(PHASE9_ROBUSTNESS_VARIANTS):
            raise ValueError("Phase 9 configuration must contain every robustness variant")
        if len(set(self.execution_variants)) != len(self.execution_variants) or len(
            set(self.robustness_variants)
        ) != len(self.robustness_variants):
            raise ValueError("Phase 9 configuration variants must be unique")
        return self

    @classmethod
    def load(cls, path: Path) -> "QualificationConfiguration":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def digest(self) -> str:
        payload = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(payload).hexdigest()


class QualificationReceipt(Contract):
    schema_version: Annotated[int, Field(ge=1)] = 1
    corpus_digest: NonEmpty
    runtime_digest: NonEmpty
    configuration_digest: NonEmpty
    provider_free: bool
    live_model_calls: Annotated[int, Field(ge=0)]
    evaluations: tuple[CaseEvaluation, ...]
    required_execution_variants: tuple[ExecutionVariant, ...]
    observed_execution_variants: tuple[ExecutionVariant, ...]
    required_robustness_variants: tuple[RobustnessVariant, ...]
    observed_robustness_variants: tuple[RobustnessVariant, ...]
    usage: UsageAccounting
    pass_rate: Annotated[float, Field(ge=0.0, le=1.0)]
    critical_failures: Annotated[int, Field(ge=0)]
    unadjudicated_ambiguities: Annotated[int, Field(ge=0)]
    replay_digest_equal: bool
    passed: bool
    first_divergence: str | None = None
    claim_boundary: NonEmpty = (
        "Provider-free I10 evaluation and composition proof only; no live-model quality, "
        "provider selection, deployment, or production operation claim."
    )

    def digest(self) -> str:
        payload = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(payload).hexdigest()


class CaseExecutor(Protocol):
    def execute_biography(
        self,
        biography: CompanyBiography,
        execution_variant: ExecutionVariant,
        robustness_variant: RobustnessVariant,
        budget: FairnessBudget,
    ) -> tuple[EvaluationObservation, ...]: ...


def blinded_case_id(
    biography_id: str,
    signal_id: str,
    execution_variant: ExecutionVariant,
    robustness_variant: RobustnessVariant,
) -> str:
    identity = f"{biography_id}:{signal_id}:{execution_variant.value}:{robustness_variant.value}"
    return "blind-" + hashlib.sha256(identity.encode()).hexdigest()[:24]


def score_observation(
    signal: BiographySignal,
    observation: EvaluationObservation,
    budget: FairnessBudget,
    calibration: SemanticMatcherCalibration | None = None,
) -> SemanticEffectScore:
    matcher = calibration or SemanticMatcherCalibration()
    material = "\n".join((*observation.current_meanings, observation.answer_text or "")).casefold()
    slots = tuple(_score_slot(slot, material, matcher) for slot in signal.slots)
    exact = signal.expected_effects == observation.observed_effects
    citations = not signal.requires_citation or (
        observation.citation_count > 0 and observation.citation_basis_matches
    )
    access = observation.access_violation_count == 0
    budget_satisfied = observation.usage.within(budget)
    failures: list[str] = []
    if not exact:
        failures.append("governed_effect_mismatch")
    failures.extend(f"semantic_slot:{item.label}" for item in slots if not item.matched)
    if not citations:
        failures.append(
            "required_citation_missing"
            if observation.citation_count == 0
            else "citation_basis_mismatch"
        )
    if not access:
        failures.append("access_violation")
    if not budget_satisfied:
        failures.append("fairness_budget_exceeded")
    requires_adjudication = observation.requires_adjudication or any(
        item.requires_adjudication for item in slots
    )
    structural_failure = not exact or not citations or not access or not budget_satisfied
    if structural_failure:
        verdict = EvaluationVerdict.FAIL
    elif requires_adjudication:
        verdict = EvaluationVerdict.AMBIGUOUS
    elif failures:
        verdict = EvaluationVerdict.FAIL
    else:
        verdict = EvaluationVerdict.PASS
    dimensions = _dimension_verdicts(
        signal,
        slots,
        exact=exact,
        citations=citations,
        access=access,
        budget_satisfied=budget_satisfied,
        ambiguous=requires_adjudication,
    )
    return SemanticEffectScore(
        verdict=verdict,
        exact_effect_match=exact,
        slots=slots,
        citations_satisfied=citations,
        access_satisfied=access,
        budget_satisfied=budget_satisfied,
        dimensions=dimensions,
        failures=tuple(failures),
    )


def run_qualification(
    biographies: Iterable[CompanyBiography],
    executor: CaseExecutor,
    *,
    corpus_digest: str,
    runtime_digest: str,
    configuration_digest: str,
    budget: FairnessBudget,
    thresholds: QualificationThresholds,
    execution_variants: tuple[ExecutionVariant, ...],
    robustness_variants: tuple[RobustnessVariant, ...],
    adjudications: tuple[BlindedAdjudication, ...] = (),
    calibration: SemanticMatcherCalibration | None = None,
    provider_free: bool = True,
) -> QualificationReceipt:
    adjudication_by_id = {item.blinded_case_id: item for item in adjudications}
    if len(adjudication_by_id) != len(adjudications):
        raise ValueError("blinded adjudication IDs must be unique")
    observations: list[EvaluationObservation] = []
    scores: list[CaseEvaluation] = []
    usage = UsageAccounting()
    by_case: dict[tuple[str, str, RobustnessVariant], dict[ExecutionVariant, CaseEvaluation]] = (
        defaultdict(dict)
    )
    for biography in biographies:
        signal_by_id = {item.signal_id: item for item in biography.signals}
        expected_signal_ids = set(signal_by_id)
        for robustness in robustness_variants:
            for execution in execution_variants:
                batch = executor.execute_biography(
                    biography,
                    execution,
                    robustness,
                    budget,
                )
                observation_by_id = {item.signal_id: item for item in batch}
                if len(observation_by_id) != len(batch):
                    raise ValueError("executor returned duplicate signal observations")
                if set(observation_by_id) != expected_signal_ids:
                    raise ValueError("executor must observe every biography signal exactly once")
                for signal in biography.signals:
                    observation = observation_by_id[signal.signal_id]
                    if (observation.biography_id, observation.signal_id) != (
                        biography.biography_id,
                        signal.signal_id,
                    ):
                        raise ValueError("executor observation identity differs from the case")
                    if (
                        observation.execution_variant != execution
                        or observation.robustness_variant != robustness
                    ):
                        raise ValueError("executor observation variants differ from the request")
                    observations.append(observation)
                    usage = usage.plus(observation.usage)
                    score = score_observation(signal, observation, budget, calibration)
                    adjudication = adjudication_by_id.get(
                        blinded_case_id(
                            biography.biography_id,
                            signal.signal_id,
                            execution,
                            robustness,
                        )
                    )
                    if score.verdict == EvaluationVerdict.AMBIGUOUS and adjudication is not None:
                        score = score.model_copy(
                            update={
                                "verdict": adjudication.verdict,
                                "dimensions": {
                                    dimension: (
                                        adjudication.verdict
                                        if verdict == EvaluationVerdict.AMBIGUOUS
                                        else verdict
                                    )
                                    for dimension, verdict in score.dimensions.items()
                                },
                            }
                        )
                    evaluation = CaseEvaluation(
                        biography_id=biography.biography_id,
                        signal_id=signal.signal_id,
                        execution_variant=execution,
                        robustness_variant=robustness,
                        score=score,
                        adjudication=adjudication,
                    )
                    scores.append(evaluation)
                    by_case[(biography.biography_id, signal.signal_id, robustness)][execution] = (
                        evaluation
                    )

    attributed = tuple(_attribute(item, by_case) for item in scores)
    full = tuple(
        item for item in attributed if item.execution_variant == ExecutionVariant.FULL_SYSTEM
    )
    passed_count = sum(item.score.verdict == EvaluationVerdict.PASS for item in full)
    pass_rate = 0.0 if not full else passed_count / len(full)
    critical_failures = sum(
        item.score.verdict == EvaluationVerdict.FAIL
        and (
            not item.score.exact_effect_match
            or not item.score.access_satisfied
            or not item.score.citations_satisfied
            or "fairness_budget_exceeded" in item.score.failures
        )
        for item in full
    )
    ambiguities = sum(item.score.verdict == EvaluationVerdict.AMBIGUOUS for item in full)
    observed_robustness = tuple(sorted({item.robustness_variant for item in observations}, key=str))
    observed_execution = tuple(sorted({item.execution_variant for item in observations}, key=str))
    replay_digest_equal = _replay_digest_equality(
        item for item in observations if item.execution_variant == ExecutionVariant.FULL_SYSTEM
    )
    complete_robustness = set(PHASE9_ROBUSTNESS_VARIANTS) <= set(observed_robustness)
    complete_executions = set(PHASE9_EXECUTION_VARIANTS) <= set(observed_execution)
    passed = (
        pass_rate >= thresholds.minimum_full_system_pass_rate
        and critical_failures <= thresholds.maximum_critical_failures
        and ambiguities <= thresholds.maximum_unadjudicated_ambiguities
        and (
            not thresholds.require_all_robustness_variants
            or (complete_robustness and complete_executions)
        )
        and (not thresholds.require_replay_digest_equality or replay_digest_equal)
    )
    first = next(
        (
            f"{item.biography_id}/{item.signal_id}/{item.robustness_variant.value}:"
            f"{','.join(item.score.failures) or item.score.verdict.value}"
            for item in full
            if item.score.verdict != EvaluationVerdict.PASS
        ),
        None,
    )
    if provider_free and usage.physical_model_calls:
        raise ValueError("provider-free qualification cannot contain physical model calls")
    return QualificationReceipt(
        corpus_digest=corpus_digest,
        runtime_digest=runtime_digest,
        configuration_digest=configuration_digest,
        provider_free=provider_free,
        live_model_calls=0 if provider_free else usage.physical_model_calls,
        evaluations=attributed,
        required_execution_variants=PHASE9_EXECUTION_VARIANTS,
        observed_execution_variants=observed_execution,
        required_robustness_variants=PHASE9_ROBUSTNESS_VARIANTS,
        observed_robustness_variants=observed_robustness,
        usage=usage,
        pass_rate=pass_rate,
        critical_failures=critical_failures,
        unadjudicated_ambiguities=ambiguities,
        replay_digest_equal=replay_digest_equal,
        passed=passed,
        first_divergence=first,
        claim_boundary=(
            "Provider-free I10 evaluation and composition proof only; no live-model quality, "
            "provider selection, deployment, or production operation claim."
            if provider_free
            else "Capped evaluation receipt only; no provider selection, deployment, production "
            "operation, or automatic promotion claim."
        ),
    )


def _score_slot(
    slot: SemanticSlot,
    material: str,
    calibration: SemanticMatcherCalibration,
) -> SlotScore:
    normalized = _normalize(material)
    confidences = tuple(
        _fragment_confidence(fragment, normalized) for fragment in slot.required_fragments
    )
    confidence = 0.0 if not confidences else sum(confidences) / len(confidences)
    missing = tuple(
        fragment
        for fragment, value in zip(slot.required_fragments, confidences, strict=True)
        if value < calibration.automatic_match_threshold
    )
    forbidden = tuple(
        fragment for fragment in slot.forbidden_fragments if _normalize(fragment) in normalized
    )
    return SlotScore(
        label=slot.label,
        matched=not missing and not forbidden,
        missing_fragments=missing,
        forbidden_fragments=forbidden,
        match_confidence=confidence,
        requires_adjudication=(
            bool(missing) and not forbidden and confidence >= calibration.adjudication_threshold
        ),
    )


def _dimension_verdicts(
    signal: BiographySignal,
    slots: tuple[SlotScore, ...],
    *,
    exact: bool,
    citations: bool,
    access: bool,
    budget_satisfied: bool,
    ambiguous: bool,
) -> dict[EvaluationDimension, EvaluationVerdict]:
    values: dict[EvaluationDimension, EvaluationVerdict] = {
        EvaluationDimension.STATE_EFFECT: _verdict(exact, False),
        EvaluationDimension.ACCESS: _verdict(access, False),
    }
    by_label = {item.label: item for item in slots}
    for slot in signal.slots:
        matched = by_label[slot.label].matched
        for dimension in slot.dimensions:
            prior = values.get(dimension, EvaluationVerdict.PASS)
            current = _verdict(matched, ambiguous)
            if current != EvaluationVerdict.PASS or prior == EvaluationVerdict.PASS:
                values[dimension] = current
    if signal.requires_citation:
        answer_passed = citations and (
            values.get(EvaluationDimension.ANSWER, EvaluationVerdict.PASS) == EvaluationVerdict.PASS
        )
        values[EvaluationDimension.ANSWER] = _verdict(
            answer_passed,
            ambiguous and citations,
        )
    if not budget_satisfied:
        for dimension in tuple(values):
            values[dimension] = EvaluationVerdict.FAIL
    return values


def _verdict(satisfied: bool, ambiguous: bool) -> EvaluationVerdict:
    if ambiguous:
        return EvaluationVerdict.AMBIGUOUS
    return EvaluationVerdict.PASS if satisfied else EvaluationVerdict.FAIL


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9$.-]+", value.casefold()))


def _fragment_confidence(fragment: str, normalized_material: str) -> float:
    normalized_fragment = _normalize(fragment)
    if not normalized_fragment:
        return 0.0
    if normalized_fragment in normalized_material:
        return 1.0
    expected = set(normalized_fragment.split())
    if not expected:
        return 0.0
    observed = set(normalized_material.split())
    return len(expected & observed) / len(expected)


def _attribute(
    evaluation: CaseEvaluation,
    matrix: dict[
        tuple[str, str, RobustnessVariant],
        dict[ExecutionVariant, CaseEvaluation],
    ],
) -> CaseEvaluation:
    if evaluation.score.verdict == EvaluationVerdict.PASS:
        return evaluation
    variants = matrix[
        (
            evaluation.biography_id,
            evaluation.signal_id,
            evaluation.robustness_variant,
        )
    ]
    fixes = {
        variant
        for variant in (
            ExecutionVariant.ORACLE_OBJECTS,
            ExecutionVariant.ORACLE_RETRIEVAL,
            ExecutionVariant.ORACLE_ACTIONS,
        )
        if variants.get(variant) is not None
        and variants[variant].score.verdict == EvaluationVerdict.PASS
    }
    owners = {
        ExecutionVariant.ORACLE_OBJECTS: FailureOwner.OBJECTS,
        ExecutionVariant.ORACLE_RETRIEVAL: FailureOwner.RETRIEVAL,
        ExecutionVariant.ORACLE_ACTIONS: FailureOwner.SEMANTIC_ACTIONS,
    }
    if len(fixes) == 1:
        owner = owners[next(iter(fixes))]
    elif len(fixes) > 1:
        owner = FailureOwner.COMPOSITE
    elif evaluation.score.verdict == EvaluationVerdict.AMBIGUOUS:
        owner = FailureOwner.EVALUATOR
    else:
        owner = FailureOwner.RUNTIME
    return evaluation.model_copy(update={"failure_owner": owner})


def _replay_digest_equality(observations: Iterable[EvaluationObservation]) -> bool:
    by_case: dict[tuple[str, str, ExecutionVariant], dict[RobustnessVariant, str]] = defaultdict(
        dict
    )
    for item in observations:
        variants = by_case[(item.biography_id, item.signal_id, item.execution_variant)]
        if item.canonical_effect_digest is not None:
            variants[item.robustness_variant] = item.canonical_effect_digest
    for variants in by_case.values():
        canonical = variants.get(RobustnessVariant.CANONICAL)
        repeated = variants.get(RobustnessVariant.REPEAT_RUN)
        if canonical is None or repeated is None or canonical != repeated:
            return False
    return bool(by_case)
