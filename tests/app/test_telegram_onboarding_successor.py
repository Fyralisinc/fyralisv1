"""Guided Telegram reconnect: exact owner, fresh disabled scope, native HTTP restart."""

from __future__ import annotations

import json
from urllib.parse import urlencode

import pytest

from fyralis.app import source_onboarding_telegram_runtime as runtime
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding_telegram_managed import (
    compose_telegram_source_onboarding_runtime_v2,
)
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    telegram_runtime_generation_v1,
)
from tests.app.test_source_onboarding_telegram_bridge import _fixture, _ready
from tests.app.test_source_onboarding_telegram_runtime import _history
from tests.app.test_telegram_app_credentials import (
    FakePatch,
    SimulatedCrash,
    guided_config,
    key_fingerprint,
)
from tests.app.test_telegram_app_credentials import (
    telegram_source_store as _telegram_source_store,
)

ORIGIN = "https://fyralis.example"
telegram_source_store = _telegram_source_store


@pytest.mark.parametrize("crash", [None, "before_patch", "after_patch"])
def test_guided_telegram_reconnect_creates_fresh_reviewed_successor_over_native_http(
    tmp_path,
    telegram_source_store,
    monkeypatch,
    crash,
):
    _exercise_guided_telegram(tmp_path, telegram_source_store, monkeypatch, crash=crash)


def test_active_managed_poll_wrong_app_mount_blocks_sdk_and_restores_same_grant(
    tmp_path, telegram_source_store, monkeypatch
):
    _exercise_guided_telegram(
        tmp_path, telegram_source_store, monkeypatch, crash=None, active_wrong_mount=True
    )


def _exercise_guided_telegram(
    tmp_path, telegram_source_store, monkeypatch, *, crash, active_wrong_mount=False
):
    config = guided_config(tmp_path)
    patch = FakePatch(config)
    calls = []
    running = []
    account = [900000001]
    requests = []

    class Owner:
        def __init__(self, command, **kwargs):
            assert not running
            self.path = command[command.index("--configuration") + 1]
            calls.append(("start", self.path))
            running.append(self)

        def exchange(self, request):
            requests.append(request)
            method = json.loads(request)["method"]
            calls.append(("request", method))
            if method == "authorization_state":
                return _ready()
            if method == "account_identity":
                response = json.loads(_fixture("account.json"))
                response["account"]["user_id"] = account[0]
                return json.dumps(response).encode()
            if method == "dialog_page":
                return _fixture("dialogs_page.json")
            assert method == "history_page"
            return _history()

        def close(self):
            running.remove(self)
            calls.append(("close", self.path))

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", Owner)
    store = telegram_source_store

    def compose():
        return compose_telegram_source_onboarding_runtime_v2(
            config,
            tenant_id="tenant-acme",
            origin=ORIGIN,
            store=store,
            environment={},
            patch_secret=patch,
        )

    def post(value, path, generation=3, **fields):
        return value.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode(
                {"csrf_token": "csrf", "installation_generation": str(generation)} | fields
            ).encode(),
            csrf_token="csrf",
        )

    current = compose()
    assert not calls
    app_page = current.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
    assert b"my.telegram.org" in app_page.body
    assert b'name="api_id"' in app_page.body and b'name="api_hash"' in app_page.body
    assert b'name="session_key"' not in app_page.body
    invalid = post(current, "/app/save", api_id="invalid", api_hash="bad")
    assert invalid.status == 400 and b"API ID" in invalid.body and not calls
    if crash:
        patch.fault = crash
        with pytest.raises(SimulatedCrash):
            post(current, "/app/save", api_id="12345", api_hash="a" * 32)
        pending = config.app_credentials.staging_directory / "generation-3" / "app.pending.json"
        original_key = key_fingerprint(pending.read_bytes())
        current.close()
        patch.fault = None
        current = compose()
    assert post(current, "/app/save", api_id="12345", api_hash="a" * 32).status == 303
    key_before = key_fingerprint(patch.value)
    if crash:
        assert key_before == original_key
    assert post(current, "/refresh").status == 400 and not calls
    patch.mount()
    assert post(current, "/app/confirm").status == 303
    assert post(current, "/refresh").status == 303
    calls_before = len(calls)
    patch.mount(b"{}")
    assert post(current, "/refresh").status == 400
    assert len([item for item in calls[calls_before:] if item[0] == "request"]) == 0
    patch.mount()
    assert post(current, "/refresh").status == 303
    assert (
        post(
            current,
            "/selection",
            dialog_id="-102",
            audience_principal_id="principal:team",
            telegram_terms_acknowledged="yes",
        ).status
        == 303
    )
    assert post(current, "/canary").status == 303
    assert post(current, "/ready").status == 303
    assert post(current, "/activate").status == 303
    assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
    old_bridge = current.current_runtime().mounted_app._bridge
    original = config.active_installation_path.read_bytes()
    poll = (
        current.acquisition_transport
        if active_wrong_mount
        else runtime.TelegramManagedActiveTransportV2(
            config, store=store, tenant_id="tenant-acme", environment={}
        )
    )
    poll.exchange(b'{"protocol_version":1,"method":"authorization_state"}')
    if active_wrong_mount:
        from fyralis.app.telegram_app_credentials import TelegramAppProjectionPending
        from fyralis.connectors.telegram import TelegramAcquisitionClientV1

        approved = poll.current_configuration()
        lifecycle_before = current.binding.current_lifecycle().snapshot
        versions = store.credential_version_store(
            source_key="telegram_app",
            connector_installation_id="telegram-acme",
            installation_generation=3,
        )
        version_before = versions.active()
        client = TelegramAcquisitionClientV1(
            approved, poll, current_configuration=poll.current_configuration
        )
        baseline = client.fetch_history_page(-102, cursor=None)
        original_request = requests[-1]
        sdk_calls = len(requests)
        assert running and approved.enabled
        patch.mount(b"{}")
        with pytest.raises(TelegramAppProjectionPending):
            client.fetch_history_page(-102, cursor=None)
        assert len(requests) == sdk_calls and not running
        assert poll.current_configuration() == approved
        assert current.binding.current_lifecycle().snapshot == lifecycle_before
        assert versions.active() == version_before and versions.pending() is None
        assert config.active_installation_path.read_bytes() == original
        patch.mount()
        restored = client.fetch_history_page(-102, cursor=None)
        assert len(requests) == sdk_calls + 1
        assert requests[-1] == original_request
        assert restored == baseline
        assert poll.current_configuration() == approved
        assert current.binding.current_lifecycle().snapshot == lifecycle_before
        assert versions.active() == version_before and versions.pending() is None
        current.close()
        assert not running
        return
    busy = post(current, "/refresh")
    assert busy.status == 400 and b"Pause current capture" in busy.body
    assert post(current, "/pause").status == 303
    assert poll.current_configuration() is None
    assert not running
    assert post(current, "/reconnect").status == 303
    assert (
        store.latest_generation(connector_installation_id="telegram-acme", minimum_generation=3)
        == 4
    )
    assert config.active_installation_path.read_bytes() == original
    assert current.binding.current_lifecycle().snapshot.installation_generation == 4
    assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    request_count = len(calls)
    with pytest.raises(SourceConnectionGenerationError):
        old_bridge.refresh(installation_generation=3)
    assert len(calls) == request_count
    current.close()

    current = compose()
    assert not running
    request_count = len(calls)
    assert post(current, "/refresh", generation=3).status == 400
    assert len(calls) == request_count
    selected = telegram_runtime_generation_v1(config, 4)
    assert not selected.prepared_installation_path.exists()
    assert post(current, "/app/reuse", generation=4).status == 303
    assert key_fingerprint(patch.value) == key_before
    assert post(current, "/app/confirm", generation=4).status == 400
    patch.mount()
    assert post(current, "/app/confirm", generation=4).status == 303
    account[0] = 42
    dialogs_before = calls.count(("request", "dialog_page"))
    wrong = post(current, "/refresh", generation=4)
    assert wrong.status == 400 and b"originally reviewed Telegram account" in wrong.body
    assert calls.count(("request", "dialog_page")) == dialogs_before
    assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.SETUP
    account[0] = 900000001
    assert post(current, "/refresh", generation=4).status == 303
    assert post(current, "/canary", generation=4).status == 400
    assert (
        post(
            current,
            "/selection",
            generation=4,
            dialog_id="-102",
            audience_principal_id="principal:team",
            telegram_terms_acknowledged="yes",
        ).status
        == 303
    )
    current.close()
    current = compose()
    assert not running
    assert post(current, "/canary", generation=4).status == 400
    assert post(current, "/refresh", generation=4).status == 303
    assert post(current, "/canary", generation=4).status == 303
    assert post(current, "/ready", generation=4).status == 303
    assert post(current, "/activate", generation=4).status == 303
    assert current.binding.current_lifecycle().snapshot.state is SourceConnectionStateV1.ACTIVE
    assert (
        load_current_telegram_configuration_v2(
            config, store=store, tenant_id="tenant-acme"
        ).installation_generation
        == 4
    )
    assert config.active_installation_path.read_bytes() == original
    current.close()


def test_verified_unactivated_app_correction_requires_fresh_reviewed_generation(
    tmp_path, telegram_source_store, monkeypatch
):
    config = guided_config(tmp_path)
    patch = FakePatch(config)
    opened_app_ids = []

    class Owner:
        def __init__(self, command, **kwargs):
            opened_app_ids.append(kwargs["environment"]["FYRALIS_TELEGRAM_API_ID"])

        def exchange(self, request):
            method = json.loads(request)["method"]
            return {
                "authorization_state": _ready,
                "account_identity": lambda: _fixture("account.json"),
                "dialog_page": lambda: _fixture("dialogs_page.json"),
                "history_page": _history,
            }[method]()

        def close(self):
            pass

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", Owner)
    current = compose_telegram_source_onboarding_runtime_v2(
        config,
        tenant_id="tenant-acme",
        origin=ORIGIN,
        store=telegram_source_store,
        environment={},
        patch_secret=patch,
    )

    def post(path, generation=3, **fields):
        return current.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode(
                {"csrf_token": "csrf", "installation_generation": str(generation)} | fields
            ).encode(),
            csrf_token="csrf",
        )

    assert post("/app/save", api_id="12345", api_hash="a" * 32).status == 303
    key_before = key_fingerprint(patch.value)
    patch.mount()
    assert post("/app/confirm").status == 303
    assert post("/refresh").status == 303
    assert (
        current.binding.current_lifecycle().snapshot.state
        is SourceConnectionStateV1.AUTHORITY_VERIFIED
    )
    rejected = post("/app/save", api_id="54321", api_hash="b" * 32)
    assert rejected.status == 400 and b"Reconnect" in rejected.body
    assert b'action="/sources/telegram/setup/reconnect"' in rejected.body
    assert post("/reconnect").status == 303
    assert not config.active_installation_path.exists()
    assert post("/app/save", generation=4, api_id="54321", api_hash="b" * 32).status == 303
    assert key_fingerprint(patch.value) == key_before
    patch.mount()
    assert post("/app/confirm", generation=4).status == 303
    assert post("/refresh", generation=4).status == 303
    assert post("/canary", generation=4).status == 400
    assert (
        post(
            "/selection",
            generation=4,
            dialog_id="-102",
            audience_principal_id="principal:team",
            telegram_terms_acknowledged="yes",
        ).status
        == 303
    )
    assert post("/canary", generation=4).status == 303
    assert post("/ready", generation=4).status == 303
    assert post("/activate", generation=4).status == 303
    selected = load_current_telegram_configuration_v2(
        config, store=telegram_source_store, tenant_id="tenant-acme"
    )
    assert selected is not None and selected.installation_generation == 4
    assert "12345" in opened_app_ids and "54321" in opened_app_ids
    current.close()
