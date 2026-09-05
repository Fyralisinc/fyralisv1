import hashlib
import json
import time
from collections.abc import Callable, Iterator, Mapping

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyConflict,
    TrialFileCustody,
)
from fyralis.connectors.slack.types import (
    SlackCaptureSummaryV1,
    SlackInstallationConfigV1,
)


class SlackAcquisitionError(Exception):
    """Safe Slack acquisition failure without credential or response content."""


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
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=credential,
            limits=configuration.http_limits,
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )
        self._requests = 0

    def _get(self, path: str, query: Mapping[str, str | int] | None = None) -> SourceJsonResponseV1:
        self._requests += 1
        if self._requests > self._configuration.limits.max_requests:
            raise SlackAcquisitionError("Slack request bound exceeded")
        try:
            return self._http.get(path, query=query)
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error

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
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        workspace_id = _string(identity.get("team_id"), "workspace identity")
        if workspace_id != self._configuration.expected_workspace_id:
            raise SlackAcquisitionError("Slack workspace identity does not match configuration")
        custody.commit_page(
            source_type="slack",
            resource_id="identity",
            cursor_before=None,
            cursor_after=None,
            complete=True,
            raw_response=auth.raw,
        )
        sealed_resources = ["identity", "channel-inventory"]

        inventory_pages = self._capture_paginated(
            custody,
            resource_id="channel-inventory",
            path="/api/conversations.list",
            query={"exclude_archived": "true", "limit": self._configuration.limits.page_size},
            max_pages=self._configuration.limits.max_inventory_pages,
        )
        found: set[str] = set()
        for page in self._stored_pages(custody, "channel-inventory"):
            for raw_channel in _list(page.get("channels"), "channel list"):
                channel = _object(raw_channel, "channel")
                channel_id = _string(channel.get("id"), "channel ID")
                if channel_id in self._configuration.allowed_channel_ids:
                    found.add(channel_id)
        missing = self._configuration.allowed_channel_ids - found
        if missing:
            raise SlackAcquisitionError("Slack did not return every allowlisted channel")

        history_pages = 0
        thread_pages = 0
        messages_seen = 0
        bounded_messages_seen = 0
        thread_parents: list[tuple[str, str]] = []
        for channel_id in sorted(found):
            history_resource = f"history:{channel_id}"
            sealed_resources.append(history_resource)
            history_pages += self._capture_paginated(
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
            for page in self._stored_pages(custody, history_resource):
                messages = _list(page.get("messages"), "message list")
                messages_seen += len(messages)
                bounded_messages_seen += len(messages)
                if bounded_messages_seen > self._configuration.limits.max_messages:
                    raise SlackAcquisitionError("Slack message bound exceeded")
                for raw_message in messages:
                    message = _object(raw_message, "message")
                    reply_count = message.get("reply_count", 0)
                    if type(reply_count) is not int or reply_count < 0:
                        raise SlackAcquisitionError("Slack returned malformed reply count")
                    if reply_count:
                        thread_parents.append(
                            (channel_id, _string(message.get("ts"), "message timestamp"))
                        )

        for channel_id, parent_ts in sorted(set(thread_parents)):
            thread_resource = f"thread:{channel_id}:{parent_ts}"
            sealed_resources.append(thread_resource)
            thread_pages += self._capture_paginated(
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
            for page in self._stored_pages(custody, thread_resource):
                bounded_messages_seen += len(_list(page.get("messages"), "thread message list"))
                if bounded_messages_seen > self._configuration.limits.max_messages:
                    raise SlackAcquisitionError("Slack message bound exceeded")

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
    value["allowed_channel_ids"] = sorted(configuration.allowed_channel_ids)
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()
