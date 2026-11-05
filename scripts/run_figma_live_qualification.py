"""Run one bounded, read-only Figma MCP known-root qualification."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from pydantic import SecretStr, ValidationError

from fyralis.connectors.figma import (
    FigmaMcpError,
    FigmaMcpRunV1,
    build_figma_mcp_connector_v1,
)
from fyralis.connectors.figma.qualification import FigmaLiveQualificationConfigV1
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpProtocolClient,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
)
from fyralis.connectors.runtime import RawCustodyConflict, RawCustodyError
from fyralis.connectors.runtime.types import (
    RawBrokerReceiptV1,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_SOURCE = "figma"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Figma MCP known-root qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", metavar="SCOPE_SHA256")
    parser.add_argument("--replay-only", action="store_true")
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


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Figma qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Figma qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Figma qualification output permissions are too broad")
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    missing: list[Path] = []
    candidate = path.parent
    while not candidate.exists():
        missing.append(candidate)
        candidate = candidate.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    for directory in missing:
        directory.chmod(0o700)
    path.parent.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            existing_digest = hashlib.sha256(path.read_bytes()).hexdigest()
            proposed_digest = hashlib.sha256(content).hexdigest()
            raise RawCustodyConflict(
                f"Figma qualification artifact {path.name} contains different bytes "
                f"({existing_digest} != {proposed_digest})"
            )
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _configuration(path: Path) -> tuple[FigmaLiveQualificationConfigV1, bytes]:
    protected = _protected_file(path, "Figma qualification configuration")
    if protected == _REPOSITORY_ROOT or _REPOSITORY_ROOT in protected.parents:
        raise ValueError("Figma qualification configuration must be outside the repository")
    raw = protected.read_bytes()
    try:
        configuration = FigmaLiveQualificationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Figma qualification configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Figma qualification configuration is disabled")
    return configuration, raw


class _FileRawObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        if not key.startswith("raw/v3/") or hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Figma qualification raw object is invalid")
        _write_once(self.root / "objects" / key, content)
        return RawObjectReceiptV3(
            object_key=key, content_digest=content_digest, content_length=len(content)
        )

    def exchanges(self) -> tuple[McpCapturedExchangeV1, ...]:
        objects = self.root / "objects" / "raw" / "v3"
        if not objects.exists():
            return ()
        values: list[McpCapturedExchangeV1] = []
        for path in sorted(objects.iterdir()):
            try:
                values.append(
                    McpCapturedExchangeV1.model_validate_json(path.read_bytes(), strict=True)
                )
            except ValidationError as error:
                raise RawCustodyConflict("Figma qualification raw exchange is malformed") from error
        return tuple(values)


class _FileRawBroker:
    def __init__(self, root: Path) -> None:
        self.root = root

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        del partition_key
        digest = hashlib.sha256(message).hexdigest()
        path = self.root / "messages" / f"{message_key}.json"
        receipt_path = self.root / "message-receipts" / f"{message_key}.json"
        if receipt_path.exists():
            try:
                receipt = RawBrokerReceiptV1.model_validate_json(
                    receipt_path.read_bytes(), strict=True
                )
            except ValidationError as error:
                raise RawCustodyConflict(
                    "Figma qualification broker receipt is malformed"
                ) from error
            if (
                receipt.stream_name != stream_name
                or receipt.message_digest != digest
                or path.read_bytes() != message
            ):
                raise RawCustodyConflict("Figma qualification broker identity changed")
            return receipt
        offset = len(tuple((self.root / "message-receipts").glob("*.json")))
        receipt = RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=offset,
            message_key=message_key,
            message_digest=digest,
        )
        _write_once(path, message)
        _write_once(receipt_path, receipt.model_dump_json().encode())
        return receipt


class _ReplayClient:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        exchanges: tuple[McpCapturedExchangeV1, ...],
    ) -> None:
        self.catalog = catalog
        self._exchanges = exchanges

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        matches = [
            exchange
            for exchange in self._exchanges
            if exchange.tool_definition.name == tool_name and exchange.arguments == arguments
        ]
        if len(matches) != 1:
            raise McpIngestionError("Figma provider-off replay is incomplete or ambiguous")
        exchange = matches[0]
        if exchange.tool_catalog_digest != self.catalog.digest:
            raise McpIngestionError("Figma replay catalog identity changed")
        return McpExecutionV1(
            catalog=self.catalog,
            result=exchange.result,
            derived_structured_content=exchange.derived_structured_content,
        )


class _RestartingClient(_ReplayClient):
    def __init__(
        self,
        provider: McpProtocolClient,
        catalog: McpToolCatalogV1,
        exchanges: tuple[McpCapturedExchangeV1, ...],
    ) -> None:
        super().__init__(catalog, exchanges)
        self._provider = provider

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        try:
            return await super().execute(tool_name, arguments)
        except McpIngestionError:
            return await self._provider.execute(tool_name, arguments)


def _live_client(
    configuration: FigmaLiveQualificationConfigV1, secret: str
) -> StreamableHttpMcpClientV1:
    return StreamableHttpMcpClientV1(
        configuration.authority.mcp,
        McpRuntimeCredentialV1(bearer_token=SecretStr(secret)),
    )


def _state(output: Path, scope_digest: str) -> datetime:
    path = output / "run-state.json"
    if path.exists():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            observed_at = datetime.fromisoformat(value["observed_at"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise RawCustodyConflict("Figma qualification run state is malformed") from error
        if value != {"observed_at": observed_at.isoformat(), "scope_digest": scope_digest}:
            raise RawCustodyConflict("Figma qualification run state scope changed")
        return observed_at
    observed_at = datetime.now(UTC)
    _write_once(
        path,
        _canonical_bytes({"observed_at": observed_at.isoformat(), "scope_digest": scope_digest}),
    )
    return observed_at


async def _ingest(
    configuration: FigmaLiveQualificationConfigV1,
    client: McpProtocolClient,
    objects: _FileRawObjectStore,
    broker: _FileRawBroker,
    observed_at: datetime,
) -> FigmaMcpRunV1:
    connector = build_figma_mcp_connector_v1(
        configuration.authority, lambda: client, objects=objects, broker=broker
    )
    return await connector.ingest_known_files(observed_at=observed_at)


def _content_free_receipt(
    configuration: FigmaLiveQualificationConfigV1,
    run: FigmaMcpRunV1,
    catalog: McpToolCatalogV1,
) -> dict[str, object]:
    coverage = [
        {
            "capture_complete": item.capture_complete,
            "coverage_gaps": list(item.coverage_gaps),
            "discovered_pages": len(item.discovered_page_ids),
            "excluded_nodes": len(item.explicitly_excluded_node_ids),
            "file_key_digest": hashlib.sha256(item.file_key.encode()).hexdigest(),
            "inaccessible_targets": len(item.inaccessible_targets),
            "planned_traversal_exhausted": item.planned_traversal_exhausted,
            "surface": item.surface,
            "workspace_complete": item.workspace_complete,
        }
        for item in run.coverage
    ]
    return {
        "schema_version": "figma-live-qualification-receipt-v1",
        "scope_digest": configuration.scope_digest,
        "catalog_digest": catalog.digest,
        "profile_digest": catalog.profile_digest(configuration.authority.mcp.allowed_tool_names),
        "capture": {
            "calls": run.call_count,
            "items": run.item_count,
            "known_roots": len(run.known_file_keys),
            "pagination_disposition": "not_supported_by_selected_tool",
            "snapshots": len(run.snapshots),
            "total_custodied_exchange_bytes": run.total_custodied_exchange_bytes,
        },
        "coverage": coverage,
        "run_digest": hashlib.sha256(_canonical_bytes(run.model_dump(mode="json"))).hexdigest(),
        "claims": {
            "canonical_write": False,
            "company_content_in_receipt": False,
            "figma_write": False,
            "model_egress": False,
            "production_activation": False,
            "think_activation": False,
            "workspace_complete": False,
        },
    }


async def _run_async(
    args: argparse.Namespace,
    configuration: FigmaLiveQualificationConfigV1,
    output: Path,
) -> dict[str, object]:
    objects = _FileRawObjectStore(output / "capture")
    broker = _FileRawBroker(output / "capture")
    observed_at = _state(output, configuration.scope_digest)
    stored_exchanges = objects.exchanges()
    if args.replay_only or (output / "captured-run.json").exists():
        catalog_path = _protected_file(output / "catalog.json", "Figma captured catalog")
        try:
            catalog = McpToolCatalogV1.model_validate_json(catalog_path.read_bytes(), strict=True)
        except ValidationError as error:
            raise RawCustodyConflict("Figma replay artifact is malformed") from error
        run_path = output / "captured-run.json"
        expected: FigmaMcpRunV1 | None = None
        if run_path.exists():
            try:
                expected = FigmaMcpRunV1.model_validate_json(
                    _protected_file(run_path, "Figma captured run").read_bytes(), strict=True
                )
            except ValidationError as error:
                raise RawCustodyConflict("Figma replay artifact is malformed") from error
        run = await _ingest(
            configuration, _ReplayClient(catalog, stored_exchanges), objects, broker, observed_at
        )
        if expected is not None and run != expected:
            raise RawCustodyConflict("Figma provider-off replay changed the captured run")
        if expected is None:
            _write_once(run_path, run.model_dump_json().encode())
    else:
        if args.acknowledge_live_read != configuration.scope_digest:
            raise ValueError("Figma live read acknowledgement does not match the exact scope")
        secret = os.environ.get(configuration.credential_environment_variable)
        if not secret:
            raise ValueError("Figma OAuth credential reference is unavailable")
        provider = _live_client(configuration, secret)
        async with provider:
            catalog = await provider.discover()
            _write_once(output / "catalog.json", catalog.model_dump_json().encode())
            if catalog.digest != configuration.expected_catalog.digest:
                raise McpIngestionError("Figma MCP full catalog changed")
            client = _RestartingClient(provider, catalog, stored_exchanges)
            run = await _ingest(configuration, client, objects, broker, observed_at)
        _write_once(output / "captured-run.json", run.model_dump_json().encode())
    receipt = _content_free_receipt(configuration, run, catalog)
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, _ = _configuration(args.configuration)
    output = _external_directory(args.output_root)
    return asyncio.run(_run_async(args, configuration, output))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        FigmaMcpError,
        McpIngestionError,
        OSError,
        RawCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Figma live qualification failed safely: {error}", file=sys.stderr)
        return 1
    capture = cast(dict[str, object], receipt["capture"])
    print(
        "Figma live qualification sealed: "
        f"roots={capture['known_roots']} calls={capture['calls']} "
        "credential_logged=false company_content_in_receipt=false model_calls=0 figma_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
