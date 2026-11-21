"""Reconcile native HR V2 observations through the existing sole canonical writer."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fyralis.evidence import stable_payload_digest
from fyralis.ingestion.types import AdaptedEvidenceCommandV1


def reconcile_hr_managed_revision_v2(
    connect: Callable[[], Any], adapted: AdaptedEvidenceCommandV1, *, observed_at: datetime
) -> AdaptedEvidenceCommandV1:
    """Keep stored semantic order; link new revisions to the current native head."""
    candidate = adapted.candidate
    namespace = dict(candidate.attributes).get("source_primary_reference_namespace")
    if namespace not in {"ashby.job.id", "hibob.employee.id"}:
        raise ValueError("HR reconciliation requires a validated exact source primary")
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("HR observation order requires the immutable aware capture time")
    with connect() as connection:
        stored = connection.execute(
            "SELECT revision_order,predecessor_revision_key FROM evidence.items "
            "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s AND "
            "revision_key=%s",
            (
                candidate.tenant_id,
                candidate.source_instance_id,
                candidate.source_item_key,
                candidate.revision_key,
            ),
        ).fetchone()
        head = connection.execute(
            "SELECT current_head_revision_key FROM evidence.source_items WHERE tenant_id=%s "
            "AND source_instance_id=%s AND source_item_key=%s",
            (candidate.tenant_id, candidate.source_instance_id, candidate.source_item_key),
        ).fetchone()
    order = candidate.revision_order
    if stored is not None:
        order = stored[0]
    elif namespace == "hibob.employee.id":
        observed = observed_at.astimezone(UTC)
        order = int(observed.timestamp()) * 1_000_000 + observed.microsecond
    candidate = candidate.model_copy(
        update={
            "revision_order": order,
            "predecessor_revision_key": stored[1]
            if stored is not None
            else None
            if head is None
            else head[0],
        }
    )
    return adapted.model_copy(
        update={"candidate": candidate, "candidate_digest": stable_payload_digest(candidate)}
    )
