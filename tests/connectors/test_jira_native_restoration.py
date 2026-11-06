import ast
import json
from pathlib import Path

import pytest

from fyralis.connectors.jira import (
    JiraAcquisitionError,
    capture_jira_history_v1,
    normalize_jira_trial_capture_v2,
)
from fyralis.connectors.runtime import TrialCustodyConflict, TrialFileCustody
from tests.connectors.test_jira_trial_capture_normalize import _client, _config, _responses
from tests.connectors.test_source_http import mock_source


def _issues(root: Path, **limits: object) -> TrialFileCustody:
    custody = TrialFileCustody(root)
    with mock_source(_responses()) as (base_url, _):
        _client(base_url, **limits).capture(custody)
    return custody


def _page(start: int, *, final: bool = False, history_id: str = "1") -> bytes:
    return json.dumps(
        {
            "startAt": start,
            "maxResults": 1,
            "total": 2,
            "isLast": final,
            "values": [
                {
                    "id": history_id,
                    "created": "2026-11-06T00:00:00.000+0000",
                    "items": [{"field": "status", "fromString": "Open", "toString": "Done"}],
                }
            ],
        }
    ).encode()


def test_native_history_custody_is_exact_paginated_and_provider_off_replay(tmp_path: Path) -> None:
    issues = _issues(tmp_path / "issues")
    history = TrialFileCustody(tmp_path / "history")
    first, second = _page(0), _page(1, final=True, history_id="2")
    with mock_source([(200, {}, _responses()[0][2]), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        result = capture_jira_history_v1(_client(base_url), issues=issues, history=history)
    assert [path for path, _ in requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/issue/20001/changelog?startAt=0&maxResults=100",
        "/rest/api/3/issue/20001/changelog?startAt=1&maxResults=100",
    ]
    assert result.history_count == 2 and result.page_count == 2
    assert result.disposition == "raw_only_no_canonical_mapping"
    assert [raw for _, raw in history.iter_resource_pages("jira_history", "changelog:20001")] == [
        first,
        second,
    ]
    # Closed mock server and no provider credential: sealed replay performs zero requests.
    assert capture_jira_history_v1(_client(base_url), issues=issues, history=history) == result
    with pytest.raises(JiraAcquisitionError, match="not Jira"):
        normalize_jira_trial_capture_v2(history, _config(), None)  # type: ignore[arg-type]
    receipt, _ = next(history.iter_resource_pages("jira_history", "changelog:20001"))
    (tmp_path / "history" / receipt.raw_object_key).write_bytes(b"changed")
    with pytest.raises(TrialCustodyConflict, match="no longer matches"):
        capture_jira_history_v1(_client(base_url), issues=issues, history=history)


@pytest.mark.parametrize("stage", ["raw_durable", "receipt_durable", "checkpoint_durable"])
def test_history_crash_restarts_at_durable_checkpoint(tmp_path: Path, stage: str) -> None:
    issues = _issues(tmp_path / "issues")

    def crash(actual: str) -> None:
        if actual == stage:
            raise RuntimeError("simulated crash")

    root = tmp_path / "history"
    with (
        mock_source([(200, {}, _responses()[0][2]), (200, {}, _page(0))]) as (base_url, _),
        pytest.raises(RuntimeError, match="simulated crash"),
    ):
        capture_jira_history_v1(
            _client(base_url), issues=issues, history=TrialFileCustody(root, after_stage=crash)
        )
    history = TrialFileCustody(root)
    advanced = stage == "checkpoint_durable"
    assert history.checkpoint("jira_history", "changelog:20001").sequence == int(advanced)
    replies = [(200, {}, _responses()[0][2])]
    if not advanced:
        replies.append((200, {}, _page(0)))
    # Exact duplicates retain one stable history identity.
    replies.append((200, {}, _page(1, final=True)))
    with mock_source(replies) as (base_url, _):
        summary = capture_jira_history_v1(_client(base_url), issues=issues, history=history)
    assert summary.history_count == 1 and summary.page_count == 2


@pytest.mark.parametrize("status", [401, 403, 404, 429])
def test_history_http_failure_keeps_checkpoint_and_secrets_private(
    tmp_path: Path,
    status: int,
) -> None:
    issues = _issues(tmp_path / "issues")
    history = TrialFileCustody(tmp_path / "history")
    with (
        mock_source(
            [
                (200, {}, _responses()[0][2]),
                (status, {}, b"private-provider-body"),
            ]
        ) as (base_url, _),
        pytest.raises(JiraAcquisitionError) as failure,
    ):
        capture_jira_history_v1(_client(base_url), issues=issues, history=history)
    assert "private-provider-body" not in str(failure.value)
    assert "synthetic-jira-token" not in str(failure.value)
    assert history.checkpoint("jira_history", "changelog:20001").sequence == 0
    assert not history.is_sealed()


@pytest.mark.parametrize("mutation", ["offset", "empty", "id", "complete"])
def test_history_malformed_page_does_not_advance(tmp_path: Path, mutation: str) -> None:
    issues = _issues(tmp_path / "issues")
    page = json.loads(_page(0))
    if mutation == "offset":
        page["startAt"] = 1
    elif mutation == "empty":
        page["values"] = []
    elif mutation == "id":
        page["values"][0]["id"] = "../secret"
    else:
        page["isLast"] = True
    history = TrialFileCustody(tmp_path / "history")
    with (
        mock_source(
            [
                (200, {}, _responses()[0][2]),
                (200, {}, json.dumps(page).encode()),
            ]
        ) as (base_url, _),
        pytest.raises(JiraAcquisitionError),
    ):
        capture_jira_history_v1(_client(base_url), issues=issues, history=history)
    assert history.checkpoint("jira_history", "changelog:20001").sequence == 0


def test_history_authority_rejection_then_explicit_correction_completes(tmp_path: Path) -> None:
    issues = _issues(tmp_path / "issues")
    history = TrialFileCustody(tmp_path / "history")
    with mock_source(
        [
            (200, {}, _responses()[0][2]),
            (200, {}, _page(0)),
            (200, {}, _page(1, final=True, history_id="2")),
        ]
    ) as (base_url, requests):
        client = _client(base_url, max_comment_pages_per_issue=1)
        # Different limits change authority, so correcting them is explicit before retry.
        with pytest.raises(JiraAcquisitionError, match="authority"):
            capture_jira_history_v1(client, issues=issues, history=history)
        assert not requests
        summary = capture_jira_history_v1(_client(base_url), issues=issues, history=history)
        assert summary.history_count == 2


def test_history_page_bound_preserves_durable_progress(tmp_path: Path) -> None:
    issues = _issues(tmp_path / "issues", max_comment_pages_per_issue=1)
    history = TrialFileCustody(tmp_path / "history")
    with (
        mock_source([(200, {}, _responses()[0][2]), (200, {}, _page(0))]) as (base_url, requests),
        pytest.raises(JiraAcquisitionError, match="page bound"),
    ):
        capture_jira_history_v1(
            _client(base_url, max_comment_pages_per_issue=1),
            issues=issues,
            history=history,
        )
    assert len(requests) == 2
    assert history.checkpoint("jira_history", "changelog:20001").cursor == "1"


def test_jira_source_has_no_mcp_transport_and_retired_exports_cannot_run() -> None:
    from fyralis.connectors.jira.retired import JiraMcpIngestionRunner

    root = Path(__file__).parents[2] / "src/fyralis/connectors/jira"
    for path in root.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("fyralis.connectors.mcp")
            elif isinstance(node, ast.Import):
                assert not any(
                    alias.name.startswith("fyralis.connectors.mcp") for alias in node.names
                )
    with pytest.raises(RuntimeError, match="retired"):
        JiraMcpIngestionRunner()
