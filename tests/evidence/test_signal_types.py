from __future__ import annotations

import pytest

from fyralis.evidence.signal_types import (
    SignalTypeCatalogError,
    SignalTypeEpistemicCeiling,
    native_signal_type_key,
    signal_type_catalog,
    signal_type_definitions,
    signal_type_description,
    signal_type_epistemic_ceiling,
)
from fyralis_evaluation.native_sources import native_source_profiles


def test_catalog_exactly_covers_every_current_native_content_projection() -> None:
    catalog = signal_type_catalog()
    profile_keys = {
        native_signal_type_key(item.source_key, item.object_type, item.content_path)
        for item in native_source_profiles()
    }

    assert catalog.version == "signal-types-v7"
    assert len(catalog.digest) == 64
    assert len(profile_keys) == 48
    assert {item.signal_type for item in catalog.definitions} == profile_keys | {
        f"rook_fixture.{source}.content" for source in ("slack", "standup", "jira", "notion")
    } | {
        "slack.conversations.message.text",
        "notion.page.blocks",
        "jira.issue.snapshot",
        "jira.comment.body",
    }
    ceilings = {item.signal_type: item.epistemic_ceiling for item in catalog.definitions}
    assert (
        ceilings["meeting_transcript.recording.transcript.summary"]
        == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    )
    assert ceilings["monitoring.event.text"] == SignalTypeEpistemicCeiling.GOVERNING_FACT


def test_batch_definitions_are_unique_ordered_and_exact() -> None:
    selected = signal_type_definitions(
        (
            "team_chat.events_api.message.event.text",
            "issue_tracker.issue.fields.description",
            "team_chat.events_api.message.event.text",
        )
    )

    assert tuple(item.signal_type for item in selected) == (
        "issue_tracker.issue.fields.description",
        "team_chat.events_api.message.event.text",
    )
    assert all(item.description == signal_type_description(item.signal_type) for item in selected)


def test_unknown_signal_type_fails_closed() -> None:
    with pytest.raises(SignalTypeCatalogError, match="unknown signal type"):
        signal_type_description("jira.comment_created")
    with pytest.raises(SignalTypeCatalogError, match="unknown signal type"):
        signal_type_epistemic_ceiling("jira.comment_created")


def test_document_reports_have_no_surviving_act_only_origination_policy() -> None:
    """Policy consistency only: this does not prove a model retains a document claim."""
    key = "document_drive.docs.document_with_drive_metadata.document.body.content"
    description = signal_type_description(key)
    assert "Material reports may establish qualified State answers" in description
    assert "describing or proposing an act does not establish that the act occurred" in description
    assert signal_type_epistemic_ceiling(key) == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    assert all(
        "Origination requires" not in item.description for item in signal_type_catalog().definitions
    )
