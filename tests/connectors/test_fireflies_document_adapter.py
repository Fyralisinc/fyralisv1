from __future__ import annotations

from fyralis.connectors import (
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    adapt_fireflies_meeting_v1,
    fireflies_authority_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EntitlementCapability
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from tests.connectors.test_fireflies_normalization import _capture, _provider


def _configuration(**changes: object) -> FirefliesInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "fireflies:synthetic",
        "connector_installation_id": "fireflies-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "api_url": "https://api.fireflies.ai",
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_API_TOKEN"
        ),
        "expected_user_id": "user-1042",
        "coverage_mode": FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    }
    values.update(changes)
    return FirefliesInstallationConfigV1.model_validate(values, strict=True)


def _adapted(*, revision_order: int = 1, predecessor: str | None = None):  # type: ignore[no-untyped-def]
    configuration = _configuration()
    dossier = normalize_fireflies_transcript_capture_v1(_capture(_provider())).model_copy(
        update={"authority_digest": fireflies_authority_digest_v1(configuration)}
    )
    return adapt_fireflies_meeting_v1(
        dossier,
        configuration,
        revision_order=revision_order,
        predecessor_revision_key=predecessor,
    )


def test_meeting_dossier_becomes_one_fail_closed_canonical_document() -> None:
    adapted = _adapted()
    occurrence = adapted.occurrence

    assert occurrence.document_key == "fireflies:meeting:meeting-synthetic-001"
    assert occurrence.revision_key.startswith("fireflies-transcript-v1:")
    assert occurrence.revision_order == 1
    assert occurrence.raw_content_digest == adapted.transcript_revision_digest
    assert occurrence.title == "Synthetic launch review"
    assert occurrence.mime_type == "application/vnd.fireflies.transcript"
    assert occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert occurrence.entitlement.tenant_visible is False
    assert occurrence.entitlement.allowed_principal_ids == (adapted.grounding_principal_id,)
    assert occurrence.blocks[0].text == "Synthetic launch review"
    assert occurrence.blocks[1].native_block_id == "fireflies-meeting-header-v1"
    assert occurrence.blocks[2].native_block_id.startswith("fireflies-section-v1-")
    assert "Provider analysis" not in "\n".join(block.text for block in occurrence.blocks)
    assert adapted.primary_object_claim == SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="meeting_is_fireflies_transcript",
        object_kind="meeting",
        reference_namespace="fireflies.transcript.id",
        reference_value="meeting-synthetic-001",
    )
    assert dict(occurrence.attributes)["fireflies_authority_digest"] == (
        fireflies_authority_digest_v1(_configuration())
    )


def test_actor_references_require_stable_user_id_or_email_and_accumulate_roles() -> None:
    adapted = _adapted()
    references = {
        (item.reference_namespace, item.reference_value): item for item in adapted.actor_references
    }

    assert references[("fireflies.user.id", "user-1042")].roles == ("provider_user",)
    assert references[("fireflies.user.email", "operator@example.invalid")].roles == (
        "attendee",
        "fireflies_user",
        "organizer",
        "participant",
        "provider_user",
        "workspace_user",
    )
    assert references[("fireflies.user.email", "guest@example.invalid")].roles == ("participant",)
    assert all(item.reference_value != "Synthetic Operator" for item in adapted.actor_references)

    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["meeting_attendees"] = [  # type: ignore[index]
        {
            "displayName": "Name-only attendee",
            "email": None,
            "location": None,
            "name": "Name-only attendee",
            "phoneNumber": None,
        }
    ]
    configuration = _configuration()
    dossier = normalize_fireflies_transcript_capture_v1(_capture(provider)).model_copy(
        update={"authority_digest": fireflies_authority_digest_v1(configuration)}
    )
    name_only = adapt_fireflies_meeting_v1(
        dossier,
        configuration,
        revision_order=1,
    )
    assert all(item.display_name != "Name-only attendee" for item in name_only.actor_references)


def test_summary_only_change_does_not_change_the_human_transcript_document() -> None:
    first = _adapted()
    provider = _provider()
    summary = provider["data"]["transcript"]["summary"]  # type: ignore[index]
    summary["overview"] = "A regenerated provider summary."  # type: ignore[index]
    configuration = _configuration()
    dossier = normalize_fireflies_transcript_capture_v1(_capture(provider)).model_copy(
        update={"authority_digest": fireflies_authority_digest_v1(configuration)}
    )
    updated = adapt_fireflies_meeting_v1(
        dossier,
        configuration,
        revision_order=1,
    )

    assert updated.occurrence == first.occurrence
    assert updated.primary_object_claim == first.primary_object_claim
    assert updated.actor_references == first.actor_references


def test_adapter_rejects_generation_or_authority_substitution() -> None:
    current = _configuration()
    dossier = normalize_fireflies_transcript_capture_v1(_capture(_provider())).model_copy(
        update={"authority_digest": fireflies_authority_digest_v1(current)}
    )
    changed = _configuration(installation_generation=4)

    try:
        adapt_fireflies_meeting_v1(dossier, changed, revision_order=1)
    except ValueError as error:
        assert "authority" in str(error)
    else:
        raise AssertionError("generation substitution was accepted")
