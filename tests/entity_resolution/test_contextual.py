import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.entity_resolution import (
    DEFAULT_CALIBRATION_OBSERVATIONS,
    DEFAULT_CONTEXTUAL_CALIBRATION,
    DEFAULT_CONTEXTUAL_POLICY,
    QUALIFIED_CONTEXTUAL_CALIBRATION,
    QUALIFIED_CONTEXTUAL_POLICY,
    CalibrationBucketObservation,
    CandidateEvidence,
    CandidateFilterKind,
    CandidateGeneratorEvidence,
    CandidateGeneratorKind,
    CandidateHardConflict,
    CandidateHardConflictCode,
    ContextualCalibrationModel,
    ContextualPolicy,
    ContextualSupportEvidence,
    ExtractionId,
    ExtractionMethod,
    MentionObservation,
    MentionObservationId,
    ShadowDecisionReason,
    ShadowResolutionDisposition,
    contextual_calibration_digest,
    contextual_policy_digest,
    contextual_scorer_configuration_digest,
    fit_isotonic_calibration,
    score_candidate_pair,
    shadow_decisions,
)
from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.objects import Mention, ObjectKind

_NOW = datetime(2026, 9, 3, tzinfo=UTC)
_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[2] / "benchmarks" / "entity_resolution_contextual_v1"
)


def _observation(
    text: str,
    *kinds: ObjectKind,
    source_profile_id: str = "generic-document",
) -> MentionObservation:
    return MentionObservation(
        observation_id=MentionObservationId("observation-contextual"),
        extraction_id=ExtractionId("extraction-contextual"),
        tenant_id=TenantId("tenant-a"),
        evidence_id=EvidenceId("evidence-contextual"),
        ordinal=0,
        mention=Mention(text=text, start=0, end=len(text)),
        extraction_method=ExtractionMethod.GENERIC,
        extractor_id="test-extractor",
        extractor_version="1",
        candidate_kinds=tuple(sorted(kinds, key=lambda item: item.value)),
        source_profile_id=source_profile_id,
        source_profile_version=1,
        source_profile_digest="a" * 64,
        created_at=_NOW,
    )


def _candidate(
    object_id: str,
    name: str,
    generator_kind: CandidateGeneratorKind,
    raw_score_ppm: int,
    *,
    rank: int = 1,
    kind: ObjectKind = ObjectKind.PERSON,
    conflicts: tuple[CandidateHardConflict, ...] = (),
) -> CandidateEvidence:
    return CandidateEvidence(
        object_id=ObjectId(object_id),
        object_kind=kind,
        canonical_name=name,
        object_created_registry_version=1,
        rank=rank,
        generator_evidence=(
            CandidateGeneratorEvidence(
                generator_kind=generator_kind,
                generator_version="bounded-lexical-v1",
                raw_score_ppm=raw_score_ppm,
                matched_identity_ids=(object_id,),
                matched_values=(name,),
            ),
        ),
        passed_filters=(CandidateFilterKind.TENANT_SCOPE,),
        hard_conflicts=conflicts,
    )


def test_offline_isotonic_fit_merges_decreasing_empirical_bands() -> None:
    calibration = fit_isotonic_calibration(
        (
            CalibrationBucketObservation(
                lower_raw_score_ppm=0,
                upper_raw_score_ppm=499_999,
                sample_count=10,
                positive_count=5,
            ),
            CalibrationBucketObservation(
                lower_raw_score_ppm=500_000,
                upper_raw_score_ppm=1_000_000,
                sample_count=10,
                positive_count=2,
            ),
        ),
        calibration_id="test-calibration",
        calibration_version="1",
    )

    assert len(calibration.bands) == 1
    assert calibration.bands[0].match_probability_ppm == 350_000
    assert calibration.training_sample_count == 20
    assert contextual_calibration_digest(calibration) == contextual_calibration_digest(
        calibration.model_copy()
    )
    assert (
        fit_isotonic_calibration(
            DEFAULT_CALIBRATION_OBSERVATIONS,
            calibration_id=DEFAULT_CONTEXTUAL_CALIBRATION.calibration_id,
            calibration_version=DEFAULT_CONTEXTUAL_CALIBRATION.calibration_version,
        )
        == DEFAULT_CONTEXTUAL_CALIBRATION
    )


def test_contextual_shadow_fixture_is_frozen_and_matches_runtime_defaults() -> None:
    manifest = json.loads((_FIXTURE_ROOT / "manifest.json").read_text(encoding="utf-8"))
    for name, expected_digest in manifest["files"].items():
        assert hashlib.sha256((_FIXTURE_ROOT / name).read_bytes()).hexdigest() == (expected_digest)
    calibration_payload = json.loads(
        (_FIXTURE_ROOT / "calibration.json").read_text(encoding="utf-8")
    )
    observations = tuple(
        CalibrationBucketObservation.model_validate(item)
        for item in calibration_payload["observations"]
    )
    fitted = fit_isotonic_calibration(
        observations,
        calibration_id=calibration_payload["calibration_id"],
        calibration_version=calibration_payload["calibration_version"],
    )
    expected = ContextualCalibrationModel.model_validate_json(
        json.dumps(calibration_payload["expected_model"])
    )
    policy = ContextualPolicy.model_validate_json(
        (_FIXTURE_ROOT / "policy.json").read_text(encoding="utf-8")
    )

    assert fitted == expected == DEFAULT_CONTEXTUAL_CALIBRATION
    assert policy == DEFAULT_CONTEXTUAL_POLICY
    assert contextual_calibration_digest(fitted) == manifest["calibration_digest"]
    assert contextual_policy_digest(policy) == manifest["policy_digest"]
    assert contextual_scorer_configuration_digest() == manifest["scorer_configuration_digest"]


def test_pair_score_records_interpretable_integer_contributions_and_calibration() -> None:
    observation = _observation("M. Chen", ObjectKind.PERSON)
    candidate = _candidate(
        "maya",
        "Maya Chen",
        CandidateGeneratorKind.INITIAL_SURNAME,
        700_000,
    )

    score = score_candidate_pair(
        observation,
        candidate,
        DEFAULT_CONTEXTUAL_CALIBRATION,
    )

    assert score.raw_score_ppm == 760_000
    assert score.match_probability_ppm == 900_000
    assert sum(item.contribution_ppm for item in score.contributions) == 760_000
    assert tuple(item.feature_kind.value for item in score.contributions) == tuple(
        sorted(item.feature_kind.value for item in score.contributions)
    )


def test_v2_context_requires_two_independent_supporting_evidence_items() -> None:
    observation = _observation("M. Chen", ObjectKind.PERSON)
    candidate = _candidate(
        "maya",
        "Maya Chen",
        CandidateGeneratorKind.INITIAL_SURNAME,
        700_000,
    )
    content = "M. Chen approved the Atlas budget."
    support = (
        ContextualSupportEvidence(
            evidence_id=EvidenceId("support-a"),
            content="Maya Chen approved the Atlas budget.",
            mention=Mention(text="Maya Chen", start=0, end=9),
            independence_key="source-a:item-a",
        ),
        ContextualSupportEvidence(
            evidence_id=EvidenceId("support-b"),
            content="Maya Chen approved the Atlas budget.",
            mention=Mention(text="Maya Chen", start=0, end=9),
            independence_key="source-b:item-b",
        ),
    )

    score = score_candidate_pair(
        observation,
        candidate,
        QUALIFIED_CONTEXTUAL_CALIBRATION,
        evidence_content=content,
        supporting_evidence=support,
        scorer_version="2",
    )
    decision = shadow_decisions(
        observation,
        (candidate,),
        (score,),
        (),
        QUALIFIED_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )[2]

    assert score.raw_score_ppm == 960_000
    assert score.match_probability_ppm == 990_000
    assert score.supporting_evidence_ids == (
        EvidenceId("support-a"),
        EvidenceId("support-b"),
    )
    assert decision.disposition == ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED

    one_support = score_candidate_pair(
        observation,
        candidate,
        QUALIFIED_CONTEXTUAL_CALIBRATION,
        evidence_content=content,
        supporting_evidence=support[:1],
        scorer_version="2",
    )
    one_support_decision = shadow_decisions(
        observation,
        (candidate,),
        (one_support,),
        (),
        QUALIFIED_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )[2]
    assert one_support.raw_score_ppm == 935_000
    assert one_support.match_probability_ppm == 700_000
    assert one_support_decision.disposition == ShadowResolutionDisposition.REVIEW

    duplicate_root = score_candidate_pair(
        observation,
        candidate,
        QUALIFIED_CONTEXTUAL_CALIBRATION,
        evidence_content=content,
        supporting_evidence=(
            support[0],
            support[1].model_copy(update={"independence_key": support[0].independence_key}),
        ),
        scorer_version="2",
    )
    assert duplicate_root.raw_score_ppm == one_support.raw_score_ppm
    assert len(duplicate_root.supporting_evidence_ids) == 1


def test_shadow_policy_compares_exact_candidate_and_contextual_outcomes() -> None:
    observation = _observation("M. Chen", ObjectKind.PERSON)
    candidate = _candidate(
        "maya",
        "Maya Chen",
        CandidateGeneratorKind.INITIAL_SURNAME,
        700_000,
    )
    score = score_candidate_pair(
        observation,
        candidate,
        DEFAULT_CONTEXTUAL_CALIBRATION,
    )

    exact, candidate_only, contextual = shadow_decisions(
        observation,
        (candidate,),
        (score,),
        (),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )

    assert exact.disposition == ShadowResolutionDisposition.UNRESOLVED
    assert candidate_only.disposition == ShadowResolutionDisposition.REVIEW
    assert contextual.disposition == (ShadowResolutionDisposition.CONTEXTUAL_LINK_RECOMMENDED)
    assert contextual.selected_object_id == candidate.object_id
    assert contextual.reason_codes == (ShadowDecisionReason.QUALIFIED_SCORE_AND_MARGIN,)


def test_exact_ambiguity_conflict_empty_and_truncation_fail_conservatively() -> None:
    observation = _observation("Phoenix", ObjectKind.PROJECT)
    first = _candidate(
        "phoenix-a",
        "Phoenix",
        CandidateGeneratorKind.EXACT_CANONICAL_NAME,
        950_000,
        kind=ObjectKind.PROJECT,
    )
    second = _candidate(
        "phoenix-b",
        "Phoenix",
        CandidateGeneratorKind.EXACT_CANONICAL_NAME,
        950_000,
        rank=2,
        kind=ObjectKind.PROJECT,
    )
    scores = tuple(
        score_candidate_pair(observation, item, DEFAULT_CONTEXTUAL_CALIBRATION)
        for item in (first, second)
    )
    decisions = shadow_decisions(
        observation,
        (first, second),
        scores,
        (),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )
    assert tuple(item.disposition for item in decisions) == (
        ShadowResolutionDisposition.REVIEW,
        ShadowResolutionDisposition.REVIEW,
        ShadowResolutionDisposition.REVIEW,
    )
    assert decisions[0].reason_codes == (ShadowDecisionReason.EXACT_AMBIGUITY,)

    conflict = CandidateHardConflict(
        code=CandidateHardConflictCode.AUTHORITATIVE_IDENTIFIER_SURFACE_DISAGREEMENT,
        object_id=first.object_id,
        detail="native identifier disagrees",
    )
    conflicted = first.model_copy(update={"hard_conflicts": (conflict,)})
    conflict_score = score_candidate_pair(
        observation,
        conflicted,
        DEFAULT_CONTEXTUAL_CALIBRATION,
        set_hard_conflicts=(conflict,),
    )
    rejected = shadow_decisions(
        observation,
        (conflicted,),
        (conflict_score,),
        (conflict,),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )
    assert conflict_score.raw_score_ppm == 0
    assert rejected[0].disposition == ShadowResolutionDisposition.EXACT_LINKED
    assert all(item.disposition == ShadowResolutionDisposition.REJECTED for item in rejected[1:])

    empty = shadow_decisions(
        observation,
        (),
        (),
        (),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )
    assert all(item.disposition == ShadowResolutionDisposition.UNRESOLVED for item in empty)

    lexical = _candidate(
        "phoenix-c",
        "Phoenix Migration",
        CandidateGeneratorKind.INITIAL_SURNAME,
        700_000,
        kind=ObjectKind.PROJECT,
    )
    lexical_score = score_candidate_pair(
        observation,
        lexical,
        DEFAULT_CONTEXTUAL_CALIBRATION,
    )
    truncated = shadow_decisions(
        observation,
        (lexical,),
        (lexical_score,),
        (),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=True,
    )
    assert truncated[2].reason_codes == (ShadowDecisionReason.SNAPSHOT_TRUNCATED,)

    exact_truncation = CandidateHardConflict(
        code=CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED,
        detail="exact ambiguity exceeds top-K",
    )
    incomplete = shadow_decisions(
        observation,
        (first,),
        (scores[0],),
        (exact_truncation,),
        DEFAULT_CONTEXTUAL_POLICY,
        snapshot_truncated=False,
    )
    assert all(item.disposition == ShadowResolutionDisposition.REVIEW for item in incomplete)
    assert incomplete[2].reason_codes == (ShadowDecisionReason.EXACT_CANDIDATE_OUTPUT_TRUNCATED,)

    missing_policy = shadow_decisions(
        observation,
        (lexical,),
        (lexical_score,),
        (),
        ContextualPolicy(
            policy_id="other-policy",
            policy_version="1",
            rules=DEFAULT_CONTEXTUAL_POLICY.rules[:1],
        ),
        snapshot_truncated=False,
    )
    assert missing_policy[2].reason_codes == (ShadowDecisionReason.MISSING_SOURCE_KIND_POLICY,)
