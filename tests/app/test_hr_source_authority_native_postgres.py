"""Exact nonowner roles, actual source SDK, native custody/current authority fences."""

from __future__ import annotations

from datetime import UTC, datetime

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.hr_source_authority import (
    HRSourceAuthorizationProjectorV1,
    current_hr_authority_v1,
)
from fyralis.app.source_activation_ashby import (
    AshbyActivationBindingProviderV1,
    PersistedAshbyRawNormalizerV1,
)
from fyralis.app.source_activation_hibob import (
    HiBobActivationBindingProviderV1,
    PersistedHiBobRawNormalizerV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_figma_grafana_sdk_native_transport_postgres import (
    HttpOpener,
    activate,
    source_connection,
)
from tests.connectors.test_ashby_native import RAW
from tests.connectors.test_ashby_native import VERSIONS as ASHBY_VERSIONS
from tests.connectors.test_ashby_native import authority as ashby_authority
from tests.connectors.test_hibob_native import METADATA, PEOPLE
from tests.connectors.test_hibob_native import VERSIONS as HIBOB_VERSIONS
from tests.connectors.test_hibob_native import authority as hibob_authority
from tests.deployment.test_database_access_postgres import _disposable_database

NOW = datetime(2026, 11, 17, tzinfo=UTC)


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_exact_role_native_hr_capture_current_authority_and_pause_fence(source, monkeypatch):
    import fyralis.connectors.http as http
    from fyralis.connectors.ashby import native as ashby_native
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1

    configuration = (
        ashby_authority(enabled=True) if source == "ashby" else hibob_authority(enabled=True)
    )
    if source == "ashby":
        configuration = configuration.model_copy(
            update={"credential_reference": "secret://synthetic/source-runtime"}
        )
    responses = (
        [(200, {"Ashby-Version": configuration.api_version}, RAW)]
        if source == "ashby"
        else [(200, {}, METADATA), (200, {}, PEOPLE)]
    )
    opener = HttpOpener(responses)
    monkeypatch.setattr(
        ashby_native if source == "ashby" else http, "build_opener", lambda *_: opener
    )
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, configuration.tenant_id)

        def authority_connect():
            connection = psycopg.connect(
                dsn,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            )
            bind_tenant_session(connection, configuration.tenant_id)
            assert connection.info.transaction_status.name == "IDLE"
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=configuration.tenant_id)
        lifecycle = activate(
            store,
            configuration,
            f"organization:{configuration.organization_id}"
            if source == "ashby"
            else (
                f"company:{configuration.company_id}:service-user:{configuration.service_user_id}"
            ),
            ("jobs:read",) if source == "ashby" else hibob_reviewed_scope_ids_v1(configuration),
        )
        state = PostgresAcquisitionState(connect)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        values = dict(
            state=state,
            load_enabled=lambda: configuration,
            load_lifecycle=lambda _: lifecycle,
            resolve_credential=lambda _: SecretStr("synthetic-token"),
            objects=objects,
            reader=objects,
            broker=broker,
            owner_id="hr-native-worker",
            now=lambda: NOW,
        )
        if source == "hibob":
            values["expected_secret_reference"] = "secret://synthetic/source-runtime"
        provider = (
            AshbyActivationBindingProviderV1
            if source == "ashby"
            else HiBobActivationBindingProviderV1
        )(**values)
        runner = provider()[0].runner
        complete = []
        for _ in range(1 if source == "ashby" else 2):
            runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert complete == [True]
        message = deserialize_raw_capture_message_v3(broker.messages[-1])
        normalizer = (
            PersistedAshbyRawNormalizerV1 if source == "ashby" else PersistedHiBobRawNormalizerV1
        )(
            state=state,
            load_authority=lambda: configuration,
            producer_versions=ASHBY_VERSIONS if source == "ashby" else HIBOB_VERSIONS,
        )
        output = normalizer(
            message,
            objects.read(message.object_key),
            RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=len(broker.messages) - 1,
                message=broker.messages[-1],
            ),
        )
        trusted = current_hr_authority_v1(authority_connect, configuration)
        envelope = deserialize_normalized_envelope(output[0].payload)
        HRSourceAuthorizationProjectorV1(authority_connect, lambda: configuration).observe(
            envelope, trusted
        )
        assert len(opener.requests) == (1 if source == "ashby" else 2)
        with authority_connect() as connection:
            assert connection.execute(
                "SELECT active FROM ingestion.installation_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone() == (True,)
        state.set_paused(
            configuration.acquisition_installation(),
            paused=True,
            now=NOW,
            operator_id="native-test",
            reason="exact pause proof",
        )
        with pytest.raises(PermissionError, match="current native approval"):
            current_hr_authority_v1(authority_connect, configuration)


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["ashby", "hibob"])
@pytest.mark.parametrize("public", [False, True])
def test_hr_native_http_minimal_authority_cold_selection_actual_body_canary_and_activation(
    source, public, tmp_path, monkeypatch
):
    import base64
    import json
    from urllib.parse import urlencode

    import fyralis.connectors.http as http
    from fyralis.app.hr_source_authority import load_current_hr_configuration_v1
    from fyralis.app.source_onboarding_machine_runtime import (
        AshbySourceOnboardingRuntimeConfigV1,
        HiBobSourceOnboardingRuntimeConfigV1,
        MachineOnboardingRawCustodyV1,
        compose_machine_source_onboarding_runtime_v1,
    )
    from fyralis.connectors.ashby import native as ashby_native
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1

    origin = "https://sources.example.test" if public else "https://localhost:8790"
    common = dict(
        source_instance_id=f"{source}:test",
        connector_installation_id=f"{source}-test",
        installation_generation=1,
        canary_item_limit=1,
        secret_namespace="qualification",
        secret_name=f"{source}-token",
        secret_mount_root=tmp_path / "mount",
        artifact_directory=tmp_path / "artifacts",
        required_compartments=frozenset({"private"}),
        operator_id="operator",
        webhook_secret_namespace="qualification",
        webhook_secret_name=f"{source}-webhook",
        webhook_secret_mount_root=tmp_path / "webhook",
    )
    config = (
        AshbySourceOnboardingRuntimeConfigV1(**common, cycle_id="a" * 32)
        if source == "ashby"
        else HiBobSourceOnboardingRuntimeConfigV1(
            **common, run_id="http-hr", native_credential_reference="secret-ref:hibob/test"
        )
    )
    config.secret_mount_root.mkdir()
    config.webhook_secret_mount_root.mkdir()
    inventory = json.dumps(
        {"employees": [{"/root/id": {"value": i}} for i in ("101", "102")]}
    ).encode()
    sampled_people = json.dumps(
        {
            "employees": [
                person
                for person in json.loads(PEOPLE)["employees"]
                if person["/root/id"]["value"] == "101"
            ]
        }
    ).encode()
    responses = (
        [
            (200, {"Ashby-Version": "2026-01-01"}, body)
            for body in (
                RAW,
                json.dumps({**json.loads(RAW), "results": []}).encode(),
                RAW,
                RAW,
                RAW,
                RAW,
            )
        ]
        if source == "ashby"
        else [(200, {}, METADATA), (200, {}, inventory)] * 2
        + [
            (200, {}, METADATA),
            (200, {}, b'{"employees":[]}'),
            (200, {}, METADATA),
            (200, {}, sampled_people),
            (200, {}, METADATA),
            (200, {}, sampled_people),
        ]
    )
    if source == "ashby":
        responses += [(200, {"Ashby-Version": "2026-01-01"}, RAW)] * 2
    else:
        responses += [(200, {}, METADATA), (200, {}, inventory)] * 2 + [
            (200, {}, METADATA),
            (200, {}, sampled_people),
        ]
    opener = HttpOpener(responses)
    monkeypatch.setattr(
        ashby_native if source == "ashby" else http, "build_opener", lambda *_: opener
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    raw = MachineOnboardingRawCustodyV1(objects=objects, reader=objects, broker=broker)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, "tenant-hr-http")
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-hr-http")

        def patch(*, target, merge_patch):
            mount = (
                config.secret_mount_root
                if target.secret_name == config.secret_name
                else config.webhook_secret_mount_root
            )
            (mount / target.secret_key).write_bytes(
                base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
            )

        def compose():
            return compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-hr-http",
                origin=origin,
                store=store,
                raw_custody=raw,
                patch_secret=patch,
            )

        app = compose()
        initial_page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert (b'name="auxiliary_credential"' in initial_page.body) == public
        if source == "ashby":
            assert b"Jobs Read (jobsRead)" in initial_page.body
            assert b"2026-01-01" in initial_page.body
            assert b"Confidential jobs require" in initial_page.body
            if public:
                assert b"activate bounded polling first" in initial_page.body
                assert b"preactivation signed pings are rejected" in initial_page.body
        else:
            assert b"Sensitive fields requiring Edit" in initial_page.body
            assert b"Employed-only audience restriction" in initial_page.body
            if public:
                assert b"initial Ping test is accepted before activation" in initial_page.body

        def post(path, generation=1, **fields):
            return app.mounted_app.handle(
                "POST",
                path,
                {
                    "origin": origin,
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode(
                    dict(csrf_token="csrf", generation=generation, **fields), doseq=True
                ).encode(),
                csrf_token="csrf",
            )

        fields = dict(credential="synthetic-token")
        if public:
            fields["auxiliary_credential"] = "synthetic-webhook"
        if source == "ashby":
            fields["organization_id"] = "org-attested"
            confirmation = "organization_authority_confirmed"
        else:
            fields.update(company_id="123", service_user_id="888")
            confirmation = "company_audience_confirmed"
        missing = post("/credentials", **fields)
        assert missing.status == 400 and confirmation.encode() in missing.body
        assert not opener.requests
        assert post("/credentials", **fields, **{confirmation: "yes"}).status == 303
        calls = len(opener.requests)
        app = compose()
        assert len(opener.requests) == calls
        assert post("/selection", resource_id="unreviewed").status == 400
        if source == "hibob":
            identity_only = post(
                "/selection", resource_id=("employees:all-discovered", "field:root.id")
            )
            assert (
                identity_only.status == 400 and b"substantive employee field" in identity_only.body
            )
            assert not config.artifact_paths()[1].exists()
        scopes = (
            ("jobs:read",)
            if source == "ashby"
            else (
                "employees:all-discovered",
                "field:root.firstName",
                "field:root.id",
                "field:work.department",
            )
        )
        assert post("/selection", resource_id=scopes).status == 303
        disabled = (
            ashby_native.AshbyAuthorityV1
            if source == "ashby"
            else __import__(
                "fyralis.connectors.hibob.native", fromlist=["HiBobInstallationV1"]
            ).HiBobInstallationV1
        ).model_validate_json(config.artifact_paths()[1].read_bytes())
        if source == "ashby":
            assert (
                disabled.organization_attestation_reference
                == "attestation:source-onboarding/operator"
            )
        else:
            assert hibob_reviewed_scope_ids_v1(disabled) == scopes
        app = compose()
        calls = len(opener.requests)
        empty = post("/canary")
        assert empty.status == 400 and b"No verified HR body" in empty.body
        assert objects.write_count == broker.publish_count == 0
        assert post("/canary").status == 303
        assert len(opener.requests) > calls
        assert objects.write_count == broker.publish_count == 0
        from fyralis.app.source_onboarding_hr_canary import HRPreviewCanaryReceiptV1

        first_receipt = HRPreviewCanaryReceiptV1.model_validate_json(
            config.artifact_paths()[3].read_bytes()
        )
        tampered_raw = next((first_receipt.review_root / "raw").glob("*.json"))
        tampered_raw.write_bytes(b"{}")
        app = compose()
        assert post("/ready").status == 400
        assert post("/activate").status == 400
        assert post("/repeat-canary").status == 303
        assert post("/ready").status == 303
        assert post("/activate").status == 303
        assert tampered_raw.read_bytes() == b"{}"
        calls = len(opener.requests)
        app = compose()
        assert len(opener.requests) == calls
        connected = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert connected.status == 200
        if public:
            assert b"Provider events after activation" in connected.body
            assert f"{origin}/webhooks/{source}".encode() in connected.body
            assert b"Open official provider event setup" in connected.body
        else:
            assert b"Public provider setup is deferred" in connected.body
            assert b"bounded polling" in connected.body
        enabled = load_current_hr_configuration_v1(config, store=store, tenant_id="tenant-hr-http")
        assert enabled.enabled
        if not public:
            local_verifier = (
                config.webhook_secret_mount_root / config.webhook_secret_key
            ).read_bytes()
            assert len(local_verifier) >= 48
            assert local_verifier not in initial_page.body + connected.body
        if source == "ashby" and public:
            from fyralis.app.source_ashby_webhook import AshbyWebhookWakeHandlerV1
            from tests.app.test_source_ashby_webhook import State, _raw, _request

            ping_state = State()
            ping_objects, ping_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            AshbyWebhookWakeHandlerV1(
                state=ping_state,
                load_authority=lambda: load_current_hr_configuration_v1(
                    config, store=store, tenant_id="tenant-hr-http"
                ),
                load_lifecycle=lambda authority: store.load(
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                ),
                resolve_signing_secret=lambda: SecretStr("synthetic-webhook"),
                objects=ping_objects,
                broker=ping_broker,
                now=lambda: NOW,
            )(_request(_raw("ping"), secret=b"synthetic-webhook"))
            assert ping_objects.write_count == ping_broker.publish_count == 1
            assert not ping_state.wakes
        from fyralis.connectors.runtime import TrialFileCustody

        receipt = HRPreviewCanaryReceiptV1.model_validate_json(
            config.artifact_paths()[3].read_bytes()
        )
        assert receipt.item_count == 1
        assert TrialFileCustody(receipt.review_root).read_resource_pages(source, "body")[0][1] in {
            RAW,
            sampled_people,
        }
        assert objects.write_count == broker.publish_count == 0
        # Protected pair tampering is rejected; restoring the original reviewed bytes corrects it.
        path = config.artifact_paths()[1]
        original = path.read_bytes()
        path.write_text(
            disabled.model_copy(
                update={"required_compartments": frozenset({"foreign"})}
            ).model_dump_json()
        )
        with pytest.raises(PermissionError, match="reviewed authority"):
            load_current_hr_configuration_v1(config, store=store, tenant_id="tenant-hr-http")
        path.write_bytes(original)
        assert (
            load_current_hr_configuration_v1(config, store=store, tenant_id="tenant-hr-http")
            == enabled
        )

        # Reviewed same-account successor uses the saved credential; two unknown mounts
        # cannot reach the actual SDK, and stale g1 actions cannot reactivate it.
        old_artifact = config.artifact_paths()[2].read_bytes()
        assert post("/reconnect").status == 303
        app = compose()
        before_sdk = len(opener.requests)
        for wrong in ("wrong-provider-key", "unknown-provider-key"):
            (config.secret_mount_root / config.secret_key).write_text(wrong)
            assert post("/verify-saved", generation=2).status == 202
            assert len(opener.requests) == before_sdk
        (config.secret_mount_root / config.secret_key).write_text("synthetic-token")
        app = compose()
        assert post("/verify-saved", generation=2).status == 303
        app = compose()
        assert post("/selection", generation=2, resource_id=scopes).status == 303
        for path in ("/canary", "/ready", "/activate"):
            assert post(path, generation=2).status == 303
        assert post("/activate", generation=1).status == 400
        assert config.artifact_paths()[2].read_bytes() == old_artifact
        current = load_current_hr_configuration_v1(config, store=store, tenant_id="tenant-hr-http")
        assert current.installation_generation == 2 and current.enabled
        assert len(opener.requests) == (6 if source == "ashby" else 16)
        assert objects.write_count == broker.publish_count == 0


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_hr_sdk_retry_deadline_is_durable_and_original_position_corrects(source, monkeypatch):
    from datetime import timedelta
    from functools import partial

    import fyralis.connectors.http as http
    from fyralis.app import source_activation_ashby as ashby_activation
    from fyralis.connectors.ashby import native as ashby_native
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1
    from fyralis.connectors.http import SourceHttpUnavailable

    if source == "ashby":
        configuration = ashby_authority(enabled=True).model_copy(
            update={"credential_reference": "secret://synthetic/source-runtime"}
        )
        responses = [(429, {"Retry-After": "45"}, b"{}")] * 3 + [
            (200, {"Ashby-Version": "2026-01-01"}, RAW)
        ]
        monkeypatch.setattr(
            ashby_activation,
            "AshbyClientV1",
            partial(ashby_native.AshbyClientV1, sleep=lambda _: None),
        )
    else:
        configuration = hibob_authority(enabled=True)
        configuration = configuration.model_copy(
            update={"http_limits": configuration.http_limits.model_copy(update={"max_attempts": 1})}
        )
        responses = [(200, {}, METADATA), (429, {"Retry-After": "45"}, b"{}"), (200, {}, PEOPLE)]
    opener = HttpOpener(responses)
    monkeypatch.setattr(
        ashby_native if source == "ashby" else http, "build_opener", lambda *_: opener
    )
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, configuration.tenant_id)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=configuration.tenant_id)
        lifecycle = activate(
            store,
            configuration,
            (
                f"organization:{configuration.organization_id}"
                if source == "ashby"
                else (
                    f"company:{configuration.company_id}:"
                    f"service-user:{configuration.service_user_id}"
                )
            ),
            ("jobs:read",) if source == "ashby" else hibob_reviewed_scope_ids_v1(configuration),
        )
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clock = [NOW]

        def provider():
            values = dict(
                state=PostgresAcquisitionState(connect),
                load_enabled=lambda: configuration,
                load_lifecycle=lambda _: lifecycle,
                resolve_credential=lambda _: SecretStr("synthetic-token"),
                objects=objects,
                reader=objects,
                broker=broker,
                owner_id="hr-retry-worker",
                now=lambda: clock[0],
            )
            if source == "hibob":
                values["expected_secret_reference"] = "secret://synthetic/source-runtime"
            return (
                AshbyActivationBindingProviderV1
                if source == "ashby"
                else HiBobActivationBindingProviderV1
            )(**values)

        first = provider()()[0].runner
        if source == "hibob":
            first.process_once(on_initial_backfill_complete=lambda: None)
        with pytest.raises(SourceHttpUnavailable) as unavailable:
            first.process_once(on_initial_backfill_complete=lambda: None)
        assert unavailable.value.retry_after_seconds == 45
        with connect() as connection:
            before = connection.execute(
                "SELECT cursor_value,cursor_version FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone()
            deadline = connection.execute(
                "SELECT next_eligible_at FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone()[0]
        assert deadline == NOW + timedelta(seconds=45)
        cold = provider()()[0].runner
        calls = len(opener.requests)
        cold.process_once(on_initial_backfill_complete=lambda: None)
        assert len(opener.requests) == calls
        clock[0] = deadline
        completed = []
        cold.process_once(on_initial_backfill_complete=lambda: completed.append(True))
        assert completed == [True]
        with connect() as connection:
            after = connection.execute(
                "SELECT cursor_value,cursor_version FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (configuration.tenant_id, configuration.source_instance_id),
            ).fetchone()
        assert before[1] == (0 if source == "ashby" else 1)
        assert after[1] == before[1] + 1
        assert objects.write_count == broker.publish_count == (1 if source == "ashby" else 2)
