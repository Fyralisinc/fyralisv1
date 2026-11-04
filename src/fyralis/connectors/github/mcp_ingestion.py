from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from psycopg import Connection
from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    RawCustodyReceiptV3,
)
from fyralis.foundation import Contract

from .acquisition import GitHubCollectionV1
from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from .governed import GitHubResourcePageV1
from .types import GitHubInstallationAuthorityV1, GitHubMcpIdentityAliasV1

_WORK_COLLECTIONS = frozenset(
    {
        GitHubCollectionV1.WORK_ITEMS,
        GitHubCollectionV1.OPEN_WORK_ITEMS,
        GitHubCollectionV1.CLOSED_WORK_ITEMS,
        GitHubCollectionV1.MCP_ISSUES,
        GitHubCollectionV1.MCP_OPEN_ISSUES,
        GitHubCollectionV1.MCP_CLOSED_ISSUES,
        GitHubCollectionV1.MCP_PULL_REQUESTS,
        GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS,
        GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
    }
)
_REVIEW_COMMENT_ID = re.compile(r"(?:#discussion_r|/comments/)([1-9][0-9]*)$")


class GitHubMcpSelectedRepositoryV1(Contract):
    repository_id: int = Field(ge=1)
    owner: str = Field(min_length=1, max_length=255, pattern=r"\S")
    name: str = Field(min_length=1, max_length=255, pattern=r"\S")
    default_branch: str = Field(default="main", min_length=1, max_length=4096, pattern=r"\S")


class GitHubMcpAcquisitionConfigV1(Contract):
    github_authority: GitHubInstallationAuthorityV1
    mcp_authority: McpInstallationAuthorityV1
    selected_repositories: tuple[GitHubMcpSelectedRepositoryV1, ...] = Field(
        min_length=1, max_length=10_000
    )
    page_size: int = Field(default=50, ge=1, le=100)
    max_pages: int = Field(default=100, ge=1, le=10_000)

    @field_validator("selected_repositories")
    @classmethod
    def repositories_are_unique_and_sorted(
        cls, values: tuple[GitHubMcpSelectedRepositoryV1, ...]
    ) -> tuple[GitHubMcpSelectedRepositoryV1, ...]:
        ids = [item.repository_id for item in values]
        names = [(item.owner.casefold(), item.name.casefold()) for item in values]
        if len(ids) != len(set(ids)) or len(names) != len(set(names)):
            raise ValueError("GitHub MCP selected repositories must be unique")
        return tuple(sorted(values, key=lambda item: item.repository_id))

    @model_validator(mode="after")
    def authorities_are_correlated(self) -> GitHubMcpAcquisitionConfigV1:
        github = self.github_authority
        mcp = self.mcp_authority
        if mcp.source_type != "github":
            raise ValueError("GitHub MCP authority must have source type github")
        if mcp.protocol_mode != "modern":
            raise ValueError("GitHub MCP requires modern typed protocol negotiation")
        if (
            github.tenant_id,
            github.source_instance_id,
            github.connector_installation_id,
            github.installation_generation,
            github.enabled,
        ) != (
            mcp.tenant_id,
            mcp.source_instance_id,
            mcp.connector_installation_id,
            mcp.installation_generation,
            mcp.enabled,
        ):
            raise ValueError("GitHub and MCP authorities are not correlated")
        selected = tuple(item.repository_id for item in self.selected_repositories)
        if selected != github.allowed_repository_ids:
            raise ValueError("GitHub MCP repository bindings do not equal selected authority")
        required = {
            "list_issues",
            "issue_read",
            "list_pull_requests",
            "pull_request_read",
            "search_users",
            "get_repository_tree",
            "get_file_contents",
            "get_commit",
        }
        if set(mcp.allowed_tool_names) != required:
            raise ValueError("GitHub MCP authority must expose exactly the required read tools")
        return self


class GitHubMcpExchangeBundleV1(Contract):
    schema_version: Literal["github-mcp-exchange-bundle-v1"] = "github-mcp-exchange-bundle-v1"
    primary: McpCapturedExchangeV1
    supporting: tuple[McpCapturedExchangeV1, ...]

    @model_validator(mode="after")
    def exchanges_share_one_authority(self) -> GitHubMcpExchangeBundleV1:
        expected = (
            self.primary.tenant_id,
            self.primary.source_instance_id,
            self.primary.connector_installation_id,
            self.primary.installation_generation,
            self.primary.server_url,
            self.primary.tool_catalog_digest,
            self.primary.tool_profile_digest,
        )
        for exchange in self.supporting:
            actual = (
                exchange.tenant_id,
                exchange.source_instance_id,
                exchange.connector_installation_id,
                exchange.installation_generation,
                exchange.server_url,
                exchange.tool_catalog_digest,
                exchange.tool_profile_digest,
            )
            if actual != expected or exchange.tool_definition.name != "search_users":
                raise ValueError("GitHub MCP exchange bundle authority does not match")
        return self

    def serialize(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()


class GitHubMcpObservationV1(Contract):
    tenant_id: str
    source_instance_id: str
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    provider_repository_id: int = Field(ge=1)
    resource_kind: str
    resource_id: str
    tool_name: str
    tool_catalog_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    tool_profile_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    exchange_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw_object_key: str = Field(pattern=r"^raw/v3/[a-f0-9]{64}$")
    observed_at: AwareDatetime
    normalization_status: Literal["custodied", "normalized", "unsupported_shape", "rejected"]
    normalization_detail: str | None = None


class GitHubMcpCycleResourceV1(Contract):
    resource_id: str = Field(min_length=1, max_length=512)
    provider_repository_id: int = Field(ge=1)
    resource_kind: str = Field(min_length=1, max_length=128)
    final_capture_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    page_count: int = Field(ge=0)
    outcome: Literal[
        "normalized",
        "recovery_incomplete",
        "inaccessible",
        "unsupported",
        "capped",
        "rejected",
    ]
    detail: str | None = Field(default=None, min_length=1, max_length=1024)

    @model_validator(mode="after")
    def terminal_evidence_matches_outcome(self) -> GitHubMcpCycleResourceV1:
        if self.outcome == "normalized":
            if self.final_capture_id is None or self.page_count < 1 or self.detail is not None:
                raise ValueError("normalized GitHub MCP cycle resources require terminal custody")
        elif self.detail is None:
            raise ValueError("incomplete GitHub MCP cycle resources require explicit detail")
        return self


class GitHubMcpCycleManifestV1(Contract):
    schema_version: Literal["github-mcp-cycle-manifest-v1"] = "github-mcp-cycle-manifest-v1"
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    cycle_kind: Literal["initial", "incremental", "open_inventory"]
    capture_started_at: AwareDatetime
    completed_at: AwareDatetime
    resources: tuple[GitHubMcpCycleResourceV1, ...] = Field(min_length=1)
    status: Literal["complete", "incomplete"]

    @field_validator("resources")
    @classmethod
    def resources_are_unique_and_sorted(
        cls, values: tuple[GitHubMcpCycleResourceV1, ...]
    ) -> tuple[GitHubMcpCycleResourceV1, ...]:
        identifiers = tuple(item.resource_id for item in values)
        if identifiers != tuple(sorted(set(identifiers))):
            raise ValueError("GitHub MCP cycle resources must be unique and sorted")
        return values

    @model_validator(mode="after")
    def completion_follows_capture(self) -> GitHubMcpCycleManifestV1:
        if self.completed_at < self.capture_started_at:
            raise ValueError("GitHub MCP cycle completion predates capture")
        all_normalized = all(resource.outcome == "normalized" for resource in self.resources)
        if (self.status == "complete") != all_normalized:
            raise ValueError("GitHub MCP cycle status does not match terminal evidence")
        return self

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.serialize()).hexdigest()

    def serialize(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()


def github_mcp_cycle_manifest_v1(
    authority: McpInstallationAuthorityV1,
    *,
    cycle_kind: Literal["initial", "incremental", "open_inventory"],
    capture_started_at: datetime,
    completed_at: datetime,
    expected_resources: tuple[AcquisitionResourceV1, ...],
    capture_results: tuple[AcquisitionCaptureResultV1, ...],
    terminal_observations: tuple[GitHubMcpObservationV1, ...],
) -> GitHubMcpCycleManifestV1:
    expected_by_id = {resource.resource_id: resource for resource in expected_resources}
    if len(expected_by_id) != len(expected_resources) or not expected_by_id:
        raise ValueError("GitHub MCP expected cycle resources must be non-empty and unique")
    results_by_id = {result.cursor.resource_id: result for result in capture_results}
    if len(results_by_id) != len(capture_results) or not set(results_by_id) <= set(expected_by_id):
        raise ValueError("GitHub MCP capture results do not match expected cycle resources")
    observations_by_capture = {
        observation.capture_id: observation for observation in terminal_observations
    }
    if len(observations_by_capture) != len(terminal_observations):
        raise ValueError("GitHub MCP terminal observations must have unique capture IDs")

    resources: list[GitHubMcpCycleResourceV1] = []
    for resource_id in sorted(expected_by_id):
        repository_id, collection, _parent = _resource_context(resource_id)
        result = results_by_id.get(resource_id)
        if result is None:
            resources.append(
                GitHubMcpCycleResourceV1(
                    resource_id=resource_id,
                    provider_repository_id=repository_id,
                    resource_kind=f"github_{collection.value}",
                    page_count=0,
                    outcome="recovery_incomplete",
                    detail="resource has no completed custody result",
                )
            )
            continue
        if not isinstance(result.receipt, RawCustodyReceiptV3):
            raise TypeError("GitHub MCP cycle requires raw custody V3")
        receipt = result.receipt
        if not result.cursor.cycle_complete or result.cursor.cursor_version < 1:
            resources.append(
                GitHubMcpCycleResourceV1(
                    resource_id=resource_id,
                    provider_repository_id=repository_id,
                    resource_kind=receipt.resource_kind,
                    final_capture_id=receipt.capture_id,
                    page_count=result.cursor.cursor_version,
                    outcome="recovery_incomplete",
                    detail="resource cursor has not reached a terminal page",
                )
            )
            continue
        observation = observations_by_capture.get(receipt.capture_id)
        if observation is None:
            resources.append(
                GitHubMcpCycleResourceV1(
                    resource_id=resource_id,
                    provider_repository_id=repository_id,
                    resource_kind=receipt.resource_kind,
                    final_capture_id=receipt.capture_id,
                    page_count=result.cursor.cursor_version,
                    outcome="recovery_incomplete",
                    detail="terminal custody has no normalization observation",
                )
            )
            continue
        expected_observation = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
            authority.installation_generation,
            repository_id,
            receipt.resource_kind,
            receipt.resource_id,
            receipt.page_digest,
            receipt.object_receipt.object_key,
        )
        actual_observation = (
            str(observation.tenant_id),
            str(observation.source_instance_id),
            observation.connector_installation_id,
            observation.installation_generation,
            observation.provider_repository_id,
            observation.resource_kind,
            observation.resource_id,
            observation.exchange_digest,
            observation.raw_object_key,
        )
        if actual_observation != expected_observation:
            raise ValueError("GitHub MCP terminal observation conflicts with raw custody")
        outcome: Literal["normalized", "recovery_incomplete", "unsupported", "rejected"]
        if observation.normalization_status == "normalized":
            outcome = "normalized"
        elif observation.normalization_status == "custodied":
            outcome = "recovery_incomplete"
        elif observation.normalization_status == "unsupported_shape":
            outcome = "unsupported"
        else:
            outcome = "rejected"
        resources.append(
            GitHubMcpCycleResourceV1(
                resource_id=resource_id,
                provider_repository_id=repository_id,
                resource_kind=receipt.resource_kind,
                final_capture_id=receipt.capture_id,
                page_count=result.cursor.cursor_version,
                outcome=outcome,
                detail=(
                    None
                    if outcome == "normalized"
                    else observation.normalization_detail
                    or f"terminal observation is {observation.normalization_status}"
                ),
            )
        )
    status: Literal["complete", "incomplete"] = (
        "complete"
        if all(resource.outcome == "normalized" for resource in resources)
        else "incomplete"
    )
    return GitHubMcpCycleManifestV1(
        tenant_id=str(authority.tenant_id),
        source_instance_id=str(authority.source_instance_id),
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        cycle_kind=cycle_kind,
        capture_started_at=capture_started_at,
        completed_at=completed_at,
        resources=tuple(sorted(resources, key=lambda item: item.resource_id)),
        status=status,
    )


class PostgresGitHubMcpObservationStore:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        clock: Callable[[], datetime],
    ) -> None:
        self._connect = connect
        self._clock = clock

    def record(self, observation: GitHubMcpObservationV1) -> None:
        values = (
            observation.tenant_id,
            observation.source_instance_id,
            observation.capture_id,
            observation.connector_installation_id,
            observation.installation_generation,
            observation.provider_repository_id,
            observation.resource_kind,
            observation.resource_id,
            observation.tool_name,
            observation.tool_catalog_digest,
            observation.tool_profile_digest,
            observation.exchange_digest,
            observation.raw_object_key,
            observation.observed_at,
            observation.normalization_status,
            observation.normalization_detail,
        )
        with self._connect() as connection, connection.transaction():
            cursor = connection.execute(
                """
                INSERT INTO connector_runtime.github_mcp_observations (
                    tenant_id, source_instance_id, capture_id, connector_installation_id,
                    installation_generation, provider_repository_id, resource_kind, resource_id,
                    tool_name, tool_catalog_digest, tool_profile_digest, exchange_digest,
                    raw_object_key,
                    observed_at, normalization_status, normalization_detail, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (tenant_id, source_instance_id, capture_id) DO NOTHING
                """,
                (*values, self._clock()),
            )
            if cursor.rowcount == 0:
                stored = connection.execute(
                    """
                    SELECT connector_installation_id, installation_generation,
                           provider_repository_id, resource_kind, resource_id, tool_name,
                           tool_catalog_digest, tool_profile_digest, exchange_digest,
                           raw_object_key, observed_at,
                           normalization_status, normalization_detail
                    FROM connector_runtime.github_mcp_observations
                    WHERE tenant_id=%s AND source_instance_id=%s AND capture_id=%s
                    """,
                    values[:3],
                ).fetchone()
                if stored is None or tuple(stored) != values[3:]:
                    raise ValueError("GitHub MCP observation replay changed immutable content")

    def set_status(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        capture_id: str,
        status: Literal["normalized", "unsupported_shape", "rejected"],
        detail: str | None = None,
    ) -> None:
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                """
                UPDATE connector_runtime.github_mcp_observations
                SET normalization_status=%s, normalization_detail=%s, updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND capture_id=%s
                RETURNING capture_id
                """,
                (
                    status,
                    detail,
                    self._clock(),
                    tenant_id,
                    source_instance_id,
                    capture_id,
                ),
            ).fetchone()
            if row is None:
                raise ValueError("GitHub MCP observation is not custodied")


class PostgresGitHubMcpCycleStore:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        clock: Callable[[], datetime],
    ) -> None:
        self._connect = connect
        self._clock = clock

    def record_complete(self, manifest: GitHubMcpCycleManifestV1) -> str:
        if manifest.status != "complete":
            raise ValueError("incomplete GitHub MCP cycle cannot be sealed complete")
        cycle_id = manifest.digest
        with self._connect() as connection, connection.transaction():
            cursor = connection.execute(
                """
                INSERT INTO connector_runtime.github_mcp_cycles (
                    tenant_id, source_instance_id, cycle_id, connector_installation_id,
                    installation_generation, cycle_kind, capture_started_at, completed_at,
                    status, expected_resource_count, completed_resource_count,
                    manifest_digest, failure_detail, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s,
                    'complete', %s, %s, %s, NULL, %s
                )
                ON CONFLICT (tenant_id, source_instance_id, cycle_id) DO NOTHING
                """,
                (
                    manifest.tenant_id,
                    manifest.source_instance_id,
                    cycle_id,
                    manifest.connector_installation_id,
                    manifest.installation_generation,
                    manifest.cycle_kind,
                    manifest.capture_started_at,
                    manifest.completed_at,
                    len(manifest.resources),
                    len(manifest.resources),
                    manifest.digest,
                    self._clock(),
                ),
            )
            if cursor.rowcount == 0:
                stored = connection.execute(
                    """
                    SELECT manifest_digest
                    FROM connector_runtime.github_mcp_cycles
                    WHERE tenant_id=%s AND source_instance_id=%s AND cycle_id=%s
                    """,
                    (manifest.tenant_id, manifest.source_instance_id, cycle_id),
                ).fetchone()
                if stored is None or stored[0] != manifest.digest:
                    raise ValueError("GitHub MCP cycle replay changed immutable content")
                return cycle_id
            for resource in manifest.resources:
                connection.execute(
                    """
                    INSERT INTO connector_runtime.github_mcp_cycle_resources (
                        tenant_id, source_instance_id, cycle_id, resource_id,
                        provider_repository_id, resource_kind, final_capture_id,
                        page_count, complete, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true, %s)
                    """,
                    (
                        manifest.tenant_id,
                        manifest.source_instance_id,
                        cycle_id,
                        resource.resource_id,
                        resource.provider_repository_id,
                        resource.resource_kind,
                        resource.final_capture_id,
                        resource.page_count,
                        self._clock(),
                    ),
                )
        return cycle_id


class PostgresGitHubMcpIdentityAliasStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect

    def record(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        alias: GitHubMcpIdentityAliasV1,
        created_at: datetime,
    ) -> None:
        prefix = "issue" if alias.resource_kind == "issue" else "pull-request"
        values = (
            tenant_id,
            source_instance_id,
            alias.repository_id,
            alias.resource_kind,
            alias.resource_number,
            alias.native_provider_resource_id,
            f"{prefix}/{alias.native_provider_resource_id}",
            created_at,
        )
        with self._connect() as connection, connection.transaction():
            cursor = connection.execute(
                """
                INSERT INTO connector_runtime.github_source_identity_aliases (
                    tenant_id, source_instance_id, provider_repository_id, resource_kind,
                    resource_number, native_provider_resource_id, native_source_item_key,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (
                    tenant_id, source_instance_id, provider_repository_id,
                    resource_kind, resource_number
                ) DO NOTHING
                """,
                values,
            )
            if cursor.rowcount == 0:
                stored = connection.execute(
                    """
                    SELECT native_provider_resource_id, native_source_item_key
                    FROM connector_runtime.github_source_identity_aliases
                    WHERE tenant_id=%s AND source_instance_id=%s
                      AND provider_repository_id=%s AND resource_kind=%s
                      AND resource_number=%s
                    """,
                    values[:5],
                ).fetchone()
                if stored is None or tuple(stored) != values[5:7]:
                    raise ValueError("GitHub MCP identity alias conflicts with stored mapping")

    def load(
        self, *, tenant_id: str, source_instance_id: str
    ) -> tuple[GitHubMcpIdentityAliasV1, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT provider_repository_id, resource_kind, resource_number,
                       native_provider_resource_id
                FROM connector_runtime.github_source_identity_aliases
                WHERE tenant_id=%s AND source_instance_id=%s
                ORDER BY provider_repository_id, resource_kind, resource_number
                """,
                (tenant_id, source_instance_id),
            ).fetchall()
        return tuple(
            GitHubMcpIdentityAliasV1(
                repository_id=row[0],
                resource_kind=row[1],
                resource_number=row[2],
                native_provider_resource_id=row[3],
            )
            for row in rows
        )


def github_mcp_observation_v1(
    authority: McpInstallationAuthorityV1,
    *,
    provider_repository_id: int,
    receipt: McpIngestionReceiptV1,
) -> GitHubMcpObservationV1:
    return GitHubMcpObservationV1(
        tenant_id=str(authority.tenant_id),
        source_instance_id=str(authority.source_instance_id),
        capture_id=receipt.capture_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        provider_repository_id=provider_repository_id,
        resource_kind=receipt.resource_kind,
        resource_id=receipt.resource_id,
        tool_name=receipt.tool_name,
        tool_catalog_digest=receipt.catalog_digest,
        tool_profile_digest=receipt.profile_digest,
        exchange_digest=receipt.exchange_digest,
        raw_object_key=receipt.custody.object_receipt.object_key,
        observed_at=receipt.observed_at,
        normalization_status="custodied",
    )


def github_mcp_governed_observation_v1(
    authority: McpInstallationAuthorityV1,
    *,
    result: AcquisitionCaptureResultV1,
    raw_exchange: bytes,
) -> GitHubMcpObservationV1:
    receipt = result.receipt
    if not isinstance(receipt, RawCustodyReceiptV3):
        raise TypeError("GitHub MCP governed observation requires raw custody V3")
    exchange, _actor_ids = github_mcp_exchange_and_actor_ids_v1(raw_exchange)
    repository_id, _collection, _parent = _resource_context(receipt.resource_id)
    if (
        receipt.ingress_kind != "mcp_tool_call"
        or receipt.page_digest != hashlib.sha256(raw_exchange).hexdigest()
        or exchange.resource_kind != receipt.resource_kind
        or exchange.resource_id != receipt.resource_id
        or exchange.installation_generation != authority.installation_generation
    ):
        raise ValueError("GitHub MCP governed observation does not match custody")
    return GitHubMcpObservationV1(
        tenant_id=str(authority.tenant_id),
        source_instance_id=str(authority.source_instance_id),
        capture_id=receipt.capture_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        provider_repository_id=repository_id,
        resource_kind=receipt.resource_kind,
        resource_id=receipt.resource_id,
        tool_name=exchange.tool_definition.name,
        tool_catalog_digest=exchange.tool_catalog_digest,
        tool_profile_digest=exchange.tool_profile_digest,
        exchange_digest=receipt.page_digest,
        raw_object_key=receipt.object_receipt.object_key,
        observed_at=exchange.observed_at,
        normalization_status="custodied",
    )


@dataclass
class GitHubMcpResourceClientV1:
    configuration: GitHubMcpAcquisitionConfigV1
    client: McpProtocolClient
    current_github_authority: Callable[[], GitHubInstallationAuthorityV1]
    current_mcp_authority: Callable[[], McpInstallationAuthorityV1]
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    actor_ids_by_login: Callable[[], dict[str, int]] = lambda: {}

    @property
    def max_pages(self) -> int:
        return self.configuration.max_pages

    @property
    def ingress_kind(self) -> str:
        return "mcp_tool_call"

    def assert_current_authority(self) -> None:
        expected_github = self.configuration.github_authority
        expected_mcp = self.configuration.mcp_authority
        if not expected_github.enabled or not expected_mcp.enabled:
            raise GitHubAcquisitionError("GitHub MCP installation is disabled")
        if self.current_github_authority() != expected_github:
            raise GitHubAcquisitionConflict("GitHub authority changed during MCP acquisition")
        if self.current_mcp_authority() != expected_mcp:
            raise GitHubAcquisitionConflict("MCP authority changed during GitHub acquisition")

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> GitHubResourcePageV1:
        self.assert_current_authority()
        github = self.configuration.github_authority
        expected = (
            github.tenant_id,
            github.source_instance_id,
            github.connector_installation_id,
            github.installation_generation,
        )
        actual = (
            resource.tenant_id,
            resource.source_instance_id,
            resource.connector_installation_id,
            resource.installation_generation,
        )
        if actual != expected:
            raise GitHubAcquisitionConflict("GitHub MCP resource authority does not match")
        repository_id, collection, parent = _resource_context(resource.resource_id)
        selected = self._repository(repository_id)
        tool, arguments = self._call(
            resource,
            selected=selected,
            collection=collection,
            parent=parent,
            cursor=cursor,
        )
        observed_at = self.clock()
        if observed_at.tzinfo is None:
            raise GitHubAcquisitionError("GitHub MCP observation time is timezone-naive")
        authority = self.configuration.mcp_authority
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                authority,
                resource_kind=f"github_{collection.value}",
                resource_id=resource.resource_id,
                tool_name=tool,
                arguments=cast(dict[str, JsonValue], arguments),
                observed_at=observed_at,
            ),
            resource_kind=f"github_{collection.value}",
            resource_id=resource.resource_id,
            raw_stream_name="fyralis.v1.raw.github",
            tool_name=tool,
            arguments=cast(dict[str, JsonValue], arguments),
            observed_at=observed_at,
        )
        exchange = _run(execute_mcp_tool_call_v1(authority, plan, self.client))
        self.assert_current_authority()
        next_cursor, complete = github_mcp_page_cursor_v1(exchange)
        supporting: tuple[McpCapturedExchangeV1, ...] = ()
        actor_ids = self.actor_ids_by_login()
        if collection is GitHubCollectionV1.REVIEW_COMMENTS:
            supporting, resolved = self._resolve_review_comment_actors(exchange, resource)
            actor_ids = {**actor_ids, **resolved}
        raw = (
            exchange.serialize()
            if not supporting
            else GitHubMcpExchangeBundleV1(primary=exchange, supporting=supporting).serialize()
        )
        return GitHubResourcePageV1(
            installation_generation=github.installation_generation,
            resource_kind=f"github_{collection.value}",
            resource_id=resource.resource_id,
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=complete,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
            ingress_kind="mcp_tool_call",
            semantic_response=None,
        )

    def replay_semantic_page(self, resource: AcquisitionResourceV1, raw_response: bytes) -> bytes:

        repository_id, collection, parent = _resource_context(resource.resource_id)
        selected = self._repository(repository_id)
        exchange, actor_ids = github_mcp_exchange_and_actor_ids_v1(raw_response)
        semantic = github_mcp_native_page_v1(
            exchange,
            repository_id=repository_id,
            owner=selected.owner,
            repository=selected.name,
            collection=collection,
            parent_number=parent,
            actor_ids_by_login={**self.actor_ids_by_login(), **actor_ids},
        )
        semantic, _reached_history_boundary = self._bounded_semantic_page(resource, semantic)
        return semantic

    def _resolve_review_comment_actors(
        self, exchange: McpCapturedExchangeV1, resource: AcquisitionResourceV1
    ) -> tuple[tuple[McpCapturedExchangeV1, ...], dict[str, int]]:
        root = _object(_structured(exchange), "review threads")
        logins = sorted(
            {
                _text(comment.get("author"), "review comment author")
                for raw_thread in _array(root.get("review_threads"), "review threads")
                for comment in (
                    _object(raw_comment, "review comment")
                    for raw_comment in _array(
                        _object(raw_thread, "review thread").get("comments"),
                        "review comments",
                    )
                )
            }
        )
        exchanges = []
        identities = {}
        for login in logins:
            arguments: dict[str, JsonValue] = {
                "query": f'"{login}" in:login',
                "page": 1,
                "perPage": 10,
            }
            observed_at = self.clock()
            if observed_at.tzinfo is None:
                raise GitHubAcquisitionError("GitHub MCP observation time is timezone-naive")
            authority = self.configuration.mcp_authority
            resource_id = f"{resource.resource_id}/actor/{login}"
            plan = McpToolCallPlanV1(
                capture_id=mcp_capture_id_v1(
                    authority,
                    resource_kind="github_actor_identity",
                    resource_id=resource_id,
                    tool_name="search_users",
                    arguments=arguments,
                    observed_at=observed_at,
                ),
                resource_kind="github_actor_identity",
                resource_id=resource_id,
                raw_stream_name="fyralis.v1.raw.github",
                tool_name="search_users",
                arguments=arguments,
                observed_at=observed_at,
            )
            resolved = _run(execute_mcp_tool_call_v1(authority, plan, self.client))
            matches = [
                item
                for raw_item in _array(
                    _object(_structured(resolved), "user search").get("items"),
                    "user search items",
                )
                for item in (_object(raw_item, "user search item"),)
                if item.get("login") == login
            ]
            if len(matches) != 1:
                raise GitHubAcquisitionConflict(
                    "GitHub MCP review comment author did not resolve exactly"
                )
            identities[login] = _positive(matches[0].get("id"), "actor ID")
            exchanges.append(resolved)
        self.assert_current_authority()
        return tuple(exchanges), identities

    def _repository(self, repository_id: int) -> GitHubMcpSelectedRepositoryV1:
        for item in self.configuration.selected_repositories:
            if item.repository_id == repository_id:
                return item
        raise GitHubAcquisitionError("GitHub MCP repository is not selected")

    def _call(
        self,
        resource: AcquisitionResourceV1,
        *,
        selected: GitHubMcpSelectedRepositoryV1,
        collection: GitHubCollectionV1,
        parent: int | None,
        cursor: str | None,
    ) -> tuple[str, dict[str, object]]:
        base: dict[str, object] = {"owner": selected.owner, "repo": selected.name}
        if collection in {
            GitHubCollectionV1.MCP_ISSUES,
            GitHubCollectionV1.MCP_OPEN_ISSUES,
            GitHubCollectionV1.MCP_CLOSED_ISSUES,
        }:
            base.update(
                {
                    "state": (
                        "OPEN"
                        if collection is GitHubCollectionV1.MCP_OPEN_ISSUES
                        else "CLOSED"
                        if collection is GitHubCollectionV1.MCP_CLOSED_ISSUES
                        else None
                    ),
                    "orderBy": "UPDATED_AT",
                    "direction": "ASC",
                    "perPage": self.configuration.page_size,
                }
            )
            if base["state"] is None:
                base.pop("state")
            if cursor is not None:
                base["after"] = cursor
            if resource.range_start is not None:
                base["since"] = resource.range_start.isoformat()
            return "list_issues", base
        if collection in {
            GitHubCollectionV1.MCP_PULL_REQUESTS,
            GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS,
            GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
        }:
            page = 1 if cursor is None else _page(cursor)
            base.update(
                {
                    "state": (
                        "open"
                        if collection is GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS
                        else "closed"
                        if collection is GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS
                        else "all"
                    ),
                    "sort": "updated",
                    "direction": (
                        "desc"
                        if collection is GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS
                        else "asc"
                    ),
                    "page": page,
                    "perPage": self.configuration.page_size,
                }
            )
            return "list_pull_requests", base
        if parent is None:
            raise GitHubAcquisitionError("GitHub MCP child collection requires a parent")
        if collection is GitHubCollectionV1.ISSUE_COMMENTS:
            page = 1 if cursor is None else _page(cursor)
            base.update(
                {
                    "method": "get_comments",
                    "issue_number": parent,
                    "page": page,
                    "perPage": self.configuration.page_size,
                }
            )
            return "issue_read", base
        method = {
            GitHubCollectionV1.PULL_REVIEWS: "get_reviews",
            GitHubCollectionV1.REVIEW_COMMENTS: "get_review_comments",
        }.get(collection)
        if method is None:
            raise GitHubAcquisitionError("unsupported GitHub MCP collection")
        base.update(
            {
                "method": method,
                "pullNumber": parent,
                "perPage": self.configuration.page_size,
            }
        )
        if method == "get_review_comments":
            if cursor is not None:
                base["after"] = cursor
        else:
            page = 1 if cursor is None else _page(cursor)
            base["page"] = page
        return "pull_request_read", base

    def _bounded_semantic_page(
        self, resource: AcquisitionResourceV1, semantic: bytes
    ) -> tuple[bytes, bool]:
        if resource.range_start is None and resource.range_end is None:
            return semantic, False
        retained: list[dict[str, object]] = []
        reached_history_boundary = False
        for item in _array(json.loads(semantic), "work range"):
            value_item = _object(item, "work range item")
            value = value_item.get("updated_at")
            if type(value) is not str:
                raise GitHubAcquisitionConflict("GitHub MCP work item omitted updated time")
            try:
                updated = datetime.fromisoformat(value)
            except ValueError as error:
                raise GitHubAcquisitionConflict(
                    "GitHub MCP work item has malformed time"
                ) from error
            if updated.tzinfo is None:
                raise GitHubAcquisitionConflict("GitHub MCP work item time is timezone-naive")
            if resource.range_start is not None and updated < resource.range_start:
                reached_history_boundary = True
                continue
            if resource.range_end is not None and updated >= resource.range_end:
                continue
            retained.append(cast(dict[str, object], value_item))
        bounded = json.dumps(
            retained, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        return bounded, reached_history_boundary


def github_mcp_initial_work_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    configuration: GitHubMcpAcquisitionConfigV1,
    as_of: datetime,
) -> tuple[AcquisitionResourceV1, ...]:
    if as_of.tzinfo is None:
        raise ValueError("GitHub MCP history reference time must be timezone-aware")
    github = configuration.github_authority
    expected = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
    )
    actual = (
        github.tenant_id,
        github.source_instance_id,
        github.connector_installation_id,
        github.installation_generation,
    )
    if installation.source_type != "github" or expected != actual:
        raise ValueError("GitHub MCP installation does not match authority")
    cutoff = as_of.astimezone(UTC) - timedelta(days=github.approved_closed_history_days)
    resources: list[AcquisitionResourceV1] = []
    for selected in configuration.selected_repositories:
        for collection, lane, start, end in (
            (GitHubCollectionV1.MCP_CLOSED_ISSUES, AcquisitionLaneV1.BACKFILL, cutoff, as_of),
            (
                GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
                AcquisitionLaneV1.BACKFILL,
                cutoff,
                as_of,
            ),
            (GitHubCollectionV1.MCP_OPEN_ISSUES, AcquisitionLaneV1.LIVE, None, None),
            (GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS, AcquisitionLaneV1.LIVE, None, None),
            (GitHubCollectionV1.MCP_ISSUES, AcquisitionLaneV1.LIVE, None, None),
            (GitHubCollectionV1.MCP_PULL_REQUESTS, AcquisitionLaneV1.LIVE, None, None),
        ):
            resources.append(
                AcquisitionResourceV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    resource_id=(f"repository/{selected.repository_id}/{collection.value}/none"),
                    lane=lane,
                    range_start=start,
                    range_end=end,
                )
            )
    return tuple(sorted(resources, key=lambda item: item.resource_id))


def github_mcp_native_page_v1(
    exchange: McpCapturedExchangeV1,
    *,
    repository_id: int,
    owner: str,
    repository: str,
    collection: GitHubCollectionV1,
    parent_number: int | None,
    actor_ids_by_login: dict[str, int] | None = None,
) -> bytes:
    """Qualify one typed stock-GitHub-MCP result and project the native page contract.

    The projection is deliberately private to the normalization seam. Raw custody retains the
    complete MCP exchange; this function neither performs provider access nor invents missing
    provider identity.
    """

    if exchange.source_type != "github":
        raise McpIngestionError("MCP exchange is not a GitHub source exchange")
    if exchange.tool_definition.output_schema is None:
        raise McpIngestionError("GitHub MCP tool has no qualified output schema")
    arguments = exchange.arguments
    if arguments.get("owner") != owner or arguments.get("repo") != repository:
        raise McpIngestionError("GitHub MCP exchange repository does not match custody")
    structured = _structured(exchange)
    tool = exchange.tool_definition.name

    if collection in _WORK_COLLECTIONS:
        pull_collection = collection in {
            GitHubCollectionV1.MCP_PULL_REQUESTS,
            GitHubCollectionV1.MCP_OPEN_PULL_REQUESTS,
            GitHubCollectionV1.MCP_CLOSED_PULL_REQUESTS,
        }
        expected = "list_pull_requests" if pull_collection else "list_issues"
        if tool != expected:
            raise McpIngestionError("GitHub MCP work tool does not match its binding")
        values = (
            structured
            if tool == "list_pull_requests"
            else _object(structured, "issue list").get("issues")
        )
        items = _array(values, "work list")
        projected = [
            _work_item(item, repository_id=repository_id, pull=pull_collection) for item in items
        ]
    elif collection is GitHubCollectionV1.ISSUE_COMMENTS:
        if (
            tool not in {"issue_read", "pull_request_read"}
            or arguments.get("method") != "get_comments"
        ):
            raise McpIngestionError("GitHub MCP comment tool does not match its binding")
        if parent_number is None or _parent(arguments, tool) != parent_number:
            raise McpIngestionError("GitHub MCP comments are not bound to their custody parent")
        values = (
            _object(structured, "issue comments").get("comments")
            if tool == "issue_read"
            else structured
        )
        projected = [
            _issue_comment(item, owner, repository, parent_number)
            for item in _array(values, "comments")
        ]
    elif collection is GitHubCollectionV1.PULL_REVIEWS:
        _require_pull_method(tool, arguments, "get_reviews", parent_number)
        projected = [_review(item) for item in _array(structured, "reviews")]
    elif collection is GitHubCollectionV1.REVIEW_COMMENTS:
        _require_pull_method(tool, arguments, "get_review_comments", parent_number)
        if parent_number is None:
            raise McpIngestionError("GitHub MCP review comments require a parent")
        projected = _review_comments(
            structured,
            owner=owner,
            repository=repository,
            parent_number=parent_number,
            actor_ids_by_login=actor_ids_by_login or {},
        )
    else:  # pragma: no cover - the enum is deliberately exhaustive here
        raise McpIngestionError("unsupported GitHub MCP collection")
    return json.dumps(projected, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def github_mcp_page_cursor_v1(exchange: McpCapturedExchangeV1) -> tuple[str | None, bool]:
    structured = _structured(exchange)
    if exchange.tool_definition.name == "list_issues":
        page_info = _object(_object(structured, "issue list").get("pageInfo"), "page info")
        has_next = page_info.get("hasNextPage")
        if type(has_next) is not bool:
            raise McpIngestionError("GitHub MCP issue page has malformed completeness")
        cursor = page_info.get("endCursor")
        if has_next and (type(cursor) is not str or not cursor):
            raise McpIngestionError("GitHub MCP issue page omitted its next cursor")
        return (cast(str, cursor) if has_next else None, not has_next)
    if (
        exchange.tool_definition.name == "pull_request_read"
        and exchange.arguments.get("method") == "get_review_comments"
    ):
        page_info = _object(_object(structured, "review threads").get("pageInfo"), "page info")
        has_next = page_info.get("hasNextPage")
        cursor = page_info.get("endCursor")
        if type(has_next) is not bool or (has_next and (type(cursor) is not str or not cursor)):
            raise McpIngestionError("GitHub MCP review-comment page has malformed completeness")
        return (cast(str, cursor) if has_next else None, not has_next)
    values = structured
    if exchange.tool_definition.name == "issue_read":
        values = _object(structured, "issue read").get("comments")
    count = len(_array(values, "paginated result"))
    per_page = exchange.arguments.get("perPage")
    if type(per_page) is not int or per_page < 1:
        raise McpIngestionError("GitHub MCP page has no qualified page size")
    page = exchange.arguments.get("page", 1)
    if type(page) is not int or page < 1:
        raise McpIngestionError("GitHub MCP page has a malformed page number")
    complete = count < per_page
    return (None if complete else str(page + 1), complete)


def github_mcp_exchange_and_actor_ids_v1(
    raw: bytes,
) -> tuple[McpCapturedExchangeV1, dict[str, int]]:
    """Replay a single exchange or the bounded review-comment identity bundle."""
    try:
        decoded = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise McpIngestionError("GitHub MCP raw exchange is malformed") from error
    if type(decoded) is not dict:
        raise McpIngestionError("GitHub MCP raw exchange is not an object")
    if decoded.get("schema_version") != "github-mcp-exchange-bundle-v1":
        from fyralis.connectors.mcp import deserialize_mcp_exchange_v1

        return deserialize_mcp_exchange_v1(raw), {}
    bundle = GitHubMcpExchangeBundleV1.model_validate_json(raw, strict=True)
    identities: dict[str, int] = {}
    for exchange in bundle.supporting:
        if exchange.tool_definition.name != "search_users":
            raise McpIngestionError("GitHub MCP bundle contains an unsupported identity call")
        query = exchange.arguments.get("query")
        if type(query) is not str:
            raise McpIngestionError("GitHub MCP identity call omitted its query")
        matches = _array(
            _object(_structured(exchange), "user search").get("items"),
            "user search items",
        )
        exact = [
            item
            for raw_item in matches
            for item in (_object(raw_item, "user search item"),)
            if query == f'"{item.get("login")}" in:login'
        ]
        if len(exact) != 1:
            raise McpIngestionError("GitHub MCP identity replay is ambiguous")
        login = _text(exact[0].get("login"), "actor login")
        if login in identities:
            raise McpIngestionError("GitHub MCP identity bundle repeats an actor")
        identities[login] = _positive(exact[0].get("id"), "actor ID")
    return bundle.primary, identities


def _structured(exchange: McpCapturedExchangeV1) -> JsonValue:
    value = exchange.result.get("structuredContent")
    if value is None:
        value = exchange.derived_structured_content
    if value is None:
        raise McpIngestionError("GitHub MCP result omitted typed structured content")
    return value


def _work_item(value: object, *, repository_id: int, pull: bool) -> dict[str, object]:
    item: dict[str, object] = dict(_object(value, "work item"))
    number = _positive(item.get("number"), "work number")
    item["_fyralis_mcp_identity"] = f"{repository_id}:{number}"
    item["labels"] = [{"name": label} for label in _strings(item.get("labels", []), "labels")]
    item["user"] = _native_user(item.get("user"))
    if pull:
        item["pull_request"] = {}
    return item


def _issue_comment(value: object, owner: str, repository: str, parent: int) -> dict[str, object]:
    item: dict[str, object] = dict(_object(value, "issue comment"))
    _positive(item.get("id"), "comment ID")
    item["user"] = _native_user(item.get("user"))
    item["issue_url"] = f"https://api.github.com/repos/{owner}/{repository}/issues/{parent}"
    return item


def _review(value: object) -> dict[str, object]:
    item: dict[str, object] = dict(_object(value, "review"))
    _positive(item.get("id"), "review ID")
    item["user"] = _native_user(item.get("user"))
    return item


def _review_comments(
    value: object,
    *,
    owner: str,
    repository: str,
    parent_number: int,
    actor_ids_by_login: dict[str, int],
) -> list[dict[str, object]]:
    root = _object(value, "review threads")
    comments: list[dict[str, object]] = []
    for raw_thread in _array(root.get("review_threads"), "review threads"):
        thread = _object(raw_thread, "review thread")
        for raw_comment in _array(thread.get("comments"), "review comments"):
            comment = dict(_object(raw_comment, "review comment"))
            url = _text(comment.get("html_url"), "review comment URL")
            match = _REVIEW_COMMENT_ID.search(url)
            if match is None:
                raise McpIngestionError("GitHub MCP review comment has no stable permalink ID")
            login = _text(comment.get("author"), "review comment author")
            actor_id = actor_ids_by_login.get(login)
            if actor_id is None or actor_id < 1:
                raise McpIngestionError("GitHub MCP review comment author ID was not resolved")
            line = comment.get("line") or comment.get("original_line")
            if type(line) is not int or line < 1:
                raise McpIngestionError("GitHub MCP review comment has no usable line")
            comments.append(
                {
                    "id": int(match.group(1)),
                    "body": comment.get("body", ""),
                    "created_at": comment.get("created_at"),
                    "updated_at": comment.get("updated_at"),
                    "path": comment.get("path"),
                    "line": line,
                    "pull_request_url": (
                        f"https://api.github.com/repos/{owner}/{repository}/pulls/{parent_number}"
                    ),
                    "user": {"id": actor_id, "login": login, "type": "Unknown"},
                }
            )
    return comments


def _native_user(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    user = _object(value, "user")
    return {
        "id": _positive(user.get("id"), "actor ID"),
        "login": _text(user.get("login"), "actor login"),
        "type": "Unknown",
    }


def _require_pull_method(
    tool: str, arguments: dict[str, JsonValue], method: str, parent: int | None
) -> None:
    if tool != "pull_request_read" or arguments.get("method") != method:
        raise McpIngestionError("GitHub MCP pull read does not match its binding")
    if parent is None or _parent(arguments, tool) != parent:
        raise McpIngestionError("GitHub MCP pull read is not bound to its custody parent")


def _parent(arguments: dict[str, JsonValue], tool: str) -> int:
    key = "issue_number" if tool == "issue_read" else "pullNumber"
    return _positive(arguments.get(key), "parent number")


def _object(value: object, label: str) -> dict[str, JsonValue]:
    if type(value) is not dict:
        raise McpIngestionError(f"GitHub MCP {label} is not an object")
    return cast(dict[str, JsonValue], value)


def _array(value: object, label: str) -> list[JsonValue]:
    if type(value) is not list:
        raise McpIngestionError(f"GitHub MCP {label} is not an array")
    return cast(list[JsonValue], value)


def _strings(value: object, label: str) -> list[str]:
    values = _array(value, label)
    if any(type(item) is not str for item in values):
        raise McpIngestionError(f"GitHub MCP {label} contains a non-string")
    return cast(list[str], values)


def _positive(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise McpIngestionError(f"GitHub MCP {label} is not a positive integer")
    return value


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value:
        raise McpIngestionError(f"GitHub MCP {label} is blank or malformed")
    return value


def _resource_context(value: str) -> tuple[int, GitHubCollectionV1, int | None]:
    parts = value.split("/")
    if len(parts) != 4 or parts[0] != "repository":
        raise GitHubAcquisitionError("malformed GitHub MCP resource")
    try:
        repository_id = int(parts[1])
        collection = GitHubCollectionV1(parts[2])
        parent = None if parts[3] == "none" else int(parts[3])
    except ValueError as error:
        raise GitHubAcquisitionError("malformed GitHub MCP resource") from error
    if repository_id < 1 or (parent is not None and parent < 1):
        raise GitHubAcquisitionError("malformed GitHub MCP resource")
    return repository_id, collection, parent


def _page(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or value.startswith("0"):
        raise GitHubAcquisitionError("malformed GitHub MCP page cursor")
    return int(value)


def _run(
    coroutine: Coroutine[Any, Any, McpCapturedExchangeV1],
) -> McpCapturedExchangeV1:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    raise GitHubAcquisitionError("synchronous GitHub MCP worker cannot run inside an event loop")
