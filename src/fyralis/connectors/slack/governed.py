from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Protocol
from urllib.parse import urlsplit

from pydantic import Field

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.foundation import Contract

from .client import SlackAcquisitionError, SlackAcquisitionUnavailable
from .http import get_with_slack_auth_refresh_v1
from .types import (
    SlackInstallationAuthorityV1,
    SlackRuntimeCredentialV1,
    SlackTrustedChannelV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
_TIMESTAMP = re.compile(r"^[0-9]{1,20}\.[0-9]{1,10}$")
_FILE_ID = re.compile(r"^[A-Za-z0-9_-]{1,255}$")


class SlackRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


@dataclass(frozen=True)
class SlackGovernedAcquisitionConfigV1:
    authority: SlackInstallationAuthorityV1
    base_url: str
    http_limits: SourceHttpLimitsV1
    page_size: int = 100
    max_pages: int = 10_000
    max_messages_per_page: int = 200

    def __post_init__(self) -> None:
        if self.base_url.rstrip("/") != "https://slack.com":
            raise ValueError("governed Slack API origin must be https://slack.com")
        if (
            not 1 <= self.page_size <= 200
            or not 1 <= self.max_messages_per_page <= 200
            or not 1 <= self.max_pages <= 100000
        ):
            raise ValueError("Slack acquisition bounds are invalid")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


@dataclass(frozen=True)
class SlackProviderFreeAcquisitionConfigV1(SlackGovernedAcquisitionConfigV1):
    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        production_origin = (
            parsed.scheme == "https"
            and parsed.hostname == "slack.com"
            and parsed.port is None
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.query
            and not parsed.fragment
        )
        if not production_origin and (
            parsed.scheme != "http"
            or parsed.hostname is None
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("provider-free Slack base URL must be a literal loopback HTTP origin")
        if not production_origin:
            assert parsed.hostname is not None
            try:
                address = ipaddress.ip_address(parsed.hostname)
            except ValueError as error:
                raise ValueError(
                    "provider-free Slack base URL must use a literal loopback IP"
                ) from error
            if not address.is_loopback:
                raise ValueError("provider-free Slack base URL must use a literal loopback IP")
        if not 1 <= self.page_size <= 200 or not 1 <= self.max_messages_per_page <= 200:
            raise ValueError("Slack page bounds must be between 1 and 200")
        if not 1 <= self.max_pages <= 100_000:
            raise ValueError("Slack page count bound is invalid")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


class SlackResourcePageV1(Contract):
    installation_generation: int = Field(ge=1)
    resource_kind: NonBlank
    resource_id: NonBlank
    request_cursor: str | None
    next_cursor: str | None
    complete: bool
    raw_response: bytes
    raw_digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class SlackResourceClientV1:
    def __init__(
        self,
        configuration: SlackGovernedAcquisitionConfigV1,
        credential: SlackRuntimeCredentialV1,
        *,
        current_authority: Callable[[], SlackInstallationAuthorityV1],
        sleep: Callable[[float], None] = time.sleep,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        self._workspace_verified = False
        self._verified_restricted_conversations: set[str] = set()
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=SourceRuntimeCredentialV1(secret=credential.secret),
            limits=configuration.http_limits,
            sleep=sleep,
            credential_refresh=credential_refresh,
        )
        self._file_origin = (
            "https://files.slack.com"
            if configuration.base_url == "https://slack.com"
            else configuration.base_url
        )
        self._file_http = (
            SourceHttpClient(
                base_url=self._file_origin,
                credential=SourceRuntimeCredentialV1(secret=credential.secret),
                limits=configuration.http_limits,
                sleep=sleep,
                credential_refresh=credential_refresh,
            )
            if self._file_origin != configuration.base_url
            else self._http
        )

    @property
    def max_pages(self) -> int:
        return self._configuration.max_pages

    def assert_current_authority(self) -> None:
        if self._current_authority() != self._configuration.authority:
            raise SlackAcquisitionError("Slack installation authority changed during acquisition")

    def _get(
        self, path: str, *, query: Mapping[str, str | int] | None = None
    ) -> SourceJsonResponseV1:
        return get_with_slack_auth_refresh_v1(
            self._http, path, query=query, assert_current_authority=self.assert_current_authority
        )

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> SlackResourcePageV1:
        authority = self._configuration.authority
        if not authority.enabled:
            raise SlackAcquisitionError("Slack connector is disabled")
        if (
            resource.tenant_id != authority.tenant_id
            or resource.source_instance_id != authority.source_instance_id
            or resource.connector_installation_id != authority.connector_installation_id
            or resource.installation_generation != authority.installation_generation
            or resource.lane is not AcquisitionLaneV1.BACKFILL
            or resource.range_start is None
            or resource.range_end is None
        ):
            raise SlackAcquisitionError("Slack resource authority does not match configuration")
        file_identity = _parse_file_resource(resource.resource_id)
        if file_identity is not None:
            if cursor is not None:
                raise SlackAcquisitionError("Slack file resource cannot be paginated")
            channel, _message_timestamp, file_id, encoded_window = file_identity
            actual_window = (_micros(resource.range_start), _micros(resource.range_end))
            if encoded_window is not None and encoded_window != actual_window:
                raise SlackAcquisitionError("Slack file window does not match its range")
            if channel not in {item.channel_id for item in _selected_conversations(authority)}:
                raise SlackAcquisitionError("Slack file resource is outside trusted scope")
            self.assert_current_authority()
            self._assert_workspace()
            self._assert_restricted_conversation(channel)
            return self._fetch_file(resource, file_id=file_id)
        channel, parent, encoded_window = _parse_resource(resource.resource_id)
        actual_window = (_micros(resource.range_start), _micros(resource.range_end))
        if encoded_window is not None and encoded_window != actual_window:
            raise SlackAcquisitionError("Slack resource window does not match its range")
        if channel not in {item.channel_id for item in _selected_conversations(authority)}:
            raise SlackAcquisitionError("Slack channel resource is outside trusted scope")
        self.assert_current_authority()
        self._assert_workspace()
        self._assert_restricted_conversation(channel)
        query: dict[str, str | int] = {
            "channel": channel,
            "inclusive": "true",
            "limit": self._configuration.page_size,
            "oldest": _slack_timestamp(resource.range_start),
            "latest": _slack_timestamp(resource.range_end),
        }
        path = "/api/conversations.history"
        resource_kind = "slack_channel_history"
        if parent is not None:
            path = "/api/conversations.replies"
            resource_kind = "slack_thread_replies"
            query["ts"] = parent
        if cursor is not None:
            query["cursor"] = cursor
        try:
            response = self._get(path, query=query)
        except SourceAccessOrExistenceUnknown as error:
            raise SlackAcquisitionError("Slack channel access or existence is unknown") from error
        except SourceAuthenticationError as error:
            raise SlackAcquisitionError("Slack authentication failed") from error
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        payload = response.payload
        if payload.get("ok") is not True:
            raise SlackAcquisitionError("Slack rejected the read request")
        messages = payload.get("messages")
        if type(messages) is not list or len(messages) > self._configuration.max_messages_per_page:
            raise SlackAcquisitionError("Slack returned malformed or oversized message page")
        for value in messages:
            if type(value) is not dict:
                raise SlackAcquisitionError("Slack returned malformed message identity")
            timestamp = value.get("ts")
            if type(timestamp) is not str or _TIMESTAMP.fullmatch(timestamp) is None:
                raise SlackAcquisitionError("Slack returned malformed message identity")
        metadata = payload.get("response_metadata", {})
        if type(metadata) is not dict:
            raise SlackAcquisitionError("Slack returned malformed pagination metadata")
        raw_cursor = metadata.get("next_cursor")
        if raw_cursor in {None, ""}:
            next_cursor = None
        elif type(raw_cursor) is str and raw_cursor:
            next_cursor = raw_cursor
        else:
            raise SlackAcquisitionError("Slack returned malformed pagination cursor")
        has_more = payload.get("has_more")
        if has_more is not None and (
            type(has_more) is not bool or has_more != (next_cursor is not None)
        ):
            raise SlackAcquisitionError("Slack returned inconsistent pagination")
        self.assert_current_authority()
        return SlackResourcePageV1(
            installation_generation=authority.installation_generation,
            resource_kind=resource_kind,
            resource_id=resource.resource_id,
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=next_cursor is None,
            raw_response=response.raw,
            raw_digest=hashlib.sha256(response.raw).hexdigest(),
        )

    def _fetch_file(self, resource: AcquisitionResourceV1, *, file_id: str) -> SlackResourcePageV1:
        try:
            response = self._get("/api/files.info", query={"file": file_id})
        except SourceAccessOrExistenceUnknown as error:
            raise SlackAcquisitionError("Slack file access or existence is unknown") from error
        except SourceAuthenticationError as error:
            raise SlackAcquisitionError("Slack authentication failed") from error
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        if response.payload.get("ok") is False and response.payload.get("error") == "missing_scope":
            self.assert_current_authority()
            return SlackResourcePageV1(
                installation_generation=self._configuration.authority.installation_generation,
                resource_kind="slack_message_file_inaccessible",
                resource_id=resource.resource_id,
                request_cursor=None,
                next_cursor=None,
                complete=True,
                raw_response=response.raw,
                raw_digest=hashlib.sha256(response.raw).hexdigest(),
            )
        file = response.payload.get("file")
        if response.payload.get("ok") is not True or type(file) is not dict:
            raise SlackAcquisitionError("Slack returned malformed file metadata")
        size = file.get("size")
        url = file.get("url_private_download")
        if (
            file.get("id") != file_id
            or type(size) is not int
            or size < 0
            or size > self._configuration.http_limits.max_response_bytes
            or type(url) is not str
        ):
            raise SlackAcquisitionError("Slack returned malformed or oversized file metadata")
        parsed = urlsplit(url)
        base = urlsplit(self._file_origin)
        if (
            (parsed.scheme, parsed.hostname, parsed.port) != (base.scheme, base.hostname, base.port)
            or parsed.username is not None
            or parsed.password is not None
            or not parsed.path.startswith("/")
            or parsed.query
            or parsed.fragment
        ):
            raise SlackAcquisitionError("Slack file download origin is not trusted")
        try:
            downloaded = self._file_http.get_bytes(parsed.path)
        except SourceAccessOrExistenceUnknown as error:
            raise SlackAcquisitionError("Slack file access or existence is unknown") from error
        except SourceAuthenticationError as error:
            raise SlackAcquisitionError("Slack authentication failed") from error
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        if len(downloaded.raw) != size:
            raise SlackAcquisitionError("Slack file size changed during acquisition")
        self.assert_current_authority()
        return SlackResourcePageV1(
            installation_generation=self._configuration.authority.installation_generation,
            resource_kind="slack_message_file",
            resource_id=resource.resource_id,
            request_cursor=None,
            next_cursor=None,
            complete=True,
            raw_response=downloaded.raw,
            raw_digest=hashlib.sha256(downloaded.raw).hexdigest(),
        )

    def _assert_workspace(self) -> None:
        if self._workspace_verified:
            return
        try:
            response = self._get("/api/auth.test")
        except SourceAuthenticationError as error:
            raise SlackAcquisitionError("Slack authentication failed") from error
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        if (
            response.payload.get("ok") is not True
            or response.payload.get("team_id") != self._configuration.authority.workspace_id
        ):
            raise SlackAcquisitionError("Slack workspace identity does not match authority")
        authority = self._configuration.authority
        if authority.restricted_conversations and (
            response.payload.get("bot_id") is not None
            or response.payload.get("user_id") != authority.authorized_user_id
        ):
            raise SlackAcquisitionError("Slack restricted capture user identity does not match")
        self.assert_current_authority()
        self._workspace_verified = True

    def _assert_restricted_conversation(self, channel_id: str) -> None:
        expected = next(
            (
                item
                for item in self._configuration.authority.restricted_conversations
                if item.channel_id == channel_id
            ),
            None,
        )
        if expected is None or channel_id in self._verified_restricted_conversations:
            return
        try:
            response = self._get("/api/conversations.info", query={"channel": channel_id})
        except SourceAccessOrExistenceUnknown as error:
            raise SlackAcquisitionError(
                "Slack restricted conversation access or existence is unknown"
            ) from error
        except SourceAuthenticationError as error:
            raise SlackAcquisitionError("Slack authentication failed") from error
        except SourceHttpUnavailable as error:
            raise SlackAcquisitionUnavailable(
                "Slack provider is temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise SlackAcquisitionError(str(error)) from error
        value = response.payload.get("channel")
        if response.payload.get("ok") is not True or type(value) is not dict:
            raise SlackAcquisitionError("Slack returned malformed restricted conversation metadata")
        kind = _restricted_conversation_kind(value)
        if value.get("id") != channel_id or kind != expected.conversation_kind:
            raise SlackAcquisitionError(
                "Slack restricted conversation kind does not match authority"
            )
        if kind == "private_channel" and value.get("is_member") is not True:
            raise SlackAcquisitionError("Slack user is not a member of the restricted conversation")
        self.assert_current_authority()
        self._verified_restricted_conversations.add(channel_id)


@dataclass
class SlackGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    client: SlackResourceClientV1
    objects: SlackRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        try:
            lease = self.state.acquire_next_lease(
                self.installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            self.client.assert_current_authority()
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            cursor = self.state.cursor(self.installation, resource)
            if self.state.cycle_page_count(self.installation, resource) >= self.client.max_pages:
                raise SlackAcquisitionError("Slack resource page bound exceeded")
            capture_id = _capture_id(
                self.installation, resource, cursor.cursor_value, cursor.cursor_version
            )
            try:
                prior_attempt = self.state.capture_attempt(self.installation, capture_id)
                prior_command = self.state.capture_command(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                prior_attempt = None
                captured_at = now
            else:
                if not isinstance(prior_command, RawCaptureCommandV3):
                    raise SlackAcquisitionError(
                        "current Slack capture cannot resume a pre-V3 prepared attempt"
                    )
                captured_at = prior_command.captured_at
            resumed = self._resume_page(resource, capture_id)
            if resumed is None:
                page = self.client.fetch(resource, cursor=cursor.cursor_value)
                next_eligible = (
                    prior_attempt.next_eligible_at
                    if prior_attempt is not None
                    else (
                        now + timedelta(microseconds=1)
                        if not page.complete
                        else now + self.live_poll_interval
                    )
                )
            else:
                page, next_eligible = resumed
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=captured_at,
                ingress_kind=(
                    "slack_file" if page.resource_kind == "slack_message_file" else "slack_poll"
                ),
                resource_kind=page.resource_kind,
                resource_id=page.resource_id,
                stream_name="fyralis.v1.raw.slack",
            )
            attempt = self.state.prepare_capture(
                self.installation,
                lease,
                resource,
                command,
                page_digest=page.raw_digest,
                cursor_after=page.next_cursor,
                cycle_complete=page.complete,
                next_eligible_at=next_eligible,
                now=now,
            )
            if self.after_stage is not None:
                self.after_stage("capture_prepared")
            if attempt.receipt is None:
                receipt = capture_raw_page_v3(
                    command, page, objects=self.objects, broker=self.broker
                )
                self.state.record_custody(self.installation, lease, command, receipt, now=now)
            if self.after_stage is not None:
                self.after_stage("custody_recorded")
            self._register_threads(resource, page.raw_response, now=now)
            self._register_files(resource, page.raw_response, now=now)
            self.client.assert_current_authority()
            return self.state.advance_cursor(self.installation, lease, command.capture_id, now=now)
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _resume_page(
        self, resource: AcquisitionResourceV1, capture_id: str
    ) -> tuple[SlackResourcePageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        command = self.state.capture_command(self.installation, capture_id)
        if not isinstance(command, RawCaptureCommandV3):
            raise SlackAcquisitionError(
                "current Slack capture cannot resume a pre-V3 prepared attempt"
            )
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if hashlib.sha256(raw).hexdigest() != attempt.page_digest:
            raise SlackAcquisitionError("durable Slack raw custody failed integrity verification")
        return (
            SlackResourcePageV1(
                installation_generation=self.installation.installation_generation,
                resource_kind=command.resource_kind,
                resource_id=resource.resource_id,
                request_cursor=attempt.cursor_before,
                next_cursor=attempt.cursor_after,
                complete=attempt.cycle_complete,
                raw_response=raw,
                raw_digest=attempt.page_digest,
            ),
            attempt.next_eligible_at,
        )

    def _register_threads(
        self, parent_resource: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        if _parse_file_resource(parent_resource.resource_id) is not None:
            return
        channel, parent, encoded_window = _parse_resource(parent_resource.resource_id)
        if parent is not None:
            return
        payload = _closed_object(raw_page)
        messages = payload.get("messages")
        if type(messages) is not list:
            raise SlackAcquisitionError("Slack history page changed after validation")
        for value in messages:
            if type(value) is not dict:
                raise SlackAcquisitionError("Slack history page changed after validation")
            reply_count = value.get("reply_count", 0)
            if type(reply_count) is not int or reply_count < 0:
                raise SlackAcquisitionError("Slack returned malformed reply count")
            if reply_count == 0:
                continue
            timestamp = value.get("ts")
            if type(timestamp) is not str or _TIMESTAMP.fullmatch(timestamp) is None:
                raise SlackAcquisitionError("Slack returned malformed thread identity")
            if encoded_window is None:
                resource_id = f"channel/{channel}/thread/{timestamp}"
            else:
                start, end = encoded_window
                resource_id = f"channel/{channel}/thread/{timestamp}/window/{start}/{end}"
            self.state.register_resource(
                AcquisitionResourceV1(
                    tenant_id=parent_resource.tenant_id,
                    source_instance_id=parent_resource.source_instance_id,
                    connector_installation_id=parent_resource.connector_installation_id,
                    installation_generation=parent_resource.installation_generation,
                    resource_id=resource_id,
                    lane=AcquisitionLaneV1.BACKFILL,
                    range_start=parent_resource.range_start,
                    range_end=parent_resource.range_end,
                ),
                now=now + timedelta(microseconds=1),
            )

    def _register_files(
        self, parent_resource: AcquisitionResourceV1, raw_page: bytes, *, now: datetime
    ) -> None:
        if _parse_file_resource(parent_resource.resource_id) is not None:
            return
        channel, _parent, encoded_window = _parse_resource(parent_resource.resource_id)
        payload = _closed_object(raw_page)
        messages = payload.get("messages")
        if type(messages) is not list:
            raise SlackAcquisitionError("Slack history page changed after validation")
        for value in messages:
            if type(value) is not dict:
                raise SlackAcquisitionError("Slack history page changed after validation")
            timestamp = value.get("ts")
            if type(timestamp) is not str or _TIMESTAMP.fullmatch(timestamp) is None:
                raise SlackAcquisitionError("Slack returned malformed message identity")
            files = value.get("files", [])
            if type(files) is not list or len(files) > 100:
                raise SlackAcquisitionError("Slack returned malformed or oversized file list")
            for file in files:
                if type(file) is not dict:
                    raise SlackAcquisitionError("Slack returned malformed file identity")
                file_id = file.get("id")
                if type(file_id) is not str or _FILE_ID.fullmatch(file_id) is None:
                    raise SlackAcquisitionError("Slack returned malformed file identity")
                resource_id = f"file/{channel}/{timestamp}/{file_id}"
                if encoded_window is not None:
                    start, end = encoded_window
                    resource_id += f"/window/{start}/{end}"
                self.state.register_resource(
                    AcquisitionResourceV1(
                        tenant_id=parent_resource.tenant_id,
                        source_instance_id=parent_resource.source_instance_id,
                        connector_installation_id=parent_resource.connector_installation_id,
                        installation_generation=parent_resource.installation_generation,
                        resource_id=resource_id,
                        lane=AcquisitionLaneV1.BACKFILL,
                        range_start=parent_resource.range_start,
                        range_end=parent_resource.range_end,
                    ),
                    now=now + timedelta(microseconds=1),
                )


def slack_acquisition_installation_v1(
    authority: SlackInstallationAuthorityV1,
    *,
    authority_digest: str,
    credential_reference: str,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="slack",
        authority_digest=authority_digest,
        credential_reference=credential_reference,
        enabled=authority.enabled,
    )


def slack_initial_public_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: SlackInstallationAuthorityV1,
    as_of: datetime,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "slack"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Slack installation authority does not match acquisition installation")
    if as_of.tzinfo is None or as_of <= authority.approved_history_start:
        raise ValueError("Slack history range must be timezone-aware and increasing")
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=f"channel/{channel.channel_id}/history",
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=authority.approved_history_start.astimezone(UTC),
            range_end=as_of.astimezone(UTC),
        )
        for channel in authority.public_channels
    )


def slack_incremental_public_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: SlackInstallationAuthorityV1,
    range_start: datetime,
    range_end: datetime,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "slack"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Slack installation authority does not match acquisition installation")
    if (
        range_start.tzinfo is None
        or range_end.tzinfo is None
        or range_start < authority.approved_history_start
        or range_end <= range_start
    ):
        raise ValueError("Slack incremental range must be approved, timezone-aware, and increasing")
    normalized_start = range_start.astimezone(UTC)
    normalized_end = range_end.astimezone(UTC)
    start_micros = _micros(normalized_start)
    end_micros = _micros(normalized_end)
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=(f"channel/{channel.channel_id}/window/{start_micros}/{end_micros}"),
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=normalized_start,
            range_end=normalized_end,
        )
        for channel in authority.public_channels
    )


def slack_restricted_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: SlackInstallationAuthorityV1,
    range_start: datetime,
    range_end: datetime,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "slack"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Slack installation authority does not match acquisition installation")
    if not authority.restricted_conversations or authority.authorized_user_id is None:
        raise ValueError("Slack restricted resources require restricted human-user authority")
    if (
        range_start.tzinfo is None
        or range_end.tzinfo is None
        or range_start < authority.approved_history_start
        or range_end <= range_start
    ):
        raise ValueError("Slack restricted range must be approved, timezone-aware, and increasing")
    normalized_start = range_start.astimezone(UTC)
    normalized_end = range_end.astimezone(UTC)
    start_micros = _micros(normalized_start)
    end_micros = _micros(normalized_end)
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=(f"channel/{item.channel_id}/window/{start_micros}/{end_micros}"),
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=normalized_start,
            range_end=normalized_end,
        )
        for item in authority.restricted_conversations
    )


def _selected_conversations(
    authority: SlackInstallationAuthorityV1,
) -> tuple[SlackTrustedChannelV1, ...]:
    return (*authority.public_channels, *authority.restricted_conversations)


def _restricted_conversation_kind(value: dict[str, object]) -> str:
    flags = {
        "private_channel": value.get("is_private") is True
        and value.get("is_im") is not True
        and value.get("is_mpim") is not True,
        "direct_message": value.get("is_im") is True,
        "group_direct_message": value.get("is_mpim") is True,
    }
    matched = [kind for kind, enabled in flags.items() if enabled]
    if len(matched) != 1:
        raise SlackAcquisitionError("Slack restricted conversation kind is malformed")
    return matched[0]


def _parse_resource(value: str) -> tuple[str, str | None, tuple[int, int] | None]:
    parts = value.split("/")
    if len(parts) == 3 and parts[0] == "channel" and parts[2] == "history":
        return parts[1], None, None
    if (
        len(parts) == 5
        and parts[0] == "channel"
        and parts[2] == "window"
        and parts[3].isdigit()
        and parts[4].isdigit()
        and int(parts[4]) > int(parts[3])
    ):
        return parts[1], None, (int(parts[3]), int(parts[4]))
    if (
        len(parts) == 4
        and parts[0] == "channel"
        and parts[2] == "thread"
        and _TIMESTAMP.fullmatch(parts[3]) is not None
    ):
        return parts[1], parts[3], None
    if (
        len(parts) == 7
        and parts[0] == "channel"
        and parts[2] == "thread"
        and _TIMESTAMP.fullmatch(parts[3]) is not None
        and parts[4] == "window"
        and parts[5].isdigit()
        and parts[6].isdigit()
        and int(parts[6]) > int(parts[5])
    ):
        return parts[1], parts[3], (int(parts[5]), int(parts[6]))
    raise SlackAcquisitionError("malformed Slack public resource")


def _parse_file_resource(value: str) -> tuple[str, str, str, tuple[int, int] | None] | None:
    parts = value.split("/")
    if parts[0] != "file":
        return None
    if (
        len(parts) not in {4, 7}
        or not parts[1]
        or _TIMESTAMP.fullmatch(parts[2]) is None
        or _FILE_ID.fullmatch(parts[3]) is None
    ):
        raise SlackAcquisitionError("malformed Slack file resource")
    encoded_window = None
    if len(parts) == 7:
        if (
            parts[4] != "window"
            or not parts[5].isdigit()
            or not parts[6].isdigit()
            or int(parts[6]) <= int(parts[5])
        ):
            raise SlackAcquisitionError("malformed Slack file resource")
        encoded_window = (int(parts[5]), int(parts[6]))
    return parts[1], parts[2], parts[3], encoded_window


def _capture_id(
    installation: AcquisitionInstallationV1,
    resource: AcquisitionResourceV1,
    cursor: str | None,
    version: int,
) -> str:
    basis = {
        "cursor": cursor,
        "cursor_version": version,
        "installation_generation": installation.installation_generation,
        "resource_id": resource.resource_id,
        "source_instance_id": str(installation.source_instance_id),
        "tenant_id": str(installation.tenant_id),
    }
    return hashlib.sha256(
        json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:32]


def _slack_timestamp(value: datetime) -> str:
    return f"{int(value.timestamp())}.{value.microsecond:06d}"


def _micros(value: datetime) -> int:
    return int(value.astimezone(UTC).timestamp() * 1_000_000)


def _closed_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate Slack field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise SlackAcquisitionError("Slack page changed after validation") from error
    if type(value) is not dict:
        raise SlackAcquisitionError("Slack page changed after validation")
    return value
