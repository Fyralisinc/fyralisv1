"""Scoped Slack discovery and person-to-DM operations through native dispatch.

A granted recipient ID scopes its one-to-one conversation with the installed native
actor. Conversation IDs are always verified through independent current metadata
and complete membership; discovering an ID never mutates grants. Operational HTTP
writes use one attempt and only registered readback can reconcile their receipts.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.connectors.http import SourceHttpError
from fyralis.connectors.operations.company import OperationalHttpClient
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

UserId = Annotated[str, Field(pattern=r"^[UW][A-Z0-9]{1,40}$")]
ConversationId = Annotated[str, Field(pattern=r"^[CGD][A-Z0-9]{1,40}$")]
Timestamp = Annotated[str, Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,20}$")]
Cursor = Annotated[str, Field(min_length=1, max_length=2000)]


class SlackPeopleSearch(Contract):
    resource_ids: Annotated[tuple[UserId, ...], Field(min_length=1, max_length=32)]
    query: Annotated[str, Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def unique_resources(self) -> "SlackPeopleSearch":
        if len(set(self.resource_ids)) != len(self.resource_ids):
            raise ValueError("Search resource IDs must be unique")
        return self


class SlackChannelsSearch(Contract):
    resource_ids: Annotated[tuple[ConversationId, ...], Field(min_length=1, max_length=32)]
    query: Annotated[str, Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def unique_resources(self) -> "SlackChannelsSearch":
        if len(set(self.resource_ids)) != len(self.resource_ids):
            raise ValueError("Search resource IDs must be unique")
        return self


class SlackCandidate(Contract):
    resource_id: str
    content_json: str


class SlackSearchResult(Contract):
    scope_resource_ids: tuple[str, ...]
    candidates: tuple[SlackCandidate, ...]
    # Completeness is relative to the explicit selected population, never the workspace.
    complete: bool


class SlackDmRecipient(Contract):
    resource_id: UserId


class SlackDmInput(SlackDmRecipient):
    conversation_id: ConversationId


class SlackDmMessage(SlackDmInput):
    text: Annotated[str, Field(min_length=1, max_length=20_000)]
    thread_ts: Timestamp | None = None


class SlackDmPage(SlackDmInput):
    cursor: Cursor | None = None


class SlackDmThread(SlackDmPage):
    thread_ts: Timestamp


class SlackDmRecord(Contract):
    resource_id: UserId
    conversation_id: ConversationId
    actor_id: UserId
    member_ids: tuple[UserId, ...]
    native_id: str
    content_json: str
    complete: bool
    next_cursor: str | None = Field(
        default=None,
        description="Cursor for the next page. An explicit null means there is no next page.",
        json_schema_extra={NULL_IS_VALUE: True},
    )


class _DmAcknowledgment(Contract):
    resource_id: UserId
    conversation_id: ConversationId
    actor_id: UserId
    message_ts: Timestamp | None = None


def slack_work_bindings(
    connection_id: str,
    client: OperationalHttpClient,
    labels: Mapping[str, AccessLabel],
) -> tuple[ToolBinding, ...]:
    """Install bounded discovery and exact recipient-scoped direct interactions.

    The connection's actor_id must be the authenticated Slack native user ID.
    Opening a DM and posting a message are separate journaled effects. No model
    supplied channel ID is trusted to establish recipient identity or authority.
    """
    installed = dict(labels)

    def resolver(
        *, write: bool = False, search: bool = False
    ) -> Callable[[ToolContext, Contract], tuple[ToolResource, ...]]:
        def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
            ids = (
                cast(SlackPeopleSearch | SlackChannelsSearch, value).resource_ids
                if search
                else (cast(SlackDmRecipient, value).resource_id,)
            )
            if any(resource not in installed for resource in ids):
                raise ToolRejected(
                    "resource_not_installed", "Choose only explicitly installed native IDs."
                )
            return tuple(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=resource,
                    role="target" if write else "input",
                    label=installed[resource],
                )
                for resource in ids
            )

        return resolve

    def result(payload: dict[str, object], *, write: bool = False) -> dict[str, object]:
        if payload.get("ok") is True:
            return payload
        # fatal/internal failures may follow a partially executed effect. They cannot
        # be treated as safely retryable provider rejections.
        if not write or payload.get("error") in {
            "channel_not_found",
            "user_not_found",
            "users_not_found",
            "user_disabled",
            "cannot_dm_bot",
            "cannot_dm_self",
            "not_authed",
            "invalid_auth",
            "token_revoked",
            "account_inactive",
            "missing_scope",
            "no_permission",
            "restricted_action",
            "invalid_arguments",
            "invalid_users",
            "is_archived",
            "not_in_channel",
            "msg_too_long",
            "no_text",
            "thread_not_found",
        }:
            raise ToolRejected(
                "slack_request_rejected",
                "Slack rejected the request. Verify the account, native IDs and required scopes.",
            )
        raise ValueError("Slack effect has no trustworthy successful acknowledgment")

    def read(path: str, query: Mapping[str, str | int]) -> dict[str, object]:
        try:
            return result(client.get(path, query=query).payload)
        except SourceHttpError as error:
            # Before the write this proves no effect; after acknowledgment the
            # common journal keeps the action uncertain for reconciliation.
            raise ToolRejected(
                "slack_read_unavailable",
                "Slack verification is unavailable; restore the read path.",
            ) from error

    def entity(native_id: str, *, user: bool) -> dict[str, object]:
        key = "user" if user else "channel"
        payload = read("/api/users.info" if user else "/api/conversations.info", {key: native_id})
        record = payload.get(key)
        if not isinstance(record, dict) or record.get("id") != native_id:
            raise ToolRejected("slack_identity_mismatch", "Refresh the native Slack identity.")
        return cast(dict[str, object], record)

    def live_recipient(context: ToolContext, resource_id: str) -> dict[str, object]:
        actor = context.connection.actor_id
        if not re.fullmatch(r"[UW][A-Z0-9]{1,40}", actor) or actor == resource_id:
            raise ToolRejected(
                "slack_actor_invalid",
                "Install the authenticated Slack actor and another recipient.",
            )
        context.check_dispatch()
        user = entity(resource_id, user=True)
        if user.get("deleted") is not False or user.get("is_bot") is not False:
            raise ToolRejected(
                "slack_recipient_unavailable", "Choose a current, active human Slack recipient."
            )
        return user

    def cursor(payload: dict[str, object]) -> str | None:
        metadata = payload.get("response_metadata")
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError("Slack page metadata is invalid")
        next_cursor = metadata.get("next_cursor") if isinstance(metadata, dict) else None
        if next_cursor in (None, ""):
            return None
        if not isinstance(next_cursor, str) or len(next_cursor) > 2000:
            raise ValueError("Slack page cursor is invalid")
        return next_cursor

    def verify_dm(context: ToolContext, resource_id: str, channel_id: str) -> dict[str, object]:
        live_recipient(context, resource_id)
        context.check_dispatch()
        channel = entity(channel_id, user=False)
        if channel.get("is_im") is not True or channel.get("user") != resource_id:
            raise ToolRejected(
                "slack_dm_mismatch", "Select the one-to-one conversation for the exact recipient."
            )
        context.check_dispatch()
        membership = read("/api/conversations.members", {"channel": channel_id, "limit": 100})
        members = membership.get("members")
        if (
            not isinstance(members, list)
            or len(members) != 2
            or not all(isinstance(member, str) for member in members)
            or set(members) != {context.connection.actor_id, resource_id}
            or cursor(membership) is not None
            or membership.get("has_more") not in (None, False)
        ):
            raise ToolRejected(
                "slack_dm_membership_mismatch",
                "Verify complete membership of the exact actor-recipient direct conversation.",
            )
        return channel

    def record(
        context: ToolContext,
        resource: str,
        channel: str,
        native_id: str,
        content: object,
        *,
        complete: bool = True,
        next_cursor: str | None = None,
    ) -> SlackDmRecord:
        return SlackDmRecord(
            resource_id=resource,
            conversation_id=channel,
            actor_id=context.connection.actor_id,
            member_ids=tuple(sorted((context.connection.actor_id, resource))),
            native_id=native_id,
            content_json=canonical_json(content),
            complete=complete,
            next_cursor=next_cursor,
        )

    def search(context: ToolContext, value: Contract, *, user: bool) -> SlackSearchResult:
        args = cast(SlackPeopleSearch | SlackChannelsSearch, value)
        query = args.query.strip().casefold()
        if not query:
            raise ToolRejected("slack_search_empty", "Supply a nonempty person or channel query.")
        candidates = []
        for resource in args.resource_ids:
            context.check_dispatch()
            entry = entity(resource, user=user)
            profile = entry.get("profile")
            fields = [entry.get(key) for key in ("id", "name", "real_name", "name_normalized")]
            if isinstance(profile, dict):
                fields.extend(profile.get(key) for key in ("email", "display_name", "real_name"))
            if any(isinstance(field, str) and query in field.casefold() for field in fields):
                candidates.append(
                    SlackCandidate(resource_id=resource, content_json=canonical_json(entry))
                )
        return SlackSearchResult(
            scope_resource_ids=args.resource_ids, candidates=tuple(candidates), complete=True
        )

    def reconcile_open(context: ToolContext, value: Contract) -> SlackDmRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(SlackDmRecipient, value)
        ack = _DmAcknowledgment.model_validate_json(context.acknowledgment_json)
        if (
            ack.resource_id != args.resource_id
            or ack.actor_id != context.connection.actor_id
            or ack.message_ts is not None
        ):
            raise ValueError("Stored DM acknowledgment does not match the original recipient")
        channel = verify_dm(context, args.resource_id, ack.conversation_id)
        return record(context, args.resource_id, ack.conversation_id, ack.conversation_id, channel)

    def open_dm(context: ToolContext, value: Contract) -> SlackDmRecord:
        args = cast(SlackDmRecipient, value)
        live_recipient(context, args.resource_id)
        context.check_dispatch()
        payload = result(
            client.post_json(
                "/api/conversations.open", {"users": args.resource_id, "return_im": True}
            ).payload,
            write=True,
        )
        channel = payload.get("channel")
        if not isinstance(channel, dict):
            raise ValueError("DM acknowledgment has no native conversation")
        ack = _DmAcknowledgment.model_validate(
            {
                "resource_id": args.resource_id,
                "conversation_id": channel.get("id"),
                "actor_id": context.connection.actor_id,
            }
        ).model_dump_json()
        context.acknowledge(ack)
        confirmed = reconcile_open(replace(context, acknowledgment_json=ack), value)
        assert confirmed is not None
        return confirmed

    def message_page(
        context: ToolContext,
        args: SlackDmInput,
        *,
        thread_ts: str | None = None,
        page_cursor: str | None = None,
        message_ts: str | None = None,
    ) -> dict[str, object]:
        verify_dm(context, args.resource_id, args.conversation_id)
        query: dict[str, str | int] = {"channel": args.conversation_id, "limit": 100}
        if thread_ts is not None:
            query["ts"] = thread_ts
        if page_cursor is not None:
            query["cursor"] = page_cursor
        if message_ts is not None:
            query.update({"oldest": message_ts, "latest": message_ts, "inclusive": "true"})
        context.check_dispatch()
        payload = read(
            "/api/conversations.replies" if thread_ts else "/api/conversations.history", query
        )
        if not isinstance(payload.get("messages"), list):
            raise ValueError("Slack message page has no messages")
        return payload

    def reconcile_post(context: ToolContext, value: Contract) -> SlackDmRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(SlackDmMessage, value)
        ack = _DmAcknowledgment.model_validate_json(context.acknowledgment_json)
        if (
            ack.resource_id != args.resource_id
            or ack.conversation_id != args.conversation_id
            or ack.actor_id != context.connection.actor_id
            or ack.message_ts is None
        ):
            raise ValueError("Stored message acknowledgment does not match the original intent")
        payload = message_page(context, args, thread_ts=args.thread_ts, message_ts=ack.message_ts)
        messages = cast(list[object], payload["messages"])
        found = [
            item for item in messages if isinstance(item, dict) and item.get("ts") == ack.message_ts
        ]
        if (
            len(found) != 1
            or found[0].get("text") != args.text
            or found[0].get("user") != context.connection.actor_id
            or found[0].get("channel", args.conversation_id) != args.conversation_id
            or (args.thread_ts is not None and found[0].get("thread_ts") != args.thread_ts)
            or (args.thread_ts is None and found[0].get("thread_ts") not in (None, ack.message_ts))
        ):
            raise ValueError("Message text, author and thread were not independently confirmed")
        return record(
            context,
            args.resource_id,
            args.conversation_id,
            ack.message_ts,
            {**found[0], "channel": args.conversation_id},
        )

    def post(context: ToolContext, value: Contract) -> SlackDmRecord:
        args = cast(SlackDmMessage, value)
        verify_dm(context, args.resource_id, args.conversation_id)
        body: dict[str, object] = {
            "channel": args.conversation_id,
            "text": args.text,
            "parse": "none",
            "link_names": False,
            "unfurl_links": False,
            "unfurl_media": False,
        }
        if args.thread_ts is not None:
            body["thread_ts"] = args.thread_ts
        context.check_dispatch()
        payload = result(client.post_json("/api/chat.postMessage", body).payload, write=True)
        if payload.get("channel") != args.conversation_id:
            raise ValueError("Message acknowledgment has a different conversation")
        ack = _DmAcknowledgment.model_validate(
            {
                "resource_id": args.resource_id,
                "conversation_id": args.conversation_id,
                "actor_id": context.connection.actor_id,
                "message_ts": payload.get("ts"),
            }
        )
        if ack.message_ts is None:
            raise ValueError("Message acknowledgment has no native timestamp")
        raw_ack = ack.model_dump_json()
        context.acknowledge(raw_ack)
        confirmed = reconcile_post(replace(context, acknowledgment_json=raw_ack), value)
        assert confirmed is not None
        return confirmed

    def history(context: ToolContext, value: Contract, *, thread: bool = False) -> SlackDmRecord:
        args = cast(SlackDmPage, value)
        thread_ts = cast(SlackDmThread, args).thread_ts if thread else None
        payload = message_page(context, args, thread_ts=thread_ts, page_cursor=args.cursor)
        next_cursor = cursor(payload)
        has_more = payload.get("has_more", False)
        if type(has_more) is not bool or (has_more and next_cursor is None):
            raise ValueError("Slack message pagination cannot be completed")
        return record(
            context,
            args.resource_id,
            args.conversation_id,
            thread_ts or args.conversation_id,
            payload,
            complete=not (has_more or next_cursor),
            next_cursor=next_cursor,
        )

    specs: tuple[
        tuple[
            str,
            str,
            Literal["read", "write"],
            type[Contract],
            Callable[[ToolContext, Contract], Contract],
            Callable[[ToolContext, Contract], Contract | None] | None,
            bool,
        ],
        ...,
    ] = (
        (
            "slack.people.search",
            "Search explicitly scoped Slack users; return all matching identities",
            "read",
            SlackPeopleSearch,
            lambda c, a: search(c, a, user=True),
            None,
            True,
        ),
        (
            "slack.channels.search",
            "Search explicitly scoped Slack conversations by current metadata",
            "read",
            SlackChannelsSearch,
            lambda c, a: search(c, a, user=False),
            None,
            True,
        ),
        (
            "slack.dm.open",
            "Open and independently verify an exact recipient's direct conversation",
            "write",
            SlackDmRecipient,
            open_dm,
            reconcile_open,
            False,
        ),
        (
            "slack.dm.post",
            "Post and independently verify a message to an exact Slack recipient",
            "write",
            SlackDmMessage,
            post,
            reconcile_post,
            False,
        ),
        (
            "slack.dm.history.read",
            "Read one page of a verified recipient's direct conversation",
            "read",
            SlackDmPage,
            history,
            None,
            False,
        ),
        (
            "slack.dm.thread.read",
            "Read one page of a verified recipient's direct-message thread",
            "read",
            SlackDmThread,
            lambda c, a: history(c, a, thread=True),
            None,
            False,
        ),
    )
    return tuple(
        ToolBinding(
            ToolRef(tool_id=name, version=1),
            description,
            effect,
            connection_id,
            input_type,
            SlackSearchResult if is_search else SlackDmRecord,
            resolver(write=effect == "write", search=is_search),
            with_source_read_feedback(invoke) if effect == "read" else invoke,
            confirmed_readback(reconcile) if reconcile is not None else None,
        )
        for name, description, effect, input_type, invoke, reconcile, is_search in specs
    )
