"""Selected-channel Discord REST acquisition; Gateway remains a separate horizon."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.discord import (
    DiscordNativeExchangeV1,
    DiscordNativeRequestV1,
    DiscordOnboardingRestClientV1,
)
from fyralis.connectors.discord.normalization import (
    DiscordNativeControlV1,
    DiscordRawNormalizerV1,
    discord_authority_digest_v1,
)
from fyralis.connectors.discord.parsing import parse_json_array_v1, parse_message_v1
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    NormalizationDlqReasonV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationRejected,
    PostgresAcquisitionState,
    RawBroker,
    RawBrokerReceiptV1,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
    RawObjectMissing,
    RawObjectReader,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
    RawObjectStore,
    capture_and_advance_raw_page_v3,
    raw_object_key_v3,
)
from fyralis.foundation import Contract
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)

DISCORD_MANAGED_NORMALIZER_VERSION = "discord-native-v2"
DISCORD_MANAGED_REST_TRANSPORT_VERSION = "discord-managed-rest-transport-v1"
DISCORD_MANAGED_PRODUCER_VERSIONS = ProducerVersionsV1(
    connector_version="discord-native-v1",
    parser_version="v1",
    normalizer_version=DISCORD_MANAGED_NORMALIZER_VERSION,
)
_DISCORD_EPOCH_MILLISECONDS = 1_420_070_400_000


def discord_before_snowflake_v1(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Discord window must be timezone-aware")
    milliseconds = int(value.timestamp() * 1000) - _DISCORD_EPOCH_MILLISECONDS
    if milliseconds <= 0:
        raise ValueError("Discord window predates provider history")
    return str(milliseconds << 22)


def read_selected_discord_page_v1(
    selection: CurrentDiscordSelectionV1,
    *,
    channel_id: str,
    before: str,
    execute: Callable[[DiscordNativeRequestV1], DiscordNativeExchangeV1],
) -> bytes:
    """Deny unknown scope before HTTP; classify retryable outcomes without body leakage."""
    request = selection.message_request(channel_id=channel_id, before=before)
    try:
        exchange = execute(request)
    except RuntimeError as error:
        from urllib.error import URLError

        if isinstance(error.__cause__, (TimeoutError, URLError)):
            raise SourceHttpUnavailable("Discord bounded transport attempts exhausted") from error
        raise
    if exchange.status_code == 429:
        raise SourceHttpUnavailable(
            "Discord provider rate limit requires bounded rescheduling",
            retry_after_seconds=exchange.retry_after_seconds or 0,
        )
    if 500 <= exchange.status_code < 600:
        raise SourceHttpUnavailable("Discord provider is temporarily unavailable")
    if exchange.status_code == 401:
        raise SourceAuthenticationError("Discord bot credential is no longer authorized")
    if exchange.status_code in {403, 404}:
        raise SourceAccessOrExistenceUnknown(exchange.status_code)
    if exchange.status_code != 200:
        raise SourceMalformedResponse("Discord message read returned an unsupported status")
    if len(exchange.body) > selection.authority.limits.maximum_response_bytes:
        raise SourceMalformedResponse("Discord page exceeds its response byte bound")
    return exchange.body


def discord_page_position_v1(
    selection: CurrentDiscordSelectionV1,
    *,
    channel_id: str,
    before: str,
    raw: bytes,
    lower_bound: datetime,
) -> tuple[str, bool, int]:
    """Validate exact page identity and descending progress after raw sealing."""
    selection.require_channel(guild_id=selection.authority.guild_id, channel_id=channel_id)
    page = parse_json_array_v1(raw)
    if len(page) > selection.authority.limits.page_size:
        raise SourceMalformedResponse("Discord page exceeds its item bound")
    ids: list[int] = []
    reached_lower = False
    for value in page:
        if type(value) is not dict:
            raise SourceMalformedResponse("Discord message page contains a malformed item")
        item = dict(value)
        item.setdefault("guild_id", selection.authority.guild_id)
        record = parse_message_v1(item, selection.authority, expected_channel_id=channel_id)
        message_id = int(record.message_id)
        if message_id >= int(before) or (ids and message_id >= ids[-1]):
            raise SourceMalformedResponse("Discord page did not make descending progress")
        ids.append(message_id)
        reached_lower = reached_lower or record.created_at < lower_bound
    complete = len(page) < selection.authority.limits.page_size or reached_lower
    return str(ids[-1]) if ids else before, complete, len(page)


def discord_managed_capture_id_v1(
    selection: CurrentDiscordSelectionV1, *, channel_id: str, lane: str, cursor_version: int
) -> str:
    selection.require_channel(guild_id=selection.authority.guild_id, channel_id=channel_id)
    authority = selection.authority
    return hashlib.sha256(
        json.dumps(
            [
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
                channel_id,
                lane,
                cursor_version,
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()[:32]


# Source-owned sealing preserves the exact provider body and its original read
# context before parsing, including a crash before the generic attempt is prepared.


class DiscordRestPositionV1(Contract):
    lower_bound: datetime
    upper_bound: datetime
    next_before: str


class DiscordRestCaptureV1(Contract):
    schema_version: Literal["discord-managed-rest-transport-v1"] = (
        "discord-managed-rest-transport-v1"
    )
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int
    capture_id: str
    response_body_digest: str
    channel_id: str
    before: str
    lower_bound: datetime
    upper_bound: datetime
    captured_at: datetime
    response_body_base64: str

    def body(self) -> bytes:
        try:
            raw = base64.b64decode(self.response_body_base64, validate=True)
            if hashlib.sha256(raw).hexdigest() != self.response_body_digest:
                raise ValueError("digest")
            return raw
        except ValueError as error:
            raise SourceMalformedResponse("Discord sealed body is malformed") from error


@dataclass
class _DiscordPage:
    installation_generation: int
    raw_response: bytes

    raw_digest: str = field(init=False)

    def __post_init__(self) -> None:
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def discord_acquisition_installation_v1(
    selection: CurrentDiscordSelectionV1,
    *,
    credential_reference: str,
    maximum_concurrent_leases: Literal[1, 2] = 1,
) -> AcquisitionInstallationV1:
    if type(maximum_concurrent_leases) is not int or maximum_concurrent_leases not in {1, 2}:
        raise ValueError("Discord acquisition supports one legacy or two managed Gateway slots")
    authority = selection.authority
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="discord",
        authority_digest=discord_authority_digest_v1(authority),
        credential_reference=credential_reference,
        enabled=True,
        max_concurrent_leases=maximum_concurrent_leases,
    )


@dataclass
class _CurrentObjects:
    objects: RawObjectStore
    check: Callable[[], None]

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        self.check()
        return self.objects.put_if_absent(key, content, content_digest)


@dataclass
class _CurrentBroker:
    broker: RawBroker
    check: Callable[[], None]

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        self.check()
        return self.broker.publish_confirmed(
            stream_name=stream_name,
            message_key=message_key,
            message=message,
            partition_key=partition_key,
        )


@dataclass
class DiscordGovernedRestWorkerV1:
    state: PostgresAcquisitionState
    selection: CurrentDiscordSelectionV1
    load_current: Callable[[], CurrentDiscordSelectionV1 | None]
    credential_reference: str
    new_client: Callable[[CurrentDiscordSelectionV1, int], DiscordOnboardingRestClientV1]
    objects: RawObjectStore
    reader: RawObjectReader
    broker: RawBroker
    owner_id: str
    maximum_concurrent_leases: Literal[1, 2] = 1
    backfill_only: bool = False
    confirm_projection: Callable[[CurrentDiscordSelectionV1], None] | None = None
    poll_interval: timedelta = timedelta(minutes=1)
    live_overlap: timedelta = timedelta(minutes=15)
    lease_ttl: timedelta = timedelta(minutes=5)
    failure_retry_interval: timedelta = timedelta(seconds=30)
    _clients: dict[tuple[str, AcquisitionLaneV1], tuple[int, DiscordOnboardingRestClientV1]] = (
        field(default_factory=dict, init=False, repr=False)
    )

    @property
    def installation(self) -> AcquisitionInstallationV1:
        return discord_acquisition_installation_v1(
            self.selection,
            credential_reference=self.credential_reference,
            maximum_concurrent_leases=self.maximum_concurrent_leases,
        )

    def _assert_current(self) -> None:
        if self.load_current() != self.selection:
            raise PermissionError("Discord current native selection changed")
        if self.confirm_projection is not None:
            self.confirm_projection(self.selection)

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        discord_before_snowflake_v1(now)
        self._assert_current()
        installation = self.installation
        lease = None
        resource_ids: tuple[str | None, ...] = (
            self.selection.selected_channel_ids if self.backfill_only else (None,)
        )
        for resource_id in resource_ids:
            try:
                lease = self.state.acquire_next_lease(
                    installation,
                    owner_id=self.owner_id,
                    now=now,
                    ttl=self.lease_ttl,
                    resource_id=resource_id,
                )
                break
            except AcquisitionStateConflict as error:
                if str(error) != "no acquisition resource is currently eligible":
                    raise
        if lease is None:
            return None
        try:
            resource = self.state.resource_for_lease(installation, lease, now=now)
            if self.backfill_only and resource.lane is not AcquisitionLaneV1.BACKFILL:
                raise PermissionError("Gateway composition must retire REST LIVE acquisition")
            channel_id = resource.resource_id
            self.selection.require_channel(
                guild_id=self.selection.authority.guild_id, channel_id=channel_id
            )
            cursor = self.state.cursor(installation, resource)
            capture_id = discord_managed_capture_id_v1(
                self.selection,
                channel_id=channel_id,
                lane=resource.lane.value,
                cursor_version=cursor.cursor_version,
            )
            command = RawCaptureCommandV3(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                capture_id=capture_id,
                captured_at=now,
                ingress_kind="discord_rest",
                resource_kind="channel_messages",
                resource_id=channel_id,
                stream_name="fyralis.v1.raw.discord",
            )
            try:
                attempt = self.state.capture_attempt(installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                attempt = None
            try:
                sealed = self.reader.read(raw_object_key_v3(command))
            except (KeyError, RawObjectMissing):
                if attempt is not None:
                    raise SourceMalformedResponse(
                        "Discord prepared capture lost sealed custody"
                    ) from None
                sealed = None
            limits = self.selection.authority.limits
            _, active = self.state.cycle_attempt_history(installation, resource)
            prior_bytes = sum(
                value.receipt.object_receipt.content_length
                for value in active
                if value.receipt is not None
            )
            # Every nonterminal page is full. This conservative durable upper bound
            # survives owner replacement without adding source counters or a queue.
            prior_items = len(active) * limits.page_size
            if (
                len(active) >= limits.maximum_calls
                or prior_items + limits.page_size > limits.maximum_items
            ):
                raise SourceMalformedResponse("Discord durable cycle exceeds call or item bound")
            if sealed is None:
                if cursor.cursor_value is not None and not cursor.cycle_complete:
                    position = DiscordRestPositionV1.model_validate_json(
                        cursor.cursor_value, strict=True
                    )
                    lower, upper, before = (
                        position.lower_bound,
                        position.upper_bound,
                        position.next_before,
                    )
                else:
                    lower_candidate = (
                        resource.range_start
                        if resource.lane is AcquisitionLaneV1.BACKFILL
                        else now - self.live_overlap
                    )
                    upper_candidate = (
                        resource.range_end if resource.lane is AcquisitionLaneV1.BACKFILL else now
                    )
                    if lower_candidate is None or upper_candidate is None:
                        raise SourceMalformedResponse("Discord historical bounds are unavailable")
                    lower, upper = lower_candidate, upper_candidate
                    before = discord_before_snowflake_v1(upper)
                cycle = cursor.cursor_version - len(active)
                key = (channel_id, resource.lane)
                saved = self._clients.get(key)
                if saved is None or saved[0] != cycle:
                    saved = (
                        cycle,
                        self.new_client(self.selection, limits.maximum_calls - len(active)),
                    )
                    self._clients[key] = saved
                raw = read_selected_discord_page_v1(
                    self.selection, channel_id=channel_id, before=before, execute=saved[1].execute
                )
                self._assert_current()
                capture = DiscordRestCaptureV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    connector_installation_id=installation.connector_installation_id,
                    installation_generation=installation.installation_generation,
                    capture_id=capture_id,
                    response_body_digest=hashlib.sha256(raw).hexdigest(),
                    channel_id=channel_id,
                    before=before,
                    lower_bound=lower,
                    upper_bound=upper,
                    captured_at=now,
                    response_body_base64=base64.b64encode(raw).decode("ascii"),
                )
                sealed = capture.model_dump_json().encode()
                if prior_bytes + len(sealed) > limits.maximum_total_bytes:
                    raise SourceMalformedResponse("Discord durable cycle exceeds byte bound")
                self._assert_current()
                receipt = self.objects.put_if_absent(
                    raw_object_key_v3(command), sealed, hashlib.sha256(sealed).hexdigest()
                )
                if (
                    receipt.object_key != raw_object_key_v3(command)
                    or receipt.content_digest != hashlib.sha256(sealed).hexdigest()
                    or receipt.content_length != len(sealed)
                ):
                    raise SourceMalformedResponse("Discord seal returned inconsistent custody")
            if (
                len(sealed) > 2 * limits.maximum_response_bytes + 8192
                or prior_bytes + len(sealed) > limits.maximum_total_bytes
            ):
                raise SourceMalformedResponse("Discord sealed custody exceeds byte bounds")
            if attempt is not None and hashlib.sha256(sealed).hexdigest() != attempt.page_digest:
                raise SourceMalformedResponse("Discord sealed bytes differ from prepared capture")
            capture = DiscordRestCaptureV1.model_validate_json(sealed, strict=True)
            if any(
                getattr(capture, name) != getattr(command, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                    "capture_id",
                )
            ):
                raise SourceMalformedResponse("Discord sealed source authority changed")
            if resource.lane is AcquisitionLaneV1.BACKFILL and (
                capture.lower_bound != resource.range_start
                or capture.upper_bound != resource.range_end
            ):
                raise SourceMalformedResponse("Discord sealed historical window changed")
            if capture.channel_id != channel_id or capture.lower_bound >= capture.upper_bound:
                raise SourceMalformedResponse("Discord sealed capture context changed")
            if any(
                value.tzinfo is None or value.utcoffset() is None
                for value in (capture.lower_bound, capture.upper_bound, capture.captured_at)
            ):
                raise SourceMalformedResponse("Discord sealed clock is not timezone-aware")
            if cursor.cursor_value is not None and not cursor.cycle_complete:
                expected_before = DiscordRestPositionV1.model_validate_json(
                    cursor.cursor_value, strict=True
                ).next_before
            else:
                expected_before = discord_before_snowflake_v1(capture.upper_bound)
            if capture.before != expected_before:
                raise SourceMalformedResponse("Discord sealed request cursor changed")
            command = command.model_copy(update={"captured_at": capture.captured_at})
            next_before, complete, _ = discord_page_position_v1(
                self.selection,
                channel_id=channel_id,
                before=capture.before,
                raw=capture.body(),
                lower_bound=capture.lower_bound,
            )
            context = DiscordRestPositionV1(
                lower_bound=capture.lower_bound,
                upper_bound=capture.upper_bound,
                next_before=next_before,
            )
            self._assert_current()
            result = capture_and_advance_raw_page_v3(
                self.state,
                installation,
                lease,
                command,
                _DiscordPage(installation.installation_generation, sealed),
                cursor_after=context.model_dump_json(),
                cycle_complete=complete,
                next_eligible_at=(
                    attempt.next_eligible_at
                    if attempt is not None
                    else (now + self.poll_interval if complete else now + timedelta(microseconds=1))
                ),
                objects=_CurrentObjects(self.objects, self._assert_current),
                broker=_CurrentBroker(self.broker, self._assert_current),
                now=now,
                after_stage=lambda _stage: self._assert_current(),
            )
            self._assert_current()
            return result
        except SourceHttpUnavailable as error:
            self.state.defer_leased_resource(
                installation,
                lease,
                next_eligible_at=now
                + max(self.failure_retry_interval, timedelta(seconds=error.retry_after_seconds)),
                now=now,
            )
            raise
        finally:
            self.state.release_lease(installation, lease, now=now)


def read_discord_capture_context_v1(
    connect: Callable[[], Connection[Any]],
    installation: AcquisitionInstallationV1,
    capture_id: str,
) -> tuple[RawCaptureCommandV3, str, str]:
    """Read replay context without acquiring writer locks or changing native authority."""
    key = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
    )
    with connect() as c:
        current = c.execute(
            "SELECT installation_generation,source_type,authority_digest,credential_reference,"
            "max_concurrent_leases,enabled,paused FROM connector_runtime.ingestion_installations "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
            key,
        ).fetchone()
        if current != (
            installation.installation_generation,
            "discord",
            installation.authority_digest,
            installation.credential_reference,
            installation.max_concurrent_leases,
            True,
            False,
        ):
            raise PermissionError("Discord replay requires its exact current native installation")
        row = c.execute(
            "SELECT command_payload,command_digest,page_digest,cursor_after,resource_id "
            "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
            "AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s AND capture_id=%s",
            (*key, installation.installation_generation, capture_id),
        ).fetchone()
    if row is None or row[3] is None:
        raise SourceMalformedResponse("Discord replay lacks durable attempt context")
    command = RawCaptureCommandV3.model_validate_json(json.dumps(row[0]), strict=True)
    digest = hashlib.sha256(
        json.dumps(
            command.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    if digest != row[1] or command.resource_id != row[4] or command.capture_id != capture_id:
        raise SourceMalformedResponse("Discord durable command identity or digest differs")
    return command, row[2], row[3]


class PersistedDiscordRestRawNormalizerV1:
    """Decode exact sealed transport only with its durable source attempt context."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        producer_versions: ProducerVersionsV1,
        credential_reference: str,
        read_connect: Callable[[], Connection[Any]] | None = None,
        maximum_concurrent_leases: Literal[1, 2] = 1,
    ) -> None:
        self._read_connect = read_connect
        self.maximum_concurrent_leases = maximum_concurrent_leases
        self.credential_reference = credential_reference
        if producer_versions.normalizer_version != DISCORD_MANAGED_NORMALIZER_VERSION:
            raise ValueError("Discord managed replay requires its exact normalizer version")
        self._state, self._load_current, self._versions = state, load_current, producer_versions

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        selection = self._load_current()
        if selection is None:
            raise PermissionError("Discord current native replay authority is unavailable")
        authority = selection.authority
        if not isinstance(message, RawCaptureMessageV3) or (
            any(
                getattr(message, name) != getattr(authority, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                )
            )
            or message.resource_id not in selection.selected_channel_ids
        ):
            raise NormalizationRejected(NormalizationDlqReasonV1.NORMALIZATION_REJECTED)
        selection.require_channel(guild_id=authority.guild_id, channel_id=message.resource_id)
        if (
            message.ingress_kind != "discord_rest"
            or message.resource_kind != "channel_messages"
            or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
            or message.object_content_length != len(raw_page)
            or len(raw_page) > 2 * authority.limits.maximum_response_bytes + 8192
        ):
            raise SourceMalformedResponse("Discord sealed transport custody differs")
        capture = DiscordRestCaptureV1.model_validate_json(raw_page, strict=True)
        if (
            any(
                getattr(capture, name) != getattr(message, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                    "capture_id",
                    "captured_at",
                )
            )
            or capture.channel_id != message.resource_id
        ):
            raise PermissionError("Discord sealed context differs from raw custody")
        # The credential locator is needed only to read existing generic acquisition
        # authority. It never resolves a provider credential or performs a provider read.
        installation = self._installation(selection)
        if self._read_connect is not None:
            command, page_digest, cursor_after = read_discord_capture_context_v1(
                self._read_connect,
                installation,
                message.capture_id,
            )
        else:
            attempt = self._state.capture_attempt(installation, message.capture_id)
            stored_command = self._state.capture_command(installation, message.capture_id)
            if not isinstance(stored_command, RawCaptureCommandV3):
                raise SourceMalformedResponse("Discord durable replay command must be rawV3")
            command = stored_command
            page_digest, cursor_after = attempt.page_digest, attempt.cursor_after or ""
            if attempt.resource_id != message.resource_id:
                raise SourceMalformedResponse("Discord durable resource differs from custody")
        if not isinstance(command, RawCaptureCommandV3) or (
            raw_object_key_v3(command) != message.object_key
            or command.captured_at != message.captured_at
            or page_digest != message.object_content_digest
            or command.resource_id != message.resource_id
        ):
            raise SourceMalformedResponse("Discord durable replay attempt differs from custody")
        position = DiscordRestPositionV1.model_validate_json(cursor_after or "", strict=True)
        if (
            position.lower_bound != capture.lower_bound
            or position.upper_bound != capture.upper_bound
        ):
            raise SourceMalformedResponse("Discord replay window differs from durable cursor")
        outputs = normalize_discord_rest_capture_v1(
            selection,
            capture,
            message,
            delivery,
            producer_versions=self._versions,
        )
        if self._load_current() != selection:
            raise PermissionError("Discord native selection changed during raw replay")
        return outputs

    def _installation(self, selection: CurrentDiscordSelectionV1) -> AcquisitionInstallationV1:
        # Bound by the root's exact managed activation configuration, never provider
        # payloads. A replay reader must be composed with the same opaque locator.
        return discord_acquisition_installation_v1(
            selection,
            credential_reference=self.credential_reference,
            maximum_concurrent_leases=self.maximum_concurrent_leases,
        )


def normalize_discord_rest_capture_v1(
    selection: CurrentDiscordSelectionV1,
    capture: DiscordRestCaptureV1,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
    *,
    producer_versions: ProducerVersionsV1,
) -> tuple[NormalizationOutputV1, ...]:
    """Decode source-validated original custody without any mutable store lookup."""
    authority = selection.authority
    selection.require_channel(guild_id=authority.guild_id, channel_id=capture.channel_id)
    body = capture.body()
    if len(body) > authority.limits.maximum_response_bytes:
        raise SourceMalformedResponse("Discord replay provider body exceeds byte bound")
    inner = message.model_copy(
        update={
            "object_content_digest": hashlib.sha256(body).hexdigest(),
            "object_content_length": len(body),
        }
    )
    outputs = DiscordRawNormalizerV1(authority, producer_versions=producer_versions)(
        inner, body, delivery
    )
    accepted: list[NormalizationOutputV1] = []
    for output in outputs:
        if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
            continue
        envelope = deserialize_normalized_envelope(output.payload)
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise SourceMalformedResponse("Discord REST replay produced an unsupported envelope")
        created = envelope.root.payload.source_created_at
        if created is None or not capture.lower_bound <= created < capture.upper_bound:
            continue
        root = envelope.root.model_copy(
            update={
                "raw_lineage": envelope.root.raw_lineage.model_copy(
                    update={"raw_content_digest": message.object_content_digest}
                )
            }
        )
        envelope = envelope.model_copy(update={"root": root})
        accepted.append(
            output.model_copy(update={"payload": serialize_normalized_envelope_v1(envelope)})
        )
    if accepted:
        return tuple(accepted)
    control = (
        DiscordNativeControlV1(
            authority_digest=discord_authority_digest_v1(authority),
            raw_digest=message.object_content_digest,
            resource_kind=message.resource_kind,
            resource_id=message.resource_id,
        )
        .model_dump_json()
        .encode()
    )
    return (
        NormalizationOutputV1(
            stream_name="fyralis.v1.control.discord",
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=hashlib.sha256(control).hexdigest(),
            payload=control,
        ),
    )


class DiscordActivationBindingProviderV1:
    """Discover only current reviewed channel resources; preserve original bounds."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        load_lifecycle: Callable[[CurrentDiscordSelectionV1], SourceConnectionLifecycleV1 | None],
        new_client: Callable[[CurrentDiscordSelectionV1, int], DiscordOnboardingRestClientV1],
        credential_reference: str,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        backfill_start: datetime,
        backfill_end: datetime,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        confirm_projection: Callable[[CurrentDiscordSelectionV1], None] | None = None,
        gateway_managed: bool = False,
    ) -> None:
        discord_before_snowflake_v1(backfill_start)
        discord_before_snowflake_v1(backfill_end)
        if backfill_start >= backfill_end or not owner_id.strip():
            raise ValueError("Discord requires ordered historical bounds and an owner")
        if not credential_reference.startswith("secret://"):
            raise ValueError("Discord managed credential reference must be opaque")
        self._state, self._load_current, self._load_lifecycle = state, load_current, load_lifecycle
        self._new_client, self._reference = new_client, credential_reference
        self._objects, self._reader, self._broker = objects, reader, broker
        self._start, self._end, self._owner, self._now = backfill_start, backfill_end, owner_id, now
        self._confirm_projection = confirm_projection
        self._gateway_managed = gateway_managed
        self._selection: CurrentDiscordSelectionV1 | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        current = self._load_current()
        if current is None:
            return ()
        lifecycle = self._load_lifecycle(current)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if (
            snapshot.state not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
            or snapshot.connector_installation_id != current.authority.connector_installation_id
            or snapshot.installation_generation != current.authority.installation_generation
            or snapshot.selected_scope_ids != current.selected_channel_ids
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._reference
        ):
            raise PermissionError("Discord binding differs from current native lifecycle")
        if self._selection != current:
            self._runner = self._build(current)
            self._selection = current
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build(self, current: CurrentDiscordSelectionV1) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        installation = discord_acquisition_installation_v1(
            current,
            credential_reference=self._reference,
            maximum_concurrent_leases=2 if self._gateway_managed else 1,
        )
        if self._load_current() != current:
            raise PermissionError("Discord native selection changed before registration")
        self._state.register_installation(installation, now=observed_at)
        if self._gateway_managed:
            # Hydration jobs share the LIVE lane with the Gateway. They are not
            # legacy REST polling, and must survive reconstruction after an edit.
            from fyralis.app.discord_gateway_hydration_runtime import DiscordHydrationTargetV1

            for live_resource in self._state.registered_resources(installation):
                if (
                    live_resource.lane is not AcquisitionLaneV1.LIVE
                    or live_resource.resource_id
                    == f"discord-gateway-guild:{current.authority.guild_id}"
                ):
                    continue
                try:
                    target = DiscordHydrationTargetV1.from_resource(live_resource.resource_id)
                except ValueError:
                    raise PermissionError(
                        "Gateway composition requires reviewed REST LIVE retirement"
                    ) from None
                current.require_channel(
                    guild_id=current.authority.guild_id, channel_id=target.channel_id
                )
        backfills: list[AcquisitionResourceV1] = []
        for channel in current.selected_channel_ids:
            for lane in (
                (AcquisitionLaneV1.BACKFILL,)
                if self._gateway_managed
                else (AcquisitionLaneV1.BACKFILL, AcquisitionLaneV1.LIVE)
            ):
                if self._load_current() != current:
                    raise PermissionError("Discord native selection changed during registration")
                resource = self._state.registered_resource(
                    installation, resource_id=channel, lane=lane
                )
                if resource is None:
                    resource = AcquisitionResourceV1(
                        tenant_id=installation.tenant_id,
                        source_instance_id=installation.source_instance_id,
                        connector_installation_id=installation.connector_installation_id,
                        installation_generation=installation.installation_generation,
                        resource_id=channel,
                        lane=lane,
                        range_start=self._start if lane is AcquisitionLaneV1.BACKFILL else None,
                        range_end=self._end if lane is AcquisitionLaneV1.BACKFILL else None,
                    )
                    self._state.register_resource(resource, now=observed_at)
                if lane is AcquisitionLaneV1.BACKFILL:
                    backfills.append(resource)
        worker = DiscordGovernedRestWorkerV1(
            state=self._state,
            selection=current,
            load_current=self._load_current,
            credential_reference=self._reference,
            new_client=self._new_client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            owner_id=self._owner,
            confirm_projection=self._confirm_projection,
            maximum_concurrent_leases=2 if self._gateway_managed else 1,
            backfill_only=self._gateway_managed,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            tuple(
                durable_cycle_complete_probe_v1(self._state, installation, value)
                for value in backfills
            ),
            now=self._now,
        )
