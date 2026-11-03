from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from pydantic import Field, JsonValue, SecretStr, model_validator

from fyralis.connectors.github import (
    GitHubMcpSelectedRepositoryV1,
    PostgresGitHubMcpObservationStore,
    github_mcp_observation_v1,
)
from fyralis.connectors.mcp import (
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCallPlanV1,
    StreamableHttpMcpClientV1,
    capture_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]


class LocalGitHubMcpServerV1(Contract):
    image: Literal[
        "ghcr.io/github/github-mcp-server:v2.0.2@"
        "sha256:ffced0d76e77428532a2ced185516992d77fd146d69eec2f244e6237d1a97796"
    ]
    release: Literal["v2.0.2"]
    source_commit: Literal["eb47a99"]
    url: NonBlank
    protocol_mode: Literal["modern"] = "modern"
    expected_tool_catalog_digest: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$"
    )
    allowed_tools: tuple[NonBlank, ...]

    @model_validator(mode="after")
    def tool_set_is_exact(self) -> LocalGitHubMcpServerV1:
        required = {
            "get_commit",
            "get_file_contents",
            "get_repository_tree",
            "issue_read",
            "list_issues",
            "list_pull_requests",
            "pull_request_read",
            "search_users",
        }
        if set(self.allowed_tools) != required:
            raise ValueError("GitHub MCP smoke authority must contain exactly eight read tools")
        return self


class LocalGitHubMcpCredentialsV1(Contract):
    private_key: NonBlank
    mcp_bearer: NonBlank


class LocalGitHubMcpConfigV1(Contract):
    enabled: bool = False
    tenant_id: NonBlank
    source_instance_id: NonBlank
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    github_app_id: int = Field(ge=1)
    provider_installation_id: int = Field(ge=1)
    provider_account_id: int = Field(ge=1)
    provider_account_type: Literal["organization", "user"]
    approved_closed_history_days: int = Field(ge=0, le=3650)
    selected_repositories: tuple[GitHubMcpSelectedRepositoryV1, ...] = Field(min_length=1)
    server: LocalGitHubMcpServerV1
    credential_references: LocalGitHubMcpCredentialsV1


def _load(path: Path) -> LocalGitHubMcpConfigV1:
    return LocalGitHubMcpConfigV1.model_validate_json(path.read_bytes(), strict=True)


def _token() -> SecretStr:
    value = os.environ.get("FYRALIS_GITHUB_INSTALLATION_TOKEN")
    if not value:
        raise RuntimeError("set FYRALIS_GITHUB_INSTALLATION_TOKEN")
    return SecretStr(value)


def _authority(configuration: LocalGitHubMcpConfigV1) -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=configuration.enabled,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="github",
        protocol_mode="modern",
        server_url=configuration.server.url,
        credential_reference=configuration.credential_references.mcp_bearer,
        allowed_tool_names=configuration.server.allowed_tools,
        expected_tool_catalog_digest=configuration.server.expected_tool_catalog_digest,
    )


def _client(configuration: LocalGitHubMcpConfigV1) -> StreamableHttpMcpClientV1:
    authority = _authority(configuration)
    return StreamableHttpMcpClientV1(
        authority,
        McpRuntimeCredentialV1(bearer_token=_token()),
    )


async def _discover(configuration: LocalGitHubMcpConfigV1) -> None:
    catalog = await _client(configuration).discover()
    if {tool.name for tool in catalog.tools} != set(configuration.server.allowed_tools):
        raise RuntimeError("GitHub MCP catalog differs from the exact eight-tool authority")
    if any(
        tool.output_schema is None
        or tool.annotations is None
        or tool.annotations.get("readOnlyHint") is not True
        for tool in catalog.tools
    ):
        raise RuntimeError("GitHub MCP catalog is not typed and read-only")
    print(
        json.dumps(
            {"catalog_digest": catalog.digest, **catalog.model_dump(mode="json")},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _connect_factory(
    database_url: str,
) -> Callable[[], psycopg.Connection[tuple[object, ...]]]:
    return lambda: psycopg.connect(database_url)


async def _observe(configuration: LocalGitHubMcpConfigV1) -> None:
    if not configuration.enabled:
        raise RuntimeError("set enabled=true only in the external live qualification config")
    if configuration.server.expected_tool_catalog_digest is None:
        raise RuntimeError("run discover and pin expected_tool_catalog_digest before observe")
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if not database_url:
        raise RuntimeError("set FYRALIS_DATABASE_URL")
    authority = _authority(configuration)
    client = _client(configuration)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
            endpoint_url=os.environ.get("FYRALIS_S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="local-github-mcp",
        )
    )
    broker = KafkaConfirmedPublisher(
        KafkaRuntimeConfig(
            bootstrap_servers=os.environ.get(
                "FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"
            ),
            client_id="fyralis-local-github-mcp",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        )
    )
    observations = PostgresGitHubMcpObservationStore(
        _connect_factory(database_url), clock=lambda: datetime.now(UTC)
    )
    receipts = []
    try:
        for repository in configuration.selected_repositories:
            observed_at = datetime.now(UTC)
            arguments: dict[str, JsonValue] = {
                "owner": repository.owner,
                "repo": repository.name,
                "state": "OPEN",
                "orderBy": "UPDATED_AT",
                "direction": "ASC",
                "perPage": 1,
            }
            resource_kind = "github_mcp_open_issues"
            resource_id = f"repository/{repository.repository_id}/mcp_open_issues/none"
            plan = McpToolCallPlanV1(
                capture_id=mcp_capture_id_v1(
                    authority,
                    resource_kind=resource_kind,
                    resource_id=resource_id,
                    tool_name="list_issues",
                    arguments=arguments,
                    observed_at=observed_at,
                ),
                resource_kind=resource_kind,
                resource_id=resource_id,
                raw_stream_name="fyralis.v1.raw.github",
                tool_name="list_issues",
                arguments=arguments,
                observed_at=observed_at,
            )
            receipt = await capture_mcp_tool_call_v1(
                authority, plan, client, objects=objects, broker=broker
            )
            observations.record(
                github_mcp_observation_v1(
                    authority,
                    provider_repository_id=repository.repository_id,
                    receipt=receipt,
                )
            )
            receipts.append(
                {
                    "repository_id": repository.repository_id,
                    "capture_id": receipt.capture_id,
                    "raw_object_key": receipt.custody.object_receipt.object_key,
                    "exchange_digest": receipt.exchange_digest,
                }
            )
    finally:
        broker.close()
        objects.close()
    print(json.dumps({"observations": receipts}, indent=2, sort_keys=True))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Qualify GitHub ingestion through stock MCP")
    parser.add_argument("command", choices=("discover", "observe"))
    parser.add_argument("--config", required=True, type=Path)
    return parser


def main() -> None:
    arguments = _parser().parse_args()
    configuration = _load(arguments.config)
    action = _discover if arguments.command == "discover" else _observe
    try:
        asyncio.run(action(configuration))
    except Exception as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
