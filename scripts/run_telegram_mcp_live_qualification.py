from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx2
from pydantic import JsonValue, SecretStr, ValidationError

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpProtocolClient,
    McpRuntimeCredentialV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.telegram import (
    TELEGRAM_MCP_RELEASE,
    TELEGRAM_MCP_SOURCE_COMMIT,
    TelegramMcpInstallationAuthorityV1,
    compare_telegram_mcp_capabilities_v1,
    parse_telegram_mcp_chat_inventory_v1,
    parse_telegram_mcp_incremental_page_v1,
    parse_telegram_mcp_principal_v1,
    parse_telegram_mcp_wakeup_v1,
    validate_telegram_mcp_catalog_v1,
    validate_telegram_mcp_local_authority_v1,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_HISTORY_ID = re.compile(r"^ID: ([1-9][0-9]*)\s+\|")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Qualify one pinned, read-only Telegram MCP shadow against native TDLib proof"
    )
    parser.add_argument("stage", choices=("discover", "capture", "replay-only"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--server-checkout", type=Path, required=True)
    parser.add_argument("--native-output-root", type=Path)
    parser.add_argument("--max-history-pages-per-chat", type=int, default=10_000)
    parser.add_argument("--history-page-size", type=int, default=100)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> tuple[Path, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved, resolved.read_bytes()


def _private_directory(path: Path) -> None:
    missing: list[Path] = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        directory.mkdir()
        directory.chmod(0o700)
    path.chmod(0o700)


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Telegram MCP qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Telegram MCP qualification output must be outside the repository")
    _private_directory(resolved)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Telegram MCP qualification output permissions are too broad")
    return resolved


def _write_once(path: Path, raw: bytes) -> None:
    _private_directory(path.parent)
    if path.is_symlink():
        raise ValueError("Telegram MCP qualification artifact cannot be a symlink")
    if path.exists():
        if not path.is_file() or path.read_bytes() != raw:
            raise ValueError("Telegram MCP qualification artifact conflicts")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary).replace(path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            Path(temporary).unlink()
        raise


def _authority(path: Path) -> tuple[TelegramMcpInstallationAuthorityV1, bytes]:
    _, raw = _protected_file(path, "Telegram MCP qualification configuration")
    authority = TelegramMcpInstallationAuthorityV1.model_validate_json(raw, strict=True)
    if not authority.source.enabled:
        raise ValueError("Telegram MCP qualification authority is disabled")
    validate_telegram_mcp_local_authority_v1(authority)
    return authority, raw


def _verify_server_checkout(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Telegram MCP server checkout is unavailable")
    resolved = path.resolve()
    head = subprocess.run(
        ("git", "rev-parse", "HEAD"),
        cwd=resolved,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != TELEGRAM_MCP_SOURCE_COMMIT:
        raise ValueError("Telegram MCP server checkout is not at the reviewed source commit")
    tracked = subprocess.run(
        ("git", "status", "--short", "--untracked-files=no"),
        cwd=resolved,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if tracked.strip():
        raise ValueError("Telegram MCP server checkout has modified tracked files")
    pyproject = (resolved / "pyproject.toml").read_text(encoding="utf-8")
    if f'version = "{TELEGRAM_MCP_RELEASE}"' not in pyproject:
        raise ValueError("Telegram MCP server checkout release changed")


def _plan(
    authority: TelegramMcpInstallationAuthorityV1,
    *,
    tool: str,
    resource_id: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
) -> McpToolCallPlanV1:
    capture_id = mcp_capture_id_v1(
        authority.mcp,
        resource_kind="telegram_mcp_qualification",
        resource_id=resource_id,
        tool_name=tool,
        arguments=arguments,
        observed_at=observed_at,
    )
    return McpToolCallPlanV1(
        capture_id=capture_id,
        resource_kind="telegram_mcp_qualification",
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.telegram",
        tool_name=tool,
        arguments=arguments,
        observed_at=observed_at,
    )


async def _execute(
    authority: TelegramMcpInstallationAuthorityV1,
    client: McpProtocolClient,
    *,
    tool: str,
    resource_id: str,
    arguments: dict[str, JsonValue],
    observed_at: datetime,
) -> McpCapturedExchangeV1:
    return await execute_mcp_tool_call_v1(
        authority.mcp,
        _plan(
            authority,
            tool=tool,
            resource_id=resource_id,
            arguments=arguments,
            observed_at=observed_at,
        ),
        client,
    )


def _exchange_text(exchange: McpCapturedExchangeV1) -> str:
    content = exchange.result.get("content")
    if type(content) is not list or len(content) != 1:
        raise ValueError("Telegram MCP result content is malformed")
    item = content[0]
    if type(item) is not dict or item.get("type") != "text":
        raise ValueError("Telegram MCP result is not one text item")
    if exchange.result.get("isError") is True:
        raise ValueError("Telegram MCP selected read returned an error")
    text = item.get("text")
    if type(text) is not str:
        raise ValueError("Telegram MCP result is not one text item")
    return text


def _persist_exchanges(output: Path, exchanges: Sequence[McpCapturedExchangeV1]) -> None:
    directory = output / "custody" / "exchanges"
    _private_directory(directory)
    if any(directory.iterdir()):
        raise ValueError("Telegram MCP capture output already contains a sealed run")
    for index, exchange in enumerate(exchanges):
        raw = exchange.serialize()
        digest = hashlib.sha256(raw).hexdigest()
        _write_once(directory / f"{index:06d}-{digest}.json", raw)


def _load_exchanges(output: Path) -> tuple[McpCapturedExchangeV1, ...]:
    directory = output / "custody" / "exchanges"
    if not directory.is_dir():
        raise ValueError("Telegram MCP replay has no custodied exchanges")
    result: list[McpCapturedExchangeV1] = []
    for path in sorted(directory.iterdir()):
        if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) & 0o077:
            raise ValueError("Telegram MCP exchange custody is malformed")
        raw = path.read_bytes()
        digest = path.name.split("-", 1)[-1].removesuffix(".json")
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Telegram MCP exchange custody digest changed")
        result.append(McpCapturedExchangeV1.model_validate_json(raw, strict=True))
    if not result:
        raise ValueError("Telegram MCP replay has no custodied exchanges")
    return tuple(result)


async def _capture(
    authority: TelegramMcpInstallationAuthorityV1,
    client: McpProtocolClient,
    *,
    observed_at: datetime,
    max_pages: int,
    page_size: int,
) -> tuple[McpCapturedExchangeV1, ...]:
    exchanges: list[McpCapturedExchangeV1] = []
    exchanges.append(
        await _execute(
            authority,
            client,
            tool="get_me",
            resource_id="principal",
            arguments={},
            observed_at=observed_at,
        )
    )
    exchanges.append(
        await _execute(
            authority,
            client,
            tool="list_chats",
            resource_id="selected-chat-inventory",
            arguments={
                "limit": 10_000,
                "unread_only": False,
                "unmuted_only": False,
                "archived": None,
                "with_about": False,
            },
            observed_at=observed_at,
        )
    )
    for chat_id in authority.selected_chat_ids:
        exchanges.append(
            await _execute(
                authority,
                client,
                tool="get_messages_after",
                resource_id=f"incremental:{chat_id}",
                arguments={"chat_id": chat_id, "after_id": None, "limit": 100},
                observed_at=observed_at,
            )
        )
        for page in range(1, max_pages + 1):
            exchange = await _execute(
                authority,
                client,
                tool="get_messages",
                resource_id=f"history:{chat_id}:{page}",
                arguments={"chat_id": chat_id, "page": page, "page_size": page_size},
                observed_at=observed_at,
            )
            exchanges.append(exchange)
            if _exchange_text(exchange) == "No messages found for this page.":
                break
        else:
            raise ValueError("Telegram MCP history page bound was exceeded")
    exchanges.append(
        await _execute(
            authority,
            client,
            tool="wait_for_events",
            resource_id="wakeup-baseline",
            arguments={"after_seq": -1, "boot": None, "timeout": 0.0, "limit": 100},
            observed_at=observed_at,
        )
    )
    return tuple(exchanges)


def _coordinate_sets(
    authority: TelegramMcpInstallationAuthorityV1,
    exchanges: Sequence[McpCapturedExchangeV1],
) -> tuple[tuple[int, ...], tuple[tuple[int, int], ...], bool]:
    by_resource = {item.resource_id: item for item in exchanges}
    parse_telegram_mcp_principal_v1(
        by_resource["principal"], expected_user_id=authority.expected_account_user_id
    )
    inventory = parse_telegram_mcp_chat_inventory_v1(
        by_resource["selected-chat-inventory"], selected_chat_ids=authority.selected_chat_ids
    )
    coordinates: set[tuple[int, int]] = set()
    for chat_id in authority.selected_chat_ids:
        parse_telegram_mcp_incremental_page_v1(
            by_resource[f"incremental:{chat_id}"], expected_chat_id=chat_id
        )
        prefix = f"history:{chat_id}:"
        pages = sorted(
            (item for item in exchanges if item.resource_id.startswith(prefix)),
            key=lambda item: int(item.resource_id.rsplit(":", 1)[-1]),
        )
        if not pages or _exchange_text(pages[-1]) != "No messages found for this page.":
            raise ValueError("Telegram MCP history did not reach its visible terminal page")
        for exchange in pages[:-1]:
            for line in _exchange_text(exchange).splitlines():
                if line.startswith("Topics: "):
                    continue
                match = _HISTORY_ID.match(line)
                if match is None:
                    raise ValueError("Telegram MCP rendered history line is malformed")
                coordinate = (chat_id, int(match.group(1)))
                if coordinate in coordinates:
                    raise ValueError("Telegram MCP rendered history repeated a message coordinate")
                coordinates.add(coordinate)
    wakeup = parse_telegram_mcp_wakeup_v1(by_resource["wakeup-baseline"])
    return inventory.chat_ids, tuple(sorted(coordinates)), wakeup.requires_rehydration


def _native_coordinates(
    root: Path,
    authority: TelegramMcpInstallationAuthorityV1,
) -> tuple[tuple[int, ...], tuple[tuple[int, int], ...]]:
    receipt_path = root / "qualification-receipt.json"
    _, receipt_raw = _protected_file(receipt_path, "native Telegram qualification receipt")
    receipt = json.loads(receipt_raw)
    if (
        type(receipt) is not dict
        or receipt.get("schema_version") != "telegram-live-qualification-v1"
    ):
        raise ValueError("native Telegram qualification receipt is malformed")
    native_authority = receipt.get("authority")
    expected = {
        "tenant_id": authority.source.tenant_id,
        "source_instance_id": authority.source.source_instance_id,
        "connector_installation_id": authority.source.connector_installation_id,
        "installation_generation": authority.source.installation_generation,
        "account_user_id": authority.expected_account_user_id,
    }
    if type(native_authority) is not dict or any(
        native_authority.get(key) != value for key, value in expected.items()
    ):
        raise ValueError("native Telegram qualification authority differs from MCP authority")
    normalized = root / "normalized"
    if not normalized.is_dir():
        raise ValueError("native Telegram normalized proof is unavailable")
    coordinates: set[tuple[int, int]] = set()
    chats: set[int] = set()
    for path in sorted(normalized.glob("*.json")):
        if path.is_symlink() or stat.S_IMODE(path.stat().st_mode) & 0o077:
            raise ValueError("native Telegram normalized proof permissions are too broad")
        payload = json.loads(path.read_bytes())
        if (
            type(payload) is not dict
            or payload.get("installation_generation") != authority.source.installation_generation
            or payload.get("account_user_id") != authority.expected_account_user_id
            or type(payload.get("messages")) is not list
        ):
            raise ValueError("native Telegram normalized proof is malformed")
        for message in payload["messages"]:
            if type(message) is not dict:
                raise ValueError("native Telegram normalized message is malformed")
            chat_id = message.get("chat_id")
            message_id = message.get("message_id")
            if type(chat_id) is not int or type(message_id) is not int or message_id < 1:
                raise ValueError("native Telegram normalized message identity is malformed")
            if message_id & ((1 << 20) - 1):
                raise ValueError("native TDLib message identity is not a server message")
            chats.add(chat_id)
            coordinates.add((chat_id, message_id >> 20))
    return tuple(sorted(chats)), tuple(sorted(coordinates))


def _receipt(
    authority: TelegramMcpInstallationAuthorityV1,
    exchanges: Sequence[McpCapturedExchangeV1],
    native_root: Path,
    *,
    provider_access: bool,
) -> dict[str, object]:
    mcp_chats, mcp_coordinates, gap = _coordinate_sets(authority, exchanges)
    _, native_coordinates = _native_coordinates(native_root, authority)
    comparison = compare_telegram_mcp_capabilities_v1(
        native_selected_chat_ids=tuple(sorted(authority.selected_chat_ids)),
        mcp_selected_chat_ids=mcp_chats,
        native_message_coordinates=native_coordinates,
        mcp_message_coordinates=mcp_coordinates,
        provider_access=provider_access,
        restart_gap_observed=gap,
    )
    return {
        "schema_version": "telegram-mcp-live-qualification-v1",
        "authority": {
            "tenant_id": authority.source.tenant_id,
            "source_instance_id": authority.source.source_instance_id,
            "connector_installation_id": authority.source.connector_installation_id,
            "installation_generation": authority.source.installation_generation,
            "account_user_id": authority.expected_account_user_id,
            "selected_chat_ids": list(authority.selected_chat_ids),
        },
        "server": {
            "repository": "https://github.com/chigwell/telegram-mcp",
            "release": TELEGRAM_MCP_RELEASE,
            "source_commit": TELEGRAM_MCP_SOURCE_COMMIT,
            "catalog_digest": exchanges[0].tool_catalog_digest,
            "profile_digest": exchanges[0].tool_profile_digest,
        },
        "capture": {
            "exchange_count": len(exchanges),
            "message_coordinates": len(mcp_coordinates),
            "exchange_digests": [
                hashlib.sha256(item.serialize()).hexdigest() for item in exchanges
            ],
        },
        "comparison": comparison.model_dump(mode="json"),
        "claims": {
            "canonical_evidence_write": False,
            "model_egress": False,
            "production_activation": False,
            "telegram_write": False,
            "think_activation": False,
        },
    }


async def _discover(authority: TelegramMcpInstallationAuthorityV1) -> McpToolCatalogV1:
    factory = lambda **kwargs: httpx2.AsyncClient(  # noqa: E731
        follow_redirects=False, trust_env=False, **kwargs
    )
    async with StreamableHttpMcpClientV1(
        authority.mcp,
        McpRuntimeCredentialV1(bearer_token=SecretStr("loopback-qualification")),
        client_factory=factory,
    ) as client:
        catalog = await client.discover()
    validate_telegram_mcp_catalog_v1(catalog)
    return catalog


async def _run(args: argparse.Namespace) -> dict[str, object]:
    authority, configuration_raw = _authority(args.configuration)
    _verify_server_checkout(args.server_checkout)
    output = _external_directory(args.output_root)
    if args.stage == "discover":
        catalog = await _discover(authority)
        receipt: dict[str, object] = {
            "schema_version": "telegram-mcp-discovery-receipt-v1",
            "configuration_digest": hashlib.sha256(configuration_raw).hexdigest(),
            "server": {
                "catalog_digest": catalog.digest,
                "profile_digest": catalog.profile_digest(authority.mcp.allowed_tool_names),
                "name": catalog.server_name,
                "version": catalog.server_version,
                "source_commit": authority.server_source_commit,
            },
            "claims": {"provider_content_read": False, "production_activation": False},
        }
        _write_once(output / "catalog.json", _canonical_bytes(catalog.model_dump(mode="json")))
        _write_once(output / "discovery-receipt.json", _canonical_bytes(receipt))
        return receipt
    if args.native_output_root is None:
        raise ValueError("Telegram MCP comparison requires native qualification output")
    native_root = args.native_output_root.resolve()
    if not 1 <= args.max_history_pages_per_chat <= 1_000_000:
        raise ValueError("Telegram MCP history page bound is invalid")
    if not 1 <= args.history_page_size <= 1_000:
        raise ValueError("Telegram MCP history page size is invalid")
    if args.stage == "capture":
        if not args.acknowledge_live_read:
            raise ValueError("live Telegram MCP read was not acknowledged")
        exchange_directory = output / "custody" / "exchanges"
        if exchange_directory.exists() and any(exchange_directory.iterdir()):
            raise ValueError("Telegram MCP capture output already contains a sealed run")
        catalog_path, catalog_raw = _protected_file(output / "catalog.json", "Telegram MCP catalog")
        del catalog_path
        sealed_catalog = McpToolCatalogV1.model_validate_json(catalog_raw, strict=True)
        validate_telegram_mcp_catalog_v1(sealed_catalog)
        observed_at = datetime.now(UTC)
        factory = lambda **kwargs: httpx2.AsyncClient(  # noqa: E731
            follow_redirects=False, trust_env=False, **kwargs
        )
        async with StreamableHttpMcpClientV1(
            authority.mcp,
            McpRuntimeCredentialV1(bearer_token=SecretStr("loopback-qualification")),
            client_factory=factory,
        ) as client:
            live_catalog = await client.discover()
            validate_telegram_mcp_catalog_v1(live_catalog)
            if live_catalog != sealed_catalog:
                raise ValueError("Telegram MCP catalog changed after discovery")
            exchanges = await _capture(
                authority,
                client,
                observed_at=observed_at,
                max_pages=args.max_history_pages_per_chat,
                page_size=args.history_page_size,
            )
        _persist_exchanges(output, exchanges)
        provider_access = True
    else:
        exchanges = _load_exchanges(output)
        provider_access = True
    receipt = _receipt(authority, exchanges, native_root, provider_access=provider_access)
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = asyncio.run(_run(args))
    except (
        json.JSONDecodeError,
        McpIngestionError,
        OSError,
        subprocess.CalledProcessError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Telegram MCP qualification failed safely: {error}", file=sys.stderr)
        return 1
    print(
        "Telegram MCP qualification complete: "
        f"stage={args.stage} schema={receipt['schema_version']} credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
