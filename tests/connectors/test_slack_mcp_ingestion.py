from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import RawCaptureMessageV3, RawDeliveryV1
from fyralis.connectors.slack import (
    PostgresSlackMcpObservationStore,
    PostgresSlackThreadProjectionStore,
    SlackAcquisitionError,
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
    SlackInstallationAuthorityV1,
    SlackMcpCycleCoverageV1,
    SlackMcpCycleResourceV1,
    SlackMcpObservationV1,
    SlackMcpShapeError,
    SlackTrustedChannelV1,
    normalize_slack_resource_page_v1,
    slack_mcp_cycle_coverage_v1,
    slack_mcp_native_page_v1,
    slack_thread_projection_v1,
    slack_thread_roots_v1,
)
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import ProducerVersionsV1, deserialize_normalized_envelope
from scripts.run_slack_mcp_ingestion import LocalSlackMcpConfigV1, _channels_from_discovery

NOW = datetime(2026, 11, 3, 10, tzinfo=UTC)
ROOT = "1790870400.000000"
REPLY = "1790870401.000000"
NORMAL = "1790870402.000000"


def _exchange(*, messages: list[dict[str, object]] | None) -> McpCapturedExchangeV1:
    structured = None if messages is None else {"messages": messages}
    return McpCapturedExchangeV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        source_type="slack",
        server_url="https://mcp.slack.com/mcp",
        protocol_version="2025-11-25",
        server_name="slack",
        server_version="1",
        tool_catalog_digest="a" * 64,
        tool_profile_digest="b" * 64,
        tool_definition=McpToolDefinitionV1(
            name="read_thread",
            input_schema={"type": "object"},
        ),
        resource_kind="slack_mcp_thread_replies",
        resource_id=f"channel/C-ALLOWED/mcp/thread/{ROOT}",
        arguments={"channel_id": "C-ALLOWED", "thread_ts": ROOT},
        result={
            "content": [{"type": "text", "text": "hydrated Slack result"}],
            "structuredContent": structured,
            "isError": False,
        },
        observed_at=NOW,
    )


def _rendered_exchange(text: str, *, thread: bool = False) -> McpCapturedExchangeV1:
    resource_id = (
        f"channel/C-ALLOWED/mcp/thread/{ROOT}"
        if thread
        else "channel/C-ALLOWED/mcp/history"
    )
    return McpCapturedExchangeV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        source_type="slack",
        server_url="https://mcp.slack.com/mcp",
        protocol_version="2025-06-18",
        server_name="Slack MCP",
        server_version="1.0.0",
        tool_catalog_digest="c38c1ffffb43e34cf10fa012a264a7eadaa8452bf91229ad5050268187f50a53",
        tool_profile_digest="b" * 64,
        tool_definition=McpToolDefinitionV1(
            name="slack_read_thread" if thread else "slack_read_channel",
            input_schema={"type": "object"},
        ),
        resource_kind="slack_mcp_thread_replies" if thread else "slack_mcp_channel_history",
        resource_id=resource_id,
        arguments={"channel_id": "C-ALLOWED"},
        result={
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "messages": text,
                            "pagination_info": (
                                "There are no more messages in this thread.\n"
                                if thread
                                else "There are no more messages available.\n"
                            ),
                        }
                    ),
                }
            ],
            "isError": False,
        },
        observed_at=NOW,
    )


def _authority() -> SlackInstallationAuthorityV1:
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        approved_history_start=datetime(2026, 1, 1, tzinfo=UTC),
        public_channels=(
            SlackTrustedChannelV1(
                channel_id="C-ALLOWED",
                display_name="synthetic-release",
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"engineering"}),
                ),
            ),
        ),
    )


def _message(raw: bytes, *, thread: bool) -> RawCaptureMessageV3:
    return RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        capture_id=("2" if thread else "1") * 32,
        captured_at=NOW,
        ingress_kind="mcp_tool_call",
        resource_kind=("slack_mcp_thread_replies" if thread else "slack_mcp_channel_history"),
        resource_id=(
            f"channel/C-ALLOWED/mcp/thread/{ROOT}"
            if thread
            else "channel/C-ALLOWED/mcp/history"
        ),
        stream_name="fyralis.v1.raw.slack",
        object_key=f"raw/v3/{'3' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )


def _versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="slack-mcp-v1",
        parser_version="slack-mcp-structured-v1",
        normalizer_version="slack-resource-v1",
    )


def test_slack_mcp_structured_messages_reuse_native_normalization_and_preserve_threads() -> None:
    channel_exchange = _exchange(
        messages=[
            {
                "type": "message",
                "ts": ROOT,
                "text": "Thread root",
                "user": "U-ROOT",
                "reply_count": 1,
                "reactions": [{"name": "white_check_mark", "count": 2}],
                "permalink": "https://synthetic.slack.com/archives/C-ALLOWED/p1790870400000000",
            },
            {
                "type": "message",
                "ts": NORMAL,
                "text": "Ordinary message",
                "user": "U-NORMAL",
            },
        ]
    )
    channel_raw = channel_exchange.serialize()
    channel_native = slack_mcp_native_page_v1(
        channel_exchange,
        expected_channel_id="C-ALLOWED",
        expected_thread_timestamp=None,
    )
    assert slack_thread_roots_v1(channel_native) == (ROOT,)

    channel_outputs = normalize_slack_resource_page_v1(
        _message(channel_raw, thread=False),
        channel_raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack", partition=0, offset=1, message=b"raw"
        ),
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )
    assert {
        deserialize_normalized_envelope(output.payload).root.payload.source_item_key
        for output in channel_outputs
    } == {f"C-ALLOWED:{ROOT}", f"C-ALLOWED:{NORMAL}"}

    thread_exchange = _exchange(
        messages=[
            {"type": "message", "ts": ROOT, "text": "Thread root", "user": "U-ROOT"},
            {
                "type": "message",
                "ts": REPLY,
                "thread_ts": ROOT,
                "text": "Thread reply",
                "user": "U-REPLY",
            },
        ]
    )
    thread_raw = thread_exchange.serialize()
    thread_outputs = normalize_slack_resource_page_v1(
        _message(thread_raw, thread=True),
        thread_raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack", partition=0, offset=2, message=b"raw"
        ),
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )
    assert len(thread_outputs) == 1
    reply = deserialize_normalized_envelope(thread_outputs[0].payload).root.payload
    assert reply.source_item_key == f"C-ALLOWED:{REPLY}"
    assert dict(reply.attributes)["slack_thread_timestamp"] == ROOT


def test_slack_mcp_unqualified_markdown_result_is_not_given_message_identity() -> None:
    exchange = _exchange(messages=None)
    with pytest.raises(SlackMcpShapeError, match="not a qualified catalog"):
        slack_mcp_native_page_v1(
            exchange,
            expected_channel_id="C-ALLOWED",
            expected_thread_timestamp=None,
        )


def test_slack_mcp_qualified_rendered_channel_becomes_native_messages() -> None:
    exchange = _rendered_exchange(
        "\n".join(
            (
                "Channel: #synthetic-release (C-ALLOWED)",
                "",
                "=== Message from Root Person (U-ROOT) at 2026-11-03 10:00:00 UTC === ",
                f"Message TS: {ROOT}",
                "Thread root",
                "Thread: 1 replies (latest: 2026-11-03 10:00:01 UTC)",
                "",
                "=== Message from Normal Person (U-NORMAL) at 2026-11-03 10:00:02 UTC === ",
                f"Message TS: {NORMAL}",
                "Ordinary message",
            )
        )
    )

    native = json.loads(
        slack_mcp_native_page_v1(
            exchange,
            expected_channel_id="C-ALLOWED",
            expected_thread_timestamp=None,
        )
    )

    assert native["messages"] == [
        {
            "channel": "C-ALLOWED",
            "reply_count": 1,
            "text": "Thread root\nThread: 1 replies (latest: 2026-11-03 10:00:01 UTC)",
            "ts": ROOT,
            "type": "message",
            "user": "U-ROOT",
        },
        {
            "channel": "C-ALLOWED",
            "text": "Ordinary message",
            "ts": NORMAL,
            "type": "message",
            "user": "U-NORMAL",
        },
    ]
    assert slack_thread_roots_v1(json.dumps(native).encode()) == (ROOT,)


def test_slack_mcp_qualified_rendered_thread_assigns_reply_parent() -> None:
    exchange = _rendered_exchange(
        "\n".join(
            (
                "=== THREAD PARENT MESSAGE ===",
                "From: Root Person <root@example.test> (U-ROOT)",
                "Time: 2026-11-03 10:00:00 UTC",
                f"Message TS: {ROOT}",
                "Thread root",
                "",
                "=== THREAD REPLIES (1 total) ===",
                "",
                "--- Reply 1 of 1 ---",
                "From: Reply Person <reply@example.test> (U-REPLY)",
                "Time: 2026-11-03 10:00:01 UTC",
                f"Message TS: {REPLY}",
                "Thread reply",
            )
        ),
        thread=True,
    )

    native = json.loads(
        slack_mcp_native_page_v1(
            exchange,
            expected_channel_id="C-ALLOWED",
            expected_thread_timestamp=ROOT,
        )
    )

    assert native["messages"][0].get("thread_ts") is None
    assert native["messages"][1]["thread_ts"] == ROOT


def test_slack_mcp_qualified_rendered_message_reaches_native_normalization() -> None:
    exchange = _rendered_exchange(
        "\n".join(
            (
                "Channel: #synthetic-release (C-ALLOWED)",
                "",
                "=== Message from Root Person (U-ROOT) at 2026-11-03 10:00:00 UTC === ",
                f"Message TS: {ROOT}",
                "Canonical rendered message",
            )
        )
    )
    raw = exchange.serialize()

    outputs = normalize_slack_resource_page_v1(
        _message(raw, thread=False),
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.slack", partition=0, offset=3, message=b"raw"
        ),
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )

    assert len(outputs) == 1
    payload = deserialize_normalized_envelope(outputs[0].payload).root.payload
    assert payload.source_item_key == f"C-ALLOWED:{ROOT}"
    assert payload.author_locator == "slack:user:U-ROOT"
    assert payload.content.endswith("Canonical rendered message")


def test_slack_mcp_rendered_parser_rejects_incomplete_pagination() -> None:
    exchange = _rendered_exchange(
        "\n".join(
            (
                "Channel: #synthetic-release (C-ALLOWED)",
                "",
                "=== Message from Person (U-PERSON) at 2026-11-03 10:00:00 UTC === ",
                f"Message TS: {ROOT}",
                "Message",
            )
        )
    )
    exchange = exchange.model_copy(
        update={
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "messages": json.loads(exchange.result["content"][0]["text"])[
                                    "messages"
                                ],
                                "pagination_info": "Next cursor: opaque",
                            }
                        ),
                    }
                ],
                "isError": False,
            }
        }
    )
    with pytest.raises(SlackMcpShapeError, match="not complete"):
        slack_mcp_native_page_v1(
            exchange,
            expected_channel_id="C-ALLOWED",
            expected_thread_timestamp=None,
        )


def test_slack_mcp_structured_empty_channel_is_a_valid_complete_page() -> None:
    exchange = _exchange(messages=[])
    assert json.loads(
        slack_mcp_native_page_v1(
            exchange,
            expected_channel_id="C-ALLOWED",
            expected_thread_timestamp=None,
        )
    ) == {"ok": True, "messages": []}


def test_slack_cycle_coverage_is_complete_only_for_normalized_exact_scope() -> None:
    coverage = slack_mcp_cycle_coverage_v1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        observed_at=NOW,
        admitted_channel_ids=("C-ALLOWED",),
        discovered_thread_resource_ids=(f"channel/C-ALLOWED/mcp/thread/{ROOT}",),
        resources=(
            SlackMcpCycleResourceV1(
                resource_id="channel/C-ALLOWED/mcp/history",
                channel_id="C-ALLOWED",
                resource_kind="channel_history",
                outcome="normalized",
                capture_id="1" * 32,
            ),
            SlackMcpCycleResourceV1(
                resource_id=f"channel/C-ALLOWED/mcp/thread/{ROOT}",
                channel_id="C-ALLOWED",
                resource_kind="thread_replies",
                root_timestamp=ROOT,
                outcome="normalized",
                capture_id="2" * 32,
            ),
        ),
    )

    assert coverage.status == "complete"
    assert coverage.absence_semantics == "inert_no_deletion"
    assert coverage.digest == hashlib.sha256(coverage.serialize()).hexdigest()


@pytest.mark.parametrize("outcome", ["unsupported", "inaccessible", "capped", "rejected"])
def test_slack_cycle_terminal_gap_is_explicit_and_never_complete(outcome: str) -> None:
    coverage = slack_mcp_cycle_coverage_v1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        observed_at=NOW,
        admitted_channel_ids=("C-ALLOWED",),
        discovered_thread_resource_ids=(),
        resources=(
            SlackMcpCycleResourceV1(
                resource_id="channel/C-ALLOWED/mcp/history",
                channel_id="C-ALLOWED",
                resource_kind="channel_history",
                outcome=outcome,
                detail="provider-visible history could not be exhausted",
            ),
        ),
    )

    assert coverage.status == "incomplete"


def test_slack_cycle_partial_or_unaccounted_scope_cannot_claim_complete() -> None:
    partial = slack_mcp_cycle_coverage_v1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        observed_at=NOW,
        admitted_channel_ids=("C-ALLOWED",),
        discovered_thread_resource_ids=(),
        resources=(
            SlackMcpCycleResourceV1(
                resource_id="channel/C-ALLOWED/mcp/history",
                channel_id="C-ALLOWED",
                resource_kind="channel_history",
                outcome="pending",
                detail="normalization has not reached a terminal outcome",
            ),
        ),
    )
    assert partial.status == "partial"

    with pytest.raises(ValueError, match="exactly account"):
        SlackMcpCycleCoverageV1(
            tenant_id="tenant-synthetic",
            source_instance_id="slack:synthetic",
            connector_installation_id="slack-installation-synthetic",
            installation_generation=3,
            workspace_id="T-SYNTHETIC",
            observed_at=NOW,
            admitted_channel_ids=("C-ALLOWED",),
            discovered_thread_resource_ids=(f"channel/C-ALLOWED/mcp/thread/{ROOT}",),
            resources=partial.resources,
            status="complete",
        )


def test_slack_mcp_auto_inventory_includes_public_private_and_excludes_dm_authority() -> None:
    configuration = LocalSlackMcpConfigV1.model_validate(
        {
            "tenant_id": "tenant-synthetic",
            "source_instance_id": "slack:synthetic",
            "connector_installation_id": "slack-installation-synthetic",
            "installation_generation": 3,
            "workspace_id": "T-SYNTHETIC",
            "authorized_user_id": "U-OWNER",
            "discover_public_and_private_channels": True,
            "channels": (),
            "tools": {
                "read_channel_tool": "slack_read_channel",
                "read_thread_tool": "slack_read_thread",
                "channel_id_argument": "channel_id",
                "thread_channel_id_argument": "channel_id",
                "thread_timestamp_argument": "message_ts",
            },
        }
    )
    discovery = SlackDiscoveryResultV1(
        workspace_id="T-SYNTHETIC",
        workspace_name="Synthetic",
        authorizing_user_id="U-OWNER",
        conversations=(
            SlackDiscoveredConversationV1(
                conversation_id="C-PUBLIC",
                display_name="#public",
                kind="public_channel",
                is_member=False,
            ),
            SlackDiscoveredConversationV1(
                conversation_id="C-PRIVATE",
                display_name="#private",
                kind="private_channel",
                is_member=True,
            ),
        ),
    )

    channels = _channels_from_discovery(configuration, discovery)

    assert [(item.channel_id, item.conversation_kind) for item in channels] == [
        ("C-PRIVATE", "private_channel"),
        ("C-PUBLIC", "public_channel"),
    ]
    assert channels[0].required_compartments == frozenset(
        {"slack-private-channel:C-PRIVATE"}
    )
    assert channels[1].required_compartments == frozenset()

    with pytest.raises(SlackAcquisitionError, match="prohibited DM"):
        _channels_from_discovery(
            configuration,
            discovery.model_copy(
                update={
                    "conversations": (
                        SlackDiscoveredConversationV1(
                            conversation_id="D-DM",
                            display_name="DM",
                            kind="direct_message",
                            is_member=True,
                        ),
                    )
                }
            ),
        )


@pytest.mark.postgres
def test_slack_mcp_observations_and_thread_projection_are_visible_in_postgres(
    connection_factory,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(
        SourceDescriptor(
            tenant_id="tenant-synthetic",
            source_instance_id="slack:synthetic",
            descriptor_version=1,
            source_type="slack",
            semantic_role="attributed Slack message",
            authority_notes="synthetic selected channel",
            freshness_notes="synthetic MCP observation",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    for timestamp, text in ((ROOT, "Thread root"), (REPLY, "Thread reply")):
        ledger.append(
            EvidenceCandidate(
                tenant_id="tenant-synthetic",
                source_instance_id="slack:synthetic",
                source_item_key=f"C-ALLOWED:{timestamp}",
                revision_key=timestamp,
                revision_order=int(timestamp.replace(".", "")),
                kind=EvidenceKind.MESSAGE,
                content=text,
                source_created_at=NOW,
                source_updated_at=NOW,
                source_locator=f"slack://T-SYNTHETIC/C-ALLOWED/{timestamp}",
                access=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"engineering"}),
                ),
            ),
            f"append-{timestamp}",
        )

    projection = slack_thread_projection_v1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        workspace_id="T-SYNTHETIC",
        channel_id="C-ALLOWED",
        root_timestamp=ROOT,
        message_timestamps=(ROOT, REPLY),
        complete_observed_at=NOW,
        capture_digest="b" * 64,
    )
    PostgresSlackThreadProjectionStore(connection_factory).project_complete(projection)

    observation = SlackMcpObservationV1(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        capture_id="c" * 32,
        connector_installation_id="slack-installation-synthetic",
        installation_generation=3,
        workspace_id="T-SYNTHETIC",
        resource_kind="slack_mcp_thread_replies",
        resource_id=f"channel/C-ALLOWED/mcp/thread/{ROOT}",
        tool_name="read_thread",
        tool_catalog_digest="d" * 64,
        tool_profile_digest="e" * 64,
        exchange_digest="e" * 64,
        raw_object_key=f"raw/v3/{'f' * 64}",
        observed_at=NOW,
        normalization_status="custodied",
    )
    observations = PostgresSlackMcpObservationStore(
        connection_factory, clock=lambda: NOW
    )
    observations.record(observation)
    observations.set_status(
        tenant_id="tenant-synthetic",
        source_instance_id="slack:synthetic",
        capture_id="c" * 32,
        status="normalized",
    )

    with connection_factory() as connection:
        members = connection.execute(
            """
            SELECT member_role, message_timestamp
            FROM evidence.slack_thread_members
            ORDER BY message_timestamp
            """
        ).fetchall()
        status = connection.execute(
            "SELECT normalization_status FROM connector_runtime.slack_mcp_observations"
        ).fetchone()
    assert members == [("root", ROOT), ("reply", REPLY)]
    assert status == ("normalized",)
