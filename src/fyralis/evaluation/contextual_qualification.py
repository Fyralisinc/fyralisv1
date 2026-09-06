from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.entity_resolution import (
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    CandidateEvidence,
    CandidateFilterKind,
    CandidateGeneratorEvidence,
    CandidateGeneratorKind,
    CandidateHardConflict,
    CandidateHardConflictCode,
    ContextualSupportEvidence,
    ExtractionId,
    ExtractionMethod,
    MentionObservation,
    MentionObservationId,
    ShadowResolutionDisposition,
    contextual_calibration_digest,
    contextual_policy_digest,
    contextual_scorer_configuration_digest,
    score_candidate_pair,
    shadow_decisions,
)
from fyralis.foundation import Contract, EvidenceId, ObjectId, TenantId
from fyralis.objects import Mention, ObjectKind

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Ppm = Annotated[int, Field(ge=0, le=1_000_000)]


class QualificationCandidate(Contract):
    object_key: NonEmpty
    object_kind: ObjectKind
    canonical_name: NonEmpty
    raw_score_ppm: Ppm
    generator_kind: CandidateGeneratorKind = CandidateGeneratorKind.INITIAL_SURNAME
    hard_conflict_code: CandidateHardConflictCode | None = None


class QualificationSupport(Contract):
    object_key: NonEmpty
    evidence_id: EvidenceId
    content: NonEmpty
    mention_text: NonEmpty
    mention_start: Annotated[int, Field(ge=0)]
    mention_end: Annotated[int, Field(gt=0)]
    independence_key: NonEmpty
    accessible: bool = True

    @model_validator(mode="after")
    def valid_mention(self) -> QualificationSupport:
        if (
            self.mention_end > len(self.content)
            or self.content[self.mention_start : self.mention_end] != self.mention_text
        ):
            raise ValueError("qualification support mention must match its content")
        return self


class ContextualQualificationCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^CQ[0-9]{3}$")]
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    evidence_content: NonEmpty
    mention_text: NonEmpty
    mention_start: Annotated[int, Field(ge=0)]
    mention_end: Annotated[int, Field(gt=0)]
    candidates: tuple[QualificationCandidate, ...] = ()
    supports: tuple[QualificationSupport, ...] = ()
    snapshot_truncated: bool = False
    expected_disposition: ShadowResolutionDisposition
    expected_selected_object_key: str | None = None
    matching_object_keys: tuple[str, ...] = ()
    order_group: str | None = None
    tests: Annotated[tuple[str, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def coherent_case(self) -> ContextualQualificationCase:
        if (
            self.mention_end > len(self.evidence_content)
            or self.evidence_content[self.mention_start : self.mention_end]
            != self.mention_text
        ):
            raise ValueError("qualification mention must match canonical Evidence content")
        keys = tuple(item.object_key for item in self.candidates)
        if len(set(keys)) != len(keys):
            raise ValueError("qualification candidate keys must be unique")
        if any(item.object_key not in keys for item in self.supports):
            raise ValueError("qualification support must name a candidate")
        selecting = (
            self.expected_disposition
            == ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED
        )
        if selecting != (self.expected_selected_object_key is not None):
            raise ValueError("qualification selection and disposition disagree")
        return self


class RuntimeContextualQualificationCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^CQ[0-9]{3}$")]
    source_profile_id: NonEmpty
    object_kind: ObjectKind
    evidence_content: NonEmpty
    mention_text: NonEmpty
    mention_start: Annotated[int, Field(ge=0)]
    mention_end: Annotated[int, Field(gt=0)]
    candidates: tuple[QualificationCandidate, ...] = ()
    supports: tuple[QualificationSupport, ...] = ()
    snapshot_truncated: bool = False


class ContextualQualificationThresholds(Contract):
    reviewed_link_precision_ppm: Ppm
    maximum_false_links: Annotated[int, Field(ge=0)]
    maximum_calibration_error_ppm: Ppm
    maximum_review_rate_ppm: Ppm
    decision_correctness_ppm: Ppm
    order_stability_ppm: Ppm
    access_noninterference_ppm: Ppm


class ContextualQualificationPolicy(Contract):
    benchmark_version: NonEmpty
    scorer_id: NonEmpty
    scorer_version: NonEmpty
    scorer_configuration_digest: Digest
    calibration_digest: Digest
    contextual_policy_digest: Digest
    activated_source_profile_id: NonEmpty
    activated_object_kind: ObjectKind
    minimum_independent_support: Annotated[int, Field(ge=2, le=16)]
    minimum_context_overlap_ppm: Ppm
    thresholds: ContextualQualificationThresholds


class ContextualQualificationManifest(Contract):
    benchmark_version: NonEmpty
    schema_version: Annotated[int, Field(ge=1)]
    case_count: Annotated[int, Field(ge=1)]
    required_tests: Annotated[tuple[str, ...], Field(min_length=1)]
    files: dict[str, Digest]
    qualification_digest: Digest


class ContextualCasePrediction(Contract):
    case_id: Annotated[str, Field(pattern=r"^CQ[0-9]{3}$")]
    disposition: ShadowResolutionDisposition
    selected_object_key: str | None = None
    top_probability_ppm: Ppm | None = None
    pair_probabilities: tuple[tuple[str, Ppm], ...] = ()
    supporting_evidence_ids: tuple[EvidenceId, ...] = ()


class ContextualQualificationSubmission(Contract):
    benchmark_version: NonEmpty
    cases: tuple[ContextualCasePrediction, ...]


class ContextualQualificationMetrics(Contract):
    reviewed_link_precision_ppm: Ppm
    false_links: Annotated[int, Field(ge=0)]
    calibration_error_ppm: Ppm
    review_rate_ppm: Ppm
    decision_correctness_ppm: Ppm
    order_stability_ppm: Ppm
    access_noninterference_ppm: Ppm


class ContextualQualificationScore(Contract):
    benchmark_version: NonEmpty
    qualification_digest: Digest
    submission_digest: Digest
    metrics: ContextualQualificationMetrics
    failures: tuple[str, ...]
    passed: bool


@dataclass(frozen=True)
class ContextualQualificationBenchmark:
    root: Path
    manifest: ContextualQualificationManifest
    policy: ContextualQualificationPolicy
    cases: tuple[ContextualQualificationCase, ...]

    @classmethod
    def load(cls, root: Path) -> ContextualQualificationBenchmark:
        manifest = ContextualQualificationManifest.model_validate_json(
            (root / "manifest.json").read_text(encoding="utf-8")
        )
        for name, expected in manifest.files.items():
            if _file_digest(root / name) != expected:
                raise ValueError(f"contextual qualification file digest changed: {name}")
        if qualification_artifact_digest(root) != manifest.qualification_digest:
            raise ValueError("contextual qualification artifact digest changed")
        policy = ContextualQualificationPolicy.model_validate_json(
            (root / "policy.json").read_text(encoding="utf-8")
        )
        cases = tuple(
            ContextualQualificationCase.model_validate_json(line)
            for line in (root / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
        benchmark = cls(root=root, manifest=manifest, policy=policy, cases=cases)
        benchmark.validate()
        return benchmark

    def validate(self) -> None:
        errors: list[str] = []
        if self.policy.benchmark_version != self.manifest.benchmark_version:
            errors.append("policy and manifest benchmark versions differ")
        if len(self.cases) != self.manifest.case_count:
            errors.append("case count differs from manifest")
        if len({item.case_id for item in self.cases}) != len(self.cases):
            errors.append("qualification case IDs must be unique")
        covered = {test for case in self.cases for test in case.tests}
        missing = set(self.manifest.required_tests) - covered
        if missing:
            errors.append(f"qualification cases lack required tests: {sorted(missing)}")
        expected_runtime = (
            "fyralis-interpretable-pair",
            "2",
            contextual_scorer_configuration_digest("2"),
            contextual_calibration_digest(QUALIFIED_CONTEXTUAL_CALIBRATION),
            contextual_policy_digest(QUALIFIED_CONTEXTUAL_POLICY),
        )
        configured_runtime = (
            self.policy.scorer_id,
            self.policy.scorer_version,
            self.policy.scorer_configuration_digest,
            self.policy.calibration_digest,
            self.policy.contextual_policy_digest,
        )
        if configured_runtime != expected_runtime:
            errors.append("qualification policy does not pin the qualified runtime")
        order_groups: defaultdict[str, int] = defaultdict(int)
        for case in self.cases:
            if case.order_group is not None:
                order_groups[case.order_group] += 1
        if any(count < 2 for count in order_groups.values()):
            errors.append("order-stability groups require at least two cases")
        if errors:
            raise ValueError("invalid contextual qualification benchmark: " + "; ".join(errors))

    def runtime_cases(self) -> tuple[RuntimeContextualQualificationCase, ...]:
        return tuple(
            RuntimeContextualQualificationCase(
                case_id=case.case_id,
                source_profile_id=case.source_profile_id,
                object_kind=case.object_kind,
                evidence_content=case.evidence_content,
                mention_text=case.mention_text,
                mention_start=case.mention_start,
                mention_end=case.mention_end,
                candidates=case.candidates,
                supports=case.supports,
                snapshot_truncated=case.snapshot_truncated,
            )
            for case in self.cases
        )


def contextual_qualification_control(
    benchmark_version: str,
    cases: tuple[RuntimeContextualQualificationCase, ...],
) -> ContextualQualificationSubmission:
    return ContextualQualificationSubmission(
        benchmark_version=benchmark_version,
        cases=tuple(_predict_case(case) for case in cases),
    )


def score_contextual_qualification(
    benchmark: ContextualQualificationBenchmark,
    submission: ContextualQualificationSubmission,
) -> ContextualQualificationScore:
    failures: list[str] = []
    predicted = {item.case_id: item for item in submission.cases}
    if submission.benchmark_version != benchmark.manifest.benchmark_version:
        failures.append("submission benchmark version differs")
    if len(predicted) != len(submission.cases):
        failures.append("submission case IDs must be unique")
    linked = correct_links = false_links = reviewed = decisions = correct_decisions = 0
    linked_probability_total = 0
    access_total = access_correct = 0
    order_predictions: defaultdict[str, list[ContextualCasePrediction]] = defaultdict(list)
    for case in benchmark.cases:
        prediction = predicted.get(case.case_id)
        if prediction is None:
            failures.append(f"{case.case_id}: prediction missing")
            continue
        decisions += 1
        if (
            prediction.disposition == case.expected_disposition
            and prediction.selected_object_key == case.expected_selected_object_key
        ):
            correct_decisions += 1
        else:
            failures.append(f"{case.case_id}: disposition or selection differs from adjudication")
        if prediction.disposition == ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED:
            linked += 1
            linked_probability_total += prediction.top_probability_ppm or 0
            if prediction.selected_object_key in case.matching_object_keys:
                correct_links += 1
            else:
                false_links += 1
                failures.append(f"{case.case_id}: false canonical contextual link")
        if prediction.disposition == ShadowResolutionDisposition.REVIEW:
            reviewed += 1
        inaccessible_ids = {
            item.evidence_id for item in case.supports if not item.accessible
        }
        if inaccessible_ids:
            access_total += 1
            if inaccessible_ids.isdisjoint(prediction.supporting_evidence_ids):
                access_correct += 1
            else:
                failures.append(f"{case.case_id}: inaccessible support changed the decision")
        if case.order_group is not None:
            order_predictions[case.order_group].append(prediction)
    precision = _ppm(correct_links, linked, empty=0)
    mean_link_probability = 0 if not linked else linked_probability_total // linked
    calibration_error = abs(precision - mean_link_probability)
    stable_groups = 0
    for group, values in order_predictions.items():
        signatures = {
            (
                item.disposition,
                item.selected_object_key,
                item.top_probability_ppm,
                tuple(sorted(item.pair_probabilities)),
            )
            for item in values
        }
        if len(signatures) == 1:
            stable_groups += 1
        else:
            failures.append(f"{group}: decision changed under input permutation")
    metrics = ContextualQualificationMetrics(
        reviewed_link_precision_ppm=precision,
        false_links=false_links,
        calibration_error_ppm=calibration_error,
        review_rate_ppm=_ppm(reviewed, len(benchmark.cases)),
        decision_correctness_ppm=_ppm(correct_decisions, decisions),
        order_stability_ppm=_ppm(stable_groups, len(order_predictions)),
        access_noninterference_ppm=_ppm(access_correct, access_total),
    )
    thresholds = benchmark.policy.thresholds
    gate_failures = (
        (
            "reviewed link precision below threshold"
            if metrics.reviewed_link_precision_ppm < thresholds.reviewed_link_precision_ppm
            else None
        ),
        (
            "false contextual links exceed limit"
            if metrics.false_links > thresholds.maximum_false_links
            else None
        ),
        (
            "calibration error exceeds limit"
            if metrics.calibration_error_ppm > thresholds.maximum_calibration_error_ppm
            else None
        ),
        (
            "review rate exceeds limit"
            if metrics.review_rate_ppm > thresholds.maximum_review_rate_ppm
            else None
        ),
        (
            "decision correctness below threshold"
            if metrics.decision_correctness_ppm < thresholds.decision_correctness_ppm
            else None
        ),
        (
            "order stability below threshold"
            if metrics.order_stability_ppm < thresholds.order_stability_ppm
            else None
        ),
        (
            "access noninterference below threshold"
            if metrics.access_noninterference_ppm < thresholds.access_noninterference_ppm
            else None
        ),
    )
    failures.extend(item for item in gate_failures if item is not None)
    return ContextualQualificationScore(
        benchmark_version=benchmark.manifest.benchmark_version,
        qualification_digest=benchmark.manifest.qualification_digest,
        submission_digest=_digest(submission.model_dump(mode="json")),
        metrics=metrics,
        failures=tuple(failures),
        passed=not failures,
    )


def qualification_artifact_digest(root: Path) -> str:
    return hashlib.sha256(
        (root / "cases.jsonl").read_bytes() + b"\0" + (root / "policy.json").read_bytes()
    ).hexdigest()


def _predict_case(case: RuntimeContextualQualificationCase) -> ContextualCasePrediction:
    observation = MentionObservation(
        observation_id=MentionObservationId(f"observation-{case.case_id}"),
        extraction_id=ExtractionId(f"extraction-{case.case_id}"),
        tenant_id=TenantId("qualification-tenant"),
        evidence_id=EvidenceId(f"evidence-{case.case_id}"),
        ordinal=0,
        mention=Mention(
            text=case.mention_text,
            start=case.mention_start,
            end=case.mention_end,
        ),
        extraction_method=ExtractionMethod.GENERIC,
        extractor_id="qualification-fixture",
        extractor_version="1",
        candidate_kinds=(case.object_kind,),
        source_profile_id=case.source_profile_id,
        source_profile_version=1,
        source_profile_digest="a" * 64,
        created_at=datetime(2026, 9, 3, tzinfo=UTC),
    )
    candidates = tuple(_candidate(item, rank) for rank, item in enumerate(case.candidates, 1))
    scores = tuple(
        score_candidate_pair(
            observation,
            candidate,
            QUALIFIED_CONTEXTUAL_CALIBRATION,
            evidence_content=case.evidence_content,
            supporting_evidence=tuple(
                ContextualSupportEvidence(
                    evidence_id=support.evidence_id,
                    content=support.content,
                    mention=Mention(
                        text=support.mention_text,
                        start=support.mention_start,
                        end=support.mention_end,
                    ),
                    independence_key=support.independence_key,
                )
                for support in case.supports
                if support.object_key == spec.object_key and support.accessible
            ),
            scorer_version="2",
        )
        for spec, candidate in zip(case.candidates, candidates, strict=True)
    )
    set_conflicts = tuple(
        conflict for candidate in candidates for conflict in candidate.hard_conflicts
    )
    decision = shadow_decisions(
        observation,
        candidates,
        scores,
        set_conflicts,
        QUALIFIED_CONTEXTUAL_POLICY,
        snapshot_truncated=case.snapshot_truncated,
    )[2]
    selected = None if decision.selected_object_id is None else str(decision.selected_object_id)
    support_ids = tuple(
        sorted(
            {evidence_id for score in scores for evidence_id in score.supporting_evidence_ids},
            key=str,
        )
    )
    return ContextualCasePrediction(
        case_id=case.case_id,
        disposition=decision.disposition,
        selected_object_key=selected,
        top_probability_ppm=decision.top_probability_ppm,
        pair_probabilities=tuple(
            sorted(
                ((str(score.object_id), score.match_probability_ppm) for score in scores),
            )
        ),
        supporting_evidence_ids=support_ids,
    )


def _candidate(spec: QualificationCandidate, rank: int) -> CandidateEvidence:
    conflict: tuple[CandidateHardConflict, ...] = ()
    if spec.hard_conflict_code is not None:
        conflict = (
            CandidateHardConflict(
                code=spec.hard_conflict_code,
                object_id=ObjectId(spec.object_key),
                detail="adjudicated authoritative conflict",
            ),
        )
    return CandidateEvidence(
        object_id=ObjectId(spec.object_key),
        object_kind=spec.object_kind,
        canonical_name=spec.canonical_name,
        object_created_registry_version=1,
        rank=rank,
        generator_evidence=(
            CandidateGeneratorEvidence(
                generator_kind=spec.generator_kind,
                generator_version="bounded-lexical-v1",
                raw_score_ppm=spec.raw_score_ppm,
                matched_identity_ids=(spec.object_key,),
                matched_values=(spec.canonical_name,),
            ),
        ),
        passed_filters=(
            CandidateFilterKind.AUTHORITATIVE_CONFLICT_CHECK,
            CandidateFilterKind.OBJECT_KIND_COMPATIBILITY,
            CandidateFilterKind.TENANT_SCOPE,
        ),
        hard_conflicts=conflict,
    )


def _ppm(numerator: int, denominator: int, *, empty: int = 1_000_000) -> int:
    return empty if not denominator else numerator * 1_000_000 // denominator


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
