from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.jira import (
    JiraAccessOrExistenceUnknown,
    JiraAcquisitionError,
    JiraAuthModeV1,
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


def test_oauth_resource_client_rotates_once_after_unauthorized() -> None:
    with mock_jira(
        [
            (401, {}, b'{"message":"expired"}'),
            (200, {}, _fixture("issues_page_1.json")),
        ]
    ) as (base_url, server):
        configuration = config(
            base_url,
            account_email=None,
            auth_mode=JiraAuthModeV1.OAUTH_BEARER,
            cloud_id="cloud-a",
        )
        installation = jira_acquisition_installation_v1(configuration, authority_digest="0" * 64)
        refreshes = 0

        def refresh() -> SourceRuntimeCredentialV1:
            nonlocal refreshes
            refreshes += 1
            return SourceRuntimeCredentialV1(secret=SecretStr("rotated-token"))

        page = JiraResourceClientV1(
            configuration,
            JiraRuntimeCredentialV1(secret=SecretStr("expired-token")),
            credential_refresh=refresh,
        ).fetch(jira_project_resource_v1(installation, project_id="10001"), cursor=None)

    assert page.complete is True
    assert refreshes == 1
    assert [request["authorization"] for request in server.requests] == [
        "Bearer expired-token",
        "Bearer rotated-token",
    ]


def test_issue_custody_registers_comments_before_cursor_and_resumes(connection_factory) -> None:
    with mock_jira(
        [
            (200, {}, _fixture("issues_page_1.json")),
            (200, {}, b'{"id":"20001","fields":{"project":{"id":"10001"}}}'),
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


def _bounded_issue_page(updated: datetime, *, issue_id="20001", token=None):
    value = json.loads(_fixture("issues_page_1.json"))
    value["issues"][0]["id"] = issue_id
    value["issues"][0]["fields"]["updated"] = updated.isoformat()
    value["issues"][0]["fields"]["comment"]["total"] = 0
    value["isLast"] = token is None
    value["nextPageToken"] = token
    return json.dumps(value).encode()


def test_bounded_live_cursor_survives_custody_restart_and_keeps_equal_time_ties(
    connection_factory, monkeypatch
):
    from urllib.parse import parse_qs, urlsplit

    cutoff = NOW - timedelta(hours=1)
    updated = NOW - timedelta(minutes=1)
    pages = [
        _bounded_issue_page(updated, token="provider-page-2"),
        _bounded_issue_page(updated, issue_id="20002"),
        _bounded_issue_page(updated, issue_id="20003"),
        b'{"isLast":true,"issues":[],"nextPageToken":null}',
    ]
    with mock_jira([(200, {}, page) for page in pages]) as (base_url, server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="e" * 64)
        resource = jira_project_resource_v1(installation, project_id="10001")
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def worker():
            return JiraGovernedAcquisitionWorker(
                state=PostgresAcquisitionState(connection_factory),
                installation=installation,
                client=JiraResourceClientV1(
                    configuration,
                    JiraRuntimeCredentialV1(secret=SecretStr("synthetic")),
                    live_updated_since={"10001": cutoff},
                ),
                objects=objects,
                broker=broker,
                owner_id="bounded-jira",
            )

        # This cursor gate deliberately leases the project; zero-comment child polling is
        # exercised independently by the known-issue acquisition gates.
        acquire = PostgresAcquisitionState.acquire_next_lease
        monkeypatch.setattr(
            PostgresAcquisitionState,
            "acquire_next_lease",
            lambda self, installation, **kwargs: acquire(
                self, installation, resource_id=resource.resource_id, **kwargs
            ),
        )
        initial = worker()

        def crash(stage):
            if stage == "custody_recorded":
                raise RuntimeError("simulated custody checkpoint crash")

        initial.after_stage = crash
        with pytest.raises(RuntimeError, match="checkpoint"):
            initial.process_one(now=NOW)
        assert state.cursor(installation, resource).cursor_value is None
        resumed = worker().process_one(now=NOW + timedelta(seconds=1))
        assert resumed is not None
        cursor = json.loads(resumed.cursor.cursor_value)
        assert cursor["page"] == "provider-page-2"
        assert cursor["since"] == int(cutoff.timestamp() * 1000)
        assert cursor["maximum"] == int(updated.timestamp() * 1000)
        final = worker().process_one(now=NOW + timedelta(seconds=2))
        assert final is not None and final.cursor.cycle_complete
        assert json.loads(final.cursor.cursor_value)["since"] == int(updated.timestamp() * 1000)
        tied = worker().process_one(now=NOW + timedelta(minutes=6))
        empty = worker().process_one(now=NOW + timedelta(minutes=12))
        assert tied is not None and empty is not None
        assert empty.cursor.cursor_value == final.cursor.cursor_value
        queries = [parse_qs(urlsplit(value["path"]).query) for value in server.requests]
        assert queries[0]["jql"] == queries[1]["jql"]
        assert queries[1]["nextPageToken"] == ["provider-page-2"]
        assert (
            queries[2]["jql"]
            == queries[3]["jql"]
            == [
                f'project = "10001" AND updated >= {int(updated.timestamp() * 1000)} '
                "ORDER BY updated ASC, id ASC"
            ]
        )
        assert "nextPageToken" not in queries[2]
        assert objects.write_count == broker.publish_count == 4


def test_legacy_live_page_token_requires_explicit_paused_reset_then_completes(connection_factory):
    from urllib.parse import parse_qs, urlsplit

    from fyralis.connectors.runtime import AcquisitionStateConflict

    raw = _bounded_issue_page(NOW, token="legacy-unbounded-page")
    with mock_jira([(200, {}, raw), (200, {}, _bounded_issue_page(NOW))]) as (base_url, server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="f" * 64)
        resource = jira_project_resource_v1(installation, project_id="10001")
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic"))
            ),
            objects=objects,
            broker=broker,
            owner_id="legacy-jira",
        )
        prior = worker.process_one(now=NOW)
        worker.client = JiraResourceClientV1(
            configuration,
            JiraRuntimeCredentialV1(secret=SecretStr("synthetic")),
            live_updated_since={"10001": NOW - timedelta(days=1)},
        )
        with pytest.raises(JiraAcquisitionError, match="pause and explicitly reset"):
            worker.process_one(now=NOW + timedelta(seconds=1))
        assert len(server.requests) == 1
        with pytest.raises(AcquisitionStateConflict, match="must be paused"):
            state.reset_cursor(
                installation,
                resource,
                expected_cursor_version=1,
                cursor_value=None,
                operator_id="operator",
                reason="review bounded cutoff",
                now=NOW,
            )
        state.set_paused(
            installation, paused=True, operator_id="operator", reason="review", now=NOW
        )
        state.reset_cursor(
            installation,
            resource,
            expected_cursor_version=1,
            cursor_value=None,
            operator_id="operator",
            reason="review bounded cutoff",
            now=NOW,
        )
        state.set_paused(
            installation, paused=False, operator_id="operator", reason="resume", now=NOW
        )
        corrected = worker.process_one(now=NOW + timedelta(seconds=2))
        assert corrected is not None and corrected.cursor.cycle_complete
        assert state.capture_attempt(installation, prior.attempt.capture_id) == prior.attempt
        assert "updated >= " in parse_qs(urlsplit(server.requests[1]["path"]).query)["jql"][0]
        assert objects.write_count == broker.publish_count == 2


def test_backfill_query_preserves_exact_persisted_instants_without_timezone_rounding():
    from datetime import timezone
    from urllib.parse import parse_qs, urlsplit

    from fyralis.connectors.runtime import AcquisitionLaneV1

    start = NOW.replace(microsecond=123456).astimezone(timezone(timedelta(hours=5, minutes=45)))
    end = start + timedelta(hours=1)
    with mock_jira([(200, {}, _bounded_issue_page(start + timedelta(seconds=1)))]) as (
        base_url,
        server,
    ):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="0" * 64)
        resource = jira_project_resource_v1(
            installation,
            project_id="10001",
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=start,
            range_end=end,
        )
        page = JiraResourceClientV1(
            configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic"))
        ).fetch(resource, cursor=None)
        assert page.complete and page.next_cursor is None
        assert parse_qs(urlsplit(server.requests[0]["path"]).query)["jql"] == [
            f'project = "10001" AND updated >= {int(start.timestamp() * 1000) + 1} '
            f"AND updated < {int(end.timestamp() * 1000) + 1} ORDER BY updated ASC, id ASC"
        ]


def test_live_cutoff_rejects_older_response_then_explicit_corrected_page_completes(
    connection_factory,
):
    with mock_jira(
        [
            (200, {}, _bounded_issue_page(NOW - timedelta(days=100))),
            (200, {}, _bounded_issue_page(NOW)),
        ]
    ) as (base_url, server):
        configuration = config(base_url)
        installation = jira_acquisition_installation_v1(configuration, authority_digest="1" * 64)
        resource = jira_project_resource_v1(installation, project_id="10001")
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration,
                JiraRuntimeCredentialV1(secret=SecretStr("synthetic")),
                live_updated_since={"10001": NOW - timedelta(days=1)},
            ),
            objects=objects,
            broker=broker,
            owner_id="corrected-jira",
        )
        with pytest.raises(JiraAcquisitionError, match="escaped the live updated cutoff"):
            worker.process_one(now=NOW)
        assert state.cursor(installation, resource).cursor_version == 0
        assert objects.write_count == broker.publish_count == 0
        assert worker.process_one(now=NOW + timedelta(seconds=1)).cursor.cycle_complete
        assert objects.write_count == broker.publish_count == 1
        assert len(server.requests) == 2


@pytest.mark.parametrize(
    "parent",
    [
        {"id": "20001", "fields": {"project": {"id": "99999"}}},
        {"id": "99999", "fields": {"project": {"id": "10001"}}},
        {"id": "20001", "fields": {}},
    ],
)
def test_comment_child_checks_current_project_before_body_then_corrects(parent):
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1

    with mock_jira(
        [
            (200, {}, json.dumps(parent).encode()),
            (200, {}, b'{"id":"20001","fields":{"project":{"id":"10001"}}}'),
            (200, {}, _fixture("comments_20001_page_1.json")),
        ]
    ) as (origin, server):
        configuration = config(origin)
        resource = AcquisitionResourceV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            resource_id="project/10001/issue/20001",
            lane=AcquisitionLaneV1.LIVE,
        )
        client = JiraResourceClientV1(
            configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic"))
        )
        with pytest.raises(JiraAcquisitionError):
            client.fetch(resource, cursor=None)
        assert len(server.requests) == 1
        assert "/comment" not in server.requests[0]["path"]
        assert client.fetch(resource, cursor=None).complete
        assert len(server.requests) == 3  # Exactly one metadata + one body request on correction.
        assert "/issue/20001?fields=project" in server.requests[1]["path"]
        assert "/issue/20001/comment?" in server.requests[2]["path"]


def test_moved_comment_parent_fences_actual_source_lifecycle_before_custody(connection_factory):
    from fyralis.app.source_activation_supervisor import (
        SourceAcquisitionBindingV1,
        SourceActivationSupervisorV1,
    )
    from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1
    from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle

    with mock_jira([(200, {}, b'{"id":"20001","fields":{"project":{"id":"99999"}}}')]) as (
        origin,
        server,
    ):
        configuration = config(origin, installation_generation=3)
        lifecycle = _healthy_lifecycle(
            connection_factory,
            tenant=configuration.tenant_id,
            connector=configuration.connector_installation_id,
            scope="10001",
        )
        installation = jira_acquisition_installation_v1(configuration, authority_digest="1" * 64)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        resource = AcquisitionResourceV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=3,
            resource_id="project/10001/issue/20001",
            lane=AcquisitionLaneV1.LIVE,
        )
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        worker = JiraGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration, JiraRuntimeCredentialV1(secret=SecretStr("synthetic"))
            ),
            objects=objects,
            broker=broker,
            owner_id="parent-project-fence",
        )
        runner = GovernedNativeAcquisitionRunnerV1(worker, (lambda: False,), now=lambda: NOW)
        supervisor = SourceActivationSupervisorV1((SourceAcquisitionBindingV1(lifecycle, runner),))
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state.value == "action_required"
        assert supervisor.process_once() == 0
        assert state.cursor(installation, resource).cursor_version == 0
        assert objects.write_count == broker.publish_count == 0
        assert len(server.requests) == 1 and "/comment" not in server.requests[0]["path"]
