"""Explicit repair of the historical shared-coordinator policy default incident.

This changes only unattempted pending work, with an audit in the existing redrive
log. It does not reauthorize, relabel a generation, edit custody, or release routes.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1


def repair_unattempted_github_grounding_policy(
    connect: Callable[[], Connection[Any]],
    *,
    tenant_id: str,
    source_instance_id: str,
    work_ids: tuple[str, ...],
    requested_by: str,
    reason: str,
    now: datetime,
) -> tuple[str, ...]:
    """Repair an explicitly reviewed set atomically; an exact repeat is a no-op."""
    if (
        not all(value.strip() for value in (tenant_id, source_instance_id, requested_by, reason))
        or not work_ids
        or any(not value.strip() for value in work_ids)
        or len(set(work_ids)) != len(work_ids)
        or now.tzinfo is None
        or now.utcoffset() is None
    ):
        raise ValueError("policy repair requires exact work IDs, identity, reason and aware time")
    repaired: list[str] = []
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute(
            """SELECT work.*, descriptor.source_type
               FROM ingestion.grounding_readiness_work AS work
               JOIN evidence.source_descriptors AS descriptor
                 ON descriptor.tenant_id=work.tenant_id
                AND descriptor.source_instance_id=work.source_instance_id
                AND descriptor.descriptor_version=work.source_descriptor_version
               WHERE work.tenant_id=%s AND work.source_instance_id=%s
                 AND work.grounding_work_id=ANY(%s)
               ORDER BY work.grounding_work_id FOR UPDATE OF work""",
            (tenant_id, source_instance_id, list(work_ids)),
        )
        rows = cursor.fetchall()
        if len(rows) != len(work_ids):
            raise ValueError("policy repair work is missing or outside the exact source")
        for row in rows:
            claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
                row["primary_object_claim"], strict=True
            )
            if (
                row["source_type"] != "github"
                or claim.reference_namespace != "github.repository.id"
                or claim.object_kind != "repository"
                or claim.reference_value != row["captured_primary_reference"]
            ):
                raise ValueError("policy repair requires a verified GitHub repository claim")
            if row["source_grounding_policy_version"] == "github-repository-v1":
                continue
            if (
                row["source_grounding_policy_version"] != "jira-project-v1"
                or row["current_state"] != "PENDING_GROUNDING"
                or row["attempt_number"] != 0
                or row["lease_owner"] is not None
                or row["lease_expires_at"] is not None
            ):
                raise ValueError("policy repair requires untouched pending Jira-default work")
            work_id = str(row["grounding_work_id"])
            cursor.execute(
                """INSERT INTO ingestion.grounding_redrives (
                     tenant_id, grounding_work_id, redrive_sequence, previous_state,
                     requested_by, reason, requested_at
                   ) SELECT %s, %s, COALESCE(MAX(redrive_sequence), 0)+1,
                            'PENDING_GROUNDING', %s, %s, %s
                     FROM ingestion.grounding_redrives
                     WHERE tenant_id=%s AND grounding_work_id=%s""",
                (
                    tenant_id,
                    work_id,
                    requested_by,
                    f"policy repair jira-project-v1 -> github-repository-v1: {reason}",
                    now,
                    tenant_id,
                    work_id,
                ),
            )
            cursor.execute(
                """UPDATE ingestion.grounding_readiness_work
                   SET source_grounding_policy_version='github-repository-v1', updated_at=%s
                   WHERE tenant_id=%s AND grounding_work_id=%s""",
                (now, tenant_id, work_id),
            )
            repaired.append(work_id)
    return tuple(repaired)
