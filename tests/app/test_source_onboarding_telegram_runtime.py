from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

import psycopg
import pytest

from fyralis.app import source_onboarding_telegram_runtime as runtime
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from tests.app.test_source_onboarding_telegram_bridge import _authority, _fixture, _ready
from tests.connectors.test_telegram_normalization import _configuration, _provider

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "https://fyralis.example"


def _config(tmp_path: Path) -> runtime.TelegramSourceOnboardingRuntimeConfigV1:
    authority = _authority().model_copy(
        update={"limits": _authority().limits.model_copy(update={"max_history_items_per_page": 5})}
    )
    path = tmp_path / "authority.json"
    path.write_text(authority.model_dump_json())
    path.chmod(0o600)
    return runtime.TelegramSourceOnboardingRuntimeConfigV1.model_validate_json(
        json.dumps(
            {
                "authority_path": str(path),
                "library_path": str(tmp_path / "libtdjson.so"),
                "native_pin_path": str(ROOT / "deploy/telegram/tdlib/native-pin-linux-amd64.json"),
                "session_root": str(tmp_path / "session"),
                "application_version": "test-v1",
                "session_secret_reference": {"secret_id": "vault://telegram/session"},
                "prepared_installation_path": str(tmp_path / "prepared.json"),
                "active_installation_path": str(tmp_path / "active.json"),
                "canary_item_limit": 5,
            }
        ),
        strict=True,
    )


def _environment() -> dict[str, str]:
    return {
        "FYRALIS_TELEGRAM_API_ID": "12345",
        "FYRALIS_TELEGRAM_API_HASH": "synthetic-hash",
        "FYRALIS_TELEGRAM_SESSION_KEY": "synthetic-key",
        "UNRELATED_SECRET": "never-inherit",
    }


def _history(
    *, count: int = 2, account: int = 900000001, malformed: bool = False, chat: int = -102
) -> bytes:
    provider = _provider()
    provider["messages"] = provider["messages"][:count]
    for message in provider["messages"]:
        message["chat_id"] = chat
    payload = b"{}" if malformed else json.dumps(provider).encode()
    return json.dumps(
        {
            "protocol_version": 1,
            "method": "history_page",
            "account_user_id": account,
            "chat_id": chat,
            "chat_ids": [],
            "request_cursor": None,
            "next_cursor": "bounded-more",
            "complete": False,
            "item_count": count,
            "provider_payload_base64": base64.b64encode(payload).decode(),
            "provider_payload_sha256": hashlib.sha256(payload).hexdigest(),
        }
    ).encode()


def test_telegram_runtime_config_rejects_coercion_relative_and_shared_artifacts(
    tmp_path: Path,
) -> None:
    values = _config(tmp_path).model_dump(mode="json")
    for changes in (
        {"canary_item_limit": "5"},
        {"session_root": "relative"},
        {"active_installation_path": values["prepared_installation_path"]},
        {"api_hash": "secret"},
    ):
        with pytest.raises(ValueError):
            runtime.TelegramSourceOnboardingRuntimeConfigV1.model_validate_json(
                json.dumps(values | changes), strict=True
            )


def test_telegram_owner_requires_secrets_before_process_start(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="secret reference"):
        runtime._TelegramOwner(_config(tmp_path), {})


def test_canary_rejects_index_count_without_parseable_message_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(tmp_path)
    installation = _configuration().model_copy(update={"enabled": False})
    installation = installation.model_copy(
        update={"limits": installation.limits.model_copy(update={"max_history_items_per_page": 5})}
    )
    config.prepared_installation_path.write_text(installation.model_dump_json())
    config.prepared_installation_path.chmod(0o600)
    history = json.loads(_history(malformed=True))
    history["chat_id"] = installation.selected_dialogs[0].chat_id

    class Transport:
        def exchange(self, request: bytes) -> bytes:
            method = json.loads(request)["method"]
            if method == "authorization_state":
                return _ready()
            if method == "account_identity":
                return _fixture("account.json")
            return json.dumps(history).encode()

    owner = runtime._TelegramOwner(config, _environment())
    monkeypatch.setattr(owner, "_open", lambda _path: Transport())
    with pytest.raises(runtime.TelegramOwnerDiagnosticError, match="canary"):
        owner.canary(installation, 5)
    history = json.loads(_history(chat=installation.selected_dialogs[0].chat_id))
    assert owner.canary(installation, 5) == 2
    assert not config.active_installation_path.exists()


@pytest.mark.parametrize("history", [_history(), _history(count=0)])
def test_composition_mount_canary_restart_and_exact_enabled_recovery(
    tmp_path: Path,
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    history: bytes,
) -> None:
    config = _config(tmp_path)
    events: list[tuple[str, str]] = []
    running: list[object] = []
    method_order: list[str] = []

    class Owner:
        def __init__(self, command: tuple[str, ...], **kwargs: object) -> None:
            assert not running
            assert kwargs["environment"] == {
                k: v for k, v in _environment().items() if k.startswith("FYRALIS_TELEGRAM_")
            }
            self.path = command[command.index("--configuration") + 1]
            events.append(("start", self.path))
            running.append(self)

        def exchange(self, request: bytes) -> bytes:
            method = json.loads(request)["method"]
            method_order.append(method)
            if method == "authorization_state":
                return _ready()
            if method == "account_identity":
                return _fixture("account.json")
            if method == "dialog_page":
                return _fixture("dialogs_page.json")
            assert method == "history_page"
            assert self.path == str(config.prepared_installation_path)
            assert json.loads(request)["chat_id"] == -102
            assert not runtime.read_telegram_installation_v1(Path(self.path)).enabled
            return history

        def close(self) -> None:
            events.append(("close", self.path))
            running.remove(self)

    monkeypatch.setattr(runtime, "TelegramOfficialOwnerProcessTransportV1", Owner)
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(postgres_database_url), tenant_id="tenant-acme"
    )

    def compose() -> runtime.TelegramSourceOnboardingRuntimeV1:
        return runtime.compose_telegram_source_onboarding_runtime_v1(
            config, tenant_id="tenant-acme", origin=ORIGIN, store=store, environment=_environment()
        )

    def post(
        value: runtime.TelegramSourceOnboardingRuntimeV1,
        path: str,
        fields: dict[str, str] | None = None,
    ) -> int:
        return value.mounted_app.handle(
            "POST",
            path,
            {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
            urlencode({"csrf_token": "csrf"} | (fields or {})).encode(),
            csrf_token="csrf",
        ).status

    first = compose()
    assert not events  # Lazy owner does not contact Telegram during server composition.
    assert post(first, "/refresh") == 303
    assert (
        post(
            first,
            "/selection",
            {
                "dialog_id": "-102",
                "audience_principal_id": "principal:team",
                "telegram_terms_acknowledged": "yes",
            },
        )
        == 303
    )
    assert not config.active_installation_path.exists()
    first.close()
    restored = compose()
    assert (
        "Restore Telegram session"
        in restored.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf").body.decode()
    )
    assert post(restored, "/canary") == 400
    assert post(restored, "/refresh") == 303
    valid_history = history
    history = _history(malformed=True)
    assert post(restored, "/canary") == 400
    assert restored.binding.lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
    assert post(restored, "/ready") == 400
    history = valid_history
    assert post(restored, "/canary") == 303
    assert method_order[-3:] == ["authorization_state", "account_identity", "history_page"]
    assert not running
    assert restored.binding.lifecycle.snapshot.state is SourceConnectionStateV1.CANARY_PASSED
    assert post(restored, "/ready") == 303
    assert post(restored, "/activate") == 303
    restored.close()
    recovered = compose()
    assert post(recovered, "/refresh") == 303
    assert recovered.binding.lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
    recovered.close()
    config.active_installation_path.unlink()
    with pytest.raises(ValueError, match="persisted enabled installation"):
        compose()
    assert not running
