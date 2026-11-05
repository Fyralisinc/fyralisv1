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
from pathlib import Path
from typing import Annotated, Literal, cast

from pydantic import AwareDatetime, Field, SecretStr, ValidationError, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpProtocolClient,
    McpRateLimitError,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.miro import (
    MIRO_READ_TOOLS,
    MiroMcpAuthorityV2,
    MiroMcpRunV2,
    build_miro_mcp_connector_v2,
)
from fyralis.connectors.runtime import (
    RawBrokerReceiptV1,
    RawCustodyConflict,
    RawCustodyError,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
    deserialize_raw_capture_message_v3,
)
from fyralis.foundation import Contract

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA_VERSION: Literal["miro-live-qualification-config-v1"] = "miro-live-qualification-config-v1"
_RECEIPT_VERSION = "miro-live-qualification-receipt-v1"
_MANIFEST_VERSION = "miro-live-qualification-manifest-v1"
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class MiroLiveQualificationConfigV1(Contract):
    schema_version: Literal["miro-live-qualification-config-v1"] = _SCHEMA_VERSION
    authority: MiroMcpAuthorityV2
    observed_at: AwareDatetime
    expected_catalog_digest: Sha256Hex
    approved_oauth_scopes: Annotated[tuple[str, ...], Field(min_length=1)]
    credential_environment_variable: Annotated[
        str, Field(pattern=r"^FYRALIS_MIRO_[A-Z0-9_]{1,100}$")
    ]
    authorization_reference: Annotated[str, Field(min_length=1, max_length=1024)]

    @model_validator(mode="after")
    def exact_team_oauth_authority(self) -> MiroLiveQualificationConfigV1:
        authority = self.authority
        if str(authority.source_instance_id) != f"miro:{authority.team_id}":
            raise ValueError("Miro qualification source instance must exactly name its team")
        expected_reference = f"secret://environment/{self.credential_environment_variable}"
        if authority.mcp.credential_reference != expected_reference:
            raise ValueError(
                "Miro OAuth credential reference changed from the approved environment"
            )
        scopes = tuple(sorted(self.approved_oauth_scopes))
        if scopes != self.approved_oauth_scopes or len(scopes) != len(set(scopes)):
            raise ValueError("Miro approved OAuth scopes must be unique and sorted")
        return self


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Miro MCP qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--acknowledge-live-read", metavar="SCOPE_SHA256")
    parser.add_argument("--replay-only", action="store_true")
    parser.add_argument("--print-scope-digest", action="store_true")
    return parser


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _scope_digest(configuration: MiroLiveQualificationConfigV1) -> str:
    authority = configuration.authority
    scope = {
        "tenant_id": str(authority.tenant_id),
        "source_instance_id": str(authority.source_instance_id),
        "connector_installation_id": authority.connector_installation_id,
        "installation_generation": authority.installation_generation,
        "team_id": authority.team_id,
        "observed_at": configuration.observed_at.isoformat(),
        "authorization_reference_digest": hashlib.sha256(
            configuration.authorization_reference.encode()
        ).hexdigest(),
        "excluded_board_ids": authority.excluded_board_ids,
        "excluded_space_ids": authority.excluded_space_ids,
        "excluded_section_ids": authority.excluded_section_ids,
        "approved_oauth_scopes": configuration.approved_oauth_scopes,
        "allowed_tool_names": authority.mcp.allowed_tool_names,
        "server_url": authority.mcp.server_url,
        "expected_catalog_digest": configuration.expected_catalog_digest,
        "expected_tool_profile_digest": authority.mcp.expected_tool_profile_digest,
        "maximum_calls": authority.maximum_calls,
        "maximum_items": authority.maximum_items,
        "maximum_space_depth": authority.maximum_space_depth,
        "maximum_result_bytes": authority.mcp.max_result_bytes,
        "maximum_total_result_bytes": authority.maximum_total_result_bytes,
    }
    return hashlib.sha256(_canonical(scope)).hexdigest()


def _protected_configuration(path: Path) -> tuple[MiroLiveQualificationConfigV1, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Miro qualification configuration is unavailable")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Miro live configuration must be outside the repository")
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Miro qualification configuration permissions are too broad")
    raw = resolved.read_bytes()
    try:
        configuration = MiroLiveQualificationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Miro qualification configuration is malformed") from error
    return configuration, raw


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Miro qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Miro qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise RawCustodyConflict("Miro qualification artifact contains different bytes")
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


def _captured_object(object_key: str, content_digest: str) -> dict[str, str]:
    if (
        not object_key.startswith("raw/v3/")
        or len(object_key.removeprefix("raw/v3/")) != 64
        or len(content_digest) != 64
        or any(character not in "0123456789abcdef" for character in content_digest)
    ):
        raise RawCustodyConflict("Miro qualification checkpoint object is malformed")
    return {"object_key": object_key, "content_digest": content_digest}


def _ordered_objects(value: object) -> list[dict[str, str]]:
    if type(value) is not list:
        raise ValueError("Miro qualification checkpoint objects are malformed")
    ordered: list[dict[str, str]] = []
    for item in value:
        if (
            type(item) is not dict
            or set(item) != {"object_key", "content_digest"}
            or type(item["object_key"]) is not str
            or type(item["content_digest"]) is not str
        ):
            raise ValueError("Miro qualification checkpoint objects are malformed")
        ordered.append(_captured_object(item["object_key"], item["content_digest"]))
    return ordered


class _ProtectedRawObjectStore:
    def __init__(self, root: Path) -> None:
        self._root = root / "objects"
        self._root.mkdir(parents=True, exist_ok=True)
        self._root.chmod(0o700)

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        identity_digest = key.removeprefix("raw/v3/")
        if key != f"raw/v3/{identity_digest}" or len(identity_digest) != 64:
            raise RawCustodyConflict("Miro qualification received an invalid V3 object key")
        if hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Miro qualification raw object digest changed")
        _write_once(self._root / f"{identity_digest}.json", content)
        return RawObjectReceiptV3(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def read(self, key: str, *, expected_digest: str) -> bytes:
        identity_digest = key.removeprefix("raw/v3/")
        if key != f"raw/v3/{identity_digest}" or len(identity_digest) != 64:
            raise RawCustodyConflict("Miro qualification object key is malformed")
        raw = (self._root / f"{identity_digest}.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_digest:
            raise RawCustodyConflict("Miro qualification raw object failed integrity")
        return raw


class _ProtectedRawBroker:
    def __init__(self, root: Path, *, scope_digest: str) -> None:
        self._root = root
        self._scope_digest = scope_digest
        self._messages = root / "broker" / "messages"
        self._receipts = root / "broker" / "receipts"
        self._checkpoints = root / "checkpoints"
        for path in (self._messages, self._receipts, self._checkpoints):
            path.mkdir(parents=True, exist_ok=True)
            path.chmod(0o700)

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
        message_path = self._messages / f"{message_key}.json"
        receipt_path = self._receipts / f"{message_key}.json"
        if message_path.exists() or receipt_path.exists():
            if not message_path.is_file() or not receipt_path.is_file():
                raise RawCustodyConflict("Miro qualification broker custody is partial")
            if message_path.read_bytes() != message:
                raise RawCustodyConflict("Miro qualification broker identity changed bytes")
            receipt = RawBrokerReceiptV1.model_validate_json(receipt_path.read_bytes(), strict=True)
            if (
                receipt.stream_name != stream_name
                or receipt.message_key != message_key
                or receipt.message_digest != digest
            ):
                raise RawCustodyConflict("Miro qualification broker receipt changed")
            self._checkpoint(receipt, message)
            return receipt
        receipt = RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=len(tuple(self._receipts.glob("*.json"))),
            message_key=message_key,
            message_digest=digest,
        )
        _write_once(message_path, message)
        _write_once(receipt_path, _canonical(receipt.model_dump(mode="json")))
        self._checkpoint(receipt, message)
        return receipt

    def _checkpoint(self, receipt: RawBrokerReceiptV1, message: bytes) -> None:
        captured = deserialize_raw_capture_message_v3(message)
        if captured.stream_name != receipt.stream_name:
            raise RawCustodyConflict("Miro qualification checkpoint stream changed")
        ordered: list[dict[str, str]] = []
        if receipt.offset > 0:
            previous = _read_json(self._checkpoints / f"{receipt.offset - 1:06d}.json")
            if (
                previous.get("schema_version") != "miro-live-call-checkpoint-v1"
                or previous.get("scope_digest") != self._scope_digest
                or previous.get("next_call_ordinal") != receipt.offset
                or type(previous.get("ordered_objects")) is not list
            ):
                raise RawCustodyConflict("Miro qualification checkpoint chain changed")
            ordered = _ordered_objects(previous["ordered_objects"])
        ordered = [*ordered, _captured_object(captured.object_key, captured.object_content_digest)]
        checkpoint = {
            "schema_version": "miro-live-call-checkpoint-v1",
            "scope_digest": self._scope_digest,
            "next_call_ordinal": receipt.offset + 1,
            "ordered_objects": ordered,
        }
        _write_once(
            self._checkpoints / f"{receipt.offset:06d}.json",
            _canonical(checkpoint),
        )


class _PinnedMiroClient:
    def __init__(
        self,
        delegate: McpProtocolClient,
        *,
        expected_catalog_digest: str,
        expected_profile_digest: str,
    ) -> None:
        self._delegate = delegate
        self._expected_catalog_digest = expected_catalog_digest
        self._expected_profile_digest = expected_profile_digest
        self.catalog: McpToolCatalogV1 | None = None

    def _validate(self, catalog: McpToolCatalogV1) -> McpToolCatalogV1:
        if catalog.digest != self._expected_catalog_digest:
            raise McpIngestionError("Miro MCP complete catalogue changed")
        if catalog.profile_digest(MIRO_READ_TOOLS) != self._expected_profile_digest:
            raise McpIngestionError("Miro MCP selected schema/profile changed")
        self.catalog = catalog
        return catalog

    async def discover(self) -> McpToolCatalogV1:
        return self._validate(await self._delegate.discover())

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if tool_name not in MIRO_READ_TOOLS:
            raise McpIngestionError("Miro qualification rejected a write or unknown tool")
        execution = await self._delegate.execute(tool_name, arguments)
        self._validate(execution.catalog)
        return execution


class _ReplayClient:
    def __init__(
        self, catalog: McpToolCatalogV1, exchanges: tuple[McpCapturedExchangeV1, ...]
    ) -> None:
        self._catalog = catalog
        self._exchanges = exchanges
        self._offset = 0

    async def discover(self) -> McpToolCatalogV1:
        return self._catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self._offset >= len(self._exchanges):
            raise McpIngestionError("Miro replay exhausted sealed exchanges")
        exchange = self._exchanges[self._offset]
        self._offset += 1
        if exchange.tool_definition.name != tool_name or exchange.arguments != arguments:
            raise McpIngestionError("Miro replay plan changed from sealed exchanges")
        return McpExecutionV1(
            catalog=self._catalog,
            result=exchange.result,
            derived_structured_content=exchange.derived_structured_content,
        )

    def require_exhausted(self) -> None:
        if self._offset != len(self._exchanges):
            raise McpIngestionError("Miro replay left sealed exchanges unused")


class _ResumingMiroClient:
    def __init__(
        self,
        configuration: MiroLiveQualificationConfigV1,
        token: str,
        catalog_path: Path,
        catalog: McpToolCatalogV1 | None,
        prefix: tuple[McpCapturedExchangeV1, ...],
    ) -> None:
        self._configuration = configuration
        self._token = token
        self._catalog_path = catalog_path
        self.catalog = catalog
        self._prefix = prefix
        self._offset = 0
        self._provider_client: StreamableHttpMcpClientV1 | None = None
        self._provider: _PinnedMiroClient | None = None

    async def __aenter__(self) -> _ResumingMiroClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        del args
        if self._provider_client is not None:
            await self._provider_client.__aexit__(None, None, None)

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> McpToolCatalogV1:
        authority = self._configuration.authority
        if catalog.digest != self._configuration.expected_catalog_digest:
            raise McpIngestionError("Miro MCP complete catalogue changed")
        if catalog.profile_digest(MIRO_READ_TOOLS) != authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Miro MCP selected schema/profile changed")
        self.catalog = catalog
        return catalog

    async def _live_provider(self) -> _PinnedMiroClient:
        if self._provider is not None:
            return self._provider
        authority = self._configuration.authority
        client = StreamableHttpMcpClientV1(
            authority.mcp,
            McpRuntimeCredentialV1(bearer_token=SecretStr(self._token)),
        )
        await client.__aenter__()
        pinned = _PinnedMiroClient(
            client,
            expected_catalog_digest=self._configuration.expected_catalog_digest,
            expected_profile_digest=cast(str, authority.mcp.expected_tool_profile_digest),
        )
        try:
            catalog = await pinned.discover()
        except Exception:
            await client.__aexit__(None, None, None)
            raise
        _write_once(
            self._catalog_path,
            _canonical(catalog.model_dump(mode="json")),
        )
        self._provider_client = client
        self._provider = pinned
        self.catalog = catalog
        return pinned

    async def discover(self) -> McpToolCatalogV1:
        if self.catalog is not None:
            return self._validate_catalog(self.catalog)
        provider = await self._live_provider()
        if provider.catalog is None:
            raise McpIngestionError("Miro qualification did not observe a catalogue")
        return self._validate_catalog(provider.catalog)

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self._offset < len(self._prefix):
            exchange = self._prefix[self._offset]
            self._offset += 1
            if exchange.tool_definition.name != tool_name or exchange.arguments != arguments:
                raise McpIngestionError("Miro restart plan changed from custodied prefix")
            catalog = await self.discover()
            return McpExecutionV1(
                catalog=catalog,
                result=exchange.result,
                derived_structured_content=exchange.derived_structured_content,
            )
        provider = await self._live_provider()
        self._offset += 1
        return await provider.execute(tool_name, arguments)

    def require_prefix_consumed(self) -> None:
        if self._offset < len(self._prefix):
            raise McpIngestionError("Miro restart left custodied prefix exchanges unused")


def _resume_state(
    configuration: MiroLiveQualificationConfigV1,
    capture: Path,
    objects: _ProtectedRawObjectStore,
) -> tuple[McpToolCatalogV1 | None, tuple[McpCapturedExchangeV1, ...]]:
    catalog_path = capture / "catalog.json"
    catalog = (
        McpToolCatalogV1.model_validate_json(catalog_path.read_bytes(), strict=True)
        if catalog_path.is_file()
        else None
    )
    if catalog is not None and catalog.digest != configuration.expected_catalog_digest:
        raise ValueError("Miro restart catalogue changed")
    checkpoint_paths = sorted((capture / "checkpoints").glob("*.json"))
    if not checkpoint_paths:
        return catalog, ()
    if [path.name for path in checkpoint_paths] != [
        f"{ordinal:06d}.json" for ordinal in range(len(checkpoint_paths))
    ]:
        raise ValueError("Miro restart checkpoint sequence is incomplete")
    latest = _read_json(checkpoint_paths[-1])
    if (
        latest.get("schema_version") != "miro-live-call-checkpoint-v1"
        or latest.get("scope_digest") != _scope_digest(configuration)
        or latest.get("next_call_ordinal") != len(checkpoint_paths)
    ):
        raise ValueError("Miro restart checkpoint authority changed")
    if catalog is None:
        raise ValueError("Miro restart checkpoint omitted its pinned catalogue")
    ordered = _ordered_objects(latest.get("ordered_objects"))
    if len(ordered) != len(checkpoint_paths):
        raise ValueError("Miro restart checkpoint cardinality changed")
    exchanges = tuple(
        deserialize_mcp_exchange_v1(
            objects.read(
                item["object_key"],
                expected_digest=item["content_digest"],
            )
        )
        for item in ordered
    )
    if any(
        exchange.tool_catalog_digest != catalog.digest
        or exchange.tool_profile_digest != configuration.authority.mcp.expected_tool_profile_digest
        or exchange.observed_at != configuration.observed_at
        for exchange in exchanges
    ):
        raise ValueError("Miro restart exchange authority changed")
    return catalog, exchanges


async def _execute_live(
    configuration: MiroLiveQualificationConfigV1,
    token: str,
    capture: Path,
    objects: _ProtectedRawObjectStore,
    broker: _ProtectedRawBroker,
) -> tuple[MiroMcpRunV2, McpToolCatalogV1, int]:
    authority = configuration.authority
    catalog, prefix = _resume_state(configuration, capture, objects)
    client = _ResumingMiroClient(
        configuration,
        token,
        capture / "catalog.json",
        catalog,
        prefix,
    )
    async with client:
        connector = build_miro_mcp_connector_v2(
            authority,
            lambda: client,
            objects=objects,
            broker=broker,
        )
        run = await connector.ingest_team(observed_at=configuration.observed_at)
        client.require_prefix_consumed()
    if client.catalog is None:
        raise McpIngestionError("Miro qualification did not observe a catalogue")
    return run, client.catalog, len(prefix)


async def _execute_replay(
    configuration: MiroLiveQualificationConfigV1,
    output: Path,
    objects: _ProtectedRawObjectStore,
    broker: _ProtectedRawBroker,
) -> MiroMcpRunV2:
    manifest = _read_json(output / "capture" / "manifest.json")
    if manifest.get("schema_version") != _MANIFEST_VERSION:
        raise ValueError("Miro replay manifest version changed")
    if manifest.get("scope_digest") != _scope_digest(configuration):
        raise ValueError("Miro replay scope changed")
    catalog = McpToolCatalogV1.model_validate_json(
        (output / "capture" / "catalog.json").read_bytes(), strict=True
    )
    if catalog.digest != configuration.expected_catalog_digest:
        raise ValueError("Miro replay catalogue changed")
    raw_objects = manifest.get("ordered_objects")
    if type(raw_objects) is not list or any(
        type(item) is not dict
        or set(item) != {"object_key", "content_digest"}
        or type(item["object_key"]) is not str
        or type(item["content_digest"]) is not str
        for item in raw_objects
    ):
        raise ValueError("Miro replay manifest objects are malformed")
    exchanges = tuple(
        deserialize_mcp_exchange_v1(
            objects.read(
                cast(str, item["object_key"]),
                expected_digest=cast(str, item["content_digest"]),
            )
        )
        for item in raw_objects
    )
    replay = _ReplayClient(catalog, exchanges)
    connector = build_miro_mcp_connector_v2(
        configuration.authority,
        lambda: replay,
        objects=objects,
        broker=broker,
    )
    run = await connector.ingest_team(observed_at=configuration.observed_at)
    replay.require_exhausted()
    return run


def _read_json(path: Path) -> dict[str, object]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Miro qualification artifact is unavailable")
    try:
        value = json.loads(path.read_bytes())
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Miro qualification artifact is malformed") from error
    if type(value) is not dict:
        raise ValueError("Miro qualification artifact is not an object")
    return cast(dict[str, object], value)


def _run_digest(run: MiroMcpRunV2) -> str:
    value = {
        "coverage": run.coverage.model_dump(mode="json"),
        "records": [record.model_dump(mode="json") for record in run.records],
        "exchange_digests": [receipt.exchange_digest for receipt in run.receipts],
    }
    return hashlib.sha256(_canonical(value)).hexdigest()


def _receipt(
    configuration: MiroLiveQualificationConfigV1,
    raw_configuration: bytes,
    run: MiroMcpRunV2,
) -> dict[str, object]:
    coverage = run.coverage
    return {
        "schema_version": _RECEIPT_VERSION,
        "authority": {
            "configuration_digest": hashlib.sha256(raw_configuration).hexdigest(),
            "scope_digest": _scope_digest(configuration),
            "team_id_digest": hashlib.sha256(configuration.authority.team_id.encode()).hexdigest(),
            "installation_generation": configuration.authority.installation_generation,
            "oauth_scope_digest": hashlib.sha256(
                _canonical(configuration.approved_oauth_scopes)
            ).hexdigest(),
            "oauth_scope_verification": "configuration_pinned_provider_enforcement_unverified",
        },
        "catalogue": {
            "catalog_digest": configuration.expected_catalog_digest,
            "selected_profile_digest": configuration.authority.mcp.expected_tool_profile_digest,
            "allowed_tool_count": len(MIRO_READ_TOOLS),
            "write_tools_allowed": False,
        },
        "capture": {
            "calls": len(run.exchanges),
            "exchange_digest": hashlib.sha256(
                _canonical([receipt.exchange_digest for receipt in run.receipts])
            ).hexdigest(),
            "semantic_digest": _run_digest(run),
            "record_count": len(run.records),
        },
        "coverage": {
            "discovered_board_count": len(coverage.discovered_board_ids),
            "excluded_board_count": len(coverage.excluded_board_ids),
            "observed_board_count": len(coverage.observed_board_ids),
            "inaccessible_board_count": len(coverage.inaccessible_board_ids),
            "unassigned_board_count": len(coverage.unassigned_board_ids),
            "unsearchable_board_count": len(coverage.unsearchable_board_ids),
            "discovery_surfaces_exhausted": coverage.discovery_surfaces_exhausted,
            "board_search_enumeration_available": coverage.board_search_enumeration_available,
            "certified_team_inventory_complete": False,
            "absence_is_deletion_evidence": False,
        },
        "bounds": {
            "maximum_calls": configuration.authority.maximum_calls,
            "maximum_items": configuration.authority.maximum_items,
            "maximum_space_depth": configuration.authority.maximum_space_depth,
            "maximum_result_bytes": configuration.authority.mcp.max_result_bytes,
            "maximum_total_result_bytes": configuration.authority.maximum_total_result_bytes,
            "rate_limit_disposition": "not_observed_during_completed_run",
        },
        "claims": {
            "canonical_write": False,
            "company_content_committed": False,
            "database_write": False,
            "model_egress": False,
            "production_activation": False,
            "production_qualified": False,
            "provider_inventory_complete": False,
            "source_write": False,
            "think_activation": False,
        },
    }


def _manifest(configuration: MiroLiveQualificationConfigV1, run: MiroMcpRunV2) -> dict[str, object]:
    return {
        "schema_version": _MANIFEST_VERSION,
        "scope_digest": _scope_digest(configuration),
        "observed_at": configuration.observed_at.isoformat(),
        "ordered_objects": [
            {
                "object_key": receipt.custody.object_receipt.object_key,
                "content_digest": receipt.custody.object_receipt.content_digest,
            }
            for receipt in run.receipts
        ],
        "run_digest": _run_digest(run),
    }


def _failure_disposition(error: Exception) -> str:
    if isinstance(error, McpRateLimitError):
        return "rate_limited"
    if isinstance(error, RawCustodyError):
        return "custody_failed"
    if isinstance(error, (ValidationError, ValueError)):
        return "configuration_or_artifact_rejected"
    return "mcp_read_failed"


def _credential_value(configuration: MiroLiveQualificationConfigV1) -> str | None:
    return os.environ.get(configuration.credential_environment_variable)


def _record_failure(output: Path, scope_digest: str, error: Exception) -> None:
    value: dict[str, object] = {
        "schema_version": "miro-live-qualification-failure-v1",
        "scope_digest": scope_digest,
        "disposition": _failure_disposition(error),
        "credential_logged": False,
        "company_content_committed": False,
        "source_write": False,
        "model_egress": False,
        "production_activation": False,
    }
    if isinstance(error, McpRateLimitError):
        value["retry_after_seconds"] = error.retry_after_seconds
    raw = _canonical(value)
    digest = hashlib.sha256(raw).hexdigest()
    _write_once(output / "failures" / f"{digest}.json", raw)


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration = _protected_configuration(args.configuration)
    scope_digest = _scope_digest(configuration)
    if args.print_scope_digest:
        return {"scope_digest": scope_digest}
    if args.output_root is None:
        raise ValueError("Miro qualification output root is required")
    if not configuration.authority.enabled:
        raise ValueError("Miro qualification configuration is disabled")
    if args.replay_only and args.acknowledge_live_read is not None:
        raise ValueError("Miro provider-off replay does not accept live acknowledgement")
    if not args.replay_only and args.acknowledge_live_read != scope_digest:
        raise ValueError("Miro live read scope was not exactly acknowledged")

    output = _external_directory(args.output_root)
    capture = output / "capture"
    objects = _ProtectedRawObjectStore(capture)
    broker = _ProtectedRawBroker(capture, scope_digest=scope_digest)
    try:
        if args.replay_only:
            run = asyncio.run(_execute_replay(configuration, output, objects, broker))
        else:
            token = _credential_value(configuration)
            if not token:
                raise ValueError("Miro OAuth credential reference is unavailable")
            run, catalog, resumed_prefix_calls = asyncio.run(
                _execute_live(configuration, token, capture, objects, broker)
            )
            _write_once(
                capture / "catalog.json",
                _canonical(catalog.model_dump(mode="json")),
            )
            _write_once(capture / "manifest.json", _canonical(_manifest(configuration, run)))
            if resumed_prefix_calls:
                restart_proof = {
                    "schema_version": "miro-live-restart-proof-v1",
                    "scope_digest": scope_digest,
                    "custodied_prefix_calls": resumed_prefix_calls,
                    "provider_suffix_calls": len(run.exchanges) - resumed_prefix_calls,
                    "prefix_refetched": False,
                    "run_digest": _run_digest(run),
                }
                proof_raw = _canonical(restart_proof)
                _write_once(
                    output / "restart-proofs" / f"{hashlib.sha256(proof_raw).hexdigest()}.json",
                    proof_raw,
                )
        receipt = _receipt(configuration, raw_configuration, run)
        receipt_raw = _canonical(receipt)
        if args.replay_only:
            existing = (output / "qualification-receipt.json").read_bytes()
            if existing != receipt_raw:
                raise ValueError("Miro provider-off replay changed the qualification receipt")
            proof = {
                "schema_version": "miro-provider-off-replay-v1",
                "scope_digest": scope_digest,
                "receipt_digest": hashlib.sha256(existing).hexdigest(),
                "run_digest": _run_digest(run),
                "provider_client_constructed": False,
                "replay_equal": True,
            }
            _write_once(output / "provider-off-replay.json", _canonical(proof))
        else:
            _write_once(output / "qualification-receipt.json", receipt_raw)
        return receipt
    except Exception as error:
        _record_failure(output, scope_digest, error)
        raise


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = _run(args)
    except (McpIngestionError, OSError, RawCustodyError, ValidationError, ValueError) as error:
        print(
            "Miro live qualification failed safely: " + _failure_disposition(error),
            file=sys.stderr,
        )
        return 1
    if args.print_scope_digest:
        print(result["scope_digest"])
        return 0
    capture = cast(dict[str, object], result["capture"])
    coverage = cast(dict[str, object], result["coverage"])
    print(
        "Miro qualification sealed: "
        f"calls={capture['calls']} observed_boards={coverage['observed_board_count']} "
        "credential_logged=false provider_inventory_complete=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
