from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.jira import normalize_jira_resource_page_v1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    RawCaptureCommandV2,
    RawCaptureMessageV2,
    RawDeliveryV1,
    capture_raw_page_v2,
    deserialize_raw_capture_message_v2,
)
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_jira_normalization_delivery import _authority

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests/connectors/fixtures/jira/trial_v2"
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
VERSIONS = ProducerVersionsV1(
    connector_version="jira-governed-v1",
    parser_version="jira-adf-v1",
    normalizer_version="jira-resource-normalizer-v1",
)


@dataclass
class Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _delivery(
    fixture: str, *, resource_kind: str, resource_id: str
) -> tuple[RawCaptureMessageV2, bytes, RawDeliveryV1]:
    raw = (FIXTURES / fixture).read_bytes().rstrip(b"\n")
    return _raw_delivery(raw, seed=fixture, resource_kind=resource_kind, resource_id=resource_id)


def _raw_delivery(
    raw: bytes, *, seed: str, resource_kind: str, resource_id: str
) -> tuple[RawCaptureMessageV2, bytes, RawDeliveryV1]:
    page = Page(7, raw, hashlib.sha256(raw).hexdigest())
    command = RawCaptureCommandV2(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id=hashlib.md5(seed.encode(), usedforsecurity=False).hexdigest(),
        ingress_kind="jira_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.jira",
    )
    broker = InMemoryRawBroker()
    capture_raw_page_v2(command, page, objects=InMemoryRawObjectStore(), broker=broker)
    message = deserialize_raw_capture_message_v2(broker.messages[0])
    delivery = RawDeliveryV1(
        stream_name=command.stream_name, partition=0, offset=4, message=broker.messages[0]
    )
    return message, raw, delivery


def test_rich_issue_and_comment_pages_become_project_grounded_envelopes() -> None:
    issue_message, issue_raw, issue_delivery = _delivery(
        "issues_page_1.json", resource_kind="jira_project_issues", resource_id="project/10001"
    )
    comment_message, comment_raw, comment_delivery = _delivery(
        "comments_20001_page_1.json",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )

    issue_outputs = normalize_jira_resource_page_v1(
        issue_message,
        issue_raw,
        issue_delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )
    comment_outputs = normalize_jira_resource_page_v1(
        comment_message,
        comment_raw,
        comment_delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )

    assert len(issue_outputs) == 1
    assert issue_outputs[0].stream_name == "fyralis.v1.normalized.jira"
    assert comment_outputs[0].stream_name == "fyralis.v1.normalized.jira"
    assert comment_outputs[1].stream_name == "fyralis.v1.control.jira"
    assert [item.kind for item in comment_outputs] == [
        NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        NormalizationOutputKindV1.CONTROL,
    ]
    issue = deserialize_normalized_envelope(issue_outputs[0].payload)
    comment = deserialize_normalized_envelope(comment_outputs[0].payload)
    assert isinstance(issue.root, EvidenceSnapshotEnvelopeV1)
    assert isinstance(comment.root, EvidenceSnapshotEnvelopeV1)
    assert issue.root.payload.source_item_key == "20001"
    assert comment.root.payload.source_item_key == "comment:30001"
    assert issue.root.payload.primary_object_claim.reference_value == "10001"
    assert comment.root.payload.primary_object_claim.reference_value == "10001"
    assert comment.root.payload.author_locator == "jira:user:account-commenter"
    assert "Rollback rehearsal passed" in comment.root.payload.content


def test_comment_resource_context_is_required_and_fail_closed() -> None:
    message, raw, delivery = _delivery(
        "comments_20001_page_1.json",
        resource_kind="jira_issue_comments",
        resource_id="project/99999/issue/20001",
    )

    with pytest.raises(ValueError, match="authority"):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )


def test_valid_empty_poll_page_is_a_control_not_a_dlq() -> None:
    message, raw, delivery = _raw_delivery(
        b'{"isLast":true,"issues":[],"nextPageToken":null}',
        seed="empty-issues",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )

    outputs = normalize_jira_resource_page_v1(
        message,
        raw,
        delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )

    assert len(outputs) == 1
    assert outputs[0].kind is NormalizationOutputKindV1.CONTROL
    assert b'"reason":"empty_page"' in outputs[0].payload
    assert outputs[0].stream_name == "fyralis.v1.control.jira"


def test_live_jira_response_metadata_does_not_change_semantic_normalization() -> None:
    issue_page = json.loads((FIXTURES / "issues_page_1.json").read_bytes())
    issue = issue_page["issues"][0]
    issue.update(expand="fields", self="https://example.invalid/issue/20001")
    issue["fields"]["project"].update(
        avatarUrls={},
        projectTypeKey="software",
        self="https://example.invalid/project/10001",
        simplified=False,
    )
    comment_page = json.loads((FIXTURES / "comments_20001_page_1.json").read_bytes())
    comment = comment_page["comments"][0]
    comment.pop("visibility")
    comment.update(
        jsdPublic=True,
        self="https://example.invalid/comment/30001",
        updateAuthor=comment["author"],
    )
    comment["author"].update(
        accountType="atlassian",
        active=True,
        avatarUrls={},
        emailAddress="redacted@example.invalid",
        self="https://example.invalid/user/account-commenter",
        timeZone="UTC",
    )
    issue_raw = json.dumps(issue_page, separators=(",", ":")).encode()
    comment_raw = json.dumps(comment_page, separators=(",", ":")).encode()
    issue_message, issue_raw, issue_delivery = _raw_delivery(
        issue_raw,
        seed="live-issue-shape",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )
    comment_message, comment_raw, comment_delivery = _raw_delivery(
        comment_raw,
        seed="live-comment-shape",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )

    issue_outputs = normalize_jira_resource_page_v1(
        issue_message,
        issue_raw,
        issue_delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )
    comment_outputs = normalize_jira_resource_page_v1(
        comment_message,
        comment_raw,
        comment_delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )

    assert issue_outputs[0].kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    assert comment_outputs[0].kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE


def test_unknown_live_jira_metadata_remains_rejected() -> None:
    page = json.loads((FIXTURES / "issues_page_1.json").read_bytes())
    page["issues"][0]["unreviewed"] = True
    raw = json.dumps(page, separators=(",", ":")).encode()
    message, raw, delivery = _raw_delivery(
        raw,
        seed="unknown-live-issue-shape",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )

    with pytest.raises(ValueError, match="malformed Jira issue"):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )
