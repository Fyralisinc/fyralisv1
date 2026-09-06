from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from fyralis.entity_resolution.api import (
    CandidateGenerator,
    ExplainableExactBinder,
    ExtractionReader,
)
from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    IdentityLifecycleCommandConflict,
    IdentityLifecycleConflict,
)
from fyralis.entity_resolution.payload import (
    alias_assertion_decision_id_for,
    alias_assertion_id_for,
    canonical_name_selection_id_for,
    identity_constraint_id_for,
    identity_lifecycle_request_digest,
    identity_reconsideration_id_for,
    source_identifier_observation_id_for,
)
from fyralis.entity_resolution.types import (
    AliasAssertion,
    AliasAssertionDecision,
    AliasAssertionDecisionId,
    AliasAssertionId,
    AliasAssertionOutcome,
    AliasAssertionStatus,
    BindMentionObservationRequest,
    CandidateGeneratorKind,
    CandidateSet,
    CandidateSetId,
    CanonicalNameSelection,
    DecideAliasAssertionRequest,
    DirectIdentityImpact,
    GenerateCandidatesRequest,
    IdentityConstraint,
    IdentityConstraintId,
    IdentityConstraintKind,
    IdentityDependencyKind,
    IdentityDependentKind,
    IdentityReconsideration,
    ObserveSourceIdentifierRequest,
    ProposeAliasAssertionRequest,
    ReassignSourceIdentifierRequest,
    ReconsiderIdentityDependencyRequest,
    RecordIdentityConstraintRequest,
    RecordIdentityDependencyRequest,
    SelectCanonicalNameRequest,
    SourceIdentifierObservation,
    SourceIdentifierObservationId,
    SourceIdentifierReassignment,
    SourceIdentifierVerification,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import (
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.objects import (
    ObjectAliasStatus,
    ObjectMutationResult,
    ObjectRegistry,
    ReassignSourceReferenceRequest,
    SetAliasStatusRequest,
    SetCanonicalNameRequest,
    SourceReferenceInput,
    normalize_alias,
)

ConnectionFactory = Callable[[], Connection[Any]]
_OBJECT_RESULT_ADAPTER = TypeAdapter(ObjectMutationResult)
_IMPACT_ADAPTER = TypeAdapter(DirectIdentityImpact)


class PostgresIdentityLifecycleStore:
    """Evidence-gated, append-only ER7 lifecycle and direct-dependency ledger."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._clock = clock or SystemClock()

    def propose_alias(
        self, request: ProposeAliasAssertionRequest, command_id: str
    ) -> AliasAssertion:
        _validate_command_id(command_id)
        self._require_observation(
            request.tenant_id,
            request.observation_id,
            request.evidence_id,
            request.principal,
        )
        request_digest = identity_lifecycle_request_digest(request)
        assertion_id = alias_assertion_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-alias-proposal:{request.tenant_id}:{command_id}")
            row = _alias_assertion_for_command(cursor, request.tenant_id, command_id)
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "alias proposal command replay changed its request"
                    )
                return _row_to_alias_assertion(row)
            cursor.execute(
                """
                INSERT INTO entity_resolution.alias_assertions (
                    tenant_id, alias_assertion_id, evidence_id, observation_id,
                    object_id, alias, normalized_alias, command_id, request_digest,
                    proposed_by, proposed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(assertion_id),
                    str(request.evidence_id),
                    str(request.observation_id),
                    str(request.object_id),
                    request.alias,
                    normalize_alias(request.alias),
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            row = _alias_assertion_row(cursor, request.tenant_id, assertion_id)
            if row is None:
                raise RuntimeError("alias assertion disappeared after insert")
            return _row_to_alias_assertion(row)

    def get_alias_assertion(
        self,
        tenant_id: TenantId,
        assertion_id: AliasAssertionId,
        principal: PrincipalContext,
    ) -> AliasAssertion | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _alias_assertion_row(cursor, tenant_id, assertion_id)
            if row is None or not self._visible(row, principal):
                return None
            return _row_to_alias_assertion(row)

    def record_alias_decision(
        self, request: DecideAliasAssertionRequest, command_id: str
    ) -> AliasAssertionDecision:
        assertion = self.get_alias_assertion(
            request.tenant_id, request.alias_assertion_id, request.principal
        )
        if assertion is None:
            raise EvidenceNotAccessible("alias assertion is absent or its Evidence is not visible")
        request_digest = identity_lifecycle_request_digest(request)
        decision_id = alias_assertion_decision_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-alias-decision:{request.tenant_id}:{request.alias_assertion_id}",
            )
            replay = _alias_decision_for_command(cursor, request.tenant_id, command_id)
            if replay is not None:
                if replay["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "alias decision command replay changed its request"
                    )
                return _row_to_alias_decision(replay)
            current = _current_alias_decision(cursor, request.tenant_id, request.alias_assertion_id)
            current_status = (
                AliasAssertionStatus.PROPOSED
                if current is None
                else AliasAssertionStatus(current["status"])
            )
            if current_status != request.expected_current_status:
                raise IdentityLifecycleConflict("alias assertion current status changed")
            cursor.execute(
                """
                INSERT INTO entity_resolution.alias_assertion_decisions (
                    tenant_id, alias_assertion_decision_id, alias_assertion_id,
                    status, supersedes_decision_id, reviewer_note, command_id,
                    request_digest, decided_by, decided_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(decision_id),
                    str(request.alias_assertion_id),
                    request.status.value,
                    None if current is None else current["alias_assertion_decision_id"],
                    request.reviewer_note,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            row = _alias_decision_row(cursor, request.tenant_id, decision_id)
            if row is None:
                raise RuntimeError("alias assertion decision disappeared after insert")
            return _row_to_alias_decision(row)

    def alias_effect(
        self,
        tenant_id: TenantId,
        decision_id: AliasAssertionDecisionId,
        principal: PrincipalContext,
    ) -> tuple[str, ObjectMutationResult] | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT effect.*, assertion.evidence_id
                FROM entity_resolution.alias_assertion_effects AS effect
                JOIN entity_resolution.alias_assertion_decisions AS decision
                  ON decision.tenant_id = effect.tenant_id
                 AND decision.alias_assertion_decision_id = effect.alias_assertion_decision_id
                JOIN entity_resolution.alias_assertions AS assertion
                  ON assertion.tenant_id = decision.tenant_id
                 AND assertion.alias_assertion_id = decision.alias_assertion_id
                WHERE effect.tenant_id = %s
                  AND effect.alias_assertion_decision_id = %s
                """,
                (str(tenant_id), str(decision_id)),
            )
            row = cursor.fetchone()
            if row is None or not self._visible(row, principal):
                return None
            return row["object_command_id"], _object_result(row["object_result_json"])

    def record_alias_effect(
        self,
        decision: AliasAssertionDecision,
        object_command_id: str,
        result: ObjectMutationResult,
    ) -> None:
        digest = _digest(
            {
                "decision_id": str(decision.alias_assertion_decision_id),
                "object_command_id": object_command_id,
                "result": result.model_dump(mode="json"),
            }
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-alias-effect:{decision.tenant_id}:{decision.alias_assertion_decision_id}",
            )
            cursor.execute(
                """
                SELECT request_digest
                FROM entity_resolution.alias_assertion_effects
                WHERE tenant_id = %s AND alias_assertion_decision_id = %s
                """,
                (str(decision.tenant_id), str(decision.alias_assertion_decision_id)),
            )
            row = cursor.fetchone()
            if row is not None:
                if row["request_digest"] != digest:
                    raise IdentityLifecycleCommandConflict("alias effect replay changed its result")
                return
            cursor.execute(
                """
                INSERT INTO entity_resolution.alias_assertion_effects (
                    tenant_id, alias_assertion_decision_id, object_command_id,
                    object_result_json, request_digest, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(decision.tenant_id),
                    str(decision.alias_assertion_decision_id),
                    object_command_id,
                    Jsonb(result.model_dump(mode="json")),
                    digest,
                    self._clock.now(),
                ),
            )

    def observe_source_identifier(
        self, request: ObserveSourceIdentifierRequest, command_id: str
    ) -> SourceIdentifierObservation:
        observation = self._require_observation(
            request.tenant_id,
            request.observation_id,
            request.evidence_id,
            request.principal,
        )
        reference = _native_reference(observation)
        request_digest = identity_lifecycle_request_digest(request)
        source_observation_id = source_identifier_observation_id_for(
            str(request.tenant_id), command_id
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-source-observation:{request.tenant_id}:{command_id}")
            row = _source_observation_for_command(cursor, request.tenant_id, command_id)
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "source observation command replay changed its request"
                    )
                return _row_to_source_observation(row)
            cursor.execute(
                """
                INSERT INTO entity_resolution.source_identifier_observations (
                    tenant_id, source_identifier_observation_id, evidence_id,
                    observation_id, object_id, source_instance_id, reference_namespace,
                    reference_value, verification, valid_from, valid_to, reviewer_note,
                    command_id, request_digest, observed_by, observed_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(source_observation_id),
                    str(request.evidence_id),
                    str(request.observation_id),
                    str(request.object_id),
                    str(reference.source_instance_id),
                    reference.namespace,
                    reference.value,
                    request.verification.value,
                    request.valid_from,
                    request.valid_to,
                    request.reviewer_note,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            row = _source_observation_row(cursor, request.tenant_id, source_observation_id)
            if row is None:
                raise RuntimeError("source identifier observation disappeared after insert")
            return _row_to_source_observation(row)

    def get_source_identifier_observation(
        self,
        tenant_id: TenantId,
        observation_id: SourceIdentifierObservationId,
        principal: PrincipalContext,
    ) -> SourceIdentifierObservation | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _source_observation_row(cursor, tenant_id, observation_id)
            if row is None or not self._visible(row, principal):
                return None
            return _row_to_source_observation(row)

    def source_effect(
        self,
        tenant_id: TenantId,
        observation_id: SourceIdentifierObservationId,
        principal: PrincipalContext,
    ) -> tuple[str, str, ObjectMutationResult] | None:
        source_observation = self.get_source_identifier_observation(
            tenant_id, observation_id, principal
        )
        if source_observation is None:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM entity_resolution.source_identifier_effects
                WHERE tenant_id = %s AND source_identifier_observation_id = %s
                """,
                (str(tenant_id), str(observation_id)),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return (
                row["expected_current_source_reference_id"],
                row["object_command_id"],
                _object_result(row["object_result_json"]),
            )

    def record_source_effect(
        self,
        observation: SourceIdentifierObservation,
        expected_current_source_reference_id: str,
        object_command_id: str,
        result: ObjectMutationResult,
    ) -> None:
        digest = _digest(
            {
                "observation_id": str(observation.source_identifier_observation_id),
                "expected": expected_current_source_reference_id,
                "object_command_id": object_command_id,
                "result": result.model_dump(mode="json"),
            }
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                "er-source-effect:"
                f"{observation.tenant_id}:{observation.source_identifier_observation_id}",
            )
            cursor.execute(
                """
                SELECT request_digest FROM entity_resolution.source_identifier_effects
                WHERE tenant_id = %s AND source_identifier_observation_id = %s
                """,
                (
                    str(observation.tenant_id),
                    str(observation.source_identifier_observation_id),
                ),
            )
            row = cursor.fetchone()
            if row is not None:
                if row["request_digest"] != digest:
                    raise IdentityLifecycleCommandConflict(
                        "source effect replay changed its result"
                    )
                return
            cursor.execute(
                """
                INSERT INTO entity_resolution.source_identifier_effects (
                    tenant_id, source_identifier_observation_id,
                    expected_current_source_reference_id, object_command_id,
                    object_result_json, request_digest, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(observation.tenant_id),
                    str(observation.source_identifier_observation_id),
                    expected_current_source_reference_id,
                    object_command_id,
                    Jsonb(result.model_dump(mode="json")),
                    digest,
                    self._clock.now(),
                ),
            )

    def record_constraint(
        self, request: RecordIdentityConstraintRequest, command_id: str
    ) -> IdentityConstraint:
        self._require_observation(
            request.tenant_id,
            request.observation_id,
            request.evidence_id,
            request.principal,
        )
        request_digest = identity_lifecycle_request_digest(request)
        constraint_id = identity_constraint_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"er-constraint:{request.tenant_id}:{request.observation_id}:{request.object_id}",
            )
            row = _constraint_for_command(cursor, request.tenant_id, command_id)
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "identity constraint command replay changed its request"
                    )
                return _row_to_constraint(row)
            if request.supersedes_constraint_id is not None:
                prior = _constraint_row(cursor, request.tenant_id, request.supersedes_constraint_id)
                if prior is None:
                    raise IdentityLifecycleConflict("superseded identity constraint is absent")
                if prior["observation_id"] != str(request.observation_id) or prior[
                    "object_id"
                ] != str(request.object_id):
                    raise IdentityLifecycleConflict(
                        "identity constraints may supersede only the same local pair"
                    )
                cursor.execute(
                    """
                    SELECT 1 FROM entity_resolution.identity_review_constraints
                    WHERE tenant_id = %s AND supersedes_constraint_id = %s
                    """,
                    (str(request.tenant_id), str(request.supersedes_constraint_id)),
                )
                if cursor.fetchone() is not None:
                    raise IdentityLifecycleConflict("identity constraint is already superseded")
            else:
                cursor.execute(
                    """
                    SELECT 1 FROM entity_resolution.current_identity_review_constraints
                    WHERE tenant_id = %s AND observation_id = %s AND object_id = %s
                    """,
                    (
                        str(request.tenant_id),
                        str(request.observation_id),
                        str(request.object_id),
                    ),
                )
                if cursor.fetchone() is not None:
                    raise IdentityLifecycleConflict(
                        "current identity constraint must be explicitly superseded"
                    )
            cursor.execute(
                """
                INSERT INTO entity_resolution.identity_review_constraints (
                    tenant_id, identity_constraint_id, evidence_id, observation_id,
                    object_id, constraint_kind, supersedes_constraint_id, reviewer_note,
                    command_id, request_digest, recorded_by, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(constraint_id),
                    str(request.evidence_id),
                    str(request.observation_id),
                    str(request.object_id),
                    request.constraint_kind.value,
                    None
                    if request.supersedes_constraint_id is None
                    else str(request.supersedes_constraint_id),
                    request.reviewer_note,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            row = _constraint_row(cursor, request.tenant_id, constraint_id)
            if row is None:
                raise RuntimeError("identity constraint disappeared after insert")
            return _row_to_constraint(row)

    def constraints_for_observation(
        self,
        tenant_id: TenantId,
        observation_id: str,
        principal: PrincipalContext,
    ) -> tuple[IdentityConstraint, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT mention_text, evidence_id
                FROM entity_resolution.mention_observations
                WHERE tenant_id = %s AND observation_id = %s
                """,
                (str(tenant_id), observation_id),
            )
            observation_row = cursor.fetchone()
            if observation_row is None:
                return ()
            cursor.execute(
                """
                SELECT * FROM entity_resolution.current_identity_review_constraints
                WHERE tenant_id = %s AND observation_id = %s
                ORDER BY object_id, identity_constraint_id
                """,
                (str(tenant_id), observation_id),
            )
            constraints = [
                _row_to_constraint(row)
                for row in cursor.fetchall()
                if self._visible(row, principal)
            ]
            cursor.execute(
                """
                SELECT alias.object_id, decision.alias_decision_id,
                       decision.command_id, decision.status, decision.decided_at
                FROM objects.object_aliases AS alias
                JOIN LATERAL (
                    SELECT status_decision.*
                    FROM objects.object_alias_decisions AS status_decision
                    WHERE status_decision.tenant_id = alias.tenant_id
                      AND status_decision.alias_id = alias.alias_id
                    ORDER BY status_decision.object_registry_version DESC,
                             status_decision.alias_decision_id DESC
                    LIMIT 1
                ) AS decision ON decision.status IN ('rejected', 'superseded')
                WHERE alias.tenant_id = %s
                  AND alias.normalized_alias = %s
                ORDER BY alias.object_id, decision.alias_decision_id
                """,
                (str(tenant_id), normalize_alias(observation_row["mention_text"])),
            )
            constraints.extend(
                IdentityConstraint(
                    identity_constraint_id=IdentityConstraintId(row["alias_decision_id"]),
                    tenant_id=tenant_id,
                    evidence_id=EvidenceId(observation_row["evidence_id"]),
                    observation_id=_mention_observation_id(observation_id),
                    object_id=ObjectId(row["object_id"]),
                    constraint_kind=IdentityConstraintKind.CANNOT_LINK,
                    command_id=row["command_id"],
                    request_digest=_digest(
                        {
                            "alias_decision_id": row["alias_decision_id"],
                            "status": row["status"],
                        }
                    ),
                    recorded_by=PrincipalId("canonical-alias-policy"),
                    recorded_at=row["decided_at"],
                )
                for row in cursor.fetchall()
            )
            return tuple(
                sorted(
                    constraints,
                    key=lambda item: (str(item.object_id), str(item.identity_constraint_id)),
                )
            )

    def record_canonical_name_selection(
        self, request: SelectCanonicalNameRequest, command_id: str
    ) -> tuple[str, datetime]:
        self._require_observation(
            request.tenant_id,
            request.observation_id,
            request.evidence_id,
            request.principal,
        )
        request_digest = identity_lifecycle_request_digest(request)
        selection_id = canonical_name_selection_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-canonical-name:{request.tenant_id}:{command_id}")
            cursor.execute(
                """
                SELECT * FROM entity_resolution.canonical_name_selections
                WHERE tenant_id = %s AND command_id = %s
                """,
                (str(request.tenant_id), command_id),
            )
            row = cursor.fetchone()
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "canonical-name command replay changed its request"
                    )
                return row["canonical_name_selection_id"], row["selected_at"]
            cursor.execute(
                """
                INSERT INTO entity_resolution.canonical_name_selections (
                    tenant_id, canonical_name_selection_id, evidence_id, observation_id,
                    object_id, canonical_name, normalized_name, command_id, request_digest,
                    selected_by, selected_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(selection_id),
                    str(request.evidence_id),
                    str(request.observation_id),
                    str(request.object_id),
                    request.canonical_name,
                    normalize_alias(request.canonical_name),
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            return str(selection_id), now

    def canonical_name_effect(
        self,
        tenant_id: TenantId,
        selection_id: str,
        principal: PrincipalContext,
    ) -> tuple[str, ObjectMutationResult] | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT effect.*, selection.evidence_id
                FROM entity_resolution.canonical_name_selection_effects AS effect
                JOIN entity_resolution.canonical_name_selections AS selection
                  ON selection.tenant_id = effect.tenant_id
                 AND selection.canonical_name_selection_id = effect.canonical_name_selection_id
                WHERE effect.tenant_id = %s AND effect.canonical_name_selection_id = %s
                """,
                (str(tenant_id), selection_id),
            )
            row = cursor.fetchone()
            if row is None or not self._visible(row, principal):
                return None
            return row["object_command_id"], _object_result(row["object_result_json"])

    def record_canonical_name_effect(
        self,
        tenant_id: TenantId,
        selection_id: str,
        object_command_id: str,
        result: ObjectMutationResult,
    ) -> None:
        digest = _digest(
            {
                "selection_id": selection_id,
                "object_command_id": object_command_id,
                "result": result.model_dump(mode="json"),
            }
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-canonical-effect:{tenant_id}:{selection_id}")
            cursor.execute(
                """
                SELECT request_digest
                FROM entity_resolution.canonical_name_selection_effects
                WHERE tenant_id = %s AND canonical_name_selection_id = %s
                """,
                (str(tenant_id), selection_id),
            )
            row = cursor.fetchone()
            if row is not None:
                if row["request_digest"] != digest:
                    raise IdentityLifecycleCommandConflict(
                        "canonical-name effect replay changed its result"
                    )
                return
            cursor.execute(
                """
                INSERT INTO entity_resolution.canonical_name_selection_effects (
                    tenant_id, canonical_name_selection_id, object_command_id,
                    object_result_json, request_digest, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(tenant_id),
                    selection_id,
                    object_command_id,
                    Jsonb(result.model_dump(mode="json")),
                    digest,
                    self._clock.now(),
                ),
            )

    def record_candidate_dependencies(
        self,
        candidate_set: CandidateSet,
        constraints: tuple[IdentityConstraint, ...],
    ) -> None:
        requests: set[tuple[IdentityDependencyKind, str]] = set()
        initial_matches: set[tuple[str, str]] = set()
        for candidate in candidate_set.candidates:
            for generator in candidate.generator_evidence:
                if generator.generator_kind in {
                    CandidateGeneratorKind.INITIAL_SURNAME,
                    CandidateGeneratorKind.INITIALS_ABBREVIATION,
                }:
                    initial_matches.update(
                        (str(candidate.object_id), normalize_alias(value))
                        for value in generator.matched_values
                    )
                dependency_kind = _generator_dependency_kind(generator.generator_kind)
                if dependency_kind is None:
                    continue
                requests.update(
                    (dependency_kind, identity_id) for identity_id in generator.matched_identity_ids
                )
        requests.update(
            (IdentityDependencyKind.REVIEW_CONSTRAINT, str(item.identity_constraint_id))
            for item in constraints
        )
        if not requests and not initial_matches:
            return
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            for object_id, normalized_value in sorted(initial_matches):
                cursor.execute(
                    """
                    SELECT alias_id
                    FROM objects.current_object_aliases
                    WHERE tenant_id = %s AND object_id = %s AND normalized_alias = %s
                    """,
                    (str(candidate_set.tenant_id), object_id, normalized_value),
                )
                requests.update(
                    (IdentityDependencyKind.ALIAS, row["alias_id"]) for row in cursor.fetchall()
                )
                cursor.execute(
                    """
                    SELECT 1 FROM objects.objects
                    WHERE tenant_id = %s AND object_id = %s AND normalized_name = %s
                    """,
                    (str(candidate_set.tenant_id), object_id, normalized_value),
                )
                if cursor.fetchone() is not None:
                    requests.add((IdentityDependencyKind.CANONICAL_NAME, object_id))
            records = tuple(
                RecordIdentityDependencyRequest(
                    tenant_id=candidate_set.tenant_id,
                    dependency_kind=kind,
                    dependency_id=dependency_id,
                    dependent_kind=IdentityDependentKind.CANDIDATE_SET,
                    dependent_id=str(candidate_set.candidate_set_id),
                    observation_id=candidate_set.observation_id,
                    evidence_id=candidate_set.evidence_id,
                )
                for kind, dependency_id in sorted(
                    requests, key=lambda item: (item[0].value, item[1])
                )
            )
            for record in records:
                cursor.execute(
                    """
                    INSERT INTO entity_resolution.direct_identity_dependencies (
                        tenant_id, dependency_kind, dependency_id, dependent_kind,
                        dependent_id, observation_id, evidence_id, recorded_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        str(record.tenant_id),
                        record.dependency_kind.value,
                        record.dependency_id,
                        record.dependent_kind.value,
                        record.dependent_id,
                        str(record.observation_id),
                        str(record.evidence_id),
                        self._clock.now(),
                    ),
                )

    def direct_impact(
        self,
        tenant_id: TenantId,
        dependency_kind: IdentityDependencyKind,
        dependency_id: str,
        principal: PrincipalContext,
    ) -> DirectIdentityImpact:
        if principal.tenant_id != tenant_id:
            raise EvidenceNotAccessible("identity dependency lookup cannot cross tenants")
        candidate_ids: set[str] = set()
        observation_ids: set[str] = set()
        review_ids: set[str] = set()
        binding_ids: set[str] = set()
        provisional_ids: set[str] = set()
        operation_ids: set[str] = set()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT dependency.*
                FROM entity_resolution.direct_identity_dependencies AS dependency
                LEFT JOIN entity_resolution.candidate_sets AS candidate_set
                  ON candidate_set.tenant_id = dependency.tenant_id
                 AND candidate_set.candidate_set_id = dependency.dependent_id
                 AND dependency.dependent_kind = 'candidate_set'
                WHERE dependency.tenant_id = %s
                  AND dependency.dependency_kind = %s
                  AND dependency.dependency_id = %s
                  AND (
                      dependency.dependent_kind <> 'candidate_set'
                      OR NOT EXISTS (
                          SELECT 1
                          FROM entity_resolution.candidate_sets AS successor
                          WHERE successor.tenant_id = candidate_set.tenant_id
                            AND successor.observation_id = candidate_set.observation_id
                            AND (successor.recorded_at, successor.candidate_set_id) >
                                (candidate_set.recorded_at, candidate_set.candidate_set_id)
                      )
                  )
                ORDER BY dependency.dependent_kind, dependency.dependent_id
                """,
                (str(tenant_id), dependency_kind.value, dependency_id),
            )
            for row in cursor.fetchall():
                if not self._visible(row, principal):
                    continue
                observation_ids.add(row["observation_id"])
                if row["dependent_kind"] == IdentityDependentKind.CANDIDATE_SET.value:
                    candidate_ids.add(row["dependent_id"])
            if candidate_ids:
                cursor.execute(
                    """
                    SELECT review_case_id, candidate_set_id, evidence_id, observation_id
                    FROM entity_resolution.review_cases
                    WHERE tenant_id = %s AND candidate_set_id = ANY(%s)
                    """,
                    (str(tenant_id), sorted(candidate_ids)),
                )
                for row in cursor.fetchall():
                    if self._visible(row, principal):
                        review_ids.add(row["review_case_id"])
                        observation_ids.add(row["observation_id"])
            binding_rows = self._direct_binding_rows(
                cursor, tenant_id, dependency_kind, dependency_id
            )
            for row in binding_rows:
                if not self._visible(row, principal):
                    continue
                binding_ids.add(row["binding_id"])
                if row["mention_observation_id"] is not None:
                    observation_ids.add(row["mention_observation_id"])
            if dependency_kind == IdentityDependencyKind.SOURCE_REFERENCE:
                cursor.execute(
                    """
                    SELECT provisional.provisional_identity_id, observation.observation_id,
                           observation.evidence_id
                    FROM objects.object_source_refs AS reference
                    JOIN entity_resolution.mention_observations AS observation
                      ON observation.tenant_id = reference.tenant_id
                     AND observation.native_source_instance_id = reference.source_instance_id
                     AND observation.native_reference_namespace = reference.reference_namespace
                     AND observation.native_reference_value = reference.reference_value
                    JOIN entity_resolution.provisional_identity_observations AS support
                      ON support.tenant_id = observation.tenant_id
                     AND support.observation_id = observation.observation_id
                    JOIN entity_resolution.provisional_identities AS provisional
                      ON provisional.tenant_id = support.tenant_id
                     AND provisional.provisional_identity_id = support.provisional_identity_id
                    WHERE reference.tenant_id = %s AND reference.source_reference_id = %s
                    """,
                    (str(tenant_id), dependency_id),
                )
                for row in cursor.fetchall():
                    if self._visible(row, principal):
                        provisional_ids.add(row["provisional_identity_id"])
                        observation_ids.add(row["observation_id"])
            if dependency_kind == IdentityDependencyKind.PROMOTION:
                cursor.execute(
                    """
                    SELECT operation.resolution_operation_id,
                           operation.source_provisional_identity_id,
                           provisional.observation_id, provisional.evidence_id,
                           provisional.candidate_set_id, decision.review_case_id
                    FROM entity_resolution.provisional_resolution_operations AS operation
                    JOIN entity_resolution.provisional_identities AS provisional
                      ON provisional.tenant_id = operation.tenant_id
                     AND provisional.provisional_identity_id =
                         operation.source_provisional_identity_id
                    LEFT JOIN entity_resolution.review_decisions AS decision
                      ON decision.tenant_id = operation.tenant_id
                     AND decision.review_decision_id = operation.review_decision_id
                    WHERE operation.tenant_id = %s
                      AND operation.resolution_operation_id = %s
                    """,
                    (str(tenant_id), dependency_id),
                )
                for row in cursor.fetchall():
                    if self._visible(row, principal):
                        operation_ids.add(row["resolution_operation_id"])
                        provisional_ids.add(row["source_provisional_identity_id"])
                        observation_ids.add(row["observation_id"])
                        candidate_ids.add(row["candidate_set_id"])
                        if row["review_case_id"] is not None:
                            review_ids.add(row["review_case_id"])
                cursor.execute(
                    """
                    SELECT effect.object_result_json -> 'binding' ->> 'binding_id' AS binding_id,
                           effect.object_result_json -> 'binding' ->> 'mention_observation_id'
                               AS mention_observation_id,
                           effect.object_result_json -> 'binding' ->> 'evidence_id' AS evidence_id
                    FROM entity_resolution.provisional_resolution_effects AS effect
                    WHERE effect.tenant_id = %s
                      AND effect.resolution_operation_id = %s
                      AND effect.effect_kind = 'binding'
                    ORDER BY effect.effect_key
                    """,
                    (str(tenant_id), dependency_id),
                )
                for row in cursor.fetchall():
                    if row["binding_id"] is not None and self._visible(
                        {"tenant_id": str(tenant_id), "evidence_id": row["evidence_id"]},
                        principal,
                    ):
                        binding_ids.add(row["binding_id"])
                        if row["mention_observation_id"] is not None:
                            observation_ids.add(row["mention_observation_id"])
        return DirectIdentityImpact(
            tenant_id=tenant_id,
            dependency_kind=dependency_kind,
            dependency_id=dependency_id,
            candidate_set_ids=tuple(CandidateSetId(value) for value in sorted(candidate_ids)),
            observation_ids=tuple(
                _mention_observation_id(value) for value in sorted(observation_ids)
            ),
            review_case_ids=tuple(_review_case_id(value) for value in sorted(review_ids)),
            binding_ids=tuple(sorted(binding_ids)),
            provisional_identity_ids=tuple(
                _provisional_identity_id(value) for value in sorted(provisional_ids)
            ),
            resolution_operation_ids=tuple(sorted(operation_ids)),
        )

    def binding_reconsideration_inputs(
        self,
        tenant_id: TenantId,
        dependency_kind: IdentityDependencyKind,
        dependency_id: str,
        principal: PrincipalContext,
    ) -> tuple[tuple[str, str], ...]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            rows = self._direct_binding_rows(cursor, tenant_id, dependency_kind, dependency_id)
            return tuple(
                (row["mention_observation_id"], row["binding_id"])
                for row in rows
                if row["mention_observation_id"] is not None and self._visible(row, principal)
            )

    def reconsideration_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> IdentityReconsideration | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM entity_resolution.identity_reconsiderations
                WHERE tenant_id = %s AND command_id = %s
                """,
                (str(tenant_id), command_id),
            )
            row = cursor.fetchone()
            return None if row is None else _row_to_reconsideration(row)

    def record_reconsideration(
        self,
        request: ReconsiderIdentityDependencyRequest,
        impact: DirectIdentityImpact,
        candidate_set_ids: tuple[CandidateSetId, ...],
        binding_ids: tuple[str, ...],
        command_id: str,
    ) -> IdentityReconsideration:
        request_digest = identity_lifecycle_request_digest(request)
        reconsideration_id = identity_reconsideration_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        candidate_values = tuple(sorted(set(candidate_set_ids), key=str))
        binding_values = tuple(sorted(set(binding_ids)))
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"er-reconsider:{request.tenant_id}:{command_id}")
            cursor.execute(
                """
                SELECT * FROM entity_resolution.identity_reconsiderations
                WHERE tenant_id = %s AND command_id = %s
                """,
                (str(request.tenant_id), command_id),
            )
            row = cursor.fetchone()
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise IdentityLifecycleCommandConflict(
                        "reconsideration command replay changed its request"
                    )
                return _row_to_reconsideration(row)
            cursor.execute(
                """
                INSERT INTO entity_resolution.identity_reconsiderations (
                    tenant_id, identity_reconsideration_id, dependency_kind,
                    dependency_id, impact_json, replacement_candidate_set_ids,
                    replacement_binding_ids, command_id, request_digest,
                    reconsidered_by, reconsidered_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(reconsideration_id),
                    request.dependency_kind.value,
                    request.dependency_id,
                    Jsonb(impact.model_dump(mode="json")),
                    [str(value) for value in candidate_values],
                    list(binding_values),
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    now,
                ),
            )
            cursor.execute(
                """
                SELECT * FROM entity_resolution.identity_reconsiderations
                WHERE tenant_id = %s AND identity_reconsideration_id = %s
                """,
                (str(request.tenant_id), str(reconsideration_id)),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("identity reconsideration disappeared after insert")
            return _row_to_reconsideration(row)

    def _direct_binding_rows(
        self,
        cursor: Any,
        tenant_id: TenantId,
        dependency_kind: IdentityDependencyKind,
        dependency_id: str,
    ) -> tuple[dict[str, Any], ...]:
        predicate = "FALSE"
        values: list[object] = [str(tenant_id)]
        if dependency_kind == IdentityDependencyKind.ALIAS:
            predicate = "%s = ANY(decision.matched_alias_ids)"
            values.append(dependency_id)
        elif dependency_kind == IdentityDependencyKind.SOURCE_REFERENCE:
            predicate = "decision.matched_source_reference_id = %s"
            values.append(dependency_id)
        elif dependency_kind == IdentityDependencyKind.CANONICAL_NAME:
            predicate = "binding_object.object_id = %s AND decision.resolution_basis IN (%s, %s)"
            values.extend([dependency_id, "canonical_name", "mixed_name_alias"])
        cursor.execute(
            f"""
            SELECT decision.tenant_id, decision.binding_id, decision.mention_observation_id,
                   decision.evidence_id
            FROM objects.current_evidence_bindings AS current
            JOIN objects.evidence_binding_decisions AS decision
              ON decision.tenant_id = current.tenant_id
             AND decision.binding_id = current.binding_id
            LEFT JOIN objects.evidence_binding_objects AS binding_object
              ON binding_object.tenant_id = decision.tenant_id
             AND binding_object.binding_id = decision.binding_id
            WHERE decision.tenant_id = %s AND ({predicate})
            ORDER BY decision.binding_id
            """,
            values,
        )
        return tuple(cursor.fetchall())

    def _require_observation(
        self,
        tenant_id: TenantId,
        observation_id: str,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> dict[str, Any]:
        if principal.tenant_id != tenant_id:
            raise EvidenceNotAccessible("identity lifecycle cannot cross tenants")
        if self._evidence_reader.get(tenant_id, evidence_id, principal) is None:
            raise EvidenceNotAccessible("identity lifecycle Evidence is not visible")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM entity_resolution.mention_observations
                WHERE tenant_id = %s AND observation_id = %s AND evidence_id = %s
                """,
                (str(tenant_id), str(observation_id), str(evidence_id)),
            )
            row = cursor.fetchone()
            if row is None:
                raise IdentityLifecycleConflict(
                    "identity lifecycle observation is absent or belongs to other Evidence"
                )
            return row

    def _visible(self, row: dict[str, Any], principal: PrincipalContext) -> bool:
        return (
            self._evidence_reader.get(
                TenantId(row["tenant_id"]), EvidenceId(row["evidence_id"]), principal
            )
            is not None
        )


class IdentityLifecycleService:
    """Coordinates ER evidence/review authority through public Object commands."""

    def __init__(
        self,
        store: PostgresIdentityLifecycleStore,
        extraction_reader: ExtractionReader,
        objects: ObjectRegistry,
        *,
        candidate_generator: CandidateGenerator | None = None,
        exact_binder: ExplainableExactBinder | None = None,
    ) -> None:
        self._store = store
        self._extraction_reader = extraction_reader
        self._objects = objects
        self._candidate_generator = candidate_generator
        self._exact_binder = exact_binder

    def propose_alias(
        self, request: ProposeAliasAssertionRequest, command_id: str
    ) -> AliasAssertion:
        self._require_object_for_observation(
            request.tenant_id,
            request.object_id,
            str(request.observation_id),
            request.principal,
        )
        return self._store.propose_alias(request, command_id)

    def decide_alias(
        self, request: DecideAliasAssertionRequest, command_id: str
    ) -> AliasAssertionOutcome:
        decision = self._store.record_alias_decision(request, command_id)
        assertion = self._store.get_alias_assertion(
            request.tenant_id, request.alias_assertion_id, request.principal
        )
        if assertion is None:
            raise EvidenceNotAccessible("alias assertion Evidence is no longer visible")
        object_command_id = f"identity-alias-{decision.alias_assertion_decision_id}"
        existing_effect = self._store.alias_effect(
            request.tenant_id,
            decision.alias_assertion_decision_id,
            request.principal,
        )
        if existing_effect is None:
            status = {
                AliasAssertionStatus.APPROVED: ObjectAliasStatus.APPROVED,
                AliasAssertionStatus.REJECTED: ObjectAliasStatus.REJECTED,
                AliasAssertionStatus.SUPERSEDED: ObjectAliasStatus.SUPERSEDED,
            }[decision.status]
            result = self._objects.set_alias_status(
                SetAliasStatusRequest(
                    tenant_id=assertion.tenant_id,
                    object_id=assertion.object_id,
                    alias=assertion.alias,
                    status=status,
                    evidence_id=assertion.evidence_id,
                    provenance_id=str(decision.alias_assertion_decision_id),
                ),
                object_command_id,
            )
            self._store.record_alias_effect(decision, object_command_id, result)
        else:
            prior_command_id, result = existing_effect
            if prior_command_id != object_command_id:
                raise IdentityLifecycleCommandConflict("alias effect has another Object command")
        current = self._store.get_alias_assertion(
            request.tenant_id, request.alias_assertion_id, request.principal
        )
        if current is None:
            raise EvidenceNotAccessible("alias assertion Evidence is no longer visible")
        history = self._objects.identity_history(
            request.tenant_id, assertion.object_id, request.principal
        )
        if history is not None:
            matching_aliases = tuple(
                item
                for item in history.aliases
                if item.normalized_alias == assertion.normalized_alias
            )
            if matching_aliases:
                self._reconsider_if_configured(
                    request.tenant_id,
                    IdentityDependencyKind.ALIAS,
                    matching_aliases[-1].alias_id,
                    request.principal,
                    f"auto-reconsider-alias-{decision.alias_assertion_decision_id}",
                )
        return AliasAssertionOutcome(
            assertion=current,
            decision=decision,
            object_command_id=object_command_id,
            object_result=result,
        )

    def observe_source_identifier(
        self, request: ObserveSourceIdentifierRequest, command_id: str
    ) -> SourceIdentifierObservation:
        self._require_object_for_observation(
            request.tenant_id,
            request.object_id,
            str(request.observation_id),
            request.principal,
        )
        return self._store.observe_source_identifier(request, command_id)

    def reassign_source_identifier(
        self, request: ReassignSourceIdentifierRequest, command_id: str
    ) -> SourceIdentifierReassignment:
        _validate_command_id(command_id)
        observation = self._store.get_source_identifier_observation(
            request.tenant_id,
            request.source_identifier_observation_id,
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible(
                "source identifier observation is absent or its Evidence is not visible"
            )
        if observation.verification != SourceIdentifierVerification.VERIFIED:
            raise IdentityLifecycleConflict("only verified source identifiers may reassign")
        if observation.valid_from is None:
            raise IdentityLifecycleConflict(
                "source reassignment requires a source-proven valid_from"
            )
        object_command_id = (
            "identity-source-"
            + _digest(
                {
                    "tenant": str(request.tenant_id),
                    "command": command_id,
                }
            )[:32]
        )
        existing_effect = self._store.source_effect(
            request.tenant_id,
            request.source_identifier_observation_id,
            request.principal,
        )
        if existing_effect is None:
            result = self._objects.reassign_source_reference(
                ReassignSourceReferenceRequest(
                    tenant_id=request.tenant_id,
                    target_object_id=observation.object_id,
                    source_reference=observation.source_reference,
                    valid_from=observation.valid_from,
                    valid_to=observation.valid_to,
                    evidence_id=observation.evidence_id,
                    provenance_id=str(observation.source_identifier_observation_id),
                    expected_current_source_reference_id=(
                        request.expected_current_source_reference_id
                    ),
                ),
                object_command_id,
            )
            self._store.record_source_effect(
                observation,
                request.expected_current_source_reference_id,
                object_command_id,
                result,
            )
        else:
            expected, prior_command_id, result = existing_effect
            if (
                expected != request.expected_current_source_reference_id
                or prior_command_id != object_command_id
            ):
                raise IdentityLifecycleCommandConflict(
                    "source reassignment replay changed its request"
                )
        self._reconsider_if_configured(
            request.tenant_id,
            IdentityDependencyKind.SOURCE_REFERENCE,
            request.expected_current_source_reference_id,
            request.principal,
            f"auto-reconsider-source-{observation.source_identifier_observation_id}",
        )
        return SourceIdentifierReassignment(
            source_identifier_observation=observation,
            object_command_id=object_command_id,
            object_result=result,
        )

    def record_constraint(
        self, request: RecordIdentityConstraintRequest, command_id: str
    ) -> IdentityConstraint:
        self._require_object_for_observation(
            request.tenant_id,
            request.object_id,
            str(request.observation_id),
            request.principal,
        )
        constraint = self._store.record_constraint(request, command_id)
        if request.supersedes_constraint_id is not None:
            self._reconsider_if_configured(
                request.tenant_id,
                IdentityDependencyKind.REVIEW_CONSTRAINT,
                str(request.supersedes_constraint_id),
                request.principal,
                f"auto-reconsider-constraint-{constraint.identity_constraint_id}",
            )
        return constraint

    def select_canonical_name(
        self, request: SelectCanonicalNameRequest, command_id: str
    ) -> CanonicalNameSelection:
        self._require_object_for_observation(
            request.tenant_id,
            request.object_id,
            str(request.observation_id),
            request.principal,
        )
        prior_history = self._objects.identity_history(
            request.tenant_id, request.object_id, request.principal
        )
        prior_name_id = (
            None
            if prior_history is None or not prior_history.canonical_names
            else prior_history.canonical_names[-1].canonical_name_decision_id
        )
        selection_id, selected_at = self._store.record_canonical_name_selection(request, command_id)
        object_command_id = f"identity-canonical-name-{selection_id}"
        existing_effect = self._store.canonical_name_effect(
            request.tenant_id, selection_id, request.principal
        )
        if existing_effect is None:
            result = self._objects.set_canonical_name(
                SetCanonicalNameRequest(
                    tenant_id=request.tenant_id,
                    object_id=request.object_id,
                    canonical_name=request.canonical_name,
                    evidence_id=request.evidence_id,
                    provenance_id=selection_id,
                ),
                object_command_id,
            )
            self._store.record_canonical_name_effect(
                request.tenant_id, selection_id, object_command_id, result
            )
        else:
            prior_command_id, result = existing_effect
            if prior_command_id != object_command_id:
                raise IdentityLifecycleCommandConflict(
                    "canonical-name effect has another Object command"
                )
        selection = CanonicalNameSelection(
            canonical_name_selection_id=canonical_name_selection_id_for(
                str(request.tenant_id), command_id
            ),
            tenant_id=request.tenant_id,
            evidence_id=request.evidence_id,
            observation_id=request.observation_id,
            object_id=request.object_id,
            canonical_name=request.canonical_name,
            normalized_name=normalize_alias(request.canonical_name),
            command_id=command_id,
            request_digest=identity_lifecycle_request_digest(request),
            selected_by=request.principal.principal_id,
            selected_at=selected_at,
            object_command_id=object_command_id,
            object_result=result,
        )
        if prior_name_id is not None:
            self._reconsider_if_configured(
                request.tenant_id,
                IdentityDependencyKind.CANONICAL_NAME,
                prior_name_id,
                request.principal,
                f"auto-reconsider-name-{selection.canonical_name_selection_id}",
            )
        return selection

    def direct_impact(
        self,
        tenant_id: TenantId,
        dependency_kind: IdentityDependencyKind,
        dependency_id: str,
        principal: PrincipalContext,
    ) -> DirectIdentityImpact:
        return self._store.direct_impact(tenant_id, dependency_kind, dependency_id, principal)

    def reconsider(
        self,
        request: ReconsiderIdentityDependencyRequest,
        command_id: str,
    ) -> IdentityReconsideration:
        existing = self._store.reconsideration_for_command(
            request.tenant_id, command_id, request.principal
        )
        if existing is not None:
            if existing.request_digest != identity_lifecycle_request_digest(request):
                raise IdentityLifecycleCommandConflict(
                    "reconsideration command replay changed its request"
                )
            return existing
        if self._candidate_generator is None or self._exact_binder is None:
            raise IdentityLifecycleConflict(
                "reconsideration requires candidate and exact-binding services"
            )
        impact = self.direct_impact(
            request.tenant_id,
            request.dependency_kind,
            request.dependency_id,
            request.principal,
        )
        replacements: list[CandidateSetId] = []
        for observation_id in impact.observation_ids:
            candidate_set = self._candidate_generator.generate(
                GenerateCandidatesRequest(
                    tenant_id=request.tenant_id,
                    observation_id=str(observation_id),
                    principal=request.principal,
                    top_k=request.top_k,
                    object_scan_limit=request.object_scan_limit,
                ),
                f"{command_id}:candidates:{observation_id}",
            )
            replacements.append(candidate_set.candidate_set_id)
        binding_replacements: list[str] = []
        resolver_digest = _digest(
            {
                "dependency_kind": request.dependency_kind.value,
                "dependency_id": request.dependency_id,
                "resolver": "identity-reconsideration-exact-v1",
            }
        )
        for (
            binding_observation_id,
            current_binding_id,
        ) in self._store.binding_reconsideration_inputs(
            request.tenant_id,
            request.dependency_kind,
            request.dependency_id,
            request.principal,
        ):
            outcome = self._exact_binder.bind(
                BindMentionObservationRequest(
                    tenant_id=request.tenant_id,
                    observation_id=binding_observation_id,
                    resolver_version="identity-reconsideration-exact-v1",
                    resolver_configuration_digest=resolver_digest,
                    principal=request.principal,
                    expected_current_binding_id=current_binding_id,
                ),
                f"{command_id}:binding:{binding_observation_id}",
            )
            binding_replacements.append(outcome.binding.binding_id)
        return self._store.record_reconsideration(
            request,
            impact,
            tuple(replacements),
            tuple(binding_replacements),
            command_id,
        )

    def _reconsider_if_configured(
        self,
        tenant_id: TenantId,
        dependency_kind: IdentityDependencyKind,
        dependency_id: str,
        principal: PrincipalContext,
        command_id: str,
    ) -> None:
        if self._candidate_generator is None or self._exact_binder is None:
            return
        self.reconsider(
            ReconsiderIdentityDependencyRequest(
                tenant_id=tenant_id,
                dependency_kind=dependency_kind,
                dependency_id=dependency_id,
                principal=principal,
            ),
            command_id,
        )

    def _require_object_for_observation(
        self,
        tenant_id: TenantId,
        object_id: ObjectId,
        observation_id: str,
        principal: PrincipalContext,
    ) -> None:
        item = self._objects.get(tenant_id, object_id, principal)
        observation = self._extraction_reader.get_observation(tenant_id, observation_id, principal)
        if item is None:
            raise IdentityLifecycleConflict("identity lifecycle Object is absent")
        if observation is None:
            raise EvidenceNotAccessible(
                "identity lifecycle observation is absent or its Evidence is not visible"
            )
        if item.kind not in observation.candidate_kinds:
            raise IdentityLifecycleConflict(
                "identity lifecycle Object kind is outside the mention observation"
            )


def _validate_command_id(command_id: str) -> None:
    if not command_id.strip():
        raise ValueError("command_id cannot be blank")


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _alias_assertion_row(
    cursor: Any, tenant_id: TenantId, assertion_id: AliasAssertionId
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT assertion.*,
               decision.alias_assertion_decision_id AS current_decision_id,
               decision.status, decision.reviewer_note, decision.decided_by,
               decision.decided_at
        FROM entity_resolution.alias_assertions AS assertion
        LEFT JOIN entity_resolution.current_alias_assertion_decisions AS decision
          ON decision.tenant_id = assertion.tenant_id
         AND decision.alias_assertion_id = assertion.alias_assertion_id
        WHERE assertion.tenant_id = %s AND assertion.alias_assertion_id = %s
        """,
        (str(tenant_id), str(assertion_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _alias_assertion_for_command(
    cursor: Any, tenant_id: TenantId, command_id: str
) -> dict[str, Any] | None:
    cursor.execute(
        "SELECT alias_assertion_id FROM entity_resolution.alias_assertions "
        "WHERE tenant_id = %s AND command_id = %s",
        (str(tenant_id), command_id),
    )
    row = cursor.fetchone()
    return (
        None
        if row is None
        else _alias_assertion_row(cursor, tenant_id, AliasAssertionId(row["alias_assertion_id"]))
    )


def _row_to_alias_assertion(row: dict[str, Any]) -> AliasAssertion:
    return AliasAssertion(
        alias_assertion_id=AliasAssertionId(row["alias_assertion_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        observation_id=_mention_observation_id(row["observation_id"]),
        object_id=ObjectId(row["object_id"]),
        alias=row["alias"],
        normalized_alias=row["normalized_alias"],
        status=(
            AliasAssertionStatus.PROPOSED
            if row["status"] is None
            else AliasAssertionStatus(row["status"])
        ),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        proposed_by=PrincipalId(row["proposed_by"]),
        proposed_at=row["proposed_at"],
        current_decision_id=(
            None
            if row["current_decision_id"] is None
            else AliasAssertionDecisionId(row["current_decision_id"])
        ),
        reviewer_note=row["reviewer_note"],
        decided_by=None if row["decided_by"] is None else PrincipalId(row["decided_by"]),
        decided_at=row["decided_at"],
    )


def _alias_decision_row(
    cursor: Any, tenant_id: TenantId, decision_id: AliasAssertionDecisionId
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.alias_assertion_decisions
        WHERE tenant_id = %s AND alias_assertion_decision_id = %s
        """,
        (str(tenant_id), str(decision_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _alias_decision_for_command(
    cursor: Any, tenant_id: TenantId, command_id: str
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.alias_assertion_decisions
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _current_alias_decision(
    cursor: Any, tenant_id: TenantId, assertion_id: AliasAssertionId
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.current_alias_assertion_decisions
        WHERE tenant_id = %s AND alias_assertion_id = %s
        """,
        (str(tenant_id), str(assertion_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_alias_decision(row: dict[str, Any]) -> AliasAssertionDecision:
    return AliasAssertionDecision(
        alias_assertion_decision_id=AliasAssertionDecisionId(row["alias_assertion_decision_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        alias_assertion_id=AliasAssertionId(row["alias_assertion_id"]),
        status=AliasAssertionStatus(row["status"]),
        supersedes_decision_id=(
            None
            if row["supersedes_decision_id"] is None
            else AliasAssertionDecisionId(row["supersedes_decision_id"])
        ),
        reviewer_note=row["reviewer_note"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        decided_by=PrincipalId(row["decided_by"]),
        decided_at=row["decided_at"],
    )


def _source_observation_row(
    cursor: Any,
    tenant_id: TenantId,
    observation_id: SourceIdentifierObservationId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.source_identifier_observations
        WHERE tenant_id = %s AND source_identifier_observation_id = %s
        """,
        (str(tenant_id), str(observation_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _source_observation_for_command(
    cursor: Any, tenant_id: TenantId, command_id: str
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.source_identifier_observations
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_source_observation(row: dict[str, Any]) -> SourceIdentifierObservation:
    return SourceIdentifierObservation(
        source_identifier_observation_id=SourceIdentifierObservationId(
            row["source_identifier_observation_id"]
        ),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        observation_id=_mention_observation_id(row["observation_id"]),
        object_id=ObjectId(row["object_id"]),
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(row["source_instance_id"]),
            namespace=row["reference_namespace"],
            value=row["reference_value"],
        ),
        verification=SourceIdentifierVerification(row["verification"]),
        valid_from=row["valid_from"],
        valid_to=row["valid_to"],
        reviewer_note=row["reviewer_note"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        observed_by=PrincipalId(row["observed_by"]),
        observed_at=row["observed_at"],
    )


def _native_reference(row: dict[str, Any]) -> SourceReferenceInput:
    if any(
        row[value] is None
        for value in (
            "native_source_instance_id",
            "native_reference_namespace",
            "native_reference_value",
        )
    ):
        raise IdentityLifecycleConflict(
            "source identifier lifecycle requires a source-native observation"
        )
    return SourceReferenceInput(
        source_instance_id=SourceInstanceId(row["native_source_instance_id"]),
        namespace=row["native_reference_namespace"],
        value=row["native_reference_value"],
    )


def _constraint_row(
    cursor: Any, tenant_id: TenantId, constraint_id: IdentityConstraintId
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.identity_review_constraints
        WHERE tenant_id = %s AND identity_constraint_id = %s
        """,
        (str(tenant_id), str(constraint_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _constraint_for_command(
    cursor: Any, tenant_id: TenantId, command_id: str
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.identity_review_constraints
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_constraint(row: dict[str, Any]) -> IdentityConstraint:
    return IdentityConstraint(
        identity_constraint_id=IdentityConstraintId(row["identity_constraint_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        observation_id=_mention_observation_id(row["observation_id"]),
        object_id=ObjectId(row["object_id"]),
        constraint_kind=IdentityConstraintKind(row["constraint_kind"]),
        supersedes_constraint_id=(
            None
            if row["supersedes_constraint_id"] is None
            else IdentityConstraintId(row["supersedes_constraint_id"])
        ),
        reviewer_note=row["reviewer_note"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        recorded_by=PrincipalId(row["recorded_by"]),
        recorded_at=row["recorded_at"],
    )


def _generator_dependency_kind(
    generator_kind: CandidateGeneratorKind,
) -> IdentityDependencyKind | None:
    return {
        CandidateGeneratorKind.EXACT_SOURCE_REFERENCE: IdentityDependencyKind.SOURCE_REFERENCE,
        CandidateGeneratorKind.EXACT_APPROVED_ALIAS: IdentityDependencyKind.ALIAS,
        CandidateGeneratorKind.EXACT_CANONICAL_NAME: IdentityDependencyKind.CANONICAL_NAME,
    }.get(generator_kind)


def _row_to_reconsideration(row: dict[str, Any]) -> IdentityReconsideration:
    return IdentityReconsideration(
        identity_reconsideration_id=identity_reconsideration_id_for(
            row["tenant_id"], row["command_id"]
        ),
        tenant_id=TenantId(row["tenant_id"]),
        dependency_kind=IdentityDependencyKind(row["dependency_kind"]),
        dependency_id=row["dependency_id"],
        impact=_IMPACT_ADAPTER.validate_json(json.dumps(row["impact_json"])),
        replacement_candidate_set_ids=tuple(
            CandidateSetId(value) for value in row["replacement_candidate_set_ids"]
        ),
        replacement_binding_ids=tuple(row["replacement_binding_ids"]),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        reconsidered_by=PrincipalId(row["reconsidered_by"]),
        reconsidered_at=row["reconsidered_at"],
    )


def _object_result(value: object) -> ObjectMutationResult:
    return _OBJECT_RESULT_ADAPTER.validate_json(json.dumps(value))


def _mention_observation_id(value: str) -> Any:
    from fyralis.entity_resolution.types import MentionObservationId

    return MentionObservationId(value)


def _review_case_id(value: str) -> Any:
    from fyralis.entity_resolution.types import ReviewCaseId

    return ReviewCaseId(value)


def _provisional_identity_id(value: str) -> Any:
    from fyralis.entity_resolution.types import ProvisionalIdentityId

    return ProvisionalIdentityId(value)


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
