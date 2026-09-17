from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.entity_resolution.errors import (
    AmbiguityCommandConflict,
    EvidenceNotAccessible,
)
from fyralis.entity_resolution.payload import (
    ambiguity_attempt_id_for,
    ambiguity_case_id_for,
    ambiguity_case_request_digest,
    ambiguity_context_digest,
    ambiguity_effect_id_for,
)
from fyralis.entity_resolution.types import (
    AmbiguityAttempt,
    AmbiguityAttemptId,
    AmbiguityAttemptStatus,
    AmbiguityCandidateReference,
    AmbiguityCase,
    AmbiguityCaseId,
    AmbiguityEffect,
    AmbiguityEffectResult,
    AmbiguityReason,
    CandidateSetId,
    ContextualShadowReceiptId,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    MentionObservationId,
    RecordAmbiguityCaseRequest,
    ValidatedLLMResolution,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import (
    Clock,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)

ConnectionFactory = Callable[[], Connection[Any]]


class PostgresAmbiguityStore:
    """Durable cases and at-most-once attempts for isolated LLM adjudication."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._evidence = evidence_reader
        self._clock = clock or SystemClock()

    def record_ambiguity_case(
        self,
        request: RecordAmbiguityCaseRequest,
        command_id: str,
    ) -> AmbiguityCase:
        if not command_id.strip():
            raise ValueError("command_id cannot be blank")
        if (
            self._evidence.get(request.tenant_id, request.evidence_id, request.principal)
            is None
        ):
            raise EvidenceNotAccessible("ambiguity Evidence is absent or not visible")
        case_id = ambiguity_case_id_for(
            str(request.tenant_id),
            str(request.observation_id),
            str(request.candidate_set_id),
            str(request.shadow_receipt_id),
        )
        if request.model_request.ambiguity_case_id != case_id:
            raise AmbiguityCommandConflict(
                "model request names the wrong deterministic ambiguity case"
            )
        request_digest = ambiguity_case_request_digest(request)
        context_digest = ambiguity_context_digest(request)
        created_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-ambiguity:{request.tenant_id}:{command_id}")
            existing = _case_row_by_command(cursor, request.tenant_id, command_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise AmbiguityCommandConflict(
                        "ambiguity command replay changed its request"
                    )
                return _row_to_case(existing)
            self._validate_frozen_chain(cursor, request)
            cursor.execute(
                """
                INSERT INTO entity_resolution.ambiguity_cases (
                    tenant_id, ambiguity_case_id, command_id, request_digest,
                    context_digest, evidence_id, observation_id, candidate_set_id,
                    candidate_set_digest, shadow_receipt_id, reasons,
                    candidate_search_complete, has_hard_conflict,
                    expected_current_binding_id,
                    candidate_references_json, model_request_json,
                    principal_id, principal_compartments, access_policy_version, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(case_id),
                    command_id,
                    request_digest,
                    context_digest,
                    str(request.evidence_id),
                    str(request.observation_id),
                    str(request.candidate_set_id),
                    request.candidate_set_digest,
                    str(request.shadow_receipt_id),
                    [item.value for item in request.reasons],
                    request.candidate_search_complete,
                    request.has_hard_conflict,
                    request.expected_current_binding_id,
                    Jsonb(
                        tuple(
                            item.model_dump(mode="json")
                            for item in request.candidate_references
                        )
                    ),
                    Jsonb(request.model_request.model_dump(mode="json")),
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    created_at,
                ),
            )
            row = _case_row(cursor, request.tenant_id, case_id)
            if row is None:
                raise RuntimeError("ambiguity case disappeared after insert")
            return _row_to_case(row)

    def ambiguity_case_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> AmbiguityCase | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _case_row_by_command(cursor, tenant_id, command_id)
        if row is None or not self._visible(row, principal):
            return None
        return _row_to_case(row)

    def pending_ambiguity_cases(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        model_digest: str,
        limit: int,
    ) -> tuple[AmbiguityCase, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        if not 1 <= limit <= 100:
            raise ValueError("pending ambiguity limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT ambiguity_case.*
                FROM entity_resolution.ambiguity_cases AS ambiguity_case
                JOIN evidence.items AS evidence_item
                  ON evidence_item.tenant_id = ambiguity_case.tenant_id
                 AND evidence_item.evidence_id = ambiguity_case.evidence_id
                WHERE ambiguity_case.tenant_id = %s
                  AND evidence_item.access_compartments <@ %s::text[]
                  AND NOT EXISTS (
                      SELECT 1
                      FROM entity_resolution.ambiguity_attempts AS attempt
                      WHERE attempt.tenant_id = ambiguity_case.tenant_id
                        AND attempt.ambiguity_case_id = ambiguity_case.ambiguity_case_id
                        AND attempt.context_digest = ambiguity_case.context_digest
                        AND attempt.model_digest = %s
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM entity_resolution.ambiguity_attempts AS resolved_attempt
                      WHERE resolved_attempt.tenant_id = ambiguity_case.tenant_id
                        AND resolved_attempt.ambiguity_case_id = ambiguity_case.ambiguity_case_id
                        AND resolved_attempt.status = 'complete'
                        AND resolved_attempt.validated_resolution_json->>'state' = 'resolved'
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM entity_resolution.ambiguity_effects AS effect
                      WHERE effect.tenant_id = ambiguity_case.tenant_id
                        AND effect.ambiguity_case_id = ambiguity_case.ambiguity_case_id
                  )
                ORDER BY ambiguity_case.created_at, ambiguity_case.ambiguity_case_id
                LIMIT %s
                """,
                (
                    str(tenant_id),
                    sorted(principal.compartments),
                    model_digest,
                    limit,
                ),
            )
            return tuple(_row_to_case(row) for row in cursor.fetchall())

    def begin_ambiguity_attempt(
        self,
        ambiguity_case: AmbiguityCase,
        model_id: str,
        model_version: str,
        model_digest: str,
    ) -> tuple[AmbiguityAttempt, bool]:
        if not all(value.strip() for value in (model_id, model_version, model_digest)):
            raise ValueError("ambiguity model identity cannot be blank")
        attempt_id = ambiguity_attempt_id_for(
            str(ambiguity_case.tenant_id),
            ambiguity_case.ambiguity_case_id,
            ambiguity_case.context_digest,
            model_digest,
        )
        started_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-ambiguity-attempt:{ambiguity_case.tenant_id}:{attempt_id}",
            )
            existing = _attempt_row(cursor, ambiguity_case.tenant_id, attempt_id)
            if existing is not None:
                attempt = _row_to_attempt(existing)
                expected = (
                    ambiguity_case.ambiguity_case_id,
                    ambiguity_case.context_digest,
                    model_id,
                    model_version,
                    model_digest,
                )
                actual = (
                    attempt.ambiguity_case_id,
                    attempt.context_digest,
                    attempt.model_id,
                    attempt.model_version,
                    attempt.model_digest,
                )
                if actual != expected:
                    raise AmbiguityCommandConflict(
                        "ambiguity attempt identity changed on replay"
                    )
                return attempt, False
            cursor.execute(
                """
                INSERT INTO entity_resolution.ambiguity_attempts (
                    tenant_id, ambiguity_attempt_id, ambiguity_case_id, context_digest,
                    model_id, model_version, model_digest, status, started_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'running', %s)
                """,
                (
                    str(ambiguity_case.tenant_id),
                    str(attempt_id),
                    str(ambiguity_case.ambiguity_case_id),
                    ambiguity_case.context_digest,
                    model_id,
                    model_version,
                    model_digest,
                    started_at,
                ),
            )
            row = _attempt_row(cursor, ambiguity_case.tenant_id, attempt_id)
            if row is None:
                raise RuntimeError("ambiguity attempt disappeared after insert")
            return _row_to_attempt(row), True

    def complete_ambiguity_attempt(
        self,
        tenant_id: TenantId,
        ambiguity_attempt_id: str,
        output: LLMEntityResolutionOutput | None,
        validated_resolution: ValidatedLLMResolution,
        error_message: str | None,
    ) -> AmbiguityAttempt:
        completed_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-ambiguity-attempt:{tenant_id}:{ambiguity_attempt_id}",
            )
            row = _attempt_row(
                cursor,
                tenant_id,
                AmbiguityAttemptId(ambiguity_attempt_id),
            )
            if row is None:
                raise AmbiguityCommandConflict("ambiguity attempt does not exist")
            existing = _row_to_attempt(row)
            if existing.status == AmbiguityAttemptStatus.COMPLETE:
                if (
                    existing.output != output
                    or existing.validated_resolution != validated_resolution
                    or existing.error_message != error_message
                ):
                    raise AmbiguityCommandConflict(
                        "completed ambiguity attempt changed on replay"
                    )
                return existing
            cursor.execute(
                """
                UPDATE entity_resolution.ambiguity_attempts
                SET status = 'complete', output_json = %s,
                    validated_resolution_json = %s, error_message = %s,
                    completed_at = %s
                WHERE tenant_id = %s AND ambiguity_attempt_id = %s
                  AND status = 'running'
                """,
                (
                    None if output is None else Jsonb(output.model_dump(mode="json")),
                    Jsonb(validated_resolution.model_dump(mode="json")),
                    error_message,
                    completed_at,
                    str(tenant_id),
                    ambiguity_attempt_id,
                ),
            )
            if cursor.rowcount != 1:
                raise AmbiguityCommandConflict("ambiguity attempt completion lost ownership")
            completed = _attempt_row(
                cursor,
                tenant_id,
                AmbiguityAttemptId(ambiguity_attempt_id),
            )
            if completed is None:
                raise RuntimeError("ambiguity attempt disappeared after completion")
            return _row_to_attempt(completed)

    def pending_ambiguity_effects(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        limit: int,
    ) -> tuple[tuple[AmbiguityCase, AmbiguityAttempt], ...]:
        if principal.tenant_id != tenant_id:
            return ()
        if not 1 <= limit <= 100:
            raise ValueError("pending ambiguity-effect limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT ambiguity_case.*, attempt.ambiguity_attempt_id,
                       attempt.context_digest AS attempt_context_digest,
                       attempt.model_id, attempt.model_version, attempt.model_digest,
                       attempt.status AS attempt_status, attempt.output_json,
                       attempt.validated_resolution_json, attempt.error_message,
                       attempt.started_at, attempt.completed_at
                FROM entity_resolution.ambiguity_attempts AS attempt
                JOIN entity_resolution.ambiguity_cases AS ambiguity_case
                  ON ambiguity_case.tenant_id = attempt.tenant_id
                 AND ambiguity_case.ambiguity_case_id = attempt.ambiguity_case_id
                JOIN evidence.items AS evidence_item
                  ON evidence_item.tenant_id = ambiguity_case.tenant_id
                 AND evidence_item.evidence_id = ambiguity_case.evidence_id
                WHERE attempt.tenant_id = %s
                  AND attempt.status = 'complete'
                  AND attempt.validated_resolution_json->>'state' = 'resolved'
                  AND evidence_item.access_compartments <@ %s::text[]
                  AND NOT EXISTS (
                      SELECT 1 FROM entity_resolution.ambiguity_effects AS effect
                      WHERE effect.tenant_id = attempt.tenant_id
                        AND effect.ambiguity_attempt_id = attempt.ambiguity_attempt_id
                  )
                ORDER BY attempt.completed_at, attempt.ambiguity_attempt_id
                LIMIT %s
                """,
                (str(tenant_id), sorted(principal.compartments), limit),
            )
            rows = cursor.fetchall()
        return tuple(
            (
                _row_to_case(row),
                _row_to_attempt(
                    {
                        "ambiguity_attempt_id": row["ambiguity_attempt_id"],
                        "tenant_id": row["tenant_id"],
                        "ambiguity_case_id": row["ambiguity_case_id"],
                        "context_digest": row["attempt_context_digest"],
                        "model_id": row["model_id"],
                        "model_version": row["model_version"],
                        "model_digest": row["model_digest"],
                        "status": row["attempt_status"],
                        "output_json": row["output_json"],
                        "validated_resolution_json": row["validated_resolution_json"],
                        "error_message": row["error_message"],
                        "started_at": row["started_at"],
                        "completed_at": row["completed_at"],
                    }
                ),
            )
            for row in rows
        )

    def record_ambiguity_effect(
        self,
        tenant_id: TenantId,
        ambiguity_attempt_id: str,
        result: AmbiguityEffectResult,
    ) -> AmbiguityEffect:
        attempt_id = AmbiguityAttemptId(ambiguity_attempt_id)
        effect_id = ambiguity_effect_id_for(str(tenant_id), attempt_id)
        request_digest = hashlib.sha256(
            json.dumps(
                result.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        recorded_at = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-ambiguity-effect:{tenant_id}:{attempt_id}")
            existing = _effect_row_by_attempt(cursor, tenant_id, attempt_id)
            if existing is not None:
                effect = _row_to_effect(existing)
                if effect.request_digest != request_digest:
                    raise AmbiguityCommandConflict(
                        "ambiguity effect replay changed its result"
                    )
                return effect
            attempt_row = _attempt_row(cursor, tenant_id, attempt_id)
            if attempt_row is None or attempt_row["status"] != "complete":
                raise AmbiguityCommandConflict(
                    "ambiguity effect requires a completed attempt"
                )
            cursor.execute(
                """
                INSERT INTO entity_resolution.ambiguity_effects (
                    tenant_id, ambiguity_effect_id, ambiguity_attempt_id,
                    ambiguity_case_id, request_digest, result_json, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(tenant_id),
                    effect_id,
                    ambiguity_attempt_id,
                    attempt_row["ambiguity_case_id"],
                    request_digest,
                    Jsonb(result.model_dump(mode="json")),
                    recorded_at,
                ),
            )
            row = _effect_row_by_attempt(cursor, tenant_id, attempt_id)
            if row is None:
                raise RuntimeError("ambiguity effect disappeared after insert")
            return _row_to_effect(row)

    def ambiguity_effect_for_case(
        self,
        tenant_id: TenantId,
        ambiguity_case_id: str,
        principal: PrincipalContext,
    ) -> AmbiguityEffect | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT effect.*
                FROM entity_resolution.ambiguity_effects AS effect
                JOIN entity_resolution.ambiguity_cases AS ambiguity_case
                  ON ambiguity_case.tenant_id = effect.tenant_id
                 AND ambiguity_case.ambiguity_case_id = effect.ambiguity_case_id
                JOIN evidence.items AS evidence_item
                  ON evidence_item.tenant_id = ambiguity_case.tenant_id
                 AND evidence_item.evidence_id = ambiguity_case.evidence_id
                WHERE effect.tenant_id = %s AND effect.ambiguity_case_id = %s
                  AND evidence_item.access_compartments <@ %s::text[]
                ORDER BY effect.recorded_at DESC
                LIMIT 1
                """,
                (str(tenant_id), ambiguity_case_id, sorted(principal.compartments)),
            )
            row = cursor.fetchone()
        return None if row is None else _row_to_effect(row)

    @staticmethod
    def _validate_frozen_chain(cursor: Any, request: RecordAmbiguityCaseRequest) -> None:
        cursor.execute(
            """
            SELECT candidate.evidence_id, candidate.observation_id,
                   candidate.candidate_set_digest,
                   shadow.candidate_set_id AS shadow_candidate_set_id,
                   shadow.observation_id AS shadow_observation_id
            FROM entity_resolution.candidate_sets AS candidate
            JOIN entity_resolution.contextual_shadow_receipts AS shadow
              ON shadow.tenant_id = candidate.tenant_id
             AND shadow.shadow_receipt_id = %s
            WHERE candidate.tenant_id = %s AND candidate.candidate_set_id = %s
            """,
            (
                str(request.shadow_receipt_id),
                str(request.tenant_id),
                str(request.candidate_set_id),
            ),
        )
        row = cursor.fetchone()
        if row is None or (
            row["evidence_id"] != str(request.evidence_id)
            or row["observation_id"] != str(request.observation_id)
            or row["candidate_set_digest"] != request.candidate_set_digest
            or row["shadow_candidate_set_id"] != str(request.candidate_set_id)
            or row["shadow_observation_id"] != str(request.observation_id)
        ):
            raise AmbiguityCommandConflict(
                "ambiguity case does not match one frozen candidate/shadow chain"
            )

    def _visible(self, row: dict[str, Any], principal: PrincipalContext) -> bool:
        return (
            self._evidence.get(
                TenantId(row["tenant_id"]),
                EvidenceId(row["evidence_id"]),
                principal,
            )
            is not None
        )


def _case_row(
    cursor: Any,
    tenant_id: TenantId,
    case_id: AmbiguityCaseId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.ambiguity_cases
        WHERE tenant_id = %s AND ambiguity_case_id = %s
        """,
        (str(tenant_id), str(case_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _case_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.ambiguity_cases
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _attempt_row(
    cursor: Any,
    tenant_id: TenantId,
    attempt_id: AmbiguityAttemptId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.ambiguity_attempts
        WHERE tenant_id = %s AND ambiguity_attempt_id = %s
        """,
        (str(tenant_id), str(attempt_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_case(row: dict[str, Any]) -> AmbiguityCase:
    references = tuple(
        AmbiguityCandidateReference.model_validate_json(json.dumps(item))
        for item in row["candidate_references_json"]
    )
    model_request = LLMEntityResolutionRequest.model_validate_json(
        json.dumps(row["model_request_json"])
    )
    principal = PrincipalContext(
        tenant_id=TenantId(row["tenant_id"]),
        principal_id=PrincipalId(row["principal_id"]),
        compartments=frozenset(row["principal_compartments"]),
        policy_version=row["access_policy_version"],
    )
    request = RecordAmbiguityCaseRequest(
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        observation_id=MentionObservationId(row["observation_id"]),
        candidate_set_id=CandidateSetId(row["candidate_set_id"]),
        candidate_set_digest=row["candidate_set_digest"],
        shadow_receipt_id=ContextualShadowReceiptId(row["shadow_receipt_id"]),
        reasons=tuple(AmbiguityReason(item) for item in row["reasons"]),
        candidate_search_complete=row["candidate_search_complete"],
        has_hard_conflict=row["has_hard_conflict"],
        candidate_references=references,
        model_request=model_request,
        principal=principal,
        expected_current_binding_id=row["expected_current_binding_id"],
    )
    if ambiguity_case_request_digest(request) != row["request_digest"]:
        raise RuntimeError("stored ambiguity case does not match its request digest")
    if ambiguity_context_digest(request) != row["context_digest"]:
        raise RuntimeError("stored ambiguity case does not match its context digest")
    return AmbiguityCase(
        ambiguity_case_id=AmbiguityCaseId(row["ambiguity_case_id"]),
        tenant_id=request.tenant_id,
        evidence_id=request.evidence_id,
        observation_id=request.observation_id,
        candidate_set_id=request.candidate_set_id,
        candidate_set_digest=request.candidate_set_digest,
        shadow_receipt_id=request.shadow_receipt_id,
        context_digest=row["context_digest"],
        reasons=request.reasons,
        candidate_search_complete=request.candidate_search_complete,
        has_hard_conflict=request.has_hard_conflict,
        candidate_references=references,
        model_request=model_request,
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        principal_id=principal.principal_id,
        principal_compartments=principal.compartments,
        access_policy_version=principal.policy_version,
        created_at=row["created_at"],
        expected_current_binding_id=request.expected_current_binding_id,
    )


def _row_to_attempt(row: dict[str, Any]) -> AmbiguityAttempt:
    output = (
        None
        if row["output_json"] is None
        else LLMEntityResolutionOutput.model_validate_json(json.dumps(row["output_json"]))
    )
    resolution = (
        None
        if row["validated_resolution_json"] is None
        else ValidatedLLMResolution.model_validate_json(
            json.dumps(row["validated_resolution_json"])
        )
    )
    return AmbiguityAttempt(
        ambiguity_attempt_id=AmbiguityAttemptId(row["ambiguity_attempt_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        ambiguity_case_id=AmbiguityCaseId(row["ambiguity_case_id"]),
        context_digest=row["context_digest"],
        model_id=row["model_id"],
        model_version=row["model_version"],
        model_digest=row["model_digest"],
        status=AmbiguityAttemptStatus(row["status"]),
        output=output,
        validated_resolution=resolution,
        error_message=row["error_message"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
    )


def _effect_row_by_attempt(
    cursor: Any,
    tenant_id: TenantId,
    attempt_id: AmbiguityAttemptId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.ambiguity_effects
        WHERE tenant_id = %s AND ambiguity_attempt_id = %s
        """,
        (str(tenant_id), str(attempt_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_effect(row: dict[str, Any]) -> AmbiguityEffect:
    return AmbiguityEffect(
        ambiguity_effect_id=row["ambiguity_effect_id"],
        tenant_id=TenantId(row["tenant_id"]),
        ambiguity_attempt_id=AmbiguityAttemptId(row["ambiguity_attempt_id"]),
        ambiguity_case_id=AmbiguityCaseId(row["ambiguity_case_id"]),
        request_digest=row["request_digest"],
        result=AmbiguityEffectResult.model_validate_json(json.dumps(row["result_json"])),
        recorded_at=row["recorded_at"],
    )


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
