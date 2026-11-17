"""Explicit native Miro recovery rechecks provider truth without another OAuth grant."""

import base64
import json
import threading
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    MiroSourceOnboardingRuntimeConfigV1,
    compose_machine_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_miro import MiroMachineCredentialOperationsV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthCoordinatorV1, MiroOAuthError
from fyralis.connectors.http import SourceHttpClient
from tests.app.test_miro_onboarding_successor_postgres import ORIGIN, TIME, raw
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def identity(team="team-a", user="user-a"):
    return (
        200,
        {},
        raw(
            {"type": "token", "team": {"id": team}, "user": {"id": user}, "scopes": ["boards:read"]}
        ),
    )


def discovery(boards=("board-a",)):
    return (
        200,
        {},
        raw(
            {
                "data": [
                    {"id": board, "name": "Reviewed", "team": {"id": "team-a"}} for board in boards
                ],
                "size": len(boards),
                "total": len(boards),
                "offset": 0,
                "limit": 50,
            }
        ),
    )


def preview():
    return [
        identity(),
        (
            200,
            {},
            raw(
                {"id": "board-a", "name": "Reviewed", "team": {"id": "team-a"}, "modifiedAt": TIME}
            ),
        ),
        (
            200,
            {},
            raw(
                {
                    "data": [
                        {
                            "id": "item-a",
                            "type": "text",
                            "modifiedAt": TIME,
                            "data": {"content": "Bounded synthetic work"},
                        }
                    ],
                    "size": 1,
                    "total": 1,
                }
            ),
        ),
    ]


@pytest.mark.postgres
def test_miro_same_generation_verified_recovery_requires_fresh_truth_and_preview(
    tmp_path, monkeypatch
):
    from fyralis.app import source_onboarding_miro_canary as canary
    from fyralis.connectors.miro import native

    responses = []
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(responses) as (origin, requests),
    ):

        def connect():
            conn = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(conn, "tenant-miro-recovery")
            return conn

        def client(*, base_url, **kwargs):
            assert base_url == "https://api.miro.com"
            return SourceHttpClient(base_url=origin, **kwargs)

        monkeypatch.setattr(native, "SourceHttpClient", client)
        monkeypatch.setattr(canary, "SourceHttpClient", client)
        mount = tmp_path / "mount"
        mount.mkdir()
        config = MiroSourceOnboardingRuntimeConfigV1(
            source_instance_id="miro:recovery",
            connector_installation_id="miro-recovery",
            installation_generation=1,
            canary_item_limit=10,
            secret_namespace="fyralis",
            secret_name="miro-token",
            secret_mount_root=mount,
            artifact_directory=tmp_path / "artifacts",
            required_compartments=frozenset({"company"}),
            native_credential_reference="secret-ref:miro/token",
            run_id="miro-recovery",
            oauth_client_id="miro-client",
            oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
        )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-miro-recovery")
        writes = []

        def patch(*, target, merge_patch):
            value = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
            writes.append(value)
            path = mount / target.secret_key
            path.write_bytes(value)
            path.chmod(0o600)

        def compose():
            return compose_machine_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-miro-recovery",
                origin=ORIGIN,
                store=store,
                patch_secret=patch,
                environment={"MIRO_CLIENT_SECRET": "synthetic-app-secret"},
            )

        runtime = compose()
        app = runtime.mounted_app
        service = app._current().mounted_app._bridge
        now = datetime.now(UTC)
        bundle = SecretStr(
            json.dumps(
                {
                    "schema_version": "miro-oauth-token-bundle-v1",
                    "access_token": "synthetic",
                    "refresh_token": "synthetic-refresh",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "issued_at": now.isoformat(),
                    "expires_at": (now + timedelta(hours=1)).isoformat(),
                }
            )
        )
        service.submit_deferred(
            installation_generation=1,
            credential=bundle,
            setup_values={"team_id": "team-a", "user_id": "user-a"},
        )

        def post(path):
            return app.handle(
                "POST",
                path,
                {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
                urlencode({"csrf_token": "csrf", "generation": "1"}).encode(),
                csrf_token="csrf",
            )

        responses.extend([identity(), discovery()])
        assert post("/verify").status == 303
        service = app._current().mounted_app._bridge
        service.select(installation_generation=1, scope_ids=("board:board-a",))
        responses.extend(preview())
        assert post("/canary").status == 303
        assert post("/ready").status == post("/activate").status == 303
        lifecycle = store.load(connector_installation_id="miro-recovery", installation_generation=1)
        lifecycle.record_initial_sync_healthy(installation_generation=1)
        lifecycle.require_action(installation_generation=1)
        old_receipt = (config.artifact_directory / "canary.json").read_bytes()
        old_disabled = (config.artifact_directory / "disabled.json").read_bytes()
        responses.append(identity(team="foreign-team"))
        assert post("/recover").status == 400
        assert (
            store.load(
                connector_installation_id="miro-recovery", installation_generation=1
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert (config.artifact_directory / "canary.json").read_bytes() == old_receipt
        responses.extend([identity(), discovery(("foreign-board",))])
        assert post("/recover").status == 400
        assert (config.artifact_directory / "disabled.json").read_bytes() == old_disabled
        held_operations = app._current().mounted_app._bridge._verify.__self__
        reference = runtime.binding.current_lifecycle().snapshot.secret_reference
        with pytest.raises(MiroOAuthError):
            held_operations._access_token(reference)
        original_verify = MiroMachineCredentialOperationsV1.verify_same_scope
        denied_threads = []

        def verify_with_concurrent_reader(self, *args):
            def unrelated_request():
                try:
                    self._access_token(reference)
                except MiroOAuthError:
                    denied_threads.append(True)

            thread = threading.Thread(target=unrelated_request)
            thread.start()
            thread.join(timeout=5)
            assert not thread.is_alive() and denied_threads == [True]
            return original_verify(self, *args)

        monkeypatch.setattr(
            MiroMachineCredentialOperationsV1, "verify_same_scope", verify_with_concurrent_reader
        )
        responses.extend([identity(), discovery()])
        assert post("/recover").status == 303
        snapshot = runtime.binding.current_lifecycle().snapshot
        assert snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
        assert snapshot.installation_generation == 1 and snapshot.selected_scope_ids == (
            "board:board-a",
        )
        assert snapshot.canary_item_count is None
        history = tuple((config.artifact_directory / "canary-history").glob("*.json"))
        assert len(history) == 1
        assert json.loads(history[0].read_bytes()) == json.loads(old_receipt)
        assert (config.artifact_directory / "disabled.json").read_bytes() == old_disabled
        assert post("/ready").status == post("/activate").status == 400
        responses.extend(preview())
        assert post("/canary").status == 303
        assert (config.artifact_directory / "canary.json").read_bytes() != old_receipt
        assert post("/ready").status == post("/activate").status == 303
        assert runtime.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert len(writes) == 1 and not responses
        assert requests
        monkeypatch.setattr(MiroMachineCredentialOperationsV1, "verify_same_scope", original_verify)
        before = len(requests)
        paused = store.load(connector_installation_id="miro-recovery", installation_generation=1)
        paused.pause(installation_generation=1)
        assert post("/recover").status == 400 and len(requests) == before
        assert runtime.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.PAUSED
        paused.resume_to_ready(installation_generation=1)
        paused.activate(installation_generation=1)
        paused.require_action(installation_generation=1)

        def failed_refresh(*_args, **_kwargs):
            raise MiroOAuthError("synthetic refresh denied")

        monkeypatch.setattr(MiroOAuthCoordinatorV1, "_token_request", failed_refresh)
        responses.append((401, {}, b'{"error":"unauthorized"}'))
        assert post("/recover").status == 409
        assert (
            runtime.binding.current_lifecycle().snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        versions = store.credential_version_store(
            source_key="miro", connector_installation_id="miro-recovery", installation_generation=1
        )
        assert versions.active() is None and len(writes) == 1
        held_service = app._current().mounted_app._bridge
        old = store.load(connector_installation_id="miro-recovery", installation_generation=1)
        old.disconnect(installation_generation=1)
        store.start_successor(connector_installation_id="miro-recovery", predecessor_generation=1)
        before = len(requests)
        with pytest.raises(MiroOAuthError):
            held_service.reverify_selected_scope(installation_generation=1)
        assert len(requests) == before
