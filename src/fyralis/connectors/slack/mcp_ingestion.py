from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCallPlanV1,
    mcp_capture_id_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
_SLACK_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_RENDERED_CHANNEL = re.compile(r"^Channel: (?P<name>.+) \((?P<id>[A-Z0-9-]+)\)$")
_RENDERED_MESSAGE = re.compile(
    r"^=== Message from (?P<name>.+) \((?P<id>[A-Z][A-Z0-9-]+)\) at (?P<date>.+) === ?$"
)
_RENDERED_TIMESTAMP = re.compile(r"^Message TS: (?P<ts>[0-9]{1,20}\.[0-9]{1,10})$")
_RENDERED_THREAD = re.compile(r"^Thread: (?P<count>[0-9]+) replies \(latest: .+\)$")
_RENDERED_THREAD_COUNT = re.compile(r"^=== THREAD REPLIES \((?P<count>[0-9]+) total\) ===$")
_RENDERED_REPLY = re.compile(
    r"^--- Reply (?P<position>[0-9]+) of (?P<count>[0-9]+) ---$"
)
_RENDERED_THREAD_AUTHOR = re.compile(r"^From: .+ \((?P<id>[A-Z][A-Z0-9-]+)\)$")
_TERMINAL_PAGINATION = "There are no more messages available.\n"
_TERMINAL_THREAD_PAGINATION = "There are no more messages in this thread.\n"
_THREAD_RESOURCE_ID = re.compile(
    r"^channel/(?P<channel>[A-Z0-9-]+)/mcp/thread/(?P<root>[0-9]{1,20}\.[0-9]{1,10})$"
)


class SlackMcpShapeError(ValueError):
    pass


class SlackMcpToolBindingsV1(Contract):
    read_channel_tool: NonBlank
    read_thread_tool: NonBlank
    channel_id_argument: NonBlank
    thread_channel_id_argument: NonBlank
    thread_timestamp_argument: NonBlank
    channel_static_arguments: dict[str, JsonValue] = Field(default_factory=dict)
    thread_static_arguments: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def argument_names_do_not_collide(self) -> SlackMcpToolBindingsV1:
        if self.channel_id_argument in self.channel_static_arguments:
            raise ValueError("Slack MCP channel argument collides with static arguments")
        if {
            self.thread_channel_id_argument,
            self.thread_timestamp_argument,
        } & self.thread_static_arguments.keys():
            raise ValueError("Slack MCP thread arguments collide with static arguments")
        if self.thread_channel_id_argument == self.thread_timestamp_argument:
            raise ValueError("Slack MCP thread argument names must be distinct")
        return self


class SlackMcpObservationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    workspace_id: NonBlank
    resource_kind: NonBlank
    resource_id: NonBlank
    tool_name: NonBlank
    tool_catalog_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    tool_profile_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    exchange_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    raw_object_key: str = Field(pattern=r"^raw/v3/[a-f0-9]{64}$")
    observed_at: AwareDatetime
    normalization_status: Literal["custodied", "normalized", "unsupported_shape", "rejected"]
    normalization_detail: str | None = None


class SlackMcpCycleResourceV1(Contract):
    resource_id: NonBlank
    channel_id: NonBlank
    resource_kind: Literal["channel_history", "thread_replies"]
    root_timestamp: str | None = Field(default=None, pattern=_SLACK_TIMESTAMP.pattern)
    outcome: Literal[
        "normalized", "pending", "inaccessible", "unsupported", "capped", "rejected"
    ]
    capture_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    detail: str | None = Field(default=None, min_length=1, max_length=1024)

    @model_validator(mode="after")
    def resource_identity_and_outcome_agree(self) -> SlackMcpCycleResourceV1:
        expected = f"channel/{self.channel_id}/mcp/history"
        if self.resource_kind == "thread_replies":
            if self.root_timestamp is None:
                raise ValueError("Slack MCP thread coverage requires a root timestamp")
            expected = f"channel/{self.channel_id}/mcp/thread/{self.root_timestamp}"
        elif self.root_timestamp is not None:
            raise ValueError("Slack MCP channel coverage cannot carry a thread timestamp")
        if self.resource_id != expected:
            raise ValueError("Slack MCP cycle resource identity is inconsistent")
        if self.outcome == "normalized":
            if self.capture_id is None or self.detail is not None:
                raise ValueError("normalized Slack MCP coverage requires terminal custody")
        elif self.detail is None:
            raise ValueError("non-normalized Slack MCP coverage requires explicit detail")
        return self


class SlackMcpCycleCoverageV1(Contract):
    schema_version: Literal["slack-mcp-cycle-coverage-v1"] = "slack-mcp-cycle-coverage-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: int = Field(ge=1)
    workspace_id: NonBlank
    observed_at: AwareDatetime
    admitted_channel_ids: tuple[NonBlank, ...] = Field(min_length=1)
    discovered_thread_resource_ids: tuple[NonBlank, ...]
    resources: tuple[SlackMcpCycleResourceV1, ...] = Field(min_length=1)
    status: Literal["complete", "incomplete", "partial"]
    absence_semantics: Literal["inert_no_deletion"] = "inert_no_deletion"

    @field_validator("admitted_channel_ids", "discovered_thread_resource_ids")
    @classmethod
    def identifiers_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if values != tuple(sorted(set(values))):
            raise ValueError("Slack MCP coverage identifiers must be unique and sorted")
        return values

    @model_validator(mode="after")
    def exact_scope_and_status_agree(self) -> SlackMcpCycleCoverageV1:
        admitted = set(self.admitted_channel_ids)
        expected = {f"channel/{channel_id}/mcp/history" for channel_id in admitted}
        for resource_id in self.discovered_thread_resource_ids:
            match = _THREAD_RESOURCE_ID.fullmatch(resource_id)
            if match is None or match.group("channel") not in admitted:
                raise ValueError("Slack MCP discovered thread escaped admitted channels")
            expected.add(resource_id)
        actual = [resource.resource_id for resource in self.resources]
        if len(actual) != len(set(actual)) or set(actual) != expected:
            raise ValueError("Slack MCP cycle resources must exactly account admitted scope")
        if any(resource.channel_id not in admitted for resource in self.resources):
            raise ValueError("Slack MCP cycle resource escaped admitted channels")
        has_pending = any(resource.outcome == "pending" for resource in self.resources)
        all_normalized = all(resource.outcome == "normalized" for resource in self.resources)
        expected_status = (
            "partial" if has_pending else "complete" if all_normalized else "incomplete"
        )
        if self.status != expected_status:
            raise ValueError("Slack MCP cycle status does not match exact resource outcomes")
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


def slack_mcp_cycle_coverage_v1(
    *,
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    workspace_id: str,
    observed_at: datetime,
    admitted_channel_ids: tuple[str, ...],
    discovered_thread_resource_ids: tuple[str, ...],
    resources: tuple[SlackMcpCycleResourceV1, ...],
) -> SlackMcpCycleCoverageV1:
    has_pending = any(resource.outcome == "pending" for resource in resources)
    all_normalized = all(resource.outcome == "normalized" for resource in resources)
    status: Literal["complete", "incomplete", "partial"] = (
        "partial" if has_pending else "complete" if all_normalized else "incomplete"
    )
    return SlackMcpCycleCoverageV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(source_instance_id),
        connector_installation_id=connector_installation_id,
        installation_generation=installation_generation,
        workspace_id=workspace_id,
        observed_at=observed_at,
        admitted_channel_ids=admitted_channel_ids,
        discovered_thread_resource_ids=discovered_thread_resource_ids,
        resources=resources,
        status=status,
    )


class PostgresSlackMcpObservationStore:
    def __init__(self, connect: ConnectionFactory, *, clock: Callable[[], datetime]) -> None:
        self._connect = connect
        self._clock = clock

    def record(self, observation: SlackMcpObservationV1) -> None:
        values = (
            str(observation.tenant_id),
            str(observation.source_instance_id),
            observation.capture_id,
            observation.connector_installation_id,
            observation.installation_generation,
            observation.workspace_id,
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
                INSERT INTO connector_runtime.slack_mcp_observations (
                    tenant_id, source_instance_id, capture_id, connector_installation_id,
                    installation_generation, workspace_id, resource_kind, resource_id,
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
                    SELECT connector_installation_id, installation_generation, workspace_id,
                           resource_kind, resource_id, tool_name, tool_catalog_digest,
                           tool_profile_digest,
                           exchange_digest, raw_object_key, observed_at, normalization_status,
                           normalization_detail
                    FROM connector_runtime.slack_mcp_observations
                    WHERE tenant_id=%s AND source_instance_id=%s AND capture_id=%s
                    """,
                    values[:3],
                ).fetchone()
                if stored is None or tuple(stored) != values[3:]:
                    raise ValueError("Slack MCP observation replay changed immutable content")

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
                UPDATE connector_runtime.slack_mcp_observations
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
                raise ValueError("Slack MCP observation is not custodied")


def slack_mcp_channel_plan_v1(
    authority: McpInstallationAuthorityV1,
    bindings: SlackMcpToolBindingsV1,
    *,
    channel_id: str,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    arguments = {**bindings.channel_static_arguments, bindings.channel_id_argument: channel_id}
    resource_kind = "slack_mcp_channel_history"
    resource_id = f"channel/{channel_id}/mcp/history"
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority,
            resource_kind=resource_kind,
            resource_id=resource_id,
            tool_name=bindings.read_channel_tool,
            arguments=arguments,
            observed_at=observed_at,
        ),
        resource_kind=resource_kind,
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.slack",
        tool_name=bindings.read_channel_tool,
        arguments=arguments,
        observed_at=observed_at,
    )


def slack_mcp_thread_plan_v1(
    authority: McpInstallationAuthorityV1,
    bindings: SlackMcpToolBindingsV1,
    *,
    channel_id: str,
    root_timestamp: str,
    observed_at: datetime,
) -> McpToolCallPlanV1:
    arguments = {
        **bindings.thread_static_arguments,
        bindings.thread_channel_id_argument: channel_id,
        bindings.thread_timestamp_argument: root_timestamp,
    }
    resource_kind = "slack_mcp_thread_replies"
    resource_id = f"channel/{channel_id}/mcp/thread/{root_timestamp}"
    return McpToolCallPlanV1(
        capture_id=mcp_capture_id_v1(
            authority,
            resource_kind=resource_kind,
            resource_id=resource_id,
            tool_name=bindings.read_thread_tool,
            arguments=arguments,
            observed_at=observed_at,
        ),
        resource_kind=resource_kind,
        resource_id=resource_id,
        raw_stream_name="fyralis.v1.raw.slack",
        tool_name=bindings.read_thread_tool,
        arguments=arguments,
        observed_at=observed_at,
    )


def slack_mcp_native_page_v1(
    exchange: McpCapturedExchangeV1,
    *,
    expected_channel_id: str,
    expected_thread_timestamp: str | None,
) -> bytes:
    structured = exchange.result.get("structuredContent")
    if structured is None:
        structured = exchange.derived_structured_content
    messages = (
        _rendered_message_list(
            exchange,
            expected_channel_id=expected_channel_id,
            expected_thread_timestamp=expected_thread_timestamp,
        )
        if structured is None
        else _message_list(structured)
    )
    normalized: list[dict[str, JsonValue]] = []
    for raw_message in messages:
        message = dict(raw_message)
        timestamp = message.get("ts")
        text = message.get("text")
        if (
            not isinstance(timestamp, str)
            or _SLACK_TIMESTAMP.fullmatch(timestamp) is None
            or not isinstance(text, str)
        ):
            raise SlackMcpShapeError("Slack MCP structured messages require exact ts and text")
        channel = message.get("channel") or message.get("channel_id")
        if channel is not None and channel != expected_channel_id:
            raise SlackMcpShapeError("Slack MCP message escaped the requested channel")
        thread = message.get("thread_ts")
        if thread is not None and (
            not isinstance(thread, str) or _SLACK_TIMESTAMP.fullmatch(thread) is None
        ):
            raise SlackMcpShapeError("Slack MCP structured message has malformed thread_ts")
        if expected_thread_timestamp is not None and (
            timestamp != expected_thread_timestamp and thread != expected_thread_timestamp
        ):
            raise SlackMcpShapeError("Slack MCP reply escaped the requested thread")
        normalized.append(message)
    return json.dumps(
        {"ok": True, "messages": normalized},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _rendered_message_list(
    exchange: McpCapturedExchangeV1,
    *,
    expected_channel_id: str,
    expected_thread_timestamp: str | None,
) -> tuple[dict[str, JsonValue], ...]:
    if (
        exchange.server_url != "https://mcp.slack.com/mcp"
        or exchange.server_name != "Slack MCP"
        or exchange.server_version != "1.0.0"
    ):
        raise SlackMcpShapeError("Slack MCP rendered result is not a qualified catalog")
    content = exchange.result.get("content")
    if not isinstance(content, list) or len(content) != 1:
        raise SlackMcpShapeError("Slack MCP rendered result requires one text block")
    block = content[0]
    if not isinstance(block, dict) or block.get("type") != "text":
        raise SlackMcpShapeError("Slack MCP rendered result requires one text block")
    text = block.get("text")
    if not isinstance(text, str):
        raise SlackMcpShapeError("Slack MCP rendered text is missing")
    try:
        outer = json.loads(text)
    except json.JSONDecodeError as error:
        raise SlackMcpShapeError("Slack MCP rendered text is not JSON-wrapped") from error
    if not isinstance(outer, dict) or set(outer) != {"messages", "pagination_info"}:
        raise SlackMcpShapeError("Slack MCP rendered envelope changed shape")
    rendered = outer.get("messages")
    pagination = outer.get("pagination_info")
    expected_pagination = (
        _TERMINAL_THREAD_PAGINATION
        if expected_thread_timestamp is not None
        else _TERMINAL_PAGINATION
    )
    if not isinstance(rendered, str) or pagination != expected_pagination:
        raise SlackMcpShapeError("Slack MCP rendered page is not complete")
    if "\r" in rendered:
        raise SlackMcpShapeError("Slack MCP rendered messages contain unsupported line endings")
    if expected_thread_timestamp is not None:
        return _rendered_thread_messages(
            rendered,
            expected_channel_id=expected_channel_id,
            expected_thread_timestamp=expected_thread_timestamp,
        )
    lines = rendered.split("\n")
    if len(lines) < 4:
        raise SlackMcpShapeError("Slack MCP rendered message list is incomplete")
    channel = _RENDERED_CHANNEL.fullmatch(lines[0])
    if channel is None or channel.group("id") != expected_channel_id or lines[1] != "":
        raise SlackMcpShapeError("Slack MCP rendered channel escaped requested authority")

    messages: list[dict[str, JsonValue]] = []
    position = 2
    while position < len(lines):
        if position == len(lines) - 1 and lines[position] == "":
            break
        author = _RENDERED_MESSAGE.fullmatch(lines[position])
        if author is None or position + 1 >= len(lines):
            raise SlackMcpShapeError("Slack MCP rendered message boundary is malformed")
        timestamp = _RENDERED_TIMESTAMP.fullmatch(lines[position + 1])
        if timestamp is None:
            raise SlackMcpShapeError("Slack MCP rendered message timestamp is malformed")
        body_start = position + 2
        next_position = len(lines)
        for candidate in range(body_start, len(lines) - 1):
            if (
                _RENDERED_MESSAGE.fullmatch(lines[candidate]) is not None
                and _RENDERED_TIMESTAMP.fullmatch(lines[candidate + 1]) is not None
            ):
                next_position = candidate
                break
        body = lines[body_start:next_position]
        while body and body[-1] == "":
            body.pop()
        raw_text = "\n".join(body).strip()
        if not raw_text:
            raise SlackMcpShapeError("Slack MCP rendered message has no attributable content")
        message_timestamp = timestamp.group("ts")
        message: dict[str, JsonValue] = {
            "type": "message",
            "channel": expected_channel_id,
            "ts": message_timestamp,
            "text": raw_text,
            "user": author.group("id"),
        }
        thread_counts = [
            int(match.group("count"))
            for line in body
            if (match := _RENDERED_THREAD.fullmatch(line)) is not None
        ]
        if len(thread_counts) > 1:
            raise SlackMcpShapeError("Slack MCP rendered message has ambiguous thread metadata")
        if thread_counts:
            message["reply_count"] = thread_counts[0]
        if expected_thread_timestamp is not None and message_timestamp != expected_thread_timestamp:
            message["thread_ts"] = expected_thread_timestamp
        messages.append(message)
        position = next_position

    timestamps = [cast(str, message["ts"]) for message in messages]
    if len(timestamps) != len(set(timestamps)):
        raise SlackMcpShapeError("Slack MCP rendered page repeats a message timestamp")
    if expected_thread_timestamp is not None and expected_thread_timestamp not in timestamps:
        raise SlackMcpShapeError("Slack MCP rendered thread omitted its root")
    return tuple(messages)


def _rendered_thread_messages(
    rendered: str,
    *,
    expected_channel_id: str,
    expected_thread_timestamp: str,
) -> tuple[dict[str, JsonValue], ...]:
    lines = rendered.split("\n")
    if len(lines) < 10 or lines[0] != "=== THREAD PARENT MESSAGE ===":
        raise SlackMcpShapeError("Slack MCP rendered thread parent is malformed")
    replies_at = next(
        (index for index, line in enumerate(lines) if _RENDERED_THREAD_COUNT.fullmatch(line)),
        None,
    )
    if replies_at is None:
        raise SlackMcpShapeError("Slack MCP rendered thread reply boundary is missing")
    parent = _rendered_thread_item(
        lines[1:replies_at],
        expected_channel_id=expected_channel_id,
        expected_thread_timestamp=expected_thread_timestamp,
        is_parent=True,
    )
    count_match = _RENDERED_THREAD_COUNT.fullmatch(lines[replies_at])
    if count_match is None:
        raise SlackMcpShapeError("Slack MCP rendered thread reply count is malformed")
    expected_count = int(count_match.group("count"))
    position = replies_at + 1
    while position < len(lines) and lines[position] == "":
        position += 1
    replies: list[dict[str, JsonValue]] = []
    for expected_position in range(1, expected_count + 1):
        if position >= len(lines):
            raise SlackMcpShapeError("Slack MCP rendered thread omitted a reply")
        marker = _RENDERED_REPLY.fullmatch(lines[position])
        if (
            marker is None
            or int(marker.group("position")) != expected_position
            or int(marker.group("count")) != expected_count
        ):
            raise SlackMcpShapeError("Slack MCP rendered thread reply order is malformed")
        item_start = position + 1
        next_position = len(lines)
        for candidate in range(item_start, len(lines)):
            if _RENDERED_REPLY.fullmatch(lines[candidate]) is not None:
                next_position = candidate
                break
        replies.append(
            _rendered_thread_item(
                lines[item_start:next_position],
                expected_channel_id=expected_channel_id,
                expected_thread_timestamp=expected_thread_timestamp,
                is_parent=False,
            )
        )
        position = next_position
        while position < len(lines) and lines[position] == "":
            position += 1
    if position != len(lines):
        raise SlackMcpShapeError("Slack MCP rendered thread has trailing content")
    messages = (parent, *replies)
    timestamps = [cast(str, message["ts"]) for message in messages]
    if len(timestamps) != len(set(timestamps)):
        raise SlackMcpShapeError("Slack MCP rendered thread repeats a message timestamp")
    return messages


def _rendered_thread_item(
    lines: list[str],
    *,
    expected_channel_id: str,
    expected_thread_timestamp: str,
    is_parent: bool,
) -> dict[str, JsonValue]:
    while lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 4:
        raise SlackMcpShapeError("Slack MCP rendered thread item is incomplete")
    author = _RENDERED_THREAD_AUTHOR.fullmatch(lines[0])
    timestamp = _RENDERED_TIMESTAMP.fullmatch(lines[2])
    if author is None or not lines[1].startswith("Time: ") or timestamp is None:
        raise SlackMcpShapeError("Slack MCP rendered thread item metadata is malformed")
    raw_text = "\n".join(lines[3:]).strip()
    if not raw_text:
        raise SlackMcpShapeError("Slack MCP rendered thread item has no attributable content")
    message_timestamp = timestamp.group("ts")
    if is_parent != (message_timestamp == expected_thread_timestamp):
        raise SlackMcpShapeError("Slack MCP rendered thread parent identity changed")
    message: dict[str, JsonValue] = {
        "type": "message",
        "channel": expected_channel_id,
        "ts": message_timestamp,
        "text": raw_text,
        "user": author.group("id"),
    }
    if not is_parent:
        message["thread_ts"] = expected_thread_timestamp
    return message


def slack_thread_roots_v1(native_page: bytes) -> tuple[str, ...]:
    value = json.loads(native_page)
    messages = value["messages"]
    return tuple(
        sorted(
            message["ts"]
            for message in messages
            if type(message.get("reply_count")) is int and message["reply_count"] > 0
        )
    )


def slack_mcp_observation_v1(
    authority: McpInstallationAuthorityV1,
    *,
    workspace_id: str,
    receipt: McpIngestionReceiptV1,
) -> SlackMcpObservationV1:
    return SlackMcpObservationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        capture_id=receipt.capture_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        workspace_id=workspace_id,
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


def _message_list(value: JsonValue | None) -> tuple[dict[str, JsonValue], ...]:
    candidates: list[list[JsonValue]] = []

    def visit(item: JsonValue, *, key: str | None = None) -> None:
        if isinstance(item, dict):
            for child_key, child in item.items():
                if child_key == "messages" and isinstance(child, list):
                    candidates.append(child)
                elif isinstance(child, (dict, list)):
                    visit(child, key=child_key)
        elif isinstance(item, list) and key in {"data", "items"}:
            candidates.append(item)

    if value is None:
        raise SlackMcpShapeError("Slack MCP returned markdown without structured content")
    if isinstance(value, list):
        candidates.append(value)
    else:
        visit(value)
    valid = [
        candidate
        for candidate in candidates
        if all(isinstance(item, dict) for item in candidate)
    ]
    if len(valid) != 1:
        raise SlackMcpShapeError("Slack MCP structured result has no unambiguous message list")
    return tuple(cast(dict[str, JsonValue], item) for item in valid[0])
