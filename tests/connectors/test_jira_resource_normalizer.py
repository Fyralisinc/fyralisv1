from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.jira import normalize_jira_raw_page_v1, normalize_jira_resource_page_v1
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


def _provider_issue_page() -> dict:
    page = json.loads((FIXTURES / "issues_page_1.json").read_bytes())
    issue = page["issues"][0]
    issue.update({"expand": "names,schema", "self": "https://synthetic.atlassian.net/issue/20001"})
    issue["fields"]["project"].update(
        {
            "avatarUrls": {},
            "projectTypeKey": "software",
            "self": "https://synthetic.atlassian.net",
            "simplified": False,
        }
    )
    issue["fields"]["description"] = {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "attrs": {"localId": "synthetic-local-id"},
                "content": [
                    {"type": "text", "text": "First", "marks": [{"type": "strong"}]},
                    {"type": "hardBreak"},
                    {"type": "text", "text": "Second"},
                ],
            },
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {"type": "paragraph", "content": [{"type": "text", "text": "Third"}]}
                        ],
                    }
                ],
            },
        ],
    }
    return page


def test_provider_issue_metadata_and_observed_adf_preserve_scoped_content() -> None:
    message, raw, delivery = _raw_delivery(
        json.dumps(_provider_issue_page()).encode(),
        seed="provider-issue",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )
    output = normalize_jira_resource_page_v1(
        message,
        raw,
        delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )
    envelope = deserialize_normalized_envelope(output[0].payload).root
    assert isinstance(envelope, EvidenceSnapshotEnvelopeV1)
    assert envelope.payload.content.endswith("First\nSecond\n- Third")
    assert envelope.payload.access_assertion.required_compartments == frozenset(
        {"jira.project:10001"}
    )


@pytest.mark.parametrize("with_author", [False, True])
def test_provider_comments_keep_portal_flag_separate_from_project_and_role_visibility(
    with_author: bool,
) -> None:
    page = json.loads((FIXTURES / "comments_20001_page_1.json").read_bytes())
    comment = page["comments"][0]
    comment.pop("visibility")
    comment.update({"self": "https://synthetic.atlassian.net/comment/30001", "jsdPublic": False})
    if with_author:
        comment["author"].update(
            {
                "self": "https://synthetic.atlassian.net/user",
                "active": True,
                "accountType": "atlassian",
                "avatarUrls": {},
                "emailAddress": "synthetic@example.invalid",
                "timeZone": "UTC",
            }
        )
        comment["updateAuthor"] = comment["author"].copy()
    else:
        comment.pop("author")
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed="provider-comments",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )
    output = normalize_jira_resource_page_v1(
        message,
        raw,
        delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )
    envelope = deserialize_normalized_envelope(output[0].payload).root
    assert isinstance(envelope, EvidenceSnapshotEnvelopeV1)
    assert envelope.payload.author_locator == (
        "jira:user:account-commenter" if with_author else None
    )
    assert envelope.payload.access_assertion.required_compartments == frozenset(
        {"jira.project:10001"}
    )
    # The second comment's explicit Jira role restriction still produces only a control.
    assert output[1].kind is NormalizationOutputKindV1.CONTROL


@pytest.mark.parametrize(
    "mutation", ["missing_id", "unknown_metadata", "wrong_project", "unknown_adf"]
)
def test_provider_metadata_correction_retains_semantic_rejections(mutation: str) -> None:
    page = _provider_issue_page()
    issue = page["issues"][0]
    if mutation == "missing_id":
        issue.pop("id")
    elif mutation == "unknown_metadata":
        issue["unreviewed_semantics"] = True
    elif mutation == "wrong_project":
        issue["fields"]["project"]["id"] = "99999"
    else:
        issue["fields"]["description"]["content"][0]["type"] = "unreviewedBlock"
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed=mutation,
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )
    with pytest.raises(ValueError):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )


def test_provider_comment_rejects_malformed_portal_flag() -> None:
    page = json.loads((FIXTURES / "comments_20001_page_1.json").read_bytes())
    page["comments"][0]["jsdPublic"] = "false"
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed="malformed-portal-flag",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )
    with pytest.raises(ValueError, match="portal visibility"):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )


@pytest.mark.parametrize(
    "resource_kind, fixture, field",
    [
        ("jira_project_issues", "issues_page_1.json", "description"),
        ("jira_issue_comments", "comments_20001_page_1.json", "body"),
        ("legacy_issue_description", "../acquisition_v1/page_1.json", "description"),
    ],
)
def test_inline_code_mark_preserves_issue_and_comment_text(resource_kind, fixture, field):
    page = json.loads((FIXTURES / fixture).read_bytes())
    document = {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "Literal café code marker",
                        "marks": [{"type": "code"}],
                    }
                ],
            }
        ],
    }
    if resource_kind != "jira_issue_comments":
        page["issues"][0]["fields"][field] = document
        resource = "project/10001"
    else:
        page["comments"] = [page["comments"][0]]
        page["total"] = 1
        page["comments"][0][field] = document
        resource = "project/10001/issue/20001"
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed="inline-code-" + resource_kind,
        resource_kind=resource_kind,
        resource_id=resource,
    )
    normalizer = (
        normalize_jira_raw_page_v1
        if resource_kind == "legacy_issue_description"
        else normalize_jira_resource_page_v1
    )
    outputs = normalizer(
        message,
        raw_page=raw,
        delivery=delivery,
        authority=_authority(),
        producer_versions=VERSIONS,
        normalized_at=NOW,
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload).root
    assert "Literal café code marker" in envelope.payload.content
    assert envelope.payload.access_assertion.required_compartments == frozenset(
        {"jira.project:10001"}
    )


@pytest.mark.parametrize(
    "marks",
    [
        [{"type": "unreviewedMark"}],
        [{"type": {"malformed": True}}],
        [{"type": "code", "attrs": {"unreviewed": "value"}}],
        [{"type": "code"}, {"type": "strong"}],
    ],
)
def test_inline_code_support_keeps_unknown_malformed_and_unsupported_mark_combinations_rejected(
    marks,
):
    page = _provider_issue_page()
    page["issues"][0]["fields"]["description"]["content"][0]["content"][0]["marks"] = marks
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed="invalid-code-marks",
        resource_kind="jira_project_issues",
        resource_id="project/10001",
    )
    with pytest.raises(ValueError, match="ADF mark"):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )


@pytest.mark.parametrize(
    "visibility",
    [
        False,
        "restricted",
        {},
        {"type": "unsupported", "value": "group"},
        {"type": "role", "value": ""},
        {"type": "role", "value": "admin", "unexpected": "field"},
    ],
)
def test_comment_visibility_must_be_explicit_valid_role_or_group(visibility):
    page = json.loads((FIXTURES / "comments_20001_page_1.json").read_bytes())
    page["comments"][0]["visibility"] = visibility
    message, raw, delivery = _raw_delivery(
        json.dumps(page).encode(),
        seed="bad-visibility",
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )
    with pytest.raises((ValueError, TypeError)):
        normalize_jira_resource_page_v1(
            message,
            raw,
            delivery,
            authority=_authority(),
            producer_versions=VERSIONS,
            normalized_at=NOW,
        )
