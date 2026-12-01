"""Native machine HTTP/custody delayed projection; provider operations remain synthetic."""

import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app import source_onboarding_machine_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.foundation import Contract
from tests.deployment.test_database_access_postgres import _disposable_database


class Artifact(Contract):
    enabled: bool = False


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("fireflies", "grafana", "figma", "ashby", "hibob"))
def test_saved_static_key_pending_mount_restart_wrong_key_and_native_explicit_verification(
    source, tmp_path, monkeypatch
):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            c = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(c, "tenant-projection")
            return c

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-projection")
        model = {
            "fireflies": runtime.FirefliesSourceOnboardingRuntimeConfigV1,
            "grafana": runtime.GrafanaSourceOnboardingRuntimeConfigV1,
            "figma": runtime.FigmaSourceOnboardingRuntimeConfigV1,
            "ashby": runtime.AshbySourceOnboardingRuntimeConfigV1,
            "hibob": runtime.HiBobSourceOnboardingRuntimeConfigV1,
        }[source]
        values = dict(
            source_instance_id=source + ":projection",
            connector_installation_id=source + "-projection",
            installation_generation=1,
            canary_item_limit=1,
            secret_namespace="projection",
            secret_name=source + "-api",
            secret_mount_root=tmp_path / "api",
            artifact_directory=tmp_path / "artifacts",
            webhook_secret_namespace="projection",
            webhook_secret_name=source + "-webhook",
            webhook_secret_mount_root=tmp_path / "webhook",
        )
        if source in {"figma", "ashby", "hibob"}:
            values.update(
                required_compartments=frozenset({"scope"}), operator_id="admin", cycle_id="a" * 32
            )
        else:
            values.update(
                credential_variable_name="SOURCE_API_KEY",
                webhook_signing_secret_variable_name="SOURCE_SIGNING_KEY",
            )
        if source == "hibob":
            values.pop("cycle_id")
            values.update(
                run_id="projection", native_credential_reference="secret-ref:hibob/projection"
            )
        config = model(**values)
        config.secret_mount_root.mkdir()
        config.webhook_secret_mount_root.mkdir()
        api_mount = config.secret_mount_root / config.secret_key
        api_mount.write_text("previous-valid-provider-key")
        provider_attempts = []

        def operations(configuration, *, resolver, artifacts, **_):
            def verify(reference, values):
                # All synthetic keys identify the same account: only custody's durable
                # projection digest can prevent verification of an old/wrong mounted key.
                resolved = resolver.resolve(reference)
                provider_attempts.append(resolved.get_secret_value())
                return MachineCredentialProviderResultV1(
                    "exact-provider-account",
                    (MachineCredentialScopeV1("resource", "Exact reviewed resource"),),
                )

            return SimpleNamespace(
                verify=verify,
                bind_scope=lambda *_: artifacts.write_disabled(Artifact()),
                run_canary=lambda *_: 1,
                activate=lambda *_: artifacts.write_enabled(Artifact(enabled=True)),
                disconnect=lambda *_: None,
                recover=lambda *_: None,
                preview_summary=lambda: None,
                validate_canary=lambda: None,
                preview_failure=lambda: None,
            ), Artifact

        monkeypatch.setattr(runtime, "_operations", operations)
        saved = []
        writes = []

        def patch(*, target, merge_patch):
            raw = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
            writes.append(target.secret_name)
            if target.secret_name == config.secret_name:
                saved.append(raw)
            else:
                (config.webhook_secret_mount_root / target.secret_key).write_bytes(raw)

        def compose():
            return runtime.compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-projection",
                origin="http://localhost:8080",
                store=store,
                patch_secret=patch,
            )

        app = compose()

        def post(path, generation=1, **fields):
            return app.mounted_app.handle(
                "POST",
                path,
                {
                    "origin": "http://localhost:8080",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode(
                    dict(csrf_token="csrf", generation=generation, **fields), doseq=True
                ).encode(),
                csrf_token="csrf",
            )

        fields = {field.name: "saved" for field in runtime._SOURCE_PRESENTATION[source][4]}
        response = post(
            "/credentials",
            credential="newly-submitted-provider-key",
            auxiliary_credential="new-signing-key",
            **fields,
        )
        assert response.status == 202
        assert (
            b"projection" in response.body.lower() and b"Verify saved credential" in response.body
        )
        assert b"newly-submitted-provider-key" not in response.body
        assert saved == [b"newly-submitted-provider-key"]
        assert provider_attempts == []
        lifecycle = store.load(
            connector_installation_id=config.connector_installation_id, installation_generation=1
        )
        assert lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert lifecycle.snapshot.authority_reference is None
        recovery = config.artifact_paths()[0]
        assert recovery.exists() and b"newly-submitted-provider-key" not in recovery.read_bytes()
        before = list(writes)
        app = compose()  # Cold restore retains saved intent; no re-paste or Secret rewrite.
        page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        assert b"Verify saved credential" in page and b"projection" in page.lower()
        api_mount.write_text("different-valid-provider-key")
        assert post("/verify-saved").status == 202
        assert provider_attempts == [] and writes == before
        api_mount.write_bytes(saved[0])
        app = compose()
        assert post("/verify-saved").status == 303
        assert provider_attempts == ["newly-submitted-provider-key"] and writes == before
        for path, fields in (
            ("/selection", {"resource_id": "resource"}),
            ("/canary", {}),
            ("/ready", {}),
            ("/activate", {}),
        ):
            assert post(path, **fields).status == 303
        assert (
            store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=1,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        recovery_before = recovery.read_bytes()
        assert post("/credentials", credential="unauthorized-replacement", **fields).status == 400
        assert writes == before and recovery.read_bytes() == recovery_before
        with connect() as c:
            assert c.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
            rows = c.execute(
                "SELECT state,credential_version FROM connector_runtime.source_credential_versions "
                "WHERE source_key=%s AND connector_installation_id=%s "
                "AND installation_generation=1",
                (source, config.connector_installation_id),
            ).fetchall()
            assert rows == [("active", 1)]

        # R2: reviewed g2 may retain g1's exact saved key without a Secret rewrite.
        # Cold restart and two otherwise-valid but unknown mounted keys must not
        # bootstrap an intent or reach provider verification for the successor.
        assert post("/reconnect").status == 303
        assert writes == before
        app = compose()
        for wrong in ("wrong-valid-provider-key", "unknown-valid-provider-key"):
            api_mount.write_text(wrong)
            assert post("/verify-saved", generation=2).status == 202
            assert len(provider_attempts) == 1 and writes == before
        api_mount.write_bytes(saved[0])
        app = compose()
        assert post("/verify-saved", generation=2).status == 303
        assert provider_attempts == ["newly-submitted-provider-key"] * 2 and writes == before
        app = compose()
        for path, fields in (
            ("/selection", {"resource_id": "resource"}),
            ("/canary", {}),
            ("/ready", {}),
            ("/activate", {}),
        ):
            assert post(path, generation=2, **fields).status == 303
        assert (
            store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=2,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        with connect() as c:
            assert c.execute(
                "SELECT state,credential_version FROM "
                "connector_runtime.source_credential_versions WHERE source_key=%s "
                "AND connector_installation_id=%s AND installation_generation=2",
                (source, config.connector_installation_id),
            ).fetchall() == [("active", 1)]
