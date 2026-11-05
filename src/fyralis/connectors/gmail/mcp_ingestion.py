from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    GmailMcpAttachmentV1,
    GmailMcpCycleManifestV1,
    GmailMcpInstallationAuthorityV1,
    GmailMcpLabelV1,
    GmailMcpMessageV1,
    GmailMcpRunResultV1,
    GmailMcpThreadV1,
    gmail_mcp_exchange_digest_v1,
)


class GmailMcpShapeError(McpIngestionError):
    """A custodied Gmail MCP result does not match the official qualified shape."""


class GmailMcpIngestionV1:
    def __init__(
        self,
        authority: GmailMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        current_authority: Callable[[], GmailMcpInstallationAuthorityV1],
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Gmail MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._current_authority = current_authority
        self._objects = objects
        self._broker = broker
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._calls = 0
        self._started = False

    async def ingest(self, *, observed_at: datetime) -> GmailMcpRunResultV1:
        if self._started:
            raise McpIngestionError("Gmail MCP ingestion instances are single-use")
        self._started = True
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Gmail MCP observation time must be timezone-aware")
        self._assert_current_authority()
        catalog = await self._client.discover()
        self._assert_current_authority()
        self._validate_catalog(catalog)

        labels = await self._labels(observed_at)
        search_query = _selected_label_query(self._authority, labels)
        summaries = await self._search(observed_at, query=search_query)
        threads: list[GmailMcpThreadV1] = []
        messages: list[GmailMcpMessageV1] = []
        seen_messages: set[str] = set()
        for summary in summaries:
            exchange = await self._call(
                "get_thread",
                {"messageFormat": "FULL_CONTENT", "threadId": summary.thread_id},
                resource_kind="gmail_mcp_thread",
                resource_id=summary.thread_id,
                observed_at=observed_at,
            )
            thread = _thread(exchange, label="thread hydration")
            if thread.thread_id != summary.thread_id:
                raise GmailMcpShapeError("Gmail MCP hydrated thread identity changed")
            summary_ids = {item.message_id for item in summary.messages}
            hydrated_ids = {item.message_id for item in thread.messages}
            if summary_ids != hydrated_ids:
                raise GmailMcpShapeError("Gmail MCP thread messages changed after discovery")
            selected_messages = _selected_messages(self._authority, thread.messages)
            if self._authority.source.label_ids and not selected_messages:
                raise GmailMcpShapeError(
                    "Gmail MCP selected thread contains no message with every selected label"
                )
            if len(messages) + len(selected_messages) > self._authority.source.limits.max_messages:
                raise McpIngestionError("Gmail MCP message bound exceeded")
            for thread_message in selected_messages:
                if thread_message.message_id in seen_messages:
                    raise GmailMcpShapeError("Gmail MCP repeated a message across threads")
                seen_messages.add(thread_message.message_id)
                message_exchange = await self._call(
                    "get_message",
                    {"messageFormat": "FULL_CONTENT", "messageId": thread_message.message_id},
                    resource_kind="gmail_mcp_message",
                    resource_id=thread_message.message_id,
                    observed_at=observed_at,
                )
                message = _message(
                    _structured(message_exchange, label="message hydration"),
                    label="message hydration",
                )
                if message != thread_message:
                    raise GmailMcpShapeError("Gmail MCP message changed after thread hydration")
                if message not in _selected_messages(self._authority, (message,)):
                    raise GmailMcpShapeError("Gmail MCP selected message label membership changed")
                messages.append(message)
            threads.append(thread.model_copy(update={"messages": selected_messages}))

        self._assert_current_authority()
        profile_digest = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        manifest = GmailMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            verified_mailbox_address=self._authority.verified_mailbox_address,
            verified_owner_principal_id=self._authority.verified_owner_principal_id,
            tool_catalog_digest=catalog.digest,
            tool_profile_digest=profile_digest,
            exchange_digests=tuple(
                gmail_mcp_exchange_digest_v1(exchange) for exchange in self._exchanges
            ),
            label_ids=tuple(item.label_id for item in labels),
            selected_label_ids=self._authority.source.label_ids,
            search_query=search_query,
            thread_ids=tuple(item.thread_id for item in threads),
            message_ids=tuple(item.message_id for item in messages),
            query_exhausted=True,
            lifecycle_complete=False,
        )
        return GmailMcpRunResultV1(
            catalog=catalog,
            manifest=manifest,
            labels=labels,
            threads=tuple(threads),
            messages=tuple(messages),
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> None:
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Gmail MCP catalog omitted a required tool") from error
        if profile != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Gmail MCP selected tool profile changed")

    async def _labels(self, observed_at: datetime) -> tuple[GmailMcpLabelV1, ...]:
        labels: dict[str, GmailMcpLabelV1] = {}
        exchange = await self._call(
            "list_labels",
            {},
            resource_kind="gmail_mcp_label_page",
            resource_id="all",
            observed_at=observed_at,
        )
        page, next_cursor = _label_page(exchange)
        if next_cursor is not None:
            raise GmailMcpShapeError("Gmail MCP labels returned an unusable continuation token")
        for label in page:
            if label.label_id in labels:
                raise GmailMcpShapeError("Gmail MCP repeated a label identity")
            labels[label.label_id] = label
        return tuple(labels.values())

    async def _search(
        self, observed_at: datetime, *, query: str | None
    ) -> tuple[GmailMcpThreadV1, ...]:
        cursor: str | None = None
        seen_cursors: set[str] = set()
        threads: dict[str, GmailMcpThreadV1] = {}
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages:
                raise McpIngestionError("Gmail MCP page bound exceeded")
            arguments: dict[str, JsonValue] = {
                "includeTrash": False,
                "pageSize": min(50, self._authority.source.limits.page_size),
                "view": "THREAD_VIEW_MINIMAL",
            }
            if cursor is not None:
                arguments["pageToken"] = cursor
            if query is not None:
                arguments["query"] = query
            exchange = await self._call(
                "search_threads",
                arguments,
                resource_kind="gmail_mcp_thread_page",
                resource_id=f"cursor/{cursor or 'first'}",
                observed_at=observed_at,
            )
            page, next_cursor = _thread_page(exchange)
            for thread in page:
                previous = threads.get(thread.thread_id)
                if previous is not None:
                    raise GmailMcpShapeError("Gmail MCP repeated a thread identity")
                threads[thread.thread_id] = thread
            if next_cursor is None:
                return tuple(threads.values())
            if next_cursor in seen_cursors:
                raise GmailMcpShapeError("Gmail MCP repeated a thread cursor")
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        self._assert_current_authority()
        self._calls += 1
        if self._calls > self._authority.source.limits.max_requests:
            raise McpIngestionError("Gmail MCP request bound exceeded")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.gmail",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        self._assert_current_authority()
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._assert_current_authority()
        self._exchanges.append(exchange)
        self._receipts.append((tool_name, receipt))
        return exchange

    def _assert_current_authority(self) -> None:
        if self._current_authority() != self._authority:
            raise McpIngestionError("Gmail MCP authority changed during acquisition")


def _selected_label_query(
    authority: GmailMcpInstallationAuthorityV1,
    labels: tuple[GmailMcpLabelV1, ...],
) -> str | None:
    selected = authority.source.label_ids
    if not selected:
        return None
    by_id = {item.label_id: item.name for item in labels}
    names: list[str] = []
    for label_id in selected:
        name = by_id.get(label_id)
        if name is None:
            raise GmailMcpShapeError("Gmail MCP selected label is not visible")
        if '"' in name or "\\" in name or any(ord(character) < 32 for character in name):
            raise GmailMcpShapeError("Gmail MCP selected label cannot form a trusted query")
        names.append(name)
    return " ".join(f'label:"{name}"' for name in names)


def _selected_messages(
    authority: GmailMcpInstallationAuthorityV1,
    messages: tuple[GmailMcpMessageV1, ...],
) -> tuple[GmailMcpMessageV1, ...]:
    selected = set(authority.source.label_ids)
    if not selected:
        return messages
    return tuple(message for message in messages if selected <= set(message.label_ids))


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, object]:
    exact = exchange.result.get("structuredContent")
    if type(exact) is not dict:
        raise GmailMcpShapeError(f"Gmail MCP {label} has no exact structured result")
    if exchange.derived_structured_content != exact:
        raise GmailMcpShapeError(f"Gmail MCP {label} derived content disagrees with exact result")
    return cast(dict[str, object], exact)


def _label_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[GmailMcpLabelV1, ...], str | None]:
    value = _structured(exchange, label="label list")
    if not {"labels"} <= set(value) or not set(value) <= {"labels", "nextPageToken"}:
        raise GmailMcpShapeError("Gmail MCP label list has invalid fields")
    if type(value["labels"]) is not list:
        raise GmailMcpShapeError("Gmail MCP label list has invalid labels")
    labels = tuple(_label(raw) for raw in cast(list[object], value["labels"]))
    cursor = _cursor(value.get("nextPageToken"), label="label list")
    return labels, cursor


def _label(raw: object) -> GmailMcpLabelV1:
    if type(raw) is not dict:
        raise GmailMcpShapeError("Gmail MCP label is not an object")
    value = cast(dict[str, object], raw)
    if not {"labelId", "name"} <= set(value) or not set(value) <= {
        "color",
        "labelId",
        "name",
        "threadsTotal",
        "threadsUnread",
    }:
        raise GmailMcpShapeError("Gmail MCP label has invalid fields")
    color = value.get("color")
    text_color: object = None
    background_color: object = None
    if color is not None:
        if type(color) is not dict or set(color) != {"backgroundColor", "textColor"}:
            raise GmailMcpShapeError("Gmail MCP label color has invalid fields")
        text_color = color["textColor"]
        background_color = color["backgroundColor"]
    try:
        return GmailMcpLabelV1.model_validate(
            {
                "label_id": value["labelId"],
                "name": value["name"],
                "text_color": text_color,
                "background_color": background_color,
                "threads_total": value.get("threadsTotal"),
                "threads_unread": value.get("threadsUnread"),
            },
            strict=True,
        )
    except ValueError as error:
        raise GmailMcpShapeError("Gmail MCP label has invalid values") from error


def _thread_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[GmailMcpThreadV1, ...], str | None]:
    value = _structured(exchange, label="thread search")
    if not {"threads"} <= set(value) or not set(value) <= {
        "nextPageToken",
        "resultCountEstimate",
        "threads",
    }:
        raise GmailMcpShapeError("Gmail MCP thread search has invalid fields")
    if type(value["threads"]) is not list:
        raise GmailMcpShapeError("Gmail MCP thread search has invalid threads")
    estimate = value.get("resultCountEstimate")
    if estimate is not None and (
        type(estimate) is not str or not estimate.isascii() or not estimate.isdigit()
    ):
        raise GmailMcpShapeError("Gmail MCP thread search has invalid estimate")
    threads = tuple(
        _thread_value(raw, label="thread search") for raw in cast(list[object], value["threads"])
    )
    cursor = _cursor(value.get("nextPageToken"), label="thread search")
    return threads, cursor


def _thread(exchange: McpCapturedExchangeV1, *, label: str) -> GmailMcpThreadV1:
    return _thread_value(_structured(exchange, label=label), label=label)


def _thread_value(raw: object, *, label: str) -> GmailMcpThreadV1:
    if type(raw) is not dict:
        raise GmailMcpShapeError(f"Gmail MCP {label} thread is not an object")
    value = cast(dict[str, object], raw)
    if set(value) != {"id", "messages"} or type(value["messages"]) is not list:
        raise GmailMcpShapeError(f"Gmail MCP {label} thread has invalid fields")
    try:
        return GmailMcpThreadV1.model_validate(
            {
                "thread_id": value["id"],
                "messages": tuple(
                    _message(item, label=label) for item in cast(list[object], value["messages"])
                ),
            },
            strict=True,
        )
    except ValueError as error:
        raise GmailMcpShapeError(f"Gmail MCP {label} thread has invalid values") from error


def _message(raw: object, *, label: str) -> GmailMcpMessageV1:
    if type(raw) is not dict:
        raise GmailMcpShapeError(f"Gmail MCP {label} message is not an object")
    value = cast(dict[str, object], raw)
    allowed = {
        "attachmentIds",
        "attachments",
        "ccRecipients",
        "date",
        "htmlBody",
        "id",
        "labelIds",
        "plaintextBody",
        "sender",
        "snippet",
        "subject",
        "toRecipients",
    }
    if "id" not in value or not set(value) <= allowed:
        raise GmailMcpShapeError(f"Gmail MCP {label} message has invalid fields")
    attachments_raw = value.get("attachments", [])
    if type(attachments_raw) is not list:
        raise GmailMcpShapeError(f"Gmail MCP {label} message has invalid attachments")
    attachments: list[GmailMcpAttachmentV1] = []
    for raw_attachment in cast(list[object], attachments_raw):
        if type(raw_attachment) is not dict or set(raw_attachment) != {
            "filename",
            "id",
            "mimeType",
        }:
            raise GmailMcpShapeError(f"Gmail MCP {label} attachment has invalid fields")
        try:
            attachments.append(
                GmailMcpAttachmentV1(
                    attachment_id=raw_attachment["id"],
                    mime_type=raw_attachment["mimeType"],
                    filename=raw_attachment["filename"],
                )
            )
        except ValueError as error:
            raise GmailMcpShapeError(f"Gmail MCP {label} attachment has invalid values") from error
    try:
        return GmailMcpMessageV1.model_validate(
            {
                "message_id": value["id"],
                "snippet": value.get("snippet"),
                "subject": value.get("subject"),
                "sender": value.get("sender"),
                "to_recipients": _strings(value.get("toRecipients", []), label="recipients"),
                "cc_recipients": _strings(value.get("ccRecipients", []), label="recipients"),
                "date": value.get("date"),
                "plaintext_body": value.get("plaintextBody"),
                "html_body": value.get("htmlBody"),
                "attachment_ids": _strings(value.get("attachmentIds", []), label="attachment IDs"),
                "attachments": tuple(attachments),
                "label_ids": _strings(value.get("labelIds", []), label="label IDs"),
            },
            strict=True,
        )
    except ValueError as error:
        raise GmailMcpShapeError(f"Gmail MCP {label} message has invalid values") from error


def _strings(value: object, *, label: str) -> tuple[str, ...]:
    if type(value) is not list or any(type(item) is not str for item in value):
        raise GmailMcpShapeError(f"Gmail MCP {label} are malformed")
    return tuple(cast(list[str], value))


def _cursor(value: object, *, label: str) -> str | None:
    if value is None:
        return None
    if type(value) is not str or not value:
        raise GmailMcpShapeError(f"Gmail MCP {label} has invalid cursor")
    return value


__all__ = ["GmailMcpIngestionV1", "GmailMcpShapeError"]
