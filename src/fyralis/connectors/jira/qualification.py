from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.connectors.jira.mcp_ingestion import (
    JIRA_MCP_REQUIRED_TOOLS,
    JiraMcpIngestionSummaryV1,
    JiraMcpObservationV1,
)
from fyralis.connectors.mcp import McpInstallationAuthorityV1
from fyralis.foundation import Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class JiraMcpLiveQualificationConfigV1(Contract):
    schema_version: Literal["jira-mcp-live-qualification-config-v1"] = (
        "jira-mcp-live-qualification-config-v1"
    )
    enabled: bool = False
    authorization_reference: NonBlank
    authority: McpInstallationAuthorityV1
    vault_path: Path
    vault_passphrase_environment_variable: Annotated[
        str, Field(pattern=r"^FYRALIS_[A-Z0-9_]{1,120}$")
    ] = "FYRALIS_JIRA_MCP_DEMO_VAULT_PASSPHRASE"
    credential_vault_key: Annotated[str, Field(pattern=r"^FYRALIS_JIRA_MCP_OAUTH_[A-Z0-9]{8,64}$")]
    expected_catalog_digest: Sha256Hex
    expected_principal_account_id: NonBlank
    expected_cloud_id: NonBlank
    selected_project_ids: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    include_comments: bool = True
    include_changelogs: bool = True
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 1_000

    @field_validator("vault_path")
    @classmethod
    def vault_is_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Jira qualification vault path must be absolute")
        return value

    @field_validator("selected_project_ids")
    @classmethod
    def projects_are_unique(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("Jira qualification Project IDs must be unique")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def exact_guarded_authority(self) -> JiraMcpLiveQualificationConfigV1:
        if self.enabled != self.authority.enabled:
            raise ValueError("Jira qualification enablement is inconsistent")
        if self.authority.source_type != "jira":
            raise ValueError("Jira qualification requires Jira MCP authority")
        if self.authority.server_url != "https://mcp.atlassian.com/v2/mcp?tools=all":
            raise ValueError("Jira qualification requires the official Atlassian MCP endpoint")
        if self.authority.protocol_mode != "legacy":
            raise ValueError("Jira qualification requires Atlassian legacy negotiation")
        if self.authority.allowed_tool_names != tuple(sorted(JIRA_MCP_REQUIRED_TOOLS)):
            raise ValueError("Jira qualification tool authority is not the exact core read profile")
        if self.authority.expected_tool_profile_digest is None:
            raise ValueError("Jira qualification requires a pinned selected-tool profile")
        expected_reference = f"secret://trial-vault/{self.credential_vault_key}"
        if self.authority.credential_reference != expected_reference:
            raise ValueError("Jira qualification credential reference does not match its vault key")
        return self

    @property
    def scope_digest(self) -> str:
        return hashlib.sha256(
            json.dumps(
                self.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class JiraMcpQualificationRunV1(Contract):
    schema_version: Literal["jira-mcp-qualification-run-v1"] = "jira-mcp-qualification-run-v1"
    observed_at: AwareDatetime
    principal_account_id: NonBlank
    cloud_id: NonBlank
    discovered_project_ids: tuple[NonBlank, ...]
    selected_project_ids: tuple[NonBlank, ...]
    observations: tuple[JiraMcpObservationV1, ...]
    summary: JiraMcpIngestionSummaryV1


__all__ = ["JiraMcpLiveQualificationConfigV1", "JiraMcpQualificationRunV1"]
