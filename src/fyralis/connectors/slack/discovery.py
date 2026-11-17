from collections.abc import Callable
from typing import Literal, cast

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .client import (
    SlackAcquisitionError,
    SlackAcquisitionUnavailable,
    _list,
    _object,
    _string,
    _validate_slack,
)
from .http import get_with_slack_auth_refresh_v1
from .types import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
)

_TERMINAL_AUTH_ERRORS = frozenset(
    {"invalid_auth", "token_revoked", "token_expired", "account_inactive"}
)


class SlackDiscoveryAuthenticationError(SlackAcquisitionError):
    """A finite auth.test credential denial; never retains arbitrary provider response text."""

    def __init__(self, code: str) -> None:
        if code not in _TERMINAL_AUTH_ERRORS:
            raise ValueError("unsupported Slack authentication failure code")
        self.code = code
        super().__init__("Slack credential requires administrator reconnect")


class SlackDiscoveryClientV1:
    def __init__(
        self,
        configuration: SlackDiscoveryConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            request_budget=configuration.max_inventory_pages + 1,
        )

    def discover(self) -> SlackDiscoveryResultV1:
        try:
            authentication = get_with_slack_auth_refresh_v1(self._http, "/api/auth.test").payload
            code = authentication.get("error")
            if (
                authentication.get("ok") is False
                and isinstance(code, str)
                and code in _TERMINAL_AUTH_ERRORS
            ):
                raise SlackDiscoveryAuthenticationError(code)
            identity = _validate_slack(authentication)
            workspace_id = _string(identity.get("team_id"), "workspace identity")
            authorizing_user_id = _string(identity.get("user_id"), "authorizing user identity")
            bot_id = identity.get("bot_id")
            if (
                (
                    self._configuration.include_private_channels
                    or self._configuration.include_direct_messages
                )
                and isinstance(bot_id, str)
                and bot_id
            ):
                raise SlackAcquisitionError(
                    "Slack private-conversation discovery requires a user OAuth token"
                )
            workspace_name_value = identity.get("team")
            workspace_name = (
                _string(workspace_name_value, "workspace name")
                if isinstance(workspace_name_value, str) and workspace_name_value.strip()
                else None
            )
            types = ["public_channel"]
            if self._configuration.include_private_channels:
                types.append("private_channel")
            if self._configuration.include_direct_messages:
                types.extend(("im", "mpim"))
            conversations: dict[str, SlackDiscoveredConversationV1] = {}
            cursor: str | None = None
            seen: set[str] = set()
            for _ in range(self._configuration.max_inventory_pages):
                query: dict[str, str | int] = {
                    "exclude_archived": "true",
                    "limit": self._configuration.page_size,
                    "types": ",".join(types),
                }
                if cursor is not None:
                    query["cursor"] = cursor
                payload = _validate_slack(
                    get_with_slack_auth_refresh_v1(
                        self._http, "/api/conversations.list", query=query
                    ).payload
                )
                for raw in _list(payload.get("channels"), "conversation list"):
                    conversation = _object(raw, "conversation")
                    parsed = self._conversation(conversation)
                    if parsed.conversation_id in conversations:
                        raise SlackAcquisitionError(
                            "Slack repeated a conversation during discovery"
                        )
                    conversations[parsed.conversation_id] = parsed
                metadata = _object(payload.get("response_metadata", {}), "response metadata")
                raw_cursor = metadata.get("next_cursor")
                cursor = (
                    None if raw_cursor in {None, ""} else _string(raw_cursor, "pagination cursor")
                )
                if cursor is None:
                    break
                if cursor in seen:
                    raise SlackAcquisitionError("Slack repeated a pagination cursor")
                seen.add(cursor)
            else:
                raise SlackAcquisitionError("Slack inventory page bound exceeded")
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        return SlackDiscoveryResultV1(
            workspace_id=workspace_id,
            workspace_name=workspace_name,
            authorizing_user_id=authorizing_user_id,
            conversations=tuple(conversations[key] for key in sorted(conversations)),
        )

    def _conversation(self, value: dict[str, object]) -> SlackDiscoveredConversationV1:
        conversation_id = _string(value.get("id"), "conversation ID")
        is_im = value.get("is_im", False)
        is_mpim = value.get("is_mpim", False)
        is_private = value.get("is_private", False)
        is_member = value.get("is_member", True)
        if any(type(item) is not bool for item in (is_im, is_mpim, is_private, is_member)):
            raise SlackAcquisitionError("Slack returned malformed conversation flags")
        if is_im and is_mpim:
            raise SlackAcquisitionError("Slack returned conflicting conversation flags")
        if is_im:
            if not self._configuration.include_direct_messages:
                raise SlackAcquisitionError(
                    "Slack returned a conversation outside requested conversation types"
                )
            kind: Literal[
                "public_channel",
                "private_channel",
                "direct_message",
                "group_direct_message",
            ] = "direct_message"
            other_user = value.get("user")
            display_name = (
                f"Direct message with {other_user}"
                if isinstance(other_user, str) and other_user
                else f"Direct message {conversation_id}"
            )
        elif is_mpim:
            if not self._configuration.include_direct_messages:
                raise SlackAcquisitionError(
                    "Slack returned a conversation outside requested conversation types"
                )
            kind = "group_direct_message"
            display_name = f"Group direct message {conversation_id}"
        elif is_private:
            if not self._configuration.include_private_channels:
                raise SlackAcquisitionError(
                    "Slack returned a conversation outside requested conversation types"
                )
            kind = "private_channel"
            name = _string(value.get("name"), "private channel name")
            display_name = f"#{name}"
        else:
            kind = "public_channel"
            name = _string(value.get("name"), "public channel name")
            display_name = f"#{name}"
        return SlackDiscoveredConversationV1(
            conversation_id=conversation_id,
            display_name=display_name,
            kind=kind,
            is_member=cast(bool, is_member),
        )
