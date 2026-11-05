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
from typing import Annotated, Any, Literal, cast

import httpx2
from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.connectors.aws import AwsMcpAuthorityV2, AwsMcpRunV2, collect_aws_mcp_v2
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpToolCallPlanV1,
    StreamableHttpMcpClientV1,
    capture_mcp_exchange_v1,
    deserialize_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import (
    RawBrokerReceiptV1,
    RawCustodyError,
    RawObjectReceiptV3,
)
from fyralis.foundation import Contract

_SOURCE = "aws"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_ACKNOWLEDGEMENT = "I acknowledge this bounded read-only AWS MCP live qualification"
_SHA256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class AwsSigV4SourceV1(Contract):
    mode: Literal["ambient", "profile"]
    credential_reference: Annotated[str, Field(pattern=r"^secret://[^\s]{1,500}$")]
    sdk_profile_name: (
        Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")] | None
    ) = None

    @model_validator(mode="after")
    def profile_matches_mode(self) -> AwsSigV4SourceV1:
        if (self.mode == "profile") != (self.sdk_profile_name is not None):
            raise ValueError("AWS SigV4 profile mode requires exactly one SDK profile name")
        return self


class AwsLiveQualificationConfigV1(Contract):
    schema_version: Literal["aws-mcp-live-qualification-config-v1"] = (
        "aws-mcp-live-qualification-config-v1"
    )
    enabled: bool = False
    authorization_reference: Annotated[str, Field(min_length=1, max_length=1024)]
    observed_at: datetime
    expected_catalog_digest: _SHA256
    sigv4: AwsSigV4SourceV1
    authority: AwsMcpAuthorityV2

    @field_validator("observed_at")
    @classmethod
    def observed_at_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("AWS qualification observed_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def enablement_is_consistent(self) -> AwsLiveQualificationConfigV1:
        if self.enabled != self.authority.enabled:
            raise ValueError("AWS qualification and source authority enablement must match")
        if self.sigv4.credential_reference != self.authority.generic.credential_reference:
            raise ValueError("AWS SigV4 and MCP authority credential references must match")
        return self


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run or replay one bounded read-only AWS MCP qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _write_once(path: Path, content: bytes) -> None:
    missing: list[Path] = []
    parent = path.parent
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    path.parent.mkdir(parents=True, exist_ok=True)
    for directory in (*reversed(missing), path.parent):
        directory.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("AWS qualification artifact contains different bytes")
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


def _protected_file(path: Path) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError("AWS qualification configuration is unavailable")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("AWS qualification configuration must be outside the repository")
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("AWS qualification configuration permissions are too broad")
    if stat.S_IMODE(resolved.parent.stat().st_mode) & 0o077:
        raise ValueError("AWS qualification configuration directory permissions are too broad")
    return resolved


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("AWS qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("AWS qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("AWS qualification output permissions are too broad")
    return resolved


def _configuration(path: Path) -> tuple[AwsLiveQualificationConfigV1, bytes]:
    raw = _protected_file(path).read_bytes()
    try:
        configuration = AwsLiveQualificationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("AWS qualification configuration is malformed") from error
    return configuration, raw


class _ExternalRawObjectStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV3:
        if not key.startswith("raw/v3/") or "/" in key.removeprefix("raw/v3/"):
            raise RawCustodyError("AWS qualification raw object key is invalid")
        if hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyError("AWS qualification raw object digest changed")
        path = self._root / "objects" / key
        _write_once(path, content)
        return RawObjectReceiptV3(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def read(self, key: str) -> bytes:
        path = self._root / "objects" / key
        if path.is_symlink() or not path.is_file():
            raise RawCustodyError("AWS qualification raw object is unavailable")
        return path.read_bytes()


class _ExternalRawBroker:
    def __init__(self, root: Path) -> None:
        self._root = root

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        del partition_key
        path = self._root / "broker" / f"{message_key}.json"
        digest = hashlib.sha256(message).hexdigest()
        if path.exists():
            try:
                stored = json.loads(path.read_bytes())
                receipt = RawBrokerReceiptV1.model_validate(stored["receipt"], strict=True)
            except Exception as error:
                raise RawCustodyError("AWS qualification broker receipt is malformed") from error
            if stored.get("message_sha256") != digest or receipt.stream_name != stream_name:
                raise RawCustodyError("AWS qualification broker receipt conflicts")
            return receipt
        offset = len(tuple((self._root / "broker").glob("*.json")))
        receipt = RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=offset,
            message_key=message_key,
            message_digest=digest,
        )
        _write_once(
            path,
            _canonical_bytes(
                {
                    "message_sha256": digest,
                    "receipt": receipt.model_dump(mode="json"),
                }
            ),
        )
        return receipt


class _SigV4HttpxAuth(httpx2.Auth):
    requires_request_body = True

    def __init__(self, credentials: Any, region: str) -> None:
        self._credentials = credentials
        self._region = region

    def auth_flow(self, request: httpx2.Request):  # type: ignore[no-untyped-def]
        from botocore.auth import SigV4Auth  # type: ignore[import-untyped]
        from botocore.awsrequest import AWSRequest  # type: ignore[import-untyped]

        aws_request = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers=dict(request.headers),
        )
        SigV4Auth(self._credentials, "aws-mcp", self._region).add_auth(aws_request)
        request.headers.update(dict(aws_request.headers.items()))
        yield request


def _sigv4_auth(configuration: AwsLiveQualificationConfigV1) -> _SigV4HttpxAuth:
    try:
        from botocore.session import Session  # type: ignore[import-untyped]

        profile = configuration.sigv4.sdk_profile_name
        session = Session(profile=profile) if profile is not None else Session()
        credentials = session.get_credentials()
    except Exception as error:
        raise ValueError("AWS SigV4 credential reference is unavailable") from error
    if credentials is None:
        raise ValueError("AWS SigV4 credential reference is unavailable")
    return _SigV4HttpxAuth(
        credentials.get_frozen_credentials(), configuration.authority.endpoint_region
    )


def _client(
    configuration: AwsLiveQualificationConfigV1, auth: httpx2.Auth
) -> StreamableHttpMcpClientV1:
    return StreamableHttpMcpClientV1(configuration.authority.generic, auth=auth)


class _Capture:
    def __init__(
        self,
        configuration: AwsLiveQualificationConfigV1,
        output: Path,
        *,
        client: StreamableHttpMcpClientV1 | None,
        replay_only: bool,
    ) -> None:
        self.configuration = configuration
        self.output = output
        self.client = client
        self.replay_only = replay_only
        self.objects = _ExternalRawObjectStore(output / "custody")
        self.broker = _ExternalRawBroker(output / "custody")

    def _receipt_path(self, plan: McpToolCallPlanV1) -> Path:
        return self.output / "custody" / "receipts" / f"{plan.capture_id}.json"

    async def __call__(
        self, plan: McpToolCallPlanV1
    ) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
        receipt_path = self._receipt_path(plan)
        if receipt_path.exists():
            return self._replay(plan, receipt_path)
        if self.replay_only or self.client is None:
            raise McpIngestionError("AWS provider-off replay is missing a required capture")
        exchange = await execute_mcp_tool_call_v1(
            self.configuration.authority.generic,
            plan,
            self.client,
        )
        receipt = capture_mcp_exchange_v1(
            self.configuration.authority.generic,
            plan,
            exchange,
            objects=self.objects,
            broker=self.broker,
        )
        _write_once(receipt_path, _canonical_bytes(receipt.model_dump(mode="json")))
        return exchange, receipt

    def _replay(
        self, plan: McpToolCallPlanV1, receipt_path: Path
    ) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
        try:
            receipt = McpIngestionReceiptV1.model_validate_json(
                receipt_path.read_bytes(), strict=True
            )
        except Exception as error:
            raise McpIngestionError("AWS qualification receipt is malformed") from error
        raw = self.objects.read(receipt.custody.object_receipt.object_key)
        if hashlib.sha256(raw).hexdigest() != receipt.exchange_digest:
            raise McpIngestionError("AWS qualification replay digest changed")
        exchange = deserialize_mcp_exchange_v1(raw)
        verified = capture_mcp_exchange_v1(
            self.configuration.authority.generic,
            plan,
            exchange,
            objects=self.objects,
            broker=self.broker,
        )
        if verified != receipt:
            raise McpIngestionError("AWS qualification replay receipt changed")
        return exchange, receipt


def _qualification_receipt(
    configuration: AwsLiveQualificationConfigV1,
    configuration_raw: bytes,
    run: AwsMcpRunV2,
) -> dict[str, object]:
    coverage = run.coverage
    exchange_digests = coverage.exchange_digests
    return {
        "schema_version": "aws-mcp-live-qualification-v1",
        "authority": {
            "scope_digest": hashlib.sha256(configuration_raw).hexdigest(),
            "authorization_reference": configuration.authorization_reference,
            "catalog_digest": configuration.expected_catalog_digest,
            "profile_digest": configuration.authority.generic.expected_tool_profile_digest,
            "endpoint_region": configuration.authority.endpoint_region,
            "account_count": len(configuration.authority.accounts),
            "installation_generation": configuration.authority.generic.installation_generation,
            "credential_reference": configuration.sigv4.credential_reference,
        },
        "capture": {
            "capture_digest": hashlib.sha256("".join(exchange_digests).encode()).hexdigest(),
            "exchange_count": coverage.captured_exchange_count,
            "captured_bytes": coverage.captured_bytes,
            "observed": len(coverage.observed_keys),
            "excluded": len(coverage.excluded_keys),
            "inaccessible": len(coverage.inaccessible_keys),
            "unsupported": len(coverage.unsupported_keys),
            "task_polls": len(coverage.task_completion_polls),
        },
        "bounds": coverage.configured_caps.model_dump(mode="json"),
        "claims": {
            "canonical_write": False,
            "company_content_in_receipt": False,
            "credential_logged": False,
            "model_egress": False,
            "production_activation": False,
            "think_activation": False,
        },
    }


async def _run_async(
    configuration: AwsLiveQualificationConfigV1,
    configuration_raw: bytes,
    output: Path,
    *,
    replay_only: bool,
) -> dict[str, object]:
    if replay_only:
        capture = _Capture(configuration, output, client=None, replay_only=True)
        run = await collect_aws_mcp_v2(
            configuration.authority,
            observed_at=configuration.observed_at,
            capture=capture,
        )
    else:
        auth = _sigv4_auth(configuration)
        client = _client(configuration, auth)
        async with client:
            catalog = await client.discover()
            if catalog.digest != configuration.expected_catalog_digest:
                raise McpIngestionError(
                    "AWS MCP complete catalogue changed from the approved version"
                )
            expected_profile = configuration.authority.generic.expected_tool_profile_digest
            actual_profile = catalog.profile_digest(
                configuration.authority.generic.allowed_tool_names
            )
            if actual_profile != expected_profile:
                raise McpIngestionError("AWS MCP selected tool profile changed")
            capture = _Capture(configuration, output, client=client, replay_only=False)
            run = await collect_aws_mcp_v2(
                configuration.authority,
                observed_at=configuration.observed_at,
                capture=capture,
            )
    receipt = _qualification_receipt(configuration, configuration_raw, run)
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw = _configuration(args.configuration)
    if not configuration.enabled:
        raise ValueError("AWS qualification configuration is disabled")
    if not args.replay_only and args.acknowledge_live_read != _ACKNOWLEDGEMENT:
        raise ValueError("AWS live read acknowledgement did not exactly match")
    output = _external_directory(args.output_root)
    return asyncio.run(_run_async(configuration, raw, output, replay_only=bool(args.replay_only)))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (McpIngestionError, RawCustodyError, ValidationError, OSError, ValueError):
        print(
            "AWS live qualification failed safely; no provider details were emitted",
            file=sys.stderr,
        )
        return 1
    capture = cast(dict[str, object], receipt["capture"])
    print(
        "AWS live qualification sealed: "
        f"exchanges={capture['exchange_count']} inaccessible={capture['inaccessible']} "
        "credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
