from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue, ValidationError

from fyralis.connectors.gmail import (
    GMAIL_MCP_TOOLS,
    GMAIL_READONLY_SCOPE,
    GmailAcquisitionLimitsV1,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    GmailMcpIngestionV1,
    GmailMcpInstallationAuthorityV1,
    GmailMcpRunResultV1,
    GmailMcpShapeError,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
)
from fyralis.foundation import PrincipalId

NOW = datetime(2026, 11, 4, 9, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "gmail" / "mcp_v1"


def _fixture(name: str) -> JsonValue:
    return cast(JsonValue, json.loads((FIXTURES / name).read_bytes()))


def _tool(
    name: str, properties: dict[str, JsonValue], required: tuple[str, ...] = ()
) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
        annotations={
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
            "readOnlyHint": True,
        },
    )


def _catalog(*, get_thread_required: tuple[str, ...] = ("threadId",)) -> McpToolCatalogV1:
    format_schema: dict[str, JsonValue] = {
        "type": "string",
        "enum": [
            "MESSAGE_FORMAT_UNSPECIFIED",
            "MINIMAL",
            "FULL_CONTENT",
            "METADATA_ONLY",
            "PLAIN_TEXT",
            "RAW",
        ],
    }
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="gmailmcp.googleapis.com",
        server_version="fixture-1",
        tools=(
            _tool(
                "get_message",
                {"messageFormat": format_schema, "messageId": {"type": "string"}},
                ("messageId",),
            ),
            _tool(
                "get_thread",
                {"messageFormat": format_schema, "threadId": {"type": "string"}},
                get_thread_required,
            ),
            _tool(
                "list_labels",
                {},
            ),
            _tool(
                "search_threads",
                {
                    "includeTrash": {"type": "boolean"},
                    "pageSize": {"type": "integer"},
                    "pageToken": {"type": "string"},
                    "query": {"type": "string"},
                    "view": {"type": "string"},
                },
            ),
        ),
    )


def _source(**changes: object) -> GmailInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "gmail:synthetic",
        "connector_installation_id": "gmail-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GMAIL_ACCESS_TOKEN"
        ),
        "authorization_mode": GmailAuthorizationModeV1.USER_OAUTH,
        "granted_scopes": (GMAIL_READONLY_SCOPE,),
        "selected_mailboxes": (
            GmailMailboxV1(
                email_address="operator@example.invalid",
                owner_principal_id=PrincipalId("principal:operator"),
            ),
        ),
        "query": None,
        "label_ids": (),
        "limits": GmailAcquisitionLimitsV1(
            page_size=10,
            max_pages=10,
            max_messages=100,
            max_requests=100,
        ),
    }
    values.update(changes)
    return GmailInstallationConfigV1.model_validate(values, strict=True)


def _authority(
    *,
    catalog: McpToolCatalogV1 | None = None,
    source: GmailInstallationConfigV1 | None = None,
    mailbox: str = "operator@example.invalid",
    principal: PrincipalId | None = None,
    tools: tuple[str, ...] = GMAIL_MCP_TOOLS,
) -> GmailMcpInstallationAuthorityV1:
    source = source or _source()
    catalog = catalog or _catalog()
    principal = principal or PrincipalId("principal:operator")
    return GmailMcpInstallationAuthorityV1(
        source=source,
        mcp=McpInstallationAuthorityV1(
            enabled=source.enabled,
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            installation_generation=source.installation_generation,
            source_type="gmail",
            protocol_mode="modern",
            server_url="https://gmailmcp.googleapis.com/mcp/v1",
            credential_reference="secret://environment/FYRALIS_GMAIL_MCP_TOKEN",
            allowed_tool_names=tools,
            expected_tool_profile_digest=catalog.profile_digest(GMAIL_MCP_TOOLS),
            max_result_bytes=64_000,
        ),
        verified_mailbox_address=mailbox,
        verified_owner_principal_id=principal,
    )


class _Client:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        *,
        after_execute: Callable[[str], None] | None = None,
    ) -> None:
        self.catalog = catalog
        self.discover_calls = 0
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.overrides: dict[str, JsonValue] = {}
        self.after_execute = after_execute

    async def discover(self) -> McpToolCatalogV1:
        self.discover_calls += 1
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        structured: JsonValue | None = self.overrides.get(tool_name)
        if structured is None:
            fixture = {
                "list_labels": "labels_page.json",
                "search_threads": "search_threads_page.json",
                "get_thread": "thread.json",
                "get_message": "message.json",
            }[tool_name]
            structured = _fixture(fixture)
        execution = McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Gmail fixture"}],
                "isError": False,
                "structuredContent": structured,
            },
            derived_structured_content=structured,
        )
        if self.after_execute is not None:
            self.after_execute(tool_name)
        return execution


def _run(
    authority: GmailMcpInstallationAuthorityV1,
    client: _Client,
    *,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
    current_authority: Callable[[], GmailMcpInstallationAuthorityV1] | None = None,
) -> tuple[GmailMcpRunResultV1, InMemoryRawObjectStore, InMemoryRawBroker]:
    objects = objects or InMemoryRawObjectStore()
    broker = broker or InMemoryRawBroker()
    result = asyncio.run(
        GmailMcpIngestionV1(
            authority,
            client,
            current_authority=current_authority or (lambda: authority),
            objects=objects,
            broker=broker,
        ).ingest(observed_at=NOW)
    )
    return result, objects, broker


def test_gmail_mcp_custodies_exact_read_cycle_without_claiming_lifecycle_completeness() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    result, objects, broker = _run(authority, _Client(catalog))

    assert result.manifest.verified_mailbox_address == "operator@example.invalid"
    assert result.manifest.verified_owner_principal_id == "principal:operator"
    assert result.manifest.query_exhausted is True
    assert result.manifest.lifecycle_complete is False
    assert result.manifest.thread_ids == ("thread-001",)
    assert result.manifest.message_ids == ("message-001",)
    assert [name for name, _ in result.call_receipts] == [
        "list_labels",
        "search_threads",
        "get_thread",
        "get_message",
    ]
    assert objects.write_count == 4
    assert broker.publish_count == 4
    assert result.messages[0].plaintext_body == "Synthetic launch decision."

    receipt = result.call_receipts[-1][1]
    replayed = deserialize_mcp_exchange_v1(objects.read(receipt.custody.object_receipt.object_key))
    assert replayed.tool_definition.name == "get_message"
    assert replayed.result["structuredContent"] == _fixture("message.json")


def test_gmail_mcp_authority_binds_exact_mailbox_principal_generation_and_read_tools() -> None:
    catalog = _catalog()
    source = _source()

    with pytest.raises(ValidationError, match="mailbox"):
        _authority(catalog=catalog, source=source, mailbox="other@example.invalid")
    with pytest.raises(ValidationError, match="principal"):
        _authority(
            catalog=catalog,
            source=source,
            principal=PrincipalId("principal:other"),
        )
    with pytest.raises(ValidationError, match="read-only tool set"):
        _authority(catalog=catalog, source=source, tools=(*GMAIL_MCP_TOOLS, "create_draft"))
    with pytest.raises(ValidationError, match="spam-and-trash"):
        _authority(catalog=catalog, source=_source(include_spam_trash=True))
    label_authority = _authority(
        catalog=catalog,
        source=_source(label_ids=("Label_Atlas",)),
    )
    assert label_authority.source.label_ids == ("Label_Atlas",)

    values = source.model_dump(mode="python")
    values["authorization_mode"] = GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
    values["selected_mailboxes"] = (
        *source.selected_mailboxes,
        GmailMailboxV1(
            email_address="second@example.invalid",
            owner_principal_id=PrincipalId("principal:second"),
        ),
    )
    domain_source = GmailInstallationConfigV1.model_validate(values, strict=True)
    with pytest.raises(ValidationError, match="user OAuth"):
        _authority(catalog=catalog, source=domain_source)

    mcp = _authority(catalog=catalog).mcp.model_copy(update={"installation_generation": 4})
    with pytest.raises(ValidationError, match="authority"):
        GmailMcpInstallationAuthorityV1(
            source=source,
            mcp=mcp,
            verified_mailbox_address="operator@example.invalid",
            verified_owner_principal_id=PrincipalId("principal:operator"),
        )


def test_gmail_mcp_rejects_thread_query_that_can_include_excluded_messages() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    search = _fixture("search_threads_page.json")
    assert isinstance(search, dict)
    threads = search["threads"]
    assert isinstance(threads, list)
    thread = threads[0]
    assert isinstance(thread, dict)
    messages = thread["messages"]
    assert isinstance(messages, list)
    messages.append(
        {
            "ccRecipients": [],
            "date": "2026-11-03",
            "id": "message-not-matching-query",
            "labelIds": ["INBOX"],
            "sender": "other@example.invalid",
            "snippet": "This message did not match the requested sender.",
            "subject": "Different subject",
            "toRecipients": ["operator@example.invalid"],
        }
    )
    client.overrides["search_threads"] = search

    with pytest.raises(ValidationError, match="arbitrary thread query"):
        _authority(catalog=catalog, source=_source(query="from:sender@example.invalid"))
    assert client.discover_calls == 0
    assert client.calls == []


def test_gmail_mcp_uses_trusted_label_selection_and_excludes_other_thread_messages() -> None:
    catalog = _catalog()
    source = _source(label_ids=("Label_Atlas",))
    authority = _authority(catalog=catalog, source=source)
    client = _Client(catalog)
    labels = _fixture("labels_page.json")
    assert isinstance(labels, dict)
    label_items = labels["labels"]
    assert isinstance(label_items, list)
    label = label_items[0]
    assert isinstance(label, dict)
    label["name"] = "Fyralis-Qualification"
    client.overrides["list_labels"] = labels

    for fixture_name in ("search_threads_page.json", "thread.json"):
        value = _fixture(fixture_name)
        assert isinstance(value, dict)
        thread = value["threads"][0] if "threads" in value else value
        assert isinstance(thread, dict)
        messages = thread["messages"]
        assert isinstance(messages, list)
        selected = messages[0]
        assert isinstance(selected, dict)
        selected["labelIds"] = ["INBOX", "Label_Atlas"]
        messages.append(
            {
                "attachmentIds": [],
                "attachments": [],
                "ccRecipients": [],
                "date": "2026-11-03",
                "htmlBody": None,
                "id": "message-outside-label",
                "labelIds": ["INBOX"],
                "plaintextBody": "Same thread, outside selected label.",
                "sender": "other@example.invalid",
                "snippet": "Outside selected label.",
                "subject": "Different message",
                "toRecipients": ["operator@example.invalid"],
            }
        )
        client.overrides[
            "search_threads" if fixture_name == "search_threads_page.json" else "get_thread"
        ] = value

    message = _fixture("message.json")
    assert isinstance(message, dict)
    message["labelIds"] = ["INBOX", "Label_Atlas"]
    client.overrides["get_message"] = message

    result, _, _ = _run(authority, client)

    assert result.manifest.selected_label_ids == ("Label_Atlas",)
    assert result.manifest.search_query == 'label:"Fyralis-Qualification"'
    assert result.manifest.message_ids == ("message-001",)
    assert result.threads[0].messages == (result.messages[0],)
    assert client.calls[1] == (
        "search_threads",
        {
            "includeTrash": False,
            "pageSize": 10,
            "query": 'label:"Fyralis-Qualification"',
            "view": "THREAD_VIEW_MINIMAL",
        },
    )
    assert [name for name, _ in client.calls].count("get_message") == 1


def test_gmail_mcp_rejects_missing_selected_label_before_search() -> None:
    catalog = _catalog()
    authority = _authority(
        catalog=catalog,
        source=_source(label_ids=("Label_Missing",)),
    )
    client = _Client(catalog)

    with pytest.raises(GmailMcpShapeError, match="selected label is not visible"):
        _run(authority, client)

    assert [name for name, _ in client.calls] == ["list_labels"]


def test_gmail_mcp_rejects_selected_label_that_cannot_form_a_trusted_query() -> None:
    catalog = _catalog()
    authority = _authority(
        catalog=catalog,
        source=_source(label_ids=("Label_Atlas",)),
    )
    client = _Client(catalog)
    labels = _fixture("labels_page.json")
    assert isinstance(labels, dict)
    label = labels["labels"][0]
    assert isinstance(label, dict)
    label["name"] = 'Atlas" OR from:other@example.invalid'
    client.overrides["list_labels"] = labels

    with pytest.raises(GmailMcpShapeError, match="cannot form a trusted query"):
        _run(authority, client)

    assert [name for name, _ in client.calls] == ["list_labels"]


@pytest.mark.parametrize("change", ["disable", "generation", "scope"])
def test_gmail_mcp_rechecks_current_authority_before_custody_and_further_reads(
    change: str,
) -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    current = authority

    def change_during_search(tool_name: str) -> None:
        nonlocal current
        if tool_name != "search_threads":
            return
        if change == "disable":
            current = authority.model_copy(
                update={
                    "source": authority.source.model_copy(update={"enabled": False}),
                    "mcp": authority.mcp.model_copy(update={"enabled": False}),
                }
            )
        elif change == "generation":
            current = authority.model_copy(
                update={
                    "source": authority.source.model_copy(update={"installation_generation": 4}),
                    "mcp": authority.mcp.model_copy(update={"installation_generation": 4}),
                }
            )
        else:
            current = authority.model_copy(
                update={
                    "source": authority.source.model_copy(
                        update={
                            "limits": authority.source.limits.model_copy(update={"max_messages": 1})
                        }
                    )
                }
            )

    client = _Client(catalog, after_execute=change_during_search)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(McpIngestionError, match="authority changed"):
        _run(
            authority,
            client,
            objects=objects,
            broker=broker,
            current_authority=lambda: current,
        )
    assert [name for name, _ in client.calls] == ["list_labels", "search_threads"]
    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_gmail_mcp_ingestion_instance_is_single_use() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    client = _Client(catalog)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    ingestion = GmailMcpIngestionV1(
        authority,
        client,
        current_authority=lambda: authority,
        objects=objects,
        broker=broker,
    )

    asyncio.run(ingestion.ingest(observed_at=NOW))
    with pytest.raises(McpIngestionError, match="single-use"):
        asyncio.run(ingestion.ingest(observed_at=NOW))
    assert client.discover_calls == 1
    assert len(client.calls) == 4
    assert objects.write_count == 4
    assert broker.publish_count == 4


def test_gmail_mcp_rejects_disabled_authority_before_client_io() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog, source=_source(enabled=False))
    client = _Client(catalog)

    with pytest.raises(ValueError, match="enabled authority"):
        GmailMcpIngestionV1(
            authority,
            client,
            current_authority=lambda: authority,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert client.calls == []


def test_gmail_mcp_rejects_selected_schema_drift_before_source_calls() -> None:
    approved = _catalog()
    changed = _catalog(get_thread_required=("threadId", "messageFormat"))
    client = _Client(changed)

    with pytest.raises(McpIngestionError, match="profile changed"):
        _run(_authority(catalog=approved), client)
    assert client.calls == []


def test_gmail_mcp_rejects_unusable_label_continuation_and_repeated_thread_cursor() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.overrides["list_labels"] = {
        "labels": [],
        "nextPageToken": "label-page-2",
    }

    with pytest.raises(GmailMcpShapeError, match="unusable continuation"):
        _run(_authority(catalog=catalog), client)
    assert client.calls == [("list_labels", {})]

    repeated_threads = _Client(catalog)
    search = _fixture("search_threads_page.json")
    assert isinstance(search, dict)
    search["threads"] = []
    search["nextPageToken"] = "same"
    repeated_threads.overrides["search_threads"] = search
    with pytest.raises(GmailMcpShapeError, match="repeated a thread cursor"):
        _run(_authority(catalog=catalog), repeated_threads)


def test_gmail_mcp_rejects_repeated_label_and_thread_identities() -> None:
    catalog = _catalog()
    repeated_labels = _Client(catalog)
    labels = _fixture("labels_page.json")
    assert isinstance(labels, dict)
    label_items = labels["labels"]
    assert isinstance(label_items, list)
    label_items.append(dict(cast(dict[str, object], label_items[0])))
    repeated_labels.overrides["list_labels"] = labels
    with pytest.raises(GmailMcpShapeError, match="repeated a label identity"):
        _run(_authority(catalog=catalog), repeated_labels)

    repeated_threads = _Client(catalog)
    search = _fixture("search_threads_page.json")
    assert isinstance(search, dict)
    thread_items = search["threads"]
    assert isinstance(thread_items, list)
    thread_items.append(dict(cast(dict[str, object], thread_items[0])))
    repeated_threads.overrides["search_threads"] = search
    with pytest.raises(GmailMcpShapeError, match="repeated a thread identity"):
        _run(_authority(catalog=catalog), repeated_threads)


def test_gmail_mcp_preserves_malformed_exchange_before_failing_parse() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.overrides["search_threads"] = {"items": []}
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GmailMcpShapeError, match="thread search"):
        _run(_authority(catalog=catalog), client, objects=objects, broker=broker)
    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_gmail_mcp_rejects_text_only_and_out_of_scope_results_after_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def text_only(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name == "list_labels":
            return execution.model_copy(
                update={
                    "result": {
                        "content": [{"type": "text", "text": '{"labels": []}'}],
                        "isError": False,
                    },
                    "derived_structured_content": {"labels": []},
                }
            )
        return execution

    client.execute = text_only  # type: ignore[method-assign]
    with pytest.raises(GmailMcpShapeError, match="exact structured result"):
        _run(_authority(catalog=catalog), client)

    escaped = _Client(catalog)
    wrong_thread = _fixture("thread.json")
    assert isinstance(wrong_thread, dict)
    wrong_thread["id"] = "thread-outside-search"
    escaped.overrides["get_thread"] = wrong_thread
    with pytest.raises(GmailMcpShapeError, match="thread identity changed"):
        _run(_authority(catalog=catalog), escaped)


def test_gmail_mcp_exact_replay_is_idempotent_and_content_change_conflicts() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    _run(authority, _Client(catalog), objects=objects, broker=broker)
    _run(authority, _Client(catalog), objects=objects, broker=broker)
    assert objects.write_count == 4
    assert broker.publish_count == 4

    changed = _Client(catalog)
    message = _fixture("message.json")
    assert isinstance(message, dict)
    message["subject"] = "Conflicting subject"
    changed.overrides["get_message"] = message
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        _run(authority, changed, objects=objects, broker=broker)


@pytest.mark.parametrize("status", ["401", "403", "429", "timeout"])
def test_gmail_mcp_transport_failures_remain_credential_and_payload_free(status: str) -> None:
    catalog = _catalog()
    client = _Client(catalog)

    async def failed(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        del tool_name, arguments
        raise McpIngestionError(f"Gmail MCP request failed safely ({status})")

    client.execute = failed  # type: ignore[method-assign]
    with pytest.raises(McpIngestionError) as caught:
        _run(_authority(catalog=catalog), client)
    rendered = str(caught.value)
    assert "synthetic-secret" not in rendered
    assert "Synthetic launch decision" not in rendered


def test_gmail_mcp_enforces_page_message_request_and_result_byte_bounds() -> None:
    catalog = _catalog()

    page_client = _Client(catalog)
    page_client.overrides["list_labels"] = {"labels": [], "nextPageToken": "page-2"}
    with pytest.raises(McpIngestionError, match="unusable continuation"):
        _run(
            _authority(
                catalog=catalog,
                source=_source(
                    limits=GmailAcquisitionLimitsV1(
                        page_size=10, max_pages=1, max_messages=100, max_requests=100
                    )
                ),
            ),
            page_client,
        )

    message_client = _Client(catalog)
    search = _fixture("search_threads_page.json")
    thread = _fixture("thread.json")
    assert isinstance(search, dict) and isinstance(thread, dict)
    search_threads = search["threads"]
    assert isinstance(search_threads, list)
    search_thread = search_threads[0]
    assert isinstance(search_thread, dict)
    search_messages = search_thread["messages"]
    assert isinstance(search_messages, list)
    first_search_message = search_messages[0]
    assert isinstance(first_search_message, dict)
    search_message = dict(first_search_message)
    search_message["id"] = "message-002"
    search_messages.append(search_message)
    thread_messages = thread["messages"]
    assert isinstance(thread_messages, list)
    first_thread_message = thread_messages[0]
    assert isinstance(first_thread_message, dict)
    thread_message = dict(first_thread_message)
    thread_message["id"] = "message-002"
    thread_messages.append(thread_message)
    message_client.overrides["search_threads"] = search
    message_client.overrides["get_thread"] = thread
    with pytest.raises(McpIngestionError, match="message bound"):
        _run(
            _authority(
                catalog=catalog,
                source=_source(
                    limits=GmailAcquisitionLimitsV1(
                        page_size=10, max_pages=10, max_messages=1, max_requests=100
                    )
                ),
            ),
            message_client,
        )

    request_client = _Client(catalog)
    with pytest.raises(McpIngestionError, match="request bound"):
        _run(
            _authority(
                catalog=catalog,
                source=_source(
                    limits=GmailAcquisitionLimitsV1(
                        page_size=10, max_pages=10, max_messages=100, max_requests=2
                    )
                ),
            ),
            request_client,
        )

    byte_authority = _authority(catalog=catalog)
    byte_authority = byte_authority.model_copy(
        update={"mcp": byte_authority.mcp.model_copy(update={"max_result_bytes": 1024})}
    )
    huge = _Client(catalog)
    huge.overrides["list_labels"] = {
        "labels": [
            {
                "labelId": "Label_Huge",
                "name": "x" * 2_000,
                "threadsTotal": 0,
                "threadsUnread": 0,
            }
        ]
    }
    with pytest.raises(McpIngestionError, match="byte bound"):
        _run(byte_authority, huge)
