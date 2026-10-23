"""On-demand Jira/Slack operations, separate from read-only capture clients."""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Annotated, Literal, cast
from urllib.parse import quote

from pydantic import Field

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpLimitsV1,
    SourceJsonResponseV1,
    SourceRuntimeCredentialV1,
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


class OperationalHttpClient(SourceHttpClient):
    """A distinct operational transport: never retry a possibly submitted write."""

    def __init__(
        self,
        *,
        base_url: str,
        credential: SourceRuntimeCredentialV1,
        authorization_scheme: Literal["Bearer", "Basic"] = "Bearer",
        limits: SourceHttpLimitsV1 | None = None,
    ):
        selected = (limits or SourceHttpLimitsV1()).model_copy(update={"max_attempts": 1})
        super().__init__(
            base_url=base_url,
            credential=credential,
            limits=selected,
            authorization_scheme=authorization_scheme,
        )

    def _decode_response(self, raw: bytes, status: int) -> dict[str, object]:
        if not raw and status in {201, 204}:
            return {}
        return super()._decode_response(raw, status)

    def put_json(self, path: str, payload: Mapping[str, object]) -> SourceJsonResponseV1:
        return self._request(
            "PUT",
            path,
            body=canonical_json(dict(payload)).encode(),
            extra_headers={"Content-Type": "application/json"},
        )


class IssueInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]


class IssuePageInput(IssueInput):
    start_at: Annotated[int, Field(ge=0, le=1_000_000)] = 0


class ThreadInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[CGD][A-Z0-9]{1,40}$")]
    thread_ts: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+$")]
    cursor: Annotated[str, Field(max_length=2000)] | None = None


class UserInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[UW][A-Z0-9]{1,40}$")]


class JiraCommentInput(IssueInput):
    text: Annotated[str, Field(min_length=1, max_length=20_000)]


class ChannelInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[CGD][A-Z0-9]{1,40}$")]
    cursor: Annotated[str, Field(max_length=2000)] | None = None


class SlackMessageInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[CGD][A-Z0-9]{1,40}$")]
    text: Annotated[str, Field(min_length=1, max_length=20_000)]
    thread_ts: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+$")] | None = None


class ProviderRecord(Contract):
    resource_id: str
    native_id: str
    content_json: str
    complete: bool
    next_cursor: str | None = None


def _resolver(
    connection_id: str,
    labels: Mapping[str, AccessLabel],
    *,
    write: bool,
) -> Callable[[ToolContext, Contract], tuple[ToolResource, ...]]:
    # Freeze host-selected labels; provider/model output cannot broaden resource installation.
    selected = dict(labels)

    def resolve(context: ToolContext, arguments: Contract) -> tuple[ToolResource, ...]:
        resource_id = cast(IssueInput | ChannelInput | SlackMessageInput, arguments).resource_id
        if resource_id not in selected:
            raise ToolRejected("resource_not_installed", "Select an installed native resource ID.")
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=resource_id,
                role="target" if write else "input",
                label=selected[resource_id],
            ),
        )

    return resolve


def jira_bindings(
    connection_id: str,
    client: OperationalHttpClient,
    labels: Mapping[str, AccessLabel],
) -> tuple[ToolBinding, ...]:
    """Client must have a separate operational credential and exactly one HTTP attempt."""

    def read(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueInput, value)
        payload = client.get(
            "/rest/api/3/issue/" + quote(args.resource_id, safe=""),
            query={"fields": "summary,status,assignee,description,issuelinks,attachment,updated"},
        ).payload
        if str(payload.get("id")) != args.resource_id:
            raise ValueError("Issue identity did not match the requested native ID")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.resource_id,
            content_json=canonical_json(payload),
            complete=False,
        )

    def comment(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(JiraCommentInput, value)
        body = {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": args.text}]}],
        }
        prefix = "/rest/api/3/issue/" + quote(args.resource_id, safe="") + "/comment"
        context.check_dispatch()
        posted = client.post_json(prefix, {"body": body}).payload
        native_id = posted.get("id")
        if not isinstance(native_id, str) or not native_id.isdecimal():
            raise ValueError("Comment acknowledgment has no valid native ID")
        acknowledgment = canonical_json({"native_id": native_id})
        context.acknowledge(acknowledgment)
        confirmed = reconcile_comment(replace(context, acknowledgment_json=acknowledgment), value)
        assert confirmed is not None
        return confirmed

    def reconcile_comment(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(JiraCommentInput, value)
        acknowledgment = json.loads(context.acknowledgment_json)
        native_id = acknowledgment["native_id"]
        if not isinstance(native_id, str) or not native_id.isdecimal():
            raise ValueError("Invalid stored comment identity")
        body = {
            "type": "doc",
            "version": 1,
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": args.text}]}],
        }
        prefix = "/rest/api/3/issue/" + quote(args.resource_id, safe="") + "/comment"
        context.check_dispatch()
        observed = client.get(prefix + "/" + native_id).payload
        if observed.get("id") != native_id or observed.get("body") != body:
            raise ValueError("Comment could not be confirmed")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=native_id,
            content_json=canonical_json(observed),
            complete=True,
        )

    def page(context: ToolContext, value: Contract, *, history: bool = False) -> ProviderRecord:
        args = cast(IssuePageInput, value)
        payload = client.get(
            "/rest/api/3/issue/"
            + quote(args.resource_id, safe="")
            + ("/changelog" if history else "/comment"),
            query={"startAt": args.start_at, "maxResults": 100},
        ).payload
        items = payload.get("values" if history else "comments")
        total = payload.get("total")
        start = payload.get("startAt")
        if not isinstance(items, list) or type(total) is not int or start != args.start_at:
            raise ValueError("Jira page completeness cannot be established")
        next_offset = args.start_at + len(items)
        complete = next_offset >= total
        if not complete and not items:
            raise ValueError("Jira pagination made no progress")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.resource_id,
            content_json=canonical_json(payload),
            complete=complete,
            next_cursor=None if complete else str(next_offset),
        )

    def transitions(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(IssueInput, value)
        payload = client.get(
            "/rest/api/3/issue/" + quote(args.resource_id, safe="") + "/transitions"
        ).payload
        if not isinstance(payload.get("transitions"), list):
            raise ValueError("Available transitions were not returned")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.resource_id,
            content_json=canonical_json(payload),
            complete=True,
        )

    return (
        ToolBinding(
            ToolRef(tool_id="jira.issue.read", version=1),
            "Read an installed Jira issue",
            "read",
            connection_id,
            IssueInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            read,
        ),
        ToolBinding(
            ToolRef(tool_id="jira.comment.create", version=1),
            "Add and verify a Jira comment",
            "write",
            connection_id,
            JiraCommentInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=True),
            comment,
            reconcile_comment,
        ),
        ToolBinding(
            ToolRef(tool_id="jira.comments.read", version=1),
            "Read a page of issue comments",
            "read",
            connection_id,
            IssuePageInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            page,
        ),
        ToolBinding(
            ToolRef(tool_id="jira.history.read", version=1),
            "Read a page of issue history",
            "read",
            connection_id,
            IssuePageInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            lambda c, a: page(c, a, history=True),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.transitions.read", version=1),
            "Read currently available transitions",
            "read",
            connection_id,
            IssueInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            transitions,
        ),
    )


def slack_bindings(
    connection_id: str,
    client: OperationalHttpClient,
    labels: Mapping[str, AccessLabel],
) -> tuple[ToolBinding, ...]:
    def result(payload: dict[str, object]) -> dict[str, object]:
        if payload.get("ok") is not True:
            # Slack HTTP 200 may describe failure. After POST, conservatively retain uncertainty.
            raise ValueError("Slack did not confirm the operation")
        return payload

    def history(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(ChannelInput, value)
        query: dict[str, str | int] = {"channel": args.resource_id, "limit": 100}
        if args.cursor is not None:
            query["cursor"] = args.cursor
        payload = result(client.get("/api/conversations.history", query=query).payload)
        metadata = payload.get("response_metadata")
        cursor = None
        if isinstance(metadata, dict):
            cursor = metadata.get("next_cursor") or None
        if cursor is not None and not isinstance(cursor, str):
            raise ValueError("Invalid Slack cursor")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.resource_id,
            content_json=canonical_json(payload),
            complete=not bool(payload.get("has_more") or cursor),
            next_cursor=cursor,
        )

    def post(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(SlackMessageInput, value)
        body: dict[str, object] = {
            "channel": args.resource_id,
            "text": args.text,
            "parse": "none",
            "unfurl_links": False,
            "unfurl_media": False,
        }
        if args.thread_ts is not None:
            body["thread_ts"] = args.thread_ts
        context.check_dispatch()
        posted = result(client.post_json("/api/chat.postMessage", body).payload)
        ts = posted.get("ts")
        if not isinstance(ts, str) or posted.get("channel") != args.resource_id:
            raise ValueError("Message acknowledgment identity mismatch")
        acknowledgment = canonical_json({"native_id": ts})
        context.acknowledge(acknowledgment)
        confirmed = reconcile_message(replace(context, acknowledgment_json=acknowledgment), value)
        assert confirmed is not None
        return confirmed

    def reconcile_message(context: ToolContext, value: Contract) -> ProviderRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(SlackMessageInput, value)
        acknowledgment = json.loads(context.acknowledgment_json)
        ts = acknowledgment["native_id"]
        if not isinstance(ts, str) or len(ts) > 100:
            raise ValueError("Invalid stored message identity")
        context.check_dispatch()
        if args.thread_ts is None:
            payload = result(
                client.get(
                    "/api/conversations.history",
                    query={
                        "channel": args.resource_id,
                        "oldest": ts,
                        "latest": ts,
                        "inclusive": "true",
                        "limit": 1,
                    },
                ).payload
            )
        else:
            payload = result(
                client.get(
                    "/api/conversations.replies",
                    query={
                        "channel": args.resource_id,
                        "ts": args.thread_ts,
                        "oldest": ts,
                        "inclusive": "true",
                        "limit": 100,
                    },
                ).payload
            )
        messages = payload.get("messages")
        if not isinstance(messages, list):
            raise ValueError("Missing message readback")
        found = [
            m
            for m in messages
            if isinstance(m, dict) and m.get("ts") == ts and m.get("text") == args.text
        ]
        if len(found) != 1:
            raise ValueError("Message could not be independently confirmed")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=ts,
            content_json=canonical_json(found[0]),
            complete=True,
        )

    def thread(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(ThreadInput, value)
        query: dict[str, str | int] = {
            "channel": args.resource_id,
            "ts": args.thread_ts,
            "limit": 100,
        }
        if args.cursor:
            query["cursor"] = args.cursor
        payload = result(client.get("/api/conversations.replies", query=query).payload)
        metadata = payload.get("response_metadata")
        cursor = metadata.get("next_cursor") or None if isinstance(metadata, dict) else None
        if cursor is not None and not isinstance(cursor, str):
            raise ValueError("Invalid thread cursor")
        if not isinstance(payload.get("messages"), list):
            raise ValueError("Thread page has no messages")
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=args.thread_ts,
            content_json=canonical_json(payload),
            complete=not bool(payload.get("has_more") or cursor),
            next_cursor=cursor,
        )

    def entity(context: ToolContext, value: Contract, *, user: bool = False) -> ProviderRecord:
        resource = cast(UserInput | ChannelInput, value).resource_id
        kind = "user" if user else "channel"
        payload = result(
            client.get(
                "/api/users.info" if user else "/api/conversations.info", query={kind: resource}
            ).payload
        )
        record = payload.get(kind)
        if not isinstance(record, dict) or record.get("id") != resource:
            raise ValueError("Slack entity identity mismatch")
        return ProviderRecord(
            resource_id=resource,
            native_id=resource,
            content_json=canonical_json(record),
            complete=True,
        )

    return (
        ToolBinding(
            ToolRef(tool_id="slack.history.read", version=1),
            "Read one page of channel history",
            "read",
            connection_id,
            ChannelInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            history,
        ),
        ToolBinding(
            ToolRef(tool_id="slack.message.post", version=1),
            "Post and read back a Slack message",
            "write",
            connection_id,
            SlackMessageInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=True),
            post,
            reconcile_message,
        ),
        ToolBinding(
            ToolRef(tool_id="slack.thread.read", version=1),
            "Read a page of thread replies",
            "read",
            connection_id,
            ThreadInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            thread,
        ),
        ToolBinding(
            ToolRef(tool_id="slack.channel.read", version=1),
            "Inspect an installed channel",
            "read",
            connection_id,
            ChannelInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            entity,
        ),
        ToolBinding(
            ToolRef(tool_id="slack.user.read", version=1),
            "Inspect an installed user",
            "read",
            connection_id,
            UserInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            lambda c, a: entity(c, a, user=True),
        ),
    )
