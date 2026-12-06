from __future__ import annotations

import pytest

from fyralis.evidence.signal_types import (
    SignalTypeCatalogError,
    SignalTypeEpistemicCeiling,
    native_signal_type_key,
    resolve_native_signal_type,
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
    github_connector_keys = {
        "github.issue.authored_content",
        "github.issue.provider_lifecycle",
        "github.issue_comment.authored_content",
        "github.pull_request.authored_content",
        "github.pull_request.provider_lifecycle",
        "github.pull_request_review.authored_content",
        "github.pull_request_review.provider_disposition",
        "github.pull_request_review_comment.authored_content",
    }

    assert catalog.version == "signal-types-v18"
    assert len(catalog.digest) == 64
    assert len(profile_keys) == 48
    assert {
        item.signal_type for item in catalog.definitions
    } == profile_keys | github_connector_keys | {
        f"rook_fixture.{source}.content" for source in ("slack", "standup", "jira", "notion")
    } | {
        "media.derived_source.reading",
        "human_inquiry_answer.event.content",
        "staff_workflow_record.document.reconciliation",
        "staff_role_directory.document.responsibilities",
        "workspace.artifact.custody",
        "workspace.directory.entry",
        "slack.conversations.message.text",
        "slack.message.authored_content",
        "gmail.message.document",
        "fireflies.analysis.content",
        "google_calendar.event.snapshot",
        "google_drive.file.content",
        "notion.page.blocks",
        "jira.issue.snapshot",
        "jira.comment.body",
        "fireflies.transcript.sentences",
        "web.public.document",
        "local_repository.record.content",
        "local_session.transcript.content",
        "human_goal_declaration.event.content",
        "human_goal_clarification.event.content",
        "human_feedback.event.content",
        "human_demonstration.event.content",
        "human_capability_clarification.event.content",
        "human_capability_operation.event.content",
        "human_goal_outcome.event.content",
        "human_goal_decision.event.content",
    }
    ceilings = {item.signal_type: item.epistemic_ceiling for item in catalog.definitions}
    assert (
        ceilings["meeting_transcript.recording.transcript.summary"]
        == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    )
    assert ceilings["monitoring.event.text"] == SignalTypeEpistemicCeiling.GOVERNING_FACT
    assert ceilings["github.issue.authored_content"] == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    assert ceilings["github.issue.provider_lifecycle"] == SignalTypeEpistemicCeiling.GOVERNING_FACT
    assert (
        ceilings["github.pull_request_review.provider_disposition"]
        == SignalTypeEpistemicCeiling.GOVERNING_FACT
    )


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


@pytest.mark.parametrize(
    "key",
    ["local_repository.record.content", "local_session.transcript.content"],
)
def test_local_records_have_explicit_attributed_report_ceiling(key: str) -> None:
    assert signal_type_epistemic_ceiling(key) == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    selected = signal_type_definitions((key,))
    assert len(selected) == 1 and selected[0].signal_type == key
    if key == "local_repository.record.content":
        assert "does not establish production deployment" in selected[0].description
        assert "original output" in selected[0].description
    else:
        assert "agent-transcribed" in selected[0].description
        assert "proof of an external identity" in selected[0].description
        assert "not a verbatim user declaration" in selected[0].description


@pytest.mark.parametrize(
    "source,key",
    [
        ("fyralis:human-goal-declarations:v1", "human_goal_declaration.event.content"),
        ("fyralis:human-goal-clarifications:v1", "human_goal_clarification.event.content"),
        (
            "fyralis:human-capability-clarifications:v1",
            "human_capability_clarification.event.content",
        ),
        ("fyralis:human-capability-operations:v1", "human_capability_operation.event.content"),
    ],
)
def test_builtin_human_v1_sources_project_without_mutating_payload(source, key):
    from fyralis.foundation import SourceInstanceId

    attributes = (("authenticated_principal_id", "operator"),)
    assert resolve_native_signal_type(SourceInstanceId(source), attributes) == key
    assert attributes == (("authenticated_principal_id", "operator"),)
    assert signal_type_epistemic_ceiling(key) == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    assert resolve_native_signal_type(SourceInstanceId(source + "-unknown"), attributes) is None
    assert resolve_native_signal_type(SourceInstanceId(source.replace(":v1", ":v2")), ()) is None
    explicit = (("native_signal_type", "local_repository.record.content"),)
    assert resolve_native_signal_type(SourceInstanceId("other"), explicit) == explicit[0][1]
    unknown = (("native_signal_type", "unknown.projection"),)
    assert resolve_native_signal_type(SourceInstanceId(source), unknown) == "unknown.projection"
    with pytest.raises(SignalTypeCatalogError):
        signal_type_definitions(("unknown.projection",))
    with pytest.raises(ValueError, match="duplicate native signal types"):
        resolve_native_signal_type(SourceInstanceId(source), (*explicit, *explicit))


@pytest.mark.parametrize(
    "source,key,expected",
    [
        ("gmail", "gmail:message:v1:" + "a" * 64, "gmail.message.document"),
        ("fireflies", "fireflies:meeting:meeting-1", "fireflies.transcript.sentences"),
        ("fireflies", "fireflies:analysis:meeting-1", "fireflies.analysis.content"),
        (
            "google_calendar",
            "google-calendar:event-copy:v1:" + "b" * 64,
            "google_calendar.event.snapshot",
        ),
        ("google_drive", "google-drive:file:file-1", "google_drive.file.content"),
        ("notion", "notion:page:page-1", "notion.page.blocks"),
    ],
)
def test_authorized_document_format_projects_conservative_meaning_without_payload_change(
    source, key, expected
):
    attributes = (("document_key", key), ("content_digest", "c" * 64))
    original = tuple(attributes)
    assert (
        resolve_native_signal_type(
            "arbitrary-instance", attributes, source_type=source, document_key=key
        )
        == expected
    )
    assert signal_type_epistemic_ceiling(expected) == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    assert attributes == original
    assert resolve_native_signal_type("gmail:invented", attributes) is None
    assert (
        resolve_native_signal_type(
            "arbitrary-instance", attributes, source_type="unregistered", document_key=key
        )
        is None
    )
    assert (
        resolve_native_signal_type(
            "arbitrary-instance", attributes, source_type=source, document_key="unregistered-format"
        )
        is None
    )


def test_workspace_custody_projects_only_from_the_registered_native_source():
    source = "fyralis:workspace:" + "e" * 32
    key = "workspace.artifact.custody"
    assert resolve_native_signal_type(source, (), source_type="local_artifact") == key
    assert resolve_native_signal_type(source, (), source_type="synthetic") is None
    assert resolve_native_signal_type(source + ":foreign", (), source_type="local_artifact") is None
    assert signal_type_epistemic_ceiling(key) == SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
