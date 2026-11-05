from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pytest

from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordLiveQualificationConfigV1,
    DiscordNativeAuthorityV1,
    DiscordNativeIngestionError,
    DiscordNativeRequestV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from scripts import run_discord_live_qualification
from tests.connectors.test_discord_native_ingestion import FixtureClient, _exchange, _json, script


def _exact_script():
    broad = script()
    channels = json.loads(broad[3][2].body)
    thread = json.loads(broad[7][2].body)["threads"][0]
    direct_channels = [
        ("get_channel", {"channel_id": item["id"]}, _exchange(item)) for item in (*channels, thread)
    ]
    return [*broad[:3], *direct_channels, *broad[4:7], *broad[12:]]


def _configuration(path: Path, *, enabled: bool = True) -> DiscordLiveQualificationConfigV1:
    authority = DiscordNativeAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-discord-qualification",
        source_instance_id="discord:guild:200000000000000002",
        connector_installation_id="discord-qualification-installation",
        installation_generation=1,
        application_id="100000000000000001",
        bot_user_id="110000000000000001",
        guild_id="200000000000000002",
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_DISCORD_BOT_TOKEN"),
        granted_intents=DISCORD_NATIVE_INTENTS,
        admitted_channel_ids=(
            "300000000000000003",
            "400000000000000004",
            "500000000000000005",
        ),
    )
    configuration = DiscordLiveQualificationConfigV1(
        enabled=enabled,
        authorization_reference="authorization:synthetic-discord-read-v1",
        authority=authority,
        gateway_dispatch_limit=1,
        gateway_duration_seconds=10,
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _arguments(configuration: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


class _FakeRest(FixtureClient):
    constructions = 0
    last: ClassVar[_FakeRest | None] = None

    def __init__(self, token: str, max_response_bytes: int) -> None:
        type(self).constructions += 1
        assert token == "synthetic-discord-bot-token"
        assert max_response_bytes == 8_388_608
        super().__init__(_exact_script())
        type(self).last = self
        self.rate_limit_evidence = [
            {
                "bucket_digest": f"{index:064x}",
                "global": None,
                "limit": "100",
                "remaining": "99",
                "reset_after": "1.0",
                "scope": "user",
            }
            for index in range(3)
        ]


class _FakeGateway:
    constructions = 0
    controls: ClassVar[list[int]] = []

    def __init__(self, url: str, max_response_bytes: int) -> None:
        type(self).constructions += 1
        assert url.startswith("wss://gateway.discord.gg/")
        assert max_response_bytes == 8_388_608
        self.frames = [
            _json({"op": 10, "d": {"heartbeat_interval": 45_000}}),
            _json(
                {
                    "op": 0,
                    "s": 1,
                    "t": "READY",
                    "d": {
                        "session_id": "qualification-session",
                        "resume_gateway_url": "wss://resume.discord.gg",
                        "user": {"id": "110000000000000001", "bot": True},
                        "guilds": [{"id": "200000000000000002", "unavailable": False}],
                    },
                }
            ),
        ]

    def receive(self, timeout: float) -> bytes:
        assert timeout > 0
        return self.frames.pop(0)

    def send_control(self, payload: bytes) -> None:
        value = json.loads(payload)
        type(self).controls.append(value["op"])
        assert value["op"] in {1, 2, 6}
        if value["op"] == 2:
            assert value["d"]["token"] == "synthetic-discord-bot-token"

    def close(self) -> None:
        assert not self.frames


def test_runner_custodies_rest_and_gateway_then_replays_without_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "discord.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_DISCORD_BOT_TOKEN", "synthetic-discord-bot-token")
    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _FakeRest)
    monkeypatch.setattr(
        run_discord_live_qualification, "DiscordOfficialGatewayTransportV1", _FakeGateway
    )
    _FakeRest.constructions = _FakeGateway.constructions = 0
    _FakeGateway.controls = []

    assert run_discord_live_qualification.main(_arguments(configuration, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["schema_version"] == "discord-live-qualification-receipt-v1"
    assert receipt["gateway_frame_count"] == 2
    assert receipt["rest_exchange_count"] == 12
    assert receipt["provider_off_replay"] is True
    assert receipt["rate_limit_observations"] == 3
    assert receipt["canonical_write"] is receipt["discord_write"] is False
    assert receipt["self_bot"] is False
    assert "synthetic-discord-bot-token" not in receipt_bytes.decode()
    assert "Fyralis" not in receipt_bytes.decode()
    assert _FakeRest.constructions == _FakeGateway.constructions == 1
    assert _FakeRest.last is not None
    operations = {item.operation for item in _FakeRest.last.requests}
    assert "get_channel" in operations
    assert "get_guild_channels" not in operations
    assert "list_active_guild_threads" not in operations
    assert _FakeGateway.controls == [2]
    assert all(path.stat().st_mode & 0o077 == 0 for path in output.rglob("*") if path.is_file())
    assert "credential_logged=false company_content_logged=false" in capsys.readouterr().out

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("provider client constructed during provider-off replay")

    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _Forbidden)
    monkeypatch.setattr(
        run_discord_live_qualification, "DiscordOfficialGatewayTransportV1", _Forbidden
    )
    monkeypatch.delenv("FYRALIS_DISCORD_BOT_TOKEN")
    replay = [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--replay-only",
    ]
    assert run_discord_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_runner_stops_before_secret_lookup_or_client_construction_without_acknowledgement(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "discord.json"
    _configuration(configuration)
    constructed = False

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal constructed
            constructed = True

    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _Forbidden)
    monkeypatch.setattr(
        run_discord_live_qualification, "DiscordOfficialGatewayTransportV1", _Forbidden
    )
    arguments = _arguments(configuration, tmp_path / "qualification")
    arguments.remove("--acknowledge-live-read")
    assert run_discord_live_qualification.main(arguments) == 1
    assert constructed is False
    assert "acknowledged" in capsys.readouterr().err


def test_gateway_restart_reuses_rest_custody_and_replays_session_frames(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "discord.json"
    _configuration(configuration)
    output = tmp_path / "qualification"
    monkeypatch.setenv("FYRALIS_DISCORD_BOT_TOKEN", "synthetic-discord-bot-token")
    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _FakeRest)

    class _InterruptedGateway:
        def __init__(self, url: str, max_response_bytes: int) -> None:
            self.first = True

        def receive(self, timeout: float) -> bytes:
            if self.first:
                self.first = False
                return _json({"op": 10, "d": {"heartbeat_interval": 45_000}})
            raise OSError("synthetic Gateway interruption")

        def send_control(self, payload: bytes) -> None:
            assert json.loads(payload)["op"] == 2

        def close(self) -> None:
            pass

    monkeypatch.setattr(
        run_discord_live_qualification,
        "DiscordOfficialGatewayTransportV1",
        _InterruptedGateway,
    )
    assert run_discord_live_qualification.main(_arguments(configuration, output)) == 1
    assert "synthetic-discord-bot-token" not in capsys.readouterr().err
    assert (output / "rest-complete").is_file()
    assert len(tuple((output / "gateway-frames").glob("*.json"))) == 1

    class _ForbiddenRest:
        def __init__(self, token: str, max_response_bytes: int) -> None:
            raise AssertionError("completed REST custody constructed a provider client")

    monkeypatch.setattr(
        run_discord_live_qualification, "DiscordOfficialRestClientV1", _ForbiddenRest
    )
    monkeypatch.setattr(
        run_discord_live_qualification, "DiscordOfficialGatewayTransportV1", _FakeGateway
    )
    _FakeGateway.controls = []
    assert run_discord_live_qualification.main(_arguments(configuration, output)) == 0
    receipt = json.loads((output / "qualification-receipt.json").read_bytes())
    assert receipt["rest_exchange_count"] == 12
    assert receipt["gateway_frame_count"] == 3
    assert receipt["provider_off_replay"] is True


def test_disabled_and_broad_permission_configs_fail_before_clients(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration = tmp_path / "discord.json"
    _configuration(configuration, enabled=False)
    constructed = False

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal constructed
            constructed = True

    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _Forbidden)
    assert (
        run_discord_live_qualification.main(_arguments(configuration, tmp_path / "disabled")) == 1
    )
    assert constructed is False
    assert "disabled" in capsys.readouterr().err

    _configuration(configuration)
    configuration.chmod(0o644)
    assert run_discord_live_qualification.main(_arguments(configuration, tmp_path / "broad")) == 1
    assert constructed is False
    assert "permissions" in capsys.readouterr().err


def test_configuration_inside_repository_fails_before_clients(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    configuration = repository / "discord.json"
    _configuration(configuration)
    constructed = False

    class _Forbidden:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            nonlocal constructed
            constructed = True

    monkeypatch.setattr(run_discord_live_qualification, "_REPOSITORY_ROOT", repository)
    monkeypatch.setattr(run_discord_live_qualification, "DiscordOfficialRestClientV1", _Forbidden)
    assert run_discord_live_qualification.main(_arguments(configuration, tmp_path / "output")) == 1
    assert constructed is False
    assert "outside the repository" in capsys.readouterr().err


def test_official_transports_reject_over_limit_provider_bytes(monkeypatch) -> None:
    class _Response:
        status = 200
        headers: ClassVar[dict[str, str]] = {}

        def __enter__(self):  # type: ignore[no-untyped-def]
            return self

        def __exit__(self, *args) -> None:  # type: ignore[no-untyped-def]
            pass

        def read(self, limit: int) -> bytes:
            assert limit == 5
            return b"12345"

    class _Opener:
        def open(self, request, timeout):  # type: ignore[no-untyped-def]
            assert request.method == "GET"
            return _Response()

    rest = run_discord_live_qualification.DiscordOfficialRestClientV1("bot-token", 4)
    rest._opener = _Opener()  # type: ignore[assignment]
    with pytest.raises(DiscordNativeIngestionError, match="byte ceiling"):
        rest.execute(DiscordNativeRequestV1("get_current_application", {}))

    class _Connection:
        def recv(self, timeout: float) -> bytes:
            return b"12345"

    monkeypatch.setattr(
        run_discord_live_qualification, "connect", lambda *args, **kwargs: _Connection()
    )
    gateway = run_discord_live_qualification.DiscordOfficialGatewayTransportV1(
        "wss://gateway.discord.gg/?v=10&encoding=json", 4
    )
    with pytest.raises(DiscordNativeIngestionError, match="byte ceiling"):
        gateway.receive(1)


def test_official_transports_are_bot_only_read_only() -> None:
    assert set(run_discord_live_qualification._REST_PATHS)
    assert all(
        path.startswith("/") for path, _ in run_discord_live_qualification._REST_PATHS.values()
    )
    source = Path(run_discord_live_qualification.__file__).read_text(encoding="utf-8")
    assert 'method="GET"' in source
    assert '"Authorization": f"Bot {self._token}"' in source
    assert 'method="POST"' not in source
    assert "Bearer {self._token}" not in source
