from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    CapabilityProfileBindingV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.mcp.adoption import provider_free_shadow_ownership_v1


def google_calendar_mcp_ownership_v1(
    *,
    profile_digest: str,
    proof_digest: str,
    proof_reference: str,
) -> SourceCapabilityOwnershipV1:
    return provider_free_shadow_ownership_v1(
        source="google_calendar",
        shadow_capabilities=frozenset(
            {
                AcquisitionCapabilityV1.CONNECTION,
                AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
                AcquisitionCapabilityV1.ITEM_HYDRATION,
                AcquisitionCapabilityV1.FRESH_RETRIEVAL,
            }
        ),
        profiles=(CapabilityProfileBindingV1(service="calendar", profile_digest=profile_digest),),
        proof_reference=proof_reference,
        proof_digest=proof_digest,
    )
