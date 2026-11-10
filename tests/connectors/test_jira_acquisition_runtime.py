import base64
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.connectors.jira import (
    InMemoryJiraAcquisitionState,
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAcquisitionLimitsV1,
    JiraAuthenticationError,
    JiraAuthModeV1,
    JiraCheckpointConflict,
    JiraClientV1,
    JiraInstallationConfigV1,
    JiraMalformedResponse,
    JiraRuntimeCredentialV1,
    JiraSecretReferenceV1,
    JiraSyntheticCaptureAcknowledgementV1,
    poll_jira_pages_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "acquisition_v1"
NOW = datetime(2026, 9, 3, 8, 0, tzinfo=UTC)


class MockState:
    def __init__(self, responses: list[tuple[int, dict[str, str], bytes]]) -> None:
        self.responses = responses
        self.requests: list[dict[str, Any]] = []


@contextmanager
def mock_jira(
    responses: list[tuple[int, dict[str, str], bytes]],
) -> Iterator[tuple[str, MockState]]:
    state = MockState(responses)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.requests.append(
                {
                    "method": "GET",
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                }
            )
            status, headers, body = state.responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def config(base_url: str, **changes: object) -> JiraInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "jira:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "base_url": base_url,
        "account_email": "robot@example.invalid",
        "auth_mode": JiraAuthModeV1.BASIC_API_TOKEN,
        "credential_reference": JiraSecretReferenceV1(
            secret_name="jira-synthetic", secret_key="api-token"
        ),
        "allowed_project_ids": frozenset({"10001"}),
        "limits": JiraAcquisitionLimitsV1(),
    }
    values.update(changes)
    return JiraInstallationConfigV1.model_validate(values, strict=True)


def credential() -> JiraRuntimeCredentialV1:
    return JiraRuntimeCredentialV1(secret=SecretStr("synthetic-api-token"))


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def client(
    configuration: JiraInstallationConfigV1, sleeps: list[float] | None = None
) -> JiraClientV1:
    return JiraClientV1(
        configuration,
        credential(),
        sleep=(sleeps.append if sleeps is not None else lambda _: None),
    )


def test_read_only_allowlisted_paginated_poll_uses_bounded_queries() -> None:
    with mock_jira([(200, {}, fixture("page_1.json")), (200, {}, fixture("page_2.json"))]) as (
        base_url,
        server,
    ):
        configuration = config(base_url)
        pages = poll_jira_pages_v1(
            client(configuration),
            configuration=configuration,
            updated_since=datetime(2026, 9, 1, 0, 0, tzinfo=UTC),
            now=NOW,
        )

    assert [issue.issue_key for page in pages for issue in page.issues] == ["SAFE-1", "SAFE-2"]
    assert pages[0].next_page_token == "sanitized-page-2"
    assert pages[1].is_last is True
    assert all(request["method"] == "GET" for request in server.requests)
    first_query = parse_qs(urlsplit(server.requests[0]["path"]).query)
    second_query = parse_qs(urlsplit(server.requests[1]["path"]).query)
    assert urlsplit(server.requests[0]["path"]).path == "/rest/api/3/search/jql"
    assert first_query["maxResults"] == ["50"]
    assert first_query["fields"] == ["project,created,updated,description"]
    assert 'project in ("10001")' in first_query["jql"][0]
    assert 'updated >= "2026-09-01 00:00"' in first_query["jql"][0]
    assert first_query["jql"][0].endswith("ORDER BY updated ASC, id ASC")
    assert "nextPageToken" not in first_query
    assert second_query["nextPageToken"] == ["sanitized-page-2"]
    expected = "Basic " + base64.b64encode(b"robot@example.invalid:synthetic-api-token").decode(
        "ascii"
    )
    assert {request["authorization"] for request in server.requests} == {expected}


def test_timezone_equivalent_backfill_bounds_produce_the_same_query() -> None:
    responses = [(200, {}, fixture("page_2.json")), (200, {}, fixture("page_2.json"))]
    with mock_jira(responses) as (base_url, server):
        configuration = config(base_url)
        jira_client = client(configuration)
        poll_jira_pages_v1(
            jira_client,
            configuration=configuration,
            updated_since=datetime.fromisoformat("2026-09-01T05:45:00+05:45"),
            now=NOW,
        )
        poll_jira_pages_v1(
            jira_client,
            configuration=configuration,
            updated_since=datetime.fromisoformat("2026-09-01T00:00:00+00:00"),
            now=NOW,
        )
    assert urlsplit(server.requests[0]["path"]).query == urlsplit(server.requests[1]["path"]).query


def test_client_and_poller_authority_must_be_the_same_before_http() -> None:
    with mock_jira([]) as (base_url, server):
        bound = config(base_url)
        mismatched = config(base_url, tenant_id="tenant-other")
        with pytest.raises(JiraAcquisitionError, match="configuration mismatch"):
            poll_jira_pages_v1(client(bound), configuration=mismatched, now=NOW)
    assert server.requests == []


def test_disabled_or_stale_generation_fails_before_http() -> None:
    with mock_jira([]) as (base_url, server):
        disabled = config(base_url, enabled=False)
        state = InMemoryJiraAcquisitionState()
        state.activate_installation(disabled)
        with pytest.raises(JiraAcquisitionError, match="disabled"):
            poll_jira_pages_v1(client(disabled), configuration=disabled, state=state, now=NOW)

        current = config(base_url, installation_generation=8)
        state.activate_installation(current)
        with pytest.raises(JiraCheckpointConflict, match="generation"):
            state.acquire_lease(
                config(base_url, installation_generation=7),
                owner_id="poller-a",
                now=NOW,
                ttl=timedelta(seconds=30),
            )
    assert server.requests == []


def test_authority_configuration_change_requires_a_new_generation() -> None:
    with mock_jira([]) as (base_url, server):
        state = InMemoryJiraAcquisitionState()
        original = config(base_url)
        state.activate_installation(original)

        with pytest.raises(JiraCheckpointConflict, match="configuration changed"):
            state.activate_installation(config(base_url, allowed_project_ids=frozenset({"10002"})))
        with pytest.raises(JiraCheckpointConflict, match="configuration changed"):
            state.checkpoint(config(base_url, account_email="other@example.invalid"))

        state.activate_installation(config(base_url, enabled=False))
    assert server.requests == []


def test_allowlist_is_enforced_against_every_returned_issue() -> None:
    body = json.loads(fixture("page_2.json"))
    body["issues"][0]["fields"]["project"]["id"] = "99999"
    with mock_jira([(200, {}, json.dumps(body).encode())]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(JiraMalformedResponse, match="not allowlisted"):
            poll_jira_pages_v1(client(configuration), configuration=configuration, now=NOW)


def test_malformed_response_and_repeated_cursor_fail_closed() -> None:
    malformed = b'{"issues":[],"isLast":"yes"}'
    repeated = fixture("page_1.json")
    with mock_jira([(200, {}, malformed)]) as (base_url, _):
        configuration = config(base_url)
        jira_client = client(configuration)
        with pytest.raises(JiraMalformedResponse):
            poll_jira_pages_v1(jira_client, configuration=configuration, now=NOW)
        assert jira_client.diagnostic().last_error_kind == "malformed_response"
    with mock_jira([(200, {}, repeated), (200, {}, repeated)]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(JiraMalformedResponse, match="repeated pagination token"):
            poll_jira_pages_v1(client(configuration), configuration=configuration, now=NOW)


def test_raw_response_volatility_changes_page_digest_but_not_canonical_issue_bytes() -> None:
    compact = fixture("page_2.json")
    expanded = json.dumps(json.loads(compact), ensure_ascii=False, indent=2).encode("utf-8")
    with mock_jira([(200, {}, compact), (200, {}, expanded)]) as (base_url, _):
        configuration = config(base_url)
        jira_client = client(configuration)
        first = poll_jira_pages_v1(jira_client, configuration=configuration, now=NOW)[0]
        second = poll_jira_pages_v1(jira_client, configuration=configuration, now=NOW)[0]
    assert first.raw_digest != second.raw_digest
    assert first.issues[0].raw_issue_json == second.issues[0].raw_issue_json


def test_page_and_issue_bounds_stop_without_silent_truncation() -> None:
    limits = JiraAcquisitionLimitsV1(max_pages=1, max_issues=1)
    with mock_jira([(200, {}, fixture("page_1.json"))]) as (base_url, _):
        configuration = config(base_url, limits=limits)
        with pytest.raises(JiraAcquisitionError, match="page bound"):
            poll_jira_pages_v1(client(configuration), configuration=configuration, now=NOW)


@pytest.mark.parametrize("status", [403, 404])
def test_403_and_404_are_ambiguous_and_never_deletion(status: int) -> None:
    with mock_jira([(status, {}, b'{"errorMessages":["hidden"]}')]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(JiraAccessOrExistenceUnknown) as raised:
            poll_jira_pages_v1(client(configuration), configuration=configuration, now=NOW)
    assert raised.value.status_code == status
    assert "delete" not in str(raised.value).lower()


def test_auth_failure_and_diagnostics_never_reveal_credentials_or_bodies() -> None:
    sensitive_body = b'{"errorMessages":["synthetic-api-token issue SECRET-9"]}'
    with mock_jira([(401, {}, sensitive_body)]) as (base_url, _):
        configuration = config(base_url)
        jira_client = client(configuration)
        with pytest.raises(JiraAuthenticationError) as raised:
            poll_jira_pages_v1(jira_client, configuration=configuration, now=NOW)
    diagnostic = jira_client.diagnostic()
    rendered = repr(raised.value) + repr(diagnostic)
    assert "synthetic-api-token" not in rendered
    assert "SECRET-9" not in rendered
    assert diagnostic.last_status_code == 401
    assert diagnostic.request_count == 1


def test_retry_after_and_transient_failures_are_bounded() -> None:
    sleeps: list[float] = []
    with mock_jira(
        [
            (429, {"Retry-After": "2"}, b"limited"),
            (503, {}, b"down"),
            (200, {}, fixture("page_2.json")),
        ]
    ) as (base_url, server):
        configuration = config(base_url)
        pages = poll_jira_pages_v1(
            client(configuration, sleeps), configuration=configuration, now=NOW
        )
    assert len(pages) == 1
    assert sleeps == [2.0, 2.0]
    assert len(server.requests) == 3


def test_invalid_or_excessive_retry_after_fails_closed() -> None:
    for retry_after in ("nonsense", "31"):
        with mock_jira([(429, {"Retry-After": retry_after}, b"limited")]) as (base_url, _):
            configuration = config(base_url)
            with pytest.raises(JiraAcquisitionError, match="Retry-After"):
                poll_jira_pages_v1(client(configuration), configuration=configuration, now=NOW)


def test_transport_timeout_is_retried_only_to_the_attempt_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailingOpener:
        def open(self, *args: object, **kwargs: object) -> object:
            raise URLError(TimeoutError("synthetic timeout"))

    sleeps: list[float] = []
    configuration = config("http://127.0.0.1:43123")
    jira_client = client(configuration, sleeps)
    monkeypatch.setattr(jira_client, "_opener", FailingOpener())

    with pytest.raises(JiraAcquisitionError, match="retry limit exhausted"):
        poll_jira_pages_v1(jira_client, configuration=configuration, now=NOW)
    assert sleeps == [1.0, 2.0]
    assert jira_client.diagnostic().request_count == 3


def test_checkpoint_advances_only_after_exact_synthetic_capture_under_current_lease() -> None:
    with mock_jira([(200, {}, fixture("page_1.json"))]) as (base_url, _):
        configuration = config(base_url)
        state = InMemoryJiraAcquisitionState()
        state.activate_installation(configuration)
        lease = state.acquire_lease(
            configuration, owner_id="poller-a", now=NOW, ttl=timedelta(seconds=30)
        )
        page = poll_jira_pages_v1(
            client(configuration), configuration=configuration, state=state, lease=lease, now=NOW
        )[0]

    before = state.checkpoint(configuration)
    assert before.next_page_token is None
    with pytest.raises(JiraCheckpointConflict, match="capture digest"):
        state.commit_synthetic_capture(
            configuration,
            lease=lease,
            page=page,
            acknowledgement=JiraSyntheticCaptureAcknowledgementV1(page_digest="0" * 64),
            now=NOW,
        )
    after = state.commit_synthetic_capture(
        configuration,
        lease=lease,
        page=page,
        acknowledgement=JiraSyntheticCaptureAcknowledgementV1(page_digest=page.raw_digest),
        now=NOW,
    )
    assert after.next_page_token == "sanitized-page-2"
    assert after.page_ordinal == 1
    assert (
        state.commit_synthetic_capture(
            configuration,
            lease=lease,
            page=page,
            acknowledgement=JiraSyntheticCaptureAcknowledgementV1(page_digest=page.raw_digest),
            now=NOW,
        )
        == after
    )


def test_expired_lease_old_generation_and_competing_owner_cannot_advance() -> None:
    with mock_jira([(200, {}, fixture("page_1.json"))]) as (base_url, _):
        configuration = config(base_url)
        state = InMemoryJiraAcquisitionState()
        state.activate_installation(configuration)
        lease = state.acquire_lease(
            configuration, owner_id="poller-a", now=NOW, ttl=timedelta(seconds=1)
        )
        with pytest.raises(JiraCheckpointConflict, match="owned"):
            state.acquire_lease(
                configuration,
                owner_id="poller-b",
                now=NOW,
                ttl=timedelta(seconds=30),
            )
        page = poll_jira_pages_v1(
            client(configuration), configuration=configuration, state=state, lease=lease, now=NOW
        )[0]
    acknowledgement = JiraSyntheticCaptureAcknowledgementV1(page_digest=page.raw_digest)
    with pytest.raises(JiraCheckpointConflict, match="expired"):
        state.commit_synthetic_capture(
            configuration,
            lease=lease,
            page=page,
            acknowledgement=acknowledgement,
            now=NOW + timedelta(seconds=2),
        )

    rotated = config(base_url, installation_generation=8)
    state.activate_installation(rotated)
    with pytest.raises(JiraCheckpointConflict, match="generation"):
        state.commit_synthetic_capture(
            configuration,
            lease=lease,
            page=page,
            acknowledgement=acknowledgement,
            now=NOW,
        )


def test_old_generation_page_cannot_replay_as_duplicate_under_a_new_lease() -> None:
    with mock_jira([(200, {}, fixture("page_1.json"))]) as (base_url, _):
        generation_7 = config(base_url)
        state = InMemoryJiraAcquisitionState()
        state.activate_installation(generation_7)
        lease_7 = state.acquire_lease(
            generation_7, owner_id="poller-a", now=NOW, ttl=timedelta(seconds=30)
        )
        page_7 = poll_jira_pages_v1(
            client(generation_7),
            configuration=generation_7,
            state=state,
            lease=lease_7,
            now=NOW,
        )[0]
        state.commit_synthetic_capture(
            generation_7,
            lease=lease_7,
            page=page_7,
            acknowledgement=JiraSyntheticCaptureAcknowledgementV1(page_digest=page_7.raw_digest),
            now=NOW,
        )

    generation_8 = config(base_url, installation_generation=8)
    state.activate_installation(generation_8)
    lease_8 = state.acquire_lease(
        generation_8, owner_id="poller-b", now=NOW, ttl=timedelta(seconds=30)
    )
    with pytest.raises(JiraCheckpointConflict, match="page installation generation"):
        state.commit_synthetic_capture(
            generation_8,
            lease=lease_8,
            page=page_7,
            acknowledgement=JiraSyntheticCaptureAcknowledgementV1(page_digest=page_7.raw_digest),
            now=NOW,
        )
