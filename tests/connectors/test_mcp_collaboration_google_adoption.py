from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    NativePathStatusV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.gmail.mcp_adoption import gmail_mcp_ownership_v1
from fyralis.connectors.google_calendar.mcp_adoption import google_calendar_mcp_ownership_v1
from fyralis.connectors.google_drive.mcp_adoption import google_drive_mcp_ownership_v1
from fyralis.connectors.notion.mcp_adoption import notion_mcp_ownership_v1
from fyralis.connectors.slack.mcp_adoption import slack_mcp_ownership_v1

PROFILE = "a" * 64
PROOF_PATH = (
    Path(__file__).parents[1]
    / "fixtures"
    / "mcp"
    / "adoption"
    / "collaboration-google-provider-free-v1.json"
)
PROOF_REFERENCE = PROOF_PATH.relative_to(Path(__file__).parents[2]).as_posix()
PROOF = sha256(PROOF_PATH.read_bytes()).hexdigest()


def _proof() -> dict[str, str]:
    return {"proof_digest": PROOF, "proof_reference": PROOF_REFERENCE}


def _manifests() -> tuple[SourceCapabilityOwnershipV1, ...]:
    return (
        gmail_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        google_calendar_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        google_drive_mcp_ownership_v1(
            people_profile_digest="1" * 64,
            drive_profile_digest="2" * 64,
            docs_profile_digest="3" * 64,
            sheets_profile_digest="4" * 64,
            **_proof(),
        ),
        notion_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        slack_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
    )


def test_committed_proof_bytes_bind_exact_source_capability_and_profile_conclusions() -> None:
    payload = json.loads(PROOF_PATH.read_bytes())
    manifests = _manifests()
    sources: list[dict[str, object]] = []
    for manifest in manifests:
        shadowed = tuple(row for row in manifest.capabilities if row.shadow_owner is not None)
        selected = shadowed[0].qualifications[0]
        assert all(row.qualifications[0].profiles == selected.profiles for row in shadowed)
        sources.append(
            {
                "source": manifest.source,
                "profiles": {
                    profile.service: profile.profile_digest for profile in selected.profiles
                },
                "shadow_capabilities": [row.capability.value for row in shadowed],
            }
        )
    excluded_for_every_source = [
        capability.value
        for capability in AcquisitionCapabilityV1
        if capability is not AcquisitionCapabilityV1.CANONICAL_WRITER
        and all(manifest.resolve(capability).shadow_owner is None for manifest in manifests)
    ]
    assert payload == {
        "schema_version": "collaboration-google-provider-free-qualification-v1",
        "qualification_level": "provider_free",
        "parity_proven": False,
        "sources": sources,
        "excluded_for_every_source": excluded_for_every_source,
        "canonical_writer": "shared_pipeline",
        "active_acquisition_owner": "native",
    }


def _assert_shadow_manifest(
    manifest: SourceCapabilityOwnershipV1,
    *,
    source: str,
    shadowed: set[AcquisitionCapabilityV1],
) -> None:
    assert manifest.source == source
    for capability in AcquisitionCapabilityV1:
        row = manifest.resolve(capability)
        if capability is AcquisitionCapabilityV1.CANONICAL_WRITER:
            assert row.active_owner is AcquisitionOwnerV1.SHARED_PIPELINE
            assert row.native_path_status is NativePathStatusV1.NOT_APPLICABLE
            continue
        assert row.active_owner is AcquisitionOwnerV1.NATIVE
        assert row.native_path_status is NativePathStatusV1.PRESERVED
        if capability in shadowed:
            assert row.shadow_owner is AcquisitionOwnerV1.MCP
            selected = next(
                item
                for item in row.qualifications
                if item.qualification_id == row.selected_mcp_qualification_id
            )
            assert selected.level is QualificationLevelV1.PROVIDER_FREE
            assert selected.parity_proven is False
            assert selected.proof_reference == f"{PROOF_REFERENCE}#{capability.value}"
            assert selected.proof_digest == PROOF
        else:
            assert row.shadow_owner is None
            assert row.qualifications == ()


def test_source_ownership_manifests_keep_native_active_and_mcp_provider_free_shadowed() -> None:
    _assert_shadow_manifest(
        slack_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        source="slack",
        shadowed={
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
            AcquisitionCapabilityV1.ITEM_HYDRATION,
            AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        },
    )
    slack = slack_mcp_ownership_v1(profile_digest=PROFILE, **_proof())
    assert slack.resolve(AcquisitionCapabilityV1.INCREMENTAL_SCAN).shadow_owner is None
    _assert_shadow_manifest(
        notion_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        source="notion",
        shadowed={
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
            AcquisitionCapabilityV1.ITEM_HYDRATION,
            AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        },
    )
    _assert_shadow_manifest(
        gmail_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        source="gmail",
        shadowed={
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
            AcquisitionCapabilityV1.ITEM_HYDRATION,
            AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        },
    )
    _assert_shadow_manifest(
        google_calendar_mcp_ownership_v1(profile_digest=PROFILE, **_proof()),
        source="google_calendar",
        shadowed={
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
            AcquisitionCapabilityV1.ITEM_HYDRATION,
            AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        },
    )

    drive = google_drive_mcp_ownership_v1(
        people_profile_digest="1" * 64,
        drive_profile_digest="2" * 64,
        docs_profile_digest="3" * 64,
        sheets_profile_digest="4" * 64,
        **_proof(),
    )
    _assert_shadow_manifest(
        drive,
        source="google_drive",
        shadowed={
            AcquisitionCapabilityV1.CONNECTION,
            AcquisitionCapabilityV1.ITEM_HYDRATION,
            AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        },
    )
    assert drive.resolve(AcquisitionCapabilityV1.INCREMENTAL_SCAN).shadow_owner is None


def test_provider_free_manifests_never_select_mcp_as_active_owner() -> None:
    assert all(
        row.active_owner is not AcquisitionOwnerV1.MCP
        for manifest in _manifests()
        for row in manifest.capabilities
    )
