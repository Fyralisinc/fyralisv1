"""Deterministic SAP collection grounding from accepted native custody only."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from fyralis.ingestion.sap_b1 import (
    SAP_GROUNDING_POLICY as SAP_GROUNDING_POLICY,
)
from fyralis.ingestion.sap_b1 import (
    SAP_REFERENCE_NAMESPACE,
    SAP_RELATIONSHIP,
    SAP_RESOURCES,
    sap_compartments,
    sap_source_prefix,
)
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput

if TYPE_CHECKING:
    from fyralis.app.grounding import GroundingWorkLease


def sap_b1_primary_registration_v1(lease: GroundingWorkLease) -> RegisterObjectRequest:
    claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
        lease.primary_object_claim, strict=True
    )
    prefix = sap_source_prefix(lease.source_instance_id)
    resource = claim.reference_value.removeprefix(prefix + "/")
    if (
        lease.source_grounding_policy_version != SAP_GROUNDING_POLICY
        or claim.reference_namespace != SAP_REFERENCE_NAMESPACE
        or claim.relationship != SAP_RELATIONSHIP
        or claim.object_kind != "other"
        or resource not in SAP_RESOURCES
        or claim.reference_value != f"{prefix}/{resource}"
        or claim.reference_value != lease.captured_primary_reference
        or lease.source_item_key is None
        or not lease.source_item_key.startswith(claim.reference_value + "/")
        or not lease.source_item_key.removeprefix(claim.reference_value + "/")
        or lease.author_locator is not None
        or lease.arrival_access_assertion
        != {
            "tenant_id": lease.tenant_id,
            "required_compartments": sorted(sap_compartments(lease.source_instance_id)),
        }
    ):
        raise ValueError("SAP primary must match the exact accepted source collection custody")
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.OTHER,
        canonical_name=f"SAP Business One {resource} ({prefix})",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace=SAP_REFERENCE_NAMESPACE,
            value=claim.reference_value,
        ),
    )


def assert_current_sap_b1_grounding_v1(cursor: Any, lease: GroundingWorkLease) -> None:
    """Hold current native installation/resource fences through the caller's transaction."""
    request = sap_b1_primary_registration_v1(lease)
    assert request.source_reference is not None
    resource = request.source_reference.value.split("/")[1]
    cursor.execute(
        """SELECT runtime.connector_installation_id
        FROM ingestion.grounding_readiness_work work
        JOIN evidence.items item USING (tenant_id,evidence_id)
        JOIN evidence.source_descriptors descriptor
          ON descriptor.tenant_id=item.tenant_id
         AND descriptor.source_instance_id=item.source_instance_id
         AND descriptor.descriptor_version=item.source_descriptor_version
        JOIN connector_runtime.ingestion_installations runtime
          ON runtime.tenant_id=work.tenant_id AND runtime.source_instance_id=work.source_instance_id
         AND runtime.connector_installation_id=work.connector_installation_id
         AND runtime.installation_generation=work.installation_generation
        WHERE work.tenant_id=%s AND work.grounding_work_id=%s AND work.evidence_id=%s
          AND work.source_instance_id=%s AND item.source_instance_id=work.source_instance_id
          AND item.source_item_key=%s AND descriptor.source_type='sap_b1'
          AND work.primary_object_claim=%s AND work.captured_primary_reference=%s
          AND work.arrival_access_assertion=%s AND item.author_locator IS NULL
          AND runtime.source_type='sap_b1' AND runtime.enabled AND NOT runtime.paused
          AND EXISTS (
            SELECT 1 FROM ingestion.normalized_delivery_receipts receipt
            WHERE receipt.tenant_id=work.tenant_id AND receipt.evidence_id=work.evidence_id
              AND receipt.grounding_work_id=work.grounding_work_id
              AND receipt.outcome='EVIDENCE_STORED_PENDING_GROUNDING'
              AND receipt.validated_authority @> jsonb_build_object(
                'tenant_id',work.tenant_id,'source_instance_id',work.source_instance_id,
                'connector_installation_id',work.connector_installation_id,
                'installation_generation',runtime.installation_generation,
                'source_type','sap_b1','authority_digest',runtime.authority_digest))
        FOR SHARE OF runtime""",
        (
            lease.tenant_id,
            lease.grounding_work_id,
            lease.evidence_id,
            lease.source_instance_id,
            lease.source_item_key,
            Jsonb(lease.primary_object_claim),
            lease.captured_primary_reference,
            Jsonb(lease.arrival_access_assertion),
        ),
    )
    runtime = cursor.fetchone()
    if runtime is None:
        raise PermissionError("SAP grounding requires current accepted installation custody")
    installation_id = (
        runtime["connector_installation_id"] if isinstance(runtime, dict) else runtime[0]
    )
    cursor.execute(
        """SELECT resource.resource_id
        FROM connector_runtime.ingestion_resources resource
        JOIN ingestion.grounding_readiness_work work
          ON work.tenant_id=resource.tenant_id AND work.source_instance_id=resource.source_instance_id
         AND work.connector_installation_id=resource.connector_installation_id
         AND work.installation_generation=resource.installation_generation
        WHERE work.tenant_id=%s AND work.grounding_work_id=%s
          AND resource.connector_installation_id=%s AND resource.enabled
          AND ((resource.resource_id=%s AND resource.lane='live')
               OR resource.resource_id=%s||':'||resource.lane)
        FOR SHARE OF resource""",
        (lease.tenant_id, lease.grounding_work_id, installation_id, resource, resource),
    )
    if cursor.fetchone() is None:
        raise PermissionError("SAP grounding collection is no longer approved")


def replan_unattempted_sap_b1_grounding_policy(
    connect: Callable[[], Connection[Any]],
    *,
    tenant_id: str,
    source_instance_id: str,
    work_ids: tuple[str, ...],
    requested_by: str,
    reason: str,
    now: datetime,
) -> tuple[str, ...]:
    """Explicit audited correction of exact untouched unconfigured work; never readiness."""
    from fyralis.app.grounding import ExactGroundingWorker

    if (
        not all(v.strip() for v in (tenant_id, source_instance_id, requested_by, reason))
        or not work_ids
        or len(set(work_ids)) != len(work_ids)
        or any(not v.strip() for v in work_ids)
        or now.utcoffset() is None
    ):
        raise ValueError("SAP replan requires exact work IDs, requester, reason and aware time")
    repaired = []
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute(
            """SELECT work.*, item.content,item.author_locator,item.source_item_key
            FROM ingestion.grounding_readiness_work work
            JOIN evidence.items item USING (tenant_id,evidence_id)
            WHERE work.tenant_id=%s AND work.source_instance_id=%s
              AND work.grounding_work_id=ANY(%s)
            ORDER BY work.grounding_work_id FOR UPDATE OF work""",
            (tenant_id, source_instance_id, list(work_ids)),
        )
        rows = cursor.fetchall()
        if len(rows) != len(work_ids):
            raise ValueError("SAP replan work missing or outside exact source")
        for row in rows:
            if row["source_grounding_policy_version"] not in {
                "sap_b1-unconfigured-v1",
                SAP_GROUNDING_POLICY,
            }:
                raise ValueError("SAP replan requires unconfigured or already corrected work")
            if row["source_grounding_policy_version"] != SAP_GROUNDING_POLICY and (
                row["current_state"] != "PENDING_GROUNDING"
                or row["attempt_number"] != 0
                or row["lease_owner"] is not None
                or row["lease_expires_at"] is not None
            ):
                raise ValueError("SAP replan requires untouched pending unconfigured work")
            lease = ExactGroundingWorker._lease(
                dict(row, source_grounding_policy_version=SAP_GROUNDING_POLICY), "sap-policy-replan"
            )
            assert_current_sap_b1_grounding_v1(cursor, lease)
            if row["source_grounding_policy_version"] == SAP_GROUNDING_POLICY:
                continue
            work_id = row["grounding_work_id"]
            cursor.execute(
                """INSERT INTO ingestion.grounding_redrives (
                tenant_id,grounding_work_id,redrive_sequence,previous_state,requested_by,reason,requested_at)
                SELECT %s,%s,COALESCE(MAX(redrive_sequence),0)+1,'PENDING_GROUNDING',%s,%s,%s
                FROM ingestion.grounding_redrives WHERE tenant_id=%s AND grounding_work_id=%s""",
                (
                    tenant_id,
                    work_id,
                    requested_by,
                    f"policy replan sap_b1-unconfigured-v1 -> {SAP_GROUNDING_POLICY}: {reason}",
                    now,
                    tenant_id,
                    work_id,
                ),
            )
            cursor.execute(
                """UPDATE ingestion.grounding_readiness_work
                SET source_grounding_policy_version=%s,updated_at=%s
                WHERE tenant_id=%s AND grounding_work_id=%s""",
                (SAP_GROUNDING_POLICY, now, tenant_id, work_id),
            )
            repaired.append(work_id)
    return tuple(repaired)
