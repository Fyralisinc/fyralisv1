from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.trial_onboarding_oauth import TrialSecretStore
from fyralis.connectors.mcp import McpToolCatalogV1
from fyralis.connectors.slack import SlackMcpToolBindingsV1
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
EnvironmentName = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{2,127}$")]


class LocalSlackChannelV1(Contract):
    channel_id: NonBlank
    display_name: NonBlank
    conversation_kind: Literal["public_channel", "private_channel"] = "public_channel"
    required_compartments: frozenset[NonBlank] = frozenset()

    @model_validator(mode="after")
    def restricted_access_is_explicit(self) -> LocalSlackChannelV1:
        if self.conversation_kind != "public_channel" and not self.required_compartments:
            raise ValueError("restricted Slack channels require an access compartment")
        return self


class LocalSlackMcpVaultCredentialV1(Contract):
    path: Path
    key: EnvironmentName
    passphrase_environment_variable: EnvironmentName = "FYRALIS_SLACK_MCP_DEMO_VAULT_PASSPHRASE"

    @field_validator("path")
    @classmethod
    def path_is_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Slack MCP credential vault path must be absolute")
        return value


class LocalSlackMcpConfigV1(Contract):
    tenant_id: NonBlank
    source_instance_id: NonBlank
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    workspace_id: NonBlank
    authorized_user_id: str | None = None
    server_url: NonBlank = "https://mcp.slack.com/mcp"
    token_environment_variable: EnvironmentName | None = "FYRALIS_SLACK_MCP_ACCESS_TOKEN"
    token_vault: LocalSlackMcpVaultCredentialV1 | None = None
    expected_tool_profile_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    minimum_call_interval_seconds: float = Field(default=1.25, ge=1.2, le=60)
    discover_public_and_private_channels: bool = False
    private_channel_compartment_prefix: NonBlank = "slack-private-channel:"
    channels: tuple[LocalSlackChannelV1, ...] = ()
    tools: SlackMcpToolBindingsV1

    @model_validator(mode="after")
    def authority_is_coherent(self) -> LocalSlackMcpConfigV1:
        if (self.token_environment_variable is None) == (self.token_vault is None):
            raise ValueError("Slack MCP requires exactly one credential source")
        if self.discover_public_and_private_channels and self.channels:
            raise ValueError("Slack MCP channel authority cannot be configured and discovered")
        if not self.discover_public_and_private_channels and not self.channels:
            raise ValueError("Slack MCP requires configured or discovered channel authority")
        identifiers = [channel.channel_id for channel in self.channels]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Slack MCP channels must be unique")
        if (
            any(channel.conversation_kind != "public_channel" for channel in self.channels)
            and self.authorized_user_id is None
        ):
            raise ValueError("restricted Slack MCP ingestion requires authorized_user_id")
        return self


def resolve_local_slack_mcp_token_v1(configuration: LocalSlackMcpConfigV1) -> SecretStr:
    if configuration.token_environment_variable is not None:
        token = os.environ.get(configuration.token_environment_variable)
        if not token:
            raise RuntimeError(f"set {configuration.token_environment_variable}")
        return SecretStr(token)
    vault = configuration.token_vault
    if vault is None:
        raise RuntimeError("Slack MCP credential source is unavailable")
    return TrialSecretStore.from_environment(
        vault.path,
        passphrase_reference=vault.passphrase_environment_variable,
    ).resolve(vault.key)


def slack_mcp_catalog_bindings_v1(catalog: McpToolCatalogV1) -> SlackMcpToolBindingsV1:
    definitions = {item.name: item for item in catalog.tools}
    channel = definitions.get("slack_read_channel")
    thread = definitions.get("slack_read_thread")
    if channel is None or thread is None:
        raise ValueError("Slack MCP catalog omitted channel or thread read tool")
    _requires_properties(channel.input_schema, {"channel_id"})
    _requires_properties(thread.input_schema, {"channel_id", "message_ts"})
    return SlackMcpToolBindingsV1(
        read_channel_tool=channel.name,
        read_thread_tool=thread.name,
        channel_id_argument="channel_id",
        thread_channel_id_argument="channel_id",
        thread_timestamp_argument="message_ts",
    )


def _requires_properties(schema: Mapping[str, object], expected: set[str]) -> None:
    properties = schema.get("properties")
    if type(properties) is not dict or not expected <= properties.keys():
        raise ValueError("Slack MCP tool input schema changed")
