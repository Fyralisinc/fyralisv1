import hashlib
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraCloudCaptureClientV1,
    JiraCloudCaptureLimitsV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    normalize_jira_trial_capture_v2,
)
from fyralis.connectors.jira import JiraAcquisitionError
from fyralis.connectors.runtime import JiraTrialObservationSpoolV2, TrialFileCustody
from fyralis.ingestion import (
    JiraCommentObservationPayloadV2,
    JiraIssueObservationPayloadV2,
)
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "trial_v2"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _config(**changes: object) -> JiraCloudTrialInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "jira:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "site_url": "https://synthetic.atlassian.net",
        "account_email": "owner@example.invalid",
        "expected_account_id": "account-owner",
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_COMPANY_JIRA_API_TOKEN"
        ),
        "allowed_project_ids": frozenset({"10001"}),
        "http_limits": SourceHttpLimitsV1(),
    }
    values.update(changes)
    return JiraCloudTrialInstallationConfigV1.model_validate(values, strict=True)


def _client(base_url: str, **limit_changes: object) -> JiraCloudCaptureClientV1:
    return JiraCloudCaptureClientV1(
        _config(),
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-jira-token")),
        limits=_limits(**limit_changes),
        provider_free_base_url=base_url,
        sleep=lambda _: None,
    )


def _limits(**changes: object) -> JiraCloudCaptureLimitsV1:
    return JiraCloudCaptureLimitsV1.model_validate(
        {
            "page_size": 100,
            "max_issue_pages_per_project": 10,
            "max_comment_pages_per_issue": 10,
            "max_issues": 100,
            "max_comments": 100,
            "max_requests": 100,
            **changes,
        },
        strict=True,
    )


def _responses() -> list[tuple[int, dict[str, str], bytes]]:
    return [
        (200, {}, _fixture("myself.json")),
        (200, {}, _fixture("issues_page_1.json")),
        (200, {}, _fixture("comments_20001_page_1.json")),
    ]


def test_sanitized_jira_raw_fixtures_are_immutable() -> None:
    manifest = json.loads(_fixture("manifest.json"))
    assert manifest["schema_version"] == "jira-trial-raw-fixtures-v1"
    assert set(manifest["files"]) == {
        "comments_20001_page_1.json",
        "issues_page_1.json",
        "myself.json",
    }
    for name, expected in manifest["files"].items():
        assert hashlib.sha256(_fixture(name)).hexdigest() == expected


def test_jira_capture_is_allowlisted_paginated_sealed_and_restart_safe(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    with mock_source(_responses()) as (base_url, requests):
        summary = _client(base_url).capture(custody)

    assert [item[0] for item in requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/search/jql",
        "/rest/api/3/issue/20001/comment?startAt=0&maxResults=100",
    ]
    assert all(header is not None and header.startswith("Basic ") for _, header in requests)
    assert all("synthetic-jira-token" not in path for path, _ in requests)
    assert summary.issue_count == 1
    assert summary.comment_count == 2
    assert summary.issue_pages == 1
    assert summary.comment_pages == 1
    manifest = custody.verify_sealed()
    assert manifest.source_type == "jira"
    assert manifest.resource_ids == ("comments:20001", "identity", "issues:10001")

    with mock_source([(200, {}, _fixture("myself.json"))]) as (base_url, replay_requests):
        replay = _client(base_url).capture(custody)
    assert replay == summary
    assert [item[0] for item in replay_requests] == ["/rest/api/3/myself"]


def test_jira_disabled_selection_probe_is_exact_and_bounded() -> None:
    with mock_source(
        [
            (200, {}, _fixture("myself.json")),
            (200, {}, _fixture("issues_page_1.json")),
        ]
    ) as (base_url, requests):
        client = JiraCloudCaptureClientV1(
            _config(enabled=False),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-jira-token")),
            limits=_limits(),
            provider_free_base_url=base_url,
            sleep=lambda _: None,
        )
        assert client.probe_disabled_selection(item_limit=2) == 1

    assert [item[0] for item in requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/search/jql",
    ]
    with pytest.raises(JiraAcquisitionError, match="disabled"):
        _client("http://127.0.0.1:1").probe_disabled_selection(item_limit=1)


def test_jira_capture_resumes_after_durable_issue_checkpoint(tmp_path: Path) -> None:
    checkpoint_count = 0

    def fail_after_issue_checkpoint(stage: str) -> None:
        nonlocal checkpoint_count
        if stage == "checkpoint_durable":
            checkpoint_count += 1
            if checkpoint_count == 2:
                raise RuntimeError("synthetic interruption")

    custody = TrialFileCustody(tmp_path / "capture", after_stage=fail_after_issue_checkpoint)
    with (
        mock_source(
            [
                (200, {}, _fixture("myself.json")),
                (200, {}, _fixture("issues_page_1.json")),
            ]
        ) as (base_url, _),
        pytest.raises(RuntimeError, match="synthetic interruption"),
    ):
        _client(base_url).capture(custody)

    with mock_source(
        [
            (200, {}, _fixture("myself.json")),
            (200, {}, _fixture("comments_20001_page_1.json")),
        ]
    ) as (base_url, resumed_requests):
        summary = _client(base_url).capture(custody)

    assert summary.issue_count == 1
    assert summary.comment_count == 2
    assert [item[0] for item in resumed_requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/issue/20001/comment?startAt=0&maxResults=100",
    ]


def test_jira_capture_rejects_wrong_account_and_generation_before_content(tmp_path: Path) -> None:
    wrong = b'{"accountId":"different-account","displayName":"Different"}'
    with (
        mock_source([(200, {}, wrong)]) as (base_url, _),
        pytest.raises(JiraAcquisitionError, match="account identity"),
    ):
        _client(base_url).capture(TrialFileCustody(tmp_path / "wrong"))

    capture = TrialFileCustody(tmp_path / "generation")
    with mock_source(_responses()) as (base_url, _):
        _client(base_url).capture(capture)
    with (
        mock_source([]) as (base_url, requests),
        pytest.raises(JiraAcquisitionError, match="authority"),
    ):
        JiraCloudCaptureClientV1(
            _config(installation_generation=8),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=JiraCloudCaptureLimitsV1(),
            provider_free_base_url=base_url,
        ).capture(capture)
    assert requests == []


def test_jira_capture_normalizes_issue_and_unrestricted_comment_with_explicit_skips(
    tmp_path: Path,
) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    with mock_source(_responses()) as (base_url, _):
        _client(base_url).capture(custody)
    spool = JiraTrialObservationSpoolV2(tmp_path / "spool", custody.verify_sealed())
    summary = normalize_jira_trial_capture_v2(custody, _config(), spool, limits=_limits())
    manifest = spool.seal(
        skips=summary.skip_reasons,
        truncations=summary.truncation_reasons,
    )
    values = spool.read_verified()

    assert summary.staged == 2
    assert summary.duplicates == 0
    assert summary.skip_reasons == ("restricted_comment:1",)
    assert summary.truncation_reasons == ()
    assert manifest.record_count == 2
    issue = next(item for item in values if isinstance(item.payload, JiraIssueObservationPayloadV2))
    comment = next(
        item for item in values if isinstance(item.payload, JiraCommentObservationPayloadV2)
    )
    assert issue.payload.issue_id == "20001"
    assert issue.payload.description == (
        "Deployment is blocked until the café migration completes 🚧"
    )
    assert issue.payload.labels == ("deployment", "safety")
    assert issue.subject_claim.reference_value == "20001"
    assert comment.payload.comment_id == "30001"
    assert comment.payload.body == "Rollback rehearsal passed. Proceed after the final approval."
    assert comment.author_locator == "jira:user:account-commenter"
    assert len(comment.raw_objects) == 2


def test_jira_normalizer_preserves_an_unrestricted_comment_with_null_author(
    tmp_path: Path,
) -> None:
    comments = json.loads(_fixture("comments_20001_page_1.json"))
    comments["comments"][0]["author"] = None
    responses = [
        (200, {}, _fixture("myself.json")),
        (200, {}, _fixture("issues_page_1.json")),
        (200, {}, json.dumps(comments).encode()),
    ]
    custody = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, _):
        _client(base_url).capture(custody)
    spool = JiraTrialObservationSpoolV2(tmp_path / "spool", custody.verify_sealed())

    summary = normalize_jira_trial_capture_v2(custody, _config(), spool, limits=_limits())
    spool.seal(skips=summary.skip_reasons, truncations=summary.truncation_reasons)
    values = spool.read_verified()
    comment = next(
        item for item in values if isinstance(item.payload, JiraCommentObservationPayloadV2)
    )

    assert summary.staged == 2
    assert isinstance(comment.payload, JiraCommentObservationPayloadV2)
    assert comment.payload.author is None
    assert comment.author_locator is None


def test_unsupported_adf_is_counted_without_partial_evidence(tmp_path: Path) -> None:
    issues = json.loads(_fixture("issues_page_1.json"))
    issues["issues"][0]["fields"]["description"]["content"][0]["content"].append(
        {"type": "unsupportedSemanticNode", "attrs": {"secretMeaning": "not flattened"}}
    )
    responses = [
        (200, {}, _fixture("myself.json")),
        (200, {}, json.dumps(issues).encode()),
        (200, {}, _fixture("comments_20001_page_1.json")),
    ]
    custody = TrialFileCustody(tmp_path / "capture")
    with mock_source(responses) as (base_url, _):
        _client(base_url).capture(custody)
    spool = JiraTrialObservationSpoolV2(tmp_path / "spool", custody.verify_sealed())
    summary = normalize_jira_trial_capture_v2(custody, _config(), spool, limits=_limits())

    assert summary.staged == 1
    assert summary.skip_reasons == ("restricted_comment:1", "unsupported_issue_adf:1")


def test_issue_pagination_tolerates_exact_overlap_but_rejects_repeated_cursor(
    tmp_path: Path,
) -> None:
    first = json.loads(_fixture("issues_page_1.json"))
    first["isLast"] = False
    first["nextPageToken"] = "next-2"
    responses = [
        (200, {}, _fixture("myself.json")),
        (200, {}, json.dumps(first).encode()),
        (200, {}, _fixture("issues_page_1.json")),
        (200, {}, _fixture("comments_20001_page_1.json")),
    ]
    with mock_source(responses) as (base_url, _):
        summary = _client(base_url, acquisition_workers=1).capture(
            TrialFileCustody(tmp_path / "overlap")
        )
    assert summary.issue_pages == 2
    assert summary.issue_count == 1

    repeated = dict(first)
    repeated["nextPageToken"] = "next-2"
    with (
        mock_source(
            [
                (200, {}, _fixture("myself.json")),
                (200, {}, json.dumps(first).encode()),
                (200, {}, json.dumps(repeated).encode()),
            ]
        ) as (base_url, _),
        pytest.raises(JiraAcquisitionError, match="pagination"),
    ):
        _client(base_url, acquisition_workers=1).capture(TrialFileCustody(tmp_path / "repeated"))


def test_jira_capture_preserves_ambiguous_access_failure_and_detects_raw_tamper(
    tmp_path: Path,
) -> None:
    with (
        mock_source([(200, {}, _fixture("myself.json")), (403, {}, b'{"error":"hidden"}')]) as (
            base_url,
            _,
        ),
        pytest.raises(JiraAcquisitionError, match="access or existence unknown"),
    ):
        _client(base_url).capture(TrialFileCustody(tmp_path / "forbidden"))

    custody = TrialFileCustody(tmp_path / "tamper")
    with mock_source(_responses()) as (base_url, _):
        _client(base_url).capture(custody)
    raw = next((tmp_path / "tamper" / "raw").glob("*.json"))
    raw.write_bytes(b"tampered")
    with (
        mock_source([(200, {}, _fixture("myself.json"))]) as (base_url, _),
        pytest.raises(JiraAcquisitionError, match="verification failed"),
    ):
        _client(base_url).capture(custody)


def test_supported_adf_structure_is_preserved_as_text(tmp_path: Path) -> None:
    issues = json.loads(_fixture("issues_page_1.json"))
    issues["issues"][0]["fields"]["description"] = {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "heading", "content": [{"type": "text", "text": "Launch"}]},
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [
                                    {"type": "mention", "attrs": {"id": "account-owner"}},
                                    {"type": "text", "text": " approved "},
                                    {"type": "emoji", "attrs": {"text": "✅"}},
                                ],
                            }
                        ],
                    }
                ],
            },
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "Runbook",
                        "marks": [{"type": "link", "attrs": {"href": "https://invalid/"}}],
                    }
                ],
            },
        ],
    }
    custody = TrialFileCustody(tmp_path / "capture")
    with mock_source(
        [
            (200, {}, _fixture("myself.json")),
            (200, {}, json.dumps(issues).encode()),
            (200, {}, _fixture("comments_20001_page_1.json")),
        ]
    ) as (base_url, _):
        _client(base_url).capture(custody)
    spool = JiraTrialObservationSpoolV2(tmp_path / "spool", custody.verify_sealed())
    normalize_jira_trial_capture_v2(custody, _config(), spool, limits=_limits())
    spool.seal(skips=("restricted_comment:1",), truncations=())
    issue = next(
        item
        for item in spool.read_verified()
        if isinstance(item.payload, JiraIssueObservationPayloadV2)
    )
    assert issue.payload.description == (
        "Launch\n- account-owner approved ✅\nRunbook (https://invalid/)"
    )
