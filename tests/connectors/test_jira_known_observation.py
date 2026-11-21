from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.connectors.jira import (
    JiraAcquisitionError,
    JiraGovernedAcquisitionWorker,
    JiraResourceClientV1,
    JiraRuntimeCredentialV1,
    jira_acquisition_installation_v1,
)
from fyralis.connectors.jira.governed import _page
from fyralis.connectors.jira.observation import deserialize_jira_known_issue_observation_v1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.connectors.test_jira_acquisition_runtime import config, mock_jira
from tests.connectors.test_jira_governed_acquisition import NOW, _bounded_issue_page, _fixture


def metadata():
    return (200, {}, b'{"id":"20001","fields":{"project":{"id":"10001"}}}')


def comments(ids, *, start=0, total=None):
    template = json.loads(_fixture("comments_20001_page_1.json"))["comments"][0]
    values = [{**template, "id": value} for value in ids]
    return json.dumps(
        {
            "comments": values,
            "startAt": start,
            "maxResults": 50,
            "total": len(values) if total is None else total,
        }
    ).encode()


def setup(connect, origin, *, limits=None, project=False):
    configuration = config(origin, **({"limits": limits} if limits is not None else {}))
    installation = jira_acquisition_installation_v1(configuration, authority_digest="1" * 64)
    state = PostgresAcquisitionState(connect)
    state.register_installation(installation, now=NOW)
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id="project/10001" if project else "project/10001/issue/20001",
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
        owner_id="known-issue",
    )
    return configuration, installation, state, resource, objects, broker, worker


def test_cycle_history_adopts_bare_midcycle_and_only_terminal_inventory_proves_absence(
    connection_factory,
):
    responses = [
        metadata(),
        (200, {}, comments(["30001"], total=2)),
        metadata(),
        (200, {}, comments(["30002"], start=1, total=2)),
        metadata(),
        (200, {}, comments(["30001"], total=2)),
        metadata(),
        (200, {}, comments(["30003"], start=1, total=2)),
    ]
    with mock_jira(responses) as (origin, server):
        configuration, installation, state, resource, objects, _broker, worker = setup(
            connection_factory, origin
        )
        # Replay the retired writer's real bare V3 shape as the first half of an existing cycle.
        original = worker.client._observation_page

        def bare(resource, cursor, issue_id, project_id, **facts):
            raw = facts["comments_raw"]
            return _page(
                configuration.installation_generation,
                "jira_issue_comments",
                resource.resource_id,
                cursor,
                "1",
                False,
                raw,
            )

        worker.client._observation_page = bare
        original_attest = worker._attest_comment_cycle
        worker._attest_comment_cycle = lambda page, previous, active: page
        first = worker.process_one(now=NOW)
        worker.client._observation_page = original
        worker._attest_comment_cycle = original_attest
        assert first is not None
        previous, active = state.cycle_attempt_history(installation, resource)
        assert previous == () and len(active) == 1
        # Recreate durable state/worker, retaining only original protected custody and cursor.
        worker.state = PostgresAcquisitionState(connection_factory)
        second = worker.process_one(now=NOW + timedelta(seconds=1))
        assert second is not None and second.cursor.cycle_complete
        observed = deserialize_jira_known_issue_observation_v1(
            objects.read(second.receipt.object_receipt.object_key)
        )
        assert observed.observed_comment_ids == ("30001", "30002")
        assert len(observed.receipt_references) == 1
        previous, active = state.cycle_attempt_history(installation, resource)
        assert len(previous) == 2 and active == ()
        third = worker.process_one(now=NOW + timedelta(minutes=6))
        partial = deserialize_jira_known_issue_observation_v1(
            objects.read(third.receipt.object_receipt.object_key)
        )
        assert not partial.complete and partial.prior_comment_ids == ("30001", "30002")
        assert partial.observed_comment_ids == ("30001",)

        # Publication failure after custody must resume its immutable terminal observation.
        def fail(stage):
            if stage == "custody_recorded":
                raise RuntimeError("injected-after-custody")

        worker.after_stage = fail
        with pytest.raises(RuntimeError, match="injected"):
            worker.process_one(now=NOW + timedelta(minutes=6, seconds=1))
        calls = len(server.requests)
        worker.after_stage = None
        worker.state = PostgresAcquisitionState(connection_factory)
        final = worker.process_one(now=NOW + timedelta(minutes=6, seconds=2))
        assert len(server.requests) == calls == 8
        complete = deserialize_jira_known_issue_observation_v1(
            objects.read(final.receipt.object_receipt.object_key)
        )
        assert complete.complete and complete.prior_comment_ids == ("30001", "30002")
        assert complete.observed_comment_ids == ("30001", "30003")
        assert complete.comments_body.encode() == comments(["30003"], start=1, total=2)
        assert (
            hashlib.sha256(complete.metadata_body.encode()).hexdigest()
            == hashlib.sha256(metadata()[2]).hexdigest()
        )
        assert len(state.completed_cycle_attempts(installation, resource)) == 2


@pytest.mark.parametrize("status", [403, 404])
def test_known_issue_unknown_status_seals_without_body_read_then_corrects(
    connection_factory, status
):
    with mock_jira(
        [
            metadata(),
            (200, {}, comments(["30001"])),
            (status, {}, b'{"untrusted":"not-a-deletion"}'),
            metadata(),
            (200, {}, comments(["30001"])),
        ]
    ) as (origin, server):
        _, _installation, _state, _resource, objects, _broker, worker = setup(
            connection_factory, origin
        )
        worker.process_one(now=NOW)
        unknown = worker.process_one(now=NOW + timedelta(minutes=6))
        value = deserialize_jira_known_issue_observation_v1(
            objects.read(unknown.receipt.object_receipt.object_key)
        )
        assert value.metadata_status == status and value.comments_body is None
        assert value.prior_comment_ids == ("30001",) and value.complete
        assert len(server.requests) == 3
        corrected = worker.process_one(now=NOW + timedelta(minutes=12))
        value = deserialize_jira_known_issue_observation_v1(
            objects.read(corrected.receipt.object_receipt.object_key)
        )
        assert value.metadata_status == value.comments_status == 200
        assert value.observed_comment_ids == ("30001",)
        assert len(server.requests) == 5


def test_issue_cycle_ceiling_survives_restart_before_extra_api(
    connection_factory,
):
    from fyralis.connectors.jira import JiraAcquisitionLimitsV1

    page = json.loads(_bounded_issue_page(NOW))
    page["isLast"] = False
    page["nextPageToken"] = "next"
    with mock_jira([(200, {}, json.dumps(page).encode())]) as (origin, server):
        _, installation, state, resource, objects, broker, worker = setup(
            connection_factory,
            origin,
            project=True,
            limits=JiraAcquisitionLimitsV1(max_issues=1, page_size=1),
        )
        assert worker.process_one(now=NOW) is not None
        assert any(
            item.resource_id == "project/10001/issue/20001"
            for item in state.registered_resources(installation)
        )
        worker.state = PostgresAcquisitionState(connection_factory)
        before = (objects.write_count, broker.publish_count, state.cursor(installation, resource))
        with pytest.raises(JiraAcquisitionError, match="narrower scope/window"):
            worker.process_one(now=NOW + timedelta(seconds=1))
        assert len(server.requests) == 1
        assert (
            objects.write_count,
            broker.publish_count,
            state.cursor(installation, resource),
        ) == before


def test_issue_ceiling_actionable_failure_corrects_via_native_reviewed_narrower_scope(
    connection_factory,
    tmp_path,
    monkeypatch,
):
    from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
    from fyralis.app.source_activation_jira import JiraActivationBindingProviderV1
    from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
    from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
    from fyralis.app.source_onboarding_runtime import jira_runtime_generation_v1
    from fyralis.connectors.http import SourceRuntimeCredentialV1
    from fyralis.connectors.jira import (
        JiraAcquisitionLimitsV1,
        JiraCloudTrialInstallationConfigV1,
        JiraSecretReferenceV1,
    )
    from tests.app.test_source_onboarding_jira import _discovery_responses
    from tests.app.test_source_onboarding_jira_http import _post
    from tests.app.test_source_onboarding_jira_successor import _canary_responses, _finish, _harness
    from tests.connectors.test_source_http import mock_source

    cap = _bounded_issue_page(NOW, token="more-than-review-ceiling")
    narrow = json.loads(_bounded_issue_page(NOW))
    narrow["issues"][0]["fields"]["project"].update(id="10002", key="OPS", name="Operations")
    canary = _canary_responses()
    canary[1] = (200, {}, json.dumps(narrow).encode())
    responses = [
        *_discovery_responses(),
        *_canary_responses(),
        (200, {}, cap),
        *_discovery_responses(),
        *canary,
        (200, {}, json.dumps(narrow).encode()),
    ]
    with mock_source(responses) as (origin, requests):
        runtime, store, _compose, _binding, app, *_ = _harness(
            tmp_path, connection_factory, monkeypatch, origin, initial_scope_ids=("10001", "10002")
        )
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        state = PostgresAcquisitionState(connection_factory)

        def provider(generation):
            current = jira_runtime_generation_v1(runtime.jira, generation)
            artifact = JiraCloudTrialInstallationConfigV1.model_validate_json(
                (current.activation_directory / "jira-installation.json").read_bytes()
            )
            return JiraActivationBindingProviderV1(
                state=state,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(
                    secret=SecretStr("bounded-source-token")
                ),
                record_authority=lambda a, t: PostgresJiraInstallationAuthorityStore(
                    connection_factory
                ).record(a, recorded_at=t),
                credential_reference=JiraSecretReferenceV1(
                    secret_name="jira", secret_key="credential"
                ),
                objects=objects,
                broker=broker,
                backfill_start=NOW - timedelta(days=7),
                backfill_end=NOW,
                owner_id="quota-reviewed",
                limits=JiraAcquisitionLimitsV1(max_issues=1, page_size=1),
                provider_free_base_url=origin,
                now=lambda: NOW,
            )

        original = provider(3)
        supervisor = SourceActivationSupervisorV1(original)
        assert supervisor.process_once() == 1
        calls = len(requests)
        assert supervisor.process_once() == 1
        assert len(requests) == calls and broker.publish_count == 1
        assert (
            store.load(
                connector_installation_id="jira-acme", installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        review = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
        assert review.status == 200
        assert b"/reconnect" in review.body and b"select fewer projects" in review.body
        assert b'name="csrf_token"' in review.body
        # Explicit correction uses the existing authenticated/CSRF/admin native successor route.
        assert (
            _post(app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "3")]).status
            == 303
        )
        _finish(app, 4, ("10002",))
        assert original() == ()
        assert (
            store.load(
                connector_installation_id="jira-acme", installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        corrected = provider(4)
        assert SourceActivationSupervisorV1(corrected).process_once() == 1
        assert broker.publish_count == 2 and objects.write_count == 2
        assert corrected()[0].lifecycle.snapshot.selected_scope_ids == ("10002",)
        with connection_factory() as connection:
            rows = connection.execute(
                "SELECT installation_generation,cycle_complete "
                "FROM connector_runtime.ingestion_resources "
                "WHERE resource_id='project/10002' AND lane='live' ORDER BY installation_generation"
            ).fetchall()
        assert rows == [(3, False), (4, True)]
        assert not responses


def test_provider_overremaining_issue_ceiling_rejects_before_custody(connection_factory):
    from fyralis.connectors.jira import JiraAcquisitionLimitsV1

    page = json.loads(_bounded_issue_page(NOW))
    page["issues"].append({**page["issues"][0], "id": "20002"})
    with mock_jira([(200, {}, json.dumps(page).encode())]) as (origin, server):
        _, installation, state, resource, objects, broker, worker = setup(
            connection_factory,
            origin,
            project=True,
            limits=JiraAcquisitionLimitsV1(max_issues=1, page_size=1),
        )
        with pytest.raises(JiraAcquisitionError, match="remaining cycle issue ceiling"):
            worker.process_one(now=NOW)
        assert len(server.requests) == 1
        assert objects.write_count == broker.publish_count == 0
        assert state.cursor(installation, resource).cursor_version == 0


def test_observation_wrapper_overhead_obeys_original_response_byte_ceiling(connection_factory):
    from fyralis.connectors.jira import JiraAcquisitionLimitsV1

    raw = comments(["30001"])
    raw += b" " * (1024 - len(raw))
    assert len(raw) == 1024
    with mock_jira([metadata(), (200, {}, raw)]) as (origin, server):
        _, installation, state, resource, objects, broker, worker = setup(
            connection_factory, origin, limits=JiraAcquisitionLimitsV1(max_response_bytes=1024)
        )
        with pytest.raises(ValueError, match="existing response byte ceiling"):
            worker.process_one(now=NOW)
        assert len(server.requests) == 2
        assert objects.write_count == broker.publish_count == 0
        assert state.cursor(installation, resource).cursor_version == 0


def test_backfill_zero_comment_issue_gets_live_owner_and_health_waits_for_backfill_child(
    connection_factory,
):
    from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
    from fyralis.app.source_activation_jira import JiraActivationBindingProviderV1
    from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionLifecycleV1,
        SourceConnectionStateV1,
        SourceSecretReferenceV1,
    )
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.connectors.http import SourceRuntimeCredentialV1
    from fyralis.connectors.jira import JiraSecretReferenceV1
    from tests.app.test_source_activation_jira import _artifact

    responses = [
        (200, {}, b'{"issues":[],"isLast":true}'),
        (200, {}, _bounded_issue_page(NOW - timedelta(days=1))),
        metadata(),
        (200, {}, comments([])),
        metadata(),
        (200, {}, comments([])),
    ]
    with mock_jira(responses) as (origin, server):
        artifact = _artifact().model_copy(update={"allowed_project_ids": frozenset({"10001"})})
        store = PostgresSourceConnectionStoreV1(connection_factory, tenant_id=artifact.tenant_id)
        initial = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=3,
            canary_item_limit=1,
            commit_transition=store.commit_transition,
        )
        initial.record_authorization_ready(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://jira/credential"),
        )
        initial.record_authority_verified(
            installation_generation=3, authority_reference=artifact.expected_account_id
        )
        initial.record_scope_selected(installation_generation=3, scope_ids=("10001",))
        initial.record_bounded_canary_passed(installation_generation=3, item_count=1)
        initial.record_ready(installation_generation=3)
        initial.activate(installation_generation=3)
        state = PostgresAcquisitionState(connection_factory)

        def provider():
            return JiraActivationBindingProviderV1(
                state=state,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                record_authority=lambda a, t: PostgresJiraInstallationAuthorityStore(
                    connection_factory
                ).record(a, recorded_at=t),
                credential_reference=JiraSecretReferenceV1(
                    secret_name="jira", secret_key="credential"
                ),
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
                backfill_start=NOW - timedelta(days=7),
                backfill_end=NOW,
                owner_id="backfill-completion",
                provider_free_base_url=origin,
                now=lambda: NOW,
            )

        current = provider()
        supervisor = SourceActivationSupervisorV1(current)

        def lifecycle():
            return store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=3,
            )

        assert supervisor.process_once() == 1  # LIVE project does not complete initial backfill.
        assert lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert supervisor.process_once() == 1  # BACKFILL project discovers its zero-comment issue.
        assert lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        with connection_factory() as connection:
            children = connection.execute(
                "SELECT lane,range_start,range_end FROM connector_runtime.ingestion_resources "
                "WHERE resource_id='project/10001/issue/20001' ORDER BY lane"
            ).fetchall()
        assert children == [("backfill", NOW - timedelta(days=7), NOW), ("live", None, None)]
        assert (
            supervisor.process_once() == 1
        )  # LIVE child complete does not satisfy BACKFILL child.
        assert lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert supervisor.process_once() == 1
        assert lifecycle().snapshot.state is SourceConnectionStateV1.HEALTHY
        assert len(server.requests) == 6
        # Startup natively recreates an old BACKFILL child's LIVE counterpart without raw reads.
        # The deployed audit has no such hole; this fixture covers an old registered child.
        old = AcquisitionResourceV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=3,
            resource_id="project/10001/issue/20002",
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=7),
            range_end=NOW,
        )
        installed = current()[0].runner.worker.installation
        state.register_resource(old, now=NOW)
        restarted = provider()
        assert restarted()
        adopted = state.registered_resource(
            installed, resource_id=old.resource_id, lane=AcquisitionLaneV1.LIVE
        )
        assert adopted is not None and adopted.range_start is adopted.range_end is None
        assert len(server.requests) == 6
