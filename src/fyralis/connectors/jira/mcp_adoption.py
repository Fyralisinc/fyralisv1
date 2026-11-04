from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    CapabilityProfileBindingV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.mcp.adoption import provider_free_shadow_ownership_v1


def jira_mcp_ownership_manifest_v1(
    *, profile_digest: str, proof_digest: str, proof_reference: str
) -> SourceCapabilityOwnershipV1:
    """Record the exact provider-free Jira MCP surface without activating it."""

    return provider_free_shadow_ownership_v1(
        source="jira",
        shadow_capabilities=frozenset(
            {
                AcquisitionCapabilityV1.CONNECTION,
                AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
                AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
                AcquisitionCapabilityV1.ITEM_HYDRATION,
            }
        ),
        profiles=(CapabilityProfileBindingV1(service="jira", profile_digest=profile_digest),),
        proof_reference=proof_reference,
        proof_digest=proof_digest,
    )


__all__ = ["jira_mcp_ownership_manifest_v1"]
