from __future__ import annotations

import hashlib
from pathlib import Path

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    NativePathStatusV1,
    QualificationLevelV1,
)
from fyralis.connectors.github import GitHubMcpAcquisitionConfigV1
from fyralis.connectors.github.mcp_adoption import github_mcp_source_ownership_v1
from tests.connectors.test_github_mcp_ingestion import _configuration

PROOF = Path(__file__).parent / "fixtures" / "github" / "mcp_v2_0_2" / "acceptance-manifest.json"


def _qualified_configuration() -> GitHubMcpAcquisitionConfigV1:
    values = _configuration().model_dump(mode="python")
    values["mcp_authority"]["expected_tool_profile_digest"] = "b" * 64
    return GitHubMcpAcquisitionConfigV1.model_validate(values)


def test_github_ownership_is_complete_shadow_only_and_preserves_native_lifecycle() -> None:
    configuration = _qualified_configuration()
    proof_digest = hashlib.sha256(PROOF.read_bytes()).hexdigest()
    manifest = github_mcp_source_ownership_v1(
        profile_digest=configuration.mcp_authority.expected_tool_profile_digest or "",
        proof_digest=proof_digest,
    )

    assert tuple(row.capability for row in manifest.capabilities) == tuple(AcquisitionCapabilityV1)
    assert {
        row.capability
        for row in manifest.capabilities
        if row.shadow_owner is AcquisitionOwnerV1.MCP
    } == {
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
        AcquisitionCapabilityV1.RECONCILIATION,
        AcquisitionCapabilityV1.FRESH_RETRIEVAL,
    }
    for row in manifest.capabilities:
        if row.capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            assert row.active_owner is AcquisitionOwnerV1.SHARED_PIPELINE
            continue
        if row.capability is AcquisitionCapabilityV1.ATTACHMENTS:
            assert row.active_owner is AcquisitionOwnerV1.UNSUPPORTED
            continue
        assert row.active_owner is AcquisitionOwnerV1.NATIVE
        assert row.native_path_status is NativePathStatusV1.PRESERVED
        if row.shadow_owner is AcquisitionOwnerV1.MCP:
            qualification = row.qualifications[0]
            assert qualification.level is QualificationLevelV1.PROVIDER_FREE
            assert qualification.parity_proven is False
            assert qualification.proof_digest == proof_digest


def test_github_provider_free_manifest_cannot_schedule_mcp_as_active() -> None:
    configuration = _qualified_configuration()
    manifest = github_mcp_source_ownership_v1(
        profile_digest=configuration.mcp_authority.expected_tool_profile_digest or "",
        proof_digest=hashlib.sha256(PROOF.read_bytes()).hexdigest(),
    )

    for capability in (
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.INCREMENTAL_SCAN,
    ):
        assert manifest.resolve(capability).active_owner is AcquisitionOwnerV1.NATIVE
