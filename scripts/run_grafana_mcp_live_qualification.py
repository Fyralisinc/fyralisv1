from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import cast

import httpx2
from pydantic import JsonValue, SecretStr, ValidationError

from fyralis.connectors.grafana.mcp_ingestion import GrafanaMcpIngestionV1
from fyralis.connectors.grafana.mcp_qualification import (
    GRAFANA_MCP_FULL_CATALOG_DIGEST,
    GRAFANA_MCP_IMAGE,
    GRAFANA_MCP_REQUIRED_FLAGS,
    GRAFANA_MCP_SOURCE_COMMIT,
    validate_grafana_mcp_catalog_v1,
    validate_grafana_mcp_local_authority_v1,
)
from fyralis.connectors.grafana.mcp_types import (
    GrafanaMcpInstallationAuthorityV1,
    GrafanaMcpRunResultV1,
)
from fyralis.connectors.grafana.types import (
    GrafanaInstallationConfigV1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpProtocolClient,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    RawBrokerReceiptV1,
    RawCustodyConflict,
    RawCustodyError,
    RawObjectReceiptV3,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_CALLER_REFERENCE = re.compile(r"^secret://environment/([A-Z][A-Z0-9_]*)$")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Qualify pinned Grafana MCP metadata reads over loopback"
    )
    parser.add_argument("stage", choices=("discover", "capture", "replay-only"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--native-receipt", type=Path)
    parser.add_argument("--native-configuration", type=Path)
    parser.add_argument("--annotation-from-milliseconds", type=int)
    parser.add_argument("--annotation-to-milliseconds", type=int)
    parser.add_argument("--poll-revision", type=int)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved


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
        raise ValueError("Grafana MCP qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Grafana MCP qualification output must be outside the repository")
    _private_directory(resolved)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Grafana MCP qualification output permissions are too broad")
    return resolved


def _write_once(path: Path, raw: bytes) -> None:
    _private_directory(path.parent)
    if path.is_symlink():
        raise RawCustodyConflict("Grafana MCP qualification artifact cannot be a symlink")
    if path.exists():
        if (
            not path.is_file()
            or stat.S_IMODE(path.stat().st_mode) & 0o077
            or path.read_bytes() != raw
        ):
            raise RawCustodyConflict("Grafana MCP qualification artifact conflicts")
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


def _authority(path: Path) -> tuple[GrafanaMcpInstallationAuthorityV1, bytes]:
    resolved = _protected_file(path, "Grafana MCP qualification configuration")
    raw = resolved.read_bytes()
    authority = GrafanaMcpInstallationAuthorityV1.model_validate_json(raw, strict=True)
    if not authority.source.enabled:
        raise ValueError("Grafana MCP qualification authority is disabled")
    validate_grafana_mcp_local_authority_v1(authority)
    return authority, raw


def _caller_token(authority: GrafanaMcpInstallationAuthorityV1) -> str:
    matched = _CALLER_REFERENCE.fullmatch(authority.mcp.credential_reference)
    if matched is None:
        raise ValueError("Grafana MCP caller credential reference is unsupported")
    token = os.environ.get(matched.group(1))
    if not token:
        raise ValueError("Grafana MCP caller credential reference is unavailable")
    return token


class _FileRawObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        _private_directory(self.root)

    def _path(self, key: str) -> Path:
        if not re.fullmatch(r"raw/v3/[a-f0-9]{64}", key):
            raise RawCustodyConflict("Grafana MCP raw object key is invalid")
        return self.root / key

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV3:
        if hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Grafana MCP raw object digest changed")
        _write_once(self._path(key), content)
        return RawObjectReceiptV3(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def exchanges(self) -> tuple[McpCapturedExchangeV1, ...]:
        directory = self.root / "raw" / "v3"
        if not directory.exists():
            return ()
        result: list[McpCapturedExchangeV1] = []
        for path in sorted(directory.iterdir()):
            if (
                path.is_symlink()
                or not path.is_file()
                or stat.S_IMODE(path.stat().st_mode) & 0o077
                or not re.fullmatch(r"[a-f0-9]{64}", path.name)
            ):
                raise RawCustodyConflict("Grafana MCP raw object directory is malformed")
            result.append(deserialize_mcp_exchange_v1(path.read_bytes()))
        return tuple(result)


class _FileRawBroker:
    def __init__(self, root: Path) -> None:
        self.root = root
        _private_directory(self.root)

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        if partition_key is not None:
            raise RawCustodyConflict("Grafana MCP qualification does not partition raw messages")
        if not re.fullmatch(r"[a-f0-9]{64}", message_key):
            raise RawCustodyConflict("Grafana MCP raw message key is invalid")
        _write_once(self.root / message_key, message)
        return RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=int(message_key[:15], 16),
            message_key=message_key,
            message_digest=hashlib.sha256(message).hexdigest(),
        )


def _exchange_key(tool_name: str, arguments: dict[str, object]) -> bytes:
    return _canonical_bytes({"arguments": arguments, "tool_name": tool_name})


class _ReplayClient(McpProtocolClient):
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        exchanges: tuple[McpCapturedExchangeV1, ...],
        delegate: McpProtocolClient | None,
    ) -> None:
        self._catalog = catalog
        self._delegate = delegate
        self._exchanges: dict[bytes, McpCapturedExchangeV1] = {}
        for exchange in exchanges:
            key = _exchange_key(
                exchange.tool_definition.name, cast(dict[str, object], exchange.arguments)
            )
            previous = self._exchanges.get(key)
            if previous is not None and previous.serialize() != exchange.serialize():
                raise RawCustodyConflict("Grafana MCP replay exchange identity conflicts")
            self._exchanges[key] = exchange

    async def discover(self) -> McpToolCatalogV1:
        if self._delegate is not None:
            live = await self._delegate.discover()
            validate_grafana_mcp_catalog_v1(live)
            if live != self._catalog:
                raise McpIngestionError("Grafana MCP catalog changed within qualification")
        return self._catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        exchange = self._exchanges.get(_exchange_key(tool_name, arguments))
        if exchange is not None:
            if exchange.tool_catalog_digest != self._catalog.digest:
                raise RawCustodyConflict("Grafana MCP replay exchange catalog changed")
            return McpExecutionV1(
                catalog=self._catalog,
                result=exchange.result,
                derived_structured_content=exchange.derived_structured_content,
            )
        if self._delegate is None:
            raise RawCustodyError("Grafana MCP replay is missing a required exchange")
        return await self._delegate.execute(tool_name, arguments)


def _catalog_receipt(
    authority: GrafanaMcpInstallationAuthorityV1, catalog: McpToolCatalogV1
) -> dict[str, object]:
    validate_grafana_mcp_catalog_v1(catalog)
    return {
        "schema_version": "grafana-mcp-discovery-receipt-v1",
        "authority_digest": hashlib.sha256(
            _canonical_bytes(authority.model_dump(mode="json"))
        ).hexdigest(),
        "loopback_server_url": authority.mcp.server_url,
        "server_pin": {
            "image_digest": GRAFANA_MCP_IMAGE,
            "required_flags": list(GRAFANA_MCP_REQUIRED_FLAGS),
            "source_commit": GRAFANA_MCP_SOURCE_COMMIT,
        },
        "server": {
            "catalog_digest": catalog.digest,
            "name": catalog.server_name,
            "profile_digest": catalog.profile_digest(authority.mcp.allowed_tool_names),
            "protocol_version": catalog.protocol_version,
            "version": catalog.server_version,
        },
        "claims": {
            "grafana_query": False,
            "grafana_write": False,
            "provider_content_read": False,
            "provider_write": False,
            "usage_reporting": False,
        },
    }


async def _discover_live(
    authority: GrafanaMcpInstallationAuthorityV1, token: str
) -> McpToolCatalogV1:
    factory = partial(httpx2.AsyncClient, follow_redirects=False, trust_env=False)
    async with StreamableHttpMcpClientV1(
        authority.mcp,
        McpRuntimeCredentialV1(bearer_token=SecretStr(token)),
        client_factory=factory,
    ) as client:
        catalog = await client.discover()
    validate_grafana_mcp_catalog_v1(catalog)
    return catalog


def _native_receipt(
    path: Path,
    configuration_path: Path,
    authority: GrafanaMcpInstallationAuthorityV1,
    *,
    annotation_from_milliseconds: int,
    annotation_to_milliseconds: int,
) -> tuple[bytes, tuple[int, str]]:
    native_configuration = GrafanaInstallationConfigV1.model_validate_json(
        _protected_file(
            configuration_path, "native Grafana qualification configuration"
        ).read_bytes(),
        strict=True,
    )
    native_basis = native_configuration.model_dump(mode="json")
    native_basis["selected_folder_uids"] = []
    native_basis["resource_audiences"] = [
        audience
        for audience in cast(list[dict[str, object]], native_basis["resource_audiences"])
        if audience.get("resource_kind") != "folder"
    ]
    if native_basis != authority.source.model_dump(mode="json"):
        raise ValueError("native and MCP Grafana protected authorities do not match")
    raw = _protected_file(path, "native Grafana qualification receipt").read_bytes()
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("native Grafana qualification receipt is malformed") from error
    if type(value) is not dict or value.get("schema_version") != "grafana-live-qualification-v1":
        raise ValueError("native Grafana qualification receipt has the wrong schema")
    source = authority.source
    expected_authority = {
        "tenant_id": source.tenant_id,
        "source_instance_id": source.source_instance_id,
        "connector_installation_id": source.connector_installation_id,
        "installation_generation": source.installation_generation,
        "organization_id": source.expected_organization_id,
    }
    actual_authority = value.get("authority")
    if type(actual_authority) is not dict or any(
        actual_authority.get(key) != expected for key, expected in expected_authority.items()
    ):
        raise ValueError("native and MCP Grafana authority do not match")
    if actual_authority.get("authority_digest") != grafana_authority_digest_v1(
        native_configuration
    ):
        raise ValueError("native Grafana authority digest did not match protected configuration")
    if value.get("annotation_window") != {
        "from_milliseconds": annotation_from_milliseconds,
        "to_milliseconds": annotation_to_milliseconds,
    }:
        raise ValueError("native and MCP Grafana annotation windows do not match")
    return raw, (
        native_configuration.expected_organization_id,
        native_configuration.expected_organization_name,
    )


def _plan(
    output: Path,
    *,
    configuration_digest: str,
    discovery_digest: str,
    native_receipt_digest: str,
    annotation_from_milliseconds: int,
    annotation_to_milliseconds: int,
    poll_revision: int,
) -> dict[str, JsonValue]:
    path = output / "capture-plan.json"
    fixed: dict[str, JsonValue] = {
        "schema_version": "grafana-mcp-capture-plan-v1",
        "configuration_digest": configuration_digest,
        "discovery_digest": discovery_digest,
        "native_receipt_digest": native_receipt_digest,
        "annotation_from_milliseconds": annotation_from_milliseconds,
        "annotation_to_milliseconds": annotation_to_milliseconds,
        "poll_revision": poll_revision,
    }
    if path.exists():
        loaded = json.loads(_protected_file(path, "Grafana MCP capture plan").read_bytes())
        if type(loaded) is not dict or any(
            loaded.get(key) != value for key, value in fixed.items()
        ):
            raise RawCustodyConflict("Grafana MCP capture plan conflicts with this run")
        observed_at = loaded.get("observed_at")
        if type(observed_at) is not str:
            raise RawCustodyConflict("Grafana MCP capture plan omitted observation time")
        return cast(dict[str, JsonValue], loaded)
    value = {**fixed, "observed_at": datetime.now(UTC).isoformat()}
    _write_once(path, _canonical_bytes(value))
    return value


async def _ingest(
    authority: GrafanaMcpInstallationAuthorityV1,
    client: McpProtocolClient,
    objects: _FileRawObjectStore,
    broker: _FileRawBroker,
    plan: dict[str, JsonValue],
    verified_organization: tuple[int, str],
) -> GrafanaMcpRunResultV1:
    return await GrafanaMcpIngestionV1(
        authority,
        client,
        objects=objects,
        broker=broker,
        verified_organization=verified_organization,
    ).ingest(
        observed_at=datetime.fromisoformat(cast(str, plan["observed_at"])),
        annotation_from_milliseconds=cast(int, plan["annotation_from_milliseconds"]),
        annotation_to_milliseconds=cast(int, plan["annotation_to_milliseconds"]),
        poll_revision=cast(int, plan["poll_revision"]),
    )


def _receipt(
    result: GrafanaMcpRunResultV1,
    *,
    plan: dict[str, JsonValue],
    raw_object_count: int,
) -> dict[str, object]:
    semantic = [
        *(item.model_dump(mode="json") for item in result.configuration_resources),
        *(item.model_dump(mode="json") for item in result.annotations),
    ]
    return {
        "schema_version": "grafana-mcp-live-qualification-v1",
        "server_pin": {
            "image_digest": GRAFANA_MCP_IMAGE,
            "source_commit": GRAFANA_MCP_SOURCE_COMMIT,
        },
        "cycle_manifest_digest": hashlib.sha256(
            _canonical_bytes(result.manifest.model_dump(mode="json"))
        ).hexdigest(),
        "catalog_digest": result.catalog.digest,
        "profile_digest": result.manifest.tool_profile_digest,
        "native_receipt_digest": plan["native_receipt_digest"],
        "annotation_window": {
            "from_milliseconds": plan["annotation_from_milliseconds"],
            "to_milliseconds": plan["annotation_to_milliseconds"],
        },
        "capture": {
            "annotations": len(result.annotations),
            "configuration_resources": len(result.configuration_resources),
            "exchange_count": len(result.exchanges),
            "raw_object_count": raw_object_count,
        },
        "capture_digest": hashlib.sha256(
            _canonical_bytes(result.manifest.exchange_digests)
        ).hexdigest(),
        "semantic_digest": hashlib.sha256(_canonical_bytes(semantic)).hexdigest(),
        "claims": {
            "database_write": False,
            "evidence_write": False,
            "grafana_query": False,
            "grafana_write": False,
            "model_egress": False,
            "provider_write": False,
            "production_qualified": False,
            "think_enabled": False,
            "usage_reporting": False,
        },
    }


async def _capture_or_replay(
    args: argparse.Namespace,
    authority: GrafanaMcpInstallationAuthorityV1,
    configuration_raw: bytes,
    output: Path,
) -> dict[str, object]:
    if args.native_receipt is None:
        raise ValueError("Grafana MCP capture requires the native qualification receipt")
    if args.native_configuration is None:
        raise ValueError("Grafana MCP capture requires the native qualification configuration")
    if args.stage == "capture" and not args.acknowledge_live_read:
        raise ValueError("live Grafana MCP read was not acknowledged")
    discovery_raw = _protected_file(
        output / "discovery-receipt.json", "Grafana MCP discovery receipt"
    ).read_bytes()
    discovery = json.loads(discovery_raw)
    if type(discovery) is not dict:
        raise ValueError("Grafana MCP discovery receipt is malformed")
    catalog_digest = cast(dict[str, object], discovery.get("server", {})).get("catalog_digest")
    if catalog_digest != GRAFANA_MCP_FULL_CATALOG_DIGEST:
        raise ValueError("Grafana MCP discovery receipt is not pinned")
    sealed_catalog = McpToolCatalogV1.model_validate_json(
        _protected_file(output / "catalog.json", "Grafana MCP sealed catalog").read_bytes(),
        strict=True,
    )
    validate_grafana_mcp_catalog_v1(sealed_catalog)
    if sealed_catalog.digest != catalog_digest:
        raise RawCustodyConflict("Grafana MCP sealed catalog and discovery receipt disagree")
    if discovery != _catalog_receipt(authority, sealed_catalog):
        raise RawCustodyConflict("Grafana MCP discovery receipt changed after review")

    if args.stage == "capture":
        if (
            args.annotation_from_milliseconds is None
            or args.annotation_to_milliseconds is None
            or args.poll_revision is None
        ):
            raise ValueError("Grafana MCP capture bounds are required")
        start = args.annotation_from_milliseconds
        end = args.annotation_to_milliseconds
        revision = args.poll_revision
    else:
        existing_plan = json.loads(
            _protected_file(output / "capture-plan.json", "Grafana MCP capture plan").read_bytes()
        )
        if type(existing_plan) is not dict:
            raise ValueError("Grafana MCP capture plan is malformed")
        start = existing_plan.get("annotation_from_milliseconds")
        end = existing_plan.get("annotation_to_milliseconds")
        revision = existing_plan.get("poll_revision")
        if type(start) is not int or type(end) is not int or type(revision) is not int:
            raise ValueError("Grafana MCP capture plan has invalid bounds")
    if start < 0 or start >= end or revision < 1:
        raise ValueError("Grafana MCP capture bounds are invalid")
    native_raw, verified_organization = _native_receipt(
        args.native_receipt,
        args.native_configuration,
        authority,
        annotation_from_milliseconds=start,
        annotation_to_milliseconds=end,
    )
    plan = _plan(
        output,
        configuration_digest=hashlib.sha256(configuration_raw).hexdigest(),
        discovery_digest=hashlib.sha256(discovery_raw).hexdigest(),
        native_receipt_digest=hashlib.sha256(native_raw).hexdigest(),
        annotation_from_milliseconds=start,
        annotation_to_milliseconds=end,
        poll_revision=revision,
    )
    objects = _FileRawObjectStore(output / "custody" / "objects")
    broker = _FileRawBroker(output / "custody" / "messages")
    existing = objects.exchanges()

    if args.stage == "capture":
        token = _caller_token(authority)
        factory = partial(httpx2.AsyncClient, follow_redirects=False, trust_env=False)
        async with StreamableHttpMcpClientV1(
            authority.mcp,
            McpRuntimeCredentialV1(bearer_token=SecretStr(token)),
            client_factory=factory,
        ) as live:
            live_catalog = await live.discover()
            validate_grafana_mcp_catalog_v1(live_catalog)
            if live_catalog != sealed_catalog:
                raise McpIngestionError("Grafana MCP catalog changed after discovery")
            result = await _ingest(
                authority,
                _ReplayClient(live_catalog, existing, live),
                objects,
                broker,
                plan,
                verified_organization,
            )
    else:
        if not existing:
            raise RawCustodyError("Grafana MCP replay has no custodied exchanges")
        result = await _ingest(
            authority,
            _ReplayClient(sealed_catalog, existing, None),
            objects,
            broker,
            plan,
            verified_organization,
        )
    stored = objects.exchanges()
    if len(stored) != len(result.exchanges):
        raise RawCustodyConflict("Grafana MCP custody contains unexpected exchanges")
    return _receipt(result, plan=plan, raw_object_count=len(stored))


async def _run(args: argparse.Namespace) -> dict[str, object]:
    authority, configuration_raw = _authority(args.configuration)
    output = _external_directory(args.output_root)
    if args.stage == "discover":
        catalog = await _discover_live(authority, _caller_token(authority))
        receipt = _catalog_receipt(authority, catalog)
        _write_once(output / "catalog.json", _canonical_bytes(catalog.model_dump(mode="json")))
        _write_once(output / "discovery-receipt.json", _canonical_bytes(receipt))
        return receipt
    receipt = await _capture_or_replay(args, authority, configuration_raw, output)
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
        RawCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Grafana MCP live qualification failed safely: {error}", file=sys.stderr)
        return 1
    print(
        "Grafana MCP qualification complete: "
        f"stage={args.stage} schema={receipt['schema_version']} credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
