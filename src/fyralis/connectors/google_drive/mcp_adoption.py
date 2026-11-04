from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    CapabilityProfileBindingV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.mcp.adoption import provider_free_shadow_ownership_v1


def google_drive_mcp_ownership_v1(
    *,
    people_profile_digest: str,
    drive_profile_digest: str,
    docs_profile_digest: str,
    sheets_profile_digest: str,
    proof_digest: str,
    proof_reference: str,
) -> SourceCapabilityOwnershipV1:
    return provider_free_shadow_ownership_v1(
        source="google_drive",
        shadow_capabilities=frozenset(
            {
                AcquisitionCapabilityV1.CONNECTION,
                AcquisitionCapabilityV1.ITEM_HYDRATION,
                AcquisitionCapabilityV1.FRESH_RETRIEVAL,
            }
        ),
        profiles=(
            CapabilityProfileBindingV1(service="docs", profile_digest=docs_profile_digest),
            CapabilityProfileBindingV1(service="drive", profile_digest=drive_profile_digest),
            CapabilityProfileBindingV1(service="people", profile_digest=people_profile_digest),
            CapabilityProfileBindingV1(service="sheets", profile_digest=sheets_profile_digest),
        ),
        proof_reference=proof_reference,
        proof_digest=proof_digest,
    )
