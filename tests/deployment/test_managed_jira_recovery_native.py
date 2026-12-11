"""Managed Jira restore/correction using fictional grants and isolated native stores."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from cryptography.fernet import Fernet

from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.database_access import apply_database_access_policy, bind_tenant_session
from fyralis.app.jira_byoc_broker import JiraBrokerEnrollment, JiraByocBroker
from fyralis.app.jira_byoc_http import JiraBrokerHttpApp, jira_broker_http_server
from fyralis.app.jira_byoc_store import EncryptedJiraBrokerStore
from fyralis.app.migrations import apply_migrations
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialRefreshError
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_credential_custody import SourceCredentialProjectionPendingError
from scripts.rehearse_deployment_recovery import (
    PostgresConnectionSettings,
    capture_database_snapshot,
    run_restore,
    run_snapshot_backup,
    verified_tool,
)
from tests.app.test_jira_byoc_broker_core import Provider
from tests.app.test_jira_byoc_http import CREDENTIAL
from tests.app.test_jira_byoc_native import callback, config
from tests.app.test_source_onboarding_jira import SITE, _discovery_responses
from tests.app.test_source_onboarding_jira_http import _post
from tests.app.test_source_onboarding_jira_successor import _canary_responses, _finish
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_upgrade_recovery_postgres import _recovery_databases


@contextmanager
def _serving(broker):
    server = jira_broker_http_server(JiraBrokerHttpApp(broker), ("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.postgres
def test_restored_managed_credentials_correct_through_native_successor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.environ.get("FYRALIS_MANAGED_RECOVERY_INTEGRATION") != "1":
        pytest.skip("explicitly configure the existing local PostgreSQL for synthetic recovery")

    class NativeProvider(Provider):
        def result(self):
            value = super().result()
            value["expires_at"] = time.time() + 3600
            value["sites"] = [
                {"cloud_id": SITE.cloud_id, "name": SITE.name, "site_url": SITE.site_url}
            ]
            return value

    provider = NativeProvider()
    key = Fernet.generate_key()
    original_path, restored_path = [
        tmp_path / name / "state.db" for name in ("broker-source", "broker-restored")
    ]
    enrollment = JiraBrokerEnrollment(
        "native-qa",
        "tenant-acme",
        "jira-acme",
        "https://fyralis.example/oauth/jira/callback",
        hashlib.sha256(CREDENTIAL.encode()).hexdigest(),
    )
    original_broker = JiraByocBroker(
        store=EncryptedJiraBrokerStore(original_path, encryption_key=key),
        provider=provider,
        enrollments=(enrollment,),
        now=time.time,
    )
    source_root, restored_root = [
        tmp_path / name for name in ("onboarding-source", "onboarding-restored")
    ]
    source_root.mkdir(mode=0o700)
    receipt = {}
    try:
        with _recovery_databases() as (source_url, target_url, roles, passwords, host, port):

            def settings(url, role):
                return PostgresConnectionSettings(
                    host=host,
                    port=port,
                    database=url.rsplit("/", 1)[1],
                    user=roles[role],
                    password=passwords[role],
                )

            source_settings, target_settings = [
                settings(url, "migrator") for url in (source_url, target_url)
            ]
            with psycopg.connect(**source_settings.connect_keywords(), autocommit=True) as c:
                apply_migrations(c)
            with psycopg.connect(source_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)

            def store(setting):
                def connect():
                    c = psycopg.connect(**setting.connect_keywords())
                    bind_tenant_session(c, "tenant-acme")
                    return c

                with connect() as c:
                    assert c.execute(
                        "SELECT rolsuper, rolbypassrls, rolinherit FROM pg_roles WHERE rolname=current_user"
                    ).fetchone() == (False, False, False)
                    assert c.execute(
                        "SELECT count(*) FROM pg_class WHERE oid IN "
                        "('connector_runtime.source_connection_snapshots'::regclass, "
                        "'connector_runtime.source_credential_versions'::regclass) "
                        "AND pg_get_userbyid(relowner)=current_user"
                    ).fetchone() == (0,)
                return PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-acme")

            def compose(cfg, persisted, patch):
                return runtime._compose_jira(
                    cfg,
                    cfg.jira,
                    store=persisted,
                    environment={"JIRA_ENROLLMENT": CREDENTIAL},
                    patch_secret=patch,
                )

            responses = [
                *_discovery_responses(),
                *_canary_responses(),
                *_discovery_responses(),
                *_canary_responses(),
            ]
            with mock_source(responses) as (origin, requests):
                bridge = runtime.JiraSourceOnboardingBridgeV1
                monkeypatch.setattr(
                    runtime,
                    "JiraSourceOnboardingBridgeV1",
                    lambda **kw: bridge(**kw, provider_free_base_url=origin),
                )
                with _serving(original_broker) as base:
                    cfg = config(source_root, base)
                    cfg.jira.secret_mount_root.mkdir(mode=0o700)

                    def source_patch(*, target, merge_patch):
                        mount = cfg.jira.secret_mount_root / target.secret_key
                        mount.write_bytes(
                            base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
                        )
                        mount.chmod(0o600)

                    source_store = store(settings(source_url, "source-runtime"))
                    binding, app = compose(cfg, source_store, source_patch)
                    assert callback(app, base).status == 303
                    assert (
                        _post(
                            app,
                            "/site",
                            [
                                ("csrf_token", "csrf-token"),
                                ("generation", "1"),
                                ("cloud_id", SITE.cloud_id),
                            ],
                        ).status
                        == 303
                    )
                    _finish(app, 1)
                    app._current()[2]._credential_manager.credential()
                    initial = binding.current_lifecycle()
                    assert initial.snapshot.state is SourceConnectionStateV1.ACTIVE
                    original_receipts = initial.receipts
                    lease = (cfg.jira.secret_mount_root / "credential").read_bytes()
                    with psycopg.connect(source_url, autocommit=True) as c:
                        apply_database_access_policy(c, roles)
                    pg_dump, _, _ = verified_tool(
                        Path(shutil.which("pg_dump") or "/missing/pg_dump"), expected_name="pg_dump"
                    )
                    pg_restore, _, _ = verified_tool(
                        Path(shutil.which("pg_restore") or "/missing/pg_restore"),
                        expected_name="pg_restore",
                    )
                    dump = tmp_path / "managed.dump"
                    snapshot, inventory, digest = run_snapshot_backup(
                        pg_dump=pg_dump, dump=dump, source=settings(source_url, "backup")
                    )
                # Quiesce the owned broker before copying encrypted state with its exact key.
                restored_path.parent.mkdir(mode=0o700)
                restored_path.write_bytes(original_path.read_bytes())
                restored_path.chmod(0o600)
                original_ciphertext_digest = hashlib.sha256(original_path.read_bytes()).hexdigest()
                shutil.copytree(source_root, restored_root)
                run_restore(
                    pg_restore=pg_restore,
                    dump=dump,
                    expected_archive_digest=digest,
                    target=target_settings,
                    expected_vector_version=snapshot.vector_version,
                )
                with psycopg.connect(target_url, autocommit=True) as c:
                    apply_database_access_policy(c, roles)
                with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                    assert capture_database_snapshot(c) == (snapshot, inventory)
                wrong_key = EncryptedJiraBrokerStore(
                    restored_path, encryption_key=Fernet.generate_key()
                )
                assert not wrong_key.check_ready()
                restored_store = EncryptedJiraBrokerStore(restored_path, encryption_key=key)
                recovered_broker = JiraByocBroker(
                    store=restored_store,
                    provider=provider,
                    enrollments=(enrollment,),
                    now=time.time,
                )
                recovered_broker.fence_restored_state()
                recovered_broker.fence_restored_state()
                with restored_store.transaction() as state:
                    assert state["heads"]["native-qa"] == 2
                    assert {g["phase"] for g in state["grants"].values()} == {"revoked"}
                with _serving(recovered_broker) as base:
                    restored_cfg = config(restored_root, base)
                    persisted = store(settings(target_url, "source-runtime"))
                    mount = restored_cfg.jira.secret_mount_root / "credential"
                    projected = []

                    def delayed_patch(*, target, merge_patch):
                        projected.append(
                            base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
                        )

                    active_path = restored_cfg.jira.activation_directory / "jira-installation.json"
                    original_artifact = active_path.read_bytes()
                    stale = json.loads(original_artifact)
                    stale["allowed_project_ids"] = ["99999"]
                    active_path.write_text(json.dumps(stale))
                    with pytest.raises(TrialOnboardingError, match="lifecycle authority"):
                        compose(restored_cfg, persisted, delayed_patch)
                    active_path.write_bytes(original_artifact)
                    binding, app = compose(restored_cfg, persisted, delayed_patch)
                    old_bridge = app._current()[2]
                    mount.write_text("unrelated-restored-secret")
                    with pytest.raises(SourceCredentialProjectionPendingError):
                        old_bridge._credential_manager.credential()
                    assert provider.exchanges == 1 and provider.rotations == 0 and projected == []
                    mount.write_bytes(lease)
                    with pytest.raises(
                        SourceOAuthCredentialRefreshError, match="administrator reconnect"
                    ):
                        old_bridge._credential_manager.credential(force_refresh=True)
                    assert provider.exchanges == 1 and provider.rotations == 0
                    assert old_bridge._credential_manager._versions.active() is None
                    page = app.handle("GET", "/", {}, b"", csrf_token="csrf-token")
                    assert b"Reconnect" in page.body and b"PRIVATE-REFRESH" not in page.body
                    assert (
                        _post(
                            app, "/reconnect", [("csrf_token", "wrong"), ("generation", "1")]
                        ).status
                        == 403
                    )
                    assert (
                        _post(
                            app, "/reconnect", [("csrf_token", "csrf-token"), ("generation", "1")]
                        ).status
                        == 303
                    )
                    assert binding.current_lifecycle().snapshot.installation_generation == 2
                    assert (
                        binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
                    )
                    assert callback(app, base).status == 303
                    assert len(projected) == 1 and provider.exchanges == 2
                    common = [
                        ("csrf_token", "csrf-token"),
                        ("generation", "2"),
                        ("cloud_id", SITE.cloud_id),
                    ]
                    before_requests = len(requests)
                    waiting = _post(app, "/site", common)
                    assert (
                        waiting.status == 400 and b"Wait for the Secret projection" in waiting.body
                    )
                    assert len(requests) == before_requests and provider.rotations == 0
                    assert not (
                        runtime.jira_runtime_generation_v1(
                            restored_cfg.jira, 2
                        ).activation_directory
                        / "jira-installation.json"
                    ).exists()
                    mount.write_bytes(projected[0])
                    assert _post(app, "/site", common).status == 303
                    _finish(app, 2)
                    predecessor = persisted.load(
                        connector_installation_id="jira-acme", installation_generation=1
                    )
                    assert predecessor.snapshot.state is SourceConnectionStateV1.DISCONNECTED
                    assert predecessor.receipts[: len(original_receipts)] == original_receipts
                    with pytest.raises(TrialOnboardingError, match="no longer current"):
                        old_bridge.reusable_token_bundle()
                    binding, app = compose(restored_cfg, persisted, delayed_patch)
                    assert (
                        binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
                    )
                    manager = app._current()[2]._credential_manager
                    assert manager.credential().secret.get_secret_value().startswith("access-")
                    assert manager._versions.active().credential_version == 1
                    assert (
                        len(projected) == 1 and provider.exchanges == 2 and provider.rotations == 0
                    )
                    assert json.loads(mount.read_bytes())["installation_generation"] == 2
                    # A fresh process must recover without a Secret write or writable SQL.
                    cold_code = """
import json,os,socket
import psycopg
from fyralis.app import source_onboarding_runtime as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
original_connect=socket.socket.connect
def local_only(self,address):
    if isinstance(address,tuple) and address[0] not in ('127.0.0.1','::1'):
        raise AssertionError('cold recovery attempted external network access')
    return original_connect(self,address)
socket.socket.connect=local_only
cfg=runtime.SourceOnboardingRuntimeConfigV1.model_validate_json(os.environ['FYRALIS_RECOVERY_PROOF_CONFIG'],strict=True)
settings=json.loads(os.environ['FYRALIS_RECOVERY_PROOF_DATABASE'])
def connect():
    c=psycopg.connect(**settings,options='-c default_transaction_read_only=on -c statement_timeout=5000')
    bind_tenant_session(c,cfg.tenant_id)
    return c
def no_patch(**kwargs):
    raise AssertionError('cold recovery attempted credential rewrite')
store=PostgresSourceConnectionStoreV1(connect,tenant_id=cfg.tenant_id)
binding,app=runtime._compose_jira(cfg,cfg.jira,store=store,environment={'JIRA_ENROLLMENT':os.environ['FYRALIS_RECOVERY_PROOF_ENROLLMENT']},patch_secret=no_patch)
snapshot=binding.current_lifecycle().snapshot
assert snapshot.installation_generation==2 and snapshot.state.value=='active'
manager=app._current()[2]._credential_manager
assert manager.credential().secret.get_secret_value().startswith('access-')
assert manager._versions.active().credential_version==1
print(json.dumps({'generation':2,'state':'active','version':1,'read_only_cold_recovery':True}))
"""
                    cold = subprocess.run(
                        [sys.executable, "-c", cold_code],
                        env={
                            **os.environ,
                            "FYRALIS_RECOVERY_PROOF_CONFIG": restored_cfg.model_dump_json(
                                exclude_unset=True
                            ),
                            "FYRALIS_RECOVERY_PROOF_DATABASE": json.dumps(
                                settings(target_url, "source-runtime").connect_keywords()
                            ),
                            "FYRALIS_RECOVERY_PROOF_ENROLLMENT": CREDENTIAL,
                        },
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    cold_result = tmp_path / "fresh-process-result.json"
                    cold_result.write_text(
                        json.dumps(
                            {
                                "returncode": cold.returncode,
                                "stdout": cold.stdout,
                                "stderr": cold.stderr,
                            },
                            indent=2,
                        )
                        + "\n"
                    )
                    cold_result.chmod(0o600)
                    assert cold.returncode == 0, "fresh-process managed recovery failed"
                    assert json.loads(cold.stdout) == {
                        "generation": 2,
                        "state": "active",
                        "version": 1,
                        "read_only_cold_recovery": True,
                    }
                    assert (
                        provider.exchanges == 2 and provider.rotations == 0 and len(projected) == 1
                    )
                    assert (
                        source_store.load(
                            connector_installation_id="jira-acme", installation_generation=1
                        ).snapshot
                        == initial.snapshot
                    )
                    assert (
                        hashlib.sha256(original_path.read_bytes()).hexdigest()
                        == original_ciphertext_digest
                    )
                    with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                        assert capture_database_snapshot(c) == (snapshot, inventory)
                    with restored_store.transaction() as state:
                        assert state["heads"]["native-qa"] == 2
                        assert sorted(
                            (g["generation"], g["phase"]) for g in state["grants"].values()
                        ) == [(1, "replaced"), (2, "active")]
                    receipt = {
                        "scope": "synthetic_managed_jira_sql_mount_broker_restore_not_live_provider",
                        "sql_restore_exact": True,
                        "managed_database_role": "source-runtime nonowner NOSUPERUSER NOBYPASSRLS NOINHERIT",
                        "wrong_key_rejected": True,
                        "wrong_artifact_and_mount_rejected": True,
                        "stale_broker_refresh_denied_without_rotation": True,
                        "native_reconnect_oauth_projection_review_activation_and_cold_recompose": True,
                        "predecessor_receipts_preserved": len(original_receipts),
                        "fresh_process_readonly_managed_recovery_without_secret_rewrite": True,
                        "source_sql_and_encrypted_store_unchanged": True,
                        "provider_exchanges": provider.exchanges,
                        "provider_rotations": provider.rotations,
                        "real_provider_calls": 0,
                        "live_deployment_changes": 0,
                    }
        (tmp_path / "native-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    finally:
        # Compact custody precedes retirement; preserve original failed proofs, never keys/grants.
        summaries = {
            "completed": bool(receipt),
            "broker_ciphertext_digests": {
                str(p.relative_to(tmp_path)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (original_path, restored_path)
                if p.exists()
            },
        }
        (tmp_path / "fixture-custody.json").write_text(json.dumps(summaries, indent=2) + "\n")
        for directory in (original_path.parent, restored_path.parent, source_root, restored_root):
            if directory.exists():
                shutil.rmtree(directory)
        assert not any(
            p.exists() for p in (original_path, restored_path, source_root, restored_root)
        )
        (tmp_path / "cleanup.json").write_text(
            json.dumps(
                {
                    "owned_broker_mount_artifact_fixtures_retired": True,
                    "database_cleanup_owner": "exact-OID/zero-client _recovery_databases",
                },
                indent=2,
            )
            + "\n"
        )
