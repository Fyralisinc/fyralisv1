from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.jira import (
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAuthenticationError,
    JiraGovernedAcquisitionWorker,
    JiraResourceClientV1,
    JiraRuntimeCredentialV1,
    jira_acquisition_installation_v1,
    jira_project_resource_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV3,
    deserialize_raw_capture_message,
)
from tests.connectors.test_jira_acquisition_runtime import config, mock_jira

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests/connectors/fixtures/jira/trial_v2"
NOW = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes().rstrip(b"\n")


def test_issue_custody_registers_comments_before_cursor_and_resumes(connection_factory) -> None:
    with mock_jira(
        [
            (200, {}, _fixture("issues_page_1.json")),
            (200, {}, _fixture("comments_20001_page_1.json")),
        ]
    ) as (base_url, _server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="a" * 64)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(jira_project_resource_v1(installation, project_id="10001"), now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="jira-governed-a",
            lease_ttl=timedelta(minutes=1),
            live_poll_interval=timedelta(minutes=5),
        )

        issue = worker.process_one(now=NOW)
        comment = worker.process_one(now=NOW + timedelta(seconds=1))
        idle = worker.process_one(now=NOW + timedelta(seconds=2))

    assert issue is not None and issue.attempt.resource_id == "project/10001"
    assert comment is not None
    assert comment.attempt.resource_id == "project/10001/issue/20001"
    assert idle is None
    assert objects.write_count == broker.publish_count == 2
    first_message = deserialize_raw_capture_message(broker.messages[0])
    assert isinstance(first_message, RawCaptureMessageV3)
    assert first_message.captured_at == NOW
    restarted = PostgresAcquisitionState(connection_factory)
    assert restarted.capture_attempt(installation, issue.attempt.capture_id) == issue.attempt
    assert restarted.capture_attempt(installation, comment.attempt.capture_id) == comment.attempt


def test_live_account_identity_is_verified_before_resource_reads(connection_factory) -> None:
    identity = b'{"accountId":"account-live"}'
    with mock_jira([(200, {}, identity), (200, {}, _fixture("issues_page_1.json"))]) as (
        base_url,
        server,
    ):
        configuration = config(base_url, expected_account_id="account-live")
        installation = jira_acquisition_installation_v1(configuration, authority_digest="f" * 64)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(jira_project_resource_v1(installation, project_id="10001"), now=NOW)
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="jira-live-account",
        )

        result = worker.process_one(now=NOW)

    assert result is not None
    assert [request["path"].split("?", 1)[0] for request in server.requests] == [
        "/rest/api/3/myself",
        "/rest/api/3/search/jql",
    ]


def test_live_account_mismatch_fails_before_resource_read(connection_factory) -> None:
    with mock_jira([(200, {}, b'{"accountId":"different-account"}')]) as (
        base_url,
        server,
    ):
        configuration = config(base_url, expected_account_id="account-live")
        installation = jira_acquisition_installation_v1(configuration, authority_digest="0" * 64)
        state = PostgresAcquisitionState(connection_factory)
        project = jira_project_resource_v1(installation, project_id="10001")
        state.register_installation(installation, now=NOW)
        state.register_resource(project, now=NOW)
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="jira-live-account-mismatch",
        )

        with pytest.raises(JiraAuthenticationError, match="did not match discovery"):
            worker.process_one(now=NOW)

    assert len(server.requests) == 1
    assert state.cursor(installation, project).cursor_version == 0


def test_ambiguous_404_never_advances_or_emits_deletion(connection_factory) -> None:
    with mock_jira([(404, {}, b'{"errorMessages":["hidden"]}')]) as (base_url, _server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="b" * 64)
        state = PostgresAcquisitionState(connection_factory)
        project = jira_project_resource_v1(installation, project_id="10001")
        state.register_installation(installation, now=NOW)
        state.register_resource(project, now=NOW)
        broker = InMemoryRawBroker()
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=InMemoryRawObjectStore(),
            broker=broker,
            owner_id="jira-governed-b",
        )

        with pytest.raises(JiraAccessOrExistenceUnknown):
            worker.process_one(now=NOW)

    assert state.cursor(installation, project).cursor_version == 0
    assert broker.messages == ()


def test_restart_after_custody_discovers_comments_without_refetch(connection_factory) -> None:
    with mock_jira([(200, {}, _fixture("issues_page_1.json"))]) as (base_url, _server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="c" * 64)
        state = PostgresAcquisitionState(connection_factory)
        project = jira_project_resource_v1(installation, project_id="10001")
        state.register_installation(installation, now=NOW)
        state.register_resource(project, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop_after_custody(stage: str) -> None:
            if stage == "custody_recorded":
                raise RuntimeError("injected before child registration")

        first = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="jira-crash-a",
            after_stage=stop_after_custody,
        )
        with pytest.raises(RuntimeError, match="child registration"):
            first.process_one(now=NOW)
        assert state.cursor(installation, project).cursor_version == 0

        restarted = JiraGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connection_factory),
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="jira-crash-b",
        )
        result = restarted.process_one(now=NOW + timedelta(seconds=1))

    assert result is not None
    assert result.cursor.cursor_version == 1
    assert objects.write_count == broker.publish_count == 1


def test_restart_after_prepare_reuses_the_original_capture_time(connection_factory) -> None:
    page = _fixture("issues_page_1.json")
    with mock_jira([(200, {}, page), (200, {}, page)]) as (base_url, _server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="e" * 64)
        state = PostgresAcquisitionState(connection_factory)
        project = jira_project_resource_v1(installation, project_id="10001")
        state.register_installation(installation, now=NOW)
        state.register_resource(project, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop_after_prepare(stage: str) -> None:
            if stage == "capture_prepared":
                raise RuntimeError("injected after prepare")

        first = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="jira-prepare-a",
            after_stage=stop_after_prepare,
        )
        with pytest.raises(RuntimeError, match="after prepare"):
            first.process_one(now=NOW)
        assert broker.messages == ()

        restarted = JiraGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connection_factory),
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="jira-prepare-b",
        )
        result = restarted.process_one(now=NOW + timedelta(minutes=1))

    assert result is not None
    message = deserialize_raw_capture_message(broker.messages[0])
    assert isinstance(message, RawCaptureMessageV3)
    assert message.captured_at == NOW


def test_nonfinal_pagination_stops_at_configured_cycle_bound(connection_factory) -> None:
    page = json.loads(_fixture("issues_page_1.json"))
    page["isLast"] = False
    page["nextPageToken"] = "next-page"
    raw = json.dumps(page, sort_keys=True, separators=(",", ":")).encode()
    with mock_jira([(200, {}, raw)]) as (base_url, _server):
        configuration = config(base_url).model_copy(
            update={"limits": config(base_url).limits.model_copy(update={"max_pages": 1})}
        )
        installation = jira_acquisition_installation_v1(configuration, authority_digest="d" * 64)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(jira_project_resource_v1(installation, project_id="10001"), now=NOW)
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="jira-page-bound",
        )

        first = worker.process_one(now=NOW)
        assert first is not None and first.cursor.cursor_value == "next-page"
        with pytest.raises(JiraAcquisitionError, match="page bound"):
            worker.process_one(now=NOW + timedelta(seconds=1))
