from __future__ import annotations

import json

import pytest

from fyralis.connectors.google_calendar import (
    GoogleCalendarEventDocumentV1,
    adapt_google_calendar_event_v1,
    normalize_google_calendar_event_page_v1,
)
from fyralis.evidence import EntitlementCapability
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from tests.connectors.test_google_calendar_normalization import _bundle, _configuration


def _adapted(event_id: str = "event-series-1") -> GoogleCalendarEventDocumentV1:
    configuration = _configuration()
    dossier = normalize_google_calendar_event_page_v1(_bundle(), configuration)
    return adapt_google_calendar_event_v1(
        dossier,
        event_id,
        configuration,
        revision_order=1,
    )


def test_event_copy_becomes_internal_only_coordination_document() -> None:
    adapted = _adapted()
    occurrence = adapted.occurrence

    assert occurrence.document_key.startswith("google-calendar:event-copy:v1:")
    assert occurrence.revision_key == (
        f"google-calendar-event-v1:{adapted.semantic_revision_sha256}"
    )
    assert occurrence.raw_content_digest == adapted.semantic_revision_sha256
    assert occurrence.title == "Atlas weekly review"
    assert occurrence.mime_type == "application/vnd.google-calendar.event"
    assert occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert occurrence.entitlement.tenant_visible is False
    assert occurrence.entitlement.allowed_principal_ids == (adapted.grounding_principal_id,)
    assert adapted.primary_object_claim == SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_google_calendar_event_copy",
        object_kind="other",
        reference_namespace="google_calendar.event_copy.identity.v1",
        reference_value=(
            '[7,"operator@example.invalid","team-calendar@example.invalid","event-series-1"]'
        ),
    )
    assert adapted.series_reference_namespace == "google_calendar.series.identity.v1"
    assert adapted.series_reference_value == (
        '[7,"operator@example.invalid","team-calendar@example.invalid","event-series-1"]'
    )
    assert adapted.duplicate_fusion_key is not None
    assert adapted.duplicate_fusion_key.startswith("google-calendar-fusion-v1:")
    assert "https://meet.example" not in occurrence.model_dump_json()
    attributes = dict(occurrence.attributes)
    assert attributes["source_primary_reference_value"] == (
        adapted.primary_object_claim.reference_value
    )


def test_exception_is_its_own_copy_and_points_to_the_master_series() -> None:
    adapted = _adapted("event-exception-1")

    assert adapted.primary_object_claim.reference_value.endswith('"event-exception-1"]')
    assert adapted.series_reference_value is not None
    assert adapted.series_reference_value.endswith('"event-series-1"]')
    assert any("cancelled_exception" in block.text for block in adapted.occurrence.blocks)


def test_people_and_drive_ids_remain_guarded_references_not_object_claims() -> None:
    adapted = _adapted()

    assert [(item.reference_value, item.roles) for item in adapted.actor_references] == [
        ("guest@example.invalid", ("attendee",)),
        ("operator@example.invalid", ("attendee", "creator", "organizer")),
    ]
    assert [item.file_id for item in adapted.attachment_references] == ["drive-file-synthetic"]
    assert all(
        item.reference_namespace == "google_calendar.actor.email"
        for item in adapted.actor_references
    )
    assert all(
        item.reference_namespace == "google_calendar.attachment.drive_file_id"
        for item in adapted.attachment_references
    )


def test_document_contract_rejects_coordinated_event_identity_substitution() -> None:
    adapted = _adapted()
    substituted = '[7,"operator@example.invalid","team-calendar@example.invalid","other"]'
    claim = adapted.primary_object_claim.model_copy(update={"reference_value": substituted})
    attributes = dict(adapted.occurrence.attributes)
    attributes["source_primary_reference_value"] = substituted
    tampered = adapted.model_copy(
        update={
            "primary_object_claim": claim,
            "occurrence": adapted.occurrence.model_copy(
                update={"attributes": tuple(sorted(attributes.items()))}
            ),
        }
    )

    with pytest.raises(ValueError, match="exact source claims"):
        GoogleCalendarEventDocumentV1.model_validate(
            tampered.model_dump(mode="python"), strict=True
        )


def test_adapter_rejects_authority_or_event_substitution() -> None:
    configuration = _configuration()
    dossier = normalize_google_calendar_event_page_v1(_bundle(), configuration)

    with pytest.raises(ValueError, match="authority"):
        adapt_google_calendar_event_v1(
            dossier,
            "event-series-1",
            _configuration(installation_generation=8),
            revision_order=1,
        )
    with pytest.raises(ValueError, match="event"):
        adapt_google_calendar_event_v1(
            dossier,
            "missing-event",
            configuration,
            revision_order=1,
        )


def test_source_identity_is_canonical_json_not_ambiguous_concatenation() -> None:
    adapted = _adapted()
    value = json.loads(adapted.primary_object_claim.reference_value)

    assert value == [
        7,
        "operator@example.invalid",
        "team-calendar@example.invalid",
        "event-series-1",
    ]


@pytest.mark.parametrize("fault", [None, "contract", "order", "key", "naive"])
def test_managed_observation_namespace_is_strict_and_legacy_order_preserved(fault):
    from fyralis.connectors.google_calendar_documents import (
        GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE,
        adapt_google_calendar_event_observation_v2,
    )

    configuration = _configuration()
    dossier = normalize_google_calendar_event_page_v1(_bundle(), configuration)
    observed = adapt_google_calendar_event_observation_v2(dossier, "event-series-1", configuration)
    legacy = adapt_google_calendar_event_v1(
        dossier, "event-series-1", configuration, revision_order=9
    )
    assert legacy.occurrence.revision_order == 9
    assert legacy.occurrence.revision_key.startswith("google-calendar-event-v1:")
    assert observed.occurrence.document_key == legacy.occurrence.document_key
    assert observed.semantic_revision_sha256 == legacy.semantic_revision_sha256
    assert observed.occurrence.revision_key.startswith("google-calendar-observation-v2:")
    if fault is None:
        assert (
            GoogleCalendarEventDocumentV1.model_validate_json(observed.model_dump_json())
            == observed
        )
        return
    occurrence = observed.occurrence
    if fault == "contract":
        attributes = dict(occurrence.attributes)
        attributes[GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE] = "unknown-version"
        occurrence = occurrence.model_copy(update={"attributes": tuple(sorted(attributes.items()))})
    elif fault == "order":
        occurrence = occurrence.model_copy(update={"revision_order": 9})
    elif fault == "key":
        occurrence = occurrence.model_copy(update={"revision_key": legacy.occurrence.revision_key})
    else:
        occurrence = occurrence.model_copy(
            update={"source_updated_at": occurrence.source_updated_at.replace(tzinfo=None)}
        )
    with pytest.raises(ValueError):
        GoogleCalendarEventDocumentV1.model_validate(
            observed.model_copy(update={"occurrence": occurrence}).model_dump(mode="python"),
            strict=True,
        )
