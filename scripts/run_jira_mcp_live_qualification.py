"""Run one guarded Jira MCP issue/comment/changelog qualification."""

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

from fyralis.app.jira_mcp_onboarding import jira_mcp_vault_key_v1
from fyralis.app.trial_onboarding_oauth import TrialOAuthError, TrialSecretStore
from fyralis.connectors.jira import (
    JiraMcpContractError,
    JiraMcpIngestionRunner,
    JiraMcpObservationV1,
)
from fyralis.connectors.jira.qualification import (
    JiraMcpLiveQualificationConfigV1,
    JiraMcpQualificationRunV1,
)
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
from fyralis.foundation import FrozenClock

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded Jira MCP issue/comment/changelog qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", metavar="SCOPE_SHA256")
    parser.add_argument("--replay-only", action="store_true")
    parser.add_argument("--print-scope-digest", action="store_true")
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


def _external_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError(f"{label} must be outside the repository")
    return resolved


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Jira qualification output cannot be a symlink")
    resolved = _external_path(path, "Jira qualification output")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Jira qualification output permissions are too broad")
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
            raise RawCustodyConflict(
                f"Jira qualification artifact {path.name} contains different bytes"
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


def _configuration(path: Path) -> JiraMcpLiveQualificationConfigV1:
    protected = _protected_file(path, "Jira qualification configuration")
    _external_path(protected, "Jira qualification configuration")
    try:
        configuration = JiraMcpLiveQualificationConfigV1.model_validate_json(
            protected.read_bytes(), strict=True
        )
    except ValidationError as error:
        raise ValueError("Jira qualification configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Jira qualification configuration is disabled")
    expected_key = jira_mcp_vault_key_v1(str(configuration.authority.tenant_id))
    if configuration.credential_vault_key != expected_key:
        raise ValueError("Jira qualification vault key does not match its tenant")
    return configuration


class _FileRawObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        if not key.startswith("raw/v3/") or hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Jira qualification raw object is invalid")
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
                raise RawCustodyConflict("Jira qualification raw exchange is malformed") from error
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
                    "Jira qualification broker receipt is malformed"
                ) from error
            if (
                receipt.stream_name != stream_name
                or receipt.message_digest != digest
                or path.read_bytes() != message
            ):
                raise RawCustodyConflict("Jira qualification broker identity changed")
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
            raise McpIngestionError("Jira provider-off replay is incomplete or ambiguous")
        exchange = matches[0]
        if exchange.tool_catalog_digest != self.catalog.digest:
            raise McpIngestionError("Jira replay catalog identity changed")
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
    configuration: JiraMcpLiveQualificationConfigV1, token: str
) -> StreamableHttpMcpClientV1:
    return StreamableHttpMcpClientV1(
        configuration.authority,
        McpRuntimeCredentialV1(bearer_token=SecretStr(token)),
    )


def _vault_token(configuration: JiraMcpLiveQualificationConfigV1) -> str:
    vault_path = _protected_file(configuration.vault_path, "Jira credential vault")
    _external_path(vault_path, "Jira credential vault")
    vault = TrialSecretStore.from_environment(
        vault_path,
        passphrase_reference=configuration.vault_passphrase_environment_variable,
    )
    return vault.resolve(configuration.credential_vault_key).get_secret_value()


def _validate_catalog(
    configuration: JiraMcpLiveQualificationConfigV1, catalog: McpToolCatalogV1
) -> None:
    if catalog.digest != configuration.expected_catalog_digest:
        raise McpIngestionError("Jira MCP full catalog changed")
    profile = catalog.profile_digest(configuration.authority.allowed_tool_names)
    if profile != configuration.authority.expected_tool_profile_digest:
        raise McpIngestionError("Jira MCP selected tool profile changed")
    selected = {
        item.name: item
        for item in catalog.tools
        if item.name in configuration.authority.allowed_tool_names
    }
    if any((item.annotations or {}).get("readOnlyHint") is not True for item in selected.values()):
        raise McpIngestionError("Jira MCP selected profile is not explicitly read-only")


def _state(output: Path, scope_digest: str) -> datetime:
    path = output / "run-state.json"
    if path.exists():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            observed_at = datetime.fromisoformat(value["observed_at"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise RawCustodyConflict("Jira qualification run state is malformed") from error
        if value != {"observed_at": observed_at.isoformat(), "scope_digest": scope_digest}:
            raise RawCustodyConflict("Jira qualification run state scope changed")
        return observed_at
    observed_at = datetime.now(UTC)
    _write_once(
        path,
        _canonical_bytes({"observed_at": observed_at.isoformat(), "scope_digest": scope_digest}),
    )
    return observed_at


async def _ingest(
    configuration: JiraMcpLiveQualificationConfigV1,
    client: McpProtocolClient,
    objects: _FileRawObjectStore,
    broker: _FileRawBroker,
    observed_at: datetime,
) -> JiraMcpQualificationRunV1:
    observations: list[JiraMcpObservationV1] = []
    runner = JiraMcpIngestionRunner(
        configuration.authority,
        client,
        objects=objects,
        broker=broker,
        clock=FrozenClock(observed_at),
        max_pages=configuration.max_pages,
    )
    principal, sites = await runner.identity_and_sites()
    if principal.account_id != configuration.expected_principal_account_id:
        raise JiraMcpContractError("Jira MCP returned an unexpected principal")
    matching_sites = [item for item in sites if item.cloud_id == configuration.expected_cloud_id]
    if len(matching_sites) != 1:
        raise JiraMcpContractError("Jira MCP returned an unexpected site inventory")
    projects = await runner.projects(configuration.expected_cloud_id)
    selected_ids = frozenset(configuration.selected_project_ids)
    selected = tuple(item for item in projects if item.project_id in selected_ids)
    if {item.project_id for item in selected} != selected_ids:
        raise JiraMcpContractError("Jira MCP omitted an authorized Project")
    summary = await runner.ingest(
        cloud_id=configuration.expected_cloud_id,
        projects=selected,
        include_comments=configuration.include_comments,
        include_changelogs=configuration.include_changelogs,
        observe=observations.append,
    )
    return JiraMcpQualificationRunV1(
        observed_at=observed_at,
        principal_account_id=principal.account_id,
        cloud_id=configuration.expected_cloud_id,
        discovered_project_ids=tuple(item.project_id for item in projects),
        selected_project_ids=tuple(item.project_id for item in selected),
        observations=tuple(observations),
        summary=summary,
    )


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _content_free_receipt(
    configuration: JiraMcpLiveQualificationConfigV1,
    run: JiraMcpQualificationRunV1,
    catalog: McpToolCatalogV1,
    exchange_count: int,
) -> dict[str, object]:
    return {
        "schema_version": "jira-mcp-live-runner-receipt-v1",
        "scope_digest": configuration.scope_digest,
        "catalog_digest": catalog.digest,
        "profile_digest": catalog.profile_digest(configuration.authority.allowed_tool_names),
        "principal_digest": _digest(run.principal_account_id),
        "site_digest": _digest(run.cloud_id),
        "discovered_project_digests": sorted(_digest(item) for item in run.discovered_project_ids),
        "selected_project_digests": sorted(_digest(item) for item in run.selected_project_ids),
        "capture": {
            "custodied_exchanges": exchange_count,
            "raw_source_pages": run.summary.raw_captures,
            "normalized_observations": run.summary.normalized_observations,
            "canonical_candidates": run.summary.canonical_candidates,
            "rejected": run.summary.rejected,
        },
        "run_digest": hashlib.sha256(_canonical_bytes(run.model_dump(mode="json"))).hexdigest(),
        "claims": {
            "canonical_write": False,
            "company_content_in_receipt": False,
            "jira_write": False,
            "model_egress": False,
            "production_activation": False,
            "think_activation": False,
        },
        "limitations": [
            "bounded_selected_projects_only",
            "absence_is_not_deletion",
            "canonical_candidates_are_not_canonical_evidence",
            "scheduled_convergence_not_qualified",
        ],
    }


async def _run_async(
    args: argparse.Namespace,
    configuration: JiraMcpLiveQualificationConfigV1,
    output: Path,
) -> dict[str, object]:
    objects = _FileRawObjectStore(output / "capture")
    broker = _FileRawBroker(output / "capture")
    observed_at = _state(output, configuration.scope_digest)
    stored_exchanges = objects.exchanges()
    captured_run_path = output / "captured-run.json"
    catalog_path = output / "catalog.json"
    if args.replay_only or captured_run_path.exists():
        try:
            catalog = McpToolCatalogV1.model_validate_json(
                _protected_file(catalog_path, "Jira captured catalog").read_bytes(), strict=True
            )
        except ValidationError as error:
            raise RawCustodyConflict("Jira replay catalog is malformed") from error
        _validate_catalog(configuration, catalog)
        expected: JiraMcpQualificationRunV1 | None = None
        if captured_run_path.exists():
            try:
                expected = JiraMcpQualificationRunV1.model_validate_json(
                    _protected_file(captured_run_path, "Jira captured run").read_bytes(),
                    strict=True,
                )
            except ValidationError as error:
                raise RawCustodyConflict("Jira replay run is malformed") from error
        run = await _ingest(
            configuration,
            _ReplayClient(catalog, stored_exchanges),
            objects,
            broker,
            observed_at,
        )
        if expected is not None and run != expected:
            raise RawCustodyConflict("Jira provider-off replay changed the captured run")
        if expected is None:
            _write_once(captured_run_path, run.model_dump_json().encode())
    else:
        if args.acknowledge_live_read != configuration.scope_digest:
            raise ValueError("Jira live read acknowledgement does not match the exact scope")
        token = _vault_token(configuration)
        provider = _live_client(configuration, token)
        async with provider:
            catalog = await provider.discover()
            _write_once(catalog_path, catalog.model_dump_json().encode())
            _validate_catalog(configuration, catalog)
            run = await _ingest(
                configuration,
                _RestartingClient(provider, catalog, stored_exchanges),
                objects,
                broker,
                observed_at,
            )
        _write_once(captured_run_path, run.model_dump_json().encode())
        _write_once(
            output / "restart-proof.json",
            _canonical_bytes(
                {
                    "schema_version": "jira-mcp-restart-proof-v1",
                    "replayed_prefix": len(stored_exchanges),
                    "captured_suffix": len(objects.exchanges()) - len(stored_exchanges),
                    "scope_digest": configuration.scope_digest,
                }
            ),
        )
    receipt = _content_free_receipt(
        configuration, run, catalog, exchange_count=len(objects.exchanges())
    )
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration = _configuration(args.configuration)
    if args.print_scope_digest:
        return {"scope_digest": configuration.scope_digest}
    output = _external_directory(args.output_root)
    return asyncio.run(_run_async(args, configuration, output))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        JiraMcpContractError,
        McpIngestionError,
        OSError,
        RawCustodyError,
        TrialOAuthError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Jira live qualification failed safely: {error}", file=sys.stderr)
        return 1
    if args.print_scope_digest:
        print(receipt["scope_digest"])
        return 0
    capture = cast(dict[str, object], receipt["capture"])
    print(
        "Jira live qualification sealed: "
        f"exchanges={capture['custodied_exchanges']} "
        f"normalized={capture['normalized_observations']} "
        "credential_logged=false company_content_in_receipt=false "
        "model_calls=0 jira_writes=0"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
