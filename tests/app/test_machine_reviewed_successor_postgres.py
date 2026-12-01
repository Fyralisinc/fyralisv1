"""Native local machine reconnect correction without provider calls or secret disclosure."""

import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app import source_onboarding_machine_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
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
@pytest.mark.parametrize("source", ("fireflies", "grafana", "figma"))
def test_machine_native_reviewed_reconnect_restart_correction_and_stale_custody(
    source, tmp_path, monkeypatch
):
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
        peer = SourceConnectionLifecycleV1(
            connector_installation_id="unrelated-peer",
            installation_generation=99,
            canary_item_limit=3,
            commit_transition=store.commit_transition,
        )
        peer.record_authorization_ready(
            installation_generation=99,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://peer/retained"),
        )
        peer_snapshot = peer.snapshot
        model = {
            "fireflies": runtime.FirefliesSourceOnboardingRuntimeConfigV1,
            "grafana": runtime.GrafanaSourceOnboardingRuntimeConfigV1,
            "figma": runtime.FigmaSourceOnboardingRuntimeConfigV1,
        }[source]
        values = dict(
            source_instance_id=f"{source}:native",
            connector_installation_id=f"{source}-native",
            installation_generation=1,
            canary_item_limit=3,
            secret_namespace="native",
            secret_name=f"{source}-key",
            secret_mount_root=tmp_path / "main",
            artifact_directory=tmp_path / "artifacts",
            webhook_secret_namespace="native",
            webhook_secret_name=f"{source}-webhook",
            webhook_secret_mount_root=tmp_path / "aux",
        )
        if source == "figma":
            values.update(
                required_compartments=frozenset({"source"}), operator_id="admin", cycle_id="a" * 32
            )
        else:
            values.update(
                credential_variable_name="SOURCE_KEY",
                webhook_signing_secret_variable_name="WEBHOOK_KEY",
            )
        config = model(**values)
        for mount, key in (
            (config.secret_mount_root, config.secret_key),
            (config.webhook_secret_mount_root, config.webhook_secret_key),
        ):
            mount.mkdir()
            (mount / key).write_text("initial")
        state = dict(authority="provider:expected", calls=0, deletes=0, fail_cleanup=False)
        handles = []

        def operations(configuration, *, resolver, artifacts, **_):
            def verify(reference, values):
                resolver.resolve(reference)
                state["calls"] += 1
                return MachineCredentialProviderResultV1(
                    state["authority"],
                    (MachineCredentialScopeV1("resource", "Exact native resource"),),
                )

            def select(*_):
                artifacts.write_disabled(Artifact())

            def activate(*_):
                artifacts.write_enabled(Artifact(enabled=True))

            def cleanup(reference, *_):
                resolver.resolve(reference)
                state["deletes"] += 1
                if state["fail_cleanup"]:
                    raise ValueError("exact cleanup failed")

            handles.append(SimpleNamespace(resolver=resolver))
            return SimpleNamespace(
                verify=verify,
                bind_scope=select,
                run_canary=lambda *_: 1,
                activate=activate,
                disconnect=cleanup,
                recover=lambda *_: None,
                preview_summary=lambda: None,
                validate_canary=lambda: None,
                preview_failure=lambda: None,
            ), Artifact

        monkeypatch.setattr(runtime, "_operations", operations)
        patches = []

        def patch(*, target, merge_patch):
            patches.append(target.secret_name)
            mount = (
                config.secret_mount_root
                if target.secret_name == config.secret_name
                else config.webhook_secret_mount_root
            )
            (mount / target.secret_key).write_bytes(
                base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
            )

        def compose():
            return runtime.compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-machine",
                origin="http://localhost:8080",
                store=store,
                patch_secret=patch,
            )

        app = compose()

        def post(path, generation=1, csrf="csrf", **fields):
            return app.mounted_app.handle(
                "POST",
                path,
                {
                    "origin": "http://localhost:8080",
                    "content-type": "application/x-www-form-urlencoded",
                },
                urlencode(
                    dict(csrf_token=csrf, generation=generation, **fields), doseq=True
                ).encode(),
                csrf_token="csrf",
            )

        fields = {f.name: "saved" for f in runtime._SOURCE_PRESENTATION[source][4]}
        assert (
            post(
                "/credentials", credential="api-key", auxiliary_credential="webhook-key", **fields
            ).status
            == 303
        )
        for path, extra in (
            ("/selection", {"resource_id": "resource"}),
            ("/canary", {}),
            ("/ready", {}),
            ("/activate", {}),
        ):
            assert post(path, **extra).status == 303
        held = app.mounted_app
        held_bridge = app.mounted_app._current().mounted_app._bridge
        held_resolver = handles[-1].resolver
        before_patches = len(patches)
        assert post("/reconnect", csrf="foreign").status == 400
        assert post("/reconnect", generation=9).status == 400
        assert state["deletes"] == 0 and len(patches) == before_patches
        active = store.load(
            connector_installation_id=config.connector_installation_id, installation_generation=1
        )
        active.pause(installation_generation=1)
        assert post("/reconnect").status == 400
        assert state["deletes"] == 0
        active.resume_to_ready(installation_generation=1)
        active.activate(installation_generation=1)
        if source == "figma":
            state["fail_cleanup"] = True
            assert post("/reconnect").status == 400
            assert (
                store.load(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=1,
                ).snapshot.state
                is SourceConnectionStateV1.ACTION_REQUIRED
            )
            assert post("/cleanup-credential", credential="cleanup-key").status == 303
            before_patches = len(patches)
            state["fail_cleanup"] = False
        if source == "grafana":
            allocate = store.start_successor

            def interrupted(**values):
                next_lifecycle = allocate(**values)

                def fail(**_):
                    raise RuntimeError("synthetic exit after durable successor allocation")

                next_lifecycle.record_authorization_ready = fail
                return next_lifecycle

            monkeypatch.setattr(store, "start_successor", interrupted)
            assert post("/reconnect").status == 400
            assert (
                store.load(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=2,
                ).snapshot.state
                is SourceConnectionStateV1.SETUP
            )
            monkeypatch.setattr(store, "start_successor", allocate)
            app = compose()  # original seed recovers allocation→authorization interruption
        else:
            assert post("/reconnect").status == 303
        successor = store.load(
            connector_installation_id=config.connector_installation_id, installation_generation=2
        )
        assert successor.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert state["deletes"] == (2 if source == "figma" else 1)
        assert len(patches) == before_patches
        assert post("/activate", generation=2).status == 400
        assert post("/verify-saved", generation=1).status == 400
        app = compose()  # rebuilt app restores saved setup but cannot auto-verify or auto-activate
        page = app.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body
        assert b"Verify saved credential" in page
        state["authority"] = "provider:foreign"
        assert post("/verify-saved", generation=2).status == 400
        assert (
            store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=2,
            ).snapshot.state
            is SourceConnectionStateV1.AUTHORIZATION_READY
        )
        state["authority"] = "provider:expected"
        assert post("/verify-saved", generation=2).status == 303
        for path, extra in (
            ("/selection", {"resource_id": "resource"}),
            ("/canary", {}),
            ("/ready", {}),
            ("/activate", {}),
        ):
            assert post(path, generation=2, **extra).status == 303
        assert (config.artifact_directory / "generation-2" / "enabled.json").is_file()
        saved = store.load(
            connector_installation_id=config.connector_installation_id, installation_generation=1
        )
        assert saved.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        with pytest.raises(SourceConnectionGenerationError):
            held_resolver.resolve(saved.snapshot.secret_reference)
        before_direct = (len(patches), state["calls"])
        with pytest.raises(SourceConnectionGenerationError):
            held_bridge.submit(
                installation_generation=1,
                credential=SecretStr("stale"),
                auxiliary_credential=SecretStr("stale"),
                setup_values=fields,
            )
        with pytest.raises(SourceConnectionGenerationError):
            held_bridge.disconnect(installation_generation=1)
        assert (len(patches), state["calls"]) == before_direct
        before = (len(patches), state["calls"])
        response = held.handle(
            "POST",
            "/credentials",
            {
                "origin": "http://localhost:8080",
                "content-type": "application/x-www-form-urlencoded",
            },
            urlencode(
                dict(
                    csrf_token="csrf",
                    generation=1,
                    credential="stale",
                    auxiliary_credential="stale",
                    **fields,
                )
            ).encode(),
            csrf_token="csrf",
        )
        assert response.status == 400 and (len(patches), state["calls"]) == before
        assert (
            store.load(
                connector_installation_id="unrelated-peer", installation_generation=99
            ).snapshot
            == peer_snapshot
        )
        deletes = state["deletes"]
        assert post("/disconnect", generation=2).status == 303
        assert state["deletes"] == deletes + 1
        assert (
            store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=2,
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        retired = len(patches)
        assert post("/disconnect", generation=2).status == 303
        assert state["deletes"] == deletes + 1 and len(patches) == retired + 2
        assert (config.secret_mount_root / config.secret_key).read_text().startswith("revoked-")
