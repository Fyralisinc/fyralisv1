"""Current Gmail poll/raw composition; native lifecycle and synthetic DWD token boundary."""

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.google_gmail_current_authority import (
    gmail_native_authority_reference_v1,
    google_gmail_runtime_generation_v1,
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
from fyralis.connectors.gmail import GmailAuthorizationModeV1, GmailMailboxV1
from fyralis.connectors.google_workspace.dwd import (
    GoogleWorkspaceDwdKeyReferenceV1,
    GoogleWorkspaceDwdTokenIssuerV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore, RawDeliveryV1
from fyralis.foundation import FrozenClock
from tests.app.test_source_activation_google_workspace import Issuer, State
from tests.app.test_source_onboarding_google_gmail import configuration
from tests.app.test_source_onboarding_google_workspace_services import (
    _calendar_configuration,
    _drive_configuration,
)
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.app.test_source_raw_normalizer_runtime_environment import _environment as raw_environment
from tests.connectors.test_document_source_replay import _case
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.deployment.test_database_access_postgres import _disposable_database


def test_successor_review_rehashes_full_original_gmail_template():
    template = configuration("https://gmail.googleapis.com").model_copy(
        update={"query": None, "label_ids": ()}
    )
    enabled = template.model_copy(
        update={
            "installation_generation": 2,
            "selected_mailboxes": (template.selected_mailboxes[0],),
            "enabled": True,
        }
    )
    provider = GoogleWorkspaceActivationBindingProviderV1(
        state=State(),
        connect=lambda: None,
        authority=authority(),
        issuer=Issuer(),
        load_gmail=lambda: enabled,
        load_calendar=lambda: None,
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
        owner_id="review-proof",
        gmail_template=template,
        calendar_template=_calendar_configuration("https://www.googleapis.com"),
        drive_template=_drive_configuration("http://127.0.0.1:9999"),
    )
    expected_template = template.model_copy(update={"installation_generation": 2})
    expected = (
        "google-dwd-gmail:"
        + hashlib.sha256(
            (authority().model_dump_json() + "\n" + expected_template.model_dump_json()).encode()
        ).hexdigest()
    )
    actual, scopes = provider._review("gmail", enabled)
    assert actual == expected
    assert scopes == (template.selected_mailboxes[0].email_address,)
    # The reviewed hash uses the full trusted template, not a hash of the narrowed selection.
    assert (
        actual
        != "google-dwd-gmail:"
        + hashlib.sha256(
            (
                authority().model_dump_json()
                + "\n"
                + enabled.model_copy(update={"enabled": False}).model_dump_json()
            ).encode()
        ).hexdigest()
    )


@pytest.mark.postgres
def test_native_poll_and_raw_use_only_current_reviewed_gmail_successor(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    base, raw, original_message, _ = _case("gmail")
    other = GmailMailboxV1(
        email_address="other@example.invalid", owner_principal_id="fixture-other"
    )
    template = base.model_copy(
        update={
            "installation_generation": 1,
            "enabled": False,
            "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
            "selected_mailboxes": tuple(
                sorted((*base.selected_mailboxes, other), key=lambda m: m.email_address)
            ),
            "query": None,
            "label_ids": (),
        }
    )
    selected = base.selected_mailboxes
    keyref = "secret://kubernetes/fyralis/google-workspace/service-account.json"
    delegated = authority(
        tenant_id=base.tenant_id,
        workspace_domain="example.invalid",
        allowed_subjects=tuple(m.email_address for m in template.selected_mailboxes),
        key_reference=GoogleWorkspaceDwdKeyReferenceV1(secret_id=keyref),
    )
    settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=delegated,
        gmail=template,
        directory_customer_id="C-fixture",
        administrator_subject="operator@example.invalid",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=tmp_path / "key",
        disabled_configuration_path=tmp_path / "reviewed.json",
        activation_directory=tmp_path / "active",
    )
    settings.secret_mount_root.mkdir(mode=0o700)
    keypath = settings.secret_mount_root / settings.secret_key
    keypath.write_text(service_account_json(private_key_pem()).get_secret_value())
    keypath.chmod(0o600)
    workspace = SimpleNamespace(
        gmail=settings,
        calendar_activation_directory=tmp_path / "calendar",
        drive_activation_directory=tmp_path / "drive",
        drive_impersonation_subject="operator@example.invalid",
        calendar=_calendar_configuration("https://www.googleapis.com"),
        drive=_drive_configuration("http://127.0.0.1:9999"),
    )
    config = SimpleNamespace(
        tenant_id=base.tenant_id,
        google_workspace=workspace,
        jira=None,
        github=None,
        telegram=None,
        slack_notion=None,
        machine_sources=(),
    )
    for module in (poll, raw_runtime):
        monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda _: config)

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
    # This pre-existing test covers factory/current-loader registration, not provider acquisition.
    # Actual governed HTTP outage/recovery is proved separately under the same native role.
    monkeypatch.setattr(
        "fyralis.connectors.gmail.governed.GmailGovernedAcquisitionWorker.process_one",
        lambda self, **kw: None,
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
        lambda _env, **kwargs: kwargs["capabilities"].raw_normalizers(),
    )
    with _disposable_database() as (dsn, roles, passwords):
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            conn = psycopg.connect(source_url)
            bind_tenant_session(conn, base.tenant_id)
            return conn

        with connect() as conn:
            assert conn.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=base.tenant_id)

        def approve(generation, lifecycle=None):
            current_settings = google_gmail_runtime_generation_v1(settings, generation)
            artifact = current_settings.gmail.model_copy(
                update={"enabled": True, "selected_mailboxes": selected}
            )
            write_private_contract(
                current_settings.disabled_configuration_path,
                artifact.model_copy(update={"enabled": False}),
            )
            write_private_contract(
                current_settings.activation_directory / "gmail-installation.json", artifact
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=base.connector_installation_id,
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
                authority_reference=gmail_native_authority_reference_v1(current_settings),
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(m.email_address for m in selected),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle, artifact

        transport = {
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_ACQUISITION_OWNER_ID": "gmail-current-proof",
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
                {**_role_environment(enabled=True), **transport}, clock=FrozenClock(now), **shared
            )

        def compose_raw():
            return raw_runtime.compose_environment_source_raw_normalizer_role_process(
                {**raw_environment(enabled=True), **transport}, now=lambda: now, **shared
            )

        def normalize(registry, generation):
            payload = json.loads(raw)
            payload["installation_generation"] = generation
            body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            message = original_message.model_copy(
                update={
                    "installation_generation": generation,
                    "capture_id": str(generation) * 32,
                    "object_content_digest": hashlib.sha256(body).hexdigest(),
                    "object_content_length": len(body),
                }
            )
            delivery = RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=generation,
                message=message.model_dump_json().encode(),
            )
            return registry.resolve(delivery).normalizer(message, body, delivery)

        lifecycle, _first = approve(1)
        process, registry = compose_poll(), compose_raw()
        bindings = supervisors[-1]._bindings()
        assert len(bindings) == 1 and bindings[0].lifecycle.snapshot.installation_generation == 1
        old_runner = bindings[0].runner
        assert not token_opener.requests
        assert supervisors[-1].process_once() == 1
        assert normalize(registry, 1)[0].stream_name == "fyralis.v1.normalized.gmail"
        assert len(token_opener.requests) == 1
        lifecycle = store.load(
            connector_installation_id=base.connector_installation_id, installation_generation=1
        )
        lifecycle.pause(installation_generation=1)
        assert supervisors[-1]._bindings() == ()
        with pytest.raises((ValueError, PermissionError)):
            normalize(registry, 1)
        lifecycle.disconnect(installation_generation=1)
        successor = store.start_successor(
            connector_installation_id=base.connector_installation_id, predecessor_generation=1
        )
        # Floor artifacts remain intact: SETUP must not silently reactivate them.
        assert supervisors[-1]._bindings() == ()
        with pytest.raises((ValueError, PermissionError)):
            normalize(registry, 1)
        assert len(token_opener.requests) == 1
        approve(2, successor)
        bindings = supervisors[-1]._bindings()
        assert len(bindings) == 1 and bindings[0].lifecycle.snapshot.installation_generation == 2
        assert bindings[0].runner is not old_runner
        # The DWD subject/scopes remain unchanged, so its still-valid token can be
        # reused. Native generation authority is checked separately on every read.
        assert len(token_opener.requests) == 1
        with pytest.raises(ValueError, match="generation changed"):
            old_runner.runner.worker.workers[0].current_configuration()
        with pytest.raises((ValueError, PermissionError)):
            normalize(registry, 1)
        assert supervisors[-1].process_once() == 1
        outputs = normalize(registry, 2)
        assert outputs[0].stream_name == "fyralis.v1.normalized.gmail"
        with connect() as conn:
            assert conn.execute(
                "SELECT installation_generation FROM connector_runtime.ingestion_installations "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (base.tenant_id, base.source_instance_id),
            ).fetchone() == (2,)
            assert conn.execute(
                "SELECT DISTINCT installation_generation "
                "FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s "
                "AND installation_generation=2 AND enabled",
                (base.tenant_id, base.source_instance_id),
            ).fetchall() == [(2,)]
        process.close()
        restarted, new_registry = compose_poll(), compose_raw()
        assert supervisors[-1]._bindings()[0].lifecycle.snapshot.installation_generation == 2
        assert normalize(new_registry, 2) == outputs
        with pytest.raises((ValueError, PermissionError)):
            normalize(new_registry, 1)
        assert not broker.messages and objects.write_count == 0
        restarted.close()
