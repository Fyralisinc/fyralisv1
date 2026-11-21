import hashlib
import json
import math
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)
from fyralis.connectors.slack.http import get_with_slack_auth_refresh_v1
from fyralis.connectors.slack.types import (
    PUBLIC_SLACK_CONVERSATION_KINDS,
    SlackCaptureSummaryV1,
    SlackConversationKind,
    SlackInstallationConfigV1,
)


class SlackAcquisitionError(Exception):
    """Safe Slack acquisition failure without credential or response content."""


class SlackAcquisitionUnavailable(SlackAcquisitionError):
    """An exhausted bounded provider outage; authentication and policy errors stay terminal."""

    def __init__(self, message: str, *, retry_after_seconds: float = 0) -> None:
        if (
            type(retry_after_seconds) not in {int, float}
            or not math.isfinite(retry_after_seconds)
            or retry_after_seconds < 0
        ):
            raise ValueError("Slack retry delay must be finite and nonnegative")
        super().__init__(message)
        self.retry_after_seconds = float(retry_after_seconds)


class _MessageBudget:
    def __init__(self, maximum: int) -> None:
        self._maximum = maximum
        self._value = 0
        self._lock = threading.Lock()

    def add(self, amount: int) -> None:
        with self._lock:
            self._value += amount
            if self._value > self._maximum:
                raise SlackAcquisitionError("Slack message bound exceeded")


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise SlackAcquisitionError(f"Slack returned malformed {label}")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise SlackAcquisitionError(f"Slack returned malformed {label}")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value or len(value) > 4096:
        raise SlackAcquisitionError(f"Slack returned malformed {label}")
    return value


def _validate_slack(payload: dict[str, object]) -> dict[str, object]:
    if payload.get("ok") is not True:
        raise SlackAcquisitionError("Slack rejected the read request")
    return payload


def _conversation_kind(value: dict[str, object]) -> SlackConversationKind:
    is_im = value.get("is_im", False)
    is_mpim = value.get("is_mpim", False)
    is_private = value.get("is_private", False)
    if any(type(item) is not bool for item in (is_im, is_mpim, is_private)):
        raise SlackAcquisitionError("Slack returned malformed conversation flags")
    if is_im and is_mpim:
        raise SlackAcquisitionError("Slack returned conflicting conversation flags")
    if is_im:
        return "direct_message"
    if is_mpim:
        return "group_direct_message"
    if is_private:
        return "private_channel"
    return "public_channel"


def _conversation_display_name(value: dict[str, object], kind: SlackConversationKind) -> str:
    if kind in {"public_channel", "private_channel"}:
        return _string(value.get("name"), "channel name")
    conversation_id = _string(value.get("id"), "conversation ID")
    if kind == "direct_message":
        user_id = _string(value.get("user"), "direct-message user ID")
        return f"Direct message with {user_id}"
    return f"Group direct message {conversation_id}"


def _next_cursor(payload: dict[str, object]) -> str | None:
    metadata = payload.get("response_metadata", {})
    metadata = _object(metadata, "response metadata")
    cursor = metadata.get("next_cursor")
    parsed_cursor = None if cursor in {None, ""} else _string(cursor, "pagination cursor")
    has_more = payload.get("has_more")
    if has_more is not None and (
        type(has_more) is not bool or has_more != (parsed_cursor is not None)
    ):
        raise SlackAcquisitionError("Slack returned inconsistent pagination")
    return parsed_cursor


class SlackClientV1:
    def __init__(
        self,
        configuration: SlackInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )

    def _get(self, path: str, query: Mapping[str, str | int] | None = None) -> SourceJsonResponseV1:
        try:
            return get_with_slack_auth_refresh_v1(self._http, path, query=query)
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error

    def probe_disabled_selection(self, *, item_limit: int) -> int:
        """Verify one selected conversation without enabling or persisting acquisition.

        This is the source-owned onboarding canary. It deliberately performs three logical provider
        operations (each retaining the shared bounded retry policy): identity, metadata for the
        first selected conversation, and one bounded history page. Full capture remains the only
        ingestion path.
        """

        if self._configuration.enabled:
            raise SlackAcquisitionError("Slack onboarding probe requires a disabled connector")
        if type(item_limit) is not int or not 1 <= item_limit <= 200:
            raise SlackAcquisitionError("Slack onboarding probe item bound is invalid")

        identity = _validate_slack(self._get("/api/auth.test").payload)
        workspace_id = _string(identity.get("team_id"), "workspace identity")
        if workspace_id != self._configuration.expected_workspace_id:
            raise SlackAcquisitionError("Slack workspace identity does not match configuration")
        if (
            self._configuration.conversation_kinds != PUBLIC_SLACK_CONVERSATION_KINDS
            and isinstance(identity.get("bot_id"), str)
            and identity["bot_id"]
        ):
            raise SlackAcquisitionError(
                "Slack private-conversation capture requires a user OAuth token"
            )

        selected_id = min(self._configuration.allowed_channel_ids)
        metadata = _validate_slack(
            self._get("/api/conversations.info", {"channel": selected_id}).payload
        )
        conversation = _object(metadata.get("channel"), "conversation")
        returned_id = _string(conversation.get("id"), "channel ID")
        if returned_id != selected_id:
            raise SlackAcquisitionError("Slack returned a different conversation than requested")
        if _conversation_kind(conversation) not in self._configuration.conversation_kinds:
            raise SlackAcquisitionError(
                "Slack returned an allowlisted conversation outside configured kinds"
            )

        history = _validate_slack(
            self._get(
                "/api/conversations.history",
                {
                    "channel": selected_id,
                    "inclusive": "true",
                    "limit": item_limit,
                    "oldest": self._configuration.oldest_timestamp,
                },
            ).payload
        )
        messages = _list(history.get("messages"), "message list")
        if len(messages) > item_limit:
            raise SlackAcquisitionError("Slack onboarding probe exceeded its item bound")
        _next_cursor(history)
        return len(messages)

    def _capture_paginated(
        self,
        custody: TrialFileCustody,
        *,
        resource_id: str,
        path: str,
        query: Mapping[str, str | int],
        max_pages: int,
    ) -> int:
        checkpoint = custody.checkpoint("slack", resource_id)
        cursor = checkpoint.cursor
        seen = {cursor} if cursor else set()
        page_count = checkpoint.sequence
        while not checkpoint.complete:
            if page_count >= max_pages:
                raise SlackAcquisitionError("Slack page bound exceeded")
            request_query = dict(query)
            if cursor is not None:
                request_query["cursor"] = cursor
            response = self._get(path, request_query)
            payload = _validate_slack(response.payload)
            next_cursor = _next_cursor(payload)
            if next_cursor is not None and next_cursor in seen:
                raise SlackAcquisitionError("Slack repeated a pagination cursor")
            custody.commit_page(
                source_type="slack",
                resource_id=resource_id,
                cursor_before=cursor,
                cursor_after=next_cursor,
                complete=next_cursor is None,
                raw_response=response.raw,
            )
            page_count += 1
            cursor = next_cursor
            if cursor is not None:
                seen.add(cursor)
            checkpoint = custody.checkpoint("slack", resource_id)
        return checkpoint.sequence

    def _stored_pages(
        self, custody: TrialFileCustody, resource_id: str
    ) -> Iterator[dict[str, object]]:
        for _, raw in custody.iter_resource_pages("slack", resource_id):
            try:
                payload = self._http_payload(raw)
            except SourceMalformedResponse as error:
                raise SlackAcquisitionError(str(error)) from error
            yield _validate_slack(payload)

    @staticmethod
    def _http_payload(raw: bytes) -> dict[str, object]:
        # Reuse the same strict parser without another request.
        import json

        def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
            result: dict[str, object] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate field")
                result[key] = value
            return result

        try:
            value = json.loads(raw, object_pairs_hook=reject_duplicates)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise SourceMalformedResponse("source returned malformed JSON") from error
        if type(value) is not dict:
            raise SourceMalformedResponse("source returned a non-object JSON response")
        return value

    def capture(self, custody: TrialFileCustody) -> SlackCaptureSummaryV1:
        if not self._configuration.enabled:
            raise SlackAcquisitionError("Slack connector is disabled")
        if (
            self._configuration.conversation_kinds != PUBLIC_SLACK_CONVERSATION_KINDS
            and len(self._configuration.allowed_channel_ids)
            > self._configuration.limits.max_inventory_pages
        ):
            raise SlackAcquisitionError(
                "Slack selected-conversation metadata request bound exceeded"
            )
        try:
            custody.bind_authority(
                TrialCaptureAuthorityV1(
                    tenant_id=self._configuration.tenant_id,
                    source_instance_id=self._configuration.source_instance_id,
                    connector_installation_id=self._configuration.connector_installation_id,
                    installation_generation=self._configuration.installation_generation,
                    configuration_digest=slack_configuration_digest_v1(self._configuration),
                )
            )
        except TrialCustodyConflict as error:
            raise SlackAcquisitionError("Slack capture authority does not match") from error
        try:
            auth = self._get("/api/auth.test")
            identity = _validate_slack(auth.payload)
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        workspace_id = _string(identity.get("team_id"), "workspace identity")
        if workspace_id != self._configuration.expected_workspace_id:
            raise SlackAcquisitionError("Slack workspace identity does not match configuration")
        if (
            self._configuration.conversation_kinds != PUBLIC_SLACK_CONVERSATION_KINDS
            and isinstance(identity.get("bot_id"), str)
            and identity["bot_id"]
        ):
            raise SlackAcquisitionError(
                "Slack private-conversation capture requires a user OAuth token"
            )
        custody.commit_page(
            source_type="slack",
            resource_id="identity",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=auth.raw,
        )
        sealed_resources = ["identity"]
        found: set[str] = set()
        inventory_pages = 0
        inventory: Iterator[dict[str, object]]
        if self._configuration.conversation_kinds == PUBLIC_SLACK_CONVERSATION_KINDS:
            sealed_resources.append("channel-inventory")
            inventory_pages = self._capture_paginated(
                custody,
                resource_id="channel-inventory",
                path="/api/conversations.list",
                query={
                    "exclude_archived": "true",
                    "limit": self._configuration.limits.page_size,
                },
                max_pages=self._configuration.limits.max_inventory_pages,
            )
            inventory = (
                _object(raw_channel, "channel")
                for page in self._stored_pages(custody, "channel-inventory")
                for raw_channel in _list(page.get("channels"), "channel list")
            )
        else:
            selected: list[dict[str, object]] = []
            for expected_channel_id in sorted(self._configuration.allowed_channel_ids):
                resource_id = f"conversation:{expected_channel_id}"
                sealed_resources.append(resource_id)
                inventory_pages += self._capture_paginated(
                    custody,
                    resource_id=resource_id,
                    path="/api/conversations.info",
                    query={"channel": expected_channel_id},
                    max_pages=1,
                )
                pages = tuple(self._stored_pages(custody, resource_id))
                if len(pages) != 1:
                    raise SlackAcquisitionError(
                        "Slack selected-conversation metadata is incomplete"
                    )
                selected.append(_object(pages[0].get("channel"), "conversation"))
            inventory = iter(selected)
        for channel in inventory:
            channel_id = _string(channel.get("id"), "channel ID")
            if channel_id in self._configuration.allowed_channel_ids:
                if _conversation_kind(channel) not in self._configuration.conversation_kinds:
                    raise SlackAcquisitionError(
                        "Slack returned an allowlisted conversation outside configured kinds"
                    )
                found.add(channel_id)
        missing = self._configuration.allowed_channel_ids - found
        if missing:
            raise SlackAcquisitionError("Slack did not return every allowlisted channel")

        history_pages = 0
        thread_pages = 0
        messages_seen = 0
        message_budget = _MessageBudget(self._configuration.limits.max_messages)
        thread_parents: list[tuple[str, str]] = []

        def capture_history(channel_id: str) -> tuple[int, int, tuple[tuple[str, str], ...]]:
            history_resource = f"history:{channel_id}"
            page_total = self._capture_paginated(
                custody,
                resource_id=history_resource,
                path="/api/conversations.history",
                query={
                    "channel": channel_id,
                    "inclusive": "true",
                    "limit": self._configuration.limits.page_size,
                    "oldest": self._configuration.oldest_timestamp,
                },
                max_pages=self._configuration.limits.max_pages_per_resource,
            )
            history_messages = 0
            parents: list[tuple[str, str]] = []
            for stored_page in self._stored_pages(custody, history_resource):
                messages = _list(stored_page.get("messages"), "message list")
                history_messages += len(messages)
                message_budget.add(len(messages))
                for raw_message in messages:
                    message = _object(raw_message, "message")
                    reply_count = message.get("reply_count", 0)
                    if type(reply_count) is not int or reply_count < 0:
                        raise SlackAcquisitionError("Slack returned malformed reply count")
                    if reply_count:
                        parents.append(
                            (channel_id, _string(message.get("ts"), "message timestamp"))
                        )
            return page_total, history_messages, tuple(parents)

        channels = sorted(found)
        with ThreadPoolExecutor(
            max_workers=min(self._configuration.limits.acquisition_workers, len(channels)),
            thread_name_prefix="slack-acquisition",
        ) as pool:
            history_results = tuple(pool.map(capture_history, channels))
        for channel_id, (captured_pages, history_messages, parents) in zip(
            channels, history_results, strict=True
        ):
            sealed_resources.append(f"history:{channel_id}")
            history_pages += captured_pages
            messages_seen += history_messages
            thread_parents.extend(parents)

        def capture_thread(item: tuple[str, str]) -> int:
            channel_id, parent_ts = item
            thread_resource = f"thread:{channel_id}:{parent_ts}"
            page_total = self._capture_paginated(
                custody,
                resource_id=thread_resource,
                path="/api/conversations.replies",
                query={
                    "channel": channel_id,
                    "inclusive": "true",
                    "limit": self._configuration.limits.page_size,
                    "oldest": self._configuration.oldest_timestamp,
                    "ts": parent_ts,
                },
                max_pages=self._configuration.limits.max_pages_per_resource,
            )
            for stored_page in self._stored_pages(custody, thread_resource):
                message_budget.add(len(_list(stored_page.get("messages"), "thread message list")))
            return page_total

        threads = sorted(set(thread_parents))
        if threads:
            with ThreadPoolExecutor(
                max_workers=min(self._configuration.limits.acquisition_workers, len(threads)),
                thread_name_prefix="slack-thread-acquisition",
            ) as pool:
                thread_results = tuple(pool.map(capture_thread, threads))
            for (channel_id, parent_ts), captured_pages in zip(
                threads, thread_results, strict=True
            ):
                sealed_resources.append(f"thread:{channel_id}:{parent_ts}")
                thread_pages += captured_pages

        summary = SlackCaptureSummaryV1(
            workspace_id=workspace_id,
            channels=len(found),
            inventory_pages=inventory_pages,
            history_pages=history_pages,
            thread_pages=thread_pages,
            messages_seen=messages_seen,
        )
        custody.seal("slack", tuple(sealed_resources))
        return summary


def slack_configuration_digest_v1(configuration: SlackInstallationConfigV1) -> str:
    value = configuration.model_dump(mode="json", exclude={"enabled"})
    if configuration.limits.acquisition_workers == 1:
        value["limits"].pop("acquisition_workers")
    if configuration.http_limits.minimum_request_interval_milliseconds == 0:
        value["http_limits"].pop("minimum_request_interval_milliseconds")
    value["allowed_channel_ids"] = sorted(configuration.allowed_channel_ids)
    if configuration.conversation_kinds == PUBLIC_SLACK_CONVERSATION_KINDS:
        value.pop("conversation_kinds")
    else:
        value["conversation_kinds"] = sorted(configuration.conversation_kinds)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
