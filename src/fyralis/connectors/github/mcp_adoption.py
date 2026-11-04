from __future__ import annotations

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

_MCP_SHADOW_CAPABILITIES = frozenset(
    {
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
        AcquisitionCapabilityV1.RECONCILIATION,
        AcquisitionCapabilityV1.FRESH_RETRIEVAL,
    }
)


def github_mcp_source_ownership_v1(
    *, profile_digest: Sha256Hex, proof_digest: Sha256Hex
) -> SourceCapabilityOwnershipV1:
    """Declare provider-free GitHub MCP shadows without granting scheduler authority."""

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
        if capability in _MCP_SHADOW_CAPABILITIES:
            qualification = CapabilityQualificationV1(
                qualification_id=f"github-provider-free-{capability.value}-v1",
                source="github",
                capability=capability,
                level=QualificationLevelV1.PROVIDER_FREE,
                profiles=(
                    CapabilityProfileBindingV1(service="github", profile_digest=profile_digest),
                ),
                parity_proven=False,
                proof_reference=(
                    "tests/connectors/fixtures/github/mcp_v2_0_2/acceptance-manifest.json"
                ),
                proof_digest=proof_digest,
            )
        capabilities.append(
            CapabilityOwnershipV1(
                capability=capability,
                active_owner=AcquisitionOwnerV1.NATIVE,
                shadow_owner=(AcquisitionOwnerV1.MCP if qualification is not None else None),
                qualifications=(() if qualification is None else (qualification,)),
                selected_mcp_qualification_id=(
                    None if qualification is None else qualification.qualification_id
                ),
                native_path_status=NativePathStatusV1.PRESERVED,
            )
        )
    return SourceCapabilityOwnershipV1(source="github", capabilities=tuple(capabilities))


__all__ = ["github_mcp_source_ownership_v1"]
