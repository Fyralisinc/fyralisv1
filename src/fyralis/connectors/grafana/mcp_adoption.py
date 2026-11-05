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
from fyralis.connectors.mcp.adoption import provider_free_shadow_ownership_v1


def grafana_mcp_ownership_manifest_v1(
    *, profile_digest: str, proof_digest: str, proof_reference: str
) -> SourceCapabilityOwnershipV1:
    """Record the exact provider-free Grafana MCP surface without activating it."""

    return provider_free_shadow_ownership_v1(
        source="grafana",
        shadow_capabilities=frozenset(
            {
                AcquisitionCapabilityV1.CONNECTION,
                AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
                AcquisitionCapabilityV1.ITEM_HYDRATION,
            }
        ),
        profiles=(CapabilityProfileBindingV1(service="grafana", profile_digest=profile_digest),),
        proof_reference=proof_reference,
        proof_digest=proof_digest,
    )


_LIVE_MCP_CAPABILITIES = frozenset(
    {
        AcquisitionCapabilityV1.CONNECTION,
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
    }
)


def grafana_live_mcp_ownership_manifest_v1(
    *, profile_digest: Sha256Hex, proof_digest: Sha256Hex, proof_reference: str
) -> SourceCapabilityOwnershipV1:
    """Activate only the exact Grafana surfaces proved by the live MCP qualification."""

    rows: list[CapabilityOwnershipV1] = []
    profile = CapabilityProfileBindingV1(service="grafana", profile_digest=profile_digest)
    for capability in AcquisitionCapabilityV1:
        if capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            rows.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.SHARED_PIPELINE,
                    native_path_status=NativePathStatusV1.NOT_APPLICABLE,
                )
            )
            continue
        if capability is AcquisitionCapabilityV1.ATTACHMENTS:
            rows.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.UNSUPPORTED,
                    native_path_status=NativePathStatusV1.NOT_APPLICABLE,
                )
            )
            continue
        if capability in _LIVE_MCP_CAPABILITIES:
            qualification = CapabilityQualificationV1(
                qualification_id=f"grafana-live-{capability.value}-20261105-v1",
                source="grafana",
                capability=capability,
                level=QualificationLevelV1.LIVE,
                profiles=(profile,),
                parity_proven=False,
                proof_reference=f"{proof_reference}#{capability.value}",
                proof_digest=proof_digest,
            )
            rows.append(
                CapabilityOwnershipV1(
                    capability=capability,
                    active_owner=AcquisitionOwnerV1.MCP,
                    qualifications=(qualification,),
                    selected_mcp_qualification_id=qualification.qualification_id,
                    native_path_status=NativePathStatusV1.PRESERVED,
                )
            )
            continue
        rows.append(
            CapabilityOwnershipV1(
                capability=capability,
                active_owner=AcquisitionOwnerV1.NATIVE,
                native_path_status=NativePathStatusV1.PRESERVED,
            )
        )
    return SourceCapabilityOwnershipV1(source="grafana", capabilities=tuple(rows))


__all__ = [
    "grafana_live_mcp_ownership_manifest_v1",
    "grafana_mcp_ownership_manifest_v1",
]
