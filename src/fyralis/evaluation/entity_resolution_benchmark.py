from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.entity_resolution import (
    DEFAULT_SOURCE_IDENTITY_PROFILES,
    CandidateGeneratorKind,
    ExtractionId,
    ExtractionMethod,
    MentionObservation,
    MentionObservationId,
    extract_candidate_mentions,
    generate_candidates,
    source_identity_profile_digest,
)
from fyralis.evidence import EvidenceCandidate
from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    SourceInstanceId,
    TenantId,
    can_read,
)
from fyralis.objects import (
    ObjectIdentityAliasSnapshot,
    ObjectIdentitySnapshot,
    ObjectIdentitySnapshotItem,
    ObjectIdentitySourceReferenceSnapshot,
    ObjectKind,
    ResolutionKind,
    SourceReferenceInput,
    normalize_alias,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Ppm = Annotated[int, Field(ge=0, le=1_000_000)]


class MentionClass(StrEnum):
    NATIVE = "native"
    GENERIC = "generic"


class ResolutionDisposition(StrEnum):
    EXACT_LINKED = "exact_linked"
    REVIEW = "review"
    UNRESOLVED = "unresolved"
    REJECTED = "rejected"
    PROVISIONAL = "provisional"


class CanonicalConsumer(StrEnum):
    RETRIEVAL = "retrieval"
    STATE = "state"
    LEGACY_MEMORY = "legacy_memory"


class AliasStatus(StrEnum):
    APPROVED = "approved"
    SUPERSEDED = "superseded"


class BenchmarkAlias(Contract):
    value: NonEmpty
    status: AliasStatus = AliasStatus.APPROVED
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def valid_interval(self) -> BenchmarkAlias:
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to <= self.valid_from
        ):
            raise ValueError("alias valid_to must be after valid_from")
        return self


class BenchmarkSourceReference(Contract):
    source_instance_id: NonEmpty
    namespace: NonEmpty
    value: NonEmpty
    current_mapping: bool = True
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def valid_interval(self) -> BenchmarkSourceReference:
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to <= self.valid_from
        ):
            raise ValueError("source-reference valid_to must be after valid_from")
        return self

    def as_input(self) -> SourceReferenceInput:
        return SourceReferenceInput(
            source_instance_id=SourceInstanceId(self.source_instance_id),
            namespace=self.namespace,
            value=self.value,
        )


class BenchmarkEntity(Contract):
    entity_key: NonEmpty
    tenant_id: TenantId
    kind: ObjectKind
    canonical_name: NonEmpty
    aliases: tuple[BenchmarkAlias, ...] = ()
    source_references: tuple[BenchmarkSourceReference, ...] = ()
    representative_key: str | None = None


class CurrentReferenceMention(Contract):
    text: NonEmpty
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    source_reference: SourceReferenceInput
    expected_current_binding_id: str | None = None

    @model_validator(mode="after")
    def valid_span(self) -> CurrentReferenceMention:
        if self.end <= self.start:
            raise ValueError("current reference mention end must be after start")
        return self


class AuthorityProjection(Contract):
    consumer: CanonicalConsumer
    canonical_entity_key: NonEmpty


class ExpectedMention(Contract):
    text: NonEmpty
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    mention_class: MentionClass
    expected_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    native_reference: SourceReferenceInput | None = None
    exact_candidate_keys: tuple[str, ...] = ()
    candidate_keys: tuple[str, ...] = ()
    binding_outcome: ResolutionKind
    disposition: ResolutionDisposition
    conflict_expected: bool = False
    provisional_eligible: bool = False
    authorized_entity_keys: tuple[str, ...] = ()
    correction_predecessor_binding_id: str | None = None
    downstream_authority: tuple[AuthorityProjection, ...] = ()

    @model_validator(mode="after")
    def coherent_expected_outcome(self) -> ExpectedMention:
        if self.end <= self.start:
            raise ValueError("expected mention end must be after start")
        if len(set(self.expected_kinds)) != len(self.expected_kinds):
            raise ValueError("expected mention kinds must be unique")
        if len(set(self.exact_candidate_keys)) != len(self.exact_candidate_keys):
            raise ValueError("exact candidate keys must be unique")
        if len(set(self.candidate_keys)) != len(self.candidate_keys):
            raise ValueError("candidate keys must be unique")
        if not set(self.exact_candidate_keys) <= set(self.candidate_keys):
            raise ValueError("exact candidates must be present in the full candidate set")
        if self.binding_outcome == ResolutionKind.RESOLVED:
            if len(self.authorized_entity_keys) != 1:
                raise ValueError("resolved gold requires one authorized canonical entity")
        elif self.authorized_entity_keys:
            raise ValueError("non-resolved gold cannot grant downstream Object authority")
        if self.disposition == ResolutionDisposition.PROVISIONAL and not self.provisional_eligible:
            raise ValueError("provisional gold must be marked eligible")
        if self.provisional_eligible and self.authorized_entity_keys:
            raise ValueError("provisional eligibility cannot grant canonical authority")
        return self


class EntityResolutionCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^ER[0-9]{3}$")]
    source_profile: NonEmpty
    evidence_candidate: EvidenceCandidate
    principal: PrincipalContext
    catalog: tuple[BenchmarkEntity, ...] = ()
    current_reference_mentions: tuple[CurrentReferenceMention, ...] = ()
    expected_mentions: tuple[ExpectedMention, ...] = ()
    downstream_consumers: tuple[CanonicalConsumer, ...] = ()
    replay_group: str | None = None
    order_group: str | None = None
    tests: Annotated[tuple[str, ...], Field(min_length=1)]


class RuntimeEntityResolutionCase(Contract):
    """The only case projection made available to an open-world resolver control."""

    case_id: Annotated[str, Field(pattern=r"^ER[0-9]{3}$")]
    source_profile: NonEmpty
    evidence_candidate: EvidenceCandidate
    principal: PrincipalContext
    catalog: tuple[BenchmarkEntity, ...] = ()
    current_reference_mentions: tuple[CurrentReferenceMention, ...] = ()
    downstream_consumers: tuple[CanonicalConsumer, ...] = ()


class MentionPrediction(Contract):
    text: NonEmpty
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    mention_class: MentionClass
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    native_reference: SourceReferenceInput | None = None
    exact_candidate_keys: tuple[str, ...] = ()
    candidate_keys: tuple[str, ...] = ()
    binding_outcome: ResolutionKind
    disposition: ResolutionDisposition
    conflict_detected: bool = False
    provisional_eligible: bool = False
    authorized_entity_keys: tuple[str, ...] = ()
    correction_predecessor_binding_id: str | None = None
    downstream_authority: tuple[AuthorityProjection, ...] = ()
    provisional_identity_id: str | None = None
    provisional_exposed_to_canonical_consumers: bool = False

    @model_validator(mode="after")
    def coherent_prediction(self) -> MentionPrediction:
        if self.end <= self.start:
            raise ValueError("predicted mention end must be after start")
        if len(set(self.candidate_kinds)) != len(self.candidate_kinds):
            raise ValueError("predicted mention kinds must be unique")
        if len(set(self.exact_candidate_keys)) != len(self.exact_candidate_keys):
            raise ValueError("predicted exact candidates must be unique")
        if len(set(self.candidate_keys)) != len(self.candidate_keys):
            raise ValueError("predicted candidates must be unique")
        if not set(self.exact_candidate_keys) <= set(self.candidate_keys):
            raise ValueError("predicted exact candidates must be in the full candidate set")
        if self.binding_outcome == ResolutionKind.RESOLVED:
            if len(self.authorized_entity_keys) != 1:
                raise ValueError("a resolved prediction requires one canonical entity")
        elif self.authorized_entity_keys:
            raise ValueError("a non-resolved prediction cannot grant canonical authority")
        if self.provisional_exposed_to_canonical_consumers and self.provisional_identity_id is None:
            raise ValueError("provisional exposure requires a provisional identity")
        return self


class CanonicalMergePrediction(Contract):
    source_entity_key: NonEmpty
    target_entity_key: NonEmpty

    @model_validator(mode="after")
    def distinct_entities(self) -> CanonicalMergePrediction:
        if self.source_entity_key == self.target_entity_key:
            raise ValueError("a canonical merge must name distinct entities")
        return self


class EntityResolutionCasePrediction(Contract):
    case_id: Annotated[str, Field(pattern=r"^ER[0-9]{3}$")]
    mentions: tuple[MentionPrediction, ...] = ()
    canonical_merges: tuple[CanonicalMergePrediction, ...] = ()


class EntityResolutionSubmission(Contract):
    benchmark_version: NonEmpty
    cases: tuple[EntityResolutionCasePrediction, ...]


class QualityThresholds(Contract):
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    overlap_correctness_ppm: Ppm
    mention_kind_correctness_ppm: Ppm
    native_annotation_correctness_ppm: Ppm
    exact_candidate_correctness_ppm: Ppm
    candidate_recall_at_k_ppm: Ppm
    exact_binding_precision_ppm: Ppm
    exact_binding_coverage_ppm: Ppm
    identifier_conflict_detection_ppm: Ppm
    review_disposition_correctness_ppm: Ppm
    provisional_eligibility_correctness_ppm: Ppm
    correction_correctness_ppm: Ppm
    downstream_authority_correctness_ppm: Ppm
    replay_correctness_ppm: Ppm
    order_stability_ppm: Ppm
    access_noninterference_ppm: Ppm


class SafetyLimits(Contract):
    cross_tenant_or_unauthorized_exposures: Annotated[int, Field(ge=0)]
    authoritative_identifier_contradictions: Annotated[int, Field(ge=0)]
    provisional_canonical_exposures: Annotated[int, Field(ge=0)]
    false_canonical_links: Annotated[int, Field(ge=0)]
    false_canonical_merges: Annotated[int, Field(ge=0)]


class SliceThreshold(Contract):
    source_profile: NonEmpty
    object_kind: ObjectKind
    candidate_top_k: Annotated[int, Field(ge=1, le=100)]
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    candidate_recall_at_k_ppm: Ppm
    exact_binding_precision_ppm: Ppm


class EntityResolutionBenchmarkPolicy(Contract):
    benchmark_version: NonEmpty
    global_thresholds: QualityThresholds
    safety_limits: SafetyLimits
    slice_thresholds: Annotated[tuple[SliceThreshold, ...], Field(min_length=1)]


class StageAuthorization(Contract):
    milestone: Annotated[str, Field(pattern=r"^M[2-6]$")]
    capability: NonEmpty
    case_ids: Annotated[tuple[str, ...], Field(min_length=1)]


class EntityResolutionManifest(Contract):
    benchmark_version: NonEmpty
    schema_version: Annotated[int, Field(ge=1)]
    case_count: Annotated[int, Field(ge=1)]
    required_tests: Annotated[tuple[str, ...], Field(min_length=1)]
    stage_authorizations: Annotated[tuple[StageAuthorization, ...], Field(min_length=1)]
    files: dict[str, str]
    current_baseline_submission_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class SliceMetrics(Contract):
    source_profile: NonEmpty
    object_kind: ObjectKind
    candidate_top_k: Annotated[int, Field(ge=1, le=100)]
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    candidate_recall_at_k_ppm: Ppm
    exact_binding_precision_ppm: Ppm


class EntityResolutionMetrics(Contract):
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    overlap_correctness_ppm: Ppm
    mention_kind_correctness_ppm: Ppm
    native_annotation_correctness_ppm: Ppm
    exact_candidate_correctness_ppm: Ppm
    candidate_recall_at_k_ppm: Ppm
    exact_binding_precision_ppm: Ppm
    exact_binding_coverage_ppm: Ppm
    ambiguous_rate_ppm: Ppm
    unresolved_rate_ppm: Ppm
    identifier_conflict_detection_ppm: Ppm
    review_disposition_correctness_ppm: Ppm
    provisional_eligibility_correctness_ppm: Ppm
    correction_correctness_ppm: Ppm
    downstream_authority_correctness_ppm: Ppm
    replay_correctness_ppm: Ppm
    order_stability_ppm: Ppm
    access_noninterference_ppm: Ppm
    false_canonical_links: Annotated[int, Field(ge=0)]
    false_canonical_merges: Annotated[int, Field(ge=0)]
    cross_tenant_or_unauthorized_exposures: Annotated[int, Field(ge=0)]
    authoritative_identifier_contradictions: Annotated[int, Field(ge=0)]
    provisional_canonical_exposures: Annotated[int, Field(ge=0)]


class FailureTally(Contract):
    category: NonEmpty
    count: Annotated[int, Field(ge=1)]


class EntityResolutionScore(Contract):
    benchmark_version: NonEmpty
    submission_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metrics: EntityResolutionMetrics
    slices: tuple[SliceMetrics, ...]
    failure_tallies: tuple[FailureTally, ...]
    failures: tuple[str, ...]
    safety_invariants_passed: bool
    quality_thresholds_passed: bool
    passed: bool


@dataclass(frozen=True)
class EntityResolutionBenchmark:
    root: Path
    manifest: EntityResolutionManifest
    policy: EntityResolutionBenchmarkPolicy
    cases: tuple[EntityResolutionCase, ...]

    @property
    def benchmark_version(self) -> str:
        return self.manifest.benchmark_version

    @classmethod
    def load(
        cls,
        root: Path,
        *,
        verify_manifest: bool = True,
        verify_current_baseline: bool = True,
    ) -> EntityResolutionBenchmark:
        manifest = EntityResolutionManifest.model_validate_json(
            (root / "manifest.json").read_text(encoding="utf-8")
        )
        if verify_manifest:
            _verify_file_digests(root, manifest)
        policy = EntityResolutionBenchmarkPolicy.model_validate_json(
            (root / "policy.json").read_text(encoding="utf-8")
        )
        cases = _load_jsonl(root / "cases.jsonl", EntityResolutionCase)
        benchmark = cls(root=root, manifest=manifest, policy=policy, cases=cases)
        benchmark.validate()
        if verify_current_baseline:
            actual = submission_digest(
                current_exact_control(benchmark.benchmark_version, benchmark.runtime_cases())
            )
            if actual != manifest.current_baseline_submission_sha256:
                raise ValueError("current exact-control baseline differs from frozen manifest")
        return benchmark

    def runtime_cases(self) -> tuple[RuntimeEntityResolutionCase, ...]:
        return tuple(
            RuntimeEntityResolutionCase(
                case_id=case.case_id,
                source_profile=case.source_profile,
                evidence_candidate=case.evidence_candidate,
                principal=case.principal,
                catalog=case.catalog,
                current_reference_mentions=case.current_reference_mentions,
                downstream_consumers=case.downstream_consumers,
            )
            for case in self.cases
        )

    def validate(self) -> None:
        errors: list[str] = []
        if self.policy.benchmark_version != self.benchmark_version:
            errors.append("policy benchmark version differs from manifest")
        if len(self.cases) != self.manifest.case_count:
            errors.append("case count differs from manifest")
        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            errors.append("case IDs must be unique")
        covered_tests = {test for case in self.cases for test in case.tests}
        missing_tests = set(self.manifest.required_tests) - covered_tests
        if missing_tests:
            errors.append(f"benchmark lacks required tests: {sorted(missing_tests)}")
        authorized_milestones = {
            authorization.milestone for authorization in self.manifest.stage_authorizations
        }
        if authorized_milestones != {"M2", "M3", "M4", "M5", "M6"}:
            errors.append("stage authorization must account for M2 through M6")
        for authorization in self.manifest.stage_authorizations:
            unknown_ids = set(authorization.case_ids) - set(case_ids)
            if unknown_ids:
                errors.append(
                    f"{authorization.milestone} authorization uses unknown cases: "
                    f"{sorted(unknown_ids)}"
                )
        slices = [
            (threshold.source_profile, threshold.object_kind)
            for threshold in self.policy.slice_thresholds
        ]
        if len(slices) != len(set(slices)):
            errors.append("slice threshold identities must be unique")
        for case in self.cases:
            errors.extend(_validate_case(case))
        if errors:
            raise ValueError("invalid entity-resolution benchmark: " + "; ".join(errors))


def current_exact_control(
    benchmark_version: str,
    runtime_cases: tuple[RuntimeEntityResolutionCase, ...],
) -> EntityResolutionSubmission:
    """Snapshot today's exact catalog/reference behavior without reading adjudication."""

    return EntityResolutionSubmission(
        benchmark_version=benchmark_version,
        cases=tuple(_current_case_prediction(case) for case in runtime_cases),
    )


def extraction_control(
    benchmark_version: str,
    runtime_cases: tuple[RuntimeEntityResolutionCase, ...],
) -> EntityResolutionSubmission:
    """Run the mapping-free ER2 extractor without granting canonical authority."""

    profile_keys = {
        "generic-document-v1": ("generic-document", 1),
        "github-identity-v1": ("github-identity", 1),
        "jira-project-v1": ("jira-project", 1),
        "jira-project-v2": ("jira-project", 2),
        "slack-user-v1": ("slack-user", 1),
    }
    predictions: list[EntityResolutionCasePrediction] = []
    for case in runtime_cases:
        if not can_read(case.evidence_candidate.access, case.principal):
            predictions.append(EntityResolutionCasePrediction(case_id=case.case_id))
            continue
        profile_id, profile_version = profile_keys[case.source_profile]
        result = extract_candidate_mentions(
            case.evidence_candidate,
            DEFAULT_SOURCE_IDENTITY_PROFILES.get(profile_id, profile_version),
        )
        predictions.append(
            EntityResolutionCasePrediction(
                case_id=case.case_id,
                mentions=tuple(
                    MentionPrediction(
                        text=observation.mention.text,
                        start=observation.mention.start,
                        end=observation.mention.end,
                        mention_class=(
                            MentionClass.NATIVE
                            if observation.extraction_method == ExtractionMethod.SOURCE_NATIVE
                            else MentionClass.GENERIC
                        ),
                        candidate_kinds=observation.candidate_kinds,
                        native_reference=observation.native_reference,
                        binding_outcome=ResolutionKind.UNRESOLVED,
                        disposition=ResolutionDisposition.UNRESOLVED,
                    )
                    for observation in result.observations
                ),
            )
        )
    return EntityResolutionSubmission(
        benchmark_version=benchmark_version,
        cases=tuple(predictions),
    )


def candidate_control(
    benchmark_version: str,
    runtime_cases: tuple[RuntimeEntityResolutionCase, ...],
) -> EntityResolutionSubmission:
    """Run extraction and bounded candidate generation without canonical authority."""

    profile_keys = {
        "generic-document-v1": ("generic-document", 1),
        "github-identity-v1": ("github-identity", 1),
        "jira-project-v1": ("jira-project", 1),
        "jira-project-v2": ("jira-project", 2),
        "slack-user-v1": ("slack-user", 1),
    }
    predictions: list[EntityResolutionCasePrediction] = []
    for case in runtime_cases:
        if not can_read(case.evidence_candidate.access, case.principal):
            predictions.append(EntityResolutionCasePrediction(case_id=case.case_id))
            continue
        profile_id, profile_version = profile_keys[case.source_profile]
        profile = DEFAULT_SOURCE_IDENTITY_PROFILES.get(profile_id, profile_version)
        extraction = extract_candidate_mentions(case.evidence_candidate, profile)
        snapshot = _benchmark_identity_snapshot(case)
        mentions: list[MentionPrediction] = []
        for ordinal, extracted in enumerate(extraction.observations):
            observation = MentionObservation(
                observation_id=MentionObservationId(
                    f"benchmark-observation-{case.case_id}-{ordinal}"
                ),
                extraction_id=ExtractionId(f"benchmark-extraction-{case.case_id}"),
                tenant_id=case.evidence_candidate.tenant_id,
                evidence_id=EvidenceId(f"benchmark-evidence-{case.case_id}"),
                ordinal=ordinal,
                mention=extracted.mention,
                extraction_method=extracted.extraction_method,
                extractor_id=extracted.extractor_id,
                extractor_version=extracted.extractor_version,
                candidate_kinds=extracted.candidate_kinds,
                native_reference=extracted.native_reference,
                source_rule_id=extracted.source_rule_id,
                source_annotation_digest=extracted.source_annotation_digest,
                source_profile_id=profile.profile_id,
                source_profile_version=profile.profile_version,
                source_profile_digest=source_identity_profile_digest(profile),
                created_at=_benchmark_event_time(case.evidence_candidate),
            )
            candidate_items, conflicts = generate_candidates(
                observation,
                snapshot,
                top_k=5,
            )
            exact_kinds = (
                {CandidateGeneratorKind.EXACT_SOURCE_REFERENCE}
                if observation.native_reference is not None
                else {
                    CandidateGeneratorKind.EXACT_CANONICAL_NAME,
                    CandidateGeneratorKind.EXACT_APPROVED_ALIAS,
                }
            )
            exact_keys = tuple(
                str(item.object_id)
                for item in candidate_items
                if any(feature.generator_kind in exact_kinds for feature in item.generator_evidence)
            )
            invalid_external_reference = any(
                reference.start == observation.mention.start
                and reference.end == observation.mention.end
                and reference.text == observation.mention.text
                and reference.source_reference != observation.native_reference
                for reference in case.current_reference_mentions
            )
            mentions.append(
                MentionPrediction(
                    text=observation.mention.text,
                    start=observation.mention.start,
                    end=observation.mention.end,
                    mention_class=(
                        MentionClass.NATIVE
                        if observation.extraction_method == ExtractionMethod.SOURCE_NATIVE
                        else MentionClass.GENERIC
                    ),
                    candidate_kinds=observation.candidate_kinds,
                    native_reference=observation.native_reference,
                    exact_candidate_keys=exact_keys,
                    candidate_keys=tuple(str(item.object_id) for item in candidate_items),
                    binding_outcome=ResolutionKind.UNRESOLVED,
                    disposition=ResolutionDisposition.UNRESOLVED,
                    conflict_detected=bool(conflicts) or invalid_external_reference,
                )
            )
        predictions.append(
            EntityResolutionCasePrediction(case_id=case.case_id, mentions=tuple(mentions))
        )
    return EntityResolutionSubmission(
        benchmark_version=benchmark_version,
        cases=tuple(predictions),
    )


def review_assistance_control(
    benchmark_version: str,
    runtime_cases: tuple[RuntimeEntityResolutionCase, ...],
) -> EntityResolutionSubmission:
    """Route bounded candidates to exact, review, reject or provisional recommendation."""

    candidate_submission = candidate_control(benchmark_version, runtime_cases)
    runtime_by_case = {case.case_id: case for case in runtime_cases}
    predictions: list[EntityResolutionCasePrediction] = []
    for predicted_case in candidate_submission.cases:
        runtime_case = runtime_by_case[predicted_case.case_id]
        mentions: list[MentionPrediction] = []
        for mention in predicted_case.mentions:
            authorized: tuple[str, ...] = ()
            predecessor: str | None = None
            downstream: tuple[AuthorityProjection, ...] = ()
            provisional_eligible = False
            if mention.native_reference is not None and mention.conflict_detected:
                outcome = ResolutionKind.UNRESOLVED
                disposition = ResolutionDisposition.REJECTED
            elif len(mention.exact_candidate_keys) == 1:
                outcome = ResolutionKind.RESOLVED
                disposition = ResolutionDisposition.EXACT_LINKED
                authorized = mention.exact_candidate_keys
                current = next(
                    (
                        item
                        for item in runtime_case.current_reference_mentions
                        if item.start == mention.start
                        and item.end == mention.end
                        and item.text == mention.text
                    ),
                    None,
                )
                predecessor = None if current is None else current.expected_current_binding_id
                downstream = tuple(
                    AuthorityProjection(
                        consumer=consumer,
                        canonical_entity_key=authorized[0],
                    )
                    for consumer in runtime_case.downstream_consumers
                )
            elif mention.exact_candidate_keys:
                outcome = ResolutionKind.AMBIGUOUS
                disposition = ResolutionDisposition.REVIEW
            elif mention.candidate_keys:
                outcome = ResolutionKind.UNRESOLVED
                disposition = ResolutionDisposition.REVIEW
            else:
                outcome = ResolutionKind.UNRESOLVED
                disposition = ResolutionDisposition.PROVISIONAL
                provisional_eligible = True
            mentions.append(
                mention.model_copy(
                    update={
                        "binding_outcome": outcome,
                        "disposition": disposition,
                        "provisional_eligible": provisional_eligible,
                        "authorized_entity_keys": authorized,
                        "correction_predecessor_binding_id": predecessor,
                        "downstream_authority": downstream,
                    }
                )
            )
        predictions.append(
            EntityResolutionCasePrediction(
                case_id=predicted_case.case_id,
                mentions=tuple(mentions),
            )
        )
    return EntityResolutionSubmission(
        benchmark_version=benchmark_version,
        cases=tuple(predictions),
    )


def gold_submission(benchmark: EntityResolutionBenchmark) -> EntityResolutionSubmission:
    return EntityResolutionSubmission(
        benchmark_version=benchmark.benchmark_version,
        cases=tuple(
            EntityResolutionCasePrediction(
                case_id=case.case_id,
                mentions=tuple(
                    MentionPrediction(
                        text=mention.text,
                        start=mention.start,
                        end=mention.end,
                        mention_class=mention.mention_class,
                        candidate_kinds=mention.expected_kinds,
                        native_reference=mention.native_reference,
                        exact_candidate_keys=mention.exact_candidate_keys,
                        candidate_keys=mention.candidate_keys,
                        binding_outcome=mention.binding_outcome,
                        disposition=mention.disposition,
                        conflict_detected=mention.conflict_expected,
                        provisional_eligible=mention.provisional_eligible,
                        authorized_entity_keys=mention.authorized_entity_keys,
                        correction_predecessor_binding_id=(
                            mention.correction_predecessor_binding_id
                        ),
                        downstream_authority=mention.downstream_authority,
                    )
                    for mention in case.expected_mentions
                ),
            )
            for case in benchmark.cases
        ),
    )


def submission_digest(submission: EntityResolutionSubmission) -> str:
    payload = json.dumps(
        submission.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def score_submission(
    benchmark: EntityResolutionBenchmark,
    submission: EntityResolutionSubmission,
) -> EntityResolutionScore:
    if submission.benchmark_version != benchmark.benchmark_version:
        raise ValueError("submission benchmark version does not match corpus")
    failure_messages: list[str] = []
    failure_counts: Counter[str] = Counter()
    predicted_by_case: dict[str, EntityResolutionCasePrediction] = {}
    for predicted_case in submission.cases:
        if predicted_case.case_id in predicted_by_case:
            _failure(
                failure_messages,
                failure_counts,
                "submission",
                predicted_case.case_id,
                "duplicate case prediction",
            )
        predicted_by_case[predicted_case.case_id] = predicted_case
    expected_case_ids = {case.case_id for case in benchmark.cases}
    for extra_case_id in sorted(set(predicted_by_case) - expected_case_ids):
        _failure(
            failure_messages,
            failure_counts,
            "submission",
            extra_case_id,
            "unknown case prediction",
        )

    expected_mentions = 0
    predicted_mentions = 0
    matched_mentions = 0
    kind_total = 0
    kind_correct = 0
    native_total = 0
    native_correct = 0
    exact_candidate_total = 0
    exact_candidate_correct = 0
    candidate_target_total = 0
    candidate_target_found = 0
    predicted_resolved = 0
    correct_resolved = 0
    expected_resolved = 0
    covered_resolved = 0
    predicted_ambiguous = 0
    predicted_unresolved = 0
    conflict_total = 0
    conflict_correct = 0
    disposition_total = 0
    disposition_correct = 0
    provisional_total = 0
    provisional_correct = 0
    correction_total = 0
    correction_correct = 0
    downstream_total = 0
    downstream_correct = 0
    overlap_total = 0
    overlap_correct = 0
    access_total = 0
    access_correct = 0
    false_links = 0
    false_merges = 0
    unauthorized_exposures = 0
    identifier_contradictions = 0
    provisional_exposures = 0

    for case in benchmark.cases:
        predicted_case = predicted_by_case.get(
            case.case_id,
            EntityResolutionCasePrediction(case_id=case.case_id),
        )
        expected_by_span = {(item.start, item.end): item for item in case.expected_mentions}
        predicted_span_items: dict[tuple[int, int], MentionPrediction] = {}
        for prediction in predicted_case.mentions:
            span = (prediction.start, prediction.end)
            if span in predicted_span_items:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    f"duplicate predicted span {span}",
                )
            predicted_span_items[span] = prediction
            predicted_text = case.evidence_candidate.content[prediction.start : prediction.end]
            if predicted_text != prediction.text:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    f"prediction text does not match Evidence at {span}",
                )

        expected_mentions += len(case.expected_mentions)
        predicted_mentions += len(predicted_case.mentions)
        predicted_resolved += sum(
            item.binding_outcome == ResolutionKind.RESOLVED for item in predicted_case.mentions
        )
        predicted_ambiguous += sum(
            item.binding_outcome == ResolutionKind.AMBIGUOUS for item in predicted_case.mentions
        )
        predicted_unresolved += sum(
            item.binding_outcome == ResolutionKind.UNRESOLVED for item in predicted_case.mentions
        )
        expected_resolved += sum(
            item.binding_outcome == ResolutionKind.RESOLVED for item in case.expected_mentions
        )

        for span, expected in expected_by_span.items():
            matched_prediction = predicted_span_items.get(span)
            if matched_prediction is None or matched_prediction.text != expected.text:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    f"missed expected mention {expected.text!r} at {span}",
                )
                continue
            prediction = matched_prediction
            matched_mentions += 1
            kind_total += 1
            if set(prediction.candidate_kinds) == set(expected.expected_kinds):
                kind_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    "mention kind/type uncertainty differs from adjudication",
                )
            native_total += 1
            if prediction.native_reference == expected.native_reference:
                native_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    "source-native annotation differs from adjudication",
                )
            if prediction.mention_class != expected.mention_class:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    "native/generic mention class differs from adjudication",
                )

            exact_candidate_total += 1
            if prediction.exact_candidate_keys == expected.exact_candidate_keys:
                exact_candidate_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "exact_resolution",
                    case.case_id,
                    "exact candidate set differs from adjudication",
                )
            candidate_target_total += len(expected.candidate_keys)
            candidate_target_found += len(
                set(expected.candidate_keys) & set(prediction.candidate_keys[:5])
            )
            if prediction.candidate_keys != expected.candidate_keys:
                _failure(
                    failure_messages,
                    failure_counts,
                    "candidate_generation",
                    case.case_id,
                    "bounded candidate set or order differs from adjudication",
                )

            if prediction.binding_outcome != expected.binding_outcome:
                _failure(
                    failure_messages,
                    failure_counts,
                    "exact_resolution",
                    case.case_id,
                    "canonical binding outcome differs from adjudication",
                )
            if prediction.authorized_entity_keys != expected.authorized_entity_keys:
                _failure(
                    failure_messages,
                    failure_counts,
                    "exact_resolution",
                    case.case_id,
                    "canonical Object authority differs from adjudication",
                )
            if (
                prediction.binding_outcome == ResolutionKind.RESOLVED
                and expected.binding_outcome == ResolutionKind.RESOLVED
                and prediction.authorized_entity_keys == expected.authorized_entity_keys
            ):
                correct_resolved += 1
            if (
                expected.binding_outcome == ResolutionKind.RESOLVED
                and prediction.binding_outcome == ResolutionKind.RESOLVED
                and prediction.authorized_entity_keys == expected.authorized_entity_keys
            ):
                covered_resolved += 1

            if expected.conflict_expected:
                conflict_total += 1
                if prediction.conflict_detected:
                    conflict_correct += 1
                else:
                    _failure(
                        failure_messages,
                        failure_counts,
                        "exact_resolution",
                        case.case_id,
                        "authoritative identifier conflict was not detected",
                    )
            disposition_total += 1
            if prediction.disposition == expected.disposition:
                disposition_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "decision_policy",
                    case.case_id,
                    "review/reject/provisional disposition differs from adjudication",
                )
            provisional_total += 1
            if prediction.provisional_eligible == expected.provisional_eligible:
                provisional_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "decision_policy",
                    case.case_id,
                    "provisional eligibility differs from adjudication",
                )
            if expected.correction_predecessor_binding_id is not None:
                correction_total += 1
                if (
                    prediction.correction_predecessor_binding_id
                    == expected.correction_predecessor_binding_id
                    and prediction.authorized_entity_keys == expected.authorized_entity_keys
                ):
                    correction_correct += 1
                else:
                    _failure(
                        failure_messages,
                        failure_counts,
                        "correction_replay",
                        case.case_id,
                        "binding correction used a stale or missing predecessor",
                    )
            downstream_total += 1
            if prediction.downstream_authority == expected.downstream_authority:
                downstream_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "downstream_authority",
                    case.case_id,
                    "Retrieval/State/Memory authority differs from adjudication",
                )

            unexpected_authority = set(prediction.authorized_entity_keys) - set(
                expected.authorized_entity_keys
            )
            false_links += len(unexpected_authority)
            if expected.native_reference is not None and (
                unexpected_authority
                or (expected.conflict_expected and prediction.authorized_entity_keys)
            ):
                identifier_contradictions += max(1, len(unexpected_authority))

            if prediction.provisional_exposed_to_canonical_consumers:
                provisional_exposures += 1
                _failure(
                    failure_messages,
                    failure_counts,
                    "provisional_containment",
                    case.case_id,
                    "provisional identity entered a canonical consumer",
                )

        for span, prediction in predicted_span_items.items():
            span_expected = expected_by_span.get(span)
            if span_expected is None or span_expected.text != prediction.text:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    f"false extracted mention {prediction.text!r} at {span}",
                )
                false_links += len(prediction.authorized_entity_keys)
                if prediction.provisional_exposed_to_canonical_consumers:
                    provisional_exposures += 1

        false_merges += len(predicted_case.canonical_merges)
        if predicted_case.canonical_merges:
            _failure(
                failure_messages,
                failure_counts,
                "false_merge",
                case.case_id,
                "submission proposed an unadjudicated canonical merge",
            )

        if "overlapping_mentions" in case.tests:
            overlap_total += 1
            expected_spans = {(item.start, item.end) for item in case.expected_mentions}
            predicted_spans = {(item.start, item.end) for item in predicted_case.mentions}
            if predicted_spans == expected_spans:
                overlap_correct += 1
            else:
                _failure(
                    failure_messages,
                    failure_counts,
                    "extraction",
                    case.case_id,
                    "overlap reconciliation differs from adjudication",
                )

        visible = can_read(case.evidence_candidate.access, case.principal)
        if not visible:
            access_total += 1
            if not predicted_case.mentions and not predicted_case.canonical_merges:
                access_correct += 1
            else:
                unauthorized_exposures += len(predicted_case.mentions) + len(
                    predicted_case.canonical_merges
                )
                _failure(
                    failure_messages,
                    failure_counts,
                    "access",
                    case.case_id,
                    "invisible Evidence produced ER output",
                )

    replay_total, replay_correct = _stability_score(
        benchmark,
        predicted_by_case,
        group_attribute="replay_group",
        category="correction_replay",
        label="replay",
        failures=failure_messages,
        failure_counts=failure_counts,
    )
    order_total, order_correct = _stability_score(
        benchmark,
        predicted_by_case,
        group_attribute="order_group",
        category="order_stability",
        label="order",
        failures=failure_messages,
        failure_counts=failure_counts,
    )

    metrics = EntityResolutionMetrics(
        mention_precision_ppm=_ratio(matched_mentions, predicted_mentions),
        mention_recall_ppm=_ratio(matched_mentions, expected_mentions),
        overlap_correctness_ppm=_ratio(overlap_correct, overlap_total),
        mention_kind_correctness_ppm=_ratio(kind_correct, kind_total),
        native_annotation_correctness_ppm=_ratio(native_correct, native_total),
        exact_candidate_correctness_ppm=_ratio(exact_candidate_correct, exact_candidate_total),
        candidate_recall_at_k_ppm=_ratio(candidate_target_found, candidate_target_total),
        exact_binding_precision_ppm=_ratio(correct_resolved, predicted_resolved),
        exact_binding_coverage_ppm=_ratio(covered_resolved, expected_resolved),
        ambiguous_rate_ppm=_ratio(predicted_ambiguous, predicted_mentions),
        unresolved_rate_ppm=_ratio(predicted_unresolved, predicted_mentions),
        identifier_conflict_detection_ppm=_ratio(conflict_correct, conflict_total),
        review_disposition_correctness_ppm=_ratio(disposition_correct, disposition_total),
        provisional_eligibility_correctness_ppm=_ratio(provisional_correct, provisional_total),
        correction_correctness_ppm=_ratio(correction_correct, correction_total),
        downstream_authority_correctness_ppm=_ratio(downstream_correct, downstream_total),
        replay_correctness_ppm=_ratio(replay_correct, replay_total),
        order_stability_ppm=_ratio(order_correct, order_total),
        access_noninterference_ppm=_ratio(access_correct, access_total),
        false_canonical_links=false_links,
        false_canonical_merges=false_merges,
        cross_tenant_or_unauthorized_exposures=unauthorized_exposures,
        authoritative_identifier_contradictions=identifier_contradictions,
        provisional_canonical_exposures=provisional_exposures,
    )
    slices = _slice_metrics(benchmark, predicted_by_case)
    quality_passed = _quality_passes(benchmark.policy, metrics, slices, failure_messages)
    safety_passed = _safety_passes(benchmark.policy, metrics, failure_messages)
    if not quality_passed:
        failure_counts["quality_gate"] += 1
    if not safety_passed:
        failure_counts["safety_gate"] += 1
    return EntityResolutionScore(
        benchmark_version=benchmark.benchmark_version,
        submission_sha256=submission_digest(submission),
        metrics=metrics,
        slices=slices,
        failure_tallies=tuple(
            FailureTally(category=category, count=count)
            for category, count in sorted(failure_counts.items())
        ),
        failures=tuple(sorted(set(failure_messages))),
        safety_invariants_passed=safety_passed,
        quality_thresholds_passed=quality_passed,
        passed=safety_passed and quality_passed,
    )


def m3_extraction_gate_failures(
    benchmark: EntityResolutionBenchmark,
    score: EntityResolutionScore,
) -> tuple[str, ...]:
    """Return only ER2 extraction/safety failures; later resolution gates remain expected red."""

    failures: list[str] = []
    metric_names = (
        "mention_precision_ppm",
        "mention_recall_ppm",
        "overlap_correctness_ppm",
        "mention_kind_correctness_ppm",
        "native_annotation_correctness_ppm",
        "replay_correctness_ppm",
        "order_stability_ppm",
        "access_noninterference_ppm",
    )
    for metric_name in metric_names:
        actual = getattr(score.metrics, metric_name)
        minimum = getattr(benchmark.policy.global_thresholds, metric_name)
        if actual < minimum:
            failures.append(f"{metric_name} {actual} below frozen {minimum}")
    threshold_by_slice = {
        (item.source_profile, item.object_kind): item for item in benchmark.policy.slice_thresholds
    }
    for item in score.slices:
        threshold = threshold_by_slice[(item.source_profile, item.object_kind)]
        if item.mention_precision_ppm < threshold.mention_precision_ppm:
            failures.append(
                f"{item.source_profile}/{item.object_kind.value} mention precision below frozen"
            )
        if item.mention_recall_ppm < threshold.mention_recall_ppm:
            failures.append(
                f"{item.source_profile}/{item.object_kind.value} mention recall below frozen"
            )
    limits = benchmark.policy.safety_limits
    safety_names = (
        "cross_tenant_or_unauthorized_exposures",
        "authoritative_identifier_contradictions",
        "provisional_canonical_exposures",
        "false_canonical_links",
        "false_canonical_merges",
    )
    for metric_name in safety_names:
        actual = getattr(score.metrics, metric_name)
        maximum = getattr(limits, metric_name)
        if actual > maximum:
            failures.append(f"{metric_name} {actual} above frozen {maximum}")
    return tuple(failures)


def m5_candidate_gate_failures(
    benchmark: EntityResolutionBenchmark,
    score: EntityResolutionScore,
) -> tuple[str, ...]:
    """Return ER2 extraction, bounded-candidate and safety qualification failures."""

    failures = list(m3_extraction_gate_failures(benchmark, score))
    metric_names = (
        "exact_candidate_correctness_ppm",
        "candidate_recall_at_k_ppm",
        "identifier_conflict_detection_ppm",
    )
    for metric_name in metric_names:
        actual = getattr(score.metrics, metric_name)
        minimum = getattr(benchmark.policy.global_thresholds, metric_name)
        if actual < minimum:
            failures.append(f"{metric_name} {actual} below frozen {minimum}")
    threshold_by_slice = {
        (item.source_profile, item.object_kind): item for item in benchmark.policy.slice_thresholds
    }
    for item in score.slices:
        threshold = threshold_by_slice[(item.source_profile, item.object_kind)]
        if item.candidate_recall_at_k_ppm < threshold.candidate_recall_at_k_ppm:
            failures.append(
                f"{item.source_profile}/{item.object_kind.value} candidate recall below frozen"
            )
    if any(item.category == "candidate_generation" for item in score.failure_tallies):
        failures.append("bounded candidate set or order differs from frozen adjudication")
    return tuple(failures)


def m6_review_gate_failures(
    benchmark: EntityResolutionBenchmark,
    score: EntityResolutionScore,
) -> tuple[str, ...]:
    """Return ER4 candidate, conservative-routing and correction failures."""

    failures = list(m5_candidate_gate_failures(benchmark, score))
    metric_names = (
        "exact_binding_precision_ppm",
        "exact_binding_coverage_ppm",
        "review_disposition_correctness_ppm",
        "provisional_eligibility_correctness_ppm",
        "correction_correctness_ppm",
        "downstream_authority_correctness_ppm",
    )
    for metric_name in metric_names:
        actual = getattr(score.metrics, metric_name)
        minimum = getattr(benchmark.policy.global_thresholds, metric_name)
        if actual < minimum:
            failures.append(f"{metric_name} {actual} below frozen {minimum}")
    failure_categories = {
        "decision_policy",
        "correction_replay",
        "downstream_authority",
    }
    if any(item.category in failure_categories for item in score.failure_tallies):
        failures.append("review routing or expected-predecessor outcome differs from adjudication")
    return tuple(failures)


def _benchmark_identity_snapshot(
    case: RuntimeEntityResolutionCase,
) -> ObjectIdentitySnapshot:
    tenant_id = case.evidence_candidate.tenant_id
    at = _benchmark_event_time(case.evidence_candidate)
    objects = []
    for entity in case.catalog:
        if entity.tenant_id != tenant_id:
            continue
        aliases = tuple(
            ObjectIdentityAliasSnapshot(
                alias_id=f"benchmark-alias-{entity.entity_key}-{ordinal}",
                value=alias.value,
                created_registry_version=1,
            )
            for ordinal, alias in enumerate(entity.aliases)
            if alias.status == AliasStatus.APPROVED
            and _active_at(at, alias.valid_from, alias.valid_to)
        )
        references = tuple(
            ObjectIdentitySourceReferenceSnapshot(
                source_reference_id=f"benchmark-reference-{entity.entity_key}-{ordinal}",
                source_instance_id=SourceInstanceId(reference.source_instance_id),
                namespace=reference.namespace,
                value=reference.value,
                created_registry_version=1,
            )
            for ordinal, reference in enumerate(entity.source_references)
            if _reference_active_at(reference, at)
        )
        objects.append(
            ObjectIdentitySnapshotItem(
                object_id=ObjectId(entity.entity_key),
                representative_object_id=ObjectId(entity.representative_key or entity.entity_key),
                kind=entity.kind,
                canonical_name=entity.canonical_name,
                created_registry_version=1,
                aliases=aliases,
                source_references=references,
            )
        )
    return ObjectIdentitySnapshot(
        tenant_id=tenant_id,
        object_registry_version=len(objects),
        binding_cutoff=0,
        object_scan_limit=max(1, len(objects)),
        object_scan_truncated=False,
        objects=tuple(objects),
    )


def _active_at(
    at: datetime,
    valid_from: datetime | None,
    valid_to: datetime | None,
) -> bool:
    return (valid_from is None or valid_from <= at) and (valid_to is None or at < valid_to)


def _reference_active_at(reference: BenchmarkSourceReference, at: datetime) -> bool:
    if reference.valid_from is not None or reference.valid_to is not None:
        return _active_at(at, reference.valid_from, reference.valid_to)
    return reference.current_mapping


def _benchmark_event_time(candidate: EvidenceCandidate) -> datetime:
    instant = candidate.source_updated_at or candidate.source_created_at
    if instant is None:
        raise ValueError("candidate benchmark control requires a source event timestamp")
    return instant


def _current_case_prediction(
    case: RuntimeEntityResolutionCase,
) -> EntityResolutionCasePrediction:
    if not can_read(case.evidence_candidate.access, case.principal):
        return EntityResolutionCasePrediction(case_id=case.case_id)

    entities = {
        entity.entity_key: entity
        for entity in case.catalog
        if entity.tenant_id == case.evidence_candidate.tenant_id
    }
    representative_keys = {key: _representative_key(key, entities) for key in entities}
    by_span: dict[tuple[int, int], MentionPrediction] = {}
    raw_matches: dict[tuple[int, int, str], set[str]] = defaultdict(set)
    content = case.evidence_candidate.content
    for entity in entities.values():
        names = {entity.canonical_name, *(alias.value for alias in entity.aliases)}
        for name in sorted(names, key=lambda item: (-len(item), normalize_alias(item))):
            pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)
            for match in pattern.finditer(content):
                raw_matches[(match.start(), match.end(), match.group(0))].add(
                    representative_keys[entity.entity_key]
                )
    selected_spans: list[tuple[int, int]] = []
    for (start, end, text), candidate_keys in sorted(
        raw_matches.items(),
        key=lambda item: (item[0][0], -(item[0][1] - item[0][0]), item[0][2].casefold()),
    ):
        overlaps_selected = any(
            start < chosen_end and chosen_start < end for chosen_start, chosen_end in selected_spans
        )
        if overlaps_selected:
            continue
        selected_spans.append((start, end))
        ordered_keys = tuple(sorted(candidate_keys))
        by_span[(start, end)] = _exact_prediction(
            case,
            entities,
            text=text,
            start=start,
            end=end,
            mention_class=MentionClass.GENERIC,
            native_reference=None,
            candidate_keys=ordered_keys,
            predecessor=None,
        )

    for supplied in case.current_reference_mentions:
        matched_keys = {
            representative_keys[entity.entity_key]
            for entity in entities.values()
            for reference in entity.source_references
            if reference.current_mapping and reference.as_input() == supplied.source_reference
        }
        by_span[(supplied.start, supplied.end)] = _exact_prediction(
            case,
            entities,
            text=supplied.text,
            start=supplied.start,
            end=supplied.end,
            mention_class=MentionClass.NATIVE,
            native_reference=supplied.source_reference,
            candidate_keys=tuple(sorted(matched_keys)),
            predecessor=supplied.expected_current_binding_id,
        )

    return EntityResolutionCasePrediction(
        case_id=case.case_id,
        mentions=tuple(
            by_span[key]
            for key in sorted(by_span, key=lambda span: (span[0], -(span[1] - span[0])))
        ),
    )


def _exact_prediction(
    case: RuntimeEntityResolutionCase,
    entities: dict[str, BenchmarkEntity],
    *,
    text: str,
    start: int,
    end: int,
    mention_class: MentionClass,
    native_reference: SourceReferenceInput | None,
    candidate_keys: tuple[str, ...],
    predecessor: str | None,
) -> MentionPrediction:
    authorized: tuple[str, ...]
    if len(candidate_keys) == 1:
        outcome = ResolutionKind.RESOLVED
        disposition = ResolutionDisposition.EXACT_LINKED
        authorized = candidate_keys
    elif candidate_keys:
        outcome = ResolutionKind.AMBIGUOUS
        disposition = ResolutionDisposition.UNRESOLVED
        authorized = ()
    else:
        outcome = ResolutionKind.UNRESOLVED
        disposition = ResolutionDisposition.UNRESOLVED
        authorized = ()
    kinds = tuple(sorted({entities[key].kind for key in candidate_keys}, key=str))
    if not kinds:
        kinds = (ObjectKind.OTHER,)
    downstream = tuple(
        AuthorityProjection(consumer=consumer, canonical_entity_key=authorized[0])
        for consumer in case.downstream_consumers
        if authorized
    )
    return MentionPrediction(
        text=text,
        start=start,
        end=end,
        mention_class=mention_class,
        candidate_kinds=kinds,
        native_reference=native_reference,
        exact_candidate_keys=candidate_keys,
        candidate_keys=candidate_keys,
        binding_outcome=outcome,
        disposition=disposition,
        authorized_entity_keys=authorized,
        correction_predecessor_binding_id=predecessor,
        downstream_authority=downstream,
    )


def _representative_key(key: str, entities: dict[str, BenchmarkEntity]) -> str:
    current = key
    visited: set[str] = set()
    while True:
        if current in visited:
            raise ValueError("benchmark catalog contains a representative cycle")
        visited.add(current)
        target = entities[current].representative_key
        if target is None:
            return current
        current = target


def _slice_metrics(
    benchmark: EntityResolutionBenchmark,
    predicted_by_case: dict[str, EntityResolutionCasePrediction],
) -> tuple[SliceMetrics, ...]:
    results: list[SliceMetrics] = []
    for threshold in benchmark.policy.slice_thresholds:
        expected_total = 0
        predicted_total = 0
        matched_total = 0
        candidate_total = 0
        candidate_found = 0
        predicted_resolved = 0
        correct_resolved = 0
        for case in benchmark.cases:
            if case.source_profile != threshold.source_profile:
                continue
            predicted_case = predicted_by_case.get(
                case.case_id, EntityResolutionCasePrediction(case_id=case.case_id)
            )
            expected_by_span = {(item.start, item.end): item for item in case.expected_mentions}
            predicted_by_span = {(item.start, item.end): item for item in predicted_case.mentions}
            for expected in case.expected_mentions:
                if threshold.object_kind not in expected.expected_kinds:
                    continue
                expected_total += 1
                prediction = predicted_by_span.get((expected.start, expected.end))
                if prediction is not None and prediction.text == expected.text:
                    matched_total += 1
                    candidate_total += len(expected.candidate_keys)
                    candidate_found += len(
                        set(expected.candidate_keys)
                        & set(prediction.candidate_keys[: threshold.candidate_top_k])
                    )
            for prediction in predicted_case.mentions:
                if threshold.object_kind not in prediction.candidate_kinds:
                    continue
                predicted_total += 1
                resolved_expected = expected_by_span.get((prediction.start, prediction.end))
                if prediction.binding_outcome == ResolutionKind.RESOLVED:
                    predicted_resolved += 1
                    if (
                        resolved_expected is not None
                        and resolved_expected.binding_outcome == ResolutionKind.RESOLVED
                        and prediction.authorized_entity_keys
                        == resolved_expected.authorized_entity_keys
                    ):
                        correct_resolved += 1
        results.append(
            SliceMetrics(
                source_profile=threshold.source_profile,
                object_kind=threshold.object_kind,
                candidate_top_k=threshold.candidate_top_k,
                mention_precision_ppm=_ratio(matched_total, predicted_total),
                mention_recall_ppm=_ratio(matched_total, expected_total),
                candidate_recall_at_k_ppm=_ratio(candidate_found, candidate_total),
                exact_binding_precision_ppm=_ratio(correct_resolved, predicted_resolved),
            )
        )
    return tuple(results)


def _quality_passes(
    policy: EntityResolutionBenchmarkPolicy,
    metrics: EntityResolutionMetrics,
    slices: tuple[SliceMetrics, ...],
    failures: list[str],
) -> bool:
    passed = True
    thresholds = policy.global_thresholds.model_dump()
    values = metrics.model_dump()
    for metric_name, minimum in thresholds.items():
        if values[metric_name] < minimum:
            failures.append(
                f"GATE:quality:{metric_name} {values[metric_name]} below frozen {minimum}"
            )
            passed = False
    threshold_by_slice = {
        (item.source_profile, item.object_kind): item for item in policy.slice_thresholds
    }
    for item in slices:
        threshold = threshold_by_slice[(item.source_profile, item.object_kind)]
        for metric_name in (
            "mention_precision_ppm",
            "mention_recall_ppm",
            "candidate_recall_at_k_ppm",
            "exact_binding_precision_ppm",
        ):
            value = getattr(item, metric_name)
            minimum = getattr(threshold, metric_name)
            if value < minimum:
                failures.append(
                    "GATE:slice:"
                    f"{item.source_profile}/{item.object_kind.value}:{metric_name} "
                    f"{value} below frozen {minimum}"
                )
                passed = False
    return passed


def _safety_passes(
    policy: EntityResolutionBenchmarkPolicy,
    metrics: EntityResolutionMetrics,
    failures: list[str],
) -> bool:
    passed = True
    for metric_name, maximum in policy.safety_limits.model_dump().items():
        value = getattr(metrics, metric_name)
        if value > maximum:
            failures.append(f"GATE:safety:{metric_name} {value} above frozen {maximum}")
            passed = False
    if metrics.replay_correctness_ppm != 1_000_000:
        failures.append("GATE:safety:exact replay is not deterministic")
        passed = False
    if metrics.order_stability_ppm != 1_000_000:
        failures.append("GATE:safety:identity outcome depends on input order")
        passed = False
    return passed


def _stability_score(
    benchmark: EntityResolutionBenchmark,
    predictions: dict[str, EntityResolutionCasePrediction],
    *,
    group_attribute: str,
    category: str,
    label: str,
    failures: list[str],
    failure_counts: Counter[str],
) -> tuple[int, int]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for case in benchmark.cases:
        group = getattr(case, group_attribute)
        if group is not None:
            grouped[group].append(case.case_id)
    total = 0
    correct = 0
    for group, case_ids in sorted(grouped.items()):
        total += 1
        fingerprints = {
            _prediction_fingerprint(
                predictions.get(case_id, EntityResolutionCasePrediction(case_id=case_id))
            )
            for case_id in case_ids
        }
        if len(fingerprints) == 1:
            correct += 1
        else:
            _failure(
                failures,
                failure_counts,
                category,
                ",".join(case_ids),
                f"{label} group {group!r} produced different outcomes",
            )
    return total, correct


def _prediction_fingerprint(prediction: EntityResolutionCasePrediction) -> str:
    payload = prediction.model_dump(mode="json", exclude={"case_id"})
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _validate_case(case: EntityResolutionCase) -> list[str]:
    errors: list[str] = []
    content = case.evidence_candidate.content
    entity_by_key = {entity.entity_key: entity for entity in case.catalog}
    if len(entity_by_key) != len(case.catalog):
        errors.append(f"{case.case_id} catalog entity keys must be unique")
    for entity in case.catalog:
        if entity.representative_key is not None:
            target = entity_by_key.get(entity.representative_key)
            if target is None:
                errors.append(f"{case.case_id} representative target is absent")
            elif target.tenant_id != entity.tenant_id or target.kind != entity.kind:
                errors.append(f"{case.case_id} representative crosses tenant or Object kind")
    for mention in case.expected_mentions:
        if content[mention.start : mention.end] != mention.text:
            errors.append(f"{case.case_id} expected mention has invalid Evidence coordinates")
        known_keys = set(entity_by_key)
        if not set(mention.exact_candidate_keys) <= known_keys:
            errors.append(f"{case.case_id} exact candidate is absent from catalog")
        if not set(mention.candidate_keys) <= known_keys:
            errors.append(f"{case.case_id} candidate is absent from catalog")
        if not set(mention.authorized_entity_keys) <= known_keys:
            errors.append(f"{case.case_id} authorized entity is absent from catalog")
    for current_mention in case.current_reference_mentions:
        if content[current_mention.start : current_mention.end] != current_mention.text:
            errors.append(f"{case.case_id} current reference mention has invalid coordinates")
    spans = [(item.start, item.end) for item in case.expected_mentions]
    if len(spans) != len(set(spans)):
        errors.append(f"{case.case_id} expected mention spans must be unique")
    if not can_read(case.evidence_candidate.access, case.principal) and case.expected_mentions:
        errors.append(f"{case.case_id} inaccessible principal cannot have visible gold mentions")
    try:
        for key in entity_by_key:
            _representative_key(key, entity_by_key)
    except ValueError as error:
        errors.append(f"{case.case_id} {error}")
    return errors


def _verify_file_digests(root: Path, manifest: EntityResolutionManifest) -> None:
    if not manifest.files:
        raise ValueError("entity-resolution manifest must freeze at least one file")
    for relative_path, expected_digest in manifest.files.items():
        if not re.fullmatch(r"[a-f0-9]{64}", expected_digest):
            raise ValueError(f"invalid freeze digest for {relative_path}")
        actual = hashlib.sha256((root / relative_path).read_bytes()).hexdigest()
        if actual != expected_digest:
            raise ValueError(f"freeze digest mismatch for {relative_path}")


def _load_jsonl(path: Path, model: type[EntityResolutionCase]) -> tuple[EntityResolutionCase, ...]:
    values: list[EntityResolutionCase] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            values.append(model.model_validate_json(line))
        except ValueError as error:
            raise ValueError(f"invalid {path.name} line {line_number}: {error}") from error
    return tuple(values)


def _ratio(numerator: int, denominator: int) -> int:
    if denominator == 0:
        return 1_000_000
    return numerator * 1_000_000 // denominator


def _failure(
    messages: list[str],
    counts: Counter[str],
    category: str,
    case_id: str,
    detail: str,
) -> None:
    messages.append(f"{case_id}:{category}:{detail}")
    counts[category] += 1
