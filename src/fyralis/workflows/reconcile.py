import hashlib
import json
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Protocol

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from fyralis.evidence import (
    EvidenceOutbox,
    EvidenceReader,
    EvidenceRouteEvent,
    EvidenceVisibilityReader,
    SemanticRoute,
)
from fyralis.foundation import (
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    SystemClock,
    TenantId,
)
from fyralis.memory import MemoryConflict, MemoryReader, Proposition
from fyralis.objects import (
    EvidenceObjectBinding,
    ObjectEventKind,
    ObjectMerge,
    ObjectOutbox,
    ObjectOutboxEvent,
    ObjectReader,
)
from fyralis.retrieval import (
    BootstrapMode,
    Bootstrapper,
    BootstrapRequest,
    ExposureResolver,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalBudgetExceeded,
    RetrievalError,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunBusy,
    SemanticRunLeaseLost,
    SemanticRunOutcome,
    SemanticRunRequest,
)
from fyralis.workflows.errors import (
    ReconciliationClaimConflict,
    ReconciliationEventConflict,
    ReconciliationScopeConflict,
)
from fyralis.workflows.ingest import SemanticRunner
from fyralis.workflows.types import (
    ReconciliationAttempt,
    ReconciliationAttemptStatus,
    ReconciliationScope,
    ReconciliationStatus,
    ReconciliationTarget,
    ReconciliationTargetStatus,
    ReconciliationTelemetry,
    ReconciliationTriggerKind,
    ReconciliationWorkResult,
)

ConnectionFactory = Callable[[], Connection[Any]]
_PRINCIPAL_COVERAGE_TARGET_LIMIT = 10


class ReconciliationFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class ReconciliationBootstrapper(Bootstrapper, ExposureResolver, Protocol):
    """Bootstrap and independently expose exact canonical reconciliation targets."""


@dataclass(frozen=True)
class ReconciliationImpact:
    impact_root_id: PropositionId
    proposition_id: PropositionId
    expected_version: int


@dataclass(frozen=True)
class _Transition:
    tenant_id: TenantId
    trigger_source: str
    event_id: str
    event_digest: str
    trigger_kind: ReconciliationTriggerKind
    subject_key: str
    old_head_evidence_id: EvidenceId | None
    new_head_evidence_id: EvidenceId | None
    binding_id: str | None
    merge_id: str | None
    instruction: str
    impacts: tuple[ReconciliationImpact, ...]


@dataclass(frozen=True)
class _Claim:
    scope: ReconciliationScope
    target: ReconciliationTarget
    attempt: ReconciliationAttempt


@dataclass(frozen=True)
class _AdmissionClaim:
    scope: ReconciliationScope
    generation: int
    attempt: ReconciliationAttempt


class ReconciliationImpactSelector:
    """Select only current descendants whose formation basis is affected."""

    def __init__(self, memory: MemoryReader) -> None:
        self._memory = memory

    def for_source_revision(
        self,
        tenant_id: TenantId,
        old_evidence_id: EvidenceId,
        principal: PrincipalContext,
    ) -> tuple[ReconciliationImpact, ...]:
        candidates = self._all_by_evidence(
            tenant_id,
            frozenset({old_evidence_id}),
            principal,
        )
        roots = {
            proposition.proposition_id
            for proposition in candidates
            if old_evidence_id in proposition.basis_evidence_ids
        }
        return self._current_impacts(tenant_id, roots, principal)

    def for_binding_correction(
        self,
        tenant_id: TenantId,
        binding: EvidenceObjectBinding,
        principal: PrincipalContext,
    ) -> tuple[ReconciliationImpact, ...]:
        return self.for_source_revision(tenant_id, binding.evidence_id, principal)

    def for_object_merge(
        self,
        tenant_id: TenantId,
        merge: ObjectMerge,
        principal: PrincipalContext,
    ) -> tuple[ReconciliationImpact, ...]:
        current = self._all_current_for_objects(
            tenant_id,
            frozenset({merge.source_object_id}),
            principal,
        )
        return tuple(
            ReconciliationImpact(
                impact_root_id=self._root_id(tenant_id, item, principal),
                proposition_id=item.proposition_id,
                expected_version=item.proposition_version,
            )
            for item in sorted(current, key=lambda proposition: str(proposition.proposition_id))
        )

    def _all_by_evidence(
        self,
        tenant_id: TenantId,
        evidence_ids: frozenset[EvidenceId],
        principal: PrincipalContext,
    ) -> tuple[Proposition, ...]:
        # Impact formation must observe one database statement. Independent keyset pages
        # can miss a concurrent hash-derived Proposition ID that sorts behind the cursor.
        return self._memory.by_evidence(tenant_id, evidence_ids, principal)

    def _all_current_for_objects(
        self,
        tenant_id: TenantId,
        object_ids: frozenset[ObjectId],
        principal: PrincipalContext,
    ) -> tuple[Proposition, ...]:
        return self._memory.current_for_objects(tenant_id, object_ids, principal)

    def current_for_root(
        self,
        tenant_id: TenantId,
        impact_root_id: PropositionId,
        principal: PrincipalContext,
    ) -> Proposition | None:
        history = self._memory.history(tenant_id, impact_root_id, principal)
        return next((item for item in reversed(history.propositions) if item.is_current), None)

    def latest_for_root(
        self,
        tenant_id: TenantId,
        impact_root_id: PropositionId,
        principal: PrincipalContext,
    ) -> Proposition | None:
        history = self._memory.history(tenant_id, impact_root_id, principal)
        return None if not history.propositions else history.propositions[-1]

    def _current_impacts(
        self,
        tenant_id: TenantId,
        proposition_ids: set[PropositionId],
        principal: PrincipalContext,
    ) -> tuple[ReconciliationImpact, ...]:
        by_root: dict[PropositionId, ReconciliationImpact] = {}
        for proposition_id in sorted(proposition_ids, key=str):
            history = self._memory.history(tenant_id, proposition_id, principal)
            if not history.propositions:
                continue
            root = history.propositions[0].proposition_id
            current = next(
                (item for item in reversed(history.propositions) if item.is_current),
                None,
            )
            if current is not None:
                by_root[root] = ReconciliationImpact(
                    impact_root_id=root,
                    proposition_id=current.proposition_id,
                    expected_version=current.proposition_version,
                )
        return tuple(by_root[root] for root in sorted(by_root, key=str))

    def _root_id(
        self,
        tenant_id: TenantId,
        proposition: Proposition,
        principal: PrincipalContext,
    ) -> PropositionId:
        history = self._memory.history(tenant_id, proposition.proposition_id, principal)
        return (
            proposition.proposition_id
            if not history.propositions
            else history.propositions[0].proposition_id
        )


class PostgresReconciliationStore:
    """Durable coalesced scopes, target leases, exact snapshots and coverage receipts."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_visibility: EvidenceVisibilityReader | None = None,
        memory_reader: MemoryReader | None = None,
        object_reader: ObjectReader | None = None,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._evidence_visibility = evidence_visibility
        self._memory_reader = memory_reader
        self._object_reader = object_reader
        self._clock = clock or SystemClock()

    def schedule(
        self,
        transition: _Transition,
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        max_attempts: int,
    ) -> ReconciliationScope:
        if principal.tenant_id != transition.tenant_id:
            raise ReconciliationEventConflict("transition subject and Principal tenants differ")
        tenant_id = principal.tenant_id
        now = self._clock.now()
        principal_digest = _digest(principal)
        config_digest = _execution_config_digest(config, max_attempts)
        scope_id = _scope_id(tenant_id, transition.trigger_kind, transition.subject_key)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"reconciliation:{tenant_id}:{transition.trigger_kind}:{transition.subject_key}",
            )
            cursor.execute(
                """
                SELECT event_digest, scope_id
                FROM workflow_reconciliation.triggers
                WHERE tenant_id = %s AND trigger_source = %s AND event_id = %s
                """,
                (str(tenant_id), transition.trigger_source, transition.event_id),
            )
            replay = cursor.fetchone()
            if replay is not None:
                if replay["event_digest"] != transition.event_digest:
                    raise ReconciliationEventConflict(
                        "reconciliation event replay changed immutable input"
                    )
                return _required_scope(cursor, tenant_id, replay["scope_id"])

            cursor.execute(
                """
                SELECT * FROM workflow_reconciliation.scopes
                WHERE tenant_id = %s AND trigger_kind = %s AND subject_key = %s
                FOR UPDATE
                """,
                (str(tenant_id), transition.trigger_kind.value, transition.subject_key),
            )
            existing = cursor.fetchone()
            if existing is None:
                generation = 1
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.scopes (
                        tenant_id, scope_id, trigger_kind, subject_key,
                        old_head_evidence_id, new_head_evidence_id, binding_id, merge_id,
                        instruction, generation, status, principal_digest, config_digest,
                        created_at, updated_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, 1, 'pending', %s, %s, %s, %s
                    )
                    """,
                    (
                        str(tenant_id),
                        scope_id,
                        transition.trigger_kind.value,
                        transition.subject_key,
                        _optional_id(transition.old_head_evidence_id),
                        _optional_id(transition.new_head_evidence_id),
                        transition.binding_id,
                        transition.merge_id,
                        transition.instruction,
                        principal_digest,
                        config_digest,
                        now,
                        now,
                    ),
                )
            else:
                generation = int(existing["generation"]) + 1
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admission_attempts AS attempt
                    SET status = 'retryable', error_code = 'generation_advanced',
                        finished_at = %s
                    FROM workflow_reconciliation.admissions AS admission
                    WHERE attempt.tenant_id = admission.tenant_id
                      AND attempt.scope_id = admission.scope_id
                      AND attempt.generation = admission.generation
                      AND attempt.attempt_number = admission.current_attempt
                      AND attempt.tenant_id = %s AND attempt.scope_id = %s
                      AND attempt.generation = %s AND attempt.status = 'running'
                    """,
                    (now, str(tenant_id), scope_id, int(existing["generation"])),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admissions
                    SET status = 'superseded', lease_until = NULL, claimed_by = NULL,
                        last_outcome = NULL, last_error_code = 'generation_advanced',
                        updated_at = %s, settled_at = NULL
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                      AND status IN ('pending', 'running', 'failed')
                    """,
                    (now, str(tenant_id), scope_id, int(existing["generation"])),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.attempts AS attempt
                    SET status = 'retryable', error_code = 'generation_advanced',
                        finished_at = %s
                    FROM workflow_reconciliation.targets AS target
                    WHERE attempt.tenant_id = target.tenant_id
                      AND attempt.scope_id = target.scope_id
                      AND attempt.impact_root_id = target.impact_root_id
                      AND attempt.attempt_number = target.current_attempt
                      AND attempt.tenant_id = %s AND attempt.scope_id = %s
                      AND attempt.status = 'running'
                    """,
                    (now, str(tenant_id), scope_id),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.scopes
                    SET old_head_evidence_id = %s, new_head_evidence_id = %s,
                        binding_id = %s, merge_id = %s, instruction = %s,
                        generation = %s, status = 'pending', principal_digest = %s,
                        config_digest = %s, last_error_code = NULL,
                        updated_at = %s, completed_at = NULL
                    WHERE tenant_id = %s AND scope_id = %s
                    """,
                    (
                        _optional_id(transition.old_head_evidence_id),
                        _optional_id(transition.new_head_evidence_id),
                        transition.binding_id,
                        transition.merge_id,
                        transition.instruction,
                        generation,
                        principal_digest,
                        config_digest,
                        now,
                        str(tenant_id),
                        scope_id,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.targets
                    SET required_generation = %s, settled_generation = NULL,
                        status = 'pending', lease_until = NULL, claimed_by = NULL,
                        last_outcome = NULL, last_error_code = NULL,
                        updated_at = %s, settled_at = NULL
                    WHERE tenant_id = %s AND scope_id = %s
                    """,
                    (generation, now, str(tenant_id), scope_id),
                )

            for impact in transition.impacts:
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.targets (
                        tenant_id, scope_id, impact_root_id, proposition_id,
                        expected_version, required_generation, status, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s)
                    ON CONFLICT (tenant_id, scope_id, impact_root_id) DO UPDATE
                    SET proposition_id = EXCLUDED.proposition_id,
                        expected_version = EXCLUDED.expected_version,
                        required_generation = EXCLUDED.required_generation,
                        settled_generation = NULL, status = 'pending',
                        lease_until = NULL, claimed_by = NULL, last_outcome = NULL,
                        last_error_code = NULL, updated_at = EXCLUDED.updated_at,
                        settled_at = NULL
                    """,
                    (
                        str(tenant_id),
                        scope_id,
                        str(impact.impact_root_id),
                        str(impact.proposition_id),
                        impact.expected_version,
                        generation,
                        now,
                    ),
                )
            cursor.execute(
                """
                SELECT count(*) AS target_count
                FROM workflow_reconciliation.targets
                WHERE tenant_id = %s AND scope_id = %s AND required_generation = %s
                """,
                (str(tenant_id), scope_id, generation),
            )
            count_row = cursor.fetchone()
            if count_row is None:
                raise RuntimeError("failed to count reconciliation targets")
            if transition.trigger_kind == ReconciliationTriggerKind.SOURCE_REVISION:
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.admissions (
                        tenant_id, scope_id, generation, status, updated_at
                    ) VALUES (%s, %s, %s, 'pending', %s)
                    """,
                    (str(tenant_id), scope_id, generation, now),
                )
            elif int(count_row["target_count"]) == 0:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.scopes
                    SET status = 'complete', completed_at = %s, updated_at = %s
                    WHERE tenant_id = %s AND scope_id = %s
                    """,
                    (now, now, str(tenant_id), scope_id),
                )
            cursor.execute(
                """
                INSERT INTO workflow_reconciliation.triggers (
                    tenant_id, trigger_source, event_id, event_digest,
                    scope_id, generation, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(tenant_id),
                    transition.trigger_source,
                    transition.event_id,
                    transition.event_digest,
                    scope_id,
                    generation,
                    now,
                ),
            )
            return _required_scope(cursor, tenant_id, scope_id)

    def claim_admission(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        max_attempts: int,
        worker_id: str,
        lease_duration: timedelta,
    ) -> _AdmissionClaim | None:
        if not worker_id.strip():
            raise ValueError("reconciliation worker_id cannot be blank")
        now = self._clock.now()
        lease_until = now + lease_duration
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT admission.*, scope.principal_digest, scope.config_digest
                FROM workflow_reconciliation.admissions AS admission
                JOIN workflow_reconciliation.scopes AS scope
                  ON scope.tenant_id = admission.tenant_id
                 AND scope.scope_id = admission.scope_id
                 AND scope.generation = admission.generation
                WHERE admission.tenant_id = %s
                  AND scope.status IN ('pending', 'running')
                  AND (
                      scope.trigger_kind <> 'source_revision'
                      OR (
                          NOT EXISTS (
                              SELECT 1
                              FROM evidence.route_outbox AS route
                              WHERE route.tenant_id = scope.tenant_id
                                AND route.evidence_id = scope.old_head_evidence_id
                                AND route.semantic_route = 'assimilate'
                                AND route.status <> 'published'
                          )
                          AND NOT EXISTS (
                              SELECT 1
                              FROM workflow_assimilation.jobs AS job
                              WHERE job.tenant_id = scope.tenant_id
                                AND job.evidence_id = scope.old_head_evidence_id
                                AND job.status IN ('running', 'retryable')
                          )
                          AND NOT EXISTS (
                              SELECT 1
                              FROM workflow_assimilation.batch_members AS member
                              JOIN workflow_assimilation.batches AS batch
                                ON batch.tenant_id = member.tenant_id
                               AND batch.batch_id = member.batch_id
                              WHERE member.tenant_id = scope.tenant_id
                                AND member.evidence_id = scope.old_head_evidence_id
                                AND batch.status IN ('running', 'retryable')
                          )
                      )
                  )
                  AND (
                      admission.status = 'pending'
                      OR (admission.status = 'running' AND admission.lease_until <= %s)
                  )
                ORDER BY admission.updated_at, admission.scope_id
                FOR UPDATE OF admission SKIP LOCKED
                LIMIT 1
                """,
                (str(tenant_id), now),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            _require_execution_identity(row, principal, config, max_attempts)
            scope_id = row["scope_id"]
            generation = int(row["generation"])
            if row["status"] == "running":
                attempt_number = int(row["current_attempt"])
            else:
                attempt_number = int(row["current_attempt"]) + 1
                semantic_run_id = _admission_run_id(
                    tenant_id,
                    scope_id,
                    generation,
                    attempt_number,
                )
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.admission_attempts (
                        tenant_id, scope_id, generation, attempt_number,
                        semantic_run_id, status, started_at
                    ) VALUES (%s, %s, %s, %s, %s, 'running', %s)
                    """,
                    (
                        str(tenant_id),
                        scope_id,
                        generation,
                        attempt_number,
                        str(semantic_run_id),
                        now,
                    ),
                )
            cursor.execute(
                """
                UPDATE workflow_reconciliation.admissions
                SET status = 'running', current_attempt = %s, lease_until = %s,
                    claimed_by = %s, last_error_code = NULL, updated_at = %s
                WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                """,
                (
                    attempt_number,
                    lease_until,
                    worker_id,
                    now,
                    str(tenant_id),
                    scope_id,
                    generation,
                ),
            )
            cursor.execute(
                """
                UPDATE workflow_reconciliation.scopes
                SET status = 'running', last_error_code = NULL, updated_at = %s
                WHERE tenant_id = %s AND scope_id = %s
                """,
                (now, str(tenant_id), scope_id),
            )
            return _load_admission_claim(
                cursor,
                tenant_id,
                scope_id,
                generation,
                attempt_number,
            )

    def claim_target(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        max_attempts: int,
        worker_id: str,
        lease_duration: timedelta,
    ) -> _Claim | None:
        if not worker_id.strip():
            raise ValueError("reconciliation worker_id cannot be blank")
        now = self._clock.now()
        lease_until = now + lease_duration
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT target.*, scope.principal_digest, scope.config_digest
                FROM workflow_reconciliation.targets AS target
                JOIN workflow_reconciliation.scopes AS scope
                  ON scope.tenant_id = target.tenant_id AND scope.scope_id = target.scope_id
                WHERE target.tenant_id = %s
                  AND target.required_generation = scope.generation
                  AND scope.trigger_kind <> 'source_revision'
                  AND scope.status IN ('pending', 'running')
                  AND (
                      target.status = 'pending'
                      OR (target.status = 'running' AND target.lease_until <= %s)
                  )
                ORDER BY target.updated_at, target.scope_id, target.impact_root_id
                FOR UPDATE OF target SKIP LOCKED
                LIMIT 1
                """,
                (str(tenant_id), now),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            _require_execution_identity(row, principal, config, max_attempts)
            scope_id = row["scope_id"]
            impact_root_id = row["impact_root_id"]
            if row["status"] == ReconciliationTargetStatus.RUNNING.value:
                attempt_number = int(row["current_attempt"])
            else:
                attempt_number = int(row["current_attempt"]) + 1
                semantic_run_id = _semantic_run_id(
                    tenant_id,
                    scope_id,
                    PropositionId(impact_root_id),
                    int(row["required_generation"]),
                    attempt_number,
                )
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.attempts (
                        tenant_id, scope_id, impact_root_id, attempt_number,
                        generation, semantic_run_id, status, started_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'running', %s)
                    """,
                    (
                        str(tenant_id),
                        scope_id,
                        impact_root_id,
                        attempt_number,
                        row["required_generation"],
                        str(semantic_run_id),
                        now,
                    ),
                )
            cursor.execute(
                """
                UPDATE workflow_reconciliation.targets
                SET status = 'running', current_attempt = %s, lease_until = %s,
                    claimed_by = %s, last_error_code = NULL, updated_at = %s
                WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                """,
                (
                    attempt_number,
                    lease_until,
                    worker_id,
                    now,
                    str(tenant_id),
                    scope_id,
                    impact_root_id,
                ),
            )
            cursor.execute(
                """
                UPDATE workflow_reconciliation.scopes
                SET status = 'running', last_error_code = NULL, updated_at = %s
                WHERE tenant_id = %s AND scope_id = %s
                """,
                (now, str(tenant_id), scope_id),
            )
            return _load_claim(
                cursor,
                tenant_id,
                scope_id,
                PropositionId(impact_root_id),
                attempt_number,
            )

    def retarget_admission(
        self,
        claim: _AdmissionClaim,
        worker_id: str,
        impacts: dict[PropositionId, ReconciliationImpact],
    ) -> _AdmissionClaim:
        """Synchronize the source-revision impact set before its snapshot is frozen."""

        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _require_admission_claim(cursor, claim, worker_id)
            cursor.execute(
                """
                SELECT retrieval_snapshot
                FROM workflow_reconciliation.admission_attempts
                WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                  AND attempt_number = %s
                FOR UPDATE
                """,
                (
                    str(claim.scope.tenant_id),
                    claim.scope.scope_id,
                    claim.generation,
                    claim.attempt.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None or row["retrieval_snapshot"] is not None:
                raise ReconciliationClaimConflict(
                    "a frozen source-revision attempt cannot change targets"
                )
            current_targets = tuple(
                item for item in claim.scope.targets if item.required_generation == claim.generation
            )
            if not {item.impact_root_id for item in current_targets} <= set(impacts):
                raise ReconciliationClaimConflict(
                    "source-revision retargeting cannot discard a durable affected root"
                )
            now = self._clock.now()
            for impact in impacts.values():
                cursor.execute(
                    """
                    INSERT INTO workflow_reconciliation.targets (
                        tenant_id, scope_id, impact_root_id, proposition_id,
                        expected_version, required_generation, status, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, 'pending', %s)
                    ON CONFLICT (tenant_id, scope_id, impact_root_id) DO UPDATE
                    SET proposition_id = EXCLUDED.proposition_id,
                        expected_version = EXCLUDED.expected_version,
                        required_generation = EXCLUDED.required_generation,
                        settled_generation = NULL,
                        status = 'pending',
                        lease_until = NULL,
                        claimed_by = NULL,
                        last_outcome = NULL,
                        last_error_code = NULL,
                        updated_at = EXCLUDED.updated_at,
                        settled_at = NULL
                    """,
                    (
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(impact.impact_root_id),
                        str(impact.proposition_id),
                        impact.expected_version,
                        claim.generation,
                        now,
                    ),
                )
            return _load_admission_claim(
                cursor,
                claim.scope.tenant_id,
                claim.scope.scope_id,
                claim.generation,
                claim.attempt.attempt_number,
            )

    def retarget(
        self,
        claim: _Claim,
        worker_id: str,
        proposition: Proposition,
    ) -> _Claim:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _require_claim(cursor, claim, worker_id)
            cursor.execute(
                """
                SELECT retrieval_snapshot FROM workflow_reconciliation.attempts
                WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                  AND attempt_number = %s
                FOR UPDATE
                """,
                (
                    str(claim.scope.tenant_id),
                    claim.scope.scope_id,
                    str(claim.target.impact_root_id),
                    claim.attempt.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None or row["retrieval_snapshot"] is not None:
                raise ReconciliationClaimConflict(
                    "a frozen reconciliation attempt cannot change target"
                )
            cursor.execute(
                """
                UPDATE workflow_reconciliation.targets
                SET proposition_id = %s, expected_version = %s, updated_at = %s
                WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                """,
                (
                    str(proposition.proposition_id),
                    proposition.proposition_version,
                    self._clock.now(),
                    str(claim.scope.tenant_id),
                    claim.scope.scope_id,
                    str(claim.target.impact_root_id),
                ),
            )
            return _load_claim(
                cursor,
                claim.scope.tenant_id,
                claim.scope.scope_id,
                claim.target.impact_root_id,
                claim.attempt.attempt_number,
            )

    def record_snapshot(
        self,
        claim: _Claim,
        worker_id: str,
        snapshot: RetrievalSnapshot,
    ) -> _Claim:
        if snapshot.scope_id != claim.attempt.semantic_run_id:
            raise ReconciliationScopeConflict(
                "Retrieval snapshot and reconciliation semantic run scopes differ"
            )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _require_claim(cursor, claim, worker_id)
            cursor.execute(
                """
                SELECT retrieval_snapshot FROM workflow_reconciliation.attempts
                WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                  AND attempt_number = %s
                FOR UPDATE
                """,
                (
                    str(claim.scope.tenant_id),
                    claim.scope.scope_id,
                    str(claim.target.impact_root_id),
                    claim.attempt.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                raise ReconciliationClaimConflict("reconciliation attempt is missing")
            if row["retrieval_snapshot"] is not None:
                existing = RetrievalSnapshot.model_validate_json(
                    json.dumps(row["retrieval_snapshot"])
                )
                if existing != snapshot:
                    raise ReconciliationScopeConflict(
                        "reconciliation replay changed its frozen Retrieval snapshot"
                    )
            else:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.attempts SET retrieval_snapshot = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                      AND attempt_number = %s
                    """,
                    (
                        Jsonb(snapshot.model_dump(mode="json")),
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                        claim.attempt.attempt_number,
                    ),
                )
            return _load_claim(
                cursor,
                claim.scope.tenant_id,
                claim.scope.scope_id,
                claim.target.impact_root_id,
                claim.attempt.attempt_number,
            )

    def record_admission_snapshot(
        self,
        claim: _AdmissionClaim,
        worker_id: str,
        snapshot: RetrievalSnapshot,
    ) -> _AdmissionClaim:
        if snapshot.scope_id != claim.attempt.semantic_run_id:
            raise ReconciliationScopeConflict(
                "Retrieval snapshot and reconciliation admission scopes differ"
            )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _require_admission_claim(cursor, claim, worker_id)
            cursor.execute(
                """
                SELECT retrieval_snapshot
                FROM workflow_reconciliation.admission_attempts
                WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                  AND attempt_number = %s
                FOR UPDATE
                """,
                (
                    str(claim.scope.tenant_id),
                    claim.scope.scope_id,
                    claim.generation,
                    claim.attempt.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                raise ReconciliationClaimConflict("reconciliation admission attempt is missing")
            if row["retrieval_snapshot"] is not None:
                existing = RetrievalSnapshot.model_validate_json(
                    json.dumps(row["retrieval_snapshot"])
                )
                if existing != snapshot:
                    raise ReconciliationScopeConflict(
                        "reconciliation admission replay changed its frozen Retrieval snapshot"
                    )
            else:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admission_attempts
                    SET retrieval_snapshot = %s
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                      AND attempt_number = %s
                    """,
                    (
                        Jsonb(snapshot.model_dump(mode="json")),
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                        claim.attempt.attempt_number,
                    ),
                )
            return _load_admission_claim(
                cursor,
                claim.scope.tenant_id,
                claim.scope.scope_id,
                claim.generation,
                claim.attempt.attempt_number,
            )

    def record_admission_outcome(
        self,
        claim: _AdmissionClaim,
        worker_id: str,
        outcome: SemanticRunOutcome,
        *,
        max_attempts: int,
    ) -> ReconciliationScope:
        if outcome.semantic_run_id != claim.attempt.semantic_run_id:
            raise ReconciliationClaimConflict("reconciliation admission outcome run ID changed")
        successful = outcome.disposition in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_NO_CHANGE,
        }
        if successful:
            return self._finish_admission(
                claim,
                worker_id,
                outcome=outcome,
                error_code=None,
            )
        retryable = (
            outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
            and claim.attempt.attempt_number < max_attempts
        )
        return self._finish_admission(
            claim,
            worker_id,
            outcome=outcome,
            error_code=outcome.error_code or outcome.disposition.value,
            retryable=retryable,
        )

    def record_admission_error(
        self,
        claim: _AdmissionClaim,
        worker_id: str,
        error_code: str,
        *,
        max_attempts: int,
    ) -> ReconciliationScope:
        return self._finish_admission(
            claim,
            worker_id,
            outcome=None,
            error_code=error_code,
            retryable=claim.attempt.attempt_number < max_attempts,
        )

    def _finish_admission(
        self,
        claim: _AdmissionClaim,
        worker_id: str,
        *,
        outcome: SemanticRunOutcome | None,
        error_code: str | None,
        retryable: bool = False,
    ) -> ReconciliationScope:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT generation FROM workflow_reconciliation.scopes
                WHERE tenant_id = %s AND scope_id = %s FOR UPDATE
                """,
                (str(claim.scope.tenant_id), claim.scope.scope_id),
            )
            scope_row = cursor.fetchone()
            if scope_row is None:
                raise ReconciliationScopeConflict("reconciliation scope is missing")
            if int(scope_row["generation"]) != claim.generation:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admission_attempts
                    SET status = 'retryable', error_code = 'generation_advanced',
                        finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                        claim.attempt.attempt_number,
                    ),
                )
                return _required_scope(cursor, claim.scope.tenant_id, claim.scope.scope_id)
            _require_admission_claim(cursor, claim, worker_id)
            outcome_json = None if outcome is None else Jsonb(outcome.model_dump(mode="json"))
            outcome_reference = (
                None
                if outcome is None
                else Jsonb(
                    {
                        "admission_attempt": claim.attempt.attempt_number,
                        "generation": claim.generation,
                    }
                )
            )
            if error_code is None:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admission_attempts
                    SET status = 'settled', outcome = %s, finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        outcome_json,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                        claim.attempt.attempt_number,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admissions
                    SET status = 'settled', lease_until = NULL, claimed_by = NULL,
                        last_outcome = %s, last_error_code = NULL,
                        updated_at = %s, settled_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                    """,
                    (
                        outcome_reference,
                        now,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.targets
                    SET status = 'settled', settled_generation = required_generation,
                        lease_until = NULL, claimed_by = NULL, last_outcome = %s,
                        last_error_code = NULL, updated_at = %s, settled_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND required_generation = %s
                    """,
                    (
                        outcome_reference,
                        now,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                    ),
                )
            else:
                attempt_status = "retryable" if retryable else "failed"
                admission_status = "pending" if retryable else "failed"
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admission_attempts
                    SET status = %s, outcome = %s, error_code = %s, finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        attempt_status,
                        outcome_json,
                        error_code,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                        claim.attempt.attempt_number,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.admissions
                    SET status = %s, lease_until = NULL, claimed_by = NULL,
                        last_outcome = %s, last_error_code = %s,
                        updated_at = %s, settled_at = NULL
                    WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                    """,
                    (
                        admission_status,
                        None if retryable else outcome_reference,
                        None if retryable else error_code,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        claim.generation,
                    ),
                )
                if not retryable:
                    cursor.execute(
                        """
                        UPDATE workflow_reconciliation.targets
                        SET status = 'failed', settled_generation = NULL,
                            lease_until = NULL, claimed_by = NULL, last_outcome = %s,
                            last_error_code = %s, updated_at = %s, settled_at = NULL
                        WHERE tenant_id = %s AND scope_id = %s
                          AND required_generation = %s
                        """,
                        (
                            outcome_reference,
                            error_code,
                            now,
                            str(claim.scope.tenant_id),
                            claim.scope.scope_id,
                            claim.generation,
                        ),
                    )
            _update_scope_status(cursor, claim.scope.tenant_id, claim.scope.scope_id, now)
            return _required_scope(cursor, claim.scope.tenant_id, claim.scope.scope_id)

    def record_outcome(
        self,
        claim: _Claim,
        worker_id: str,
        outcome: SemanticRunOutcome,
        *,
        max_attempts: int,
    ) -> ReconciliationScope:
        if outcome.semantic_run_id != claim.attempt.semantic_run_id:
            raise ReconciliationClaimConflict("reconciliation outcome run ID changed")
        successful = outcome.disposition in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_NO_CHANGE,
        }
        if successful:
            return self._finish(claim, worker_id, outcome=outcome, error_code=None)
        retryable = (
            outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
            and claim.attempt.attempt_number < max_attempts
        )
        error_code = outcome.error_code or outcome.disposition.value
        return self._finish(
            claim,
            worker_id,
            outcome=outcome,
            error_code=error_code,
            retryable=retryable,
        )

    def record_error(
        self,
        claim: _Claim,
        worker_id: str,
        error_code: str,
        *,
        max_attempts: int,
    ) -> ReconciliationScope:
        return self._finish(
            claim,
            worker_id,
            outcome=None,
            error_code=error_code,
            retryable=claim.attempt.attempt_number < max_attempts,
        )

    def _finish(
        self,
        claim: _Claim,
        worker_id: str,
        *,
        outcome: SemanticRunOutcome | None,
        error_code: str | None,
        retryable: bool = False,
    ) -> ReconciliationScope:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT generation FROM workflow_reconciliation.scopes
                WHERE tenant_id = %s AND scope_id = %s FOR UPDATE
                """,
                (str(claim.scope.tenant_id), claim.scope.scope_id),
            )
            scope_row = cursor.fetchone()
            if scope_row is None:
                raise ReconciliationScopeConflict("reconciliation scope is missing")
            latest_generation = int(scope_row["generation"])
            if latest_generation != claim.attempt.generation:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.attempts
                    SET status = 'retryable', error_code = 'generation_advanced',
                        finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                        claim.attempt.attempt_number,
                    ),
                )
                return _required_scope(cursor, claim.scope.tenant_id, claim.scope.scope_id)
            _require_claim(cursor, claim, worker_id)
            outcome_json = None if outcome is None else Jsonb(outcome.model_dump(mode="json"))
            outcome_reference = (
                None
                if outcome is None
                else Jsonb(
                    {
                        "target_attempt": claim.attempt.attempt_number,
                    }
                )
            )
            if error_code is None:
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.attempts
                    SET status = 'settled', outcome = %s, finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        outcome_json,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                        claim.attempt.attempt_number,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.targets
                    SET status = 'settled', settled_generation = required_generation,
                        lease_until = NULL, claimed_by = NULL, last_outcome = %s,
                        last_error_code = NULL, updated_at = %s, settled_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                    """,
                    (
                        outcome_reference,
                        now,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                    ),
                )
            else:
                attempt_status = "retryable" if retryable else "failed"
                target_status = "pending" if retryable else "failed"
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.attempts
                    SET status = %s, outcome = %s, error_code = %s, finished_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                      AND attempt_number = %s AND status = 'running'
                    """,
                    (
                        attempt_status,
                        outcome_json,
                        error_code,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                        claim.attempt.attempt_number,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE workflow_reconciliation.targets
                    SET status = %s, lease_until = NULL, claimed_by = NULL,
                        last_outcome = %s, last_error_code = %s, updated_at = %s
                    WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
                    """,
                    (
                        target_status,
                        None if retryable else outcome_reference,
                        None if retryable else error_code,
                        now,
                        str(claim.scope.tenant_id),
                        claim.scope.scope_id,
                        str(claim.target.impact_root_id),
                    ),
                )
            _update_scope_status(cursor, claim.scope.tenant_id, claim.scope.scope_id, now)
            return _required_scope(cursor, claim.scope.tenant_id, claim.scope.scope_id)

    def get_scope(
        self,
        tenant_id: TenantId,
        scope_id: str,
        principal: PrincipalContext,
    ) -> ReconciliationScope | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            scope = _load_scope(cursor, tenant_id, scope_id, missing_ok=True)
            if scope is None:
                return None
            return self._principal_scope(cursor, scope, principal)

    def coverage_for_scope(
        self,
        tenant_id: TenantId,
        scope_id: str,
        principal: PrincipalContext,
    ) -> ReconciliationCoverageInput:
        scope = self.get_scope(tenant_id, scope_id, principal)
        if scope is None:
            raise ReconciliationScopeConflict("reconciliation scope is inaccessible")
        pending = tuple(
            sorted(
                (
                    target.proposition_id
                    for target in scope.targets
                    if target.required_generation == scope.generation
                    and target.status != ReconciliationTargetStatus.SETTLED
                ),
                key=str,
            )
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT status FROM workflow_reconciliation.admissions
                WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                """,
                (str(tenant_id), scope_id, scope.generation),
            )
            admission_row = cursor.fetchone()
        admission_unsettled = admission_row is not None and admission_row["status"] != "settled"
        return _coverage_input(
            scope,
            pending,
            admission_unsettled=admission_unsettled,
        )

    def worker_coverage_for_scope(
        self,
        tenant_id: TenantId,
        scope_id: str,
    ) -> ReconciliationCoverageInput:
        """Return the complete durable scope only for trusted worker bootstrapping."""

        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            scope = _load_scope(cursor, tenant_id, scope_id)
            assert scope is not None
            cursor.execute(
                """
                SELECT status FROM workflow_reconciliation.admissions
                WHERE tenant_id = %s AND scope_id = %s AND generation = %s
                """,
                (str(tenant_id), scope_id, scope.generation),
            )
            admission_row = cursor.fetchone()
        pending = tuple(
            sorted(
                (
                    target.proposition_id
                    for target in scope.targets
                    if target.required_generation == scope.generation
                    and target.status != ReconciliationTargetStatus.SETTLED
                ),
                key=str,
            )
        )
        return _coverage_input(
            scope,
            pending,
            admission_unsettled=(
                admission_row is not None and admission_row["status"] != "settled"
            ),
        )

    def coverage(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> tuple[ReconciliationCoverageInput, ...]:
        return self._coverage_inputs(tenant_id, principal, include_recovered_failures=False)

    def legacy_coverage(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> tuple[ReconciliationCoverageInput, ...]:
        """Original accounting for immutable pre-v2 Question receipts only."""
        return self._coverage_inputs(tenant_id, principal, include_recovered_failures=True)

    def coverage_through(
        self, tenant_id: TenantId, principal: PrincipalContext, evidence_cutoff_sequence: int
    ) -> tuple[ReconciliationCoverageInput, ...]:
        """Keep later source intake outside an as-answered conversational snapshot."""
        return self._coverage_inputs(
            tenant_id,
            principal,
            include_recovered_failures=False,
            evidence_cutoff_sequence=evidence_cutoff_sequence,
        )

    def _coverage_inputs(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        include_recovered_failures: bool,
        evidence_cutoff_sequence: int | None = None,
    ) -> tuple[ReconciliationCoverageInput, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        self._access_authorities()
        reconciliation = self._reconciliation_coverage(tenant_id, principal)
        assimilation = self._assimilation_coverage(
            tenant_id,
            principal,
            include_recovered_failures=include_recovered_failures,
            evidence_cutoff_sequence=evidence_cutoff_sequence,
        )
        return tuple(
            sorted(
                (
                    *((reconciliation,) if reconciliation is not None else ()),
                    *((assimilation,) if assimilation is not None else ()),
                ),
                key=lambda item: item.scope_id,
            )
        )

    def _reconciliation_coverage(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> ReconciliationCoverageInput | None:
        compartments = sorted(principal.compartments)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                WITH candidate_scopes AS (
                    SELECT scope.*, admission.status AS admission_status,
                           admission.updated_at AS admission_updated_at
                    FROM workflow_reconciliation.scopes AS scope
                    LEFT JOIN workflow_reconciliation.admissions AS admission
                      ON admission.tenant_id = scope.tenant_id
                     AND admission.scope_id = scope.scope_id
                     AND admission.generation = scope.generation
                    WHERE scope.tenant_id = %s AND scope.status <> 'complete'
                ),
                visible_scopes AS (
                    SELECT scope.*
                    FROM candidate_scopes AS scope
                    WHERE CASE scope.trigger_kind
                        WHEN 'source_revision' THEN
                            EXISTS (
                                SELECT 1
                                FROM evidence.items AS old_item
                                JOIN evidence.items AS new_item
                                  ON new_item.tenant_id = old_item.tenant_id
                                 AND new_item.evidence_id = scope.new_head_evidence_id
                                WHERE old_item.tenant_id = scope.tenant_id
                                  AND old_item.evidence_id = scope.old_head_evidence_id
                                  AND old_item.access_compartments <@ %s::text[]
                                  AND new_item.access_compartments <@ %s::text[]
                                  AND (
                                      evidence.current_document_evidence_visible(
                                          old_item.tenant_id, old_item.evidence_id, %s, %s::text[]
                                      )
                                      -- A published SAP revision route can still have
                                      -- pending admission. Count that work without
                                      -- releasing its superseded original to Ask.
                                      OR (
                                          old_item.source_instance_id=new_item.source_instance_id
                                          AND old_item.source_item_key=new_item.source_item_key
                                          AND EXISTS (
                                              SELECT 1 FROM evidence.source_descriptors d
                                              WHERE d.tenant_id=new_item.tenant_id
                                                AND d.source_instance_id=new_item.source_instance_id
                                                AND d.descriptor_version=new_item.source_descriptor_version
                                                AND d.source_type='sap_b1'
                                          )
                                      )
                                  )
                                  AND evidence.current_document_evidence_visible(
                                      new_item.tenant_id,
                                      new_item.evidence_id,
                                      %s,
                                      %s::text[]
                                  )
                            )
                        WHEN 'binding_correction' THEN
                            EXISTS (
                                SELECT 1
                                FROM objects.evidence_binding_decisions AS binding
                                JOIN objects.evidence_binding_decisions AS previous
                                  ON previous.tenant_id = binding.tenant_id
                                 AND previous.binding_id = binding.supersedes_binding_id
                                JOIN evidence.items AS item
                                  ON item.tenant_id = binding.tenant_id
                                 AND item.evidence_id = binding.evidence_id
                                WHERE binding.tenant_id = scope.tenant_id
                                  AND binding.binding_id = scope.binding_id
                                  AND item.access_compartments <@ %s::text[]
                                  AND evidence.current_document_evidence_visible(
                                      item.tenant_id,
                                      item.evidence_id,
                                      %s,
                                      %s::text[]
                                  )
                            )
                        ELSE
                            EXISTS (
                                SELECT 1
                                FROM objects.object_merges AS merge
                                JOIN objects.objects AS source_object
                                  ON source_object.tenant_id = merge.tenant_id
                                 AND source_object.object_id = merge.source_object_id
                                JOIN objects.objects AS target_object
                                  ON target_object.tenant_id = merge.tenant_id
                                 AND target_object.object_id = merge.target_object_id
                                WHERE merge.tenant_id = scope.tenant_id
                                  AND merge.merge_id = scope.merge_id
                            )
                    END
                ),
                visible_targets AS (
                    SELECT target.*, scope.generation
                    FROM visible_scopes AS scope
                    JOIN workflow_reconciliation.targets AS target
                      ON target.tenant_id = scope.tenant_id
                     AND target.scope_id = scope.scope_id
                     AND target.required_generation = scope.generation
                    JOIN memory.propositions AS proposition
                      ON proposition.tenant_id = target.tenant_id
                     AND proposition.proposition_id = target.proposition_id
                    WHERE target.status <> 'settled'
                      AND proposition.access_compartments <@ %s::text[]
                      AND NOT EXISTS (
                          SELECT 1
                          FROM memory.proposition_evidence AS basis_link
                          JOIN evidence.items AS basis_item
                            ON basis_item.tenant_id = basis_link.tenant_id
                           AND basis_item.evidence_id = basis_link.evidence_id
                          WHERE basis_link.tenant_id = proposition.tenant_id
                            AND basis_link.proposition_id = proposition.proposition_id
                            AND basis_link.role = 'basis'
                            AND (
                                NOT basis_item.access_compartments <@ %s::text[]
                                OR evidence.current_document_evidence_visible(
                                    basis_item.tenant_id,
                                    basis_item.evidence_id,
                                    %s,
                                    %s::text[]
                                ) IS NOT TRUE
                            )
                      )
                ),
                visible_scope_state AS (
                    SELECT scope.*,
                           count(target.impact_root_id) AS unsettled_target_count
                    FROM visible_scopes AS scope
                    LEFT JOIN visible_targets AS target
                      ON target.tenant_id = scope.tenant_id
                     AND target.scope_id = scope.scope_id
                    GROUP BY
                        scope.tenant_id, scope.scope_id, scope.trigger_kind,
                        scope.subject_key, scope.old_head_evidence_id,
                        scope.new_head_evidence_id, scope.binding_id, scope.merge_id,
                        scope.instruction, scope.generation, scope.status,
                        scope.principal_digest, scope.config_digest,
                        scope.last_error_code, scope.created_at, scope.updated_at,
                        scope.completed_at, scope.admission_status,
                        scope.admission_updated_at
                    HAVING count(target.impact_root_id) > 0
                        OR (
                            scope.admission_status IS NOT NULL
                            AND scope.admission_status <> 'settled'
                        )
                ),
                pending_ids AS (
                    SELECT DISTINCT proposition_id
                    FROM visible_targets
                ),
                digest_units AS (
                    SELECT
                        concat_ws(
                            E'\\x1f',
                            'scope',
                            scope_id,
                            generation,
                            COALESCE(admission_status, ''),
                            COALESCE(
                                to_char(
                                    admission_updated_at,
                                    'YYYY-MM-DD"T"HH24:MI:SS.USOF'
                                ),
                                ''
                            )
                        ) AS value
                    FROM visible_scope_state
                    UNION ALL
                    SELECT
                        concat_ws(
                            E'\\x1f',
                            'target',
                            scope_id,
                            impact_root_id,
                            proposition_id,
                            expected_version,
                            status,
                            to_char(updated_at, 'YYYY-MM-DD"T"HH24:MI:SS.USOF')
                        )
                    FROM visible_targets
                )
                SELECT
                    (SELECT count(*) FROM visible_scope_state) AS scope_count,
                    (SELECT count(*) FROM pending_ids) AS target_count,
                    (SELECT count(*) FROM visible_scope_state
                     WHERE admission_status IS NOT NULL
                       AND admission_status <> 'settled') AS admission_count,
                    CASE
                        WHEN (SELECT count(*) FROM pending_ids) <= %s
                        THEN COALESCE(
                            (SELECT array_agg(proposition_id ORDER BY proposition_id)
                             FROM pending_ids),
                            '{}'::text[]
                        )
                        ELSE '{}'::text[]
                    END AS pending_target_ids,
                    (
                        SELECT md5(
                            concat_ws(
                                ':',
                                count(*),
                                COALESCE(sum(hashtextextended(value, 0)::numeric), 0),
                                COALESCE(bit_xor(hashtextextended(value, 1)), 0),
                                COALESCE(sum(hashtextextended(value, 2)::numeric), 0)
                            )
                        )
                        FROM digest_units
                    ) AS digest
                """,
                (
                    str(tenant_id),
                    compartments,
                    compartments,
                    str(principal.principal_id),
                    compartments,
                    str(principal.principal_id),
                    compartments,
                    compartments,
                    str(principal.principal_id),
                    compartments,
                    compartments,
                    compartments,
                    str(principal.principal_id),
                    compartments,
                    _PRINCIPAL_COVERAGE_TARGET_LIMIT,
                ),
            )
            aggregate = cursor.fetchone()
        if aggregate is None or aggregate["scope_count"] == 0:
            return None
        target_count = int(aggregate["target_count"])
        admission_count = int(aggregate["admission_count"])
        note = (
            f"{aggregate['scope_count']} visible reconciliation scope(s) have "
            f"{target_count} unsettled target(s) and {admission_count} unsettled "
            "source-admission unit(s)."
        )
        if target_count > _PRINCIPAL_COVERAGE_TARGET_LIMIT:
            note += (
                " Target identifiers are not enumerated because the visible backlog exceeds "
                f"the safe release bound of {_PRINCIPAL_COVERAGE_TARGET_LIMIT}."
            )
        return ReconciliationCoverageInput(
            scope_id=f"reconciliation-coverage-{aggregate['digest'][:24]}",
            pending_target_ids=tuple(
                PropositionId(item) for item in aggregate["pending_target_ids"]
            ),
            complete=False,
            note=note,
        )

    def _principal_scope(
        self,
        cursor: Any,
        scope: ReconciliationScope,
        principal: PrincipalContext,
    ) -> ReconciliationScope | None:
        evidence_visibility, memory_reader, object_reader = self._access_authorities()
        if not _trigger_visible(
            scope,
            principal,
            evidence_visibility,
            object_reader,
        ):
            return None
        visible_proposition_ids = {
            proposition.proposition_id
            for proposition in memory_reader.get_many(
                scope.tenant_id,
                frozenset(target.proposition_id for target in scope.targets),
                principal,
            )
        }
        visible_targets = tuple(
            target for target in scope.targets if target.proposition_id in visible_proposition_ids
        )
        cursor.execute(
            """
            SELECT status, updated_at
            FROM workflow_reconciliation.admissions
            WHERE tenant_id = %s AND scope_id = %s AND generation = %s
            """,
            (str(scope.tenant_id), scope.scope_id, scope.generation),
        )
        admission = cursor.fetchone()
        current_targets = tuple(
            target for target in visible_targets if target.required_generation == scope.generation
        )
        statuses = {target.status for target in current_targets}
        admission_status = None if admission is None else admission["status"]
        if ReconciliationTargetStatus.FAILED in statuses or admission_status == "failed":
            status = ReconciliationStatus.FAILED
        elif ReconciliationTargetStatus.RUNNING in statuses or admission_status == "running":
            status = ReconciliationStatus.RUNNING
        elif ReconciliationTargetStatus.PENDING in statuses or admission_status == "pending":
            status = ReconciliationStatus.PENDING
        else:
            status = ReconciliationStatus.COMPLETE
        visible_updates = [scope.created_at, *(target.updated_at for target in visible_targets)]
        if admission is not None:
            visible_updates.append(admission["updated_at"])
        updated_at = max(visible_updates)
        return scope.model_copy(
            update={
                "status": status,
                "targets": visible_targets,
                "last_error_code": (
                    "visible_reconciliation_failed"
                    if status == ReconciliationStatus.FAILED
                    else None
                ),
                "updated_at": updated_at,
                "completed_at": updated_at if status == ReconciliationStatus.COMPLETE else None,
            }
        )

    def _assimilation_coverage(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        include_recovered_failures: bool = False,
        evidence_cutoff_sequence: int | None = None,
    ) -> ReconciliationCoverageInput | None:
        self._access_authorities()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            # Current permission belongs to each candidate document, not each section.
            # One escaped tuple-key map also avoids an underestimated materialized-head
            # join that performed 688,860 rejected comparisons in retained Goal coverage.
            cursor.execute(
                """
                WITH recovered_origins AS MATERIALIZED (
                    SELECT original.event_id, original.evidence_id
                    FROM evidence.route_outbox original
                    JOIN evidence.route_outbox replacement
                      ON replacement.tenant_id=original.tenant_id
                     AND replacement.reassessment_of_event_id=original.event_id
                     AND replacement.evidence_id=original.evidence_id
                    WHERE original.tenant_id=%s
                      AND original.reassessment_of_event_id IS NULL
                      AND original.semantic_route='assimilate'
                      AND original.route_readiness_policy IS NULL
                      AND original.status='published'
                      AND replacement.semantic_route='assimilate'
                      AND replacement.status='published'
                      AND replacement.reassessment_command_id IS NOT NULL
                      AND (
                        EXISTS (SELECT 1 FROM workflow_assimilation.jobs j
                          WHERE j.tenant_id=replacement.tenant_id
                            AND j.event_id=replacement.event_id
                            AND j.evidence_id=replacement.evidence_id AND j.status='complete')
                        OR EXISTS (
                          SELECT 1 FROM workflow_assimilation.batch_members m
                          JOIN workflow_assimilation.batches b USING (tenant_id,batch_id)
                          WHERE m.tenant_id=replacement.tenant_id
                            AND m.event_id=replacement.event_id
                            AND m.evidence_id=replacement.evidence_id AND b.status='complete')
                      )
                ), units AS (
                    SELECT 'route' AS kind, event_id AS unit_id, evidence_id,
                           status, created_at AS changed_at
                    FROM evidence.route_outbox
                    WHERE tenant_id = %s AND semantic_route IN ('assimilate','reconcile')
                      AND status <> 'published'
                      -- A revision may fail before it creates a reconciliation scope.
                      -- Count that pending work using the currently visible successor;
                      -- never expose an inaccessible predecessor or withdrawn source.
                      AND (semantic_route='assimilate'
                           OR evidence.current_document_evidence_visible(
                               tenant_id,evidence_id,%s,%s::text[]))
                    UNION ALL
                    SELECT 'job' AS kind, event_id AS unit_id, evidence_id,
                           status, updated_at AS changed_at
                    FROM workflow_assimilation.jobs
                    WHERE tenant_id = %s AND status <> 'complete'
                    UNION ALL
                    SELECT 'batch' AS kind, members.event_id AS unit_id, members.evidence_id,
                           batches.status, batches.updated_at AS changed_at
                    FROM workflow_assimilation.batches AS batches
                    JOIN workflow_assimilation.batch_members AS members
                      ON members.tenant_id = batches.tenant_id
                     AND members.batch_id = batches.batch_id
                    WHERE batches.tenant_id = %s AND batches.status <> 'complete'
                ),
                eligible_evidence AS MATERIALIZED (
                    SELECT item.tenant_id,item.evidence_id
                    FROM evidence.items item
                    JOIN (SELECT DISTINCT evidence_id FROM units) unit
                      ON unit.evidence_id=item.evidence_id
                    WHERE item.tenant_id=%s AND item.access_compartments<@%s::text[]
                      AND (%s::bigint IS NULL OR item.evidence_sequence<=%s::bigint)
                ), candidate_sections AS MATERIALIZED (
                    SELECT section.tenant_id,section.source_instance_id,section.document_key,
                           section.revision_key,section.evidence_id
                    FROM eligible_evidence item
                    JOIN evidence.document_revision_sections section
                      ON section.tenant_id=item.tenant_id AND section.evidence_id=item.evidence_id
                ), candidate_documents AS MATERIALIZED (
                    SELECT DISTINCT tenant_id,source_instance_id,document_key
                    FROM candidate_sections
                ), visible_document_heads AS MATERIALIZED (
                    SELECT head.tenant_id,head.source_instance_id,head.document_key,
                           head.current_revision_key
                    FROM candidate_documents candidate
                    JOIN evidence.document_heads head
                      ON head.tenant_id=candidate.tenant_id
                     AND head.source_instance_id=candidate.source_instance_id
                     AND head.document_key=candidate.document_key
                    JOIN evidence.document_entitlement_heads entitlement
                      ON entitlement.tenant_id=head.tenant_id
                     AND entitlement.source_instance_id=head.source_instance_id
                     AND entitlement.document_key=head.document_key
                    WHERE head.is_active AND entitlement.is_active
                      AND (entitlement.tenant_visible OR EXISTS (
                        SELECT 1 FROM evidence.document_entitlement_acl_entries acl
                        WHERE acl.tenant_id=entitlement.tenant_id
                          AND acl.source_instance_id=entitlement.source_instance_id
                          AND acl.document_key=entitlement.document_key
                          AND acl.entitlement_version=entitlement.entitlement_version
                          AND ((acl.entry_kind='principal' AND acl.entry_value=%s)
                            OR (acl.entry_kind='group' AND acl.entry_value=ANY(%s::text[])))
                      ))
                ), visible_document_head_keys AS MATERIALIZED (
                    SELECT coalesce(jsonb_object_agg(jsonb_build_array(
                        tenant_id,source_instance_id,document_key,current_revision_key
                    )::text,true),'{}'::jsonb) AS keys FROM visible_document_heads
                ), visible_document_evidence AS MATERIALIZED (
                    SELECT DISTINCT section.evidence_id FROM candidate_sections section
                    WHERE (SELECT keys FROM visible_document_head_keys) ? jsonb_build_array(
                        section.tenant_id,section.source_instance_id,
                        section.document_key,section.revision_key
                    )::text
                ), visible_evidence AS MATERIALIZED (
                    SELECT item.evidence_id FROM eligible_evidence item
                    WHERE item.evidence_id NOT IN (SELECT evidence_id FROM candidate_sections)
                       OR item.evidence_id IN (SELECT evidence_id FROM visible_document_evidence)
                ), visible_units AS (
                    SELECT units.* FROM units
                    JOIN visible_evidence item ON item.evidence_id=units.evidence_id
                    WHERE NOT (%s AND units.kind IN ('job','batch') AND units.status='failed'
                      AND EXISTS (SELECT 1 FROM recovered_origins recovered
                        WHERE recovered.event_id=units.unit_id
                          AND recovered.evidence_id=units.evidence_id))
                )
                SELECT
                    count(*) AS unit_count,
                    md5(
                        concat_ws(
                            ':',
                            count(*),
                            COALESCE(
                                sum(
                                    hashtextextended(
                                        concat_ws(
                                            E'\\x1f', kind, unit_id, status, evidence_id,
                                            to_char(
                                                changed_at AT TIME ZONE 'UTC',
                                                'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'
                                            )
                                        ),
                                        0
                                    )::numeric
                                ),
                                0
                            ),
                            COALESCE(
                                bit_xor(
                                    hashtextextended(
                                        concat_ws(
                                            E'\\x1f', kind, unit_id, status, evidence_id,
                                            to_char(
                                                changed_at AT TIME ZONE 'UTC',
                                                'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'
                                            )
                                        ),
                                        1
                                    )
                                ),
                                0
                            )
                        )
                    ) AS digest
                FROM visible_units
                """,
                (
                    str(tenant_id),
                    str(tenant_id),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    str(tenant_id),
                    str(tenant_id),
                    str(tenant_id),
                    sorted(principal.compartments),
                    evidence_cutoff_sequence,
                    evidence_cutoff_sequence,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    not include_recovered_failures,
                ),
            )
            aggregate = cursor.fetchone()
        if aggregate is None or aggregate["unit_count"] == 0:
            return None
        digest = aggregate["digest"]
        return ReconciliationCoverageInput(
            scope_id=f"assimilation-coverage-{digest[:24]}",
            complete=False,
            note=(
                "Visible Evidence has unsettled or failed semantic processing; "
                "canonical Memory derived from it may be incomplete."
            ),
        )

    def _access_authorities(
        self,
    ) -> tuple[EvidenceVisibilityReader, MemoryReader, ObjectReader]:
        if (
            self._evidence_visibility is None
            or self._memory_reader is None
            or self._object_reader is None
        ):
            raise ReconciliationScopeConflict(
                "principal-facing workflow coverage requires canonical access authorities"
            )
        return self._evidence_visibility, self._memory_reader, self._object_reader

    def telemetry(self, tenant_id: TenantId) -> ReconciliationTelemetry:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT count(*) AS total_scopes,
                    count(*) FILTER (WHERE status = 'pending') AS pending_scopes,
                    count(*) FILTER (WHERE status = 'running') AS running_scopes,
                    count(*) FILTER (WHERE status = 'complete') AS complete_scopes,
                    count(*) FILTER (WHERE status = 'failed') AS failed_scopes
                FROM workflow_reconciliation.scopes WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            scopes = cursor.fetchone()
            cursor.execute(
                """
                SELECT count(*) AS unsettled_targets
                FROM workflow_reconciliation.targets AS target
                JOIN workflow_reconciliation.scopes AS scope
                  ON scope.tenant_id = target.tenant_id AND scope.scope_id = target.scope_id
                WHERE target.tenant_id = %s
                  AND target.required_generation = scope.generation
                  AND target.status <> 'settled'
                """,
                (str(tenant_id),),
            )
            targets = cursor.fetchone()
            if scopes is None or targets is None:
                raise RuntimeError("failed to read reconciliation telemetry")
            return ReconciliationTelemetry(
                tenant_id=tenant_id,
                total_scopes=int(scopes["total_scopes"]),
                pending_scopes=int(scopes["pending_scopes"]),
                running_scopes=int(scopes["running_scopes"]),
                complete_scopes=int(scopes["complete_scopes"]),
                failed_scopes=int(scopes["failed_scopes"]),
                unsettled_targets=int(targets["unsettled_targets"]),
            )


class ReconciliationWorker:
    """Run source revisions per affected set and identity corrections per exact target."""

    def __init__(
        self,
        evidence_outbox: EvidenceOutbox,
        object_outbox: ObjectOutbox,
        evidence_reader: EvidenceReader,
        object_reader: ObjectReader,
        impact_selector: ReconciliationImpactSelector,
        bootstrapper: ReconciliationBootstrapper,
        semantic_runner: SemanticRunner,
        store: PostgresReconciliationStore,
        *,
        capabilities: frozenset[RunCapability] | None = None,
        config: SemanticExecutionConfig | None = None,
        clock: Clock | None = None,
        lease_duration: timedelta = timedelta(minutes=5),
        max_attempts: int = 2,
        fault_injector: ReconciliationFaultInjector | None = None,
        revision_scope: Callable[
            [PrincipalContext, EvidenceId | None, EvidenceId | None, dict[str, Any]],
            AbstractContextManager[tuple[EvidenceId | None, EvidenceId | None]],
        ]
        | None = None,
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("reconciliation lease duration must be positive")
        if not 1 <= max_attempts <= 10:
            raise ValueError("reconciliation max_attempts must be between 1 and 10")
        self._evidence_outbox = evidence_outbox
        self._object_outbox = object_outbox
        self._evidence_reader = evidence_reader
        self._object_reader = object_reader
        self._impact_selector = impact_selector
        self._bootstrapper = bootstrapper
        self._semantic_runner = semantic_runner
        self._store = store
        self._revision_scope = revision_scope or (
            lambda p, old, new, lease: nullcontext((old, new))
        )
        self._capabilities = (
            capabilities
            if capabilities is not None
            else frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
        )
        self._config = config or SemanticExecutionConfig()
        self._clock = clock or SystemClock()
        self._lease_duration = lease_duration
        self._max_attempts = max_attempts
        self._fault_injector = fault_injector

    def route_evidence_once(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
    ) -> ReconciliationScope | None:
        self._same_tenant(tenant_id, principal)
        claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
        events = self._evidence_outbox.claim_outbox(
            tenant_id,
            claim_owner,
            1,
            self._clock.now() + self._lease_duration,
            semantic_route=SemanticRoute.RECONCILE,
        )
        if not events:
            return None
        event = events[0]
        with self._revision_scope(
            principal,
            event.old_head_evidence_id,
            event.new_head_evidence_id,
            {"kind": "route", "id": event.event_id, "owner": claim_owner},
        ) as pair:
            transition = self._source_transition(event, principal, pair=pair)
            scope = self._store.schedule(transition, principal, self._config, self._max_attempts)
        self._hit("after_scope_persist")
        self._evidence_outbox.acknowledge_outbox(tenant_id, event.event_id, claim_owner)
        return scope

    def route_object_once(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
    ) -> ReconciliationScope | None:
        self._same_tenant(tenant_id, principal)
        claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
        events = self._object_outbox.claim_outbox(
            tenant_id,
            claim_owner,
            1,
            self._clock.now() + self._lease_duration,
            event_kinds=frozenset(
                {ObjectEventKind.BINDING_CORRECTED, ObjectEventKind.OBJECT_MERGED}
            ),
        )
        if not events:
            return None
        event = events[0]
        transition = self._object_transition(event, principal)
        scope = self._store.schedule(
            transition,
            principal,
            self._config,
            self._max_attempts,
        )
        self._hit("after_scope_persist")
        self._object_outbox.acknowledge_outbox(tenant_id, event.event_id, claim_owner)
        return scope

    def work_once(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
        *,
        limit: int = 10,
    ) -> tuple[ReconciliationWorkResult, ...]:
        self._same_tenant(tenant_id, principal)
        if not 1 <= limit <= 100:
            raise ValueError("reconciliation work limit must be between 1 and 100")
        results: list[ReconciliationWorkResult] = []
        for _ in range(limit):
            claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
            admission = self._store.claim_admission(
                tenant_id,
                principal,
                self._config,
                self._max_attempts,
                claim_owner,
                self._lease_duration,
            )
            if admission is not None:
                with self._revision_scope(
                    principal,
                    admission.scope.old_head_evidence_id,
                    admission.scope.new_head_evidence_id,
                    {
                        "kind": "admission",
                        "id": admission.scope.scope_id,
                        "owner": claim_owner,
                        "generation": admission.scope.generation,
                        "attempt": admission.attempt.attempt_number,
                    },
                ):
                    results.append(self._process_admission(admission, principal, claim_owner))
                continue
            claim = self._store.claim_target(
                tenant_id,
                principal,
                self._config,
                self._max_attempts,
                claim_owner,
                self._lease_duration,
            )
            if claim is None:
                break
            with self._revision_scope(
                principal,
                claim.scope.old_head_evidence_id,
                claim.scope.new_head_evidence_id,
                {
                    "kind": "target",
                    "id": claim.scope.scope_id,
                    "owner": claim_owner,
                    "generation": claim.scope.generation,
                    "target": str(claim.target.impact_root_id),
                    "attempt": claim.attempt.attempt_number,
                },
            ):
                results.append(self._process_claim(claim, principal, claim_owner))
        return tuple(results)

    def _process_admission(
        self,
        claim: _AdmissionClaim,
        principal: PrincipalContext,
        worker_id: str,
    ) -> ReconciliationWorkResult:
        replayed = claim.attempt.retrieval_snapshot is not None
        current_targets = tuple(
            item for item in claim.scope.targets if item.required_generation == claim.generation
        )
        if claim.attempt.retrieval_snapshot is None:
            if claim.scope.old_head_evidence_id is None:
                raise ReconciliationScopeConflict(
                    "source-revision admission lacks its superseded Evidence"
                )
            refreshed = {
                impact.impact_root_id: impact
                for impact in self._impact_selector.for_source_revision(
                    claim.scope.tenant_id,
                    claim.scope.old_head_evidence_id,
                    principal,
                )
            }
            for target in current_targets:
                if target.impact_root_id in refreshed:
                    continue
                proposition = self._impact_selector.current_for_root(
                    claim.scope.tenant_id,
                    target.impact_root_id,
                    principal,
                )
                if proposition is None:
                    proposition = self._impact_selector.latest_for_root(
                        claim.scope.tenant_id,
                        target.impact_root_id,
                        principal,
                    )
                if proposition is None:
                    scope = self._store.record_admission_error(
                        claim,
                        worker_id,
                        "impacted_lineage_unavailable",
                        max_attempts=self._max_attempts,
                    )
                    return ReconciliationWorkResult(scope=scope, replayed=False)
                refreshed[target.impact_root_id] = ReconciliationImpact(
                    impact_root_id=target.impact_root_id,
                    proposition_id=proposition.proposition_id,
                    expected_version=proposition.proposition_version,
                )
            existing = {
                target.impact_root_id: (target.proposition_id, target.expected_version)
                for target in current_targets
            }
            selected = {
                root: (impact.proposition_id, impact.expected_version)
                for root, impact in refreshed.items()
            }
            if selected != existing:
                claim = self._store.retarget_admission(claim, worker_id, refreshed)
                current_targets = tuple(
                    item
                    for item in claim.scope.targets
                    if item.required_generation == claim.generation
                )
        coverage = self._store.worker_coverage_for_scope(
            claim.scope.tenant_id,
            claim.scope.scope_id,
        )
        object_ids = self._identity_object_ids(claim.scope, principal)
        try:
            context = self._bootstrapper.bootstrap(
                claim.scope.tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.RECONCILIATION,
                    scope_id=claim.attempt.semantic_run_id,
                    snapshot=claim.attempt.retrieval_snapshot,
                    trigger_evidence_id=claim.scope.new_head_evidence_id,
                    previous_evidence_id=claim.scope.old_head_evidence_id,
                    reconciliation_instruction=claim.scope.instruction,
                    object_ids=object_ids,
                    directly_affected_proposition_ids=tuple(
                        item.proposition_id for item in current_targets
                    ),
                    reconciliation_coverage=coverage,
                    budget=RetrievalBudget(
                        max_results=10,
                        max_characters=self._config.bootstrap_max_characters,
                    ),
                ),
            )
        except RetrievalBudgetExceeded:
            scope = self._store.record_admission_error(
                claim,
                worker_id,
                "mandatory_target_set_too_large",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(scope=scope, replayed=replayed)
        except RetrievalError:
            scope = self._store.record_admission_error(
                claim,
                worker_id,
                "bootstrap_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(scope=scope, replayed=replayed)
        direct_handles = {item.handle for item in context.directly_affected_propositions}
        try:
            exposure = self._bootstrapper.expose(
                claim.scope.tenant_id,
                principal,
                context,
            )
        except RetrievalError:
            scope = self._store.record_admission_error(
                claim,
                worker_id,
                "mandatory_target_set_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(scope=scope, replayed=replayed)
        exposed_direct = {
            (item.proposition_id, item.proposition_version)
            for item in exposure.propositions
            if item.handle in direct_handles
        }
        expected_direct = {(item.proposition_id, item.expected_version) for item in current_targets}
        if exposed_direct != expected_direct or len(direct_handles) != len(expected_direct):
            scope = self._store.record_admission_error(
                claim,
                worker_id,
                "mandatory_target_set_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(scope=scope, replayed=replayed)
        if claim.attempt.retrieval_snapshot is None:
            claim = self._store.record_admission_snapshot(
                claim,
                worker_id,
                context.snapshot,
            )
        self._hit("after_snapshot_persist")
        request = SemanticRunRequest(
            tenant_id=claim.scope.tenant_id,
            semantic_run_id=claim.attempt.semantic_run_id,
            principal=principal,
            mode=RunMode.RECONCILE,
            capabilities=self._capabilities,
            context=context,
            config=self._config,
        )
        try:
            outcome = self._semantic_runner.run(request)
        except (SemanticRunBusy, SemanticRunLeaseLost):
            return ReconciliationWorkResult(scope=claim.scope, replayed=replayed)
        except MemoryConflict:
            scope = self._store.record_admission_error(
                claim,
                worker_id,
                "memory_conflict",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(scope=scope, replayed=replayed)
        self._hit("after_semantic_outcome")
        scope = self._store.record_admission_outcome(
            claim,
            worker_id,
            outcome,
            max_attempts=self._max_attempts,
        )
        return ReconciliationWorkResult(
            scope=scope,
            outcome=outcome,
            replayed=replayed or outcome.replayed,
        )

    def _process_claim(
        self,
        claim: _Claim,
        principal: PrincipalContext,
        worker_id: str,
    ) -> ReconciliationWorkResult:
        replayed = claim.attempt.retrieval_snapshot is not None
        if claim.attempt.retrieval_snapshot is None:
            current = self._impact_selector.current_for_root(
                claim.scope.tenant_id,
                claim.target.impact_root_id,
                principal,
            )
            if current is None:
                current = self._impact_selector.latest_for_root(
                    claim.scope.tenant_id,
                    claim.target.impact_root_id,
                    principal,
                )
            if current is None:
                scope = self._store.record_error(
                    claim,
                    worker_id,
                    "impacted_lineage_unavailable",
                    max_attempts=self._max_attempts,
                )
                return ReconciliationWorkResult(
                    scope=scope,
                    target=_scope_target(scope, claim.target.impact_root_id),
                    replayed=False,
                )
            if (
                current.proposition_id != claim.target.proposition_id
                or current.proposition_version != claim.target.expected_version
            ):
                claim = self._store.retarget(claim, worker_id, current)

        coverage = self._store.worker_coverage_for_scope(
            claim.scope.tenant_id, claim.scope.scope_id
        )
        object_ids = self._identity_object_ids(claim.scope, principal)
        try:
            context = self._bootstrapper.bootstrap(
                claim.scope.tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.RECONCILIATION,
                    scope_id=claim.attempt.semantic_run_id,
                    snapshot=claim.attempt.retrieval_snapshot,
                    trigger_evidence_id=claim.scope.new_head_evidence_id,
                    previous_evidence_id=claim.scope.old_head_evidence_id,
                    reconciliation_instruction=claim.scope.instruction,
                    object_ids=object_ids,
                    directly_affected_proposition_ids=(claim.target.proposition_id,),
                    reconciliation_coverage=coverage,
                    budget=RetrievalBudget(
                        max_results=10,
                        max_characters=self._config.bootstrap_max_characters,
                    ),
                ),
            )
        except RetrievalBudgetExceeded:
            scope = self._store.record_error(
                claim,
                worker_id,
                "mandatory_target_too_large",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(
                scope=scope,
                target=_scope_target(scope, claim.target.impact_root_id),
                replayed=replayed,
            )
        except RetrievalError:
            scope = self._store.record_error(
                claim,
                worker_id,
                "bootstrap_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(
                scope=scope,
                target=_scope_target(scope, claim.target.impact_root_id),
                replayed=replayed,
            )
        direct_handles = {item.handle for item in context.directly_affected_propositions}
        try:
            exposure = self._bootstrapper.expose(
                claim.scope.tenant_id,
                principal,
                context,
            )
        except RetrievalError:
            scope = self._store.record_error(
                claim,
                worker_id,
                "mandatory_target_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(
                scope=scope,
                target=_scope_target(scope, claim.target.impact_root_id),
                replayed=replayed,
            )
        exposed_direct = tuple(
            item for item in exposure.propositions if item.handle in direct_handles
        )
        if len(exposed_direct) != 1 or (
            exposed_direct[0].proposition_id != claim.target.proposition_id
            or exposed_direct[0].proposition_version != claim.target.expected_version
        ):
            scope = self._store.record_error(
                claim,
                worker_id,
                "mandatory_target_unavailable",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(
                scope=scope,
                target=_scope_target(scope, claim.target.impact_root_id),
                replayed=replayed,
            )
        if claim.attempt.retrieval_snapshot is None:
            claim = self._store.record_snapshot(claim, worker_id, context.snapshot)
        self._hit("after_snapshot_persist")
        request = SemanticRunRequest(
            tenant_id=claim.scope.tenant_id,
            semantic_run_id=claim.attempt.semantic_run_id,
            principal=principal,
            mode=RunMode.RECONCILE,
            capabilities=self._capabilities,
            context=context,
            config=self._config,
        )
        try:
            outcome = self._semantic_runner.run(request)
        except (SemanticRunBusy, SemanticRunLeaseLost):
            return ReconciliationWorkResult(
                scope=claim.scope,
                target=claim.target,
                replayed=replayed,
            )
        except MemoryConflict:
            scope = self._store.record_error(
                claim,
                worker_id,
                "memory_conflict",
                max_attempts=self._max_attempts,
            )
            return ReconciliationWorkResult(
                scope=scope,
                target=_scope_target(scope, claim.target.impact_root_id),
                replayed=replayed,
            )
        self._hit("after_semantic_outcome")
        scope = self._store.record_outcome(
            claim,
            worker_id,
            outcome,
            max_attempts=self._max_attempts,
        )
        target = next(
            (item for item in scope.targets if item.impact_root_id == claim.target.impact_root_id),
            None,
        )
        return ReconciliationWorkResult(
            scope=scope,
            target=target,
            outcome=outcome,
            replayed=replayed or outcome.replayed,
        )

    def _source_transition(
        self,
        event: EvidenceRouteEvent,
        principal: PrincipalContext,
        *,
        pair: tuple[EvidenceId | None, EvidenceId | None] | None = None,
    ) -> _Transition:
        if (
            event.semantic_route != SemanticRoute.RECONCILE
            or event.old_head_evidence_id is None
            or event.claimed_by is None
        ):
            raise ReconciliationEventConflict("invalid source reconciliation event")
        old_id, new_id = pair or (event.old_head_evidence_id, event.new_head_evidence_id)
        assert old_id is not None and new_id is not None
        old = self._evidence_reader.get(event.tenant_id, old_id, principal)
        new = self._evidence_reader.get(event.tenant_id, new_id, principal)
        if old is None or new is None:
            raise ReconciliationEventConflict("source revision Evidence is inaccessible")
        old_key = (old.candidate.source_instance_id, old.candidate.source_item_key)
        new_key = (new.candidate.source_instance_id, new.candidate.source_item_key)
        if old_key != new_key:
            raise ReconciliationEventConflict("source revision changed its source item identity")
        instruction = (
            "Review the complete set of directly affected Propositions against the superseding "
            "source revision in one semantic transaction. Preserve independently supported "
            "claims; a retraction does not imply the opposite claim."
        )
        return _Transition(
            tenant_id=event.tenant_id,
            trigger_source="evidence",
            event_id=event.event_id,
            event_digest=_evidence_event_digest(event),
            trigger_kind=ReconciliationTriggerKind.SOURCE_REVISION,
            subject_key=(
                f"{event.tenant_id}|{old.candidate.source_instance_id}|"
                f"{old.candidate.source_item_key}"
            ),
            old_head_evidence_id=old_id,
            new_head_evidence_id=new_id,
            binding_id=None,
            merge_id=None,
            instruction=instruction,
            impacts=self._impact_selector.for_source_revision(event.tenant_id, old_id, principal),
        )

    def _object_transition(
        self,
        event: ObjectOutboxEvent,
        principal: PrincipalContext,
    ) -> _Transition:
        if event.claimed_by is None:
            raise ReconciliationEventConflict("Object reconciliation event is not claimed")
        if event.event_kind == ObjectEventKind.BINDING_CORRECTED:
            if event.binding_id is None:
                raise ReconciliationEventConflict("binding correction event lacks binding ID")
            binding = self._object_reader.get_binding(event.tenant_id, event.binding_id, principal)
            if binding is None or binding.supersedes_binding_id is None:
                raise ReconciliationEventConflict("binding correction history is inaccessible")
            previous = self._object_reader.get_binding(
                event.tenant_id, binding.supersedes_binding_id, principal
            )
            if previous is None:
                raise ReconciliationEventConflict("superseded binding is inaccessible")
            instruction = (
                "The selected Evidence-to-Object binding changed from "
                f"{','.join(map(str, previous.object_ids)) or 'unresolved'} to "
                f"{','.join(map(str, binding.object_ids)) or 'unresolved'}. Review only the "
                "directly affected Proposition and preserve the immutable binding history."
            )
            return _Transition(
                tenant_id=event.tenant_id,
                trigger_source="object",
                event_id=event.event_id,
                event_digest=_object_event_digest(event),
                trigger_kind=ReconciliationTriggerKind.BINDING_CORRECTION,
                subject_key=(
                    f"{event.tenant_id}|{binding.evidence_id}|"
                    + (
                        f"{binding.mention.start}:{binding.mention.end}"
                        if binding.mention is not None
                        else f"decision:{binding.decision_key}"
                    )
                ),
                old_head_evidence_id=None,
                new_head_evidence_id=None,
                binding_id=binding.binding_id,
                merge_id=None,
                instruction=instruction,
                impacts=self._impact_selector.for_binding_correction(
                    event.tenant_id, binding, principal
                ),
            )
        if event.event_kind == ObjectEventKind.OBJECT_MERGED:
            if event.merge_id is None:
                raise ReconciliationEventConflict("Object merge event lacks merge ID")
            merge = self._object_reader.get_merge(event.tenant_id, event.merge_id, principal)
            if merge is None:
                raise ReconciliationEventConflict("Object merge history is inaccessible")
            source = self._object_reader.get(event.tenant_id, merge.source_object_id, principal)
            target = self._object_reader.get(event.tenant_id, merge.target_object_id, principal)
            if source is None or target is None:
                raise ReconciliationEventConflict("merged Objects are inaccessible")
            instruction = (
                f"Object identity {source.canonical_name} was merged into the current "
                f"representative {target.canonical_name}. Repair only directly affected "
                "Propositions without inventing a new company claim."
            )
            return _Transition(
                tenant_id=event.tenant_id,
                trigger_source="object",
                event_id=event.event_id,
                event_digest=_object_event_digest(event),
                trigger_kind=ReconciliationTriggerKind.OBJECT_MERGE,
                subject_key=f"{event.tenant_id}|{merge.source_object_id}",
                old_head_evidence_id=None,
                new_head_evidence_id=None,
                binding_id=None,
                merge_id=merge.merge_id,
                instruction=instruction,
                impacts=self._impact_selector.for_object_merge(event.tenant_id, merge, principal),
            )
        raise ReconciliationEventConflict("Object event does not route to reconciliation")

    def _identity_object_ids(
        self,
        scope: ReconciliationScope,
        principal: PrincipalContext,
    ) -> tuple[ObjectId, ...]:
        if scope.trigger_kind == ReconciliationTriggerKind.SOURCE_REVISION:
            return ()
        if scope.trigger_kind == ReconciliationTriggerKind.BINDING_CORRECTION:
            if scope.binding_id is None:
                raise ReconciliationScopeConflict("binding scope lacks binding ID")
            current = self._object_reader.get_binding(scope.tenant_id, scope.binding_id, principal)
            if current is None or current.supersedes_binding_id is None:
                raise ReconciliationScopeConflict("binding scope history is inaccessible")
            previous = self._object_reader.get_binding(
                scope.tenant_id, current.supersedes_binding_id, principal
            )
            if previous is None:
                raise ReconciliationScopeConflict("previous binding is inaccessible")
            return tuple(sorted({*previous.object_ids, *current.object_ids}, key=str))
        if scope.merge_id is None:
            raise ReconciliationScopeConflict("merge scope lacks merge ID")
        merge = self._object_reader.get_merge(scope.tenant_id, scope.merge_id, principal)
        if merge is None:
            raise ReconciliationScopeConflict("merge scope history is inaccessible")
        return tuple(sorted({merge.source_object_id, merge.target_object_id}, key=str))

    @staticmethod
    def _same_tenant(tenant_id: TenantId, principal: PrincipalContext) -> None:
        if principal.tenant_id != tenant_id:
            raise ValueError("reconciliation worker Principal and tenant must match")

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _load_scope(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    *,
    missing_ok: bool = False,
) -> ReconciliationScope | None:
    cursor.execute(
        """
        SELECT * FROM workflow_reconciliation.scopes
        WHERE tenant_id = %s AND scope_id = %s
        """,
        (str(tenant_id), scope_id),
    )
    row = cursor.fetchone()
    if row is None:
        if missing_ok:
            return None
        raise ReconciliationScopeConflict("reconciliation scope is missing")
    cursor.execute(
        """
        SELECT t.*, CASE
            WHEN t.last_outcome ? 'admission_attempt' THEN a.outcome
            WHEN t.last_outcome ? 'target_attempt' THEN attempt.outcome
            ELSE t.last_outcome
        END AS projected_outcome
        FROM workflow_reconciliation.targets t
        LEFT JOIN workflow_reconciliation.admission_attempts a
            ON a.tenant_id=t.tenant_id AND a.scope_id=t.scope_id
            AND a.generation=t.required_generation AND a.status=t.status
            AND a.generation=(t.last_outcome->>'generation')::integer
            AND a.attempt_number=(t.last_outcome->>'admission_attempt')::integer
        LEFT JOIN workflow_reconciliation.attempts attempt
            ON attempt.tenant_id=t.tenant_id AND attempt.scope_id=t.scope_id
            AND attempt.impact_root_id=t.impact_root_id
            AND attempt.generation=t.required_generation AND attempt.status=t.status
            AND attempt.attempt_number=(t.last_outcome->>'target_attempt')::integer
        WHERE t.tenant_id = %s AND t.scope_id = %s
        ORDER BY t.impact_root_id
        """,
        (str(tenant_id), scope_id),
    )
    targets = tuple(_row_to_target(item) for item in cursor.fetchall())
    return ReconciliationScope(
        scope_id=row["scope_id"],
        tenant_id=TenantId(row["tenant_id"]),
        trigger_kind=ReconciliationTriggerKind(row["trigger_kind"]),
        subject_key=row["subject_key"],
        old_head_evidence_id=(
            None if row["old_head_evidence_id"] is None else EvidenceId(row["old_head_evidence_id"])
        ),
        new_head_evidence_id=(
            None if row["new_head_evidence_id"] is None else EvidenceId(row["new_head_evidence_id"])
        ),
        binding_id=row["binding_id"],
        merge_id=row["merge_id"],
        instruction=row["instruction"],
        generation=row["generation"],
        status=ReconciliationStatus(row["status"]),
        targets=targets,
        last_error_code=row["last_error_code"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        completed_at=row["completed_at"],
    )


def _coverage_input(
    scope: ReconciliationScope,
    pending_target_ids: tuple[PropositionId, ...],
    *,
    admission_unsettled: bool,
) -> ReconciliationCoverageInput:
    complete = (
        scope.status == ReconciliationStatus.COMPLETE
        and not pending_target_ids
        and not admission_unsettled
    )
    note = (
        "All mandatory reconciliation targets are settled."
        if complete
        else (
            f"Reconciliation generation {scope.generation} has "
            f"{len(pending_target_ids)} unsettled target(s)"
            + (" and an unsettled source-admission unit." if admission_unsettled else ".")
        )
    )
    return ReconciliationCoverageInput(
        scope_id=scope.scope_id,
        pending_target_ids=pending_target_ids,
        complete=complete,
        note=note,
    )


def _trigger_visible(
    scope: ReconciliationScope,
    principal: PrincipalContext,
    evidence_visibility: EvidenceVisibilityReader,
    object_reader: ObjectReader,
) -> bool:
    if scope.trigger_kind == ReconciliationTriggerKind.SOURCE_REVISION:
        assert scope.old_head_evidence_id is not None
        assert scope.new_head_evidence_id is not None
        trigger_ids = frozenset({scope.old_head_evidence_id, scope.new_head_evidence_id})
        return (
            evidence_visibility.visible_evidence_ids(
                scope.tenant_id,
                trigger_ids,
                principal,
            )
            == trigger_ids
        )
    if scope.trigger_kind == ReconciliationTriggerKind.BINDING_CORRECTION:
        assert scope.binding_id is not None
        binding = object_reader.get_binding(scope.tenant_id, scope.binding_id, principal)
        if binding is None or binding.supersedes_binding_id is None:
            return False
        return (
            object_reader.get_binding(
                scope.tenant_id,
                binding.supersedes_binding_id,
                principal,
            )
            is not None
        )
    assert scope.merge_id is not None
    merge = object_reader.get_merge(scope.tenant_id, scope.merge_id, principal)
    return (
        merge is not None
        and object_reader.get(scope.tenant_id, merge.source_object_id, principal) is not None
        and object_reader.get(scope.tenant_id, merge.target_object_id, principal) is not None
    )


def _required_scope(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
) -> ReconciliationScope:
    scope = _load_scope(cursor, tenant_id, scope_id)
    if scope is None:
        raise ReconciliationScopeConflict("reconciliation scope is missing")
    return scope


def _scope_target(
    scope: ReconciliationScope,
    impact_root_id: PropositionId,
) -> ReconciliationTarget:
    target = next(
        (item for item in scope.targets if item.impact_root_id == impact_root_id),
        None,
    )
    if target is None:
        raise ReconciliationClaimConflict("reconciliation target is missing")
    return target


def _row_to_target(row: dict[str, Any]) -> ReconciliationTarget:
    if row["last_outcome"] is not None and row["projected_outcome"] is None:
        raise ReconciliationScopeConflict("Reconciliation outcome receipt is missing")
    outcome = (
        None
        if row["projected_outcome"] is None
        else SemanticRunOutcome.model_validate_json(json.dumps(row["projected_outcome"]))
    )
    return ReconciliationTarget(
        impact_root_id=PropositionId(row["impact_root_id"]),
        proposition_id=PropositionId(row["proposition_id"]),
        expected_version=row["expected_version"],
        required_generation=row["required_generation"],
        settled_generation=row["settled_generation"],
        status=ReconciliationTargetStatus(row["status"]),
        current_attempt=row["current_attempt"],
        last_outcome=outcome,
        last_error_code=row["last_error_code"],
        updated_at=row["updated_at"],
        settled_at=row["settled_at"],
    )


def _load_attempt(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    impact_root_id: PropositionId,
    attempt_number: int,
) -> ReconciliationAttempt:
    cursor.execute(
        """
        SELECT * FROM workflow_reconciliation.attempts
        WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
          AND attempt_number = %s
        """,
        (str(tenant_id), scope_id, str(impact_root_id), attempt_number),
    )
    row = cursor.fetchone()
    if row is None:
        raise ReconciliationClaimConflict("reconciliation attempt is missing")
    snapshot = (
        None
        if row["retrieval_snapshot"] is None
        else RetrievalSnapshot.model_validate_json(json.dumps(row["retrieval_snapshot"]))
    )
    outcome = (
        None
        if row["outcome"] is None
        else SemanticRunOutcome.model_validate_json(json.dumps(row["outcome"]))
    )
    return ReconciliationAttempt(
        attempt_number=row["attempt_number"],
        generation=row["generation"],
        semantic_run_id=RunId(row["semantic_run_id"]),
        status=ReconciliationAttemptStatus(row["status"]),
        retrieval_snapshot=snapshot,
        outcome=outcome,
        error_code=row["error_code"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def _load_admission_attempt(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    generation: int,
    attempt_number: int,
) -> ReconciliationAttempt:
    cursor.execute(
        """
        SELECT * FROM workflow_reconciliation.admission_attempts
        WHERE tenant_id = %s AND scope_id = %s AND generation = %s
          AND attempt_number = %s
        """,
        (str(tenant_id), scope_id, generation, attempt_number),
    )
    row = cursor.fetchone()
    if row is None:
        raise ReconciliationClaimConflict("reconciliation admission attempt is missing")
    snapshot = (
        None
        if row["retrieval_snapshot"] is None
        else RetrievalSnapshot.model_validate_json(json.dumps(row["retrieval_snapshot"]))
    )
    outcome = (
        None
        if row["outcome"] is None
        else SemanticRunOutcome.model_validate_json(json.dumps(row["outcome"]))
    )
    return ReconciliationAttempt(
        attempt_number=row["attempt_number"],
        generation=row["generation"],
        semantic_run_id=RunId(row["semantic_run_id"]),
        status=ReconciliationAttemptStatus(row["status"]),
        retrieval_snapshot=snapshot,
        outcome=outcome,
        error_code=row["error_code"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def _load_admission_claim(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    generation: int,
    attempt_number: int,
) -> _AdmissionClaim:
    return _AdmissionClaim(
        scope=_required_scope(cursor, tenant_id, scope_id),
        generation=generation,
        attempt=_load_admission_attempt(
            cursor,
            tenant_id,
            scope_id,
            generation,
            attempt_number,
        ),
    )


def _load_claim(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    impact_root_id: PropositionId,
    attempt_number: int,
) -> _Claim:
    scope = _required_scope(cursor, tenant_id, scope_id)
    target = next(
        (item for item in scope.targets if item.impact_root_id == impact_root_id),
        None,
    )
    if target is None:
        raise ReconciliationClaimConflict("reconciliation target is missing")
    return _Claim(
        scope=scope,
        target=target,
        attempt=_load_attempt(cursor, tenant_id, scope_id, impact_root_id, attempt_number),
    )


def _require_claim(cursor: Any, claim: _Claim, worker_id: str) -> None:
    cursor.execute(
        """
        SELECT status, current_attempt, claimed_by, required_generation
        FROM workflow_reconciliation.targets
        WHERE tenant_id = %s AND scope_id = %s AND impact_root_id = %s
        FOR UPDATE
        """,
        (
            str(claim.scope.tenant_id),
            claim.scope.scope_id,
            str(claim.target.impact_root_id),
        ),
    )
    row = cursor.fetchone()
    if row is None or (
        row["status"] != ReconciliationTargetStatus.RUNNING.value
        or row["current_attempt"] != claim.attempt.attempt_number
        or row["claimed_by"] != worker_id
        or row["required_generation"] != claim.attempt.generation
    ):
        raise ReconciliationClaimConflict("reconciliation target lease is not held")


def _require_admission_claim(
    cursor: Any,
    claim: _AdmissionClaim,
    worker_id: str,
) -> None:
    cursor.execute(
        """
        SELECT status, current_attempt, claimed_by
        FROM workflow_reconciliation.admissions
        WHERE tenant_id = %s AND scope_id = %s AND generation = %s
        FOR UPDATE
        """,
        (
            str(claim.scope.tenant_id),
            claim.scope.scope_id,
            claim.generation,
        ),
    )
    row = cursor.fetchone()
    if row is None or (
        row["status"] != "running"
        or row["current_attempt"] != claim.attempt.attempt_number
        or row["claimed_by"] != worker_id
    ):
        raise ReconciliationClaimConflict("reconciliation admission lease is not held")


def _require_execution_identity(
    row: dict[str, Any],
    principal: PrincipalContext,
    config: SemanticExecutionConfig,
    max_attempts: int,
) -> None:
    expected = (
        _digest(principal),
        _execution_config_digest(config, max_attempts),
    )
    actual = (row["principal_digest"], row["config_digest"])
    if actual != expected:
        raise ReconciliationScopeConflict(
            "reconciliation Principal or execution configuration changed after scheduling"
        )


def _update_scope_status(
    cursor: Any,
    tenant_id: TenantId,
    scope_id: str,
    now: Any,
) -> None:
    cursor.execute(
        """
        SELECT scope.generation,
            count(*) FILTER (WHERE target.status = 'failed') AS failed,
            count(*) FILTER (WHERE target.status = 'running') AS running,
            count(*) FILTER (WHERE target.status <> 'settled') AS unsettled,
            min(target.last_error_code) FILTER (WHERE target.status = 'failed') AS error_code,
            COALESCE(bool_or(admission.status = 'failed'), false) AS admission_failed,
            COALESCE(bool_or(admission.status = 'running'), false) AS admission_running,
            COALESCE(bool_or(admission.status IN ('pending', 'running')), false)
                AS admission_unsettled,
            min(admission.last_error_code) FILTER (WHERE admission.status = 'failed')
                AS admission_error_code
        FROM workflow_reconciliation.scopes AS scope
        LEFT JOIN workflow_reconciliation.targets AS target
          ON target.tenant_id = scope.tenant_id
         AND target.scope_id = scope.scope_id
         AND target.required_generation = scope.generation
        LEFT JOIN workflow_reconciliation.admissions AS admission
          ON admission.tenant_id = scope.tenant_id
         AND admission.scope_id = scope.scope_id
         AND admission.generation = scope.generation
        WHERE scope.tenant_id = %s AND scope.scope_id = %s
        GROUP BY scope.generation
        """,
        (str(tenant_id), scope_id),
    )
    row = cursor.fetchone()
    if row is None:
        raise ReconciliationScopeConflict("reconciliation scope is missing")
    if int(row["failed"]) > 0 or bool(row["admission_failed"]):
        status = ReconciliationStatus.FAILED
        error_code = (
            row["error_code"] or row["admission_error_code"] or "reconciliation_work_failed"
        )
        completed_at = None
    elif int(row["unsettled"]) == 0 and not bool(row["admission_unsettled"]):
        status = ReconciliationStatus.COMPLETE
        error_code = None
        completed_at = now
    elif int(row["running"]) > 0 or bool(row["admission_running"]):
        status = ReconciliationStatus.RUNNING
        error_code = None
        completed_at = None
    else:
        status = ReconciliationStatus.PENDING
        error_code = None
        completed_at = None
    cursor.execute(
        """
        UPDATE workflow_reconciliation.scopes
        SET status = %s, last_error_code = %s, updated_at = %s, completed_at = %s
        WHERE tenant_id = %s AND scope_id = %s
        """,
        (
            status.value,
            error_code,
            now,
            completed_at,
            str(tenant_id),
            scope_id,
        ),
    )


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _digest(value: BaseModel | dict[str, Any]) -> str:
    payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _execution_config_digest(config: SemanticExecutionConfig, max_attempts: int) -> str:
    return _digest(
        {
            "semantic_execution": config.model_dump(mode="json"),
            "workflow_max_attempts": max_attempts,
        }
    )


def _evidence_event_digest(event: EvidenceRouteEvent) -> str:
    return _digest(
        {
            "tenant_id": str(event.tenant_id),
            "event_id": event.event_id,
            "evidence_id": str(event.evidence_id),
            "semantic_route": event.semantic_route.value,
            "old_head_evidence_id": _optional_id(event.old_head_evidence_id),
            "new_head_evidence_id": str(event.new_head_evidence_id),
            "created_at": event.created_at.isoformat(),
        }
    )


def _object_event_digest(event: ObjectOutboxEvent) -> str:
    return _digest(
        {
            "tenant_id": str(event.tenant_id),
            "event_id": event.event_id,
            "event_kind": event.event_kind.value,
            "object_id": None if event.object_id is None else str(event.object_id),
            "binding_id": event.binding_id,
            "merge_id": event.merge_id,
            "object_registry_version": event.object_registry_version,
            "binding_sequence": event.binding_sequence,
            "created_at": event.created_at.isoformat(),
        }
    )


def _scope_id(
    tenant_id: TenantId,
    trigger_kind: ReconciliationTriggerKind,
    subject_key: str,
) -> str:
    digest = hashlib.sha256(f"{tenant_id}|{trigger_kind.value}|{subject_key}".encode()).hexdigest()
    return f"recon-{digest[:32]}"


def _semantic_run_id(
    tenant_id: TenantId,
    scope_id: str,
    impact_root_id: PropositionId,
    generation: int,
    attempt_number: int,
) -> RunId:
    digest = hashlib.sha256(
        (f"{tenant_id}|{scope_id}|{impact_root_id}|{generation}|{attempt_number}").encode()
    ).hexdigest()
    return RunId(f"reconcile-{digest[:32]}")


def _admission_run_id(
    tenant_id: TenantId,
    scope_id: str,
    generation: int,
    attempt_number: int,
) -> RunId:
    digest = hashlib.sha256(
        (f"{tenant_id}|{scope_id}|admission|{generation}|{attempt_number}").encode()
    ).hexdigest()
    return RunId(f"reconcile-{digest[:32]}")


def _optional_id(value: EvidenceId | None) -> str | None:
    return None if value is None else str(value)
