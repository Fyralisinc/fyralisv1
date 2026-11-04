from __future__ import annotations

import asyncio
import base64
import json
import os
import tempfile
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol, TypeVar

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import (
    AuthorizationCodeResult,
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthToken,
)
from pydantic import AnyUrl, BaseModel, SecretStr

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    StreamableHttpMcpClientV1,
)

NOTION_MCP_URL = "https://mcp.notion.com/mcp"
OAuthModel = TypeVar("OAuthModel", bound=BaseModel)


class NotionMcpSecretStore(Protocol):
    def put(self, variable_name: str, value: SecretStr) -> None: ...

    def resolve(self, variable_name: str) -> SecretStr: ...


class NotionMcpEncryptedSecretStoreV1:
    """Small replace-capable AES-GCM vault for DCR credentials and rotating OAuth tokens."""

    _AAD = b"fyralis-notion-mcp-vault-v1"

    def __init__(self, path: Path, *, encryption_key: SecretStr) -> None:
        try:
            key = base64.urlsafe_b64decode(encryption_key.get_secret_value())
        except (ValueError, TypeError) as error:
            raise ValueError("Notion MCP vault key must be URL-safe base64") from error
        if len(key) != 32:
            raise ValueError("Notion MCP vault key must decode to exactly 32 bytes")
        self._path = path
        self._cipher = AESGCM(key)
        self._lock = threading.Lock()

    def put(self, variable_name: str, value: SecretStr) -> None:
        if not variable_name or not variable_name.replace("_", "").isalnum():
            raise ValueError("Notion MCP secret name is invalid")
        secret = value.get_secret_value()
        if not secret or len(secret) > 65_536:
            raise ValueError("Notion MCP secret value is invalid")
        with self._lock:
            values = self._read()
            values[variable_name] = secret
            self._write(values)

    def resolve(self, variable_name: str) -> SecretStr:
        with self._lock:
            value = self._read().get(variable_name)
        if value is None:
            raise KeyError(variable_name)
        return SecretStr(value)

    def _read(self) -> dict[str, str]:
        if not self._path.exists():
            return {}
        if self._path.is_symlink() or not self._path.is_file():
            raise ValueError("Notion MCP vault path is not a regular file")
        if self._path.stat().st_mode & 0o077:
            raise ValueError("Notion MCP vault permissions are too broad")
        envelope = json.loads(self._path.read_bytes())
        if type(envelope) is not dict or set(envelope) != {"nonce", "ciphertext"}:
            raise ValueError("Notion MCP vault envelope is malformed")
        nonce = base64.urlsafe_b64decode(envelope["nonce"])
        ciphertext = base64.urlsafe_b64decode(envelope["ciphertext"])
        raw = self._cipher.decrypt(nonce, ciphertext, self._AAD)
        values = json.loads(raw)
        if type(values) is not dict or any(
            type(name) is not str or type(value) is not str
            for name, value in values.items()
        ):
            raise ValueError("Notion MCP vault payload is malformed")
        return values

    def _write(self, values: dict[str, str]) -> None:
        raw = json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
        nonce = os.urandom(12)
        envelope = json.dumps(
            {
                "nonce": base64.urlsafe_b64encode(nonce).decode(),
                "ciphertext": base64.urlsafe_b64encode(
                    self._cipher.encrypt(nonce, raw, self._AAD)
                ).decode(),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.parent.chmod(0o700)
        descriptor, temporary = tempfile.mkstemp(dir=self._path.parent)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(envelope)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
            self._path.chmod(0o600)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def __repr__(self) -> str:
        return f"NotionMcpEncryptedSecretStoreV1(path={self._path!r}, secrets=**********)"


class NotionOAuthTokenStorageV1:
    """MCP SDK storage backed only by encrypted secret references.

    The SDK owns discovery, dynamic client registration, PKCE and refresh. This adapter ensures
    rotated tokens and dynamically registered client credentials replace their prior vault value
    atomically from the connector's point of view.
    """

    def __init__(
        self,
        store: NotionMcpSecretStore,
        *,
        token_reference: EnvironmentSecretReferenceV1,
        client_reference: EnvironmentSecretReferenceV1,
    ) -> None:
        self._store = store
        self._token_reference = token_reference
        self._client_reference = client_reference
        self._lock = asyncio.Lock()

    async def get_tokens(self) -> OAuthToken | None:
        return await self._read(self._token_reference, OAuthToken)

    async def set_tokens(self, tokens: OAuthToken) -> None:
        await self._write(self._token_reference, tokens.model_dump_json())

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return await self._read(self._client_reference, OAuthClientInformationFull)

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        await self._write(self._client_reference, client_info.model_dump_json())

    async def _read(
        self,
        reference: EnvironmentSecretReferenceV1,
        model: type[OAuthModel],
    ) -> OAuthModel | None:
        async with self._lock:
            try:
                secret = self._store.resolve(reference.variable_name).get_secret_value()
            except KeyError:
                return None
        return model.model_validate_json(secret)

    async def _write(self, reference: EnvironmentSecretReferenceV1, value: str) -> None:
        async with self._lock:
            self._store.put(reference.variable_name, SecretStr(value))

    def __repr__(self) -> str:
        return "NotionOAuthTokenStorageV1(tokens=**********, client=**********)"


def notion_oauth_provider_v1(
    storage: NotionOAuthTokenStorageV1,
    *,
    redirect_uri: str,
    redirect_handler: Callable[[str], Awaitable[None]],
    callback_handler: Callable[[], Awaitable[AuthorizationCodeResult]],
) -> OAuthClientProvider:
    metadata = OAuthClientMetadata(
        client_name="Fyralis Notion MCP ingestion",
        redirect_uris=[AnyUrl(redirect_uri)],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",
    )
    return OAuthClientProvider(
        NOTION_MCP_URL,
        metadata,
        storage,
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )


def notion_oauth_client_v1(
    authority: McpInstallationAuthorityV1,
    provider: OAuthClientProvider,
    *,
    timeout_seconds: float = 300,
) -> StreamableHttpMcpClientV1:
    if authority.server_url != NOTION_MCP_URL or authority.source_type != "notion":
        raise ValueError("Notion OAuth requires the official Notion MCP authority")
    return StreamableHttpMcpClientV1(
        authority,
        auth=provider,
        timeout_seconds=timeout_seconds,
    )


def notion_workspace_token_client_v1(
    authority: McpInstallationAuthorityV1,
    store: NotionMcpSecretStore,
    reference: EnvironmentSecretReferenceV1,
) -> StreamableHttpMcpClientV1:
    if authority.server_url != NOTION_MCP_URL or authority.source_type != "notion":
        raise ValueError("Notion workspace token requires the official Notion MCP authority")
    credential = McpRuntimeCredentialV1(bearer_token=store.resolve(reference.variable_name))
    return StreamableHttpMcpClientV1(authority, credential)


def credential_free_oauth_summary_v1(tokens: OAuthToken) -> bytes:
    """Return proof-safe token state without serializing any credential."""
    return json.dumps(
        {
            "token_type": tokens.token_type,
            "has_access_token": bool(tokens.access_token),
            "has_refresh_token": bool(tokens.refresh_token),
            "expires_in": tokens.expires_in,
            "scope": tokens.scope,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
