"""Existing acquisition resources for one exact partial-update hydration."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.discord_gateway_hydration import (
    DiscordMessageHydrationHttpV1,
    normalize_discord_hydration_body_v1,
)
from fyralis.app.discord_gateway_ingestion import read_discord_gateway_capture_v1
from fyralis.app.discord_gateway_runtime import discord_gateway_selection_digest_v1
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import (
    _CurrentBroker,
    _CurrentObjects,
    discord_acquisition_installation_v1,
    read_discord_capture_context_v1,
)
from fyralis.app.source_activation_supervisor import NativeAcquisitionRunnerV1
from fyralis.connectors.discord.onboarding_http import _snowflake
from fyralis.connectors.discord.parsing import DiscordNativeIngestionError, parse_json_object_v1
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    NormalizationDlqReasonV1,
    NormalizationOutputV1,
    NormalizationRejected,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectMissing,
    RawObjectReader,
    RawObjectStore,
    capture_and_advance_raw_page_v3,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v3,
    raw_object_key_v3,
)
from fyralis.foundation import Contract

type Connect = Callable[[], Connection[Any]]
type Current = Callable[[], CurrentDiscordSelectionV1 | None]
_DONE = datetime.max.replace(tzinfo=UTC)


class DiscordHydrationTargetV1(Contract):
    channel_id: str
    message_id: str
    trigger_capture_id: str

    @property
    def resource_id(self) -> str:
        _snowflake(self.channel_id)
        _snowflake(self.message_id)
        if len(self.trigger_capture_id) != 32 or any(
            char not in "0123456789abcdef" for char in self.trigger_capture_id
        ):
            raise ValueError("Discord hydration trigger identity is invalid")
        return f"discord-hydrate:{self.channel_id}:{self.message_id}:{self.trigger_capture_id}"

    @classmethod
    def from_resource(cls, resource_id: str) -> DiscordHydrationTargetV1:
        values = resource_id.split(":")
        if len(values) != 4 or values[0] != "discord-hydrate":
            raise ValueError("Discord hydration resource is invalid")
        target = cls(channel_id=values[1], message_id=values[2], trigger_capture_id=values[3])
        if target.resource_id != resource_id:
            raise ValueError("Discord hydration resource identity changed")
        return target


def register_discord_hydration_target_v1(
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    selection: CurrentDiscordSelectionV1,
    command: RawCaptureCommandV3,
    raw: bytes,
    *,
    now: datetime,
) -> None:
    """Called only after original custody is recorded, before guild cursor advance."""
    value = parse_json_object_v1(raw)
    if value.get("t") != "MESSAGE_UPDATE":
        return
    data = value.get("d")
    if not isinstance(data, dict):
        raise ValueError("Discord hydration trigger data is invalid")
    selection.require_channel(
        guild_id=str(data.get("guild_id")), channel_id=str(data.get("channel_id"))
    )
    target = DiscordHydrationTargetV1(
        channel_id=str(data["channel_id"]),
        message_id=_snowflake(data.get("id")),
        trigger_capture_id=command.capture_id,
    )
    state.register_resource(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=target.resource_id,
            lane=AcquisitionLaneV1.LIVE,
        ),
        now=now,
    )


class DiscordHydrationCaptureV1(Contract):
    version: Literal["discord-selected-hydration-capture-v1"] = (
        "discord-selected-hydration-capture-v1"
    )
    selection_digest: str
    command: RawCaptureCommandV3
    target: DiscordHydrationTargetV1
    trigger_raw_digest: str
    trigger_captured_at: datetime
    body_digest: str
    body_base64: str

    def body(self) -> bytes:
        try:
            raw = base64.b64decode(self.body_base64, validate=True)
        except ValueError:
            raise SourceMalformedResponse("Discord hydration seal encoding is invalid") from None
        if hashlib.sha256(raw).hexdigest() != self.body_digest:
            raise SourceMalformedResponse("Discord hydration seal digest differs")
        return raw


def _seal_key(command: RawCaptureCommandV3) -> str:
    return raw_object_key_v3(
        command.model_copy(update={"resource_kind": "discord_hydration_context"})
    )


@dataclass
class _Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _trigger(
    connect: Connect,
    selection: CurrentDiscordSelectionV1,
    target: DiscordHydrationTargetV1,
    reader: RawObjectReader,
    credential_reference: str,
) -> tuple[RawCaptureCommandV3, str]:
    command, receipt, before, after = read_discord_gateway_capture_v1(
        connect, selection, target.trigger_capture_id, credential_reference=credential_reference
    )
    raw = reader.read(receipt.object_receipt.object_key)
    if (
        hashlib.sha256(raw).hexdigest() != receipt.page_digest
        or len(raw) != receipt.object_receipt.content_length
    ):
        raise SourceMalformedResponse("Discord hydration original trigger raw digest differs")
    try:
        value = parse_json_object_v1(raw)
    except DiscordNativeIngestionError:
        raise SourceMalformedResponse("Discord hydration original trigger is malformed") from None
    data = value.get("d")
    if (
        value.get("t") != "MESSAGE_UPDATE"
        or before is None
        or value.get("s") != after.cursor.sequence
        or not isinstance(data, dict)
        or data.get("id") != target.message_id
        or data.get("channel_id") != target.channel_id
        or data.get("guild_id") != selection.authority.guild_id
    ):
        raise SourceMalformedResponse("Discord hydration original trigger differs")
    selection.require_channel(guild_id=selection.authority.guild_id, channel_id=target.channel_id)
    return command, receipt.page_digest


class DiscordGovernedHydrationWorkerV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        connect: Connect,
        selection: CurrentDiscordSelectionV1,
        load_current: Current,
        confirm_projection: Callable[[CurrentDiscordSelectionV1], None],
        new_http: Callable[[CurrentDiscordSelectionV1], DiscordMessageHydrationHttpV1],
        credential_reference: str,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        owner_id: str,
        clock: Callable[[], datetime],
    ) -> None:
        self.state, self.connect, self.selection, self.load_current = (
            state,
            connect,
            selection,
            load_current,
        )
        self.confirm_projection, self.new_http = confirm_projection, new_http
        self.credential_reference, self.objects, self.reader, self.broker = (
            credential_reference,
            objects,
            reader,
            broker,
        )
        self.owner_id, self.clock = owner_id, clock
        self.installation = discord_acquisition_installation_v1(
            selection, credential_reference=credential_reference, maximum_concurrent_leases=2
        )
        self.lease: AcquisitionLeaseV1 | None = None
        self.now: datetime | None = None

    def _current(self) -> None:
        if self.load_current() != self.selection:
            raise SourceAuthenticationError("Discord hydration native selection changed")
        self.confirm_projection(self.selection)
        if self.lease is not None:
            assert self.now is not None
            self.state.assert_lease(self.installation, self.lease, now=max(self.now, self.clock()))

    def _next(self, now: datetime) -> str | None:
        with self.connect() as c:
            c.execute("SET TRANSACTION READ ONLY")
            row = c.execute(
                "SELECT resource_id FROM connector_runtime.ingestion_resources "
                "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
                "AND installation_generation=%s AND lane='live' AND enabled=true "
                "AND cycle_complete=false AND next_eligible_at<=%s "
                "AND resource_id LIKE 'discord-hydrate:%%' "
                "AND (lease_expires_at IS NULL OR lease_expires_at<=%s) "
                "ORDER BY next_eligible_at,resource_id LIMIT 1",
                (
                    self.installation.tenant_id,
                    self.installation.source_instance_id,
                    self.installation.connector_installation_id,
                    self.installation.installation_generation,
                    now,
                    now,
                ),
            ).fetchone()
        return None if row is None else str(row[0])

    def process_one(self, *, now: datetime) -> AcquisitionCaptureResultV1 | None:
        self.now = now
        self._current()
        resource_id = self._next(now)
        if resource_id is None:
            return None
        target = DiscordHydrationTargetV1.from_resource(resource_id)
        self.selection.require_channel(
            guild_id=self.selection.authority.guild_id, channel_id=target.channel_id
        )
        try:
            self.lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                resource_id=resource_id,
                now=now,
                ttl=timedelta(minutes=2),
            )
        except AcquisitionStateConflict as error:
            if str(error) in {
                "no acquisition resource is currently eligible",
                "installation lease concurrency limit reached",
            }:
                return None
            raise
        try:
            resource = self.state.resource_for_lease(self.installation, self.lease, now=now)
            attempt = self.state.capture_attempt(self.installation, target.trigger_capture_id)
            if attempt.status != "complete":
                self.state.defer_leased_resource(
                    self.installation,
                    self.lease,
                    next_eligible_at=now + timedelta(seconds=1),
                    now=now,
                )
                return None
            self._current()
            trigger, trigger_digest = _trigger(
                self.connect, self.selection, target, self.reader, self.credential_reference
            )
            cursor = self.state.cursor(self.installation, resource)
            capture_id = hashlib.sha256(
                f"{discord_gateway_selection_digest_v1(self.selection)}/{resource_id}/{cursor.cursor_version}".encode()
            ).hexdigest()[:32]
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=now,
                ingress_kind="discord_hydration",
                resource_kind="channel_message",
                resource_id=resource_id,
                stream_name="fyralis.v1.raw.discord",
            )
            try:
                prepared = self.state.capture_attempt(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                prepared = None
            self._current()
            try:
                sealed = self.reader.read(_seal_key(command))
            except (KeyError, RawObjectMissing):
                sealed = None
            if sealed is None:
                if prepared is not None:
                    raise SourceMalformedResponse(
                        "Discord hydration prepared capture lost its seal"
                    )
                self._current()
                raw = self.new_http(self.selection).fetch(
                    channel_id=target.channel_id, message_id=target.message_id
                )
                capture = DiscordHydrationCaptureV1(
                    selection_digest=discord_gateway_selection_digest_v1(self.selection),
                    command=command,
                    target=target,
                    trigger_raw_digest=trigger_digest,
                    trigger_captured_at=trigger.captured_at,
                    body_digest=hashlib.sha256(raw).hexdigest(),
                    body_base64=base64.b64encode(raw).decode("ascii"),
                )
                sealed = capture.model_dump_json().encode()
                if len(sealed) + len(raw) > self.selection.authority.limits.maximum_total_bytes:
                    raise SourceMalformedResponse(
                        "Discord hydration exceeds reviewed total byte bound"
                    )
                _CurrentObjects(self.objects, self._current).put_if_absent(
                    _seal_key(command), sealed, hashlib.sha256(sealed).hexdigest()
                )
            capture = DiscordHydrationCaptureV1.model_validate_json(sealed, strict=True)
            original = capture.command
            if (
                capture.selection_digest != discord_gateway_selection_digest_v1(self.selection)
                or capture.target != target
                or capture.trigger_raw_digest != trigger_digest
                or capture.trigger_captured_at != trigger.captured_at
                or original != command.model_copy(update={"captured_at": original.captured_at})
                or original.captured_at <= trigger.captured_at
            ):
                raise SourceMalformedResponse("Discord hydration sealed request context changed")
            raw = capture.body()
            if (
                len(raw) > self.selection.authority.limits.maximum_response_bytes
                or len(sealed) + len(raw) > self.selection.authority.limits.maximum_total_bytes
            ):
                raise SourceMalformedResponse("Discord hydration seal exceeds reviewed byte bound")
            self._current()
            return capture_and_advance_raw_page_v3(
                self.state,
                self.installation,
                self.lease,
                original,
                _Page(self.installation.installation_generation, raw, capture.body_digest),
                cursor_after=capture.model_copy(update={"body_base64": ""}).model_dump_json(),
                cycle_complete=True,
                next_eligible_at=_DONE,
                objects=_CurrentObjects(self.objects, self._current),
                broker=_CurrentBroker(self.broker, self._current),
                now=max(now, self.clock()),
                after_stage=lambda _stage: self._current(),
            )
        except SourceHttpUnavailable as error:
            self.state.defer_leased_resource(
                self.installation,
                self.lease,
                next_eligible_at=now + timedelta(seconds=max(1, error.retry_after_seconds)),
                now=now,
            )
            raise
        finally:
            self.state.release_lease(self.installation, self.lease, now=max(now, self.clock()))
            self.lease = None


class PersistedDiscordHydrationRawNormalizerV1:
    def __init__(
        self,
        *,
        read_connect: Connect,
        load_current: Current,
        reader: RawObjectReader,
        credential_reference: str,
    ) -> None:
        self.connect, self.load_current, self.reader = read_connect, load_current, reader
        self.credential_reference = credential_reference

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        selection = self.load_current()
        if selection is None:
            raise PermissionError("Discord hydration requires current native approval")
        if not isinstance(message, RawCaptureMessageV3) or any(
            getattr(message, name) != getattr(selection.authority, name)
            for name in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        ):
            raise NormalizationRejected(NormalizationDlqReasonV1.NORMALIZATION_REJECTED)
        try:
            target = DiscordHydrationTargetV1.from_resource(message.resource_id)
            selection.require_channel(
                guild_id=selection.authority.guild_id, channel_id=target.channel_id
            )
        except (ValueError, PermissionError):
            raise NormalizationRejected(NormalizationDlqReasonV1.NORMALIZATION_REJECTED) from None
        try:
            installation = discord_acquisition_installation_v1(
                selection,
                credential_reference=self.credential_reference,
                maximum_concurrent_leases=2,
            )
            command, digest, cursor_after = read_discord_capture_context_v1(
                self.connect, installation, message.capture_id
            )
            with self.connect() as c:
                c.execute("SET TRANSACTION READ ONLY")
                row = c.execute(
                    "SELECT a.status,a.receipt_payload,a.receipt_digest,a.cursor_before,"
                    "a.cursor_version_before "
                    "FROM connector_runtime.raw_capture_attempts a "
                    "WHERE a.tenant_id=%s AND a.source_instance_id=%s "
                    "AND a.connector_installation_id=%s "
                    "AND a.installation_generation=%s AND a.capture_id=%s",
                    (
                        installation.tenant_id,
                        installation.source_instance_id,
                        installation.connector_installation_id,
                        installation.installation_generation,
                        message.capture_id,
                    ),
                ).fetchone()
            if row is None or row[0] not in {"prepared", "custody_recorded", "complete"}:
                raise SourceMalformedResponse(
                    "Discord hydration requires complete original custody"
                )
            sealed = DiscordHydrationCaptureV1.model_validate_json(
                self.reader.read(_seal_key(command)), strict=True
            )
            trigger, trigger_digest = _trigger(
                self.connect, selection, target, self.reader, self.credential_reference
            )
            if (
                any(
                    getattr(message, name) != getattr(command, name)
                    for name in type(command).model_fields
                )
                or command.ingress_kind != "discord_hydration"
                or command.resource_kind != "channel_message"
                or command.capture_id
                != hashlib.sha256(
                    f"{discord_gateway_selection_digest_v1(selection)}/{message.resource_id}/{row[4]}".encode()
                ).hexdigest()[:32]
                or deserialize_raw_capture_message(delivery.message) != message
                or message.stream_name != delivery.stream_name
                or message.object_content_digest != digest
                or message.object_content_length != len(raw_page)
                or sealed.command != command
                or sealed.target != target
                or sealed.selection_digest != discord_gateway_selection_digest_v1(selection)
                or sealed.body() != raw_page
                or sealed.body_digest != digest
                or sealed.trigger_raw_digest != trigger_digest
                or sealed.trigger_captured_at != trigger.captured_at
                or command.captured_at <= trigger.captured_at
                or sealed.model_copy(update={"body_base64": ""}).model_dump_json() != cursor_after
                or raw_object_key_v3(command) != message.object_key
            ):
                raise SourceMalformedResponse(
                    "Discord hydration original request or raw lineage changed"
                )
            if row[1] is None:
                if row[0] != "prepared" or row[2] is not None:
                    raise SourceMalformedResponse("Discord hydration pending receipt is invalid")
            else:
                receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(row[1]), strict=True)
                expected_receipt = hashlib.sha256(
                    json.dumps(
                        receipt.model_dump(mode="json"),
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ).encode()
                ).hexdigest()
                if (
                    expected_receipt != row[2]
                    or receipt.page_digest != digest
                    or raw_broker_message_bytes_v3(receipt) != delivery.message
                    or any(
                        getattr(receipt, name) != getattr(command, name)
                        for name in type(command).model_fields
                    )
                ):
                    raise SourceMalformedResponse("Discord hydration original receipt differs")
            if row[0] in {"prepared", "custody_recorded"}:
                raise SourceHttpUnavailable("Discord hydration original custody is still pending")
            outputs = normalize_discord_hydration_body_v1(
                selection,
                message,
                raw_page,
                delivery,
                channel_id=target.channel_id,
                message_id=target.message_id,
            )
        except (ValueError, SourceMalformedResponse):
            raise NormalizationRejected(NormalizationDlqReasonV1.NORMALIZATION_REJECTED) from None
        if self.load_current() != selection:
            raise PermissionError("Discord hydration native approval changed during replay")
        return outputs


@dataclass
class DiscordGatewayAcquisitionRunnerV1:
    """Finite fairness: one hydration and one REST backfill unit per existing poll turn.

    The Gateway holds slot one. These synchronous units share slot two and never
    introduce another owner. Transient hydration failure cannot starve backfill;
    credential/selection failures stop before any further provider read.
    """

    hydration: DiscordGovernedHydrationWorkerV1
    backfill: NativeAcquisitionRunnerV1
    now: Callable[[], datetime]

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        pending = None
        try:
            self.hydration.process_one(now=self.now())
        except SourceHttpUnavailable as error:
            pending = error
        self.backfill.process_once(on_initial_backfill_complete=on_initial_backfill_complete)
        if pending is not None:
            raise pending
