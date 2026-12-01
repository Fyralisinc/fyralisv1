from __future__ import annotations

import base64
import json
from pathlib import Path
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app.discord_sourceauthority import (
    CurrentDiscordSelectionV1,
    load_current_discord_selection_v1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionTransitionReceiptV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_discord_http import discord_bot_install_url_v1
from fyralis.app.source_onboarding_discord_runtime import (
    DiscordSourceOnboardingRuntimeConfigV1,
    compose_discord_source_onboarding_runtime_v1,
)
from fyralis.connectors.discord import (
    DISCORD_API_BASE,
    DiscordNativeAuthorityV1,
    DiscordNativeRequestV1,
    DiscordOnboardingRestClientV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.foundation import SourceInstanceId, TenantId
from tests.connectors.test_source_http import mock_source

APP = "100000000000000001"
BOT = "100000000000000002"
GUILD = "100000000000000003"
ENGINEERING = "200000000000000001"
FINANCE = "200000000000000002"
ORIGIN = "https://fyralis.example"


class _MemoryStore:
    def __init__(self) -> None:
        self.snapshot: SourceConnectionSnapshotV1 | None = None
        self.receipts: list[SourceConnectionTransitionReceiptV1] = []
        self.versions = {}

    def credential_version_store(self, **identity):
        from tests.app.test_source_onboarding_machine_runtime import MemoryCredentialVersions

        key = (
            identity["source_key"],
            identity["connector_installation_id"],
            identity["installation_generation"],
        )
        if key not in self.versions:
            self.versions[key] = MemoryCredentialVersions()
        return self.versions[key]

    def latest_generation(self, *, connector_installation_id: str, minimum_generation: int) -> int:
        del connector_installation_id
        return self.snapshot.installation_generation if self.snapshot else minimum_generation

    def load(self, **_kwargs) -> SourceConnectionLifecycleV1 | None:  # type: ignore[no-untyped-def]
        if (
            self.snapshot is None
            or _kwargs.get("installation_generation") != self.snapshot.installation_generation
        ):
            return None
        return SourceConnectionLifecycleV1.restore(
            snapshot=self.snapshot,
            receipts=tuple(self.receipts),
            commit_transition=self.commit_transition,
        )

    def commit_transition(
        self,
        previous: SourceConnectionSnapshotV1,
        replacement: SourceConnectionSnapshotV1,
        receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if self.snapshot is not None and previous != self.snapshot:
            raise AssertionError("stale test writer")
        self.snapshot = replacement
        self.receipts.append(receipt)


def _authority() -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("discord:atlas"),
        connector_installation_id="discord-atlas",
        installation_generation=3,
        application_id=APP,
        bot_user_id=BOT,
        guild_id=GUILD,
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="DISCORD_BOT_TOKEN"),
        granted_intents=frozenset(
            {"GUILDS", "GUILD_MESSAGES", "GUILD_MESSAGE_REACTIONS", "MESSAGE_CONTENT"}
        ),
    )


def _config(tmp_path: Path, base_url: str) -> DiscordSourceOnboardingRuntimeConfigV1:
    mount = tmp_path / "secret"
    mount.mkdir(exist_ok=True)
    return DiscordSourceOnboardingRuntimeConfigV1(
        authority=_authority(),
        api_base_url=base_url,
        http_limits=SourceHttpLimitsV1(max_attempts=1),
        canary_item_limit=2,
        canary_maximum_calls=10,
        secret_namespace="fyralis",
        secret_name="discord-bot",
        secret_mount_root=mount,
        disabled_authority_path=tmp_path / "disabled/discord.json",
        activation_directory=tmp_path / "active",
    )


def test_config_accepts_the_official_discord_api_base(tmp_path: Path) -> None:
    assert _config(tmp_path, DISCORD_API_BASE).api_base_url == DISCORD_API_BASE


def test_customer_owned_bot_install_url_is_guild_bound_and_read_only() -> None:
    assert discord_bot_install_url_v1(application_id=APP, guild_id=GUILD) == (
        "https://discord.com/oauth2/authorize?client_id=100000000000000001&"
        "disable_guild_select=true&guild_id=100000000000000003&permissions=66560&scope=bot"
    )


def test_discord_onboarding_client_accepts_the_official_api_base() -> None:
    client = DiscordOnboardingRestClientV1(
        SecretStr("synthetic-discord-token"),
        base_url=DISCORD_API_BASE,
    )

    assert "synthetic-discord-token" not in repr(client)


def _identity_responses() -> list[tuple[int, dict[str, str], bytes]]:
    payloads: list[object] = [
        {"id": APP, "flags": 1 << 19},
        {"id": BOT, "bot": True},
        {"id": GUILD, "name": "Atlas Guild"},
        [
            {"id": ENGINEERING, "guild_id": GUILD, "name": "engineering", "type": 0},
            {"id": FINANCE, "guild_id": GUILD, "name": "finance", "type": 0},
            {"id": "200000000000000099", "guild_id": GUILD, "name": "voice", "type": 2},
        ],
    ]
    return [
        (200, {"Content-Type": "application/json"}, json.dumps(item).encode()) for item in payloads
    ]


def _discovery_responses() -> list[tuple[int, dict[str, str], bytes]]:
    payloads: list[object] = [
        {"id": APP, "flags": 1 << 19},
        {"id": BOT, "bot": True},
        [{"id": GUILD, "name": "Atlas Guild"}],
    ]
    return [
        (200, {"Content-Type": "application/json"}, json.dumps(item).encode()) for item in payloads
    ]


def _post(app, path: str, csrf: str, **values: object):  # type: ignore[no-untyped-def]
    body = urlencode({"csrf_token": csrf, "generation": "3", **values}, doseq=True).encode()
    return app.handle(
        "POST",
        path,
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        body,
        csrf_token=csrf,
    )


def _project_token(root: Path):  # type: ignore[no-untyped-def]
    def patch(*, target, merge_patch: bytes) -> None:  # type: ignore[no-untyped-def]
        payload = json.loads(merge_patch)
        raw = base64.b64decode(payload["data"][target.secret_key])
        (root / target.secret_key).write_bytes(raw)

    return patch


def test_discord_runtime_verifies_scope_canary_activation_and_restart(tmp_path: Path) -> None:
    responses = _discovery_responses()
    responses += _identity_responses()
    responses += _identity_responses()
    responses.append(
        (
            200,
            {"Content-Type": "application/json"},
            json.dumps([_message()]).encode(),
        )
    )
    store = _MemoryStore()
    with mock_source(responses) as (base_url, requests):
        config = _config(tmp_path, base_url)
        runtime = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=store,  # type: ignore[arg-type]
            patch_secret=_project_token(config.secret_mount_root),
        )
        csrf = "csrf-token"
        assert (
            b"oauth2/authorize?"
            not in runtime.mounted_app.handle("GET", "/", {}, b"", csrf_token=csrf).body
        )
        assert (
            _post(
                runtime.mounted_app,
                "/connect",
                csrf,
                bot_token="synthetic-discord-token",
            ).status
            == 303
        )
        assert (
            _post(
                runtime.mounted_app,
                "/guild",
                csrf,
                guild_id=GUILD,
            ).status
            == 303
        )
        assert (
            _post(
                runtime.mounted_app,
                "/selection",
                csrf,
                channel_id=[ENGINEERING],
            ).status
            == 303
        )
        assert _post(runtime.mounted_app, "/canary", csrf).status == 303
        assert _post(runtime.mounted_app, "/ready", csrf).status == 303
        assert _post(runtime.mounted_app, "/activate", csrf).status == 303

        disabled = DiscordNativeAuthorityV1.model_validate_json(
            config.disabled_authority_path.read_bytes(), strict=True
        )
        enabled_path = config.activation_directory / "discord-native-authority.json"
        enabled = DiscordNativeAuthorityV1.model_validate_json(
            enabled_path.read_bytes(), strict=True
        )
        assert disabled.enabled is False
        assert disabled.excluded_channel_ids == (FINANCE,)
        assert enabled == disabled.model_copy(update={"enabled": True})
        assert config.disabled_authority_path.stat().st_mode & 0o777 == 0o600
        assert enabled_path.stat().st_mode & 0o777 == 0o600
        assert b"synthetic-discord-token" not in config.disabled_authority_path.read_bytes()
        assert b"synthetic-discord-token" not in enabled_path.read_bytes()

        restarted = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=store,  # type: ignore[arg-type]
        )
        assert restarted.binding.lifecycle.snapshot.state.value == "active"
        current = load_current_discord_selection_v1(
            config,
            store=store,
            tenant_id="tenant-atlas",  # type: ignore[arg-type]
        )
        assert current is not None
        assert current.selected_channel_ids == (ENGINEERING,)
        assert current.message_request(channel_id=ENGINEERING).operation == "get_channel_messages"
        before_requests = len(requests)
        for outside in (FINANCE, "200000000000000077"):
            with pytest.raises(PermissionError, match="explicit scope review"):
                current.message_request(channel_id=outside)
            with pytest.raises(PermissionError, match="explicit scope review"):
                current.require_channel(guild_id=GUILD, channel_id=outside)
        assert len(requests) == before_requests
        restarted.binding.lifecycle.pause(installation_generation=3)
        assert (
            load_current_discord_selection_v1(
                config,
                store=store,
                tenant_id="tenant-atlas",  # type: ignore[arg-type]
            )
            is None
        )

    assert not responses
    assert requests[0][0] == "/oauth2/applications/@me"
    assert requests[0][1] == "Bot synthetic-discord-token"
    assert any(path == f"/channels/{ENGINEERING}/messages?limit=2" for path, _ in requests)


def test_discord_restart_rejects_changed_kubernetes_credential_reference(tmp_path: Path) -> None:
    responses = _discovery_responses()
    store = _MemoryStore()
    with mock_source(responses) as (base_url, _requests):
        config = _config(tmp_path, base_url)
        runtime = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=store,  # type: ignore[arg-type]
            patch_secret=_project_token(config.secret_mount_root),
        )
        assert (
            _post(
                runtime.mounted_app,
                "/connect",
                "csrf",
                bot_token="synthetic-discord-token",
            ).status
            == 303
        )
        changed = config.model_copy(update={"secret_name": "different-discord-bot"})
        with pytest.raises(TrialOnboardingError, match="credential reference changed"):
            compose_discord_source_onboarding_runtime_v1(
                changed,
                tenant_id="tenant-atlas",
                origin=ORIGIN,
                store=store,  # type: ignore[arg-type]
            )


def test_discord_runtime_config_rejects_enabled_or_secret_bearing_input(tmp_path: Path) -> None:
    values = _config(tmp_path, "http://127.0.0.1:3210").model_dump()
    values["authority"] = _authority().model_copy(update={"enabled": True})
    with pytest.raises(ValueError, match="start disabled"):
        DiscordSourceOnboardingRuntimeConfigV1(**values)
    payload = _config(tmp_path, "http://127.0.0.1:3210").model_dump(mode="json")
    assert "synthetic-discord-token" not in json.dumps(payload)


def test_discord_onboarding_http_preserves_bounded_rate_limit_receipt() -> None:
    body = b'{"retry_after":0.25}'
    with mock_source([(429, {"Content-Type": "application/json"}, body)]) as (
        base_url,
        requests,
    ):
        client = DiscordOnboardingRestClientV1(
            SecretStr("synthetic-discord-token"),
            base_url=base_url,
            limits=SourceHttpLimitsV1(max_attempts=1),
        )
        exchange = client.execute(DiscordNativeRequestV1("get_current_user", {}))

    assert exchange.status_code == 429
    assert exchange.body == body
    assert exchange.retry_after_seconds == 0.25
    assert requests == [("/users/@me", "Bot synthetic-discord-token")]
    assert "synthetic-discord-token" not in repr(client)


def _message(**overrides: object) -> dict[str, object]:
    return {
        "id": "300000000000000001",
        "channel_id": ENGINEERING,
        "author": {"id": "400000000000000001"},
        "content": "Selected channel body",
        "timestamp": "2026-11-17T00:00:00Z",
        **overrides,
    }


@pytest.mark.parametrize(
    "mistaken_page",
    [
        [],
        [{"id": "300000000000000001"}],
        [_message(content="")],
        [_message(channel_id=FINANCE)],
        [_message(guild_id="100000000000000099")],
        None,
    ],
    ids=["empty", "metadata-only", "redacted", "wrong-channel", "wrong-guild", "intent-disabled"],
)
def test_discord_real_body_canary_corrects_through_native_http(
    tmp_path: Path, mistaken_page: list[object] | None
) -> None:
    responses = _discovery_responses() + _identity_responses()
    for page in (mistaken_page, [_message()]):
        identity = _identity_responses()
        if page is None:
            identity[0] = (
                200,
                {"Content-Type": "application/json"},
                json.dumps({"id": APP, "flags": 0}).encode(),
            )
        responses += identity
        if page is not None:
            responses.append((200, {"Content-Type": "application/json"}, json.dumps(page).encode()))
    store = _MemoryStore()
    with mock_source(responses) as (base_url, requests):
        config = _config(tmp_path, base_url)
        runtime = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=store,
            patch_secret=_project_token(config.secret_mount_root),
        )
        app = runtime.mounted_app
        assert _post(app, "/connect", "csrf", bot_token="synthetic-discord-token").status == 303
        assert _post(app, "/guild", "csrf", guild_id=GUILD).status == 303
        assert _post(app, "/selection", "csrf", channel_id=[ENGINEERING]).status == 303
        rejected = _post(app, "/canary", "csrf")
        assert rejected.status == 400
        assert b"Message Content" in rejected.body
        assert runtime.binding.lifecycle.snapshot.state.value == "scope_selected"
        assert not (config.activation_directory / "discord-native-authority.json").exists()
        assert _post(app, "/canary", "csrf").status == 303
        assert _post(app, "/ready", "csrf").status == 303
        assert _post(app, "/activate", "csrf").status == 303
        restored = compose_discord_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=store,
        )
        assert restored.binding.lifecycle.snapshot.state.value == "active"
        assert len(requests) == (16 if mistaken_page is None else 17)
    assert not responses


def test_discord_positive_selection_does_not_infer_thread_or_parent_authority() -> None:
    authority = _authority().model_copy(update={"enabled": True})
    current = CurrentDiscordSelectionV1(authority, (ENGINEERING,))
    thread = "500000000000000001"
    with pytest.raises(PermissionError):
        current.message_request(channel_id=thread)
    with pytest.raises(PermissionError):
        current.require_channel(guild_id="100000000000000099", channel_id=ENGINEERING)
    explicitly_reviewed = CurrentDiscordSelectionV1(authority, (ENGINEERING, thread))
    assert explicitly_reviewed.message_request(channel_id=thread).arguments["channel_id"] == thread


def test_discord_current_selection_rejects_disabled_and_excluded_authority() -> None:
    with pytest.raises(PermissionError):
        CurrentDiscordSelectionV1(_authority(), (ENGINEERING,))
    with pytest.raises(PermissionError):
        CurrentDiscordSelectionV1(
            _authority().model_copy(
                update={"enabled": True, "excluded_channel_ids": (ENGINEERING,)}
            ),
            (ENGINEERING,),
        )
