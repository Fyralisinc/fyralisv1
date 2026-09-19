from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from fyralis.entity_resolution.promotion_math import (
    PromotionDecision,
    PromotionMathAssessment,
    PromotionReason,
)
from fyralis.entity_resolution.types import (
    PromotionAssessmentMode,
    ProvisionalDecisionId,
    ProvisionalIdentityId,
)
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)

ConnectionFactory = Callable[[], Connection[Any]]
NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class RecordPromotionAssessmentRequest(Contract):
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    expected_current_decision_id: ProvisionalDecisionId
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]
    evidence_set_digest: Digest
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    mode: PromotionAssessmentMode
    verified_references: tuple[dict[str, str], ...] = ()
    hard_conflicts: tuple[dict[str, str], ...] = ()
    roots: tuple[dict[str, object], ...]
    candidate_assessments: tuple[dict[str, object], ...] = ()
    candidate_search_truncated: bool = False
    math_assessment: PromotionMathAssessment
    principal: PrincipalContext

    @model_validator(mode="after")
    def validate_request(self) -> RecordPromotionAssessmentRequest:
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("assessment Principal and tenant must match")
        if tuple(sorted(set(self.evidence_ids), key=str)) != self.evidence_ids:
            raise ValueError("assessment Evidence IDs must be unique and ordered")
        if self.evidence_set_digest != promotion_evidence_set_digest(self.evidence_ids):
            raise ValueError("assessment Evidence-set digest does not match its IDs")
        if self.mode == PromotionAssessmentMode.LEGACY_V3:
            raise ValueError("legacy mode does not persist a CSEP assessment")
        if self.candidate_search_truncated and (
            self.math_assessment.decision == PromotionDecision.PROMOTE_NEW_OBJECT
        ):
            raise ValueError("truncated candidate search cannot promote")
        return self


class PromotionAssessmentRecord(Contract):
    assessment_id: NonEmpty
    tenant_id: TenantId
    provisional_identity_id: ProvisionalIdentityId
    expected_current_decision_id: ProvisionalDecisionId
    command_id: NonEmpty
    request_digest: Digest
    evidence_ids: tuple[EvidenceId, ...]
    evidence_set_digest: Digest
    object_registry_version: Annotated[int, Field(ge=0)]
    binding_cutoff: Annotated[int, Field(ge=0)]
    policy_id: NonEmpty
    policy_version: NonEmpty
    policy_digest: Digest
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    calibration_digest: Digest
    mode: PromotionAssessmentMode
    decision: PromotionDecision
    reasons: tuple[PromotionReason, ...]
    verified_references: tuple[dict[str, str], ...]
    hard_conflicts: tuple[dict[str, str], ...]
    roots: tuple[dict[str, object], ...]
    candidate_assessments: tuple[dict[str, object], ...]
    candidate_search_truncated: bool
    math_assessment: PromotionMathAssessment
    assessment_digest: Digest
    principal_id: PrincipalId
    principal_compartments: frozenset[str]
    access_policy_version: Annotated[int, Field(ge=1)]
    recorded_at: datetime


class PromotionAssessmentConflict(ValueError):
    pass


class PostgresPromotionAssessmentStore:
    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def record(
        self, request: RecordPromotionAssessmentRequest, command_id: str
    ) -> PromotionAssessmentRecord:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        request_payload = request.model_dump(mode="json")
        request_digest = _digest(request_payload)
        assessment_id = "csep-" + _digest(
            {"tenant_id": str(request.tenant_id), "request_digest": request_digest}
        )
        now = self._clock.now()
        graph = {
            "medoid_root_id": request.math_assessment.medoid_root_id,
            "minimum_medoid_edge_micro_nats": (
                request.math_assessment.minimum_medoid_edge_micro_nats
            ),
        }
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT * FROM entity_resolution.promotion_assessments "
                "WHERE tenant_id = %s AND command_id = %s",
                (str(request.tenant_id), command_id),
            )
            existing = cursor.fetchone()
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise PromotionAssessmentConflict(
                        "assessment command replay changed its request"
                    )
                return _record_from_row(existing)
            cursor.execute(
                """
                INSERT INTO entity_resolution.promotion_assessments (
                    tenant_id, assessment_id, provisional_identity_id,
                    expected_current_decision_id, command_id, request_digest,
                    evidence_set_digest, evidence_ids, object_registry_version, binding_cutoff,
                    policy_id, policy_version, policy_digest, calibration_id,
                    calibration_version, calibration_digest, mode, decision, reason_codes,
                    verified_references_json, hard_conflicts_json, roots_json,
                    graph_summary_json, candidates_json, candidate_search_truncated,
                    cohesion_lower_micro_nats, effective_root_numerator,
                    effective_root_denominator, source_diversity_numerator,
                    source_diversity_denominator, minimum_medoid_edge_micro_nats,
                    assessment_digest, principal_id, principal_compartments,
                    access_policy_version, recorded_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                RETURNING *
                """,
                (
                    str(request.tenant_id),
                    assessment_id,
                    str(request.provisional_identity_id),
                    str(request.expected_current_decision_id),
                    command_id,
                    request_digest,
                    request.evidence_set_digest,
                    [str(item) for item in request.evidence_ids],
                    request.object_registry_version,
                    request.binding_cutoff,
                    request.policy_id,
                    request.policy_version,
                    request.policy_digest,
                    request.calibration_id,
                    request.calibration_version,
                    request.calibration_digest,
                    request.mode.persistence_value,
                    request.math_assessment.decision.value,
                    [item.value for item in request.math_assessment.reasons],
                    Jsonb(request.verified_references),
                    Jsonb(request.hard_conflicts),
                    Jsonb(request.roots),
                    Jsonb(graph),
                    Jsonb(request.candidate_assessments),
                    request.candidate_search_truncated,
                    request.math_assessment.cohesion_lower_micro_nats,
                    request.math_assessment.effective_root_numerator,
                    request.math_assessment.effective_root_denominator,
                    request.math_assessment.source_diversity_numerator,
                    request.math_assessment.source_diversity_denominator,
                    request.math_assessment.minimum_medoid_edge_micro_nats,
                    request.math_assessment.assessment_digest,
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    now,
                ),
            )
            row = cursor.fetchone()
            assert row is not None
            return _record_from_row(row)

    def get(
        self,
        tenant_id: TenantId,
        assessment_id: str,
        principal: PrincipalContext,
    ) -> PromotionAssessmentRecord | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM entity_resolution.promotion_assessments "
                "WHERE tenant_id = %s AND assessment_id = %s",
                (str(tenant_id), assessment_id),
            )
            row = cursor.fetchone()
            return None if row is None else _record_from_row(row)


def _record_from_row(row: dict[str, Any]) -> PromotionAssessmentRecord:
    best = None
    candidates = tuple(row["candidates_json"])
    math_assessment = PromotionMathAssessment(
        decision=PromotionDecision(row["decision"]),
        reasons=tuple(PromotionReason(item) for item in row["reason_codes"]),
        cohesion_lower_micro_nats=row["cohesion_lower_micro_nats"],
        effective_root_numerator=int(row["effective_root_numerator"]),
        effective_root_denominator=int(row["effective_root_denominator"]),
        source_diversity_numerator=int(row["source_diversity_numerator"]),
        source_diversity_denominator=int(row["source_diversity_denominator"]),
        medoid_root_id=row["graph_summary_json"].get("medoid_root_id"),
        minimum_medoid_edge_micro_nats=row["minimum_medoid_edge_micro_nats"],
        best_existing_candidate=best,
        policy_digest=row["policy_digest"],
        assessment_digest=row["assessment_digest"],
    )
    return PromotionAssessmentRecord(
        assessment_id=row["assessment_id"],
        tenant_id=TenantId(row["tenant_id"]),
        provisional_identity_id=ProvisionalIdentityId(row["provisional_identity_id"]),
        expected_current_decision_id=ProvisionalDecisionId(row["expected_current_decision_id"]),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        evidence_ids=tuple(EvidenceId(item) for item in row["evidence_ids"]),
        evidence_set_digest=row["evidence_set_digest"],
        object_registry_version=row["object_registry_version"],
        binding_cutoff=row["binding_cutoff"],
        policy_id=row["policy_id"],
        policy_version=row["policy_version"],
        policy_digest=row["policy_digest"],
        calibration_id=row["calibration_id"],
        calibration_version=row["calibration_version"],
        calibration_digest=row["calibration_digest"],
        mode=(
            PromotionAssessmentMode.CSEP_SHADOW
            if row["mode"] == "shadow"
            else PromotionAssessmentMode.CSEP_ACTIVE
        ),
        decision=PromotionDecision(row["decision"]),
        reasons=tuple(PromotionReason(item) for item in row["reason_codes"]),
        verified_references=tuple(row["verified_references_json"]),
        hard_conflicts=tuple(row["hard_conflicts_json"]),
        roots=tuple(row["roots_json"]),
        candidate_assessments=candidates,
        candidate_search_truncated=row["candidate_search_truncated"],
        math_assessment=math_assessment,
        assessment_digest=row["assessment_digest"],
        principal_id=PrincipalId(row["principal_id"]),
        principal_compartments=frozenset(row["principal_compartments"]),
        access_policy_version=row["access_policy_version"],
        recorded_at=row["recorded_at"],
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def promotion_evidence_set_digest(evidence_ids: tuple[EvidenceId, ...]) -> str:
    return _digest([str(item) for item in evidence_ids])
