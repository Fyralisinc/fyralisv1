"""Exact original Discord delivery retirement after a reviewed native successor."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.discord_sourceauthority import (
    CurrentDiscordSelectionV1,
    _artifact,
    load_current_discord_selection_v1,
)
from fyralis.app.managed_native_chat_authority import current_managed_chat_authority_v2
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    DiscordRestCaptureV1,
    DiscordRestPositionV1,
    normalize_discord_rest_capture_v1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import (
    DiscordSourceOnboardingRuntimeConfigV1,
    discord_runtime_generation_v1,
)
from fyralis.connectors.runtime import (
    RawCaptureCommandV3,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    raw_object_key_v3,
)
from fyralis.connectors.runtime.types import raw_broker_message_bytes_v3
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    RejectedNormalizedEnvelopeV1,
    adapt_native_chat_snapshot_v1,
    serialize_normalized_envelope_v1,
)

ConnectionFactory = Callable[[], Connection[Any]]
_REASON = "retired_native_evidence_generation"


def _original_wires(
    old: CurrentDiscordSelectionV1,
    envelope: NormalizedEnvelopeV1,
    connect: ConnectionFactory,
    reader: RawObjectReader,
) -> tuple[bytes, ...]:
    authority, lineage = old.authority, envelope.raw_lineage
    with connect() as c:
        rows = c.execute(
            "SELECT command_payload,receipt_payload,command_digest,cursor_after FROM "
            "connector_runtime.raw_capture_attempts WHERE tenant_id=%s AND source_instance_id=%s "
            "AND connector_installation_id=%s AND installation_generation=%s AND status='complete' "
            "AND receipt_payload->'object_receipt'->>'object_key'=%s LIMIT 2",
            (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
                lineage.raw_object_key,
            ),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("Retired Discord requires unique complete original custody")
    command = RawCaptureCommandV3.model_validate_json(json.dumps(rows[0][0]), strict=True)
    receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(rows[0][1]), strict=True)
    expected = RawCaptureCommandV3.model_validate(
        receipt.model_dump(mode="python", include=set(RawCaptureCommandV3.model_fields)),
        strict=True,
    )
    digest = hashlib.sha256(
        json.dumps(
            command.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    if (
        command != expected
        or digest != rows[0][2]
        or any(
            getattr(receipt, name) != getattr(authority, name)
            for name in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        )
        or command.ingress_kind != "discord_rest"
        or command.resource_kind != "channel_messages"
        or receipt.stream_name != "fyralis.v1.raw.discord"
        or lineage.raw_topic != receipt.stream_name
        or lineage.ingress_kind != receipt.ingress_kind
        or lineage.partition != receipt.broker_receipt.partition
        or lineage.offset != receipt.broker_receipt.offset
        or lineage.raw_content_digest != receipt.page_digest
        or lineage.raw_object_key != raw_object_key_v3(command)
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired Discord original command, receipt or lineage differs")
    old.require_channel(guild_id=authority.guild_id, channel_id=command.resource_id)
    raw = reader.read(receipt.object_receipt.object_key)
    if (
        len(raw) > 2 * authority.limits.maximum_response_bytes + 8192
        or len(raw) != receipt.object_receipt.content_length
        or hashlib.sha256(raw).hexdigest() != receipt.page_digest
    ):
        raise PermissionError("Retired Discord original sealed bytes differ")
    capture = DiscordRestCaptureV1.model_validate_json(raw, strict=True)
    position = DiscordRestPositionV1.model_validate_json(rows[0][3], strict=True)
    if (
        any(
            getattr(capture, name) != getattr(command, name)
            for name in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
                "capture_id",
                "captured_at",
            )
        )
        or capture.channel_id != command.resource_id
        or capture.lower_bound != position.lower_bound
        or capture.upper_bound != position.upper_bound
        or capture.lower_bound >= capture.upper_bound
    ):
        raise PermissionError("Retired Discord original source context differs")
    wire = raw_broker_message_bytes_v3(receipt)
    delivery = RawDeliveryV1(
        stream_name=receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=wire,
    )
    outputs = normalize_discord_rest_capture_v1(
        old,
        capture,
        RawCaptureMessageV3.model_validate_json(wire, strict=True),
        delivery,
        producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
    )
    return tuple(item.payload for item in outputs if item.kind.value == "normalized_envelope")


def build_retired_discord_delivery_v1(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader | None,
    cluster_id: str,
    managed_gateway: bool = False,
    maximum_concurrent_leases: Literal[1, 2] = 1,
) -> Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool]:
    """Validate source proof only; the existing worker journals and ACKs the outcome."""
    if managed_gateway:
        if maximum_concurrent_leases != 2:
            raise ValueError("Managed Discord retirement requires the reviewed two-slot policy")
        return _build_managed_discord_retirement(
            configuration,
            tenant_id=tenant_id,
            connect=connect,
            authority_connect=authority_connect,
            reader=reader,
            cluster_id=cluster_id,
        )
    if maximum_concurrent_leases != 1:
        raise ValueError("Legacy Discord retirement preserves its one-slot policy")
    if not cluster_id or cluster_id != cluster_id.strip():
        raise ValueError("Discord retirement requires its exact Kafka cluster")
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)
    template = configuration.authority

    def retire(delivery: RawDeliveryV1, envelope: NormalizedEnvelopeV1) -> bool:
        asserted = envelope.authority_assertion
        if (
            asserted.tenant_id != tenant_id
            or asserted.source_type != "discord"
            or asserted.source_instance_id != template.source_instance_id
            or asserted.connector_installation_id != template.connector_installation_id
            or asserted.installation_generation < template.installation_generation
            or delivery.stream_name != "fyralis.v1.normalized.discord"
        ):
            raise PermissionError("Retired Discord delivery differs from configured source")
        latest = store.latest_generation(
            connector_installation_id=template.connector_installation_id,
            minimum_generation=template.installation_generation,
        )
        if asserted.installation_generation >= latest:
            return False
        predecessor = store.load(
            connector_installation_id=template.connector_installation_id,
            installation_generation=asserted.installation_generation,
        )
        successor = store.load(
            connector_installation_id=template.connector_installation_id,
            installation_generation=latest,
        )
        if (
            predecessor is None
            or predecessor.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
            or successor is None
            or successor.snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            return False
        if not any(r.to_state is SourceConnectionStateV1.ACTIVE for r in predecessor.receipts):
            raise PermissionError("Retired Discord predecessor was never activated")
        current = load_current_discord_selection_v1(configuration, store=store, tenant_id=tenant_id)
        if (
            current is None
            or predecessor.snapshot.authority_reference != successor.snapshot.authority_reference
        ):
            return False
        current_managed_chat_authority_v2(authority_connect, lambda: current.trusted_authority())
        config = discord_runtime_generation_v1(configuration, asserted.installation_generation)
        old = _artifact(config.activation_directory / "discord-native-authority.json")
        disabled, verified = (
            _artifact(config.disabled_authority_path),
            _artifact(config.verified_path()),
        )
        target = configuration.target()
        if (
            not old.enabled
            or disabled.enabled
            or verified.enabled
            or disabled.model_copy(update={"enabled": True}) != old
            or disabled.model_copy(update={"excluded_channel_ids": ()}) != verified
            or any(
                getattr(old, name) != getattr(asserted, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                )
            )
            or verified.model_copy(
                update={
                    "application_id": config.authority.application_id,
                    "bot_user_id": config.authority.bot_user_id,
                    "guild_id": config.authority.guild_id,
                }
            )
            != config.authority
            or predecessor.snapshot.authority_reference
            != f"discord-installation:{old.application_id}:{old.bot_user_id}:{old.guild_id}"
            or predecessor.snapshot.secret_reference is None
            or predecessor.snapshot.secret_reference.secret_id
            != f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        ):
            raise PermissionError("Retired Discord protected original approval differs")
        selection = CurrentDiscordSelectionV1(old, predecessor.snapshot.selected_scope_ids)
        if (
            not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
            or envelope.producer_versions != DISCORD_MANAGED_PRODUCER_VERSIONS
            or serialize_normalized_envelope_v1(envelope) != delivery.message
        ):
            raise PermissionError("Retired Discord wire differs from its original managed contract")
        digest = hashlib.sha256(delivery.message).hexdigest()
        with connect() as c:
            known = c.execute(
                "SELECT 1 FROM ingestion.normalized_delivery_receipts "
                "WHERE normalized_wire_digest=%s AND validated_authority @> %s::jsonb "
                "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING' LIMIT 1",
                (digest, json.dumps(asserted.model_dump(mode="json"))),
            ).fetchone()
            terminal = c.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE cluster_id=%s "
                "AND stream_name=%s AND partition_id=%s AND offset_id=%s AND payload_digest=%s "
                "AND outcome='QUARANTINED' AND reason=%s",
                (
                    cluster_id,
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    digest,
                    _REASON,
                ),
            ).fetchone()
        if (
            known is None
            and terminal is None
            and (
                reader is None
                or delivery.message not in _original_wires(selection, envelope, connect, reader)
            )
        ):
            raise PermissionError("Retired Discord full wire differs from original sealed custody")
        descriptor = SourceDescriptor(
            tenant_id=old.tenant_id,
            source_instance_id=old.source_instance_id,
            source_type="discord",
            descriptor_version=1,
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            semantic_role="retired selected channel validation",
            authority_notes="disconnected original native review",
            freshness_notes="not current canonical authorization",
        )
        if isinstance(
            adapt_native_chat_snapshot_v1(
                envelope, authority=selection.trusted_authority(), active_descriptor=descriptor
            ),
            RejectedNormalizedEnvelopeV1,
        ):
            raise PermissionError("Retired Discord fails its original selected typed contract")
        fresh = store.load(
            connector_installation_id=template.connector_installation_id,
            installation_generation=latest,
        )
        if (
            fresh is None
            or fresh.snapshot != successor.snapshot
            or store.latest_generation(
                connector_installation_id=template.connector_installation_id,
                minimum_generation=template.installation_generation,
            )
            != latest
        ):
            raise PermissionError("Discord successor changed during original wire validation")
        return True

    return retire


def _managed_context(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    tenant_id: str,
    authority_connect: ConnectionFactory,
    asserted: Any,
) -> tuple[CurrentDiscordSelectionV1, Callable[[], None]] | None:
    """Historical adapter input only; never persist or expose it as current authority."""
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)
    floor = configuration.authority
    if (
        asserted.tenant_id != tenant_id
        or asserted.source_type != "discord"
        or asserted.source_instance_id != floor.source_instance_id
        or asserted.connector_installation_id != floor.connector_installation_id
        or asserted.installation_generation < floor.installation_generation
    ):
        raise PermissionError("Retired managed Discord source differs from configured floor")
    latest = store.latest_generation(
        connector_installation_id=floor.connector_installation_id,
        minimum_generation=floor.installation_generation,
    )
    if asserted.installation_generation >= latest:
        return None
    previous = store.load(
        connector_installation_id=floor.connector_installation_id,
        installation_generation=asserted.installation_generation,
    )
    successor = store.load(
        connector_installation_id=floor.connector_installation_id, installation_generation=latest
    )
    if (
        previous is None
        or previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
        or successor is None
        or successor.snapshot.state
        not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
    ):
        return None
    if not any(r.to_state is SourceConnectionStateV1.ACTIVE for r in previous.receipts):
        raise PermissionError("Retired managed Discord predecessor was never active")
    current = load_current_discord_selection_v1(configuration, store=store, tenant_id=tenant_id)
    if (
        current is None
        or previous.snapshot.authority_reference != successor.snapshot.authority_reference
    ):
        return None
    trusted = current_managed_chat_authority_v2(authority_connect, current.trusted_authority)
    selected = discord_runtime_generation_v1(configuration, asserted.installation_generation)
    paths = (
        selected.activation_directory / "discord-native-authority.json",
        selected.disabled_authority_path,
        selected.verified_path(),
    )
    old, disabled, verified = tuple(_artifact(path) for path in paths)
    target = configuration.target()
    if (
        trusted is None
        or not old.enabled
        or disabled.enabled
        or verified.enabled
        or disabled.model_copy(update={"enabled": True}) != old
        or disabled.model_copy(update={"excluded_channel_ids": ()}) != verified
        or verified.model_copy(
            update={
                name: getattr(selected.authority, name)
                for name in ("application_id", "bot_user_id", "guild_id")
            }
        )
        != selected.authority
        or any(
            getattr(old, name) != getattr(asserted, name)
            for name in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        )
        or any(
            getattr(old, name) != getattr(current.authority, name)
            for name in ("application_id", "bot_user_id", "guild_id")
        )
        or previous.snapshot.authority_reference
        != f"discord-installation:{old.application_id}:{old.bot_user_id}:{old.guild_id}"
        or previous.snapshot.secret_reference is None
        or previous.snapshot.secret_reference.secret_id
        != f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    ):
        raise PermissionError("Retired managed Discord protected original approval differs")
    selection = CurrentDiscordSelectionV1(old, previous.snapshot.selected_scope_ids)
    with authority_connect() as c:
        policy = c.execute(
            "SELECT max_concurrent_leases FROM connector_runtime.ingestion_installations "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s",
            (tenant_id, old.source_instance_id, old.connector_installation_id, latest),
        ).fetchone()
    if policy != (2,):
        raise PermissionError("Retired managed Discord lacks current two-slot approval")

    def recheck() -> None:
        fresh = store.load(
            connector_installation_id=floor.connector_installation_id,
            installation_generation=latest,
        )
        prior = store.load(
            connector_installation_id=floor.connector_installation_id,
            installation_generation=old.installation_generation,
        )
        if (
            fresh is None
            or fresh.snapshot != successor.snapshot
            or prior is None
            or prior.snapshot != previous.snapshot
            or store.latest_generation(
                connector_installation_id=floor.connector_installation_id,
                minimum_generation=floor.installation_generation,
            )
            != latest
            or load_current_discord_selection_v1(configuration, store=store, tenant_id=tenant_id)
            != current
            or current_managed_chat_authority_v2(authority_connect, current.trusted_authority)
            != trusted
            or tuple(_artifact(path) for path in paths) != (old, disabled, verified)
        ):
            raise PermissionError(
                "Discord successor or protected original changed during retirement"
            )

    return selection, recheck


def _original_attempt(
    old: CurrentDiscordSelectionV1,
    connect: ConnectionFactory,
    *,
    object_key: str | None = None,
    capture_id: str | None = None,
) -> tuple[RawCaptureCommandV3, RawCustodyReceiptV3, Any]:
    a = old.authority
    where = (
        "receipt_payload->'object_receipt'->>'object_key'=%s"
        if object_key is not None
        else "capture_id=%s"
    )
    with connect() as c:
        c.execute("SET TRANSACTION READ ONLY")
        rows = c.execute(
            "SELECT command_payload,receipt_payload,command_digest,receipt_digest,"
            "cursor_before,cursor_after,cursor_version_before,resource_id,lane "
            "FROM connector_runtime.raw_capture_attempts WHERE tenant_id=%s "
            "AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND status='complete' AND " + where + " LIMIT 2",
            (
                a.tenant_id,
                a.source_instance_id,
                a.connector_installation_id,
                a.installation_generation,
                object_key if object_key is not None else capture_id,
            ),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("Retired Discord requires unique complete original attempt")
    row = rows[0]
    command = RawCaptureCommandV3.model_validate_json(json.dumps(row[0]), strict=True)
    receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(row[1]), strict=True)

    def digest(value: Any) -> str:
        return hashlib.sha256(
            json.dumps(
                value.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()

    if (
        digest(command) != row[2]
        or digest(receipt) != row[3]
        or any(
            getattr(receipt, name) != getattr(command, name) for name in type(command).model_fields
        )
        or any(
            getattr(command, name) != getattr(a, name)
            for name in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        )
        or command.stream_name != "fyralis.v1.raw.discord"
        or command.resource_id != row[7]
        or raw_object_key_v3(command) != receipt.object_receipt.object_key
        or (capture_id is not None and command.capture_id != capture_id)
    ):
        raise PermissionError("Retired Discord original immutable command or receipt differs")
    return command, receipt, row


def _original_body(
    old: CurrentDiscordSelectionV1, receipt: RawCustodyReceiptV3, reader: RawObjectReader
) -> bytes:
    raw = reader.read(receipt.object_receipt.object_key)
    if (
        len(raw) > old.authority.limits.maximum_response_bytes
        or len(raw) != receipt.object_receipt.content_length
        or hashlib.sha256(raw).hexdigest() != receipt.page_digest
    ):
        raise PermissionError("Retired Discord original raw bytes differ")
    return raw


def _gateway_original(
    old: CurrentDiscordSelectionV1,
    command: RawCaptureCommandV3,
    receipt: RawCustodyReceiptV3,
    row: Any,
    reader: RawObjectReader,
) -> bytes:
    from fyralis.app.discord_gateway_runtime import (
        DiscordGatewayPositionV1,
        DiscordGatewaySealedDispatchV1,
        discord_gateway_selection_digest_v1,
    )
    from fyralis.connectors.discord.parsing import parse_gateway_dispatch_v1, parse_json_object_v1

    digest = discord_gateway_selection_digest_v1(old)
    after = DiscordGatewayPositionV1.model_validate_json(row[5], strict=True)
    before = (
        None
        if row[4] is None
        else DiscordGatewayPositionV1.model_validate_json(row[4], strict=True)
    )
    raw = _original_body(old, receipt, reader)
    slot = command.model_copy(
        update={
            "capture_id": hashlib.sha256(f"{digest}/slot/{row[6]}".encode()).hexdigest()[:32],
            "resource_kind": "gateway_session_context",
        }
    )
    sealed_raw = reader.read(raw_object_key_v3(slot))
    if len(sealed_raw) > 2 * old.authority.limits.maximum_response_bytes + 8192:
        raise PermissionError("Retired Discord Gateway slot exceeds original bound")
    sealed = DiscordGatewaySealedDispatchV1.model_validate_json(sealed_raw, strict=True)
    event, sequence, _, _ = parse_gateway_dispatch_v1(
        raw, old.authority, observed_at=command.captured_at
    )
    data = parse_json_object_v1(raw)["d"]
    if not isinstance(data, dict):
        raise PermissionError("Retired Discord dispatch data is invalid")
    if (
        command.ingress_kind != "discord_gateway"
        or command.resource_kind != "discord_gateway_dispatch"
        or command.resource_id != f"discord-gateway-guild:{old.authority.guild_id}"
        or row[8] != "live"
        or after.selection_digest != digest
        or after.last_dispatch_digest != receipt.page_digest
        or sequence != after.cursor.sequence
        or sealed.command != command
        or sealed.selection_digest != digest
        or sealed.cursor_version != row[6]
        or sealed.next_cursor != after.cursor
        or sealed.body() != raw
        or sealed.event_type != event
        or command.capture_id
        != hashlib.sha256(f"{digest}/{after.cursor.session_id}/{sequence}".encode()).hexdigest()[
            :32
        ]
        or (before is None) != (row[6] == 0)
        or (before is None) != (sealed.prior_cursor is None)
    ):
        raise PermissionError("Retired Discord Gateway original session context differs")
    if before is not None:
        prior = sealed.prior_cursor
        if (
            prior is None
            or before.selection_digest != digest
            or prior.session_id != before.cursor.session_id
            or after.cursor.session_id != prior.session_id
            or prior.resume_gateway_url != before.cursor.resume_gateway_url
            or after.cursor.resume_gateway_url != prior.resume_gateway_url
            or prior.sequence < before.cursor.sequence
            or sequence <= prior.sequence
        ):
            raise PermissionError("Retired Discord Gateway prior checkpoint differs")
    if event == "READY":
        from fyralis.connectors.discord import DiscordGatewayCursorV1

        application, user = data.get("application"), data.get("user")
        expected = DiscordGatewayCursorV1.model_validate(
            {
                "session_id": data.get("session_id"),
                "sequence": sequence,
                "resume_gateway_url": data.get("resume_gateway_url"),
            },
            strict=True,
        )
        if (
            before is not None
            or expected != after.cursor
            or not isinstance(application, dict)
            or application.get("id") != old.authority.application_id
            or not isinstance(user, dict)
            or user.get("bot") is not True
        ):
            raise PermissionError("Retired Discord READY original identity differs")
    elif before is None:
        raise PermissionError("Retired Discord dispatch lacks original prior session")
    if event not in {"READY", "RESUMED"}:
        old.require_channel(
            guild_id=str(data.get("guild_id")), channel_id=str(data.get("channel_id"))
        )
    return raw


def _managed_original_outputs(
    old: CurrentDiscordSelectionV1,
    value: Any,
    connect: ConnectionFactory,
    reader: RawObjectReader,
) -> tuple[Any, ...]:
    from fyralis.app.discord_gateway_hydration import normalize_discord_hydration_body_v1
    from fyralis.app.discord_gateway_hydration_runtime import (
        DiscordHydrationCaptureV1,
        DiscordHydrationTargetV1,
    )
    from fyralis.app.discord_gateway_ingestion import DiscordGatewayControlV2
    from fyralis.app.discord_gateway_runtime import discord_gateway_selection_digest_v1
    from fyralis.connectors.discord.normalization import (
        DiscordNativeControlV1,
        DiscordRawNormalizerV1,
    )
    from fyralis.connectors.discord.parsing import parse_json_object_v1
    from fyralis.connectors.runtime import NormalizationOutputKindV1
    from fyralis.ingestion import AuthorityAssertionV1, RawLineageV1

    lineage = value.raw_lineage
    command, receipt, row = _original_attempt(old, connect, object_key=lineage.raw_object_key)
    if (
        lineage.raw_topic != receipt.stream_name
        or lineage.ingress_kind != command.ingress_kind
        or lineage.raw_content_digest != receipt.page_digest
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired Discord full raw lineage differs")
    wire = raw_broker_message_bytes_v3(receipt)
    message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
    delivery = RawDeliveryV1(
        stream_name=lineage.raw_topic,
        partition=lineage.partition,
        offset=lineage.offset,
        message=wire,
    )
    if command.ingress_kind == "discord_gateway":
        raw = _gateway_original(old, command, receipt, row, reader)
        outputs = DiscordRawNormalizerV1(
            old.authority, producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS
        )(message, raw, delivery)
        result = []
        for output in outputs:
            if output.kind is NormalizationOutputKindV1.CONTROL:
                control = (
                    DiscordGatewayControlV2(
                        authority_assertion=AuthorityAssertionV1(
                            **old.trusted_authority().installation.model_dump(exclude={"active"})
                        ),
                        captured_at=command.captured_at,
                        capture_id=command.capture_id,
                        raw_lineage=RawLineageV1(
                            raw_object_key=message.object_key,
                            raw_content_digest_algorithm="sha256",
                            raw_content_digest=receipt.page_digest,
                            raw_topic=lineage.raw_topic,
                            partition=lineage.partition,
                            offset=lineage.offset,
                            ingress_kind=command.ingress_kind,
                            delivery_id=lineage.delivery_id,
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
        return tuple(result)
    if (
        command.ingress_kind != "discord_hydration"
        or command.resource_kind != "channel_message"
        or row[8] != "live"
    ):
        raise PermissionError("Retired Discord original ingress is outside managed Gateway policy")
    raw = _original_body(old, receipt, reader)
    target = DiscordHydrationTargetV1.from_resource(command.resource_id)
    seal_raw = reader.read(
        raw_object_key_v3(command.model_copy(update={"resource_kind": "discord_hydration_context"}))
    )
    if len(seal_raw) > 2 * old.authority.limits.maximum_response_bytes + 8192:
        raise PermissionError("Retired Discord hydration seal exceeds original bound")
    sealed = DiscordHydrationCaptureV1.model_validate_json(seal_raw, strict=True)
    digest = discord_gateway_selection_digest_v1(old)
    trigger, trigger_receipt, trigger_row = _original_attempt(
        old, connect, capture_id=target.trigger_capture_id
    )
    trigger_raw = _gateway_original(old, trigger, trigger_receipt, trigger_row, reader)
    event = parse_json_object_v1(trigger_raw)
    data = event.get("d")
    if (
        sealed.command != command
        or sealed.target != target
        or sealed.selection_digest != digest
        or sealed.body() != raw
        or sealed.body_digest != receipt.page_digest
        or sealed.trigger_raw_digest != trigger_receipt.page_digest
        or sealed.trigger_captured_at != trigger.captured_at
        or command.captured_at <= trigger.captured_at
        or command.capture_id
        != hashlib.sha256(f"{digest}/{command.resource_id}/{row[6]}".encode()).hexdigest()[:32]
        or sealed.model_copy(update={"body_base64": ""}).model_dump_json() != row[5]
        or (row[4] is None) != (row[6] == 0)
        or event.get("t") != "MESSAGE_UPDATE"
        or not isinstance(data, dict)
        or data.get("id") != target.message_id
        or data.get("channel_id") != target.channel_id
        or data.get("guild_id") != old.authority.guild_id
    ):
        raise PermissionError("Retired Discord hydration original request or trigger differs")
    return normalize_discord_hydration_body_v1(
        old, message, raw, delivery, channel_id=target.channel_id, message_id=target.message_id
    )


def _build_managed_discord_retirement(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader | None,
    cluster_id: str,
) -> Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool]:
    if not cluster_id or cluster_id != cluster_id.strip():
        raise ValueError("Managed Discord retirement requires exact Kafka cluster")
    legacy = build_retired_discord_delivery_v1(
        configuration,
        tenant_id=tenant_id,
        connect=connect,
        authority_connect=authority_connect,
        reader=reader,
        cluster_id=cluster_id,
    )

    def retire(delivery: RawDeliveryV1, envelope: NormalizedEnvelopeV1) -> bool:
        context = _managed_context(
            configuration, tenant_id, authority_connect, envelope.authority_assertion
        )
        if context is None:
            return False
        old, recheck = context
        if (
            delivery.stream_name != "fyralis.v1.normalized.discord"
            or not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
            or envelope.producer_versions != DISCORD_MANAGED_PRODUCER_VERSIONS
            or serialize_normalized_envelope_v1(envelope) != delivery.message
        ):
            raise PermissionError("Retired Discord managed typed full wire differs")
        if envelope.raw_lineage.ingress_kind == "discord_rest":
            result = legacy(delivery, envelope)
            recheck()
            return result
        digest = hashlib.sha256(delivery.message).hexdigest()
        with connect() as c:
            known = c.execute(
                "SELECT 1 FROM ingestion.normalized_delivery_receipts "
                "WHERE normalized_wire_digest=%s AND validated_authority @> %s::jsonb "
                "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING' LIMIT 1",
                (digest, json.dumps(envelope.authority_assertion.model_dump(mode="json"))),
            ).fetchone()
            terminal = c.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE cluster_id=%s "
                "AND stream_name=%s AND partition_id=%s AND offset_id=%s AND payload_digest=%s "
                "AND outcome='QUARANTINED' AND reason=%s",
                (
                    cluster_id,
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    digest,
                    _REASON,
                ),
            ).fetchone()
        if (
            known is None
            and terminal is None
            and (
                reader is None
                or not any(
                    o.kind.value == "normalized_envelope" and o.payload == delivery.message
                    for o in _managed_original_outputs(old, envelope, connect, reader)
                )
            )
        ):
            raise PermissionError("Retired Discord full wire lacks exact original managed custody")
        descriptor = SourceDescriptor(
            tenant_id=old.authority.tenant_id,
            source_instance_id=old.authority.source_instance_id,
            source_type="discord",
            descriptor_version=1,
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            semantic_role="retired selected channel validation",
            authority_notes="historical approved native selection",
            freshness_notes="terminal retirement only, never current authorization",
        )
        if isinstance(
            adapt_native_chat_snapshot_v1(
                envelope, authority=old.trusted_authority(), active_descriptor=descriptor
            ),
            RejectedNormalizedEnvelopeV1,
        ):
            raise PermissionError("Retired Discord original typed snapshot differs")
        recheck()
        return True

    return retire


def build_retired_discord_gateway_control_v2(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader,
    managed_gateway: bool = False,
    maximum_concurrent_leases: Literal[1, 2] = 2,
) -> Callable[[bytes], bool]:
    from fyralis.app.discord_gateway_ingestion import DiscordGatewayControlV2

    if not managed_gateway or maximum_concurrent_leases != 2:
        raise ValueError("Gateway control retirement requires explicit reviewed two-slot policy")

    def retire(payload: bytes) -> bool:
        control = DiscordGatewayControlV2.model_validate_json(payload, strict=True)
        context = _managed_context(
            configuration, tenant_id, authority_connect, control.authority_assertion
        )
        if context is None:
            return False
        old, recheck = context
        if (
            control.model_dump_json().encode() != payload
            or control.raw_lineage.ingress_kind != "discord_gateway"
        ):
            raise PermissionError("Retired Discord control typed wire differs")
        with connect() as c:
            known = c.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE stage='control' "
                "AND schema_version='discord-managed-gateway-control-v2' "
                "AND outcome='CONTROL_COMPLETE' "
                "AND payload_digest=%s LIMIT 1",
                (hashlib.sha256(payload).hexdigest(),),
            ).fetchone()
        if known is None and not any(
            o.kind.value == "control" and o.payload == payload
            for o in _managed_original_outputs(old, control, connect, reader)
        ):
            raise PermissionError("Retired Discord control lacks exact original managed custody")
        recheck()
        return True

    return retire
