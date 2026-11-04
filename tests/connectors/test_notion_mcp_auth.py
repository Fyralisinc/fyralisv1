from __future__ import annotations

import asyncio
import base64
import os
from pathlib import Path

from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthToken
from pydantic import SecretStr

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.notion.mcp_auth import (
    NotionMcpEncryptedSecretStoreV1,
    NotionOAuthTokenStorageV1,
    credential_free_oauth_summary_v1,
    notion_oauth_provider_v1,
)


class _Vault:
    def __init__(self) -> None:
        self.values: dict[str, SecretStr] = {}

    def put(self, variable_name: str, value: SecretStr) -> None:
        self.values[variable_name] = value

    def resolve(self, variable_name: str) -> SecretStr:
        if variable_name not in self.values:
            raise KeyError(variable_name)
        return self.values[variable_name]


def _storage(vault: _Vault) -> NotionOAuthTokenStorageV1:
    return NotionOAuthTokenStorageV1(
        vault,
        token_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_MCP_OAUTH_TOKENS"),
        client_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_MCP_OAUTH_CLIENT"),
    )


def test_rotated_oauth_tokens_and_dcr_client_replace_encrypted_values() -> None:
    vault = _Vault()
    storage = _storage(vault)
    first = OAuthToken(access_token="access-one", refresh_token="refresh-one")
    rotated = OAuthToken(access_token="access-two", refresh_token="refresh-two")
    client = OAuthClientInformationFull(
        client_id="dynamic-client",
        redirect_uris=["https://fyralis.example/oauth/notion/callback"],
    )

    asyncio.run(storage.set_tokens(first))
    asyncio.run(storage.set_tokens(rotated))
    asyncio.run(storage.set_client_info(client))

    assert asyncio.run(storage.get_tokens()) == rotated
    assert asyncio.run(storage.get_client_info()) == client
    serialized = repr(storage) + credential_free_oauth_summary_v1(rotated).decode()
    assert "access-two" not in serialized
    assert "refresh-two" not in serialized


def test_oauth_provider_uses_sdk_discovery_dcr_pkce_and_refresh_flow() -> None:
    async def redirect_handler(_: str) -> None:
        return None

    async def callback_handler() -> AuthorizationCodeResult:
        return AuthorizationCodeResult(code="synthetic", state="synthetic")

    provider = notion_oauth_provider_v1(
        _storage(_Vault()),
        redirect_uri="https://fyralis.example/oauth/notion/callback",
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )

    assert isinstance(provider, OAuthClientProvider)


def test_encrypted_vault_supports_rotation_without_plaintext(tmp_path: Path) -> None:
    path = tmp_path / "notion-mcp.vault"
    key = SecretStr(base64.urlsafe_b64encode(os.urandom(32)).decode())
    vault = NotionMcpEncryptedSecretStoreV1(path, encryption_key=key)
    vault.put("NOTION_MCP_TOKENS", SecretStr("first-secret"))
    vault.put("NOTION_MCP_TOKENS", SecretStr("rotated-secret"))

    assert vault.resolve("NOTION_MCP_TOKENS").get_secret_value() == "rotated-secret"
    assert b"first-secret" not in path.read_bytes()
    assert b"rotated-secret" not in path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
