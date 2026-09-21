from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

from psycopg import Connection
from pydantic import Field

from fyralis.entity_resolution.runtime import EntityResolutionRuntimeService
from fyralis.entity_resolution.types import ProcessEvidenceResolutionRequest
from fyralis.foundation import Contract, EvidenceId, PrincipalContext, TenantId

ConnectionFactory = Callable[[], Connection[Any]]


class EntityResolutionBackfillReport(Contract):
    considered: Annotated[int, Field(ge=0)]
    processed: Annotated[int, Field(ge=0)]
    remaining: Annotated[int, Field(ge=0)]
    evidence_ids: tuple[EvidenceId, ...] = ()


class EntityResolutionBackfillService:
    """Restart-safe Evidence backfill through the same production runtime receipt boundary."""

    def __init__(
        self,
        connect: ConnectionFactory,
        runtime: EntityResolutionRuntimeService,
        *,
        activation_id: str,
        activation_version: str,
    ) -> None:
        if not activation_id.strip() or not activation_version.strip():
            raise ValueError("backfill activation identity cannot be blank")
        self._connect = connect
        self._runtime = runtime
        self._activation_id = activation_id
        self._activation_version = activation_version

    def run(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        limit: int = 100,
    ) -> EntityResolutionBackfillReport:
        if principal.tenant_id != tenant_id:
            raise ValueError("backfill Principal and tenant must match")
        if not 1 <= limit <= 10_000:
            raise ValueError("backfill limit must be between 1 and 10000")
        pending = self._pending(tenant_id, principal, limit)
        processed: list[EvidenceId] = []
        for evidence_id in pending:
            self._runtime.process(
                ProcessEvidenceResolutionRequest(
                    tenant_id=tenant_id,
                    evidence_id=evidence_id,
                    principal=principal,
                )
            )
            processed.append(evidence_id)
        remaining = self._remaining_count(tenant_id, principal)
        return EntityResolutionBackfillReport(
            considered=len(pending),
            processed=len(processed),
            remaining=remaining,
            evidence_ids=tuple(processed),
        )

    def _pending(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        limit: int,
    ) -> tuple[EvidenceId, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT evidence.evidence_id
                FROM evidence.items AS evidence
                LEFT JOIN entity_resolution.runtime_jobs AS job
                  ON job.tenant_id = evidence.tenant_id
                 AND job.evidence_id = evidence.evidence_id
                 AND job.activation_id = %s
                 AND job.activation_version = %s
                 AND job.status = 'complete'
                WHERE evidence.tenant_id = %s
                  AND evidence.access_compartments <@ %s::text[]
                  AND job.runtime_job_id IS NULL
                ORDER BY evidence.evidence_sequence
                LIMIT %s
                """,
                (
                    self._activation_id,
                    self._activation_version,
                    str(tenant_id),
                    sorted(principal.compartments),
                    limit,
                ),
            ).fetchall()
        return tuple(EvidenceId(row[0]) for row in rows)

    def _remaining_count(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
    ) -> int:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT count(*)
                FROM evidence.items AS evidence
                LEFT JOIN entity_resolution.runtime_jobs AS job
                  ON job.tenant_id = evidence.tenant_id
                 AND job.evidence_id = evidence.evidence_id
                 AND job.activation_id = %s
                 AND job.activation_version = %s
                 AND job.status = 'complete'
                WHERE evidence.tenant_id = %s
                  AND evidence.access_compartments <@ %s::text[]
                  AND job.runtime_job_id IS NULL
                """,
                (
                    self._activation_id,
                    self._activation_version,
                    str(tenant_id),
                    sorted(principal.compartments),
                ),
            ).fetchone()
        assert row is not None
        return int(row[0])
