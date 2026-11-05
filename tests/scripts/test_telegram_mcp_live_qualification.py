from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

from fyralis.connectors.mcp import McpExecutionV1, McpToolCatalogV1
from fyralis.connectors.telegram import (
    TELEGRAM_MCP_TOOLS,
    TelegramMcpInstallationAuthorityV1,
)
from scripts import run_telegram_mcp_live_qualification
from tests.connectors.test_telegram_mcp_qualification import _authority, _catalog


class _FakeClient:
    calls: ClassVar[list[tuple[str, dict[str, object]]]] = []

    def __init__(self, *_: object, **__: object) -> None:
        pass

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def discover(self) -> McpToolCatalogV1:
        return _catalog()

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        type(self).calls.append((tool_name, arguments))
        if tool_name == "get_me":
            text = '{"id":991,"name":"Synthetic","type":"user"}'
        elif tool_name == "list_chats":
            text = (
                '{"results":['
                '{"chat_id":-1002001,"title":"Engineering","type":"Supergroup"},'
                '{"chat_id":-1002002,"title":"Announcements","type":"Channel"}]}'
            )
        elif tool_name == "get_messages_after":
            chat = arguments["chat_id"]
            message = 10 if chat == -1002001 else 20
            text = (
                f'{{"chat_id":{chat},"chat_type":"channel","has_more":false,'
                f'"messages":[{{"id":{message},"text":"bounded"}}]}}'
            )
        elif tool_name == "get_messages":
            if arguments["page"] == 1:
                message = 10 if arguments["chat_id"] == -1002001 else 20
                text = f"ID: {message} | Synthetic | Date: 2026-11-05 | Message: bounded"
            else:
                text = "No messages found for this page."
        elif tool_name == "wait_for_events":
            text = '{"boot":"boot-1","gap":false,"last_seq":0,"events":[]}'
        else:  # pragma: no cover - test catches profile expansion
            raise AssertionError(tool_name)
        return McpExecutionV1(
            catalog=_catalog(),
            result={"content": [{"type": "text", "text": text}], "isError": False},
        )


def _write_authority(path: Path) -> TelegramMcpInstallationAuthorityV1:
    authority = _authority()
    path.write_text(authority.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return authority


def _native_output(path: Path, authority: TelegramMcpInstallationAuthorityV1) -> None:
    normalized = path / "normalized"
    normalized.mkdir(parents=True)
    normalized.chmod(0o700)
    for chat_id, server_message_id in ((-1002001, 10), (-1002002, 20)):
        message_id = server_message_id << 20
        raw = {
            "installation_generation": authority.source.installation_generation,
            "account_user_id": authority.expected_account_user_id,
            "messages": [{"chat_id": chat_id, "message_id": message_id}],
        }
        # The runner only reads trusted message coordinates from native proof files.
        normalized_path = normalized / f"{abs(chat_id)}.json"
        normalized_path.write_text(json.dumps(raw), encoding="utf-8")
        normalized_path.chmod(0o600)
    (path / "qualification-receipt.json").write_text(
        json.dumps(
            {
                "schema_version": "telegram-live-qualification-v1",
                "authority": {
                    "tenant_id": authority.source.tenant_id,
                    "source_instance_id": authority.source.source_instance_id,
                    "connector_installation_id": authority.source.connector_installation_id,
                    "installation_generation": authority.source.installation_generation,
                    "account_user_id": authority.expected_account_user_id,
                },
            }
        ),
        encoding="utf-8",
    )
    (path / "qualification-receipt.json").chmod(0o600)


def test_runner_discovers_captures_compares_and_replays_provider_off(
    tmp_path: Path, monkeypatch
) -> None:
    configuration = tmp_path / "telegram-mcp.json"
    output = tmp_path / "mcp-output"
    native = tmp_path / "native-output"
    checkout = tmp_path / "server-checkout"
    checkout.mkdir()
    authority = _write_authority(configuration)
    _native_output(native, authority)
    _FakeClient.calls = []
    monkeypatch.setattr(
        run_telegram_mcp_live_qualification, "StreamableHttpMcpClientV1", _FakeClient
    )
    monkeypatch.setattr(
        run_telegram_mcp_live_qualification, "_verify_server_checkout", lambda _: None
    )
    monkeypatch.setattr(
        run_telegram_mcp_live_qualification,
        "validate_telegram_mcp_catalog_v1",
        lambda catalog: None,
    )

    common = [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--server-checkout",
        str(checkout),
    ]
    assert run_telegram_mcp_live_qualification.main(["discover", *common]) == 0
    assert (
        run_telegram_mcp_live_qualification.main(
            [
                "capture",
                *common,
                "--native-output-root",
                str(native),
                "--acknowledge-live-read",
            ]
        )
        == 0
    )
    assert {item[0] for item in _FakeClient.calls} == set(TELEGRAM_MCP_TOOLS)
    receipt = json.loads((output / "qualification-receipt.json").read_bytes())
    assert receipt["comparison"]["selected_scope_matches"] is True
    assert receipt["comparison"]["message_coordinates_match"] is True
    assert receipt["comparison"]["active_owner"] == "tdlib"
    assert receipt["claims"]["production_activation"] is False

    live_call_count = len(_FakeClient.calls)
    assert (
        run_telegram_mcp_live_qualification.main(
            [
                "capture",
                *common,
                "--native-output-root",
                str(native),
                "--acknowledge-live-read",
            ]
        )
        == 1
    )
    assert len(_FakeClient.calls) == live_call_count

    call_count = len(_FakeClient.calls)
    assert (
        run_telegram_mcp_live_qualification.main(
            ["replay-only", *common, "--native-output-root", str(native)]
        )
        == 0
    )
    assert len(_FakeClient.calls) == call_count
