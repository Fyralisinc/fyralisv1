from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import tempfile
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, cast

import psycopg
from pydantic import Field, JsonValue, SecretStr, model_validator

from fyralis.app.github_code_custody import (
    GitHubCodeSnapshotCustodyV1,
    github_mcp_code_source_receipt_v1,
)
from fyralis.app.source_trial_github import GitHubTrialGrounderV1
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
)
from fyralis.connectors.github import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubGovernedAcquisitionWorker,
    GitHubInstallationAuthorityV1,
    GitHubMcpAcquisitionConfigV1,
    GitHubMcpCodeMaterializerV1,
    GitHubMcpIdentityAliasV1,
    GitHubMcpObservationV1,
    GitHubMcpResourceClientV1,
    GitHubMcpSelectedRepositoryV1,
    GitHubSecretReferenceV1,
    PostgresGitHubMcpCycleStore,
    PostgresGitHubMcpIdentityAliasStore,
    PostgresGitHubMcpObservationStore,
    github_acquisition_installation_v1,
    github_mcp_cycle_manifest_v1,
    github_mcp_governed_observation_v1,
    github_mcp_initial_work_resources_v1,
    github_mcp_observation_v1,
    normalize_github_resource_page_v1,
)
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCallPlanV1,
    StreamableHttpMcpClientV1,
    capture_mcp_exchange_v1,
    capture_mcp_tool_call_v1,
    deserialize_mcp_exchange_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    S3CodeObjectStore,
    S3CodeObjectStoreConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v3,
    raw_broker_message_bytes_v3,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    ProducerVersionsV1,
    TrustedGitHubAuthorityV1,
    TrustedGitHubRepositoryAccessV1,
    TrustedSourceAuthorityV1,
)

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
    expected_tool_profile_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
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
    page_size: int = Field(default=50, ge=1, le=100)
    max_pages: int = Field(default=100, ge=1, le=10_000)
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
        expected_tool_profile_digest=configuration.server.expected_tool_profile_digest,
        max_result_bytes=150_000_000,
    )


def _github_authority(configuration: LocalGitHubMcpConfigV1) -> GitHubInstallationAuthorityV1:
    return GitHubInstallationAuthorityV1(
        enabled=configuration.enabled,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        github_app_id=configuration.github_app_id,
        provider_installation_id=configuration.provider_installation_id,
        provider_account_id=configuration.provider_account_id,
        provider_account_type=GitHubAccountTypeV1(configuration.provider_account_type),
        allowed_repository_ids=tuple(
            item.repository_id for item in configuration.selected_repositories
        ),
        approved_closed_history_days=configuration.approved_closed_history_days,
        enabled_capabilities=(
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        credential_private_key_reference=GitHubSecretReferenceV1(
            secret_id=configuration.credential_references.private_key
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="disabled://github-mcp-polling-authoritative"
        ),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )


def _trusted_authority(configuration: LocalGitHubMcpConfigV1) -> TrustedGitHubAuthorityV1:
    tenant_id = TenantId(configuration.tenant_id)
    return TrustedGitHubAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=configuration.enabled,
            tenant_id=tenant_id,
            source_instance_id=SourceInstanceId(configuration.source_instance_id),
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            source_type="github",
        ),
        allowed_repository_ids=tuple(
            item.repository_id for item in configuration.selected_repositories
        ),
        accepted_repository_access=tuple(
            TrustedGitHubRepositoryAccessV1(
                repository_id=item.repository_id,
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset({f"github.repository:{item.repository_id}"}),
                ),
            )
            for item in configuration.selected_repositories
        ),
    )


def _descriptor(configuration: LocalGitHubMcpConfigV1) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        descriptor_version=1,
        source_type="github",
        semantic_role="GitHub work history acquired through stock MCP",
        authority_notes="selected-repository GitHub App installation authority",
        freshness_notes="governed MCP polling with complete cycle manifests",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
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
            {
                "catalog_digest": catalog.digest,
                "tool_profile_digest": catalog.profile_digest(
                    configuration.server.allowed_tools
                ),
                **catalog.model_dump(mode="json"),
            },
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
    if configuration.server.expected_tool_profile_digest is None:
        raise RuntimeError("run discover and pin expected_tool_profile_digest before observe")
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
            bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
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


def _registered_resources(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]],
    configuration: LocalGitHubMcpConfigV1,
) -> tuple[AcquisitionResourceV1, ...]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT resource_id, lane, range_start, range_end, enabled
            FROM connector_runtime.ingestion_resources
            WHERE tenant_id=%s AND source_instance_id=%s
              AND connector_installation_id=%s AND installation_generation=%s
            ORDER BY resource_id, lane
            """,
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
            ),
        ).fetchall()
    return tuple(
        AcquisitionResourceV1(
            tenant_id=TenantId(configuration.tenant_id),
            source_instance_id=SourceInstanceId(configuration.source_instance_id),
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            resource_id=str(row[0]),
            lane=AcquisitionLaneV1(str(row[1])),
            range_start=cast(datetime | None, row[2]),
            range_end=cast(datetime | None, row[3]),
            enabled=bool(row[4]),
        )
        for row in rows
    )


def _incomplete_resource_count(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]],
    configuration: LocalGitHubMcpConfigV1,
) -> int:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT count(*)
            FROM connector_runtime.ingestion_resources
            WHERE tenant_id=%s AND source_instance_id=%s
              AND connector_installation_id=%s AND installation_generation=%s
              AND enabled AND NOT cycle_complete
            """,
            (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
            ),
        ).fetchone()
    assert row is not None
    value = row[0]
    if type(value) is not int:
        raise RuntimeError("GitHub MCP resource count is malformed")
    return value


def _terminal_results(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    resources: tuple[AcquisitionResourceV1, ...],
) -> tuple[AcquisitionCaptureResultV1, ...]:
    results = []
    for resource in resources:
        attempts = state.completed_cycle_attempts(installation, resource)
        terminal = attempts[-1]
        if not isinstance(terminal.receipt, RawCustodyReceiptV3):
            raise RuntimeError("GitHub MCP terminal capture has no raw custody V3 receipt")
        results.append(
            AcquisitionCaptureResultV1(
                attempt=terminal,
                receipt=terminal.receipt,
                cursor=state.cursor(installation, resource),
            )
        )
    return tuple(results)


def _normalize_result(
    result: AcquisitionCaptureResultV1,
    raw: bytes,
    *,
    configuration: LocalGitHubMcpConfigV1,
    trusted: TrustedGitHubAuthorityV1,
    aliases: tuple[GitHubMcpIdentityAliasV1, ...],
    coordinator: IngestionCoordinator,
    delivery_offset: int,
) -> int:
    receipt = result.receipt
    if not isinstance(receipt, RawCustodyReceiptV3):
        raise RuntimeError("GitHub MCP normalization requires raw custody V3")
    broker_message = raw_broker_message_bytes_v3(receipt)
    message = deserialize_raw_capture_message_v3(broker_message)
    outputs = normalize_github_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name=receipt.stream_name,
            partition=receipt.broker_receipt.partition,
            offset=receipt.broker_receipt.offset,
            message=broker_message,
        ),
        authority=trusted,
        producer_versions=ProducerVersionsV1(
            connector_version="github-mcp-v1",
            parser_version="github-mcp-v2.0.2",
            normalizer_version="github-work-v2",
        ),
        normalized_at=datetime.now(UTC),
        mcp_repositories={
            item.repository_id: (item.owner, item.name)
            for item in configuration.selected_repositories
        },
        mcp_identity_aliases=aliases,
    )
    for index, output in enumerate(outputs):
        outcome = coordinator.coordinate_github_v1(
            NormalizedDeliveryV1(
                cluster_id=(
                    f"github-mcp-{configuration.connector_installation_id}-"
                    f"{configuration.installation_generation}"
                ),
                stream_name=output.stream_name,
                partition=0,
                offset=delivery_offset + index,
                envelope_bytes=output.payload,
            ),
            authority=trusted,
            active_descriptor=_descriptor(configuration),
        )
        if not isinstance(outcome, EvidenceStoredPendingGroundingV1):
            raise RuntimeError("GitHub MCP normalized output did not reach Evidence")
    return len(outputs)


async def _ingest_work(configuration: LocalGitHubMcpConfigV1) -> None:
    if not configuration.enabled:
        raise RuntimeError("set enabled=true only in the external live qualification config")
    if configuration.server.expected_tool_profile_digest is None:
        raise RuntimeError("run discover and pin expected_tool_profile_digest before ingestion")
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if not database_url:
        raise RuntimeError("set FYRALIS_DATABASE_URL")
    connect = _connect_factory(database_url)
    github = _github_authority(configuration)
    mcp = _authority(configuration)
    trusted = _trusted_authority(configuration)
    acquisition = GitHubMcpAcquisitionConfigV1(
        github_authority=github,
        mcp_authority=mcp,
        selected_repositories=configuration.selected_repositories,
        page_size=configuration.page_size,
        max_pages=configuration.max_pages,
    )

    installation = github_acquisition_installation_v1(
        github,
        authority_digest=hashlib.sha256(
            json.dumps(
                {
                    "github": github.model_dump(mode="json"),
                    "mcp": mcp.model_dump(mode="json"),
                    "repositories": [
                        item.model_dump(mode="json") for item in configuration.selected_repositories
                    ],
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
        credential_reference="secret://runtime/github-mcp-installation-token",
    )
    state = PostgresAcquisitionState(connect)
    started_at = datetime.now(UTC)
    state.register_installation(installation, now=started_at)
    if not _registered_resources(connect, configuration):
        initial = github_mcp_initial_work_resources_v1(
            installation, configuration=acquisition, as_of=started_at
        )
        # Initial coverage is the disjoint open and bounded-closed sets. The unfiltered
        # collections are incremental refresh resources and would duplicate the initial inventory.
        initial = tuple(
            item
            for item in initial
            if "/mcp_issues/" not in item.resource_id
            and "/mcp_pull_requests/" not in item.resource_id
        )
        for resource in initial:
            state.register_resource(resource, now=started_at)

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
            bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
            client_id="fyralis-local-github-mcp-work",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        )
    )
    observations = PostgresGitHubMcpObservationStore(connect, clock=lambda: datetime.now(UTC))
    cycles = PostgresGitHubMcpCycleStore(connect, clock=lambda: datetime.now(UTC))
    aliases = PostgresGitHubMcpIdentityAliasStore(connect).load(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
    )
    ledger = EvidenceLedger(connect)
    ledger.register_source(_descriptor(configuration))
    coordinator = IngestionCoordinator(
        connect,
        ledger,
        clock=lambda: datetime.now(UTC),
        accepted_normalizer_version="github-work-v2",
        source_grounding_policy_version="github-repository-v1",
    )
    client = GitHubMcpResourceClientV1(
        acquisition,
        StreamableHttpMcpClientV1(mcp, McpRuntimeCredentialV1(bearer_token=_token())),
        current_github_authority=lambda: github,
        current_mcp_authority=lambda: mcp,
    )
    worker = GitHubGovernedAcquisitionWorker(
        state=state,
        installation=installation,
        client=client,
        objects=objects,
        broker=broker,
        owner_id="github-mcp-live-worker",
    )
    captures = 0
    normalized = 0
    delivery_offset = 0
    terminal_observations: list[GitHubMcpObservationV1] = []
    now = started_at
    try:
        while _incomplete_resource_count(connect, configuration):
            result = await asyncio.to_thread(worker.process_one, now=now)
            now += timedelta(microseconds=2)
            if result is None:
                now += timedelta(seconds=1)
                if captures > configuration.max_pages * 20_000:
                    raise RuntimeError("GitHub MCP acquisition made no bounded progress")
                continue
            captures += 1
            if captures > configuration.max_pages * 20_000:
                raise RuntimeError("GitHub MCP acquisition exceeded its global capture bound")
            receipt = result.receipt
            if not isinstance(receipt, RawCustodyReceiptV3):
                raise RuntimeError("GitHub MCP worker returned non-V3 custody")
            raw = objects.read_verified(
                receipt.object_receipt.object_key,
                expected_digest=receipt.page_digest,
            )
            observation = github_mcp_governed_observation_v1(mcp, result=result, raw_exchange=raw)
            observations.record(observation)
            try:
                count = _normalize_result(
                    result,
                    raw,
                    configuration=configuration,
                    trusted=trusted,
                    aliases=aliases,
                    coordinator=coordinator,
                    delivery_offset=delivery_offset,
                )
            except Exception as error:
                observations.set_status(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    capture_id=observation.capture_id,
                    status="rejected",
                    detail=str(error)[:1024],
                )
                raise
            observations.set_status(
                tenant_id=configuration.tenant_id,
                source_instance_id=configuration.source_instance_id,
                capture_id=observation.capture_id,
                status="normalized",
            )
            terminal_observations.append(
                observation.model_copy(update={"normalization_status": "normalized"})
            )
            normalized += count
            delivery_offset += max(1, count)

        resources = _registered_resources(connect, configuration)
        terminal = _terminal_results(state, installation, resources)
        manifest = github_mcp_cycle_manifest_v1(
            mcp,
            cycle_kind="initial",
            capture_started_at=started_at,
            completed_at=datetime.now(UTC),
            expected_resources=resources,
            capture_results=terminal,
            terminal_observations=tuple(terminal_observations),
        )
        cycle_id = cycles.record_complete(manifest)
        ready_routes = GitHubTrialGrounderV1(connect).run(trusted)
    finally:
        broker.close()
        objects.close()
    print(
        json.dumps(
            {
                "capture_count": captures,
                "cycle_id": cycle_id,
                "evidence_outputs": normalized,
                "ready_routes": ready_routes,
                "resource_count": len(resources),
            },
            indent=2,
            sort_keys=True,
        )
    )


async def _ingest_code(configuration: LocalGitHubMcpConfigV1) -> None:
    if not configuration.enabled:
        raise RuntimeError("set enabled=true only in the external live qualification config")
    if configuration.server.expected_tool_profile_digest is None:
        raise RuntimeError(
            "run discover and pin expected_tool_profile_digest before code ingestion"
        )
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if not database_url:
        raise RuntimeError("set FYRALIS_DATABASE_URL")
    connect = _connect_factory(database_url)
    mcp = _authority(configuration)
    code_authority = CodeIndexAuthorityV1(
        active=True,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        allowed_repository_ids=tuple(
            item.repository_id for item in configuration.selected_repositories
        ),
    )
    client = StreamableHttpMcpClientV1(
        mcp, McpRuntimeCredentialV1(bearer_token=_token()), timeout_seconds=120
    )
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
            bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
            client_id="fyralis-local-github-mcp-code",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        )
    )
    code_objects = S3CodeObjectStore(
        S3CodeObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_CODE_BUCKET", "fyralis-v1-code"),
            endpoint_url=os.environ.get("FYRALIS_S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="code-rebuildable",
            max_object_bytes=2_000_000_000,
        )
    )
    observations = PostgresGitHubMcpObservationStore(connect, clock=lambda: datetime.now(UTC))
    results: list[dict[str, object]] = []
    try:
        with connect() as connection:
            cached_rows = connection.execute(
                """
                SELECT resource_id, raw_object_key, exchange_digest
                FROM connector_runtime.github_mcp_observations
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND installation_generation=%s AND resource_kind='github_code'
                  AND normalization_status IN ('custodied', 'normalized')
                ORDER BY observed_at, capture_id
                """,
                (
                    configuration.tenant_id,
                    configuration.source_instance_id,
                    configuration.installation_generation,
                ),
            ).fetchall()
        cached: dict[tuple[str, str, str], McpCapturedExchangeV1] = {}

        def cache_key(
            resource_id: str, tool: str, arguments: dict[str, JsonValue]
        ) -> tuple[str, str, str]:
            return (
                resource_id,
                tool,
                json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            )

        for resource_id, object_key, exchange_digest in cached_rows:
            raw = objects.read_verified(str(object_key), expected_digest=str(exchange_digest))
            exchange = deserialize_mcp_exchange_v1(raw)
            cached[
                cache_key(str(resource_id), exchange.tool_definition.name, exchange.arguments)
            ] = exchange

        new_custodies = 0
        custody_lock = threading.Lock()

        def cached_exchange(
            resource_id: str, tool: str, arguments: dict[str, JsonValue]
        ) -> McpCapturedExchangeV1 | None:
            with custody_lock:
                return cached.get(cache_key(resource_id, tool, arguments))

        def custody_exchange(exchange: McpCapturedExchangeV1) -> None:
            nonlocal new_custodies
            with custody_lock:
                plan = McpToolCallPlanV1(
                    capture_id=mcp_capture_id_v1(
                        mcp,
                        resource_kind=exchange.resource_kind,
                        resource_id=exchange.resource_id,
                        tool_name=exchange.tool_definition.name,
                        arguments=exchange.arguments,
                        observed_at=exchange.observed_at,
                    ),
                    resource_kind=exchange.resource_kind,
                    resource_id=exchange.resource_id,
                    raw_stream_name="fyralis.v1.raw.github",
                    tool_name=exchange.tool_definition.name,
                    arguments=exchange.arguments,
                    observed_at=exchange.observed_at,
                )
                receipt = capture_mcp_exchange_v1(
                    mcp, plan, exchange, objects=objects, broker=broker
                )
                repository_id = int(exchange.resource_id.split("/", maxsplit=2)[1])
                observation = github_mcp_observation_v1(
                    mcp, provider_repository_id=repository_id, receipt=receipt
                )
                observations.record(observation)
                cached[
                    cache_key(
                        exchange.resource_id,
                        exchange.tool_definition.name,
                        exchange.arguments,
                    )
                ] = exchange
                new_custodies += 1

        def progress(count: int, resource_id: str) -> None:
            if count == 1 or count % 100 == 0:
                print(
                    json.dumps({"code_calls_complete": count, "resource_id": resource_id}),
                    file=sys.stderr,
                    flush=True,
                )

        materializer = GitHubMcpCodeMaterializerV1(
            mcp,
            client,
            current_authority=lambda: mcp,
            cached_exchange=cached_exchange,
            exchange_sink=custody_exchange,
            progress=progress,
            maximum_attempts=8,
            maximum_parallel_file_reads=2,
        )
        for repository in configuration.selected_repositories:
            with connect() as connection:
                current_head_exists = (
                    connection.execute(
                        """
                        SELECT 1 FROM retrieval.code_repository_heads
                        WHERE tenant_id=%s AND source_instance_id=%s
                          AND provider_repository_id=%s AND visible
                        """,
                        (
                            configuration.tenant_id,
                            configuration.source_instance_id,
                            repository.repository_id,
                        ),
                    ).fetchone()
                    is not None
                )
            with tempfile.TemporaryDirectory(prefix="fyralis-github-mcp-code-") as directory:
                workspace = Path(directory) / "workspace"
                materialization = await asyncio.to_thread(
                    materializer.materialize,
                    repository,
                    ref=repository.default_branch,
                    destination=workspace,
                    refresh_ref=current_head_exists,
                )
                source = materialization.receipt
                normalized_capture_ids = sorted(
                    {
                        mcp_capture_id_v1(
                            mcp,
                            resource_kind=exchange.resource_kind,
                            resource_id=exchange.resource_id,
                            tool_name=exchange.tool_definition.name,
                            arguments=exchange.arguments,
                            observed_at=exchange.observed_at,
                        )
                        for exchange in materialization.exchanges
                    }
                )
                with connect() as connection, connection.transaction():
                    updated = connection.execute(
                        """
                        UPDATE connector_runtime.github_mcp_observations
                        SET normalization_status='normalized', normalization_detail=NULL,
                            updated_at=%s
                        WHERE tenant_id=%s AND source_instance_id=%s
                          AND capture_id::text=ANY(%s::text[])
                        """,
                        (
                            datetime.now(UTC),
                            configuration.tenant_id,
                            configuration.source_instance_id,
                            normalized_capture_ids,
                        ),
                    ).rowcount
                if updated != len(normalized_capture_ids):
                    raise RuntimeError("GitHub MCP code observations are incomplete")
                identity = CodeIndexGenerationIdentityV1(
                    tenant_id=TenantId(configuration.tenant_id),
                    source_instance_id=SourceInstanceId(configuration.source_instance_id),
                    installation_generation=configuration.installation_generation,
                    provider_repository_id=repository.repository_id,
                    repository_commit_sha=source.repository_commit_sha,
                    branch_role="default",
                    file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
                    tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
                    tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
                    chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
                    scip_indexer_matrix_digest=None,
                    dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
                    embedding_model_digest=None,
                    embedding_dimensions=None,
                    graph_schema_version=1,
                )
                snapshot = GitHubCodeSnapshotCustodyV1(
                    code_objects, authority_reader=lambda: code_authority
                ).capture(
                    workspace,
                    identity=identity,
                    source_receipt=github_mcp_code_source_receipt_v1(source),
                )
                build = CodeIndexServiceV1(connect).build(
                    workspace,
                    identity=identity,
                    authority=code_authority,
                    promote_default=True,
                )
                results.append(
                    {
                        "repository_id": repository.repository_id,
                        "commit_sha": source.repository_commit_sha,
                        "root_tree_sha": source.root_tree_sha,
                        "selected_files": source.selected_file_count,
                        "excluded_files": len(source.excluded_files),
                        "source_exchanges": len(materialization.exchanges),
                        "new_custodies": new_custodies,
                        "snapshot_key": snapshot.custody_key,
                        "generation_id": build.generation_id,
                        "graph_digest": build.graph_digest,
                        "chunks": build.chunk_count,
                        "symbols": build.symbol_count,
                        "edges": build.edge_count,
                    }
                )
    finally:
        code_objects.close()
        broker.close()
        objects.close()
    print(json.dumps({"repositories": results}, indent=2, sort_keys=True))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Qualify GitHub ingestion through stock MCP")
    parser.add_argument("command", choices=("discover", "observe", "ingest-work", "ingest-code"))
    parser.add_argument("--config", required=True, type=Path)
    return parser


def main() -> None:
    arguments = _parser().parse_args()
    configuration = _load(arguments.config)
    action = {
        "discover": _discover,
        "observe": _observe,
        "ingest-work": _ingest_work,
        "ingest-code": _ingest_code,
    }[arguments.command]
    try:
        asyncio.run(action(configuration))
    except Exception as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
