"""Native reviewed Discord reconnect, cold latest callback and stale producer fences."""

import hashlib
import json

import psycopg
import pytest
from psycopg.pq import TransactionStatus

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import (
    compose_discord_source_onboarding_runtime_v1,
    discord_runtime_generation_v1,
)
from tests.app.test_source_onboarding_discord_runtime import (
    APP,
    BOT,
    ENGINEERING,
    GUILD,
    ORIGIN,
    _config,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
    _project_token,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_discord_native_reconnect_follows_latest_cold_and_fences_old_secret_and_provider(tmp_path):
    body = (200, {"Content-Type": "application/json"}, json.dumps([_message()]).encode())
    responses = _discovery_responses() + _identity_responses() + _identity_responses() + [body]
    wrong = _discovery_responses()
    wrong[0] = (
        200,
        {"Content-Type": "application/json"},
        json.dumps({"id": "100000000000000099", "flags": 1 << 19}).encode(),
    )
    responses += wrong
    correct = _discovery_responses()
    other_guild = "100000000000000088"
    correct[2] = (
        200,
        {"Content-Type": "application/json"},
        json.dumps(
            [{"id": GUILD, "name": "Reviewed"}, {"id": other_guild, "name": "Other"}]
        ).encode(),
    )
    responses += correct + _identity_responses() + _identity_responses() + [body]
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            c = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            assert c.info.transaction_status is TransactionStatus.IDLE
            bind_tenant_session(c, "tenant-atlas")
            assert c.info.transaction_status is TransactionStatus.IDLE
            return c

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        with mock_source(responses) as (base_url, requests):
            config = _config(tmp_path, base_url)
            writes = []
            delay_projection = [True]
            (config.secret_mount_root / config.secret_key).write_text("previous-mounted-token")
            project = _project_token(config.secret_mount_root)

            def patch(**values):
                writes.append(True)
                if not delay_projection[0]:
                    project(**values)

            runtime = compose_discord_source_onboarding_runtime_v1(
                config, tenant_id="tenant-atlas", origin=ORIGIN, store=store, patch_secret=patch
            )

            def post(path, generation=3, **values):
                return _post(
                    runtime.mounted_app, path, "csrf", generation=str(generation), **values
                )

            assert post("/connect", bot_token="original").status == 400
            assert len(requests) == 0
            assert (
                store.credential_version_store(
                    source_key="discord",
                    connector_installation_id=config.authority.connector_installation_id,
                    installation_generation=3,
                ).pending()
                is not None
            )
            assert runtime.binding.current_lifecycle().snapshot.state.value == "setup"
            runtime = compose_discord_source_onboarding_runtime_v1(
                config, tenant_id="tenant-atlas", origin=ORIGIN, store=store, patch_secret=patch
            )
            delay_projection[0] = False
            assert post("/connect", bot_token="original").status == 303
            assert post("/guild", guild_id=GUILD).status == 303
            assert post("/selection", channel_id=[ENGINEERING]).status == 303
            assert post("/canary").status == 303
            assert post("/ready").status == 303
            assert post("/activate").status == 303

            def current():
                return load_current_discord_selection_v1(
                    config, store=store, tenant_id="tenant-atlas"
                )

            old_selection = current()
            assert old_selection is not None
            old_runtime = runtime.mounted_app._current()
            old_paths = (
                config.disabled_authority_path,
                config.verified_path(),
                config.activation_directory / "discord-native-authority.json",
            )
            before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in old_paths}
            assert post("/reconnect").status == 303
            assert current() is None
            assert runtime.binding.current_lifecycle().snapshot.installation_generation == 4
            assert runtime.binding.current_lifecycle().snapshot.state.value == "setup"
            # Cold current setup requires no old-token provider call before correction.
            runtime = compose_discord_source_onboarding_runtime_v1(
                config, tenant_id="tenant-atlas", origin=ORIGIN, store=store, patch_secret=patch
            )
            assert runtime.binding.current_lifecycle().snapshot.installation_generation == 4
            count = len(requests)
            write_count = len(writes)
            assert (
                _post(old_runtime.mounted_app, "/connect", "csrf", bot_token="stale").status == 400
            )
            assert _post(old_runtime.mounted_app, "/canary", "csrf").status == 400
            assert post("/connect", generation=3, bot_token="stale").status == 400
            assert len(requests) == count and len(writes) == write_count
            assert post("/connect", generation=4, bot_token="wrong-application").status == 400
            assert current() is None
            assert post("/connect", generation=4, bot_token="reviewed-application").status == 303
            count = len(requests)
            assert post("/guild", generation=4, guild_id=other_guild).status == 400
            assert len(requests) == count
            assert post("/guild", generation=4, guild_id=GUILD).status == 303
            assert post("/selection", generation=4, channel_id=[ENGINEERING]).status == 303
            assert post("/canary", generation=4).status == 303
            assert post("/ready", generation=4).status == 303
            assert post("/activate", generation=4).status == 303
            selected = current()
            assert selected is not None and selected.authority.installation_generation == 4
            assert (
                selected.authority.application_id,
                selected.authority.bot_user_id,
                selected.authority.guild_id,
            ) == (APP, BOT, GUILD)
            assert selected.selected_channel_ids == (ENGINEERING,)
            assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in old_paths}
            successor = discord_runtime_generation_v1(config, 4)
            assert successor.activation_directory != config.activation_directory
            cold = compose_discord_source_onboarding_runtime_v1(
                config, tenant_id="tenant-atlas", origin=ORIGIN, store=store, patch_secret=patch
            )
            assert cold.binding.current_lifecycle().snapshot.installation_generation == 4
            assert current() == selected
            from fyralis.app.discord_sourceauthority import resolve_discord_selection_credential_v1
            from fyralis.app.source_onboarding_credential_custody import (
                SourceCredentialProjectionPendingError,
            )

            assert (
                resolve_discord_selection_credential_v1(
                    config, selected, store=store, tenant_id="tenant-atlas"
                ).get_secret_value()
                == "reviewed-application"
            )
            (config.secret_mount_root / config.secret_key).write_text("original")
            count = len(requests)
            with pytest.raises(SourceCredentialProjectionPendingError):
                resolve_discord_selection_credential_v1(
                    config, selected, store=store, tenant_id="tenant-atlas"
                )
            assert len(requests) == count
            (config.secret_mount_root / config.secret_key).write_text("reviewed-application")
            resolve_discord_selection_credential_v1(
                config, selected, store=store, tenant_id="tenant-atlas"
            )
            assert (
                store.load(
                    connector_installation_id=config.authority.connector_installation_id,
                    installation_generation=3,
                ).snapshot.state.value
                == "disconnected"
            )
            lifecycle = store.load(
                connector_installation_id=config.authority.connector_installation_id,
                installation_generation=4,
            )
            lifecycle.pause(installation_generation=4)
            assert current() is None
            count = len(requests)
            assert _post(cold.mounted_app, "/reconnect", "csrf", generation="4").status == 400
            assert len(requests) == count
        assert not responses
