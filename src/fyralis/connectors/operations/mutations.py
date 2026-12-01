"""Additional native mutations with fixed inputs, preflight and independent readback."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Any, cast
from urllib.parse import quote

from pydantic import Field, model_validator

from fyralis.connectors.operations.company import (
    IssueInput,
    OperationalHttpClient,
    ProviderRecord,
    SlackMessageInput,
    _resolver,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import confirmed_readback


class IssueEdit(IssueInput):
    expected_updated: str = Field(min_length=1, max_length=100)
    summary: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=20_000)

    @model_validator(mode="after")
    def change(self) -> "IssueEdit":
        if self.summary is None and self.description is None:
            raise ValueError("Provide a summary or description change")
        return self


class IssueTransition(IssueInput):
    transition_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    expected_status_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]
    target_status_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]


class IssueAssign(IssueInput):
    expected_updated: str = Field(min_length=1, max_length=100)
    account_id: str = Field(min_length=1, max_length=200)


class MessageEdit(SlackMessageInput):
    message_ts: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+$")]
    expected_text: str = Field(max_length=20_000)


def jira_mutation_bindings(
    connection_id: str,
    client: OperationalHttpClient,
    labels: Mapping[str, AccessLabel],
    *,
    assignees: Mapping[str, AccessLabel] | None = None,
) -> tuple[ToolBinding, ...]:
    people = dict(assignees or {})

    def issue(resource: str, fields: str) -> dict[str, Any]:
        result = client.get(
            "/rest/api/3/issue/" + quote(resource, safe=""), query={"fields": fields}
        ).payload
        if result.get("id") != resource or not isinstance(result.get("fields"), dict):
            raise ValueError("Issue readback identity or fields missing")
        return result

    def record(resource: str, payload: dict[str, Any]) -> ProviderRecord:
        return ProviderRecord(
            resource_id=resource,
            native_id=resource,
            content_json=canonical_json(payload),
            complete=True,
        )

    def updates(args: IssueEdit) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        if args.summary is not None:
            fields["summary"] = args.summary
        if args.description is not None:
            fields["description"] = {
                "type": "doc",
                "version": 1,
                "content": [
                    {"type": "paragraph", "content": [{"type": "text", "text": args.description}]}
                ],
            }
        return fields

    def confirm_edit(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(IssueEdit, value)
        payload = issue(args.resource_id, "summary,description,updated")
        if any(payload["fields"].get(key) != val for key, val in updates(args).items()):
            raise ValueError("Edited fields do not match independent readback")
        return record(args.resource_id, payload)

    def edit(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueEdit, value)
        if issue(args.resource_id, "updated")["fields"].get("updated") != args.expected_updated:
            raise ToolRejected(
                "revision_conflict",
                "Read the current issue and correct expected_updated.",
                fields=("expected_updated",),
            )
        context.check_dispatch()
        client.put_json("/rest/api/3/issue/" + args.resource_id, {"fields": updates(args)})
        ack = canonical_json({"native_id": args.resource_id})
        context.acknowledge(ack)
        confirmed = confirm_edit(replace(context, acknowledgment_json=ack), value)
        assert confirmed is not None
        return confirmed

    def confirm_transition(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(IssueTransition, value)
        payload = issue(args.resource_id, "status,updated")
        if payload["fields"].get("status", {}).get("id") != args.target_status_id:
            raise ValueError("Transition target was not independently confirmed")
        return record(args.resource_id, payload)

    def transition(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueTransition, value)
        prefix = "/rest/api/3/issue/" + args.resource_id
        status = issue(args.resource_id, "status")["fields"].get("status", {}).get("id")
        if status != args.expected_status_id:
            raise ToolRejected(
                "status_changed", "Read the current status and available transitions."
            )
        choices = client.get(prefix + "/transitions").payload.get("transitions")
        if not isinstance(choices, list) or not any(
            isinstance(c, dict)
            and c.get("id") == args.transition_id
            and c.get("to", {}).get("id") == args.target_status_id
            for c in choices
        ):
            raise ToolRejected(
                "invalid_transition",
                "Choose a currently available transition and its exact target.",
                fields=("transition_id", "target_status_id"),
            )
        context.check_dispatch()
        client.post_json(prefix + "/transitions", {"transition": {"id": args.transition_id}})
        ack = canonical_json({"native_id": args.resource_id})
        context.acknowledge(ack)
        confirmed = confirm_transition(replace(context, acknowledgment_json=ack), value)
        assert confirmed is not None
        return confirmed

    def resolve_assignment(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        args = cast(IssueAssign, value)
        if args.account_id not in people:
            raise ToolRejected(
                "assignee_not_installed", "Choose an installed permitted account ID."
            )
        return (
            *_resolver(connection_id, labels, write=True)(context, value),
            ToolResource(
                connection_id=connection_id,
                resource_id="account:" + args.account_id,
                role="destination",
                label=people[args.account_id],
            ),
        )

    def confirm_assignment(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(IssueAssign, value)
        payload = issue(args.resource_id, "assignee,updated")
        if (payload["fields"].get("assignee") or {}).get("accountId") != args.account_id:
            raise ValueError("Assignment was not independently confirmed")
        return record(args.resource_id, payload)

    def assign(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueAssign, value)
        if issue(args.resource_id, "updated")["fields"].get("updated") != args.expected_updated:
            raise ToolRejected("revision_conflict", "Read the current issue before assignment.")
        context.check_dispatch()
        client.put_json(
            "/rest/api/3/issue/" + args.resource_id + "/assignee", {"accountId": args.account_id}
        )
        ack = canonical_json({"native_id": args.resource_id})
        context.acknowledge(ack)
        confirmed = confirm_assignment(replace(context, acknowledgment_json=ack), value)
        assert confirmed is not None
        return confirmed

    def metadata(context: ToolContext, value: Contract) -> ProviderRecord:
        resource = cast(IssueInput, value).resource_id
        payload = client.get("/rest/api/3/issue/" + resource + "/editmeta").payload
        if not isinstance(payload.get("fields"), dict):
            raise ValueError("Field metadata missing")
        return record(resource, payload)

    result = [
        ToolBinding(
            ToolRef(tool_id="jira.fields.read", version=1),
            "Read current editable fields",
            "read",
            connection_id,
            IssueInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            metadata,
        )
    ]
    for name, description, model, invoke, confirm, resolve in (
        (
            "jira.issue.edit",
            "Edit summary/description with preflight and readback",
            IssueEdit,
            edit,
            confirm_edit,
            _resolver(connection_id, labels, write=True),
        ),
        (
            "jira.issue.transition",
            "Perform an available status transition and verify",
            IssueTransition,
            transition,
            confirm_transition,
            _resolver(connection_id, labels, write=True),
        ),
        (
            "jira.issue.assign",
            "Assign to an installed permitted account and verify",
            IssueAssign,
            assign,
            confirm_assignment,
            resolve_assignment,
        ),
    ):
        result.append(
            ToolBinding(
                ToolRef(tool_id=name, version=1),
                description,
                "write",
                connection_id,
                model,
                ProviderRecord,
                resolve,
                invoke,
                confirmed_readback(confirm),
            )
        )
    return tuple(result)


def slack_edit_binding(
    connection_id: str, client: OperationalHttpClient, labels: Mapping[str, AccessLabel]
) -> ToolBinding:
    def read(args: MessageEdit) -> dict[str, Any]:
        route = "/api/conversations.replies" if args.thread_ts else "/api/conversations.history"
        query: dict[str, str | int] = {
            "channel": args.resource_id,
            "oldest": args.message_ts,
            "inclusive": "true",
            "limit": 100,
        }
        if args.thread_ts:
            query["ts"] = args.thread_ts
        else:
            query["latest"] = args.message_ts
        payload = client.get(route, query=query).payload
        if payload.get("ok") is not True:
            raise ValueError("Slack readback was not successful")
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ValueError("Slack message page is missing")
        found = [m for m in messages if isinstance(m, dict) and m.get("ts") == args.message_ts]
        if len(found) != 1:
            raise ValueError("Exact message could not be found")
        return cast(dict[str, Any], found[0])

    def confirm(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(MessageEdit, value)
        payload = read(args)
        if payload.get("text") != args.text:
            raise ValueError("Message edit could not be confirmed")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.message_ts,
            content_json=canonical_json(payload),
            complete=True,
        )

    def edit(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(MessageEdit, value)
        if read(args).get("text") != args.expected_text:
            raise ToolRejected(
                "message_changed", "Read the current message and correct expected_text."
            )
        context.check_dispatch()
        posted = client.post_json(
            "/api/chat.update",
            {
                "channel": args.resource_id,
                "ts": args.message_ts,
                "text": args.text,
                "parse": "none",
                "link_names": False,
            },
        ).payload
        if (
            posted.get("ok") is not True
            or posted.get("channel") != args.resource_id
            or posted.get("ts") != args.message_ts
        ):
            raise ValueError("Slack edit acknowledgment identity missing")
        ack = canonical_json({"native_id": args.message_ts})
        context.acknowledge(ack)
        confirmed = confirm(replace(context, acknowledgment_json=ack), value)
        assert confirmed is not None
        return confirmed

    return ToolBinding(
        ToolRef(tool_id="slack.message.edit", version=1),
        "Edit an exact message with preflight and readback",
        "write",
        connection_id,
        MessageEdit,
        ProviderRecord,
        _resolver(connection_id, labels, write=True),
        edit,
        confirmed_readback(confirm),
    )
