"""Account-scoped native observations for Alpen's Work catalog."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Protocol, cast
from urllib.parse import quote

from pydantic import Field, JsonValue, SecretStr

from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.operations.mcp import mcp_installation_ref, mcp_resource_id
from fyralis.connectors.operations.read_feedback import with_source_read_feedback
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)


class ScopedRead(Contract):
    resource_id: Annotated[str, Field(min_length=1, max_length=200)]


class Observation(ScopedRead):
    native_id: str
    complete: bool = True
    record: dict[str, JsonValue]


class InstalledResource(Contract):
    native_id: Annotated[str, Field(min_length=1, max_length=200)]
    parent: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    selection: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    access: AccessLabel


@dataclass(frozen=True)
class ReadOperation:
    name: str
    provider: str
    description: str
    path: str
    identity: str | None
    fields: tuple[str, ...]
    query: tuple[tuple[str, str | int], ...] = ()
    unwrap: tuple[str, ...] = ()
    parent: bool = False
    selection: bool = False
    recheck_before_write: bool = False


OPERATIONS = {
    op.name: op
    for op in (
        ReadOperation(
            "notion.page.read",
            "notion",
            "Read the authorized Notion page properties and edit time.",
            "/v1/pages/{id}",
            "id",
            ("properties", "last_edited_time", "archived", "url"),
        ),
        ReadOperation(
            "fireflies.transcript.read",
            "fireflies",
            "Read the authorized Fireflies transcript summary.",
            "/graphql",
            "id",
            ("title", "date", "summary"),
            unwrap=("data", "transcript"),
        ),
        ReadOperation(
            "gmail.message.read",
            "gmail",
            "Read the authorized Gmail message metadata and snippet.",
            "/gmail/v1/users/me/messages/{id}",
            "id",
            ("threadId", "snippet", "payload", "internalDate"),
            query=(("format", "metadata"),),
        ),
        ReadOperation(
            "calendar.event.read",
            "calendar",
            "Read the authorized Google Calendar event and its status.",
            "/calendar/v3/calendars/{parent}/events/{id}",
            "id",
            ("summary", "status", "start", "end", "updated"),
            parent=True,
            recheck_before_write=True,
        ),
        ReadOperation(
            "drive.file.read",
            "drive",
            "Read the authorized Drive file identity, parent and latest revision.",
            "/drive/v3/files/{id}",
            "id",
            ("name", "mimeType", "parents", "modifiedTime", "version", "headRevisionId", "trashed"),
            query=(
                ("fields", "id,name,mimeType,parents,modifiedTime,version,headRevisionId,trashed"),
                ("supportsAllDrives", "true"),
            ),
            recheck_before_write=True,
        ),
        ReadOperation(
            "docs.document.read",
            "docs",
            "Read the authorized Google document body and revision.",
            "/v1/documents/{id}",
            "documentId",
            ("title", "revisionId", "body"),
        ),
        ReadOperation(
            "sheets.range.read",
            "sheets",
            "Read one configured range from the authorized spreadsheet.",
            "/v4/spreadsheets/{id}/values/{selection}",
            "range",
            ("range", "majorDimension", "values"),
            query=(("valueRenderOption", "UNFORMATTED_VALUE"),),
            selection=True,
            recheck_before_write=True,
        ),
        ReadOperation(
            "meet.transcript.entry.read",
            "meet",
            "Read an exact authorized Google Meet transcript entry.",
            "/v2/{parent}/entries/{id}",
            "name",
            ("text", "participant", "startTime", "endTime"),
            parent=True,
        ),
        ReadOperation(
            "telegram.chat.read",
            "telegram",
            "Read metadata for the authorized Telegram group.",
            "/bot{secret}/getChat",
            "id",
            ("title", "type", "description"),
            unwrap=("result",),
        ),
        ReadOperation(
            "mercury.transaction.read",
            "mercury",
            "Read the status and amount of an authorized Mercury transaction.",
            "/api/v1/transaction/{id}",
            "id",
            ("accountId", "status", "amount", "currency", "postedAt"),
        ),
        ReadOperation(
            "brex.expense.read",
            "brex",
            "Read an authorized Brex expense status and recorded amount.",
            "/v1/expenses/{id}",
            "id",
            ("payment_status", "status", "amount", "expense_type"),
        ),
        ReadOperation(
            "ramp.transaction.read",
            "ramp",
            "Read an authorized Ramp card transaction and its status.",
            "/developer/v1/transactions/{id}",
            "id",
            ("state", "amount", "currency_code", "merchant_name"),
        ),
        ReadOperation(
            "gusto.payroll.read",
            "gusto",
            "Read an authorized payroll run status without employee-level details.",
            "/v1/companies/{parent}/payrolls/{id}",
            "payroll_uuid",
            ("processed", "calculated_at", "pay_period", "payroll_deadline"),
            parent=True,
        ),
        ReadOperation(
            "deel.contract.read",
            "deel",
            "Read the status of an authorized Deel contract.",
            "/rest/contracts/{id}",
            "id",
            ("status", "type", "title"),
            unwrap=("data",),
        ),
        ReadOperation(
            "cloudwatch.alarm.read",
            "cloudwatch",
            "Read the state of one named AWS CloudWatch alarm.",
            "",
            "AlarmName",
            ("StateValue", "StateUpdatedTimestamp", "AlarmArn"),
            recheck_before_write=True,
        ),
        ReadOperation(
            "grafana.dashboard.read",
            "grafana",
            "Read an authorized Grafana dashboard title and revision.",
            "/api/dashboards/uid/{id}",
            "uid",
            ("title", "version", "tags"),
            unwrap=("dashboard",),
        ),
        ReadOperation(
            "miro.board.read",
            "miro",
            "Read the identity, description and revision time of an authorized Miro board.",
            "/v2/boards/{id}",
            "id",
            ("name", "description", "modifiedAt", "viewLink"),
        ),
        ReadOperation(
            "figma.file.read",
            "figma",
            "Read an authorized Figma file title and revision.",
            "/v1/files/{id}",
            None,
            ("name", "version", "lastModified"),
            query=(("depth", 1),),
        ),
        ReadOperation(
            "docusign.envelope.read",
            "docusign",
            "Read the current state of an authorized DocuSign envelope.",
            "/restapi/v2.1/accounts/{parent}/envelopes/{id}",
            "envelopeId",
            ("status", "statusChangedDateTime", "completedDateTime"),
            parent=True,
            recheck_before_write=True,
        ),
        ReadOperation(
            "discord.channel.read",
            "discord",
            "Read metadata for the authorized Discord channel.",
            "/api/v10/channels/{id}",
            "id",
            ("name", "type", "topic"),
        ),
    )
}

FIREFLIES_QUERY = """query Transcript($transcriptId: String!) {
  transcript(id: $transcriptId) { id title date summary { overview action_items } }
}"""


class CloudWatch(Protocol):
    def describe_alarms(self, *, AlarmNames: list[str]) -> Mapping[str, object]: ...


def alarm_reader(client: CloudWatch) -> Callable[[InstalledResource], Mapping[str, object]]:
    def read(resource: InstalledResource) -> Mapping[str, object]:
        payload = client.describe_alarms(AlarmNames=[resource.native_id])
        metric = payload.get("MetricAlarms", ())
        composite = payload.get("CompositeAlarms", ())
        if not isinstance(metric, (list, tuple)) or not isinstance(composite, (list, tuple)):
            raise ToolRejected("record_missing", "The named CloudWatch alarm was unavailable.")
        alarms = [*metric, *composite]
        if len(alarms) != 1:
            raise ToolRejected("record_missing", "The named CloudWatch alarm was unavailable.")
        alarm = alarms[0]
        updated = alarm.get("StateUpdatedTimestamp")
        return (
            {**alarm, "StateUpdatedTimestamp": updated.isoformat()}
            if isinstance(updated, datetime)
            else alarm
        )

    return read


def http_reader(
    operation: ReadOperation,
    *,
    base_url: str,
    credential: SecretStr,
    limits: SourceHttpLimitsV1 | None = None,
) -> Callable[[InstalledResource], Mapping[str, object]]:
    """Construct a host-owned provider client from the approved endpoint and credential."""
    if operation.provider == "cloudwatch":
        raise ValueError("Use an account-scoped AWS SDK client for CloudWatch")
    secret = credential.get_secret_value()
    headers = {}
    if operation.provider == "notion":
        headers["Notion-Version"] = "2025-09-03"
    if operation.provider == "discord":
        headers["Authorization"] = f"Bot {secret}"
    if operation.provider == "telegram":
        if not secret or not all(c.isascii() and (c.isalnum() or c in "_-:") for c in secret):
            raise ValueError("Use an exact Telegram bot token")
        headers["Authorization"] = ""
    client = SourceHttpClient(
        base_url=base_url,
        credential=SourceRuntimeCredentialV1(secret=credential),
        limits=limits or SourceHttpLimitsV1(max_attempts=1),
        default_headers=headers,
    )

    def read(resource: InstalledResource) -> Mapping[str, object]:
        if operation.provider == "fireflies":
            data = client.post_json(
                operation.path,
                {
                    "query": FIREFLIES_QUERY,
                    "variables": {"transcriptId": resource.native_id},
                },
            ).payload
            if data.get("errors"):
                raise ToolRejected(
                    "provider_query_failed", "Fireflies rejected the transcript query."
                )
            return data
        parent = quote(resource.parent or "", safe="")
        if operation.provider == "meet":
            pieces = (resource.parent or "").split("/")
            if len(pieces) != 4 or pieces[0] != "conferenceRecords" or pieces[2] != "transcripts":
                raise ValueError("Use the exact Meet conference transcript resource")
            parent = "/".join(quote(part, safe="") for part in pieces)
        path = operation.path.format(
            id=quote(resource.native_id, safe=""),
            parent=parent,
            selection=quote(resource.selection or "", safe=""),
            secret=secret if operation.provider == "telegram" else "",
        )
        query = dict(operation.query)
        if operation.provider == "telegram":
            query["chat_id"] = resource.native_id
        payload = client.get(path, query=query).payload
        if operation.provider == "telegram" and payload.get("ok") is not True:
            raise ToolRejected(
                "provider_query_failed", "Telegram could not read the authorized chat."
            )
        return payload

    return read


def alpen_read_binding(
    operation: ReadOperation,
    connection: ToolConnection,
    resources: tuple[InstalledResource, ...],
    reader: Callable[[InstalledResource], Mapping[str, object]],
) -> ToolBinding:
    """Expose a fixed operation with opaque IDs for installed records only."""
    if connection.provider != operation.provider or not connection.active or not resources:
        raise ValueError("Bind an active account for the exact provider operation")
    selected = {
        mcp_resource_id(connection.connection_id, item.native_id): item for item in resources
    }
    if len(selected) != len(resources) or any(
        item.access.tenant_id != connection.tenant_id
        or (item.parent is not None) != operation.parent
        or (item.selection is not None) != operation.selection
        for item in resources
    ):
        raise ValueError(
            "Use distinct resources in this tenant and the required provider qualifiers"
        )

    def resolve(context: ToolContext, raw: Contract) -> tuple[ToolResource, ...]:
        args = ScopedRead.model_validate(raw)
        resource = selected.get(args.resource_id)
        if resource is None:
            raise ToolRejected("resource_denied", "Use an installed resource from this account.")
        return (
            ToolResource(
                connection_id=connection.connection_id,
                resource_id=args.resource_id,
                role="input",
                label=resource.access,
            ),
        )

    def invoke(context: ToolContext, raw: Contract) -> Observation:
        args = ScopedRead.model_validate(raw)
        resource = selected[args.resource_id]
        context.check_dispatch()
        data: object = reader(resource)
        for key in operation.unwrap:
            data = data.get(key) if isinstance(data, Mapping) else None
        if not isinstance(data, Mapping):
            raise ToolRejected("record_missing", "The provider returned no readable record.")
        expected = resource.native_id
        if operation.selection:
            assert resource.selection is not None
            expected = resource.selection
        if operation.provider == "meet":
            expected = f"{resource.parent}/entries/{resource.native_id}"
        if operation.identity is not None:
            observed = data.get(operation.identity)
            if (
                isinstance(observed, bool)
                or not isinstance(observed, (str, int))
                or str(observed) != expected
            ):
                raise ToolRejected(
                    "record_mismatch",
                    "The provider response did not identify the exact requested record.",
                )
        record = {
            field: cast(JsonValue, data[field]) for field in operation.fields if field in data
        }
        payload = record.get("payload")
        if operation.provider == "gmail" and isinstance(payload, dict):
            headers = payload.get("headers", [])
            projected_headers = headers if isinstance(headers, list) else []
            record["payload"] = {
                "headers": [
                    header
                    for header in projected_headers
                    if isinstance(header, dict)
                    and str(header.get("name")).lower() in {"from", "subject", "date"}
                ]
            }
        if not record or len(canonical_json(record).encode()) > 128_000:
            raise ToolRejected(
                "read_result_unavailable",
                "The authorized provider projection is empty or too large.",
            )
        return Observation(
            resource_id=args.resource_id,
            native_id=resource.native_id,
            record=record,
            complete=operation.provider != "fireflies" or isinstance(record.get("summary"), dict),
        )

    return ToolBinding(
        mcp_installation_ref(connection.connection_id, ToolRef(tool_id=operation.name, version=1)),
        operation.description,
        "read",
        connection.connection_id,
        ScopedRead,
        Observation,
        resolve,
        with_source_read_feedback(invoke),
        expected_connection=connection,
        recheck_before_write=operation.recheck_before_write,
    )
