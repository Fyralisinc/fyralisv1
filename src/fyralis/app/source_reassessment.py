"""Explicit, replayable recovery routes; original intake outcomes remain immutable."""

import hashlib
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext


def stage_source_reassessment(
    connect: Callable[[], Connection[Any]],
    principal: PrincipalContext,
    *,
    original_event_ids: tuple[str, ...],
    command_id: str,
) -> tuple[str, ...]:
    if (
        not command_id.strip()
        or not original_event_ids
        or len(set(original_event_ids)) != len(original_event_ids)
    ):
        raise ValueError("reassessment requires a named command and distinct original routes")
    tenant = str(principal.tenant_id)
    ledger = EvidenceLedger(connect)
    with connect() as connection:
        rows = connection.execute(
            "SELECT event_id,evidence_id,semantic_route,route_readiness_policy "
            "FROM evidence.route_outbox WHERE tenant_id=%s AND event_id=ANY(%s) "
            "AND reassessment_of_event_id IS NULL ORDER BY event_id",
            (tenant, list(original_event_ids)),
        ).fetchall()
        if len(rows) != len(original_event_ids):
            raise ValueError("reassessment requires existing original routes")
        for _, evidence_id, route, readiness in rows:
            if route != "assimilate" or readiness is not None:
                raise ValueError("only unguarded Assimilation routes support this recovery")
            if ledger.get(principal.tenant_id, evidence_id, principal) is None:
                raise ValueError("reassessment Evidence is not visible")
        by_original = {}
        for original, evidence_id, _, _ in rows:
            event_id = (
                "reassess_"
                + hashlib.sha256(f"{tenant}\0{command_id}\0{original}".encode()).hexdigest()[:32]
            )
            connection.execute(
                """INSERT INTO evidence.route_outbox
                   (tenant_id,event_id,evidence_id,semantic_route,new_head_evidence_id,status,
                    created_at,identity_ready,reassessment_of_event_id,reassessment_command_id)
                   VALUES (%s,%s,%s,'assimilate',%s,'pending',now(),true,%s,%s)
                   ON CONFLICT (tenant_id,event_id) DO NOTHING""",
                (tenant, event_id, evidence_id, evidence_id, original, command_id),
            )
            by_original[original] = event_id
        return tuple(by_original[event] for event in original_event_ids)
