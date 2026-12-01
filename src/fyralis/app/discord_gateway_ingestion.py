"""SELECT-only managed Gateway replay and exact original-custody lifecycle controls."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.authorization import AuthorizationCoordinator, ItemLifecycleAuthorizationV1
from fyralis.app.discord_gateway_runtime import (
    DiscordGatewayPositionV1,
    discord_gateway_selection_digest_v1,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.managed_native_chat_authority import current_managed_chat_authority_v2
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    discord_acquisition_installation_v1,
    read_discord_capture_context_v1,
)
from fyralis.connectors.discord import DiscordGatewayCursorV1
from fyralis.connectors.discord.normalization import DiscordNativeControlV1, DiscordRawNormalizerV1
from fyralis.connectors.discord.parsing import parse_gateway_dispatch_v1, parse_json_object_v1
from fyralis.connectors.http import SourceHttpUnavailable, SourceMalformedResponse
from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    RawObjectReceiptV3,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v3,
    raw_object_key_v3,
)
from fyralis.connectors.runtime.types import raw_broker_message_for_capture_v3
from fyralis.foundation import Contract
from fyralis.ingestion import AuthorityAssertionV1, RawLineageV1, TrustedNativeChatAuthorityV1

type ConnectionFactory = Callable[[], Connection[Any]]
type SelectionLoader = Callable[[], CurrentDiscordSelectionV1 | None]


def _digest(value: Contract) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


class DiscordGatewayControlV2(Contract):
    schema_version: Literal["discord-managed-gateway-control-v2"] = (
        "discord-managed-gateway-control-v2"
    )
    authority_assertion: AuthorityAssertionV1
    captured_at: datetime
    capture_id: str
    raw_lineage: RawLineageV1
    observation: DiscordNativeControlV1


def read_discord_gateway_capture_v1(
    connect: ConnectionFactory,
    selection: CurrentDiscordSelectionV1,
    capture_id: str,
    *,
    credential_reference: str,
    maximum_concurrent_leases: Literal[1, 2] = 2,
    incoming: RawCaptureMessageV3 | None = None,
    incoming_wire: bytes | None = None,
) -> tuple[
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    DiscordGatewayPositionV1 | None,
    DiscordGatewayPositionV1,
]:
    """Read immutable original context; exact pending originals hold without publication."""
    installation = discord_acquisition_installation_v1(
        selection,
        credential_reference=credential_reference,
        maximum_concurrent_leases=maximum_concurrent_leases,
    )
    command, page_digest, cursor_after = read_discord_capture_context_v1(
        connect, installation, capture_id
    )
    with connect() as c:
        c.execute("SET TRANSACTION READ ONLY")
        row = c.execute(
            "SELECT status,receipt_payload,receipt_digest,cursor_before,cursor_version_before,lane "
            "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
            "AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s AND capture_id=%s",
            (
                installation.tenant_id,
                installation.source_instance_id,
                installation.connector_installation_id,
                installation.installation_generation,
                capture_id,
            ),
        ).fetchone()
    if (
        row is None
        or row[0] not in {"prepared", "custody_recorded", "complete"}
        or row[5] != "live"
    ):
        raise SourceMalformedResponse("Gateway replay requires known original live custody")
    receipt = None
    if row[0] == "prepared":
        if row[1] is not None or row[2] is not None:
            raise SourceMalformedResponse("Gateway prepared custody has an unexpected receipt")
    else:
        receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(row[1]), strict=True)
    after = DiscordGatewayPositionV1.model_validate_json(cursor_after, strict=True)
    before = (
        None
        if row[3] is None
        else DiscordGatewayPositionV1.model_validate_json(row[3], strict=True)
    )
    digest = discord_gateway_selection_digest_v1(selection)
    if (
        (
            receipt is not None
            and (
                _digest(receipt) != row[2]
                or receipt.page_digest != page_digest
                or any(
                    getattr(receipt, name) != getattr(command, name)
                    for name in type(command).model_fields
                )
            )
        )
        or command.ingress_kind != "discord_gateway"
        or command.resource_kind != "discord_gateway_dispatch"
        or command.resource_id != f"discord-gateway-guild:{selection.authority.guild_id}"
        or command.stream_name != "fyralis.v1.raw.discord"
        or after.selection_digest != digest
        or after.last_dispatch_digest != page_digest
        or (before is None) != (row[4] == 0)
        or (
            before is not None
            and (
                before.selection_digest != digest
                or before.cursor.session_id != after.cursor.session_id
                or before.cursor.resume_gateway_url != after.cursor.resume_gateway_url
                or before.cursor.sequence >= after.cursor.sequence
            )
        )
        or command.capture_id
        != hashlib.sha256(
            f"{digest}/{after.cursor.session_id}/{after.cursor.sequence}".encode()
        ).hexdigest()[:32]
    ):
        raise SourceMalformedResponse("Gateway original receipt or session checkpoint differs")
    if incoming is not None:
        expected = raw_broker_message_for_capture_v3(
            command,
            RawObjectReceiptV3(
                object_key=raw_object_key_v3(command),
                content_digest=page_digest,
                content_length=incoming.object_content_length,
            ),
        )
        if (
            incoming_wire != expected
            or deserialize_raw_capture_message(expected) != incoming
            or (receipt is not None and raw_broker_message_bytes_v3(receipt) != expected)
        ):
            raise SourceMalformedResponse("Gateway pending delivery differs from original command")
    if row[0] != "complete":
        # A prepared row proves command/page intent but has no receipt. A custody-recorded
        # row additionally proves the original receipt. Neither permits semantic publication
        # before the source's atomic cursor advance; only an exact incoming original can wait.
        if incoming is None:
            raise SourceMalformedResponse("Gateway pending custody lacks an exact incoming witness")
        raise SourceHttpUnavailable("Gateway original custody is pending; retry this delivery")
    assert receipt is not None
    return command, receipt, before, after


class PersistedDiscordGatewayRawNormalizerV1:
    def __init__(
        self,
        *,
        read_connect: ConnectionFactory,
        load_current: SelectionLoader,
        credential_reference: str,
        maximum_concurrent_leases: Literal[1, 2] = 2,
    ) -> None:
        self._connect, self._load, self._reference = (
            read_connect,
            load_current,
            credential_reference,
        )
        self._leases = maximum_concurrent_leases

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        selection = self._load()
        if selection is None:
            raise PermissionError("Gateway replay requires current selected authority")
        trusted = current_managed_chat_authority_v2(self._connect, selection.trusted_authority)
        if trusted is None or not isinstance(message, RawCaptureMessageV3):
            raise PermissionError("Gateway replay requires current native rawV3 authority")
        if (
            len(raw_page) > selection.authority.limits.maximum_response_bytes
            or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
            or message.object_content_length != len(raw_page)
            or message.stream_name != delivery.stream_name
        ):
            raise SourceMalformedResponse("Gateway raw body differs from bounded custody")
        command, receipt, before, after = read_discord_gateway_capture_v1(
            self._connect,
            selection,
            message.capture_id,
            credential_reference=self._reference,
            maximum_concurrent_leases=self._leases,
            incoming=message,
            incoming_wire=delivery.message,
        )
        if (
            any(
                getattr(message, name) != getattr(command, name)
                for name in type(command).model_fields
            )
            or raw_object_key_v3(command) != message.object_key
            or receipt.object_receipt.content_digest != message.object_content_digest
            or receipt.object_receipt.content_length != message.object_content_length
            or raw_broker_message_bytes_v3(receipt) != delivery.message
        ):
            raise SourceMalformedResponse("Gateway original raw command differs from delivery")
        event, sequence, _, _ = parse_gateway_dispatch_v1(
            raw_page, selection.authority, observed_at=command.captured_at
        )
        data = parse_json_object_v1(raw_page)["d"]
        assert isinstance(data, dict)
        if sequence != after.cursor.sequence:
            raise SourceMalformedResponse("Gateway original sequence differs from durable session")
        if event == "READY":
            expected = DiscordGatewayCursorV1.model_validate(
                {
                    "session_id": data.get("session_id"),
                    "sequence": sequence,
                    "resume_gateway_url": data.get("resume_gateway_url"),
                },
                strict=True,
            )
            application, user = data.get("application"), data.get("user")
            if (
                before is not None
                or expected != after.cursor
                or not isinstance(application, dict)
                or application.get("id") != selection.authority.application_id
                or not isinstance(user, dict)
                or user.get("bot") is not True
            ):
                raise PermissionError("Gateway READY identity or original session changed")
        elif before is None:
            raise PermissionError("Gateway dispatch lacks original selected session")
        if event not in {"READY", "RESUMED"}:
            selection.require_channel(
                guild_id=str(data.get("guild_id")), channel_id=str(data.get("channel_id"))
            )
        outputs = DiscordRawNormalizerV1(
            selection.authority, producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS
        )(message, raw_page, delivery)
        result = []
        for output in outputs:
            if output.kind is NormalizationOutputKindV1.CONTROL:
                control = (
                    DiscordGatewayControlV2(
                        authority_assertion=AuthorityAssertionV1(
                            **trusted.installation.model_dump(exclude={"active"})
                        ),
                        captured_at=command.captured_at,
                        capture_id=command.capture_id,
                        raw_lineage=RawLineageV1(
                            raw_object_key=message.object_key,
                            raw_content_digest_algorithm="sha256",
                            raw_content_digest=message.object_content_digest,
                            raw_topic=delivery.stream_name,
                            partition=delivery.partition,
                            offset=delivery.offset,
                            ingress_kind=message.ingress_kind,
                            delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                        ),
                        observation=DiscordNativeControlV1.model_validate_json(
                            output.payload, strict=True
                        ),
                    )
                    .model_dump_json()
                    .encode()
                )
                output = output.model_copy(
                    update={"payload": control, "message_key": hashlib.sha256(control).hexdigest()}
                )
            result.append(output)
        if (
            self._load() != selection
            or current_managed_chat_authority_v2(self._connect, selection.trusted_authority)
            != trusted
        ):
            raise PermissionError("Gateway current authority changed during replay")
        return tuple(result)


class DiscordGatewayLifecycleControlHandlerV2:
    def __init__(
        self,
        *,
        connect: ConnectionFactory,
        load_current: SelectionLoader,
        reader: RawObjectReader,
        credential_reference: str,
        maximum_concurrent_leases: Literal[1, 2] = 2,
        retire_control: Callable[[bytes], bool] | None = None,
    ) -> None:
        self._connect, self._load, self._reader = connect, load_current, reader
        self._reference, self._leases = credential_reference, maximum_concurrent_leases
        self._retire_control = retire_control

    def __call__(self, payload: bytes) -> None:
        control = DiscordGatewayControlV2.model_validate_json(payload, strict=True)
        selection = self._load()
        if selection is None:
            raise PermissionError("Gateway control requires current native authority")
        trusted = current_managed_chat_authority_v2(self._connect, selection.trusted_authority)
        if (
            trusted is not None
            and self._retire_control is not None
            and control.authority_assertion.installation_generation
            < trusted.installation.installation_generation
            and control.authority_assertion.model_dump(exclude={"installation_generation"})
            == trusted.installation.model_dump(exclude={"active", "installation_generation"})
            and control.raw_lineage.raw_topic == "fyralis.v1.raw.discord"
            and control.raw_lineage.ingress_kind == "discord_gateway"
            and self._retire_control(payload) is True
        ):
            if (
                self._load() != selection
                or current_managed_chat_authority_v2(self._connect, selection.trusted_authority)
                != trusted
            ):
                raise PermissionError("Gateway successor changed during control retirement")
            return
        if (
            trusted is None
            or control.authority_assertion.model_dump()
            != trusted.installation.model_dump(exclude={"active"})
        ):
            raise PermissionError("Gateway control generation or authority changed")
        _, receipt, _, _ = read_discord_gateway_capture_v1(
            self._connect,
            selection,
            control.capture_id,
            credential_reference=self._reference,
            maximum_concurrent_leases=self._leases,
        )
        wire = raw_broker_message_bytes_v3(receipt)
        message = deserialize_raw_capture_message(wire)
        lineage = control.raw_lineage
        delivery = RawDeliveryV1(
            stream_name=lineage.raw_topic,
            partition=lineage.partition,
            offset=lineage.offset,
            message=wire,
        )
        raw = self._reader.read(message.object_key)
        outputs = PersistedDiscordGatewayRawNormalizerV1(
            read_connect=self._connect,
            load_current=self._load,
            credential_reference=self._reference,
            maximum_concurrent_leases=self._leases,
        )(message, raw, delivery)
        if not any(
            output.kind is NormalizationOutputKindV1.CONTROL and output.payload == payload
            for output in outputs
        ):
            raise PermissionError("Gateway control lacks exact original raw custody")
        with self._connect() as c, c.transaction():

            def current() -> TrustedNativeChatAuthorityV1:
                if (
                    self._load() != selection
                    or current_managed_chat_authority_v2(self._connect, selection.trusted_authority)
                    != trusted
                ):
                    raise PermissionError("Gateway control current authority changed")
                return trusted

            current()
            lifecycle = control.observation.lifecycle
            if lifecycle is not None and lifecycle.event_type in {
                "MESSAGE_UPDATE",
                "MESSAGE_DELETE",
                "MESSAGE_DELETE_BULK",
            }:
                if lifecycle.channel_id is None:
                    raise PermissionError("Gateway lifecycle lacks selected channel identity")
                selection.require_channel(
                    guild_id=lifecycle.guild_id, channel_id=lifecycle.channel_id
                )
                captured = control.captured_at
                # Like managed Telegram controls, a restrictive fact wins a full-body
                # observation in the same captured microsecond (+2 versus snapshot +1).
                version = int(captured.timestamp()) * 1_000_000 + captured.microsecond + 2
                items = []
                for message_id in sorted(set(lifecycle.resource_id.split(","))):
                    item_key = (
                        f"guild:{lifecycle.guild_id}:channel:{lifecycle.channel_id}:"
                        f"message:{message_id}"
                    )
                    # Reuse the authorization writer's exact lock before deciding whether
                    # this fully verified original control is already superseded. Control
                    # and normalized topics do not provide a shared delivery order.
                    lock = (
                        "authorization-head:ingestion.item_lifecycle_heads:"
                        f"{selection.authority.tenant_id}:"
                        f"{selection.authority.source_instance_id}:{item_key}"
                    )
                    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (lock,))
                    old = c.execute(
                        "SELECT authority_version FROM ingestion.item_lifecycle_heads "
                        "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                        (
                            selection.authority.tenant_id,
                            selection.authority.source_instance_id,
                            item_key,
                        ),
                    ).fetchone()
                    if old is not None and old[0] > version:
                        continue
                    items.append(
                        ItemLifecycleAuthorizationV1(
                            tenant_id=selection.authority.tenant_id,
                            source_instance_id=selection.authority.source_instance_id,
                            source_item_key=item_key,
                            authority_version=version,
                            lifecycle_state="retracted"
                            if lifecycle.event_type == "MESSAGE_UPDATE"
                            else "deleted",
                        )
                    )
                AuthorizationCoordinator(lambda: nullcontext(c)).record_item_lifecycle_batch(
                    tuple(items)
                )
            current()
