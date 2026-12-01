"""Calendar current poll/raw seam; bounded governed producer and native role state."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.google_calendar_current_authority import (
    calendar_configuration_scope_ids_v1,
    calendar_native_authority_reference_v1,
    calendar_provider_available_v1,
    google_calendar_runtime_generation_v1,
)
from fyralis.app.source_activation_google_workspace import (
    GoogleWorkspaceActivationBindingProviderV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.gmail import GmailAuthorizationModeV1
from fyralis.connectors.google_calendar import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarSelectedCalendarV1,
)
from fyralis.connectors.google_workspace.dwd import (
    GoogleWorkspaceDwdKeyReferenceV1,
    GoogleWorkspaceDwdTokenIssuerV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawDeliveryV1,
    deserialize_raw_capture_message_v2,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_source_activation_google_workspace import Issuer, State
from tests.app.test_source_onboarding_google_gmail import configuration
from tests.app.test_source_onboarding_google_workspace_services import (
    _calendar_configuration,
    _drive_configuration,
)
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.app.test_source_raw_normalizer_runtime_environment import _environment as raw_environment
from tests.connectors.test_document_source_replay import _case
from tests.connectors.test_google_calendar_custody import CALENDAR, SUBJECT
from tests.connectors.test_google_calendar_custody import (
    _configuration as calendar_fixture_configuration,
)
from tests.connectors.test_google_calendar_custody import _fixture as calendar_fixture
from tests.connectors.test_google_calendar_governed import _terminal_calendar_list_page
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    MutableClock,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def test_calendar_successor_review_rehashes_full_original_subject_calendar_template():
    template = _calendar_configuration("https://www.googleapis.com")
    subject = template.selected_subjects[0].model_copy(
        update={"selected_calendars": (template.selected_subjects[0].selected_calendars[0],)}
    )
    selected = template.model_copy(
        update={"installation_generation": 2, "enabled": True, "selected_subjects": (subject,)}
    )
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=State(),
        connect=lambda: None,
        authority=authority(),
        issuer=Issuer(),
        load_gmail=lambda: None,
        load_calendar=lambda: selected,
        load_drive=lambda: None,
        load_drive_policy=lambda: None,
        load_lifecycle=lambda *_: None,
        credential_reference="secret://synthetic/google",
        drive_subject="alice@example.com",
        directory_base_url="http://127.0.0.1:9999",
        directory_customer_id="C-fixture",
        directory_administrator_subject="alice@example.com",
        directory_max_pages=10,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="calendar-review-proof",
        gmail_template=configuration("https://gmail.googleapis.com"),
        calendar_template=template,
        drive_template=_drive_configuration("http://127.0.0.1:9999"),
    )
    expected_template = template.model_copy(update={"installation_generation": 2})
    expected = (
        "google-dwd-calendar:"
        + hashlib.sha256(
            (authority().model_dump_json() + "\n" + expected_template.model_dump_json()).encode()
        ).hexdigest()
    )
    actual, scopes = provider._review("calendar", selected)
    assert actual == expected
    assert scopes == (
        json.dumps(
            (subject.email_address, subject.selected_calendars[0].calendar_id),
            separators=(",", ":"),
        ),
    )


@pytest.mark.postgres
def test_native_calendar_poll_governed_raw_current_successor_and_restart(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    clock = MutableClock(now)
    queue = []
    with (
        mock_source(queue) as (origin, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):
        template = calendar_fixture_configuration(origin, generation=1).model_copy(
            update={
                "enabled": False,
                "authorization_mode": GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            }
        )
        selected_subject = template.selected_subjects[0].model_copy(
            update={"selected_calendars": (GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),)}
        )
        keyref = "secret://kubernetes/fyralis/google-workspace/service-account.json"
        delegated = authority(
            tenant_id=template.tenant_id,
            workspace_domain="example.invalid",
            allowed_subjects=(SUBJECT,),
            key_reference=GoogleWorkspaceDwdKeyReferenceV1(secret_id=keyref),
        )
        gmail_template = _case("gmail")[0].model_copy(
            update={
                "enabled": False,
                "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            }
        )
        gmail_settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
            authority=delegated,
            gmail=gmail_template,
            directory_customer_id="C-fixture",
            administrator_subject=SUBJECT,
            canary_item_limit=2,
            secret_namespace="fyralis",
            secret_name="google-workspace",
            secret_mount_root=tmp_path / "key",
            disabled_configuration_path=tmp_path / "gmail-reviewed.json",
            activation_directory=tmp_path / "gmail-active",
        )
        gmail_settings.secret_mount_root.mkdir(mode=0o700)
        keypath = gmail_settings.secret_mount_root / gmail_settings.secret_key
        keypath.write_text(service_account_json(private_key_pem()).get_secret_value())
        keypath.chmod(0o600)
        drive = _drive_configuration("http://127.0.0.1:9999")
        drive = drive.model_copy(
            update={
                "tenant_id": template.tenant_id,
                "root_access_ceiling": drive.root_access_ceiling.model_copy(
                    update={"tenant_id": template.tenant_id}
                ),
            }
        )
        workspace = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
            gmail=gmail_settings,
            calendar=template,
            drive=drive,
            drive_impersonation_subject=SUBJECT,
            calendar_canary_item_limit=2,
            drive_canary_item_limit=2,
            calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
            calendar_activation_directory=tmp_path / "calendar-active",
            drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
            drive_activation_directory=tmp_path / "drive-active",
        )
        config = SimpleNamespace(
            tenant_id=template.tenant_id,
            google_workspace=workspace,
            jira=None,
            github=None,
            telegram=None,
            slack_notion=None,
            machine_sources=(),
        )
        for module in (poll, raw_runtime):
            monkeypatch.setattr(
                module, "load_source_onboarding_runtime_config_v1", lambda _: config
            )

        class Objects(InMemoryRawObjectStore):
            def close(self):
                pass

        class Broker(InMemoryRawBroker):
            def close(self):
                pass

        objects, broker = Objects(), Broker()
        monkeypatch.setattr(poll, "S3RawObjectStore", lambda *_: objects)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", lambda *_, **__: broker)
        token_opener = CapturingOpener(
            [b'{"access_token":"synthetic-dwd","token_type":"Bearer","expires_in":3600}'] * 4
        )
        original_issuer = GoogleWorkspaceDwdTokenIssuerV1
        monkeypatch.setattr(
            poll,
            "GoogleWorkspaceDwdTokenIssuerV1",
            lambda *a, **kw: original_issuer(*a, opener=token_opener, **kw),
        )
        supervisors = []
        original_supervisor = poll.SourceActivationSupervisorV1

        def supervisor(*args, **kwargs):
            value = original_supervisor(*args, **kwargs)
            supervisors.append(value)
            return value

        monkeypatch.setattr(poll, "SourceActivationSupervisorV1", supervisor)
        monkeypatch.setattr(
            raw_runtime,
            "compose_concrete_raw_normalizer_role_process",
            lambda _env, **kw: kw["capabilities"].raw_normalizers(),
        )
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            conn = psycopg.connect(source_url)
            bind_tenant_session(conn, template.tenant_id)
            return conn

        with connect() as conn:
            assert conn.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=template.tenant_id)

        def approve(generation, lifecycle=None):
            configured = google_calendar_runtime_generation_v1(workspace, generation)
            artifact = configured.calendar.model_copy(
                update={"enabled": True, "selected_subjects": (selected_subject,)}
            )
            write_private_contract(
                configured.calendar_disabled_configuration_path,
                artifact.model_copy(update={"enabled": False}),
            )
            write_private_contract(
                configured.calendar_activation_directory / "google-calendar-installation.json",
                artifact,
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=template.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(secret_id=keyref),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=calendar_native_authority_reference_v1(configured),
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=calendar_configuration_scope_ids_v1(artifact),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle, artifact

        env = {
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_ACQUISITION_OWNER_ID": "calendar-current-proof",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }
        shared = dict(
            shutdown_requested=lambda: True, idle_wait=lambda: None, readiness=lambda: True
        )

        def compose_poll():
            return poll.compose_environment_source_poll_role_process(
                {**_role_environment(enabled=True), **env}, clock=clock, **shared
            )

        def compose_raw():
            return raw_runtime.compose_environment_source_raw_normalizer_role_process(
                {**raw_environment(enabled=True), **env}, now=clock.now, **shared
            )

        def capture(process):
            queue.extend(
                (200, {}, body)
                for body in (
                    calendar_fixture("acl_page.json"),
                    calendar_fixture("calendar_list_page.json"),
                    calendar_fixture("events_page.json"),
                    _terminal_calendar_list_page(),
                )
            )
            before = len(broker.messages)
            # Construction and first real worker unit are supervised per source.
            assert supervisors[-1].process_once() == 1
            assert len(broker.messages) == before + 1
            for _ in range(3):
                clock.instant += timedelta(microseconds=1)
                assert process.runtime.process_one() == 1
            assert not queue and len(broker.messages) == before + 4
            messages = [deserialize_raw_capture_message_v2(v) for v in broker.messages[before:]]
            # Only the producer's real event wrapper enters the document normalizer.
            selected_message = next(
                v
                for v in messages
                if json.loads(objects.read(v.object_key))["collection"] == "events"
            )
            body = objects.read(selected_message.object_key)
            assert selected_message.resource_kind == "google_calendar_governed_page"
            delivery = RawDeliveryV1(
                stream_name=selected_message.stream_name,
                partition=0,
                offset=before + 2,
                message=selected_message.model_dump_json().encode(),
            )
            return selected_message, body, delivery

        _lifecycle, _artifact = approve(1)
        process, registry = compose_poll(), compose_raw()
        assert len(supervisors[-1]._bindings()) == 1
        old_runner = supervisors[-1]._bindings()[0].runner
        first, body, delivery = capture(process)
        outputs = registry.resolve(delivery).normalizer(first, body, delivery)
        assert outputs and all(
            deserialize_normalized_envelope(v.payload).authority_assertion.installation_generation
            == 1
            for v in outputs
        )
        old_requests = len(requests)
        current = store.load(
            connector_installation_id=template.connector_installation_id, installation_generation=1
        )
        current.pause(installation_generation=1)
        assert supervisors[-1]._bindings() == ()
        with pytest.raises((ValueError, PermissionError)):
            registry.resolve(delivery).normalizer(first, body, delivery)
        current.disconnect(installation_generation=1)
        successor = store.start_successor(
            connector_installation_id=template.connector_installation_id, predecessor_generation=1
        )
        assert supervisors[-1]._bindings() == () and len(requests) == old_requests
        approve(2, successor)
        binding = supervisors[-1]._bindings()[0]
        assert (
            binding.lifecycle.snapshot.installation_generation == 2
            and binding.runner is not old_runner
        )
        with pytest.raises(ValueError, match="generation changed"):
            old_runner.runner.worker.workers[0].current_configuration()
        with pytest.raises(ValueError, match="configuration changed"):
            old_runner.process_once(on_initial_backfill_complete=lambda: None)
        assert len(requests) == old_requests
        with pytest.raises((ValueError, PermissionError)):
            registry.resolve(delivery).normalizer(first, body, delivery)
        fresh, fresh_body, fresh_delivery = capture(process)
        fresh_outputs = registry.resolve(fresh_delivery).normalizer(
            fresh, fresh_body, fresh_delivery
        )
        assert fresh_outputs and all(
            deserialize_normalized_envelope(v.payload).authority_assertion.installation_generation
            == 2
            for v in fresh_outputs
        )
        assert (
            len(token_opener.requests) == 1
        )  # same approved DWD subject/scopes, valid cached token
        process.close()
        restarted, restarted_registry = compose_poll(), compose_raw()
        assert supervisors[-1]._bindings()[0].lifecycle.snapshot.installation_generation == 2
        assert restarted.runtime.process_one() == 1 and len(requests) == old_requests + 4
        assert (
            restarted_registry.resolve(fresh_delivery).normalizer(fresh, fresh_body, fresh_delivery)
            == fresh_outputs
        )
        with pytest.raises((ValueError, PermissionError)):
            restarted_registry.resolve(delivery).normalizer(first, body, delivery)
        governed = supervisors[-1]._bindings()[0].runner.runner.worker.workers[0]
        active_calendar = json.loads(calendar_fixture("calendar_list_page.json"))
        active_calendar.pop("nextPageToken", None)
        active_calendar["nextSyncToken"] = "corrected-calendar-sync"
        removed_calendar = {
            "items": [{"id": CALENDAR, "etag": "removed-calendar", "deleted": True}],
            "nextSyncToken": "removed-calendar-sync",
        }
        assert calendar_provider_available_v1(
            connect, governed.configuration, subject=SUBJECT, calendar_id=CALENDAR
        )
        for response, available in ((removed_calendar, False), (active_calendar, True)):
            clock.instant += timedelta(minutes=5, seconds=1)
            # Independent completed collection due-times order ACL, events, calendarList.
            queue.extend(
                (200, {}, payload)
                for payload in (
                    calendar_fixture("acl_page.json"),
                    calendar_fixture("events_page.json"),
                    json.dumps(response).encode(),
                )
            )
            for _ in range(3):
                assert governed.process_one(now=clock.now()) is not None
                clock.instant += timedelta(microseconds=1)
            assert not queue
            assert (
                calendar_provider_available_v1(
                    connect, governed.configuration, subject=SUBJECT, calendar_id=CALENDAR
                )
                is available
            )
            assert supervisors[-1]._bindings()[0].lifecycle.snapshot.state.value in {
                "active",
                "healthy",
            }
        restarted.close()
