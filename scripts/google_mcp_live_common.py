from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Annotated, Any

import httpx2
from pydantic import Field, SecretStr

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
)
from fyralis.connectors.runtime import (
    RawBrokerReceiptV1,
    RawCustodyConflict,
    RawCustodyError,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
)
from fyralis.foundation import Contract

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_OBJECT_KEY = re.compile(r"raw/v[123]/[a-zA-Z0-9._/-]+")
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class GoogleMcpLiveSettingsV1(Contract):
    agentic_oauth_client: bool
    credential_variable: Annotated[str, Field(pattern=r"^FYRALIS_GOOGLE_[A-Z0-9_]+$")]
    expected_principal_email: Annotated[str, Field(min_length=3, max_length=320)]
    expected_scopes: Annotated[tuple[str, ...], Field(min_length=1)]
    comparison_join_key: Sha256Hex

    def model_post_init(self, __context: object) -> None:
        if not self.agentic_oauth_client:
            raise ValueError("Google MCP qualification requires an agentic OAuth client")
        if len(self.expected_scopes) != len(set(self.expected_scopes)):
            raise ValueError("Google MCP expected scopes must be unique")
        forbidden = tuple(scope for scope in self.expected_scopes if not _read_only_scope(scope))
        if forbidden:
            raise ValueError("Google MCP qualification scopes must be read-only")


class GoogleMcpQualificationReceiptV1(Contract):
    schema_version: str = "google-mcp-live-qualification-receipt-v1"
    source_type: str
    stage: str
    authority_digest: Sha256Hex
    comparison_join_key: Sha256Hex
    principal_email: str
    expected_scopes: tuple[str, ...]
    endpoint_profile_digests: tuple[tuple[str, Sha256Hex], ...]
    exchange_digests: tuple[Sha256Hex, ...] = ()
    coverage: dict[str, object]
    provider_write: bool = False
    database_write: bool = False
    evidence_write: bool = False
    model_egress: bool = False
    think_enabled: bool = False
    production_qualified: bool = False


def load_protected_config[Model: Contract](path: Path, model: type[Model]) -> Model:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Google MCP qualification configuration is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Google MCP qualification configuration permissions are too broad")
    return model.model_validate_json(resolved.read_bytes(), strict=True)


def external_output_root(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Google MCP qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Google MCP qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    return resolved


def runtime_credential(settings: GoogleMcpLiveSettingsV1) -> McpRuntimeCredentialV1:
    raw = os.environ.get(settings.credential_variable)
    if not raw or raw != raw.strip() or "\n" in raw:
        raise ValueError("Google MCP credential reference is unavailable")
    return McpRuntimeCredentialV1(bearer_token=SecretStr(raw))


def guarded_client(
    authority: McpInstallationAuthorityV1,
    credential: McpRuntimeCredentialV1,
) -> StreamableHttpMcpClientV1:
    def client_factory(**options: Any) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            **options,
            follow_redirects=False,
            trust_env=False,
        )

    return StreamableHttpMcpClientV1(
        authority,
        credential,
        timeout_seconds=60,
        client_factory=client_factory,
    )


async def verify_google_token(
    settings: GoogleMcpLiveSettingsV1,
    credential: McpRuntimeCredentialV1,
    *,
    client_factory: Callable[..., httpx2.AsyncClient] = httpx2.AsyncClient,
) -> None:
    token = credential.bearer_token.get_secret_value()
    try:
        async with client_factory(
            timeout=15,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.post(
                "https://oauth2.googleapis.com/tokeninfo",
                data={"access_token": token},
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            if len(response.content) > 65_536:
                raise ValueError("Google OAuth token metadata exceeded the byte bound")
            value = response.json()
    except Exception as error:
        raise ValueError("Google OAuth token verification failed") from error
    if type(value) is not dict:
        raise ValueError("Google OAuth token metadata is malformed")
    email = value.get("email")
    if type(email) is not str or email.casefold() != settings.expected_principal_email.casefold():
        raise ValueError("Google OAuth token belongs to an unexpected principal")
    raw_scopes = value.get("scope")
    if type(raw_scopes) is not str:
        raise ValueError("Google OAuth token metadata omitted scopes")
    actual_scopes = frozenset(raw_scopes.split())
    if not set(settings.expected_scopes) <= actual_scopes:
        raise ValueError("Google OAuth token omitted an approved read scope")
    if any(not _read_only_scope(scope) for scope in actual_scopes):
        raise ValueError("Google OAuth token contains a write-capable scope")


def verify_selected_profile(
    catalog: McpToolCatalogV1,
    authority: McpInstallationAuthorityV1,
    *,
    enforce_pin: bool = True,
) -> str:
    profile = catalog.profile_digest(authority.allowed_tool_names)
    if (
        enforce_pin
        and authority.expected_tool_profile_digest is not None
        and profile != authority.expected_tool_profile_digest
    ):
        raise ValueError("Google MCP selected tool profile changed")
    selected = [tool for tool in catalog.tools if tool.name in authority.allowed_tool_names]
    for tool in selected:
        annotations = tool.annotations or {}
        if annotations.get("readOnlyHint") is not True:
            raise ValueError("Google MCP selected tool is not annotated read-only")
        if annotations.get("destructiveHint") is not False:
            raise ValueError("Google MCP selected tool is annotated destructive")
    return profile


def write_discovery(
    output: Path,
    *,
    catalogs: tuple[tuple[str, McpToolCatalogV1, McpInstallationAuthorityV1], ...],
    enforce_pins: bool = True,
) -> None:
    payload = {
        "schema_version": "google-mcp-live-discovery-v1",
        "services": [
            {
                "service": service,
                "catalog_digest": catalog.digest,
                "selected_profile_digest": verify_selected_profile(
                    catalog, authority, enforce_pin=enforce_pins
                ),
                "catalog": catalog.model_dump(mode="json"),
            }
            for service, catalog, authority in catalogs
        ],
    }
    write_once(output / "discovery.json", canonical(payload))


def authority_digest(authority: Contract) -> str:
    return hashlib.sha256(canonical(authority.model_dump(mode="json"))).hexdigest()


def qualification_receipt(
    *,
    source_type: str,
    stage: str,
    authority: Contract,
    settings: GoogleMcpLiveSettingsV1,
    profiles: tuple[tuple[str, str], ...],
    exchanges: tuple[McpCapturedExchangeV1, ...] = (),
    coverage: dict[str, object],
) -> GoogleMcpQualificationReceiptV1:
    return GoogleMcpQualificationReceiptV1(
        source_type=source_type,
        stage=stage,
        authority_digest=authority_digest(authority),
        comparison_join_key=settings.comparison_join_key,
        principal_email=settings.expected_principal_email,
        expected_scopes=settings.expected_scopes,
        endpoint_profile_digests=profiles,
        exchange_digests=tuple(
            hashlib.sha256(exchange.serialize()).hexdigest() for exchange in exchanges
        ),
        coverage=coverage,
    )


def seal_result(
    output: Path,
    *,
    result: Contract,
    receipt: GoogleMcpQualificationReceiptV1,
) -> None:
    write_once(output / "capture-result.json", canonical(result.model_dump(mode="json")))
    write_once(output / "qualification-receipt.json", canonical(receipt.model_dump(mode="json")))


def seal_receipt(output: Path, receipt: GoogleMcpQualificationReceiptV1) -> None:
    write_once(output / "qualification-receipt.json", canonical(receipt.model_dump(mode="json")))


def replay_result[Model: Contract](
    output: Path,
    *,
    result_model: type[Model],
    receipt: GoogleMcpQualificationReceiptV1,
) -> Model:
    raw = _read_private(output / "capture-result.json")
    result = result_model.model_validate_json(raw, strict=True)
    capture_result: Any = result
    exchanges = tuple(capture_result.exchanges)
    receipts = tuple(capture_result.call_receipts)
    if len(exchanges) != len(receipts):
        raise ValueError("Google MCP replay exchange/receipt count changed")
    for exchange, (_, call_receipt) in zip(exchanges, receipts, strict=True):
        serialized = exchange.serialize()
        digest = hashlib.sha256(serialized).hexdigest()
        if digest != call_receipt.exchange_digest:
            raise ValueError("Google MCP replay exchange digest changed")
        object_key = call_receipt.custody.object_receipt.object_key
        if _read_private(output / "raw" / object_key) != serialized:
            raise ValueError("Google MCP replay raw custody changed")
        broker_path = output / "broker" / f"{call_receipt.custody.broker_receipt.message_key}.json"
        broker = _read_private(broker_path)
        if hashlib.sha256(broker).hexdigest() != call_receipt.custody.broker_receipt.message_digest:
            raise ValueError("Google MCP replay broker custody changed")
    existing = GoogleMcpQualificationReceiptV1.model_validate_json(
        _read_private(output / "qualification-receipt.json"), strict=True
    )
    if existing != receipt:
        raise ValueError("Google MCP replay receipt changed")
    return result


def read_qualification_receipt(output: Path) -> GoogleMcpQualificationReceiptV1:
    return GoogleMcpQualificationReceiptV1.model_validate_json(
        _read_private(output / "qualification-receipt.json"), strict=True
    )


class LocalRawObjects:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        if not _OBJECT_KEY.fullmatch(key) or hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Google MCP local raw object identity is invalid")
        write_once(_object_path(self.root, key), content)
        if key.startswith("raw/v3/"):
            return RawObjectReceiptV3(
                object_key=key,
                content_digest=content_digest,
                content_length=len(content),
            )
        if key.startswith("raw/v2/"):
            return RawObjectReceiptV2(
                object_key=key,
                content_digest=content_digest,
                content_length=len(content),
            )
        return RawObjectReceiptV1(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def read(self, key: str) -> bytes:
        if not _OBJECT_KEY.fullmatch(key):
            raise RawCustodyError("Google MCP local raw object identity is invalid")
        return _read_private(_object_path(self.root, key))


class LocalConfirmedBroker:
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
        if not re.fullmatch(r"[a-f0-9]{64}", message_key):
            raise RawCustodyConflict("Google MCP local broker key is invalid")
        write_once(self.root / f"{message_key}.json", message)
        return RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=int(message_key[:15], 16),
            message_key=message_key,
            message_digest=hashlib.sha256(message).hexdigest(),
        )


def write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("Google MCP qualification artifact contains different bytes")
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


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _read_private(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Google MCP qualification artifact is unavailable")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("Google MCP qualification artifact permissions are too broad")
    return path.read_bytes()


def _object_path(root: Path, key: str) -> Path:
    relative = PurePosixPath(key)
    if relative.is_absolute() or ".." in relative.parts or "." in relative.parts:
        raise RawCustodyConflict("Google MCP local raw object identity is invalid")
    return root.joinpath(*relative.parts)


def _read_only_scope(scope: str) -> bool:
    return scope in {
        "openid",
        "email",
        "profile",
        "https://www.googleapis.com/auth/calendar.events.freebusy",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
    } or scope.endswith(".readonly")


__all__ = [
    "GoogleMcpLiveSettingsV1",
    "GoogleMcpQualificationReceiptV1",
    "LocalConfirmedBroker",
    "LocalRawObjects",
    "authority_digest",
    "external_output_root",
    "guarded_client",
    "load_protected_config",
    "qualification_receipt",
    "read_qualification_receipt",
    "replay_result",
    "runtime_credential",
    "seal_receipt",
    "seal_result",
    "verify_google_token",
    "verify_selected_profile",
    "write_discovery",
]
