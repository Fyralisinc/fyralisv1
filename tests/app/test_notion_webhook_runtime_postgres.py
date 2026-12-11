"""Actual optional runtime factory, protected approval and public nonce ingress."""

import base64
import http.client
import json
import socket
import threading
from urllib.parse import urlsplit

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_webhook_configuration import NotionWebhookRuntimeConfigV1
from fyralis.app.notion_webhook_runtime import compose_notion_webhook_runtime_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.webhook_ingress import (
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)
from fyralis.connectors.runtime import InMemoryRawObjectStore, PostgresAcquisitionState
from tests.app.test_source_activation_notion import _artifact
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    OTHER,
    PAGE,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    payload,
    signed,
)
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_actual_optional_factory_bootstrap_public_callbacks_and_reviewed_custody(
    tmp_path, monkeypatch
):
    settings = configuration(tmp_path)
    signing = tmp_path / "webhook-signing"
    signing.mkdir(mode=0o700)
    target = KubernetesSecretTargetV1(
        settings.notion_token.secret_namespace, "notion-webhook-signing", "verification_token"
    )
    options = NotionWebhookRuntimeConfigV1(
        state_directory=tmp_path / "webhook-state", secret_target=target, secret_mount_root=signing
    )
    configured = settings.model_copy(update={"notion_webhook": options})
    initial = _artifact()
    page = initial.selected_pages[0].model_copy(update={"page_id": PAGE})
    artifact = initial.model_copy(
        update={
            "installation_generation": settings.installation_generation,
            "expected_workspace_identity": WORKSPACE,
            "allowed_page_ids": frozenset({PAGE}),
            "selected_pages": (page,),
        }
    )
    active_path = settings.activation_directory / "notion-installation.json"
    approved_path = settings.disabled_configuration_directory / "notion-installation.json"
    write_private_contract(active_path, artifact)
    write_private_contract(approved_path, artifact.model_copy(update={"enabled": False}))
    tenant, generation = str(artifact.tenant_id), artifact.installation_generation
    oauth = settings.notion_token.target()
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{oauth.namespace}/{oauth.secret_name}/{oauth.secret_key}"
    )
    objects = InMemoryRawObjectStore()
    writes = []

    def patch(*, target, merge_patch):
        writes.append(target)
        path = signing / target.secret_key
        path.write_bytes(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))
        path.chmod(0o600)

    def forbidden_operator():
        pytest.fail("public callback invoked an operator method")

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, tenant)
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=generation,
            canary_item_limit=1,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation, secret_reference=reference
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference=WORKSPACE
        )
        lifecycle.record_scope_selected(installation_generation=generation, scope_ids=(PAGE,))
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)

        from datetime import UTC, datetime, timedelta

        from fyralis.app.notion_installation_authority import notion_authority_digest_v1
        from fyralis.connectors.notion.governed import (
            notion_acquisition_installation_v1,
            notion_selected_page_resources_v1,
        )
        from fyralis.connectors.notion.types import NotionInstallationAuthorityV1

        grant = NotionInstallationAuthorityV1(
            enabled=True,
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            workspace_id=artifact.expected_workspace_identity,
            selected_pages=artifact.selected_pages,
        )
        state = PostgresAcquisitionState(connect)
        installation = notion_acquisition_installation_v1(
            grant,
            authority_digest=notion_authority_digest_v1(grant),
            credential_reference=reference.secret_id,
        )
        observed = datetime.now(UTC)
        state.register_installation(installation, now=observed)
        resources = notion_selected_page_resources_v1(installation, authority=grant)
        for resource in resources:
            state.register_resource(resource, now=observed + timedelta(minutes=5))
        metadata = next(r for r in resources if r.resource_id.endswith("/metadata"))

        def compose(
            config=configured,
            *,
            origin="https://callbacks.example.test",
            operator=forbidden_operator,
            tenant_id=tenant,
        ):
            return compose_notion_webhook_runtime_v1(
                configuration=config,
                tenant_id=tenant_id,
                origin=origin,
                store=store,
                require_operator=operator,
                patch_secret=patch,
                objects=objects,
                acquisition_state=PostgresAcquisitionState(connect),
            )

        assert compose(settings) is None  # Optional default preserves existing onboarding.
        unavailable = compose(origin="http://localhost:8790", operator=lambda: None)
        assert unavailable.public_base_url is None
        with pytest.raises(ValueError, match="unavailable"):
            unavailable.setup.begin()
        assert compose(origin="https://10.1.2.3").public_base_url is None
        ui = compose(operator=lambda: None)
        url = ui.setup.begin()
        public = compose()
        app = WebhookIngressV1(
            [WebhookRouteBindingV1("/webhooks/notion/setup/", public.handle, nonce_suffix=True)]
        )
        server = build_webhook_ingress_server_v1(app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        path = urlsplit(url.get_secret_value()).path

        def post(body, *, signature=None, route=path, truncated=False):
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            try:
                headers = {"Content-Type": "application/json"}
                if truncated:
                    headers["Content-Length"] = str(len(body) + 1)
                if signature is not None:
                    headers["X-Notion-Signature"] = signature
                client.request("POST", route, body=body, headers=headers)
                if truncated:
                    client.sock.shutdown(socket.SHUT_WR)
                response = client.getresponse()
                assert response.read() == (
                    b"incomplete request body; resend the complete request\n" if truncated else b""
                )
                return response.status
            finally:
                client.close()

        try:
            verification = json.dumps({"verification_token": TOKEN.get_secret_value()}).encode()
            for route in (
                path + "/extra",
                path + "?nonce=x",
                "/webhooks/notion/setup/",
                path + "%2Fextra",
            ):
                assert post(verification, route=route) == 404
            assert post(verification) == 200 and len(writes) == 1
            _value, fingerprint = ui.setup.candidate()
            assert ui.setup.reveal_candidate_token(expected_candidate_digest=fingerprint) == TOKEN
            ui.setup.confirm_provider_verified(expected_candidate_digest=fingerprint)
            candidate_probe = payload()
            candidate_probe["entity"]["id"] = OTHER
            candidate_probe["data"] = {
                "parent": {"id": "untrusted"},
                "content": "not an entity grant",
            }
            probe = json.dumps(candidate_probe).encode()
            assert post(probe, signature="sha256=" + "0" * 64) == 503
            assert post(probe, signature=signed(probe)) == 200
            _value, fingerprint = ui.setup.candidate()
            ui.setup.review_probe(expected_candidate_digest=fingerprint)
            assert ui.setup.configured_pins() == (INTEGRATION, SUBSCRIPTION)
            probe = json.dumps(payload()).encode()
            before = state.cursor(installation, metadata)
            assert post(probe, signature=signed(probe), truncated=True) == 400
            assert objects.write_count == 0
            assert state.cursor(installation, metadata) == before
            assert post(probe, signature=signed(probe)) == 200
            assert objects.write_count == 1
            assert state.cursor(installation, metadata).next_eligible_at <= datetime.now(UTC)
            assert state.cursor(installation, metadata).cursor_version == 0
            assert post(probe, signature=signed(probe)) == 200 and objects.write_count == 1
            (signing / target.secret_key).write_bytes(b"")
            assert post(probe, signature=signed(probe)) == 503
            (signing / target.secret_key).write_text(TOKEN.get_secret_value())
            assert post(probe, signature=signed(probe)) == 200
            # Exercise the deployed environment composition too: real shared config/native
            # store/factory/nonce router, with only external transports replaced by fixtures.
            from psycopg.conninfo import make_conninfo

            from fyralis.app import source_webhook_runtime_environment as environment_module
            from tests.app.test_source_onboarding_runtime import _parse
            from tests.app.test_source_webhook_runtime_environment import _environment

            full = _parse(
                {
                    "tenant_id": tenant,
                    "origin": "https://callbacks.example.test",
                    "slack_notion": configured.model_dump(mode="json"),
                }
            )
            config_path = tmp_path / "source-onboarding.json"
            write_private_contract(config_path, full)
            built = []

            def build(application, **_kwargs):
                result = build_webhook_ingress_server_v1(application)
                built.append(result)
                return result

            class Broker:
                def __init__(self, *_args, **_kwargs):
                    pass

                def publish_confirmed(self, **_kwargs):
                    pytest.fail("Notion audit signal published to Kafka")

                def close(self):
                    pass

            monkeypatch.setattr(environment_module, "build_webhook_ingress_server_v1", build)
            monkeypatch.setattr(environment_module, "_object_configuration", lambda _: object())
            monkeypatch.setattr(environment_module, "_kafka_configuration", lambda _: object())
            monkeypatch.setattr(environment_module, "S3RawObjectStore", lambda _: objects)
            monkeypatch.setattr(objects, "close", lambda: None, raising=False)
            monkeypatch.setattr(environment_module, "KafkaConfirmedPublisher", Broker)
            environment = {
                **_environment(),
                "FYRALIS_DATABASE_URL": make_conninfo(
                    dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
                ),
                "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
                "FYRALIS_WEBHOOK_LISTEN_HOST": "127.0.0.1",
            }
            process = environment_module.compose_environment_source_webhook_role_process(
                environment,
                now=lambda: datetime.now(UTC),
                shutdown_requested=lambda: True,
                readiness=lambda: True,
            )
            environment_server = built[0]
            environment_thread = threading.Thread(
                target=environment_server.serve_forever, daemon=True
            )
            environment_thread.start()
            try:
                client = http.client.HTTPConnection(
                    "127.0.0.1", environment_server.server_port, timeout=10
                )
                client.request(
                    "POST", path, body=probe, headers={"X-Notion-Signature": signed(probe)}
                )
                response = client.getresponse()
                assert response.status == 200 and response.read() == b""
                client.close()
                assert objects.write_count == 1
            finally:
                environment_server.shutdown()
                environment_thread.join(timeout=2)
                process.close()

            # Wrong tenant and changed protected approval cannot borrow native approval.
            with pytest.raises(PermissionError):
                compose(operator=lambda: None, tenant_id="foreign-tenant").setup.begin()
            approved_path.unlink()
            write_private_contract(
                approved_path,
                artifact.model_copy(update={"enabled": False, "allowed_page_ids": frozenset()}),
            )
            assert post(probe, signature=signed(probe)) == 503 and objects.write_count == 1
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        assert (
            store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
