from __future__ import annotations

from enum import StrEnum
from typing import Literal

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    CapabilityOwnershipV1,
    CapabilityProfileBindingV1,
    CapabilityQualificationV1,
    NativePathStatusV1,
    QualificationLevelV1,
    Sha256Hex,
    SourceCapabilityOwnershipV1,
)
from fyralis.foundation import Contract


class FirefliesAcquisitionOperationV1(StrEnum):
    """Source-specific operations that keep bounded onboarding separate from acquisition."""

    CONNECTION_VERIFICATION = "connection_verification"
    BOUNDED_ONBOARDING_INVENTORY_PREVIEW = "bounded_onboarding_inventory_preview"
    SCHEDULED_DISCOVERY = "scheduled_discovery"
    HISTORICAL_BACKFILL = "historical_backfill"
    INCREMENTAL_SCAN = "incremental_scan"
    LIVE_WAKEUP = "live_wakeup"
    ITEM_HYDRATION = "item_hydration"
    TRANSCRIPT_CONTENT = "transcript_content"
    SUMMARY_CONTENT = "summary_content"
    REVISION_RECONCILIATION = "revision_reconciliation"
    ACCESS_LIFECYCLE = "access_lifecycle"
    DELETION_LIFECYCLE = "deletion_lifecycle"
    CANONICAL_PROJECTION_INPUT = "canonical_projection_input"
    CANONICAL_WRITER = "canonical_writer"


class FirefliesOperationOwnershipV1(Contract):
    operation: FirefliesAcquisitionOperationV1
    owner: Literal[
        AcquisitionOwnerV1.NATIVE,
        AcquisitionOwnerV1.MCP,
        AcquisitionOwnerV1.SHARED_PIPELINE,
    ]


def fireflies_acquisition_operation_ownership_v1(
) -> tuple[FirefliesOperationOwnershipV1, ...]:
    """Return the exact source boundary; it has no dual active owner."""

    mcp = {
        FirefliesAcquisitionOperationV1.CONNECTION_VERIFICATION,
        FirefliesAcquisitionOperationV1.BOUNDED_ONBOARDING_INVENTORY_PREVIEW,
    }
    shared = {FirefliesAcquisitionOperationV1.CANONICAL_WRITER}
    return tuple(
        FirefliesOperationOwnershipV1(
            operation=operation,
            owner=(
                AcquisitionOwnerV1.MCP
                if operation in mcp
                else (
                    AcquisitionOwnerV1.SHARED_PIPELINE
                    if operation in shared
                    else AcquisitionOwnerV1.NATIVE
                )
            ),
        )
        for operation in FirefliesAcquisitionOperationV1
    )


def fireflies_mcp_source_ownership_v1(
    *, profile_digest: Sha256Hex, proof_digest: Sha256Hex, proof_reference: str
) -> SourceCapabilityOwnershipV1:
    """Admit MCP connection/preview only; native retains continuity and content."""

    capabilities: list[CapabilityOwnershipV1] = []
    for capability in AcquisitionCapabilityV1:
        if capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            capabilities.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.SHARED_PIPELINE,
                    native_path_status=NativePathStatusV1.NOT_APPLICABLE,
                )
            )
            continue
        if capability is AcquisitionCapabilityV1.ATTACHMENTS:
            capabilities.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.UNSUPPORTED,
                    native_path_status=NativePathStatusV1.NOT_APPLICABLE,
                )
            )
            continue
        qualification = None
        if capability in {
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
        }:
            qualification = CapabilityQualificationV1(
                qualification_id=f"fireflies-live-bounded-{capability.value}-v1",
                source="fireflies",
                capability=capability,
                level=QualificationLevelV1.LIVE,
                profiles=(
                    CapabilityProfileBindingV1(service="fireflies", profile_digest=profile_digest),
                ),
                parity_proven=False,
                proof_reference=proof_reference,
                proof_digest=proof_digest,
            )
        active_owner = (
            AcquisitionOwnerV1.MCP
            if capability is AcquisitionCapabilityV1.CONNECTION
            else AcquisitionOwnerV1.NATIVE
        )
        capabilities.append(
            CapabilityOwnershipV1(
                capability=capability,
                active_owner=active_owner,
                shadow_owner=(
                    AcquisitionOwnerV1.MCP
                    if capability is AcquisitionCapabilityV1.RESOURCE_DISCOVERY
                    else None
                ),
                qualifications=(() if qualification is None else (qualification,)),
                selected_mcp_qualification_id=(
                    None if qualification is None else qualification.qualification_id
                ),
                native_path_status=NativePathStatusV1.PRESERVED,
            )
        )
    return SourceCapabilityOwnershipV1(source="fireflies", capabilities=tuple(capabilities))


__all__ = [
    "FirefliesAcquisitionOperationV1",
    "FirefliesOperationOwnershipV1",
    "fireflies_acquisition_operation_ownership_v1",
    "fireflies_mcp_source_ownership_v1",
]
