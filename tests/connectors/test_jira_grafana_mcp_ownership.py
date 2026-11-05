from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
)
from fyralis.connectors.grafana.mcp_adoption import grafana_mcp_ownership_manifest_v1
from fyralis.connectors.jira.mcp_adoption import jira_mcp_ownership_manifest_v1


def test_jira_and_grafana_provider_free_proof_never_activates_mcp() -> None:
    manifests = (
        jira_mcp_ownership_manifest_v1(
            profile_digest="a" * 64,
            proof_digest="b" * 64,
            proof_reference="proof://jira/provider-free",
        ),
        grafana_mcp_ownership_manifest_v1(
            profile_digest="c" * 64,
            proof_digest="d" * 64,
            proof_reference="proof://grafana/provider-free",
        ),
    )

    for manifest in manifests:
        assert tuple(row.capability for row in manifest.capabilities) == tuple(
            AcquisitionCapabilityV1
        )
        assert manifest.resolve(AcquisitionCapabilityV1.CANONICAL_WRITER).active_owner is (
            AcquisitionOwnerV1.SHARED_PIPELINE
        )
        assert all(row.active_owner is not AcquisitionOwnerV1.MCP for row in manifest.capabilities)

    assert jira_mcp_ownership_manifest_v1(
        profile_digest="a" * 64,
        proof_digest="b" * 64,
        proof_reference="proof://jira/provider-free",
    ).resolve(AcquisitionCapabilityV1.HISTORICAL_BACKFILL).shadow_owner is (AcquisitionOwnerV1.MCP)
    assert grafana_mcp_ownership_manifest_v1(
        profile_digest="c" * 64,
        proof_digest="d" * 64,
        proof_reference="proof://grafana/provider-free",
    ).resolve(AcquisitionCapabilityV1.HISTORICAL_BACKFILL).shadow_owner is (
        AcquisitionOwnerV1.MCP
    )
