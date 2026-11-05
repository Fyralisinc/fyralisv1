from __future__ import annotations

import hashlib

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    NativePathStatusV1,
    QualificationLevelV1,
)
from fyralis.connectors.fireflies.mcp_adoption import (
    FirefliesAcquisitionOperationV1,
    fireflies_acquisition_operation_ownership_v1,
    fireflies_mcp_source_ownership_v1,
)
from fyralis.connectors.mcp import McpSourceV1
from tests.connectors.test_fireflies_mcp_ingestion import _authority

LIVE_PROOF_DIGEST = hashlib.sha256(b"sanitized-live-fireflies-capability-receipt").hexdigest()


def test_fireflies_generic_ownership_grants_mcp_only_connection_and_preview_shadow() -> None:
    authority = _authority()
    proof_digest = LIVE_PROOF_DIGEST
    manifest = fireflies_mcp_source_ownership_v1(
        profile_digest=authority.mcp.expected_tool_profile_digest or "",
        proof_digest=proof_digest,
        proof_reference="qualification://fireflies/live-20261105",
    )

    assert tuple(row.capability for row in manifest.capabilities) == tuple(AcquisitionCapabilityV1)
    connection = manifest.resolve(AcquisitionCapabilityV1.CONNECTION)
    assert connection.active_owner is AcquisitionOwnerV1.MCP
    assert connection.native_path_status is NativePathStatusV1.PRESERVED
    assert connection.qualifications[0].level is QualificationLevelV1.LIVE
    assert connection.qualifications[0].parity_proven is False
    assert (
        connection.qualifications[0].proof_reference
        == "qualification://fireflies/live-20261105"
    )

    discovery = manifest.resolve(AcquisitionCapabilityV1.RESOURCE_DISCOVERY)
    assert discovery.active_owner is AcquisitionOwnerV1.NATIVE
    assert discovery.shadow_owner is AcquisitionOwnerV1.MCP
    assert discovery.qualifications[0].level is QualificationLevelV1.LIVE
    assert discovery.qualifications[0].parity_proven is False

    for capability in (
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        AcquisitionCapabilityV1.LIVE_WAKEUP,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
        AcquisitionCapabilityV1.RECONCILIATION,
        AcquisitionCapabilityV1.DELETION_REVOCATION,
        AcquisitionCapabilityV1.FRESH_RETRIEVAL,
    ):
        row = manifest.resolve(capability)
        assert row.active_owner is AcquisitionOwnerV1.NATIVE
        assert row.shadow_owner is None
        assert row.native_path_status is NativePathStatusV1.PRESERVED

    assert (
        manifest.resolve(AcquisitionCapabilityV1.CANONICAL_WRITER).active_owner
        is AcquisitionOwnerV1.SHARED_PIPELINE
    )
    assert (
        manifest.resolve(AcquisitionCapabilityV1.ATTACHMENTS).active_owner
        is AcquisitionOwnerV1.UNSUPPORTED
    )
    assert all(
        row.qualifications[0].proof_digest == proof_digest
        for row in (connection, discovery)
    )


def test_fireflies_source_specific_boundary_has_exactly_one_owner_per_operation() -> None:
    rows = fireflies_acquisition_operation_ownership_v1()

    assert tuple(row.operation for row in rows) == tuple(FirefliesAcquisitionOperationV1)
    assert {
        row.operation for row in rows if row.owner is AcquisitionOwnerV1.MCP
    } == {
        FirefliesAcquisitionOperationV1.CONNECTION_VERIFICATION,
        FirefliesAcquisitionOperationV1.BOUNDED_ONBOARDING_INVENTORY_PREVIEW,
    }
    assert {
        row.operation for row in rows if row.owner is AcquisitionOwnerV1.SHARED_PIPELINE
    } == {FirefliesAcquisitionOperationV1.CANONICAL_WRITER}
    assert all(
        row.owner is AcquisitionOwnerV1.NATIVE
        for row in rows
        if row.operation
        not in {
            FirefliesAcquisitionOperationV1.CONNECTION_VERIFICATION,
            FirefliesAcquisitionOperationV1.BOUNDED_ONBOARDING_INVENTORY_PREVIEW,
            FirefliesAcquisitionOperationV1.CANONICAL_WRITER,
        }
    )
    assert next(
        row
        for row in rows
        if row.operation is FirefliesAcquisitionOperationV1.CANONICAL_PROJECTION_INPUT
    ).owner is AcquisitionOwnerV1.NATIVE


def test_fireflies_manifest_cannot_schedule_mcp_continuity_or_content() -> None:
    authority = _authority()
    manifest = fireflies_mcp_source_ownership_v1(
        profile_digest=authority.mcp.expected_tool_profile_digest or "",
        proof_digest=LIVE_PROOF_DIGEST,
        proof_reference="qualification://fireflies/live-20261105",
    )

    for capability in (
        AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
        AcquisitionCapabilityV1.RECONCILIATION,
    ):
        assert manifest.resolve(capability).active_owner is AcquisitionOwnerV1.NATIVE
    assert "fireflies" not in {source.value for source in McpSourceV1}
