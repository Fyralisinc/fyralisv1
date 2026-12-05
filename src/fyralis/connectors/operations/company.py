"""On-demand Jira/Slack operations, separate from read-only capture clients."""

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from http.client import RemoteDisconnected
from typing import Annotated, Literal, cast
from urllib.parse import quote

from pydantic import ConfigDict, Field, model_validator

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceHttpClient,
    SourceHttpLimitsV1,
    SourceJsonResponseV1,
    SourceRuntimeCredentialV1,
    SourceTemporarilyUnavailable,
    _closed_json_object,
)
from fyralis.connectors.operations.read_feedback import with_source_read_feedback
from fyralis.foundation import NULL_IS_VALUE
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools import confirmed_readback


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
        return _closed_json_object(raw)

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


_JIRA_COMMENT_READ_CORRECTION = (
    "For a page of comments, omit both comment_id and expected_text. To verify one saved "
    "comment, supply both its native ID and the exact text, and omit the page offset."
)


def _jira_comment_read_modes(schema: dict[str, object]) -> None:
    properties = cast(dict[str, object], schema["properties"])
    schema["description"] = _JIRA_COMMENT_READ_CORRECTION
    schema["oneOf"] = [
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                **properties,
                "comment_id": {"type": "null"},
                "expected_text": {"type": "null"},
            },
            "required": ["resource_id"],
        },
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                **properties,
                "comment_id": {"type": "string"},
                "expected_text": {"type": "string"},
                "start_at": {"type": "integer", "const": 0},
            },
            "required": ["resource_id", "comment_id", "expected_text"],
        },
    ]


class JiraCommentsReadInput(IssuePageInput):
    model_config = ConfigDict(json_schema_extra=_jira_comment_read_modes)

    comment_id: (
        Annotated[
            str,
            Field(pattern=r"^[0-9]{1,30}$", description="Native ID returned by the comment write."),
        ]
        | None
    ) = None
    expected_text: (
        Annotated[
            str,
            Field(min_length=1, max_length=20_000, description="The exact approved comment text."),
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def exact_comment_arguments(self) -> "JiraCommentsReadInput":
        if (self.comment_id is None) != (self.expected_text is None):
            raise ValueError("Exact readback requires both comment_id and expected_text")
        if self.comment_id is not None and self.start_at:
            raise ValueError("Exact readback does not take a page offset")
        return self


class ThreadInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[CGD][A-Z0-9]{1,40}$")]
    thread_ts: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+$")]
    cursor: Annotated[str, Field(max_length=2000)] | None = None


class UserInput(Contract):
    resource_id: Annotated[str, Field(pattern=r"^[UW][A-Z0-9]{1,40}$")]


class JiraCommentInput(IssueInput):
    text: Annotated[str, Field(min_length=1, max_length=20_000)]


class JiraPublicationInput(JiraCommentInput):
    publication_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}$")]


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
    next_cursor: str | None = Field(
        default=None,
        description="Cursor for the next page. An explicit null means there is no next page.",
        json_schema_extra={NULL_IS_VALUE: True},
    )


class JiraCommentsReadRecord(ProviderRecord):
    verified: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    text: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Exact text observed by an independent comment lookup.",
    )


class JiraCommentWriteRecord(ProviderRecord):
    text: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Exact Jira text confirmed after this write.",
    )


def _jira_comment_body(text: str) -> dict[str, object]:
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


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

    property_key = "fyralis.effect.v1"

    def comment(context: ToolContext, value: Contract) -> ProviderRecord:
        args = cast(JiraCommentInput, value)
        body = _jira_comment_body(args.text)
        prefix = "/rest/api/3/issue/" + quote(args.resource_id, safe="") + "/comment"
        payload: dict[str, object] = {"body": body}
        if context.effect_token is not None:
            payload["properties"] = [{"key": property_key, "value": context.effect_token}]
        context.check_dispatch()
        try:
            posted = client.post_json(prefix, payload).payload
        except SourceTemporarilyUnavailable as error:
            if not isinstance(error.__cause__, (RemoteDisconnected, TimeoutError)):
                raise
            # The normal effect token and exact body can identify a saved comment
            # even when its acknowledgment was lost. This path only reads Jira.
            try:
                recovered = reconcile_comment(context, value)
            except ToolRejected:
                # A denied read cannot establish that the earlier POST had no effect.
                raise error from None
            if recovered is None:
                raise
            context.acknowledge(canonical_json({"native_id": recovered.native_id}))
            return recovered
        native_id = posted.get("id")
        if not isinstance(native_id, str) or not native_id.isdecimal():
            raise ValueError("Comment acknowledgment has no valid native ID")
        acknowledgment = canonical_json({"native_id": native_id})
        context.acknowledge(acknowledgment)
        confirmed = reconcile_comment(replace(context, acknowledgment_json=acknowledgment), value)
        assert confirmed is not None
        return confirmed

    def reconcile_comment(context: ToolContext, value: Contract) -> ProviderRecord | None:
        args = cast(JiraCommentInput, value)
        body = _jira_comment_body(args.text)
        prefix = "/rest/api/3/issue/" + quote(args.resource_id, safe="") + "/comment"
        if context.acknowledgment_json is None:
            native_id = find_comment(context, prefix, body)
            if native_id is None:
                return None
        else:
            native_id = json.loads(context.acknowledgment_json)["native_id"]
            if not isinstance(native_id, str) or not native_id.isdecimal():
                raise ValueError("Invalid stored comment identity")
        context.check_dispatch()
        observed = client.get(prefix + "/" + native_id).payload
        if observed.get("id") != native_id or observed.get("body") != body:
            raise ValueError("Comment could not be confirmed")
        return JiraCommentWriteRecord(
            resource_id=args.resource_id,
            native_id=native_id,
            content_json=canonical_json(observed),
            complete=True,
            text=args.text,
        )

    def find_comment(context: ToolContext, prefix: str, body: dict[str, object]) -> str | None:
        token = context.effect_token
        if token is None:
            return None
        start = 0
        found = None
        lookups = 0
        for _ in range(10):
            context.check_dispatch()
            data = client.get(
                prefix, query={"startAt": start, "maxResults": 50, "expand": "properties"}
            ).payload
            comments, total = data.get("comments"), data.get("total")
            if not isinstance(comments, list) or type(total) is not int:
                return None
            if data.get("startAt") != start or (not comments and start < total):
                return None
            for item in comments:
                native_id = item.get("id")
                if (
                    item.get("body") != body
                    or not isinstance(native_id, str)
                    or not native_id.isdecimal()
                ):
                    continue
                properties = item.get("properties")
                if properties is None:
                    if lookups >= 10:
                        return None
                    lookups += 1
                    context.check_dispatch()
                    try:
                        prop = client.get(
                            f"/rest/api/3/comment/{native_id}/properties/{property_key}"
                        )
                    except SourceAccessOrExistenceUnknown as error:
                        if error.status_code != 404:
                            raise
                        continue
                    properties = [prop.payload]
                if any(
                    p.get("key") == property_key and p.get("value") == token for p in properties
                ):
                    if found is not None and found != native_id:
                        return None
                    found = native_id
            start += len(comments)
            if start >= total:
                return found
        return None

    def page(context: ToolContext, value: Contract, *, history: bool = False) -> ProviderRecord:
        args = cast(IssuePageInput, value)
        issue_path = "/rest/api/3/issue/" + quote(args.resource_id, safe="")
        context.check_dispatch()
        issue = client.get(issue_path, query={"fields": "summary"}).payload
        key = issue.get("key")
        if str(issue.get("id")) != args.resource_id or not isinstance(key, str) or not key.strip():
            raise ValueError("Jira page scope requires the matching issue ID and key")
        subject = {"id": args.resource_id, "key": key}
        context.check_dispatch()
        if isinstance(args, JiraCommentsReadInput) and args.comment_id is not None:
            assert args.expected_text is not None
            observed = client.get(
                issue_path + "/comment/" + quote(args.comment_id, safe="")
            ).payload
            if observed.get("id") != args.comment_id or observed.get("body") != _jira_comment_body(
                args.expected_text
            ):
                raise ToolRejected(
                    "comment_mismatch",
                    "The saved Jira comment differs from the expected ID or text.",
                )
            return JiraCommentsReadRecord(
                resource_id=args.resource_id,
                native_id=args.comment_id,
                content_json=canonical_json({"comments": [observed], "issue": subject}),
                complete=True,
                verified=True,
                text=args.expected_text,
            )
        payload = client.get(
            issue_path + ("/changelog" if history else "/comment"),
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
        result_type = ProviderRecord if history else JiraCommentsReadRecord
        return result_type(
            resource_id=args.resource_id,
            native_id=args.resource_id,
            content_json=canonical_json({**payload, "issue": subject}),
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
            with_source_read_feedback(read),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.comment.create", version=1),
            "Add and verify a Jira comment",
            "write",
            connection_id,
            JiraCommentInput,
            JiraCommentWriteRecord,
            _resolver(connection_id, labels, write=True),
            comment,
            confirmed_readback(reconcile_comment),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.comment.publish_once", version=1),
            "Publish one named update on an installed issue. Use the approved publication ID.",
            "write",
            connection_id,
            JiraPublicationInput,
            JiraCommentWriteRecord,
            _resolver(connection_id, labels, write=True),
            comment,
            confirmed_readback(reconcile_comment),
            effect_key=lambda value: canonical_json(
                [
                    cast(JiraPublicationInput, value).resource_id,
                    cast(JiraPublicationInput, value).publication_id,
                ]
            ),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.comments.read", version=1),
            _JIRA_COMMENT_READ_CORRECTION,
            "read",
            connection_id,
            JiraCommentsReadInput,
            JiraCommentsReadRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(page),
            argument_correction=_JIRA_COMMENT_READ_CORRECTION,
        ),
        ToolBinding(
            ToolRef(tool_id="jira.history.read", version=1),
            "Read a page of issue history",
            "read",
            connection_id,
            IssuePageInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(lambda c, a: page(c, a, history=True)),
        ),
        ToolBinding(
            ToolRef(tool_id="jira.transitions.read", version=1),
            "Read currently available transitions",
            "read",
            connection_id,
            IssueInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(transitions),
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
            with_source_read_feedback(history),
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
            confirmed_readback(reconcile_message),
        ),
        ToolBinding(
            ToolRef(tool_id="slack.thread.read", version=1),
            "Read a page of thread replies",
            "read",
            connection_id,
            ThreadInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(thread),
        ),
        ToolBinding(
            ToolRef(tool_id="slack.channel.read", version=1),
            "Inspect an installed channel",
            "read",
            connection_id,
            ChannelInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(entity),
        ),
        ToolBinding(
            ToolRef(tool_id="slack.user.read", version=1),
            "Inspect an installed user",
            "read",
            connection_id,
            UserInput,
            ProviderRecord,
            _resolver(connection_id, labels, write=False),
            with_source_read_feedback(lambda c, a: entity(c, a, user=True)),
        ),
    )
