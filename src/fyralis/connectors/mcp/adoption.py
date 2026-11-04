from __future__ import annotations

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    CapabilityOwnershipV1,
    CapabilityProfileBindingV1,
    CapabilityQualificationV1,
    NativePathStatusV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)


def provider_free_shadow_ownership_v1(
    *,
    source: str,
    shadow_capabilities: frozenset[AcquisitionCapabilityV1],
    profiles: tuple[CapabilityProfileBindingV1, ...],
    proof_reference: str,
    proof_digest: str,
) -> SourceCapabilityOwnershipV1:
    """Record proved MCP surfaces without transferring native ownership."""

    rows: list[CapabilityOwnershipV1] = []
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

        qualification: CapabilityQualificationV1 | None = None
        if capability in shadow_capabilities:
            qualification = CapabilityQualificationV1(
                qualification_id=f"{source}-{capability.value}-provider-free-v1",
                source=source,
                capability=capability,
                level=QualificationLevelV1.PROVIDER_FREE,
                profiles=profiles,
                parity_proven=False,
                proof_reference=f"{proof_reference}#{capability.value}",
                proof_digest=proof_digest,
            )
        rows.append(
            CapabilityOwnershipV1(
                capability=capability,
                active_owner=AcquisitionOwnerV1.NATIVE,
                shadow_owner=(AcquisitionOwnerV1.MCP if qualification is not None else None),
                qualifications=((qualification,) if qualification is not None else ()),
                selected_mcp_qualification_id=(
                    qualification.qualification_id if qualification is not None else None
                ),
                native_path_status=NativePathStatusV1.PRESERVED,
            )
        )
    return SourceCapabilityOwnershipV1(source=source, capabilities=tuple(rows))
