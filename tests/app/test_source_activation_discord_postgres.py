"""Durable selected Discord REST gates with real native acquisition state."""

import json
from datetime import timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import (
    DiscordGovernedRestWorkerV1,
    DiscordRestCaptureV1,
    PersistedDiscordRestRawNormalizerV1,
    discord_acquisition_installation_v1,
)
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_source_activation_discord import VERSIONS
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, _authority, _message
from tests.connectors.test_chat_native_transport import NOW
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


class CrashAfterSeal(InMemoryRawObjectStore):
    fail = True

    def put_if_absent(self, key, content, content_digest):
        receipt = super().put_if_absent(key, content, content_digest)
        if self.fail:
            self.fail = False
            raise RuntimeError("synthetic after-seal-before-prepare crash")
        return receipt


class LostConfirmBroker(InMemoryRawBroker):
    fail = True

    def publish_confirmed(self, **kwargs):
        receipt = super().publish_confirmed(**kwargs)
        if self.fail:
            self.fail = False
            raise RuntimeError("synthetic publish-before-confirm crash")
        return receipt


@pytest.mark.postgres
@pytest.mark.parametrize("fault", ["seal_before_prepare", "publish_before_confirm"])
def test_discord_seal_before_prepare_restart_retains_original_clock_cursor_and_body(fault):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        state = PostgresAcquisitionState(connect)
        selection = CurrentDiscordSelectionV1(
            _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
        )
        reference = "secret://fixture/discord"
        installation = discord_acquisition_installation_v1(
            selection, credential_reference=reference
        )
        state.register_installation(installation, now=NOW)
        resource = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=ENGINEERING,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state.register_resource(resource, now=NOW)
        objects = CrashAfterSeal() if fault == "seal_before_prepare" else InMemoryRawObjectStore()
        broker = LostConfirmBroker() if fault == "publish_before_confirm" else InMemoryRawBroker()
        raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
        with mock_source([(200, {"Content-Type": "application/json"}, raw)]) as (
            base_url,
            requests,
        ):

            def client(current, budget):
                assert current == selection
                return DiscordOnboardingRestClientV1(
                    SecretStr("fixture"),
                    base_url=base_url,
                    request_budget=budget,
                    limits=SourceHttpLimitsV1(max_attempts=1),
                )

            def worker():
                return DiscordGovernedRestWorkerV1(
                    state=state,
                    selection=selection,
                    load_current=lambda: selection,
                    credential_reference=reference,
                    new_client=client,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id="discord-native-proof",
                )

            with pytest.raises(RuntimeError, match="crash"):
                worker().process_one(now=NOW)
            assert len(broker.messages) == (1 if fault == "publish_before_confirm" else 0)
            assert state.cursor(installation, resource).cursor_version == 0
            recovered = worker().process_one(now=NOW + timedelta(minutes=2))
            assert recovered is not None
            assert recovered.receipt.captured_at == NOW
            assert len(requests) == 1
            sealed = objects.read(recovered.receipt.object_receipt.object_key)
            capture = DiscordRestCaptureV1.model_validate_json(sealed, strict=True)
            assert capture.body() == raw
            assert capture.upper_bound == NOW
            assert capture.captured_at == NOW
            assert recovered.cursor.cursor_version == 1

            normalizer = PersistedDiscordRestRawNormalizerV1(
                state=state,
                load_current=lambda: selection,
                producer_versions=VERSIONS,
                credential_reference=reference,
            )
            delivery = RawDeliveryV1(
                stream_name="fyralis.v1.raw.discord",
                partition=0,
                offset=0,
                message=broker.messages[0],
            )
            (output,) = normalizer(
                deserialize_raw_capture_message(delivery.message), sealed, delivery
            )
            envelope = deserialize_normalized_envelope(output.payload)
            assert envelope.root.raw_lineage.raw_content_digest == recovered.receipt.page_digest
            assert envelope.root.payload.content == "Selected channel body"
            assert len(broker.messages) == 1


@pytest.mark.postgres
def test_discord_binding_preserves_resources_and_renews_only_durable_cycle_clients():
    from fyralis.app.source_activation_discord import DiscordActivationBindingProviderV1
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionLifecycleV1,
        SourceSecretReferenceV1,
    )
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        state = PostgresAcquisitionState(connect)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        authority = _authority().model_copy(
            update={
                "enabled": True,
                "limits": _authority().limits.model_copy(update={"maximum_calls": 1}),
            }
        )
        selection = CurrentDiscordSelectionV1(authority, (ENGINEERING,))
        reference = "secret://fixture/discord"
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=3, secret_reference=SourceSecretReferenceV1(secret_id=reference)
        )
        lifecycle.record_authority_verified(
            installation_generation=3,
            authority_reference=f"discord-installation:{authority.application_id}:{authority.bot_user_id}:{authority.guild_id}",
        )
        lifecycle.record_scope_selected(installation_generation=3, scope_ids=(ENGINEERING,))
        lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
        lifecycle.record_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        created_clients = []
        clock = [NOW]
        raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
        responses = [
            (200, {"Content-Type": "application/json"}, body)
            for body in (b"[]", raw, b"[]", b"[]", b"[]")
        ]
        with mock_source(responses) as (base_url, requests):

            def client(current, budget):
                assert current == selection and budget == 1
                value = DiscordOnboardingRestClientV1(
                    SecretStr("fixture"),
                    base_url=base_url,
                    request_budget=budget,
                    limits=SourceHttpLimitsV1(max_attempts=1),
                )
                created_clients.append(value)
                return value

            def provider(start=NOW - timedelta(days=1), end=NOW):
                return DiscordActivationBindingProviderV1(
                    state=state,
                    load_current=lambda: selection,
                    load_lifecycle=lambda current: store.load(
                        connector_installation_id=current.authority.connector_installation_id,
                        installation_generation=current.authority.installation_generation,
                    ),
                    new_client=client,
                    credential_reference=reference,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    backfill_start=start,
                    backfill_end=end,
                    owner_id="discord-cycle-proof",
                    now=lambda: clock[0],
                )

            binding_provider = provider()
            (binding,) = binding_provider()
            installation = discord_acquisition_installation_v1(
                selection, credential_reference=reference
            )
            originals = state.registered_resources(installation)
            assert len(originals) == 2 and {r.resource_id for r in originals} == {ENGINEERING}
            completed = []
            for seconds in (0, 1, 61, 122, 183):
                clock[0] = NOW + timedelta(seconds=seconds)
                binding.runner.process_once(
                    on_initial_backfill_complete=lambda: completed.append(True)
                )
            assert completed
            assert len(created_clients) == 5 and len(requests) == 5
            assert len(broker.messages) == 5
            # A later process start must retain the originally registered history window.
            clock[0] = NOW + timedelta(days=1)
            provider(start=NOW, end=NOW + timedelta(hours=1))()
            assert state.registered_resources(installation) == originals
            outside = "200000000000000077"
            with pytest.raises(PermissionError):
                selection.message_request(channel_id=outside)
            assert all(outside not in path for path, _ in requests)


@pytest.mark.postgres
def test_discord_malformed_sealed_body_is_preserved_and_reviewed_successor_completes(tmp_path):
    from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_discord_runtime import (
        compose_discord_source_onboarding_runtime_v1,
    )
    from fyralis.connectors.discord import DiscordNativeIngestionError
    from tests.app.test_source_onboarding_discord_runtime import (
        GUILD,
        ORIGIN,
        _config,
        _discovery_responses,
        _identity_responses,
        _post,
        _project_token,
    )

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        state = PostgresAcquisitionState(connect)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        from fyralis.app.source_connection_lifecycle import (
            SourceConnectionLifecycleV1,
            SourceSecretReferenceV1,
        )

        predecessor = SourceConnectionLifecycleV1(
            connector_installation_id=_authority().connector_installation_id,
            installation_generation=3,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        predecessor.record_authorization_ready(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(
                secret_id="secret://kubernetes/fyralis/discord-bot/bot-token"
            ),
        )
        predecessor.record_authority_verified(
            installation_generation=3,
            authority_reference=f"discord-installation:{_authority().application_id}:{_authority().bot_user_id}:{_authority().guild_id}",
        )
        predecessor.record_scope_selected(installation_generation=3, scope_ids=(ENGINEERING,))
        predecessor.record_bounded_canary_passed(installation_generation=3, item_count=1)
        predecessor.record_ready(installation_generation=3)
        predecessor.activate(installation_generation=3)
        original = CurrentDiscordSelectionV1(
            _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
        )
        current = [original]
        reference = "secret://kubernetes/fyralis/discord-bot/bot-token"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
        responses = [(200, {"Content-Type": "application/json"}, b"[{}]")]
        responses += _discovery_responses() + _identity_responses() + _identity_responses()
        responses += [(200, {"Content-Type": "application/json"}, raw)] * 2
        with mock_source(responses) as (base_url, requests):

            def client(selection, budget):
                return DiscordOnboardingRestClientV1(
                    SecretStr("fixture"),
                    base_url=base_url,
                    request_budget=budget,
                    limits=SourceHttpLimitsV1(max_attempts=1),
                )

            def register(selection):
                installation = discord_acquisition_installation_v1(
                    selection, credential_reference=reference
                )
                state.register_installation(installation, now=NOW)
                resource = AcquisitionResourceV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    resource_id=ENGINEERING,
                    lane=AcquisitionLaneV1.BACKFILL,
                    range_start=NOW - timedelta(days=1),
                    range_end=NOW,
                )
                state.register_resource(resource, now=NOW)
                return DiscordGovernedRestWorkerV1(
                    state=state,
                    selection=selection,
                    load_current=lambda: current[0],
                    credential_reference=reference,
                    new_client=client,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id="discord-correction-proof",
                )

            old_worker = register(original)
            with pytest.raises(DiscordNativeIngestionError):
                old_worker.process_one(now=NOW)
            assert not broker.messages
            # Retrying retained failed bytes must not refetch or overwrite provider content.
            with pytest.raises(DiscordNativeIngestionError):
                old_worker.process_one(now=NOW + timedelta(seconds=1))
            assert len(requests) == 1
            current[0] = None
            predecessor.require_action(installation_generation=3)
            predecessor.disconnect(installation_generation=3)
            store.start_successor(
                connector_installation_id=original.authority.connector_installation_id,
                predecessor_generation=3,
            )
            base_configuration = _config(tmp_path, base_url)
            config = base_configuration.model_copy(
                update={
                    "authority": base_configuration.authority.model_copy(
                        update={"installation_generation": 4}
                    ),
                    "disabled_authority_path": base_configuration.disabled_authority_path.parent
                    / "generation-4"
                    / base_configuration.disabled_authority_path.name,
                    "verified_authority_path": base_configuration.verified_path().parent
                    / "generation-4"
                    / base_configuration.verified_path().name,
                    "activation_directory": base_configuration.activation_directory
                    / "generation-4",
                }
            )
            runtime = compose_discord_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-atlas",
                origin=ORIGIN,
                store=store,
                patch_secret=_project_token(config.secret_mount_root),
            )
            app = runtime.mounted_app

            def post(path, **values):
                return _post(app, path, "csrf", generation="4", **values)

            assert post("/connect", bot_token="fixture").status == 303
            assert post("/guild", guild_id=GUILD).status == 303
            assert post("/selection", channel_id=[ENGINEERING]).status == 303
            assert post("/canary").status == 303
            assert post("/ready").status == 303
            assert post("/activate").status == 303
            corrected = load_current_discord_selection_v1(
                config, store=store, tenant_id="tenant-atlas"
            )
            assert corrected is not None and corrected.authority.installation_generation == 4
            assert (
                load_current_discord_selection_v1(
                    base_configuration, store=store, tenant_id="tenant-atlas"
                )
                == corrected
            )
            current[0] = corrected
            count = len(requests)
            with pytest.raises(PermissionError):
                old_worker.process_one(now=NOW + timedelta(minutes=1))
            assert len(requests) == count
            result = register(corrected).process_one(now=NOW + timedelta(minutes=2))
            assert result is not None and len(broker.messages) == 1
            assert len(requests) == 14
