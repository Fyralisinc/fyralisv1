from __future__ import annotations

import pytest

from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_onboarding_telegram_runtime import TelegramManagedActiveTransportV2
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    telegram_runtime_generation_v1,
)
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors.telegram import TelegramAcquisitionError
from tests.app.test_source_onboarding_telegram_runtime import _config, _environment
from tests.connectors.test_telegram_normalization import _configuration


class Store:
    def __init__(self):
        self.states = {}

    def latest_generation(self, *, connector_installation_id, minimum_generation):
        return max(self.states, default=minimum_generation)

    def load(self, *, connector_installation_id, installation_generation):
        return self.states.get(installation_generation)


def _managed_config(tmp_path, monkeypatch):
    from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
    from fyralis.app.telegram_app_credentials import TelegramAppCredentialConfigV1

    config = _config(tmp_path)
    config = config.model_copy(
        update={
            "app_credentials": TelegramAppCredentialConfigV1(
                secret_target=KubernetesSecretTargetV1(
                    "synthetic", "telegram-app-credentials", "credential"
                ),
                secret_mount_root=tmp_path / "mount",
                staging_directory=tmp_path / "app-staging",
            )
        }
    )
    # These gates isolate owner exclusion/current rotation; app custody has its own native gate.
    monkeypatch.setattr(
        "fyralis.app.source_onboarding_telegram_runtime.load_telegram_app_environment_v1",
        lambda *args, **kwargs: _environment(),
    )
    return config


def _installation(config, generation):
    authority = _load_authority(config.authority_path)
    return _configuration(
        generation=generation,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
    ).model_copy(
        update={
            "tenant_id": authority.tenant_id,
            "account_owner_principal_id": authority.account_owner_principal_id,
            "limits": authority.limits,
        }
    )


def _lifecycle(config, installation, *, commit_transition=None):
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        canary_item_limit=config.canary_item_limit,
        commit_transition=commit_transition,
    )
    generation = installation.installation_generation
    lifecycle.record_authorization_ready(
        installation_generation=generation,
        secret_reference=config.session_secret_reference,
    )
    lifecycle.record_authority_verified(
        installation_generation=generation,
        authority_reference=f"telegram-user://{installation.expected_account_user_id}",
    )
    lifecycle.record_scope_selected(
        installation_generation=generation,
        scope_ids=tuple(
            f"telegram-dialog://{item.chat_id}" for item in installation.selected_dialogs
        ),
    )
    lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
    lifecycle.record_ready(installation_generation=generation)
    lifecycle.activate(installation_generation=generation)
    return lifecycle


def _save(config, installation):
    selected = telegram_runtime_generation_v1(config, installation.installation_generation)
    authority = _load_authority(config.authority_path).model_copy(
        update={
            "installation_generation": installation.installation_generation,
        }
    )
    for path, value in (
        (selected.authority_path, authority),
        (selected.prepared_installation_path, installation.model_copy(update={"enabled": False})),
        (selected.active_installation_path, installation),
    ):
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_text(value.model_dump_json())
        path.chmod(0o600)
    return selected


def test_current_loader_follows_cold_reviewed_successor_without_predecessor_fallback(tmp_path):
    config = _config(tmp_path)
    store = Store()
    first = _installation(config, 3)
    _save(config, first)
    store.states[3] = _lifecycle(config, first)
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme")
        == first
    )
    store.states[4] = SourceConnectionLifecycleV1(
        connector_installation_id=first.connector_installation_id,
        installation_generation=4,
        canary_item_limit=5,
    )
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme") is None
    )
    current = _installation(config, 4)
    selected = _save(config, current)
    store.states[4] = _lifecycle(config, current)
    assert selected.session_root == config.session_root
    assert selected.active_installation_path != config.active_installation_path
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme")
        == current
    )
    store.states[4].pause(installation_generation=4)
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme") is None
    )
    store.states[4].resume_to_ready(installation_generation=4)
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme") is None
    )
    store.states[4].activate(installation_generation=4)
    assert (
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme")
        == current
    )


@pytest.mark.parametrize(
    "changed", ["tenant", "source", "owner", "account", "app", "prepared", "mode"]
)
def test_current_loader_rejects_unreviewed_or_foreign_successor(tmp_path, changed):
    config = _config(tmp_path)
    store = Store()
    first = _installation(config, 3)
    _save(config, first)
    current = _installation(config, 4)
    selected = _save(config, current)
    store.states[3] = _lifecycle(config, first)
    store.states[4] = _lifecycle(config, current)
    if changed == "mode":
        selected.active_installation_path.chmod(0o644)
    elif changed == "prepared":
        selected.prepared_installation_path.unlink()
        assert (
            load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme")
            is None
        )
        return
    else:
        changes = {
            "tenant": {"tenant_id": "tenant-foreign"},
            "source": {"source_instance_id": "telegram:foreign"},
            "owner": {"account_owner_principal_id": "principal:foreign"},
            "account": {"expected_account_user_id": 42},
            "app": {
                "api_id_reference": current.api_id_reference.model_copy(
                    update={"variable_name": "FOREIGN_APP"}
                )
            },
        }[changed]
        current = current.model_copy(update=changes)
        # Even a matching disabled+enabled pair cannot replace the configured account/app owner.
        _save(config, current)
    with pytest.raises((PermissionError, ValueError)):
        load_current_telegram_configuration_v2(config, store=store, tenant_id="tenant-acme")


def test_managed_owner_is_lazy_follows_successor_closes_on_pause_and_recovers_cold(
    tmp_path, monkeypatch
):
    config = _managed_config(tmp_path, monkeypatch)
    store = Store()
    first = _installation(config, 3)
    _save(config, first)
    store.states[3] = _lifecycle(config, first)
    events = []
    running = []
    after_exchange = None

    class Owner:
        def __init__(self, selected, environment, **kwargs):
            assert not running
            self.path = selected.active_installation_path
            self.session_root = selected.session_root
            events.append(("start", self.path))
            running.append(self)

        def exchange_active(self, request):
            if after_exchange is not None:
                after_exchange()
            return b"bounded-native-response"

        def close(self):
            events.append(("close", self.path))
            running.remove(self)

    monkeypatch.setattr("fyralis.app.source_onboarding_telegram_runtime._TelegramOwner", Owner)
    transport = TelegramManagedActiveTransportV2(
        config,
        store=store,
        tenant_id="tenant-acme",
        environment=_environment(),
    )
    assert events == []
    assert transport.current_configuration() == first and events == []
    assert transport.exchange(b"bounded-request") == b"bounded-native-response"
    current = _installation(config, 4)
    selected = _save(config, current)
    store.states[4] = _lifecycle(config, current)
    assert transport.exchange(b"bounded-request") == b"bounded-native-response"
    assert events[-2:] == [
        ("close", config.active_installation_path),
        ("start", selected.active_installation_path),
    ]
    assert running[0].session_root == config.session_root
    store.states[4].pause(installation_generation=4)
    assert transport.current_configuration() is None and not running
    with pytest.raises(TelegramAcquisitionError, match="restore approved"):
        transport.exchange(b"bounded-request")
    store.states[4].resume_to_ready(installation_generation=4)
    store.states[4].activate(installation_generation=4)
    cold = TelegramManagedActiveTransportV2(
        config,
        store=store,
        tenant_id="tenant-acme",
        environment=_environment(),
    )
    assert cold.exchange(b"bounded-request") == b"bounded-native-response"

    def pause_after_exchange():
        store.states[4].pause(installation_generation=4)

    after_exchange = pause_after_exchange
    with pytest.raises(TelegramAcquisitionError, match="changed during native read"):
        cold.exchange(b"bounded-request")
    assert not running


def test_current_loader_survives_durable_successor_and_pause_with_fresh_store(
    tmp_path,
    postgres_database_url,
):
    import psycopg

    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1

    config = _config(tmp_path)

    def store():
        return PostgresSourceConnectionStoreV1(
            lambda: psycopg.connect(postgres_database_url), tenant_id="tenant-acme"
        )

    first = _installation(config, 3)
    _save(config, first)
    lifecycle = _lifecycle(config, first, commit_transition=store().commit_transition)
    assert (
        load_current_telegram_configuration_v2(config, store=store(), tenant_id="tenant-acme")
        == first
    )
    lifecycle.disconnect(installation_generation=3)
    successor = store().start_successor(
        connector_installation_id=first.connector_installation_id,
        predecessor_generation=3,
    )
    assert successor.snapshot.installation_generation == 4
    assert (
        load_current_telegram_configuration_v2(config, store=store(), tenant_id="tenant-acme")
        is None
    )
    current = _installation(config, 4)
    _save(config, current)
    lifecycle = _lifecycle(config, current, commit_transition=store().commit_transition)
    assert (
        load_current_telegram_configuration_v2(config, store=store(), tenant_id="tenant-acme")
        == current
    )
    lifecycle.pause(installation_generation=4)
    assert (
        load_current_telegram_configuration_v2(config, store=store(), tenant_id="tenant-acme")
        is None
    )


def test_managed_session_excludes_two_native_process_owners_then_allows_explicit_handoff(
    tmp_path,
    monkeypatch,
):
    config = _managed_config(tmp_path, monkeypatch)
    store = Store()
    current = _installation(config, 3)
    _save(config, current)
    store.states[3] = _lifecycle(config, current)
    events = []

    class Process:
        def __init__(self, command, **kwargs):
            events.append("start")

        def exchange(self, request):
            return b"bounded-native-response"

        def close(self):
            events.append("close")

    monkeypatch.setattr(
        "fyralis.app.source_onboarding_telegram_runtime.TelegramOfficialOwnerProcessTransportV1",
        Process,
    )
    first = TelegramManagedActiveTransportV2(
        config,
        store=store,
        tenant_id="tenant-acme",
        environment=_environment(),
    )
    second = TelegramManagedActiveTransportV2(
        config,
        store=store,
        tenant_id="tenant-acme",
        environment=_environment(),
    )
    try:
        assert (
            first.exchange(b'{"protocol_version":1,"method":"authorization_state"}')
            == b"bounded-native-response"
        )
        with pytest.raises(TelegramAcquisitionError, match="session is in use"):
            second.exchange(b'{"protocol_version":1,"method":"authorization_state"}')
        assert events == ["start"]
        first.close()
        assert (
            second.exchange(b'{"protocol_version":1,"method":"authorization_state"}')
            == b"bounded-native-response"
        )
        assert events == ["start", "close", "start"]
    finally:
        first.close()
        second.close()
