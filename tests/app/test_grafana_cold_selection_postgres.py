"""Native cold Grafana verification-to-selection recovery."""

import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app import source_onboarding_grafana
from fyralis.app import source_onboarding_machine_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors import GrafanaApiProfileV1, GrafanaServerIdentityV1
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_grafana_native_cold_verified_selection_correction_canary_activation(tmp_path, monkeypatch):
    state = dict(org=9, present=True, verifications=0)

    class Client:
        def __init__(self, configuration, credential):  # type: ignore[no-untyped-def]
            self.configuration = configuration
            assert configuration.enabled
            assert credential.secret.get_secret_value() == "token"

        @classmethod
        def discover_installation(cls, *, base_url, credential):  # type: ignore[no-untyped-def]
            state["verifications"] += 1
            assert base_url == "https://grafana.example"
            assert credential.secret.get_secret_value() == "token"
            return (
                GrafanaServerIdentityV1(
                    version="13.4.0",
                    organization_id=state["org"],
                    organization_name="Example",
                    major_version=13,
                    api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
                ),
                "stacks-9",
            )

        def discover_resources(self):  # type: ignore[no-untyped-def]
            return SimpleNamespace(
                server=SimpleNamespace(organization_id=state["org"]),
                folders=(SimpleNamespace(uid="folder-1", title="Ops"),),
                dashboards=(
                    (SimpleNamespace(uid="dash-1", title="Overview"),) if state["present"] else ()
                ),
                alert_rules=(),
            )

        def verify_installation(self):
            return GrafanaServerIdentityV1(
                version="13.4.0",
                organization_id=state["org"],
                organization_name="Example",
                major_version=13,
                api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
            )

        def fetch_selected_resource_page(self, *, kind, uid):
            import hashlib

            from fyralis.connectors.grafana import GrafanaRawPageV1, grafana_authority_digest_v1

            raw = json.dumps(
                {"metadata": {"name": uid}, "spec": {"title": "Selected overview"}}
            ).encode()
            return GrafanaRawPageV1(
                installation_generation=1,
                authority_digest=grafana_authority_digest_v1(self.configuration),
                kind=kind,
                resource_id=f"{kind.value}:{uid}",
                item_count=1,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )

        def fetch_annotation_page(self, scope, *, from_milliseconds, to_milliseconds):
            import hashlib

            from fyralis.connectors.grafana import (
                GrafanaRawPageKindV1,
                GrafanaRawPageV1,
                grafana_annotation_scope_resource_id_v1,
                grafana_authority_digest_v1,
            )

            raw = b"[]"
            return GrafanaRawPageV1(
                installation_generation=1,
                authority_digest=grafana_authority_digest_v1(self.configuration),
                kind=GrafanaRawPageKindV1.ANNOTATIONS,
                resource_id=grafana_annotation_scope_resource_id_v1(scope),
                window_from_milliseconds=from_milliseconds,
                window_to_milliseconds=to_milliseconds,
                item_count=0,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            )

    monkeypatch.setattr(source_onboarding_grafana, "GrafanaReadOnlyClientV1", Client)
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            c = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(c, "tenant-machine")
            return c

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-machine")
        with connect() as c:
            assert c.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
        config = runtime.GrafanaSourceOnboardingRuntimeConfigV1(
            source_instance_id="grafana:native",
            connector_installation_id="grafana-native",
            installation_generation=1,
            canary_item_limit=3,
            secret_namespace="native",
            secret_name="grafana-key",
            secret_mount_root=tmp_path / "main",
            artifact_directory=tmp_path / "artifacts",
            webhook_secret_namespace="native",
            webhook_secret_name="grafana-webhook",
            webhook_secret_mount_root=tmp_path / "aux",
            credential_variable_name="GRAFANA_TOKEN",
            webhook_signing_secret_variable_name="GRAFANA_WEBHOOK",
        )
        for mount, key in (
            (config.secret_mount_root, config.secret_key),
            (config.webhook_secret_mount_root, config.webhook_secret_key),
        ):
            mount.mkdir()
            (mount / key).write_text("initial")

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
            before = state["verifications"]
            app = runtime.compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-machine",
                origin="http://localhost:8080",
                store=store,
                patch_secret=patch,
            )
            assert state["verifications"] == before
            return app

        app = compose()

        def post(path, **fields):
            return app.mounted_app.handle(
                "POST",
                path,
                {
                    "origin": "http://localhost:8080",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode(dict(csrf_token="csrf", generation=1, **fields), doseq=True).encode(),
                csrf_token="csrf",
            )

        assert (
            post(
                "/credentials",
                credential="token",
                auxiliary_credential="webhook",
                base_url="https://grafana.example",
            ).status
            == 303
        )

        def snapshot():
            return store.load(
                connector_installation_id="grafana-native", installation_generation=1
            ).snapshot

        assert snapshot().state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        app = compose()
        state["org"] = 77
        response = post("/selection", resource_id="dashboard:dash-1")
        assert response.status == 400
        assert b"Verify the supplied authority and scope" in response.body
        assert b"Save explicit scope" in response.body
        assert snapshot().state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        assert not (config.artifact_directory / "disabled.json").exists()
        state["org"] = 9
        state["present"] = False
        response = post("/selection", resource_id="dashboard:dash-1")
        assert response.status == 400
        assert b"Verify the supplied authority and scope" in response.body
        assert b"Save explicit scope" in response.body
        assert snapshot().state is SourceConnectionStateV1.AUTHORITY_VERIFIED
        state["present"] = True
        before = state["verifications"]
        assert post("/selection", resource_id="dashboard:foreign").status == 400
        assert state["verifications"] == before  # durable discovered subset rejects before I/O
        assert post("/selection", resource_id="dashboard:dash-1").status == 303
        assert state["verifications"] == 4
        for path in ("/canary", "/ready", "/activate"):
            app = compose()
            assert post(path).status == 303
        assert snapshot().state is SourceConnectionStateV1.ACTIVE
        assert (config.artifact_directory / "enabled.json").is_file()
