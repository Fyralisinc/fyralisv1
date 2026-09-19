from __future__ import annotations

import json
from pathlib import Path

import pytest

from fyralis.entity_resolution.promotion_assessment import (
    RecordPromotionAssessmentRequest,
    promotion_evidence_set_digest,
)
from fyralis.entity_resolution.promotion_math import (
    PromotionMathInput,
    PromotionMathPolicy,
    PromotionPairScore,
    PromotionRootScore,
    score_promotion,
)
from fyralis.entity_resolution.types import (
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    PromoteProvisionalIdentityRequest,
    PromotionAssessmentMode,
    ProvisionalDecisionId,
    ProvisionalIdentityId,
)
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId

ROOT = Path(__file__).resolve().parents[2]


def _request(mode: PromotionAssessmentMode) -> RecordPromotionAssessmentRequest:
    tenant_id = TenantId("tenant-a")
    roots = (
        PromotionRootScore("a", "x", 1_000, 1_000),
        PromotionRootScore("b", "y", 1_000, 1_000),
    )
    policy = PromotionMathPolicy("policy", "1", 0, 1_000, 500, 10_000, 2, 2, 100)
    assessment = score_promotion(
        PromotionMathInput(roots, (PromotionPairScore("a", "b", 500, 500),)), policy
    )
    return RecordPromotionAssessmentRequest(
        tenant_id=tenant_id,
        provisional_identity_id=ProvisionalIdentityId("provisional-1"),
        expected_current_decision_id=ProvisionalDecisionId("decision-1"),
        evidence_ids=(EvidenceId("evidence-1"), EvidenceId("evidence-2")),
        evidence_set_digest=promotion_evidence_set_digest(
            (EvidenceId("evidence-1"), EvidenceId("evidence-2"))
        ),
        object_registry_version=1,
        binding_cutoff=1,
        policy_id="policy",
        policy_version="1",
        policy_digest=assessment.policy_digest,
        calibration_id="calibration",
        calibration_version="1",
        calibration_digest="b" * 64,
        mode=mode,
        roots=({"root_id": "a"}, {"root_id": "b"}),
        math_assessment=assessment,
        principal=PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("worker"),
            policy_version=1,
        ),
    )


def test_legacy_mode_does_not_persist_assessments() -> None:
    with pytest.raises(ValueError, match="legacy mode"):
        _request(PromotionAssessmentMode.LEGACY_V3)


def test_shadow_request_is_closed_and_serializable() -> None:
    request = _request(PromotionAssessmentMode.CSEP_SHADOW)

    assert request.mode.persistence_value == "shadow"
    assert json.loads(request.model_dump_json())["math_assessment"]["decision"] == (
        "promote_new_object"
    )


def test_runtime_defaults_to_legacy_v3_for_rollback() -> None:
    config = EntityResolutionRuntimeConfig(
        activation_id="test",
        activation_version="1",
        activation=EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED,
    )

    assert config.promotion_assessment_mode == PromotionAssessmentMode.LEGACY_V3


def test_migration_012_is_forward_only_and_manifested() -> None:
    manifest = json.loads((ROOT / "migrations/manifest.json").read_text())
    er = next(item for item in manifest["components"] if item["name"] == "entity_resolution")
    migration = "entity_resolution/012_constrained_promotion_assessments.sql"

    assert migration in er["migrations"]
    sql = (ROOT / "migrations" / migration).read_text()
    assert "ON DELETE RESTRICT" in sql
    assert "ON DELETE CASCADE" not in sql
    assert "promotion_assessments" in sql


def test_active_promotion_request_requires_complete_assessment_provenance() -> None:
    tenant_id = TenantId("tenant-a")
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("worker"),
        policy_version=1,
    )

    with pytest.raises(ValueError, match="ID and digest"):
        PromoteProvisionalIdentityRequest(
            tenant_id=tenant_id,
            provisional_identity_id=ProvisionalIdentityId("provisional-1"),
            expected_current_decision_id=ProvisionalDecisionId("decision-1"),
            promotion_assessment_id="assessment-1",
            principal=principal,
        )


def test_migration_013_adds_sequential_authority_without_rewriting_history() -> None:
    path = ROOT / "migrations/entity_resolution/013_sequential_promotion_authority.sql"
    sql = path.read_text()

    assert "qualified_sequential_evidence" in sql
    assert "promotion_assessment_id" in sql
    assert "ON DELETE RESTRICT" in sql
    assert "UPDATE entity_resolution.provisional_resolution_operations" not in sql
