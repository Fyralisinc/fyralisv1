from __future__ import annotations

import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import (
    Clock,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from fyralis.objects import (
    BindEvidenceRequest,
    GroundingCandidate,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
    exact_grounding_matches,
)

ConnectionFactory = Callable[[], Connection[Any]]
_EXTRACTOR_VERSION = "exact-catalog-mentions-v1"
_RESOLVER_VERSION = "exact-source-and-alias-v1"
_MAX_ATTEMPTS = 3


class GroundingWorkerError(RuntimeError):
    pass


class GroundingContractError(GroundingWorkerError):
    pass


class _GroundingEvidenceReader:
    def __init__(self, ledger: EvidenceLedger) -> None:
        self._ledger = ledger

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        return self._ledger.get_for_grounding(tenant_id, evidence_id, principal)

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        }

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._ledger.through_sequence(tenant_id, maximum_sequence, principal)

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            item
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            item.evidence_id for item in self.get_many(tenant_id, evidence_ids, principal)
        )


@dataclass(frozen=True)
class GroundingWorkLease:
    tenant_id: str
    grounding_work_id: str
    evidence_id: str
    attempt_number: int
    worker_id: str
    source_instance_id: str
    source_grounding_policy_version: str
    primary_object_claim: dict[str, object]
    captured_primary_reference: str
    arrival_access_assertion: dict[str, object]
    content: str
    author_locator: str | None
    source_item_key: str | None = None


@dataclass(frozen=True)
class GroundingBatchResult:
    claimed: int
    completed_pending_authorization: int
    identity_parked: int
    quarantined: int
    retryable_failure: int


@dataclass(frozen=True)
class _ReferenceOutcome:
    role: str
    relationship: str
    expected_kind: str
    reference: SourceReferenceInput
    resolution_kind: ResolutionKind
    object_id: str | None


class ExactGroundingWorker:
    """Bounded, deterministic grounding that cannot grant route readiness."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence_ledger: EvidenceLedger,
        *,
        clock: Clock | None = None,
        max_attempts: int = _MAX_ATTEMPTS,
        max_workers: int = 4,
        tenant_id: TenantId | None = None,
        source_instance_id: SourceInstanceId | None = None,
    ) -> None:
        if max_attempts < 1 or max_workers < 1:
            raise ValueError("max_attempts and max_workers must be positive")
        if (tenant_id is None) != (source_instance_id is None):
            raise ValueError("grounding scope requires both tenant and source")
        self._tenant_scope = tenant_id
        self._source_scope = source_instance_id
        self._connect = connect
        self._clock = clock or SystemClock()
        self._objects = ObjectRegistry(
            connect, _GroundingEvidenceReader(evidence_ledger), clock=self._clock
        )
        self._max_attempts = max_attempts
        self._max_workers = max_workers

    def claim_batch(
        self, *, worker_id: str, limit: int, lease_until: datetime
    ) -> tuple[GroundingWorkLease, ...]:
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if limit < 1:
            raise ValueError("limit must be positive")
        now = self._clock.now()
        if lease_until <= now:
            raise ValueError("lease_until must be in the future")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                WITH claimable AS (
                    SELECT work.tenant_id, work.grounding_work_id
                    FROM ingestion.grounding_readiness_work AS work
                    WHERE (
                            work.current_state IN ('PENDING_GROUNDING', 'RETRYABLE_FAILURE')
                            OR (
                                work.current_state = 'GROUNDING_IN_PROGRESS'
                                AND work.lease_expires_at <= %s
                            )
                          )
                      AND work.attempt_number < %s
                      AND (%s::text IS NULL OR work.tenant_id=%s)
                      AND (%s::text IS NULL OR work.source_instance_id=%s)
                    ORDER BY work.created_at, work.tenant_id, work.grounding_work_id
                    FOR UPDATE SKIP LOCKED
                    LIMIT %s
                ), claimed AS (
                    UPDATE ingestion.grounding_readiness_work AS work
                    SET current_state = 'GROUNDING_IN_PROGRESS',
                        attempt_number = work.attempt_number + 1,
                        lease_owner = %s,
                        lease_expires_at = %s,
                        updated_at = %s
                    FROM claimable
                    WHERE work.tenant_id = claimable.tenant_id
                      AND work.grounding_work_id = claimable.grounding_work_id
                    RETURNING work.*
                )
                SELECT claimed.*, item.content, item.author_locator, item.source_item_key
                FROM claimed
                JOIN evidence.items AS item
                  ON item.tenant_id = claimed.tenant_id
                 AND item.evidence_id = claimed.evidence_id
                ORDER BY claimed.created_at, claimed.tenant_id, claimed.grounding_work_id
                """,
                (
                    now,
                    self._max_attempts,
                    self._tenant_scope,
                    self._tenant_scope,
                    self._source_scope,
                    self._source_scope,
                    limit,
                    worker_id,
                    lease_until,
                    now,
                ),
            )
            rows = cursor.fetchall()
            for row in rows:
                cursor.execute(
                    """
                    INSERT INTO ingestion.grounding_attempts (
                        tenant_id, grounding_work_id, attempt_number, worker_id,
                        extractor_version, resolver_version,
                        source_grounding_policy_version, object_registry_version,
                        started_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s,
                              COALESCE((
                                  SELECT last_object_version
                                  FROM objects.registry_versions
                                  WHERE tenant_id = %s
                              ), 0), %s)
                    """,
                    (
                        row["tenant_id"],
                        row["grounding_work_id"],
                        row["attempt_number"],
                        worker_id,
                        _EXTRACTOR_VERSION,
                        _RESOLVER_VERSION,
                        row["source_grounding_policy_version"],
                        row["tenant_id"],
                        now,
                    ),
                )
        return tuple(self._lease(row, worker_id) for row in rows)

    def run_batch(
        self, *, worker_id: str, limit: int, lease_until: datetime
    ) -> GroundingBatchResult:
        leases = self.claim_batch(worker_id=worker_id, limit=limit, lease_until=lease_until)
        counts = {
            "GROUNDING_COMPLETE_PENDING_AUTHORIZATION": 0,
            "IDENTITY_PARKED": 0,
            "QUARANTINED": 0,
            "RETRYABLE_FAILURE": 0,
        }
        preparation_errors: dict[str, Exception] = {}
        for lease in leases:
            try:
                if lease.source_grounding_policy_version == "aws-resource-v1":
                    self._provision_aws_resource(lease)
                elif lease.source_grounding_policy_version == "grafana-occurrence-v1":
                    self._provision_grafana_occurrence(lease)
                elif lease.source_grounding_policy_version in {"ashby-job-v1", "hibob-profile-v1"}:
                    self._provision_hr_record(lease)
                elif lease.source_grounding_policy_version == "telegram-dialog-v2":
                    self._provision_telegram_message(lease)
                elif lease.source_grounding_policy_version == "discord-channel-v1":
                    self._provision_discord_message(lease)
                elif lease.source_grounding_policy_version == "sap-b1-resource-v1":
                    self._provision_sap_b1_resource(lease)
                elif lease.source_grounding_policy_version == "github-repository-v1":
                    self._provision_github_actor(lease)
            except Exception as error:
                preparation_errors[lease.grounding_work_id] = error
        catalogs = {
            tenant_id: self._catalog_candidates(TenantId(tenant_id))
            for tenant_id in sorted({lease.tenant_id for lease in leases})
        }

        def decide(lease: GroundingWorkLease) -> str:
            error = preparation_errors.get(lease.grounding_work_id)
            if error is not None:
                return self._record_failure(lease, error)
            return self._run_one(
                lease,
                catalogs[lease.tenant_id][0],
                catalogs[lease.tenant_id][1],
            )

        with ThreadPoolExecutor(max_workers=min(self._max_workers, len(leases) or 1)) as executor:
            decisions = executor.map(decide, leases)
        for decision in decisions:
            counts[decision] += 1
        return GroundingBatchResult(
            claimed=len(leases),
            completed_pending_authorization=counts["GROUNDING_COMPLETE_PENDING_AUTHORIZATION"],
            identity_parked=counts["IDENTITY_PARKED"],
            quarantined=counts["QUARANTINED"],
            retryable_failure=counts["RETRYABLE_FAILURE"],
        )

    def _provision_sap_b1_resource(self, lease: GroundingWorkLease) -> None:
        from fyralis.app.sap_b1_grounding import (
            assert_current_sap_b1_grounding_v1,
            sap_b1_primary_registration_v1,
        )

        try:
            request = sap_b1_primary_registration_v1(lease)
        except ValueError as error:
            raise GroundingContractError(str(error)) from error
        reference = request.source_reference
        assert reference is not None
        with self._connect() as connection, connection.transaction(), connection.cursor() as cursor:
            assert_current_sap_b1_grounding_v1(cursor, lease)
            self._objects.register(
                request,
                _stable_id(
                    "sap-b1-register-resource-v1",
                    lease.tenant_id,
                    lease.source_instance_id,
                    reference.namespace,
                    reference.value,
                ),
            )

    def _provision_github_actor(self, lease: GroundingWorkLease) -> None:
        if lease.author_locator is None:
            return
        prefix = "github:user:"
        actor = lease.author_locator.removeprefix(prefix)
        if (
            not lease.author_locator.startswith(prefix)
            or not actor.isascii()
            or not actor.isdecimal()
        ):
            raise GroundingContractError("GitHub actor must be an exact numeric provider identity")
        self._objects.register(
            RegisterObjectRequest(
                tenant_id=TenantId(lease.tenant_id),
                kind=ObjectKind.PERSON,
                canonical_name=f"GitHub user {actor}",
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId(lease.source_instance_id),
                    namespace="github.user.id",
                    value=actor,
                ),
            ),
            f"github-native-actor-v1:{lease.source_instance_id}:{actor}",
        )

    def _provision_telegram_message(self, lease: GroundingWorkLease) -> None:
        from fyralis.app.telegram_grounding import (
            telegram_actor_registration_v2,
            telegram_primary_registration_v2,
        )

        for request in (
            telegram_primary_registration_v2(lease),
            telegram_actor_registration_v2(lease),
        ):
            if request is None:
                continue
            reference = request.source_reference
            assert reference is not None
            self._objects.register(
                request,
                _stable_id(
                    "telegram-register-provider-reference-v2",
                    lease.tenant_id,
                    lease.source_instance_id,
                    reference.namespace,
                    reference.value,
                ),
            )

    def _provision_discord_message(self, lease: GroundingWorkLease) -> None:
        from fyralis.app.discord_grounding import (
            discord_actor_registration_v1,
            discord_primary_registration_v1,
        )

        for request in (
            discord_primary_registration_v1(lease),
            discord_actor_registration_v1(lease),
        ):
            if request is None:
                continue
            reference = request.source_reference
            assert reference is not None
            self._objects.register(
                request,
                _stable_id(
                    "discord-register-provider-reference-v1",
                    lease.tenant_id,
                    lease.source_instance_id,
                    reference.namespace,
                    reference.value,
                ),
            )

    def _provision_hr_record(self, lease: GroundingWorkLease) -> None:
        from fyralis.app.hr_source_authority import hr_primary_registration_v1

        request = hr_primary_registration_v1(lease)
        reference = request.source_reference
        assert reference is not None
        self._objects.register(
            request,
            _stable_id(
                "hr-register-record-v1",
                lease.tenant_id,
                lease.source_instance_id,
                reference.namespace,
                reference.value,
            ),
        )

    def _provision_aws_resource(self, lease: GroundingWorkLease) -> None:
        from fyralis.app.aws_authority import aws_primary_registration_v1

        request = aws_primary_registration_v1(lease)
        self._objects.register(
            request,
            _stable_id(
                "aws-register-resource-v1",
                lease.tenant_id,
                lease.source_instance_id,
                lease.captured_primary_reference,
            ),
        )

    def _provision_grafana_occurrence(self, lease: GroundingWorkLease) -> None:
        claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
            lease.primary_object_claim, strict=True
        )
        if (
            claim.object_kind != ObjectKind.OTHER.value
            or claim.reference_namespace
            not in {
                "grafana.alert.occurrence.identity.v1",
                "grafana.annotation.identity.v1",
            }
            or claim.reference_value != lease.captured_primary_reference
        ):
            raise GroundingContractError("Grafana intrinsic primary claim is inconsistent")
        label = "alert" if claim.reference_namespace.startswith("grafana.alert.") else "annotation"
        digest = hashlib.sha256(claim.reference_value.encode()).hexdigest()[:16]
        self._objects.register(
            RegisterObjectRequest(
                tenant_id=TenantId(lease.tenant_id),
                kind=ObjectKind.OTHER,
                canonical_name=f"Grafana {label} occurrence {digest}",
                source_reference=SourceReferenceInput(
                    source_instance_id=SourceInstanceId(lease.source_instance_id),
                    namespace=claim.reference_namespace,
                    value=claim.reference_value,
                ),
            ),
            _stable_id(
                "grafana-register-occurrence-v1",
                lease.tenant_id,
                lease.source_instance_id,
                claim.reference_namespace,
                claim.reference_value,
            ),
        )

    def redrive(
        self,
        *,
        tenant_id: TenantId,
        grounding_work_id: str,
        requested_by: str,
        reason: str,
    ) -> None:
        if not requested_by.strip() or not reason.strip():
            raise ValueError("redrive requester and reason cannot be blank")
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                """
                SELECT current_state
                FROM ingestion.grounding_readiness_work
                WHERE tenant_id = %s AND grounding_work_id = %s
                FOR UPDATE
                """,
                (str(tenant_id), grounding_work_id),
            ).fetchone()
            if row is None:
                raise GroundingWorkerError("grounding work does not exist")
            previous = str(row[0])
            if previous not in {"IDENTITY_PARKED", "QUARANTINED", "RETRYABLE_FAILURE"}:
                raise GroundingWorkerError(
                    "only parked, quarantined, or retryable work may redrive"
                )
            sequence_row = connection.execute(
                """
                SELECT COALESCE(max(redrive_sequence), 0) + 1
                FROM ingestion.grounding_redrives
                WHERE tenant_id = %s AND grounding_work_id = %s
                """,
                (str(tenant_id), grounding_work_id),
            ).fetchone()
            if sequence_row is None:
                raise GroundingWorkerError("grounding redrive sequence query returned no row")
            sequence = sequence_row[0]
            connection.execute(
                """
                INSERT INTO ingestion.grounding_redrives (
                    tenant_id, grounding_work_id, redrive_sequence, previous_state,
                    requested_by, reason, requested_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(tenant_id),
                    grounding_work_id,
                    sequence,
                    previous,
                    requested_by,
                    reason,
                    now,
                ),
            )
            connection.execute(
                """
                UPDATE ingestion.grounding_readiness_work
                SET current_state = 'PENDING_GROUNDING',
                    lease_owner = NULL,
                    lease_expires_at = NULL,
                    updated_at = %s
                WHERE tenant_id = %s AND grounding_work_id = %s
                """,
                (now, str(tenant_id), grounding_work_id),
            )

    def _run_one(
        self,
        lease: GroundingWorkLease,
        object_registry_version: int,
        candidates: tuple[GroundingCandidate, ...],
    ) -> str:
        try:
            return self._process(lease, object_registry_version, candidates)
        except Exception as error:
            return self._record_failure(lease, error)

    def _process(
        self,
        lease: GroundingWorkLease,
        object_registry_version: int,
        candidates: tuple[GroundingCandidate, ...],
    ) -> str:
        tenant_id = TenantId(lease.tenant_id)
        source_instance_id = SourceInstanceId(lease.source_instance_id)
        principal = self._principal(lease)
        claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
            lease.primary_object_claim, strict=True
        )
        expected_claim_contracts = {
            "sap-b1-resource-v1": {("sap_b1.resource.identity.v1", "other")},
            "aws-resource-v1": {("aws.resource.arn", "other")},
            "jira-project-v1": {("jira.project.id", "project")},
            "github-repository-v1": {("github.repository.id", "repository")},
            "slack-channel-v1": {("slack.channel.id", "other")},
            "miro-board-v1": {("miro.board.id", "other")},
            "figma-file-v1": {("figma.file.key", "document")},
            "ashby-job-v1": {("ashby.job.id", "document")},
            "hibob-profile-v1": {("hibob.employee.id", "document")},
            "telegram-dialog-v2": {("telegram.dialog.identity.v2", "other")},
            "discord-channel-v1": {("discord.channel.identity.v1", "other")},
            "google-drive-file-v1": {("google_drive.file.id", "document")},
            "grafana-occurrence-v1": {
                ("grafana.alert.occurrence.identity.v1", "other"),
                ("grafana.annotation.identity.v1", "other"),
            },
        }.get(lease.source_grounding_policy_version)
        if (
            expected_claim_contracts is None
            or (claim.reference_namespace, claim.object_kind) not in expected_claim_contracts
        ):
            raise GroundingContractError("primary claim violates the source grounding policy")
        if claim.reference_value != lease.captured_primary_reference:
            raise GroundingContractError(
                "captured primary reference conflicts with the typed claim"
            )
        primary = self._resolve_reference(
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            role="primary",
            relationship=claim.relationship,
            expected_kind=claim.object_kind,
            namespace=claim.reference_namespace,
            value=claim.reference_value,
            principal=principal,
        )
        actor = self._actor_outcome(lease, principal)
        reference_outcomes = (primary,) if actor is None else (primary, actor)
        literal_outcomes = self._literal_outcomes(lease, principal, candidates)
        if self._objects.object_registry_version(tenant_id) != object_registry_version:
            raise GroundingWorkerError("Object Registry changed during the grounding pass")
        resolved = sum(
            item.resolution_kind is ResolutionKind.RESOLVED for item in reference_outcomes
        ) + sum(item[3] is ResolutionKind.RESOLVED for item in literal_outcomes)
        ambiguous = sum(
            item.resolution_kind is ResolutionKind.AMBIGUOUS for item in reference_outcomes
        ) + sum(item[3] is ResolutionKind.AMBIGUOUS for item in literal_outcomes)
        unresolved = sum(
            item.resolution_kind is ResolutionKind.UNRESOLVED for item in reference_outcomes
        ) + sum(item[3] is ResolutionKind.UNRESOLVED for item in literal_outcomes)
        decision = (
            "GROUNDING_COMPLETE_PENDING_AUTHORIZATION"
            if primary.resolution_kind is ResolutionKind.RESOLVED
            else "IDENTITY_PARKED"
        )
        self._finalize(
            lease,
            decision=decision,
            references=reference_outcomes,
            literals=literal_outcomes,
            resolved=resolved,
            ambiguous=ambiguous,
            unresolved=unresolved,
            no_candidate=1 if not literal_outcomes else 0,
            object_registry_version=object_registry_version,
            failure_reason=(
                None
                if decision == "GROUNDING_COMPLETE_PENDING_AUTHORIZATION"
                else "required primary source reference is unresolved"
            ),
        )
        return decision

    def _resolve_reference(
        self,
        *,
        tenant_id: TenantId,
        source_instance_id: SourceInstanceId,
        role: str,
        relationship: str,
        expected_kind: str,
        namespace: str,
        value: str,
        principal: PrincipalContext,
    ) -> _ReferenceOutcome:
        reference = SourceReferenceInput(
            source_instance_id=source_instance_id,
            namespace=namespace,
            value=value,
        )
        item = self._objects.resolve_source_reference(tenant_id, reference, principal)
        if item is not None and item.kind.value != expected_kind:
            raise GroundingContractError("source reference resolved to the wrong Object kind")
        return _ReferenceOutcome(
            role=role,
            relationship=relationship,
            expected_kind=expected_kind,
            reference=reference,
            resolution_kind=(
                ResolutionKind.UNRESOLVED if item is None else ResolutionKind.RESOLVED
            ),
            object_id=None if item is None else str(item.object_id),
        )

    def _actor_outcome(
        self, lease: GroundingWorkLease, principal: PrincipalContext
    ) -> _ReferenceOutcome | None:
        if lease.author_locator is None:
            return None
        if lease.source_grounding_policy_version == "telegram-dialog-v2":
            from fyralis.app.telegram_grounding import telegram_actor_registration_v2

            request = telegram_actor_registration_v2(lease)
            assert request is not None and request.source_reference is not None
            return self._resolve_reference(
                tenant_id=TenantId(lease.tenant_id),
                source_instance_id=SourceInstanceId(lease.source_instance_id),
                role="actor",
                relationship="metadata_author_provenance",
                expected_kind=request.kind.value,
                namespace=request.source_reference.namespace,
                value=request.source_reference.value,
                principal=principal,
            )
        if lease.source_grounding_policy_version == "discord-channel-v1":
            from fyralis.app.discord_grounding import discord_actor_registration_v1

            request = discord_actor_registration_v1(lease)
            assert request is not None and request.source_reference is not None
            return self._resolve_reference(
                tenant_id=TenantId(lease.tenant_id),
                source_instance_id=SourceInstanceId(lease.source_instance_id),
                role="actor",
                relationship="metadata_author_provenance",
                expected_kind=request.kind.value,
                namespace=request.source_reference.namespace,
                value=request.source_reference.value,
                principal=principal,
            )
        policies = {
            "jira-project-v1": ("jira:user:", "jira.user.account_id"),
            "github-repository-v1": ("github:user:", "github.user.id"),
            "slack-channel-v1": ("slack:user:", "slack.user.id"),
            "grafana-occurrence-v1": ("grafana:user:", "grafana.user.id"),
            "ashby-job-v1": ("ashby:user:", "ashby.user.id"),
        }
        selected = policies.get(lease.source_grounding_policy_version)
        if selected is None:
            raise GroundingContractError("source grounding policy has no actor reference contract")
        prefix, namespace = selected
        value = lease.author_locator.removeprefix(prefix)
        if not lease.author_locator.startswith(prefix) or not value:
            raise GroundingContractError("actor locator violates the source grounding policy")
        return self._resolve_reference(
            tenant_id=TenantId(lease.tenant_id),
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            role="actor",
            relationship="metadata_author_provenance",
            expected_kind=ObjectKind.PERSON.value,
            namespace=namespace,
            value=value,
            principal=principal,
        )

    def _literal_outcomes(
        self,
        lease: GroundingWorkLease,
        principal: PrincipalContext,
        candidates: tuple[GroundingCandidate, ...],
    ) -> tuple[tuple[int, int, str, ResolutionKind, tuple[str, ...], str], ...]:
        outcomes: list[tuple[int, int, str, ResolutionKind, tuple[str, ...], str]] = []
        for match in exact_grounding_matches(lease.content, candidates):
            mention = Mention(text=match.text, start=match.start, end=match.end)
            command_id = _stable_id(
                "grounding-bind-v1",
                lease.tenant_id,
                lease.grounding_work_id,
                str(lease.attempt_number),
                str(match.start),
                str(match.end),
                match.text,
            )
            result = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=TenantId(lease.tenant_id),
                    evidence_id=EvidenceId(lease.evidence_id),
                    mention=mention,
                    resolver_version=_RESOLVER_VERSION,
                    principal=principal,
                ),
                command_id,
            )
            outcomes.append(
                (
                    match.start,
                    match.end,
                    match.text,
                    result.binding.resolution_kind,
                    tuple(str(item) for item in result.binding.object_ids),
                    result.binding.binding_id,
                )
            )
        return tuple(outcomes)

    def _catalog_candidates(
        self, tenant_id: TenantId
    ) -> tuple[int, tuple[GroundingCandidate, ...]]:
        with self._connect() as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            version_row = connection.execute(
                "SELECT last_object_version FROM objects.registry_versions WHERE tenant_id = %s",
                (str(tenant_id),),
            ).fetchone()
            version = 0 if version_row is None else int(version_row[0])
            rows = connection.execute(
                """
                SELECT item.object_id, item.canonical_name,
                       COALESCE(array_agg(alias.alias ORDER BY alias.alias)
                           FILTER (WHERE alias.alias IS NOT NULL), ARRAY[]::text[])
                FROM objects.objects AS item
                LEFT JOIN objects.object_aliases AS alias
                  ON alias.tenant_id = item.tenant_id
                 AND alias.object_id = item.object_id
                WHERE item.tenant_id = %s
                GROUP BY item.object_id, item.canonical_name
                ORDER BY item.object_id
                """,
                (str(tenant_id),),
            ).fetchall()
        return (
            version,
            tuple(
                GroundingCandidate(
                    object_id=row[0],
                    names=(str(row[1]), *(str(alias) for alias in row[2])),
                )
                for row in rows
            ),
        )

    def _finalize(
        self,
        lease: GroundingWorkLease,
        *,
        decision: str,
        references: tuple[_ReferenceOutcome, ...],
        literals: tuple[tuple[int, int, str, ResolutionKind, tuple[str, ...], str], ...],
        resolved: int,
        ambiguous: int,
        unresolved: int,
        no_candidate: int,
        object_registry_version: int,
        failure_reason: str | None,
    ) -> None:
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            held = connection.execute(
                """
                SELECT 1 FROM ingestion.grounding_readiness_work
                WHERE tenant_id = %s AND grounding_work_id = %s
                  AND current_state = 'GROUNDING_IN_PROGRESS'
                  AND attempt_number = %s AND lease_owner = %s
                  AND lease_expires_at > %s
                FOR UPDATE
                """,
                (
                    lease.tenant_id,
                    lease.grounding_work_id,
                    lease.attempt_number,
                    lease.worker_id,
                    now,
                ),
            ).fetchone()
            if held is None:
                raise GroundingWorkerError("grounding lease is no longer held")
            if (
                lease.source_grounding_policy_version == "sap-b1-resource-v1"
                and decision == "GROUNDING_COMPLETE_PENDING_AUTHORIZATION"
            ):
                from fyralis.app.sap_b1_grounding import assert_current_sap_b1_grounding_v1

                with connection.cursor() as cursor:
                    assert_current_sap_b1_grounding_v1(cursor, lease)
            for item in references:
                connection.execute(
                    """
                    INSERT INTO ingestion.grounding_reference_decisions (
                        tenant_id, grounding_work_id, attempt_number, reference_role,
                        relationship, expected_object_kind, source_instance_id,
                        reference_namespace, reference_value, resolution_kind,
                        object_id, resolver_version, decided_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        lease.tenant_id,
                        lease.grounding_work_id,
                        lease.attempt_number,
                        item.role,
                        item.relationship,
                        item.expected_kind,
                        str(item.reference.source_instance_id),
                        item.reference.namespace,
                        item.reference.value,
                        item.resolution_kind.value,
                        item.object_id,
                        _RESOLVER_VERSION,
                        now,
                    ),
                )
            for start, end, text, kind, object_ids, binding_id in literals:
                connection.execute(
                    """
                    INSERT INTO ingestion.grounding_literal_decisions (
                        tenant_id, grounding_work_id, attempt_number,
                        mention_start, mention_end, mention_text, resolution_kind,
                        candidate_object_ids, binding_id, extractor_version,
                        resolver_version, decided_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        lease.tenant_id,
                        lease.grounding_work_id,
                        lease.attempt_number,
                        start,
                        end,
                        text,
                        kind.value,
                        list(object_ids),
                        binding_id,
                        _EXTRACTOR_VERSION,
                        _RESOLVER_VERSION,
                        now,
                    ),
                )
            connection.execute(
                """
                UPDATE ingestion.grounding_attempts
                SET decision = %s, resolved_count = %s, ambiguous_count = %s,
                    unresolved_count = %s, no_candidate_count = %s,
                    object_registry_version = %s, failure_reason = %s, completed_at = %s
                WHERE tenant_id = %s AND grounding_work_id = %s AND attempt_number = %s
                """,
                (
                    decision,
                    resolved,
                    ambiguous,
                    unresolved,
                    no_candidate,
                    object_registry_version,
                    failure_reason,
                    now,
                    lease.tenant_id,
                    lease.grounding_work_id,
                    lease.attempt_number,
                ),
            )
            connection.execute(
                """
                UPDATE ingestion.grounding_readiness_work
                SET current_state = %s, lease_owner = NULL, lease_expires_at = NULL,
                    updated_at = %s
                WHERE tenant_id = %s AND grounding_work_id = %s
                  AND attempt_number = %s AND lease_owner = %s
                """,
                (
                    decision,
                    now,
                    lease.tenant_id,
                    lease.grounding_work_id,
                    lease.attempt_number,
                    lease.worker_id,
                ),
            )

    def _record_failure(self, lease: GroundingWorkLease, error: Exception) -> str:
        decision = (
            "QUARANTINED"
            if isinstance(error, GroundingContractError)
            else (
                "RETRYABLE_FAILURE" if lease.attempt_number < self._max_attempts else "QUARANTINED"
            )
        )
        reason = f"{type(error).__name__}: {error}"[:1000]
        self._finalize(
            lease,
            decision=decision,
            references=(),
            literals=(),
            resolved=0,
            ambiguous=0,
            unresolved=0,
            no_candidate=0,
            object_registry_version=self._objects.object_registry_version(
                TenantId(lease.tenant_id)
            ),
            failure_reason=reason,
        )
        return decision

    @staticmethod
    def _principal(lease: GroundingWorkLease) -> PrincipalContext:
        assertion = lease.arrival_access_assertion
        if assertion.get("tenant_id") != lease.tenant_id:
            raise GroundingContractError("arrival access assertion crosses tenants")
        raw_compartments = assertion.get("required_compartments")
        if not isinstance(raw_compartments, list) or not all(
            isinstance(item, str) for item in raw_compartments
        ):
            raise GroundingContractError("arrival access assertion is malformed")
        raw_principal_id = assertion.get("grounding_principal_id", "exact-grounding-worker")
        if not isinstance(raw_principal_id, str) or not raw_principal_id.strip():
            raise GroundingContractError("arrival grounding principal is malformed")
        raw_entitlement_groups = assertion.get("grounding_entitlement_groups", [])
        if not isinstance(raw_entitlement_groups, list) or not all(
            isinstance(item, str) for item in raw_entitlement_groups
        ):
            raise GroundingContractError("arrival grounding entitlement groups are malformed")
        return PrincipalContext(
            tenant_id=TenantId(lease.tenant_id),
            principal_id=PrincipalId(raw_principal_id),
            compartments=frozenset((*raw_compartments, *raw_entitlement_groups)),
            policy_version=1,
        )

    @staticmethod
    def _lease(row: dict[str, Any], worker_id: str) -> GroundingWorkLease:
        return GroundingWorkLease(
            tenant_id=str(row["tenant_id"]),
            grounding_work_id=str(row["grounding_work_id"]),
            evidence_id=str(row["evidence_id"]),
            attempt_number=int(row["attempt_number"]),
            worker_id=worker_id,
            source_instance_id=str(row["source_instance_id"]),
            source_grounding_policy_version=str(row["source_grounding_policy_version"]),
            primary_object_claim=dict(row["primary_object_claim"]),
            captured_primary_reference=str(row["captured_primary_reference"]),
            arrival_access_assertion=dict(row["arrival_access_assertion"]),
            content=str(row["content"]),
            author_locator=(None if row["author_locator"] is None else str(row["author_locator"])),
            source_item_key=None
            if row.get("source_item_key") is None
            else str(row["source_item_key"]),
        )


def _stable_id(domain: str, *parts: str) -> str:
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8"))
    digest.update(b"\x00")
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x00")
    return f"{domain}_{digest.hexdigest()}"
