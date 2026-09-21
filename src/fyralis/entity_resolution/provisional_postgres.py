import json
from collections.abc import Callable
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    ProvisionalCommandConflict,
    ProvisionalResolutionConflict,
    ProvisionalTransitionConflict,
)
from fyralis.entity_resolution.payload import (
    provisional_decision_id_for,
    provisional_identity_id_for,
    provisional_identity_request_digest,
    provisional_observation_id_for,
    provisional_observation_request_digest,
    provisional_resolution_completion_digest,
    provisional_resolution_effect_id_for,
    provisional_resolution_effect_request_digest,
    provisional_resolution_operation_id_for,
    provisional_resolution_request_digest,
    provisional_transition_request_digest,
)
from fyralis.entity_resolution.types import (
    CompleteProvisionalResolutionRequest,
    PromotionAuthorizationBasis,
    ProvisionalBindingPlanItem,
    ProvisionalCandidate,
    ProvisionalCandidateBasis,
    ProvisionalCandidateSearchResult,
    ProvisionalDecisionId,
    ProvisionalIdentity,
    ProvisionalIdentityId,
    ProvisionalIdentityStatus,
    ProvisionalMutationDisposition,
    ProvisionalMutationResult,
    ProvisionalObservation,
    ProvisionalObservationDisposition,
    ProvisionalObservationId,
    ProvisionalObservationResult,
    ProvisionalObservationRole,
    ProvisionalResolutionEffect,
    ProvisionalResolutionEffectKind,
    ProvisionalResolutionKind,
    ProvisionalResolutionOperation,
    RecordProvisionalIdentityRequest,
    RecordProvisionalObservationRequest,
    RecordProvisionalResolutionEffectRequest,
    RecordProvisionalResolutionRequest,
    RecordProvisionalTransitionRequest,
    ReviewDecisionId,
    SearchProvisionalIdentitiesRequest,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import (
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)
from fyralis.objects import (
    BindingMutationResult,
    ObjectKind,
    ObjectMutationDisposition,
    ObjectMutationResult,
    ResolutionKind,
    SourceReferenceInput,
    normalize_alias,
)

ConnectionFactory = Callable[[], Connection[Any]]
_MAX_OBSERVATIONS = 64
_RESOLUTION_EFFECT_ADAPTER: TypeAdapter[ObjectMutationResult | BindingMutationResult] = TypeAdapter(
    ObjectMutationResult | BindingMutationResult
)


class ProvisionalFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class PostgresProvisionalIdentityStore:
    """Append-only storage for contained, noncanonical provisional identities."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_reader: EvidenceReader,
        *,
        clock: Clock | None = None,
        fault_injector: ProvisionalFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_reader = evidence_reader
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    def record_provisional_identity(
        self,
        request: RecordProvisionalIdentityRequest,
        command_id: str,
    ) -> ProvisionalMutationResult:
        _validate_command_id(command_id)
        self._visible_evidence(request.tenant_id, request.evidence_id, request.principal)
        request_digest = provisional_identity_request_digest(request)
        provisional_id = provisional_identity_id_for(
            str(request.tenant_id),
            str(request.shadow_receipt_id),
            request.formation_policy_digest,
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"provisional-command:{request.tenant_id}:{command_id}")
            command = _formation_command(cursor, request.tenant_id, command_id)
            if command is not None:
                if command["request_digest"] != request_digest:
                    raise ProvisionalCommandConflict(
                        "provisional formation replay changed its request"
                    )
                return ProvisionalMutationResult(
                    provisional_identity=_load_identity(
                        cursor,
                        request.tenant_id,
                        ProvisionalIdentityId(command["provisional_identity_id"]),
                    ),
                    disposition=ProvisionalMutationDisposition(command["disposition"]),
                )
            _advisory_lock(cursor, f"provisional-identity:{request.tenant_id}:{provisional_id}")
            existing = _identity_row(cursor, request.tenant_id, provisional_id)
            if existing is not None:
                if not _same_formation_facts(cursor, existing, request, provisional_id):
                    raise ProvisionalCommandConflict(
                        "deterministic provisional identity changed immutable formation facts"
                    )
                _insert_formation_command(
                    cursor,
                    request.tenant_id,
                    command_id,
                    request_digest,
                    provisional_id,
                    ProvisionalMutationDisposition.EXISTING,
                    now,
                )
                return ProvisionalMutationResult(
                    provisional_identity=_load_identity(cursor, request.tenant_id, provisional_id),
                    disposition=ProvisionalMutationDisposition.EXISTING,
                )
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_identities (
                    tenant_id, provisional_identity_id, shadow_receipt_id,
                    candidate_set_id, candidate_set_digest, evidence_id, extraction_id,
                    observation_id, candidate_kind, proposed_name, normalized_name,
                    source_profile_id, source_profile_version, source_profile_digest,
                    formation_policy_id, formation_policy_version, formation_policy_digest,
                    qualification_digest, command_id, request_digest, principal_id,
                    principal_compartments, access_policy_version, created_at,
                    ambiguity_case_id, ambiguity_attempt_id
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    str(provisional_id),
                    str(request.shadow_receipt_id),
                    str(request.candidate_set_id),
                    request.candidate_set_digest,
                    str(request.evidence_id),
                    str(request.extraction_id),
                    str(request.observation_id),
                    request.candidate_kind.value,
                    request.proposed_name,
                    request.normalized_name,
                    request.source_profile_id,
                    request.source_profile_version,
                    request.source_profile_digest,
                    request.formation_policy_id,
                    request.formation_policy_version,
                    request.formation_policy_digest,
                    request.qualification_digest,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    now,
                    None if request.ambiguity_case_id is None else str(request.ambiguity_case_id),
                    None
                    if request.ambiguity_attempt_id is None
                    else str(request.ambiguity_attempt_id),
                ),
            )
            self._hit("after_provisional_identity_insert")
            decision_id = provisional_decision_id_for(str(request.tenant_id), command_id)
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_identity_decisions (
                    tenant_id, provisional_decision_id, provisional_identity_id,
                    decision_version, status, reason, supersedes_decision_id,
                    command_id, request_digest, decided_at
                ) VALUES (%s, %s, %s, 1, 'open', %s, NULL, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(decision_id),
                    str(provisional_id),
                    "eligible_unknown_mention",
                    command_id,
                    request_digest,
                    now,
                ),
            )
            self._hit("after_provisional_open_decision_insert")
            origin_id = provisional_observation_id_for(
                str(request.tenant_id),
                provisional_id,
                str(request.observation_id),
            )
            _insert_observation(
                cursor,
                tenant_id=request.tenant_id,
                provisional_observation_id=origin_id,
                provisional_identity_id=provisional_id,
                observation_id=request.observation_id,
                evidence_id=request.evidence_id,
                extraction_id=request.extraction_id,
                role=ProvisionalObservationRole.ORIGIN,
                independence_key=request.origin_independence_key,
                command_id=command_id,
                request_digest=request_digest,
                recorded_at=now,
                ambiguity_case_id=None,
                ambiguity_attempt_id=None,
            )
            self._hit("after_provisional_origin_observation_insert")
            _insert_formation_command(
                cursor,
                request.tenant_id,
                command_id,
                request_digest,
                provisional_id,
                ProvisionalMutationDisposition.FORMED,
                now,
            )
            self._hit("after_provisional_formation_command_insert")
            return ProvisionalMutationResult(
                provisional_identity=_load_identity(cursor, request.tenant_id, provisional_id),
                disposition=ProvisionalMutationDisposition.FORMED,
            )

    def get_provisional_identity(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> ProvisionalIdentity | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _identity_row(cursor, tenant_id, provisional_identity_id)
            if row is None or not self._row_visible(row, principal):
                return None
            return _identity_from_row(row)

    def record_provisional_observation(
        self,
        request: RecordProvisionalObservationRequest,
        command_id: str,
    ) -> ProvisionalObservationResult:
        _validate_command_id(command_id)
        if (
            self.get_provisional_identity(
                request.tenant_id,
                request.provisional_identity_id,
                request.principal,
            )
            is None
        ):
            raise EvidenceNotAccessible(
                "provisional identity is absent or its origin Evidence is not visible"
            )
        self._visible_evidence(request.tenant_id, request.evidence_id, request.principal)
        request_digest = provisional_observation_request_digest(request)
        observation_id = provisional_observation_id_for(
            str(request.tenant_id),
            request.provisional_identity_id,
            str(request.observation_id),
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"provisional-command:{request.tenant_id}:{command_id}")
            command = _observation_command(cursor, request.tenant_id, command_id)
            if command is not None:
                if command["request_digest"] != request_digest:
                    raise ProvisionalCommandConflict(
                        "provisional observation replay changed its request"
                    )
                return ProvisionalObservationResult(
                    observation=_load_observation(
                        cursor,
                        request.tenant_id,
                        ProvisionalObservationId(command["provisional_observation_id"]),
                    ),
                    disposition=ProvisionalObservationDisposition(command["disposition"]),
                )
            _advisory_lock(
                cursor,
                f"provisional-identity:{request.tenant_id}:{request.provisional_identity_id}",
            )
            current = _current_decision_row(
                cursor,
                request.tenant_id,
                request.provisional_identity_id,
            )
            if current is None or current["status"] != ProvisionalIdentityStatus.OPEN.value:
                raise ProvisionalTransitionConflict("only an open provisional can add observations")
            existing = _observation_row(cursor, request.tenant_id, observation_id)
            disposition = ProvisionalObservationDisposition.RECORDED
            if existing is not None:
                expected = (
                    str(request.provisional_identity_id),
                    str(request.observation_id),
                    str(request.evidence_id),
                    str(request.extraction_id),
                    request.independence_key,
                    None if request.ambiguity_case_id is None else str(request.ambiguity_case_id),
                    None
                    if request.ambiguity_attempt_id is None
                    else str(request.ambiguity_attempt_id),
                )
                actual = (
                    existing["provisional_identity_id"],
                    existing["observation_id"],
                    existing["evidence_id"],
                    existing["extraction_id"],
                    existing["independence_key"],
                    existing.get("ambiguity_case_id"),
                    existing.get("ambiguity_attempt_id"),
                )
                if actual != expected:
                    raise ProvisionalCommandConflict(
                        "deterministic provisional observation changed immutable facts"
                    )
                disposition = ProvisionalObservationDisposition.EXISTING
            else:
                count = _observation_count(
                    cursor,
                    request.tenant_id,
                    request.provisional_identity_id,
                )
                if count >= _MAX_OBSERVATIONS:
                    raise ProvisionalTransitionConflict(
                        "provisional observation bound has been reached"
                    )
                _insert_observation(
                    cursor,
                    tenant_id=request.tenant_id,
                    provisional_observation_id=observation_id,
                    provisional_identity_id=request.provisional_identity_id,
                    observation_id=request.observation_id,
                    evidence_id=request.evidence_id,
                    extraction_id=request.extraction_id,
                    role=ProvisionalObservationRole.SUPPORTING,
                    independence_key=request.independence_key,
                    command_id=command_id,
                    request_digest=request_digest,
                    recorded_at=now,
                    ambiguity_case_id=request.ambiguity_case_id,
                    ambiguity_attempt_id=request.ambiguity_attempt_id,
                )
                self._hit("after_provisional_support_observation_insert")
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_observation_commands (
                    tenant_id, command_id, request_digest, provisional_observation_id,
                    disposition, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    command_id,
                    request_digest,
                    str(observation_id),
                    disposition.value,
                    now,
                ),
            )
            self._hit("after_provisional_observation_command_insert")
            return ProvisionalObservationResult(
                observation=_load_observation(cursor, request.tenant_id, observation_id),
                disposition=disposition,
            )

    def provisional_observations(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalObservation, ...]:
        if self.get_provisional_identity(tenant_id, provisional_identity_id, principal) is None:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM entity_resolution.provisional_identity_observations
                WHERE tenant_id = %s AND provisional_identity_id = %s
                ORDER BY recorded_at, provisional_observation_id
                """,
                (str(tenant_id), str(provisional_identity_id)),
            )
            return tuple(
                _observation_from_row(row)
                for row in cursor.fetchall()
                if self._row_visible(row, principal)
            )

    def provisional_resolution_members(
        self,
        tenant_id: TenantId,
        provisional_identity_id: ProvisionalIdentityId,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalIdentity, ...]:
        root = self.get_provisional_identity(tenant_id, provisional_identity_id, principal)
        if root is None:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                WITH RECURSIVE member_ids(provisional_identity_id) AS (
                    SELECT %s::text
                    UNION
                    SELECT decision.provisional_identity_id
                    FROM entity_resolution.current_provisional_identity_decisions AS decision
                    JOIN member_ids
                      ON member_ids.provisional_identity_id =
                         decision.target_provisional_identity_id
                    WHERE decision.tenant_id = %s
                      AND decision.status = 'consolidated'
                )
                SELECT identity.*, decision.provisional_decision_id AS current_decision_id,
                       decision.decision_version, decision.status,
                       decision.reason AS status_reason,
                       decision.decided_at AS status_changed_at,
                       decision.canonical_object_id,
                       decision.target_provisional_identity_id,
                       decision.resolution_operation_id
                FROM member_ids
                JOIN entity_resolution.provisional_identities AS identity
                  ON identity.tenant_id = %s
                 AND identity.provisional_identity_id = member_ids.provisional_identity_id
                JOIN entity_resolution.current_provisional_identity_decisions AS decision
                  ON decision.tenant_id = identity.tenant_id
                 AND decision.provisional_identity_id = identity.provisional_identity_id
                ORDER BY identity.provisional_identity_id
                """,
                (
                    str(provisional_identity_id),
                    str(tenant_id),
                    str(tenant_id),
                ),
            )
            rows = cursor.fetchall()
            if any(not self._row_visible(row, principal) for row in rows):
                raise EvidenceNotAccessible(
                    "provisional resolution family is not fully visible to the Principal"
                )
            member_ids = tuple(row["provisional_identity_id"] for row in rows)
            cursor.execute(
                """
                SELECT tenant_id, evidence_id
                FROM entity_resolution.provisional_identity_observations
                WHERE tenant_id = %s AND provisional_identity_id = ANY(%s)
                ORDER BY provisional_identity_id, provisional_observation_id
                """,
                (str(tenant_id), list(member_ids)),
            )
            if any(not self._row_visible(row, principal) for row in cursor.fetchall()):
                raise EvidenceNotAccessible(
                    "provisional resolution family has Evidence outside the Principal view"
                )
            return tuple(_identity_from_row(row) for row in rows)

    def provisional_observation_result_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalObservationResult | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            command = _observation_command(cursor, tenant_id, command_id)
            if command is None:
                return None
            observation = _load_observation(
                cursor,
                tenant_id,
                ProvisionalObservationId(command["provisional_observation_id"]),
            )
            identity = _identity_row(cursor, tenant_id, observation.provisional_identity_id)
            if (
                identity is None
                or not self._row_visible(identity, principal)
                or not self._row_visible(
                    {"tenant_id": str(tenant_id), "evidence_id": str(observation.evidence_id)},
                    principal,
                )
            ):
                return None
            return ProvisionalObservationResult(
                observation=observation,
                disposition=ProvisionalObservationDisposition(command["disposition"]),
            )

    def transition_provisional_identity(
        self,
        request: RecordProvisionalTransitionRequest,
        command_id: str,
    ) -> ProvisionalMutationResult:
        _validate_command_id(command_id)
        if (
            self.get_provisional_identity(
                request.tenant_id,
                request.provisional_identity_id,
                request.principal,
            )
            is None
        ):
            raise EvidenceNotAccessible(
                "provisional identity is absent or its origin Evidence is not visible"
            )
        request_digest = provisional_transition_request_digest(request)
        decision_id = provisional_decision_id_for(str(request.tenant_id), command_id)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"provisional-command:{request.tenant_id}:{command_id}")
            command = _transition_command(cursor, request.tenant_id, command_id)
            if command is not None:
                if command["request_digest"] != request_digest:
                    raise ProvisionalCommandConflict(
                        "provisional transition replay changed its request"
                    )
                return ProvisionalMutationResult(
                    provisional_identity=_load_identity(
                        cursor,
                        request.tenant_id,
                        ProvisionalIdentityId(command["provisional_identity_id"]),
                    ),
                    disposition=ProvisionalMutationDisposition.TRANSITIONED,
                )
            _advisory_lock(
                cursor,
                f"provisional-identity:{request.tenant_id}:{request.provisional_identity_id}",
            )
            current = _current_decision_row(
                cursor,
                request.tenant_id,
                request.provisional_identity_id,
            )
            if current is None:
                raise ProvisionalTransitionConflict("provisional identity has no current decision")
            if current["provisional_decision_id"] != str(request.expected_current_decision_id):
                raise ProvisionalTransitionConflict(
                    "provisional transition must name the exact current decision"
                )
            if current["status"] != ProvisionalIdentityStatus.OPEN.value:
                raise ProvisionalTransitionConflict("provisional identity is already terminal")
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_identity_decisions (
                    tenant_id, provisional_decision_id, provisional_identity_id,
                    decision_version, status, reason, supersedes_decision_id,
                    command_id, request_digest, decided_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(decision_id),
                    str(request.provisional_identity_id),
                    current["decision_version"] + 1,
                    request.target_status.value,
                    request.reason,
                    current["provisional_decision_id"],
                    command_id,
                    request_digest,
                    now,
                ),
            )
            self._hit("after_provisional_terminal_decision_insert")
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_transition_commands (
                    tenant_id, command_id, request_digest, provisional_identity_id,
                    provisional_decision_id, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    command_id,
                    request_digest,
                    str(request.provisional_identity_id),
                    str(decision_id),
                    now,
                ),
            )
            self._hit("after_provisional_transition_command_insert")
            return ProvisionalMutationResult(
                provisional_identity=_load_identity(
                    cursor,
                    request.tenant_id,
                    request.provisional_identity_id,
                ),
                disposition=ProvisionalMutationDisposition.TRANSITIONED,
            )

    def record_provisional_resolution(
        self,
        request: RecordProvisionalResolutionRequest,
        command_id: str,
    ) -> ProvisionalResolutionOperation:
        _validate_command_id(command_id)
        if (
            self.get_provisional_identity(
                request.tenant_id,
                request.source_provisional_identity_id,
                request.principal,
            )
            is None
        ):
            raise EvidenceNotAccessible(
                "resolution source is absent or its Evidence is not visible"
            )
        if request.target_provisional_identity_id is not None and (
            self.get_provisional_identity(
                request.tenant_id,
                request.target_provisional_identity_id,
                request.principal,
            )
            is None
        ):
            raise EvidenceNotAccessible(
                "resolution target is absent or its Evidence is not visible"
            )
        if not self.provisional_resolution_members(
            request.tenant_id,
            request.source_provisional_identity_id,
            request.principal,
        ):
            raise EvidenceNotAccessible("resolution source family is not fully visible")
        if request.target_provisional_identity_id is not None and not (
            self.provisional_resolution_members(
                request.tenant_id,
                request.target_provisional_identity_id,
                request.principal,
            )
        ):
            raise EvidenceNotAccessible("resolution target family is not fully visible")
        request_digest = provisional_resolution_request_digest(request)
        operation_id = provisional_resolution_operation_id_for(
            str(request.tenant_id),
            str(request.source_provisional_identity_id),
            str(request.expected_source_decision_id),
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(cursor, f"provisional-command:{request.tenant_id}:{command_id}")
            replay = _resolution_operation_row_by_command(
                cursor,
                request.tenant_id,
                command_id,
            )
            if replay is not None:
                if replay["request_digest"] != request_digest:
                    raise ProvisionalCommandConflict(
                        "provisional resolution replay changed its request"
                    )
                return _resolution_operation_from_row(replay)
            lock_ids = sorted(
                {
                    request.source_provisional_identity_id,
                    *(
                        (request.target_provisional_identity_id,)
                        if request.target_provisional_identity_id is not None
                        else ()
                    ),
                },
                key=str,
            )
            for provisional_id in lock_ids:
                _advisory_lock(
                    cursor,
                    f"provisional-identity:{request.tenant_id}:{provisional_id}",
                )
            existing = _resolution_operation_row(
                cursor,
                request.tenant_id,
                operation_id,
            )
            if existing is not None:
                if (
                    existing["request_digest"] != request_digest
                    or existing["command_id"] != command_id
                ):
                    raise ProvisionalResolutionConflict(
                        "provisional identity already has a different resolution operation command"
                    )
                return _resolution_operation_from_row(existing)
            source = _current_decision_row(
                cursor,
                request.tenant_id,
                request.source_provisional_identity_id,
            )
            if (
                source is None
                or source["provisional_decision_id"] != str(request.expected_source_decision_id)
                or source["status"] != ProvisionalIdentityStatus.OPEN.value
            ):
                raise ProvisionalResolutionConflict(
                    "provisional resolution must name the exact open source decision"
                )
            if request.target_provisional_identity_id is not None:
                target = _current_decision_row(
                    cursor,
                    request.tenant_id,
                    request.target_provisional_identity_id,
                )
                if (
                    target is None
                    or target["provisional_decision_id"] != str(request.expected_target_decision_id)
                    or target["status"] != ProvisionalIdentityStatus.OPEN.value
                ):
                    raise ProvisionalResolutionConflict(
                        "provisional consolidation must name the exact open target decision"
                    )
            if (
                request.resolution_kind
                != ProvisionalResolutionKind.CONSOLIDATE_PROVISIONAL_IDENTITY
            ):
                expected_observations = _resolution_family_observation_facts(
                    cursor,
                    request.tenant_id,
                    request.source_provisional_identity_id,
                )
                planned_observations = tuple(
                    sorted(
                        (
                            str(item.provisional_identity_id),
                            str(item.observation_id),
                            str(item.evidence_id),
                            str(item.extraction_id),
                        )
                        for item in request.binding_plan
                    )
                )
                if planned_observations != expected_observations:
                    raise ProvisionalResolutionConflict(
                        "canonical resolution plan must cover every family observation exactly"
                    )
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_resolution_operations (
                    tenant_id, resolution_operation_id, source_provisional_identity_id,
                    expected_source_decision_id, resolution_kind, authorization_basis,
                    promotion_policy_id, promotion_policy_version, promotion_policy_digest,
                    qualification_digest, binding_plan_json, review_decision_id,
                    target_object_id, target_provisional_identity_id,
                    expected_target_decision_id, registration_source_reference_json,
                    promotion_assessment_id, promotion_assessment_digest,
                    command_id, request_digest, principal_id, principal_compartments,
                    access_policy_version, created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    str(request.tenant_id),
                    operation_id,
                    str(request.source_provisional_identity_id),
                    str(request.expected_source_decision_id),
                    request.resolution_kind.value,
                    request.authorization_basis.value,
                    request.promotion_policy_id,
                    request.promotion_policy_version,
                    request.promotion_policy_digest,
                    request.qualification_digest,
                    Jsonb([item.model_dump(mode="json") for item in request.binding_plan]),
                    (
                        None
                        if request.review_decision_id is None
                        else str(request.review_decision_id)
                    ),
                    None if request.target_object_id is None else str(request.target_object_id),
                    (
                        None
                        if request.target_provisional_identity_id is None
                        else str(request.target_provisional_identity_id)
                    ),
                    (
                        None
                        if request.expected_target_decision_id is None
                        else str(request.expected_target_decision_id)
                    ),
                    (
                        None
                        if request.registration_source_reference is None
                        else Jsonb(request.registration_source_reference.model_dump(mode="json"))
                    ),
                    request.promotion_assessment_id,
                    request.promotion_assessment_digest,
                    command_id,
                    request_digest,
                    str(request.principal.principal_id),
                    sorted(request.principal.compartments),
                    request.principal.policy_version,
                    now,
                ),
            )
            self._hit("after_provisional_resolution_operation_insert")
            return _load_resolution_operation(cursor, request.tenant_id, operation_id)

    def get_provisional_resolution(
        self,
        tenant_id: TenantId,
        resolution_operation_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionOperation | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _resolution_operation_row(cursor, tenant_id, resolution_operation_id)
            if row is None:
                return None
            identity = _identity_row(
                cursor,
                tenant_id,
                ProvisionalIdentityId(row["source_provisional_identity_id"]),
            )
            if identity is None or not self._row_visible(identity, principal):
                return None
            return _resolution_operation_from_row(row)

    def provisional_resolution_for_command(
        self,
        tenant_id: TenantId,
        command_id: str,
        principal: PrincipalContext,
    ) -> ProvisionalResolutionOperation | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            row = _resolution_operation_row_by_command(cursor, tenant_id, command_id)
            if row is None:
                return None
            identity = _identity_row(
                cursor,
                tenant_id,
                ProvisionalIdentityId(row["source_provisional_identity_id"]),
            )
            if identity is None or not self._row_visible(identity, principal):
                return None
            return _resolution_operation_from_row(row)

    def record_provisional_resolution_effect(
        self,
        request: RecordProvisionalResolutionEffectRequest,
    ) -> ProvisionalResolutionEffect:
        operation = self.get_provisional_resolution(
            request.tenant_id,
            request.resolution_operation_id,
            request.principal,
        )
        if operation is None:
            raise EvidenceNotAccessible(
                "provisional resolution is absent or its Evidence is not visible"
            )
        request_digest = provisional_resolution_effect_request_digest(request)
        effect_id = provisional_resolution_effect_id_for(
            str(request.tenant_id),
            request.resolution_operation_id,
            request.effect_key,
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"provisional-resolution:{request.tenant_id}:{request.resolution_operation_id}",
            )
            existing = _resolution_effect_row(cursor, request.tenant_id, effect_id)
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise ProvisionalResolutionConflict(
                        "provisional resolution effect replay changed its result"
                    )
                return _resolution_effect_from_row(existing)
            _validate_resolution_effect(operation, request)
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_resolution_effects (
                    tenant_id, resolution_effect_id, resolution_operation_id, effect_kind,
                    effect_key, object_command_id, object_result_json, request_digest,
                    recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    effect_id,
                    request.resolution_operation_id,
                    request.effect_kind.value,
                    request.effect_key,
                    request.object_command_id,
                    Jsonb(request.object_result.model_dump(mode="json")),
                    request_digest,
                    now,
                ),
            )
            self._hit("after_provisional_resolution_effect_insert")
            return _load_resolution_effect(cursor, request.tenant_id, effect_id)

    def provisional_resolution_effects(
        self,
        tenant_id: TenantId,
        resolution_operation_id: str,
        principal: PrincipalContext,
    ) -> tuple[ProvisionalResolutionEffect, ...]:
        if self.get_provisional_resolution(tenant_id, resolution_operation_id, principal) is None:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT * FROM entity_resolution.provisional_resolution_effects
                WHERE tenant_id = %s AND resolution_operation_id = %s
                ORDER BY effect_kind, effect_key
                """,
                (str(tenant_id), resolution_operation_id),
            )
            return tuple(_resolution_effect_from_row(row) for row in cursor.fetchall())

    def complete_provisional_resolution(
        self,
        request: CompleteProvisionalResolutionRequest,
    ) -> ProvisionalIdentity:
        operation = self.get_provisional_resolution(
            request.tenant_id,
            request.resolution_operation_id,
            request.principal,
        )
        if operation is None:
            raise EvidenceNotAccessible(
                "provisional resolution is absent or its Evidence is not visible"
            )
        completion_digest = provisional_resolution_completion_digest(request)
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            lock_ids = sorted(
                {
                    operation.source_provisional_identity_id,
                    *(
                        (operation.target_provisional_identity_id,)
                        if operation.target_provisional_identity_id is not None
                        else ()
                    ),
                },
                key=str,
            )
            for provisional_id in lock_ids:
                _advisory_lock(
                    cursor,
                    f"provisional-identity:{request.tenant_id}:{provisional_id}",
                )
            current = _current_decision_row(
                cursor,
                request.tenant_id,
                operation.source_provisional_identity_id,
            )
            if current is None:
                raise ProvisionalResolutionConflict("resolution source has no current decision")
            if current["resolution_operation_id"] == request.resolution_operation_id:
                identity = _load_identity(
                    cursor,
                    request.tenant_id,
                    operation.source_provisional_identity_id,
                )
                if (
                    identity.status != request.status
                    or identity.canonical_object_id != request.canonical_object_id
                    or identity.target_provisional_identity_id
                    != request.target_provisional_identity_id
                ):
                    raise ProvisionalResolutionConflict(
                        "resolution completion replay changed its target"
                    )
                return identity
            if (
                current["provisional_decision_id"] != str(operation.expected_source_decision_id)
                or current["status"] != ProvisionalIdentityStatus.OPEN.value
            ):
                raise ProvisionalResolutionConflict(
                    "resolution completion lost its exact open predecessor"
                )
            if operation.target_provisional_identity_id is not None:
                target = _current_decision_row(
                    cursor,
                    request.tenant_id,
                    operation.target_provisional_identity_id,
                )
                if (
                    target is None
                    or target["provisional_decision_id"]
                    != str(operation.expected_target_decision_id)
                    or target["status"] != ProvisionalIdentityStatus.OPEN.value
                ):
                    raise ProvisionalResolutionConflict(
                        "resolution completion lost its exact open target"
                    )
            effects = _resolution_effect_rows(
                cursor,
                request.tenant_id,
                request.resolution_operation_id,
            )
            _validate_resolution_completion(operation, request, effects)
            decision_id = provisional_decision_id_for(
                str(request.tenant_id),
                f"complete:{request.resolution_operation_id}",
            )
            cursor.execute(
                """
                INSERT INTO entity_resolution.provisional_identity_decisions (
                    tenant_id, provisional_decision_id, provisional_identity_id,
                    decision_version, status, reason, supersedes_decision_id,
                    command_id, request_digest, decided_at, canonical_object_id,
                    target_provisional_identity_id, resolution_operation_id
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(request.tenant_id),
                    str(decision_id),
                    str(operation.source_provisional_identity_id),
                    current["decision_version"] + 1,
                    request.status.value,
                    request.reason,
                    current["provisional_decision_id"],
                    f"complete:{request.resolution_operation_id}",
                    completion_digest,
                    now,
                    (
                        None
                        if request.canonical_object_id is None
                        else str(request.canonical_object_id)
                    ),
                    (
                        None
                        if request.target_provisional_identity_id is None
                        else str(request.target_provisional_identity_id)
                    ),
                    request.resolution_operation_id,
                ),
            )
            self._hit("after_provisional_resolution_completion_insert")
            return _load_identity(
                cursor,
                request.tenant_id,
                operation.source_provisional_identity_id,
            )

    def search_provisional_identities(
        self,
        request: SearchProvisionalIdentitiesRequest,
    ) -> ProvisionalCandidateSearchResult:
        normalized = normalize_alias(request.query)
        if not normalized:
            raise ValueError("provisional search query cannot normalize to blank")
        visible: list[ProvisionalCandidate] = []
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT identity.*, decision.provisional_decision_id AS current_decision_id,
                       decision.decision_version, decision.status,
                       decision.reason AS status_reason,
                       decision.decided_at AS status_changed_at
                FROM entity_resolution.provisional_identities AS identity
                JOIN entity_resolution.current_provisional_identity_decisions AS decision
                  ON decision.tenant_id = identity.tenant_id
                 AND decision.provisional_identity_id = identity.provisional_identity_id
                WHERE identity.tenant_id = %s
                  AND identity.candidate_kind = ANY(%s)
                  AND decision.status = 'open'
                ORDER BY identity.provisional_identity_id
                LIMIT %s
                """,
                (
                    str(request.tenant_id),
                    [item.value for item in request.candidate_kinds],
                    request.scan_limit + 1,
                ),
            )
            rows = cursor.fetchall()
            raw_truncated = len(rows) > request.scan_limit
            for row in rows[: request.scan_limit]:
                if not self._row_visible(row, request.principal):
                    continue
                evidence_ids = _visible_observation_evidence_ids(
                    cursor,
                    request.tenant_id,
                    ProvisionalIdentityId(row["provisional_identity_id"]),
                    request.principal,
                    self._evidence_reader,
                )
                if not evidence_ids:
                    continue
                match = _provisional_name_match(normalized, row["normalized_name"])
                if match is None:
                    continue
                basis, raw_score_ppm = match
                visible.append(
                    ProvisionalCandidate(
                        provisional_identity_id=ProvisionalIdentityId(
                            row["provisional_identity_id"]
                        ),
                        candidate_kind=ObjectKind(row["candidate_kind"]),
                        proposed_name=row["proposed_name"],
                        basis=basis,
                        raw_score_ppm=raw_score_ppm,
                        supporting_evidence_ids=evidence_ids,
                    )
                )
            visible.sort(
                key=lambda item: (-item.raw_score_ppm, str(item.provisional_identity_id))
            )
        return ProvisionalCandidateSearchResult(
            query=request.query,
            normalized_query=normalized,
            truncated=raw_truncated or len(visible) > request.limit,
            candidates=tuple(visible[: request.limit]),
        )

    def _visible_evidence(
        self,
        tenant_id: TenantId,
        evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> None:
        if self._evidence_reader.get(tenant_id, evidence_id, principal) is None:
            raise EvidenceNotAccessible("Evidence is absent or not visible to the ER Principal")

    def _row_visible(self, row: dict[str, Any], principal: PrincipalContext) -> bool:
        return (
            self._evidence_reader.get(
                TenantId(row["tenant_id"]),
                EvidenceId(row["evidence_id"]),
                principal,
            )
            is not None
        )

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _provisional_name_match(
    normalized_query: str,
    normalized_name: str,
) -> tuple[ProvisionalCandidateBasis, int] | None:
    if normalized_query == normalized_name:
        return ProvisionalCandidateBasis.EXACT_PROPOSED_NAME, 1_000_000
    query_compact = normalized_query.replace(" ", "")
    name_tokens = normalized_name.split()
    name_compact = "".join(name_tokens)
    initials = "".join(token[0] for token in name_tokens if token)
    initial_surname = initials[:1] + (name_tokens[-1] if name_tokens else "")
    if query_compact in {name_compact, initials, initial_surname}:
        return ProvisionalCandidateBasis.INITIALS_OR_HANDLE, 920_000
    query_tokens = set(normalized_query.split())
    name_token_set = set(name_tokens)
    union = query_tokens | name_token_set
    if union:
        overlap_ppm = len(query_tokens & name_token_set) * 1_000_000 // len(union)
        if overlap_ppm >= 500_000:
            return ProvisionalCandidateBasis.TOKEN_OVERLAP, min(880_000, overlap_ppm)
    fuzzy_ppm = round(
        SequenceMatcher(None, normalized_query, normalized_name).ratio() * 1_000_000
    )
    if fuzzy_ppm >= 780_000:
        return ProvisionalCandidateBasis.FUZZY_STRING, fuzzy_ppm
    return None


def _validate_command_id(command_id: str) -> None:
    if not command_id.strip():
        raise ValueError("command_id cannot be blank")


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _identity_row(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT identity.*, decision.provisional_decision_id AS current_decision_id,
               decision.decision_version, decision.status,
               decision.reason AS status_reason,
               decision.decided_at AS status_changed_at,
               decision.canonical_object_id,
               decision.target_provisional_identity_id,
               decision.resolution_operation_id
        FROM entity_resolution.provisional_identities AS identity
        JOIN entity_resolution.current_provisional_identity_decisions AS decision
          ON decision.tenant_id = identity.tenant_id
         AND decision.provisional_identity_id = identity.provisional_identity_id
        WHERE identity.tenant_id = %s AND identity.provisional_identity_id = %s
        """,
        (str(tenant_id), str(provisional_identity_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_identity(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
) -> ProvisionalIdentity:
    row = _identity_row(cursor, tenant_id, provisional_identity_id)
    if row is None:
        raise RuntimeError("provisional identity disappeared")
    return _identity_from_row(row)


def _identity_from_row(row: dict[str, Any]) -> ProvisionalIdentity:
    return ProvisionalIdentity(
        provisional_identity_id=ProvisionalIdentityId(row["provisional_identity_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        shadow_receipt_id=row["shadow_receipt_id"],
        candidate_set_id=row["candidate_set_id"],
        candidate_set_digest=row["candidate_set_digest"],
        evidence_id=EvidenceId(row["evidence_id"]),
        extraction_id=row["extraction_id"],
        observation_id=row["observation_id"],
        candidate_kind=ObjectKind(row["candidate_kind"]),
        proposed_name=row["proposed_name"],
        normalized_name=row["normalized_name"],
        source_profile_id=row["source_profile_id"],
        source_profile_version=row["source_profile_version"],
        source_profile_digest=row["source_profile_digest"],
        formation_policy_id=row["formation_policy_id"],
        formation_policy_version=row["formation_policy_version"],
        formation_policy_digest=row["formation_policy_digest"],
        qualification_digest=row["qualification_digest"],
        ambiguity_case_id=row.get("ambiguity_case_id"),
        ambiguity_attempt_id=row.get("ambiguity_attempt_id"),
        current_decision_id=ProvisionalDecisionId(row["current_decision_id"]),
        decision_version=row["decision_version"],
        status=ProvisionalIdentityStatus(row["status"]),
        status_reason=row["status_reason"],
        canonical_object_id=(
            None if row["canonical_object_id"] is None else ObjectId(row["canonical_object_id"])
        ),
        target_provisional_identity_id=(
            None
            if row["target_provisional_identity_id"] is None
            else ProvisionalIdentityId(row["target_provisional_identity_id"])
        ),
        resolution_operation_id=row["resolution_operation_id"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        principal_id=PrincipalId(row["principal_id"]),
        principal_compartments=frozenset(row["principal_compartments"]),
        access_policy_version=row["access_policy_version"],
        created_at=row["created_at"],
        status_changed_at=row["status_changed_at"],
    )


def _same_formation_facts(
    cursor: Any,
    row: dict[str, Any],
    request: RecordProvisionalIdentityRequest,
    provisional_identity_id: ProvisionalIdentityId,
) -> bool:
    origin_id = provisional_observation_id_for(
        str(request.tenant_id),
        provisional_identity_id,
        str(request.observation_id),
    )
    origin = _observation_row(cursor, request.tenant_id, origin_id)
    actual = (
        row["shadow_receipt_id"],
        row["candidate_set_id"],
        row["candidate_set_digest"],
        row["evidence_id"],
        row["extraction_id"],
        row["observation_id"],
        row["candidate_kind"],
        row["proposed_name"],
        row["normalized_name"],
        row["source_profile_id"],
        row["source_profile_version"],
        row["source_profile_digest"],
        row["formation_policy_id"],
        row["formation_policy_version"],
        row["formation_policy_digest"],
        row["qualification_digest"],
        row.get("ambiguity_case_id"),
        row.get("ambiguity_attempt_id"),
        None if origin is None else origin["independence_key"],
    )
    expected = (
        str(request.shadow_receipt_id),
        str(request.candidate_set_id),
        request.candidate_set_digest,
        str(request.evidence_id),
        str(request.extraction_id),
        str(request.observation_id),
        request.candidate_kind.value,
        request.proposed_name,
        request.normalized_name,
        request.source_profile_id,
        request.source_profile_version,
        request.source_profile_digest,
        request.formation_policy_id,
        request.formation_policy_version,
        request.formation_policy_digest,
        request.qualification_digest,
        None if request.ambiguity_case_id is None else str(request.ambiguity_case_id),
        None if request.ambiguity_attempt_id is None else str(request.ambiguity_attempt_id),
        request.origin_independence_key,
    )
    return actual == expected


def _current_decision_row(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT *
        FROM entity_resolution.current_provisional_identity_decisions
        WHERE tenant_id = %s AND provisional_identity_id = %s
        """,
        (str(tenant_id), str(provisional_identity_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _resolution_operation_row(
    cursor: Any,
    tenant_id: TenantId,
    resolution_operation_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_resolution_operations
        WHERE tenant_id = %s AND resolution_operation_id = %s
        """,
        (str(tenant_id), resolution_operation_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _resolution_operation_row_by_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_resolution_operations
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_resolution_operation(
    cursor: Any,
    tenant_id: TenantId,
    resolution_operation_id: str,
) -> ProvisionalResolutionOperation:
    row = _resolution_operation_row(cursor, tenant_id, resolution_operation_id)
    if row is None:
        raise RuntimeError("provisional resolution operation disappeared")
    return _resolution_operation_from_row(row)


def _resolution_operation_from_row(row: dict[str, Any]) -> ProvisionalResolutionOperation:
    reference_json = row["registration_source_reference_json"]
    return ProvisionalResolutionOperation(
        resolution_operation_id=row["resolution_operation_id"],
        tenant_id=TenantId(row["tenant_id"]),
        source_provisional_identity_id=ProvisionalIdentityId(row["source_provisional_identity_id"]),
        expected_source_decision_id=ProvisionalDecisionId(row["expected_source_decision_id"]),
        resolution_kind=ProvisionalResolutionKind(row["resolution_kind"]),
        authorization_basis=PromotionAuthorizationBasis(row["authorization_basis"]),
        promotion_policy_id=row["promotion_policy_id"],
        promotion_policy_version=row["promotion_policy_version"],
        promotion_policy_digest=row["promotion_policy_digest"],
        qualification_digest=row["qualification_digest"],
        binding_plan=tuple(
            ProvisionalBindingPlanItem.model_validate(item) for item in row["binding_plan_json"]
        ),
        review_decision_id=(
            None
            if row["review_decision_id"] is None
            else ReviewDecisionId(row["review_decision_id"])
        ),
        target_object_id=(
            None if row["target_object_id"] is None else ObjectId(row["target_object_id"])
        ),
        target_provisional_identity_id=(
            None
            if row["target_provisional_identity_id"] is None
            else ProvisionalIdentityId(row["target_provisional_identity_id"])
        ),
        expected_target_decision_id=(
            None
            if row["expected_target_decision_id"] is None
            else ProvisionalDecisionId(row["expected_target_decision_id"])
        ),
        registration_source_reference=(
            None if reference_json is None else SourceReferenceInput.model_validate(reference_json)
        ),
        promotion_assessment_id=row["promotion_assessment_id"],
        promotion_assessment_digest=row["promotion_assessment_digest"],
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        principal_id=PrincipalId(row["principal_id"]),
        principal_compartments=frozenset(row["principal_compartments"]),
        access_policy_version=row["access_policy_version"],
        created_at=row["created_at"],
    )


def _resolution_effect_row(
    cursor: Any,
    tenant_id: TenantId,
    resolution_effect_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_resolution_effects
        WHERE tenant_id = %s AND resolution_effect_id = %s
        """,
        (str(tenant_id), resolution_effect_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _resolution_effect_rows(
    cursor: Any,
    tenant_id: TenantId,
    resolution_operation_id: str,
) -> tuple[dict[str, Any], ...]:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_resolution_effects
        WHERE tenant_id = %s AND resolution_operation_id = %s
        ORDER BY effect_kind, effect_key
        """,
        (str(tenant_id), resolution_operation_id),
    )
    return tuple(cursor.fetchall())


def _load_resolution_effect(
    cursor: Any,
    tenant_id: TenantId,
    resolution_effect_id: str,
) -> ProvisionalResolutionEffect:
    row = _resolution_effect_row(cursor, tenant_id, resolution_effect_id)
    if row is None:
        raise RuntimeError("provisional resolution effect disappeared")
    return _resolution_effect_from_row(row)


def _resolution_effect_from_row(row: dict[str, Any]) -> ProvisionalResolutionEffect:
    return ProvisionalResolutionEffect(
        resolution_effect_id=row["resolution_effect_id"],
        tenant_id=TenantId(row["tenant_id"]),
        resolution_operation_id=row["resolution_operation_id"],
        effect_kind=ProvisionalResolutionEffectKind(row["effect_kind"]),
        effect_key=row["effect_key"],
        object_command_id=row["object_command_id"],
        object_result=_RESOLUTION_EFFECT_ADAPTER.validate_json(
            json.dumps(row["object_result_json"])
        ),
        request_digest=row["request_digest"],
        recorded_at=row["recorded_at"],
    )


def _validate_resolution_effect(
    operation: ProvisionalResolutionOperation,
    request: RecordProvisionalResolutionEffectRequest,
) -> None:
    if request.resolution_operation_id != operation.resolution_operation_id:
        raise ProvisionalResolutionConflict("resolution effect names another operation")
    if request.effect_kind == ProvisionalResolutionEffectKind.OBJECT_REGISTRATION:
        if operation.resolution_kind != ProvisionalResolutionKind.PROMOTE_NEW_OBJECT:
            raise ProvisionalResolutionConflict(
                "only a new-Object promotion accepts an Object registration effect"
            )
        if request.effect_key != "object" or request.object_command_id != (
            f"provisional-object:{operation.resolution_operation_id}"
        ):
            raise ProvisionalResolutionConflict(
                "Object registration effect does not match its deterministic command"
            )
        if not isinstance(request.object_result, ObjectMutationResult):
            raise ProvisionalResolutionConflict(
                "Object registration effect requires an Object mutation result"
            )
        if (
            request.object_result.object.tenant_id != operation.tenant_id
            or request.object_result.disposition
            not in {
                ObjectMutationDisposition.CREATED,
                ObjectMutationDisposition.MATCHED_EXISTING_SOURCE_REFERENCE,
            }
        ):
            raise ProvisionalResolutionConflict(
                "Object registration effect is not a valid register result for this tenant"
            )
        return
    if request.effect_kind == ProvisionalResolutionEffectKind.ALIAS:
        if (
            not request.effect_key.startswith("alias:")
            or not request.object_command_id.startswith(
                f"provisional-alias:{operation.resolution_operation_id}:"
            )
            or not isinstance(request.object_result, ObjectMutationResult)
            or request.object_result.object.tenant_id != operation.tenant_id
            or request.object_result.disposition
            not in {
                ObjectMutationDisposition.ALIAS_ADDED,
                ObjectMutationDisposition.ALIAS_ALREADY_PRESENT,
            }
        ):
            raise ProvisionalResolutionConflict(
                "alias effect is not a valid Object alias mutation for this operation"
            )
        return
    matching_plan = tuple(
        item
        for item in operation.binding_plan
        if request.effect_key == f"binding:{item.ordinal:02d}"
        and request.object_command_id == item.object_command_id
    )
    if len(matching_plan) != 1 or not isinstance(request.object_result, BindingMutationResult):
        raise ProvisionalResolutionConflict(
            "binding effect does not match exactly one planned Object command"
        )
    plan = matching_plan[0]
    binding = request.object_result.binding
    if (
        binding.tenant_id != operation.tenant_id
        or binding.evidence_id != plan.evidence_id
        or binding.mention_observation_id != str(plan.observation_id)
        or binding.extraction_id != str(plan.extraction_id)
    ):
        raise ProvisionalResolutionConflict(
            "binding effect lineage differs from its provisional resolution plan"
        )


def _resolution_family_observation_facts(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
) -> tuple[tuple[str, str, str, str], ...]:
    cursor.execute(
        """
        WITH RECURSIVE member_ids(provisional_identity_id) AS (
            SELECT %s::text
            UNION
            SELECT decision.provisional_identity_id
            FROM entity_resolution.current_provisional_identity_decisions AS decision
            JOIN member_ids
              ON member_ids.provisional_identity_id = decision.target_provisional_identity_id
            WHERE decision.tenant_id = %s
              AND decision.status = 'consolidated'
        )
        SELECT observation.provisional_identity_id, observation.observation_id,
               observation.evidence_id, observation.extraction_id
        FROM member_ids
        JOIN entity_resolution.provisional_identity_observations AS observation
          ON observation.tenant_id = %s
         AND observation.provisional_identity_id = member_ids.provisional_identity_id
        ORDER BY observation.provisional_identity_id, observation.observation_id,
                 observation.evidence_id, observation.extraction_id
        """,
        (str(provisional_identity_id), str(tenant_id), str(tenant_id)),
    )
    return tuple(
        (
            row["provisional_identity_id"],
            row["observation_id"],
            row["evidence_id"],
            row["extraction_id"],
        )
        for row in cursor.fetchall()
    )


def _validate_resolution_completion(
    operation: ProvisionalResolutionOperation,
    request: CompleteProvisionalResolutionRequest,
    rows: tuple[dict[str, Any], ...],
) -> None:
    effects = tuple(_resolution_effect_from_row(row) for row in rows)
    by_key = {effect.effect_key: effect for effect in effects}
    if len(by_key) != len(effects):
        raise ProvisionalResolutionConflict("resolution effects contain duplicate keys")
    if operation.resolution_kind == ProvisionalResolutionKind.CONSOLIDATE_PROVISIONAL_IDENTITY:
        if effects:
            raise ProvisionalResolutionConflict(
                "provisional consolidation cannot carry canonical effects"
            )
        if (
            request.status != ProvisionalIdentityStatus.CONSOLIDATED
            or request.canonical_object_id is not None
            or request.target_provisional_identity_id != operation.target_provisional_identity_id
        ):
            raise ProvisionalResolutionConflict(
                "provisional consolidation completion changed its target"
            )
        return

    object_effect = by_key.pop("object", None)
    if operation.resolution_kind == ProvisionalResolutionKind.PROMOTE_NEW_OBJECT:
        if (
            object_effect is None
            or object_effect.effect_kind != ProvisionalResolutionEffectKind.OBJECT_REGISTRATION
            or not isinstance(object_effect.object_result, ObjectMutationResult)
        ):
            raise ProvisionalResolutionConflict(
                "new-Object promotion requires its registration receipt"
            )
        expected_object_id = object_effect.object_result.object.object_id
        expected_status = (
            ProvisionalIdentityStatus.PROMOTED
            if object_effect.object_result.disposition == ObjectMutationDisposition.CREATED
            else ProvisionalIdentityStatus.CONSOLIDATED
        )
    else:
        if object_effect is not None or operation.target_object_id is None:
            raise ProvisionalResolutionConflict(
                "canonical consolidation cannot carry an Object registration receipt"
            )
        expected_object_id = operation.target_object_id
        expected_status = ProvisionalIdentityStatus.CONSOLIDATED
    if (
        request.canonical_object_id != expected_object_id
        or request.target_provisional_identity_id is not None
        or request.status != expected_status
    ):
        raise ProvisionalResolutionConflict(
            "canonical resolution completion disagrees with its Object result"
        )
    alias_effects = {
        key: effect
        for key, effect in by_key.items()
        if effect.effect_kind == ProvisionalResolutionEffectKind.ALIAS
    }
    for key, effect in alias_effects.items():
        if (
            not key.startswith("alias:")
            or not isinstance(effect.object_result, ObjectMutationResult)
            or effect.object_result.object.object_id != expected_object_id
        ):
            raise ProvisionalResolutionConflict("alias effect targets another canonical Object")
        by_key.pop(key)
    expected_binding_keys = {f"binding:{item.ordinal:02d}" for item in operation.binding_plan}
    if set(by_key) != expected_binding_keys:
        raise ProvisionalResolutionConflict(
            "canonical resolution has not recorded every planned binding effect"
        )
    for effect in by_key.values():
        if (
            effect.effect_kind != ProvisionalResolutionEffectKind.BINDING
            or not isinstance(effect.object_result, BindingMutationResult)
            or effect.object_result.binding.resolution_kind != ResolutionKind.RESOLVED
            or effect.object_result.binding.object_ids != (expected_object_id,)
        ):
            raise ProvisionalResolutionConflict(
                "planned binding effect did not resolve to the canonical Object"
            )


def _insert_formation_command(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
    request_digest: str,
    provisional_identity_id: ProvisionalIdentityId,
    disposition: ProvisionalMutationDisposition,
    recorded_at: datetime,
) -> None:
    cursor.execute(
        """
        INSERT INTO entity_resolution.provisional_formation_commands (
            tenant_id, command_id, request_digest, provisional_identity_id,
            disposition, recorded_at
        ) VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            command_id,
            request_digest,
            str(provisional_identity_id),
            disposition.value,
            recorded_at,
        ),
    )


def _formation_command(cursor: Any, tenant_id: TenantId, command_id: str) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_formation_commands
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _insert_observation(
    cursor: Any,
    *,
    tenant_id: TenantId,
    provisional_observation_id: ProvisionalObservationId,
    provisional_identity_id: ProvisionalIdentityId,
    observation_id: Any,
    evidence_id: EvidenceId,
    extraction_id: Any,
    role: ProvisionalObservationRole,
    independence_key: str,
    command_id: str,
    request_digest: str,
    recorded_at: datetime,
    ambiguity_case_id: Any,
    ambiguity_attempt_id: Any,
) -> None:
    cursor.execute(
        """
        INSERT INTO entity_resolution.provisional_identity_observations (
            tenant_id, provisional_observation_id, provisional_identity_id,
            observation_id, evidence_id, extraction_id, role, independence_key,
            command_id, request_digest, recorded_at,
            ambiguity_case_id, ambiguity_attempt_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            str(provisional_observation_id),
            str(provisional_identity_id),
            str(observation_id),
            str(evidence_id),
            str(extraction_id),
            role.value,
            independence_key,
            command_id,
            request_digest,
            recorded_at,
            None if ambiguity_case_id is None else str(ambiguity_case_id),
            None if ambiguity_attempt_id is None else str(ambiguity_attempt_id),
        ),
    )


def _observation_row(
    cursor: Any,
    tenant_id: TenantId,
    provisional_observation_id: ProvisionalObservationId,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_identity_observations
        WHERE tenant_id = %s AND provisional_observation_id = %s
        """,
        (str(tenant_id), str(provisional_observation_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_observation(
    cursor: Any,
    tenant_id: TenantId,
    provisional_observation_id: ProvisionalObservationId,
) -> ProvisionalObservation:
    row = _observation_row(cursor, tenant_id, provisional_observation_id)
    if row is None:
        raise RuntimeError("provisional observation disappeared")
    return _observation_from_row(row)


def _observation_from_row(row: dict[str, Any]) -> ProvisionalObservation:
    return ProvisionalObservation(
        provisional_observation_id=ProvisionalObservationId(row["provisional_observation_id"]),
        tenant_id=TenantId(row["tenant_id"]),
        provisional_identity_id=ProvisionalIdentityId(row["provisional_identity_id"]),
        observation_id=row["observation_id"],
        evidence_id=EvidenceId(row["evidence_id"]),
        extraction_id=row["extraction_id"],
        role=ProvisionalObservationRole(row["role"]),
        independence_key=row["independence_key"],
        ambiguity_case_id=row.get("ambiguity_case_id"),
        ambiguity_attempt_id=row.get("ambiguity_attempt_id"),
        command_id=row["command_id"],
        request_digest=row["request_digest"],
        recorded_at=row["recorded_at"],
    )


def _observation_command(
    cursor: Any, tenant_id: TenantId, command_id: str
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_observation_commands
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _transition_command(cursor: Any, tenant_id: TenantId, command_id: str) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM entity_resolution.provisional_transition_commands
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _observation_count(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
) -> int:
    cursor.execute(
        """
        SELECT count(*) AS observation_count
        FROM entity_resolution.provisional_identity_observations
        WHERE tenant_id = %s AND provisional_identity_id = %s
        """,
        (str(tenant_id), str(provisional_identity_id)),
    )
    row = cursor.fetchone()
    return 0 if row is None else int(row["observation_count"])


def _visible_observation_evidence_ids(
    cursor: Any,
    tenant_id: TenantId,
    provisional_identity_id: ProvisionalIdentityId,
    principal: PrincipalContext,
    evidence_reader: EvidenceReader,
) -> tuple[EvidenceId, ...]:
    cursor.execute(
        """
        SELECT evidence_id
        FROM entity_resolution.provisional_identity_observations
        WHERE tenant_id = %s AND provisional_identity_id = %s
        ORDER BY evidence_id
        """,
        (str(tenant_id), str(provisional_identity_id)),
    )
    return tuple(
        sorted(
            {
                EvidenceId(row["evidence_id"])
                for row in cursor.fetchall()
                if evidence_reader.get(
                    tenant_id,
                    EvidenceId(row["evidence_id"]),
                    principal,
                )
                is not None
            },
            key=str,
        )
    )
