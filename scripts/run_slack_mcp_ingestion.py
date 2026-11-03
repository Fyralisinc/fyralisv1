from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import psycopg
from pydantic import Field, SecretStr, model_validator

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.mcp import (
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    StreamableHttpMcpClientV1,
    capture_mcp_tool_call_v1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v2,
    raw_broker_message_bytes_v2,
)
from fyralis.connectors.slack import (
    PostgresSlackMcpObservationStore,
    PostgresSlackThreadProjectionStore,
    SlackAcquisitionError,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SlackInstallationAuthorityV1,
    SlackMcpShapeError,
    SlackMcpToolBindingsV1,
    SlackTrustedChannelV1,
    normalize_slack_resource_page_v1,
    slack_mcp_channel_plan_v1,
    slack_mcp_native_page_v1,
    slack_mcp_observation_v1,
    slack_mcp_thread_plan_v1,
    slack_thread_projection_v1,
    slack_thread_roots_v1,
)
from fyralis.evidence import (
    EvidenceLedger,
    RevisionCapability,
    RouteReadinessPolicy,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    ProducerVersionsV1,
    RejectedNormalizedEnvelopeV1,
    TrustedSlackAuthorityV1,
    TrustedSlackChannelAccessV1,
    TrustedSourceAuthorityV1,
    adapt_slack_snapshot_v1,
    deserialize_normalized_envelope,
)

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]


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


class LocalSlackMcpConfigV1(Contract):
    tenant_id: NonBlank
    source_instance_id: NonBlank
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    workspace_id: NonBlank
    authorized_user_id: str | None = None
    server_url: NonBlank = "https://mcp.slack.com/mcp"
    token_environment_variable: NonBlank = "FYRALIS_SLACK_MCP_ACCESS_TOKEN"
    expected_tool_catalog_digest: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$"
    )
    minimum_call_interval_seconds: float = Field(default=1.25, ge=1.2, le=60)
    discover_public_and_private_channels: bool = False
    private_channel_compartment_prefix: NonBlank = "slack-private-channel:"
    channels: tuple[LocalSlackChannelV1, ...] = ()
    tools: SlackMcpToolBindingsV1

    @model_validator(mode="after")
    def authority_is_coherent(self) -> LocalSlackMcpConfigV1:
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


class _Pacer:
    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._next_at: float | None = None

    def wait(self) -> None:
        now = time.monotonic()
        if self._next_at is not None and now < self._next_at:
            time.sleep(self._next_at - now)
        self._next_at = time.monotonic() + self._interval


def _load(path: Path) -> LocalSlackMcpConfigV1:
    return LocalSlackMcpConfigV1.model_validate_json(path.read_bytes(), strict=True)


def _token(configuration: LocalSlackMcpConfigV1) -> SecretStr:
    token = os.environ.get(configuration.token_environment_variable)
    if not token:
        raise RuntimeError(
            f"set {configuration.token_environment_variable} to the Slack OAuth user token"
        )
    return SecretStr(token)


def _channels_from_discovery(
    configuration: LocalSlackMcpConfigV1,
    result: SlackDiscoveryResultV1,
) -> tuple[LocalSlackChannelV1, ...]:
    if result.workspace_id != configuration.workspace_id:
        raise SlackAcquisitionError("Slack discovered workspace does not match configuration")
    if result.authorizing_user_id != configuration.authorized_user_id:
        raise SlackAcquisitionError("Slack discovered user does not match configuration")
    channels: list[LocalSlackChannelV1] = []
    for conversation in result.conversations:
        if conversation.kind == "public_channel":
            channel_kind: Literal["public_channel", "private_channel"] = "public_channel"
        elif conversation.kind == "private_channel":
            channel_kind = "private_channel"
        else:
            raise SlackAcquisitionError("Slack discovery returned a prohibited DM resource")
        if channel_kind == "private_channel" and not conversation.is_member:
            raise SlackAcquisitionError("Slack returned an inaccessible private channel")
        compartments = (
            frozenset(
                {
                    f"{configuration.private_channel_compartment_prefix}"
                    f"{conversation.conversation_id}"
                }
            )
            if channel_kind == "private_channel"
            else frozenset()
        )
        channels.append(
            LocalSlackChannelV1(
                channel_id=conversation.conversation_id,
                display_name=conversation.display_name,
                conversation_kind=channel_kind,
                required_compartments=compartments,
            )
        )
    if not channels:
        raise SlackAcquisitionError("Slack discovery returned no public or private channels")
    return tuple(sorted(channels, key=lambda item: item.channel_id))


def _resolve_channels(configuration: LocalSlackMcpConfigV1) -> LocalSlackMcpConfigV1:
    if not configuration.discover_public_and_private_channels:
        return configuration
    result = SlackDiscoveryClientV1(
        SlackDiscoveryConfigV1(
            base_url="https://slack.com",
            include_private_channels=True,
            include_direct_messages=False,
            http_limits=SourceHttpLimitsV1(),
        ),
        SourceRuntimeCredentialV1(secret=_token(configuration)),
    ).discover()
    return configuration.model_copy(
        update={
            "discover_public_and_private_channels": False,
            "channels": _channels_from_discovery(configuration, result),
        }
    )


def _mcp_authority(configuration: LocalSlackMcpConfigV1) -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="slack",
        server_url=configuration.server_url,
        credential_reference=(
            f"secret://environment/{configuration.token_environment_variable}"
        ),
        allowed_tool_names=(
            configuration.tools.read_channel_tool,
            configuration.tools.read_thread_tool,
        ),
        expected_tool_catalog_digest=configuration.expected_tool_catalog_digest,
    )


def _slack_authority(configuration: LocalSlackMcpConfigV1) -> SlackInstallationAuthorityV1:
    channels = tuple(
        SlackTrustedChannelV1(
            channel_id=item.channel_id,
            display_name=item.display_name,
            conversation_kind=item.conversation_kind,
            access=AccessLabel(
                tenant_id=TenantId(configuration.tenant_id),
                required_compartments=item.required_compartments,
            ),
        )
        for item in configuration.channels
    )
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        workspace_id=configuration.workspace_id,
        authorized_user_id=configuration.authorized_user_id,
        approved_history_start=datetime(1970, 1, 1, 0, 0, 1, tzinfo=UTC),
        public_channels=tuple(
            item for item in channels if item.conversation_kind == "public_channel"
        ),
        restricted_conversations=tuple(
            item for item in channels if item.conversation_kind != "public_channel"
        ),
    )


def _trusted_authority(configuration: LocalSlackMcpConfigV1) -> TrustedSlackAuthorityV1:
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        source_type="slack",
    )
    return TrustedSlackAuthorityV1(
        installation=installation,
        workspace_id=configuration.workspace_id,
        allowed_channel_ids=tuple(item.channel_id for item in configuration.channels),
        accepted_channel_access=tuple(
            TrustedSlackChannelAccessV1(
                channel_id=item.channel_id,
                conversation_kind=item.conversation_kind,
                access=AccessLabel(
                    tenant_id=TenantId(configuration.tenant_id),
                    required_compartments=item.required_compartments,
                ),
            )
            for item in configuration.channels
        ),
    )


def _descriptor(configuration: LocalSlackMcpConfigV1) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=TenantId(configuration.tenant_id),
        source_instance_id=SourceInstanceId(configuration.source_instance_id),
        descriptor_version=1,
        source_type="slack",
        semantic_role="attributed Slack conversation message acquired through MCP",
        authority_notes="authoritative only for explicitly selected conversations and OAuth user",
        freshness_notes="one-shot MCP snapshot; polling time is recorded per observation",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def _credential(configuration: LocalSlackMcpConfigV1) -> McpRuntimeCredentialV1:
    return McpRuntimeCredentialV1(bearer_token=_token(configuration))


def _connect_factory(database_url: str) -> Callable[[], psycopg.Connection[tuple[object, ...]]]:
    return lambda: psycopg.connect(database_url)


async def _discover(configuration: LocalSlackMcpConfigV1) -> None:
    client = StreamableHttpMcpClientV1(
        _mcp_authority(configuration), _credential(configuration)
    )
    catalog = await client.discover()
    print(
        json.dumps(
            {"catalog_digest": catalog.digest, **catalog.model_dump(mode="json")},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


async def _inventory(configuration: LocalSlackMcpConfigV1) -> None:
    resolved = _resolve_channels(configuration)
    print(
        json.dumps(
            {
                "workspace_id": resolved.workspace_id,
                "authorized_user_id": resolved.authorized_user_id,
                "channel_count": len(resolved.channels),
                "channels": [item.model_dump(mode="json") for item in resolved.channels],
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


async def _ingest(configuration: LocalSlackMcpConfigV1) -> None:
    if configuration.expected_tool_catalog_digest is None:
        raise RuntimeError("run discover and pin expected_tool_catalog_digest before ingestion")
    database_url = os.environ.get("FYRALIS_DATABASE_URL")
    if not database_url:
        raise RuntimeError("set FYRALIS_DATABASE_URL")
    configuration = _resolve_channels(configuration)
    connect = _connect_factory(database_url)
    mcp_authority = _mcp_authority(configuration)
    slack_authority = _slack_authority(configuration)
    trusted_authority = _trusted_authority(configuration)
    descriptor = _descriptor(configuration)
    ledger = EvidenceLedger(connect)
    ledger.register_source(descriptor)
    observations = PostgresSlackMcpObservationStore(connect, clock=lambda: datetime.now(UTC))
    threads = PostgresSlackThreadProjectionStore(connect)
    client = StreamableHttpMcpClientV1(mcp_authority, _credential(configuration))
    pacer = _Pacer(configuration.minimum_call_interval_seconds)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
            endpoint_url=os.environ.get("FYRALIS_S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="local-slack-mcp",
        )
    )
    broker = KafkaConfirmedPublisher(
        KafkaRuntimeConfig(
            bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
            client_id="fyralis-local-slack-mcp",
            security_protocol="PLAINTEXT",
            allow_insecure_plaintext=True,
        )
    )
    versions = ProducerVersionsV1(
        connector_version="slack-mcp-v1",
        parser_version="slack-mcp-structured-v1",
        normalizer_version="slack-resource-v1",
    )
    normalized_count = 0
    thread_count = 0
    try:
        for channel in configuration.channels:
            observed_at = datetime.now(UTC)
            channel_plan = slack_mcp_channel_plan_v1(
                mcp_authority,
                configuration.tools,
                channel_id=channel.channel_id,
                observed_at=observed_at,
            )
            pacer.wait()
            channel_receipt = await capture_mcp_tool_call_v1(
                mcp_authority,
                channel_plan,
                client,
                objects=objects,
                broker=broker,
            )
            observations.record(
                slack_mcp_observation_v1(
                    mcp_authority,
                    workspace_id=configuration.workspace_id,
                    receipt=channel_receipt,
                )
            )
            channel_raw = objects.read_verified(
                channel_receipt.custody.object_receipt.object_key,
                expected_digest=channel_receipt.exchange_digest,
            )
            try:
                channel_native = slack_mcp_native_page_v1(
                    deserialize_mcp_exchange_v1(channel_raw),
                    expected_channel_id=channel.channel_id,
                    expected_thread_timestamp=None,
                )
                roots = slack_thread_roots_v1(channel_native)
                normalized_count += _normalize_and_append(
                    channel_receipt,
                    channel_raw,
                    slack_authority=slack_authority,
                    trusted_authority=trusted_authority,
                    descriptor=descriptor,
                    versions=versions,
                    ledger=ledger,
                )
                observations.set_status(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    capture_id=channel_receipt.capture_id,
                    status="normalized",
                )
            except SlackMcpShapeError as error:
                observations.set_status(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    capture_id=channel_receipt.capture_id,
                    status="unsupported_shape",
                    detail=str(error),
                )
                continue
            except Exception as error:
                observations.set_status(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    capture_id=channel_receipt.capture_id,
                    status="rejected",
                    detail=str(error)[:1024],
                )
                raise

            for root in roots:
                thread_observed_at = datetime.now(UTC)
                thread_plan = slack_mcp_thread_plan_v1(
                    mcp_authority,
                    configuration.tools,
                    channel_id=channel.channel_id,
                    root_timestamp=root,
                    observed_at=thread_observed_at,
                )
                pacer.wait()
                thread_receipt = await capture_mcp_tool_call_v1(
                    mcp_authority,
                    thread_plan,
                    client,
                    objects=objects,
                    broker=broker,
                )
                observations.record(
                    slack_mcp_observation_v1(
                        mcp_authority,
                        workspace_id=configuration.workspace_id,
                        receipt=thread_receipt,
                    )
                )
                thread_raw = objects.read_verified(
                    thread_receipt.custody.object_receipt.object_key,
                    expected_digest=thread_receipt.exchange_digest,
                )
                try:
                    native = slack_mcp_native_page_v1(
                        deserialize_mcp_exchange_v1(thread_raw),
                        expected_channel_id=channel.channel_id,
                        expected_thread_timestamp=root,
                    )
                    normalized_count += _normalize_and_append(
                        thread_receipt,
                        thread_raw,
                        slack_authority=slack_authority,
                        trusted_authority=trusted_authority,
                        descriptor=descriptor,
                        versions=versions,
                        ledger=ledger,
                    )
                    timestamps = tuple(item["ts"] for item in json.loads(native)["messages"])
                    threads.project_complete(
                        slack_thread_projection_v1(
                            tenant_id=configuration.tenant_id,
                            source_instance_id=configuration.source_instance_id,
                            workspace_id=configuration.workspace_id,
                            channel_id=channel.channel_id,
                            root_timestamp=root,
                            message_timestamps=timestamps,
                            complete_observed_at=thread_observed_at,
                            capture_digest=thread_receipt.exchange_digest,
                        )
                    )
                    observations.set_status(
                        tenant_id=configuration.tenant_id,
                        source_instance_id=configuration.source_instance_id,
                        capture_id=thread_receipt.capture_id,
                        status="normalized",
                    )
                    thread_count += 1
                except SlackMcpShapeError as error:
                    observations.set_status(
                        tenant_id=configuration.tenant_id,
                        source_instance_id=configuration.source_instance_id,
                        capture_id=thread_receipt.capture_id,
                        status="unsupported_shape",
                        detail=str(error),
                    )
                except Exception as error:
                    observations.set_status(
                        tenant_id=configuration.tenant_id,
                        source_instance_id=configuration.source_instance_id,
                        capture_id=thread_receipt.capture_id,
                        status="rejected",
                        detail=str(error)[:1024],
                    )
                    raise
    finally:
        broker.close()
        objects.close()
    print(json.dumps({"normalized_messages": normalized_count, "projected_threads": thread_count}))


def _normalize_and_append(
    receipt: McpIngestionReceiptV1,
    raw: bytes,
    *,
    slack_authority: SlackInstallationAuthorityV1,
    trusted_authority: TrustedSlackAuthorityV1,
    descriptor: SourceDescriptor,
    versions: ProducerVersionsV1,
    ledger: EvidenceLedger,
) -> int:
    custody = receipt.custody
    message = deserialize_raw_capture_message_v2(raw_broker_message_bytes_v2(custody))
    outputs = normalize_slack_resource_page_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name=custody.stream_name,
            partition=custody.broker_receipt.partition,
            offset=custody.broker_receipt.offset,
            message=raw_broker_message_bytes_v2(custody),
        ),
        authority=slack_authority,
        producer_versions=versions,
        normalized_at=receipt.observed_at,
    )
    count = 0
    for output in outputs:
        adapted = adapt_slack_snapshot_v1(
            deserialize_normalized_envelope(output.payload),
            authority=trusted_authority,
            active_descriptor=descriptor,
        )
        if isinstance(adapted, RejectedNormalizedEnvelopeV1):
            raise RuntimeError(f"Slack adapter rejected MCP message: {adapted.reason.value}")
        ledger.append(
            adapted.candidate,
            adapted.command_id,
            route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1,
        )
        count += 1
    return count


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Discover or ingest Slack through Slack MCP")
    parser.add_argument("command", choices=("discover", "inventory", "ingest"))
    parser.add_argument("--config", type=Path, required=True)
    return parser


def main() -> None:
    arguments = _parser().parse_args()
    configuration = _load(arguments.config)
    actions = {"discover": _discover, "inventory": _inventory, "ingest": _ingest}
    try:
        asyncio.run(actions[arguments.command](configuration))
    except Exception as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
