from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import webbrowser
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from mcp.shared.auth import AuthorizationCodeResult
from pydantic import Field, SecretStr

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    StreamableHttpMcpClientV1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.notion.mcp_auth import (
    NotionMcpEncryptedSecretStoreV1,
    NotionOAuthTokenStorageV1,
    notion_oauth_client_v1,
    notion_oauth_provider_v1,
    notion_workspace_token_client_v1,
)
from fyralis.connectors.notion.mcp_ingestion import NotionMcpIngestionV1
from fyralis.connectors.notion.mcp_replay import replay_notion_mcp_run_v1
from fyralis.connectors.notion.mcp_results import notion_identity_v1
from fyralis.connectors.notion.mcp_types import (
    NotionMcpAuthProfile,
    NotionMcpDiscoveryPolicyV1,
    NotionMcpInstallationAuthorityV1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId


class NotionMcpLiveConfigV1(Contract):
    enabled: bool = False
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    auth_profile: NotionMcpAuthProfile
    expected_workspace_id: str
    expected_workspace_name: str | None = None
    expected_principal_id: str | None = None
    expected_principal_email: str | None = None
    allowed_tool_names: tuple[str, ...] = ("notion-get-self",)
    expected_tool_profile_digest: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$"
    )
    approved_seed_urls: tuple[str, ...] = ()
    approved_connected_source_types: tuple[str, ...] = ()
    discovery_policy: NotionMcpDiscoveryPolicyV1 = NotionMcpDiscoveryPolicyV1()
    workspace_token_variable: str = "FYRALIS_NOTION_MCP_TOKEN"
    oauth_vault_path: Path = Path(".fyralis/notion-mcp-oauth.vault")
    oauth_vault_key_variable: str = "FYRALIS_NOTION_MCP_VAULT_KEY"
    oauth_redirect_uri: str = "http://127.0.0.1:8765/oauth/notion/callback"


class _EnvironmentSecrets:
    def resolve(self, variable_name: str) -> SecretStr:
        value = os.environ.get(variable_name)
        if not value:
            raise RuntimeError(f"required secret reference {variable_name} is unavailable")
        return SecretStr(value)

    def put(self, variable_name: str, value: SecretStr) -> None:
        del variable_name, value
        raise RuntimeError("environment secrets cannot be replaced")


class _LoopbackOAuthCallback:
    def __init__(self, redirect_uri: str) -> None:
        parsed = urlsplit(redirect_uri)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise ValueError("Notion OAuth callback must use loopback HTTP")
        self._host = parsed.hostname
        self._port = parsed.port or 80
        self._path = parsed.path
        self._future: asyncio.Future[AuthorizationCodeResult] | None = None
        self._server: asyncio.Server | None = None

    async def open(self, authorization_url: str) -> None:
        loop = asyncio.get_running_loop()
        self._future = loop.create_future()
        self._server = await asyncio.start_server(self._receive, self._host, self._port)
        print(f"Authorize Notion in this URL:\n{authorization_url}", file=sys.stderr)
        webbrowser.open(authorization_url)

    async def wait(self) -> AuthorizationCodeResult:
        if self._future is None or self._server is None:
            raise RuntimeError("Notion OAuth callback server was not started")
        prompt = (
            "If the browser shows 127.0.0.1 refused to connect, paste its complete address URL: "
        )
        manual = asyncio.create_task(asyncio.to_thread(input, prompt))
        try:
            done, _ = await asyncio.wait(
                (self._future, manual),
                timeout=300,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if self._future in done:
                return self._future.result()
            if manual in done:
                return self._result_from_url(manual.result())
            raise TimeoutError("Notion OAuth callback timed out")
        finally:
            manual.cancel()
            self._server.close()
            await self._server.wait_closed()

    def _result_from_url(self, callback_url: str) -> AuthorizationCodeResult:
        parsed = urlsplit(callback_url.strip())
        query = parse_qs(parsed.query)
        code = query.get("code", [None])[0]
        state = query.get("state", [None])[0]
        issuer = query.get("iss", [None])[0]
        if parsed.path != self._path or not code:
            raise ValueError("pasted Notion OAuth callback URL is malformed")
        return AuthorizationCodeResult(code=code, state=state, iss=issuer)

    async def _receive(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        status = "200 OK"
        body = b"Notion authorization received. You may close this tab."
        try:
            request_line = (await reader.readline()).decode("ascii")
            method, target, _ = request_line.strip().split(" ", 2)
            parsed = urlsplit(target)
            query = parse_qs(parsed.query)
            code = query.get("code", [None])[0]
            state = query.get("state", [None])[0]
            issuer = query.get("iss", [None])[0]
            if method != "GET" or parsed.path != self._path or not code:
                raise ValueError("malformed Notion OAuth callback")
            if self._future is not None and not self._future.done():
                self._future.set_result(
                    AuthorizationCodeResult(code=code, state=state, iss=issuer)
                )
        except Exception as error:
            status = "400 Bad Request"
            body = b"Notion authorization callback was rejected."
            if self._future is not None and not self._future.done():
                self._future.set_exception(error)
        writer.write(
            f"HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
            + body
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()


def _load(path: Path) -> NotionMcpLiveConfigV1:
    return NotionMcpLiveConfigV1.model_validate_json(path.read_bytes(), strict=True)


def _authority(config: NotionMcpLiveConfigV1) -> NotionMcpInstallationAuthorityV1:
    generic = McpInstallationAuthorityV1(
        enabled=config.enabled,
        tenant_id=TenantId(config.tenant_id),
        source_instance_id=SourceInstanceId(config.source_instance_id),
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        source_type="notion",
        protocol_mode="legacy",
        server_url="https://mcp.notion.com/mcp",
        credential_reference=(
            "secret://encrypted-vault/notion-mcp-oauth"
            if config.auth_profile is NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY
            else f"secret://environment/{config.workspace_token_variable}"
        ),
        allowed_tool_names=config.allowed_tool_names,
        expected_tool_profile_digest=config.expected_tool_profile_digest,
    )
    return NotionMcpInstallationAuthorityV1(
        enabled=config.enabled,
        tenant_id=TenantId(config.tenant_id),
        source_instance_id=SourceInstanceId(config.source_instance_id),
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        auth_profile=config.auth_profile,
        expected_workspace_id=config.expected_workspace_id,
        expected_workspace_name=config.expected_workspace_name,
        expected_principal_id=config.expected_principal_id,
        expected_principal_email=config.expected_principal_email,
        discovery_policy=config.discovery_policy,
        approved_connected_source_types=config.approved_connected_source_types,
        approved_seed_urls=config.approved_seed_urls,
        mcp=generic,
    )


async def _client(
    config: NotionMcpLiveConfigV1,
    authority: NotionMcpInstallationAuthorityV1,
) -> StreamableHttpMcpClientV1:
    if config.auth_profile is NotionMcpAuthProfile.WORKSPACE_TOKEN_GOVERNED:
        return notion_workspace_token_client_v1(
            authority.mcp,
            _EnvironmentSecrets(),
            EnvironmentSecretReferenceV1(variable_name=config.workspace_token_variable),
        )
    raw_key = os.environ.get(config.oauth_vault_key_variable)
    if not raw_key:
        raise RuntimeError(f"set {config.oauth_vault_key_variable} to a base64 32-byte key")
    vault = NotionMcpEncryptedSecretStoreV1(
        config.oauth_vault_path,
        encryption_key=SecretStr(raw_key),
    )
    storage = NotionOAuthTokenStorageV1(
        vault,
        token_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_NOTION_MCP_OAUTH_TOKENS"
        ),
        client_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_NOTION_MCP_OAUTH_CLIENT"
        ),
    )

    callback = _LoopbackOAuthCallback(config.oauth_redirect_uri)

    provider = notion_oauth_provider_v1(
        storage,
        redirect_uri=config.oauth_redirect_uri,
        redirect_handler=callback.open,
        callback_handler=callback.wait,
    )
    return notion_oauth_client_v1(authority.mcp, provider)


async def _run(args: argparse.Namespace) -> None:
    config = _load(args.config)
    runtime_config = (
        config.model_copy(update={"enabled": True}) if args.command == "discover" else config
    )
    authority = _authority(runtime_config)
    client = await _client(runtime_config, authority)
    async with client:
        await _run_connected(args, config, authority, client)


async def _run_connected(
    args: argparse.Namespace,
    config: NotionMcpLiveConfigV1,
    authority: NotionMcpInstallationAuthorityV1,
    client: StreamableHttpMcpClientV1,
) -> None:
    if args.command == "discover":
        catalog = await client.discover()
        observed_at = datetime.now(UTC)
        identity_plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                authority.mcp,
                resource_kind="notion_mcp_identity",
                resource_id="self",
                tool_name="notion-get-self",
                arguments={},
                observed_at=observed_at,
            ),
            resource_kind="notion_mcp_identity",
            resource_id="self",
            raw_stream_name="fyralis.v1.raw.notion",
            tool_name="notion-get-self",
            arguments={},
            observed_at=observed_at,
        )
        identity_exchange = await execute_mcp_tool_call_v1(
            authority.mcp, identity_plan, client
        )
        if identity_exchange.tool_catalog_digest != catalog.digest:
            raise RuntimeError("Notion MCP catalog changed during preflight")
        identity = notion_identity_v1(identity_exchange)
        proof = {
            "catalog_digest": catalog.digest,
            "selected_tool_profile_digest": catalog.profile_digest(
                authority.mcp.allowed_tool_names
            ),
            "preflight_identity": identity.model_dump(mode="json"),
            **catalog.model_dump(mode="json"),
        }
        encoded = json.dumps(proof, ensure_ascii=False, indent=2, sort_keys=True).encode()
        if args.output is not None:
            args.output.write_bytes(encoded + b"\n")
            print(
                json.dumps(
                    {
                        "catalog_digest": catalog.digest,
                        "output": str(args.output),
                        "preflight_identity": identity.model_dump(mode="json"),
                        "tool_count": len(catalog.tools),
                    },
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(encoded.decode())
        return
    if not config.enabled or config.expected_tool_profile_digest is None:
        raise RuntimeError(
            "pin the discovered selected-tool profile digest and set enabled=true before ingest"
        )
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
            endpoint_url=os.environ.get("FYRALIS_S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="local-notion-mcp",
        )
    )
    broker = KafkaConfirmedPublisher(
        KafkaRuntimeConfig(
            bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
            client_id="fyralis-local-notion-mcp",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        )
    )
    try:
        result = await NotionMcpIngestionV1(
            authority,
            client,
            objects=objects,
            broker=broker,
        ).ingest(observed_at=datetime.now(UTC))
    finally:
        broker.close()
        objects.close()
    replay = await replay_notion_mcp_run_v1(authority, result)
    proof = {
        "manifest": result.manifest.model_dump(mode="json"),
        "manifest_digest": result.manifest.digest,
        "offline_replay_digest": replay.manifest.digest,
        "snapshot_count": len(result.snapshots),
        "observation_count": len(result.observations),
        "exchange_count": len(result.exchanges),
    }
    encoded = json.dumps(proof, ensure_ascii=False, indent=2, sort_keys=True).encode()
    if args.output is not None:
        args.output.write_bytes(encoded + b"\n")
        print(
            json.dumps(
                {
                    "exchange_count": len(result.exchanges),
                    "manifest_digest": result.manifest.digest,
                    "observation_count": len(result.observations),
                    "offline_replay_digest": replay.manifest.digest,
                    "output": str(args.output),
                    "resource_count": len(result.manifest.resources),
                    "snapshot_count": len(result.snapshots),
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(encoded.decode())


def main() -> None:
    parser = argparse.ArgumentParser(description="Qualify Notion hosted-MCP ingestion")
    parser.add_argument("command", choices=("discover", "ingest"))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(_run(args))
    except Exception as error:
        print(_safe_error_summary(error), file=sys.stderr)
        raise SystemExit(1) from error


def _safe_error_summary(error: BaseException) -> str:
    pending = [error]
    seen: set[int] = set()
    messages: list[str] = []
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        message = re.sub(
            r"(?i)(code|state|access_token|refresh_token)=([^&\s]+)",
            r"\1=**********",
            str(current),
        )
        messages.append(f"{type(current).__name__}: {message}")
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        if current.__cause__ is not None:
            pending.append(current.__cause__)
    return " | ".join(dict.fromkeys(messages))


if __name__ == "__main__":
    main()
