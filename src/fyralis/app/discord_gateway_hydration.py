"""One exact selected-message GET; no resource/job persistence or caller loop."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import DISCORD_MANAGED_PRODUCER_VERSIONS
from fyralis.connectors import (
    DISCORD_API_BASE,
    DiscordMessageRecordV1,
    DiscordNativeIngestionError,
    DiscordRawNormalizerV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    parse_json_object_v1,
    parse_message_v1,
)
from fyralis.connectors import (
    DiscordNoRedirects as _NoRedirects,
)
from fyralis.connectors import (
    DiscordReadableResponse as _ReadableResponse,
)
from fyralis.connectors import (
    discord_api_origin as _discord_api_origin,
)
from fyralis.connectors import (
    discord_retry_after as _retry_after,
)
from fyralis.connectors import (
    discord_snowflake as _snowflake,
)
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)


class DiscordMessageHydrationHttpV1:
    """One attempt per resource invocation; transient outcomes belong to durable scheduling.

    Existing Discord SDK transport policy helpers preserve official-origin,
    loopback-test, redirect and Retry-After behavior without changing v31 REST.
    No semantic parsing occurs before the caller seals these exact bytes.
    """

    def __init__(
        self,
        *,
        selection: CurrentDiscordSelectionV1,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        resolve_token: Callable[[CurrentDiscordSelectionV1], SecretStr],
        limits: SourceHttpLimitsV1,
        base_url: str = DISCORD_API_BASE,
    ) -> None:
        self.selection, self.load_current, self.resolve_token = (
            selection,
            load_current,
            resolve_token,
        )
        self.limits, self.base_url = limits, _discord_api_origin(base_url)
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def _current(self, expected: SecretStr | None = None) -> SecretStr:
        if self.load_current() != self.selection:
            raise SourceAuthenticationError("Discord hydration native selection changed")
        token = self.resolve_token(self.selection)
        if not isinstance(token, SecretStr) or not token.get_secret_value():
            raise SourceAuthenticationError("Discord hydration credential is unavailable")
        if expected is not None and token != expected:
            raise SourceAuthenticationError("Discord hydration credential projection changed")
        return token

    def fetch(self, *, channel_id: str, message_id: str) -> bytes:
        self.selection.require_channel(
            guild_id=self.selection.authority.guild_id, channel_id=channel_id
        )
        message_id = _snowflake(message_id)
        token = self._current()
        path = f"/channels/{quote(channel_id, safe='')}/messages/{quote(message_id, safe='')}"
        request = Request(
            self.base_url + path,
            method="GET",
            headers={
                "Authorization": "Bot " + token.get_secret_value(),
                "Accept": "application/json",
                "User-Agent": "Fyralis/1 DiscordHydration",
            },
        )
        bound = min(
            self.limits.max_response_bytes, self.selection.authority.limits.maximum_response_bytes
        )

        def read(response: _ReadableResponse) -> bytes:
            raw = response.read(bound + 1)
            if not isinstance(raw, bytes) or len(raw) > bound:
                raise SourceMalformedResponse("Discord hydration response exceeds byte bound")
            return raw

        try:
            self._current(token)
            with self._opener.open(
                request, timeout=self.limits.request_timeout_seconds
            ) as response:
                if response.status != 200:
                    raise SourceMalformedResponse(
                        "Discord hydration returned unsupported HTTP status"
                    )
                raw = read(response)
        except HTTPError as error:
            if error.code == 401:
                raise SourceAuthenticationError(
                    "Discord hydration credential was rejected"
                ) from error
            if error.code in {403, 404}:
                raise SourceAccessOrExistenceUnknown(error.code) from error
            if error.code == 429:
                delay = _retry_after(read(error), error.headers.get("Retry-After"))
                raise SourceHttpUnavailable(
                    "Discord hydration rate limit requires rescheduling", retry_after_seconds=delay
                ) from error
            if 500 <= error.code < 600:
                raise SourceHttpUnavailable("Discord hydration provider is unavailable") from error
            raise SourceMalformedResponse(
                "Discord hydration returned unsupported HTTP status"
            ) from error
        except (TimeoutError, URLError) as error:
            raise SourceHttpUnavailable("Discord hydration bounded transport failed") from error
        self._current(token)
        return raw


def validate_discord_hydration_body_v1(
    selection: CurrentDiscordSelectionV1, *, channel_id: str, message_id: str, raw: bytes
) -> DiscordMessageRecordV1:
    """After raw custody, require a full exact selected message before canonical normalization."""
    selection.require_channel(guild_id=selection.authority.guild_id, channel_id=channel_id)
    message_id = _snowflake(message_id)
    try:
        value = parse_json_object_v1(raw)
        value.setdefault("guild_id", selection.authority.guild_id)
        record = parse_message_v1(value, selection.authority, expected_channel_id=channel_id)
    except DiscordNativeIngestionError:
        raise SourceMalformedResponse(
            "Discord hydration body failed exact native validation"
        ) from None
    if record.message_id != message_id or (not record.content.strip() and not record.attachments):
        raise SourceMalformedResponse("Discord hydration lacks the exact complete message body")
    return record


def normalize_discord_hydration_body_v1(
    selection: CurrentDiscordSelectionV1,
    message: RawCaptureMessageV3,
    raw: bytes,
    delivery: RawDeliveryV1,
    *,
    channel_id: str,
    message_id: str,
) -> tuple[NormalizationOutputV1, ...]:
    """SDK singleton adapter after caller-proven complete exact GET raw custody.

    The singleton exists only inside normalization. The persisted object remains
    the original GET object; its SHA and ingress are restored into every output.
    A future durable job reader must separately verify the original command and
    trigger before invoking this component.
    """
    if (
        message.ingress_kind != "discord_hydration"
        or message.resource_kind != "channel_message"
        or message.stream_name != "fyralis.v1.raw.discord"
        or delivery.stream_name != message.stream_name
        or message.object_content_digest != hashlib.sha256(raw).hexdigest()
        or message.object_content_length != len(raw)
        or any(
            getattr(message, field) != getattr(selection.authority, field)
            for field in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
            )
        )
    ):
        raise SourceMalformedResponse("Discord hydration raw custody context differs")
    record = validate_discord_hydration_body_v1(
        selection, channel_id=channel_id, message_id=message_id, raw=raw
    )
    if (record.edited_at or record.created_at) > message.captured_at:
        raise SourceMalformedResponse(
            "Discord hydration body exceeds its original observation clock"
        )
    value = parse_json_object_v1(raw)
    value.setdefault("guild_id", selection.authority.guild_id)
    singleton = json.dumps([value], separators=(",", ":")).encode()
    inner = message.model_copy(
        update={
            "ingress_kind": "discord_rest",
            "resource_kind": "channel_messages",
            "resource_id": channel_id,
            "object_content_digest": hashlib.sha256(singleton).hexdigest(),
            "object_content_length": len(singleton),
        }
    )
    outputs = DiscordRawNormalizerV1(
        selection.authority, producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS
    )(inner, singleton, delivery)
    accepted = []
    for output in outputs:
        if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
            raise SourceMalformedResponse("Discord hydration did not produce a complete snapshot")
        envelope = deserialize_normalized_envelope(output.payload)
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise SourceMalformedResponse("Discord hydration produced another record type")
        root = envelope.root.model_copy(
            update={
                "raw_lineage": envelope.root.raw_lineage.model_copy(
                    update={
                        "raw_content_digest": message.object_content_digest,
                        "ingress_kind": message.ingress_kind,
                    }
                ),
            }
        )
        accepted.append(
            output.model_copy(
                update={
                    "payload": serialize_normalized_envelope_v1(
                        envelope.model_copy(update={"root": root})
                    ),
                }
            )
        )
    if len(accepted) != 1:
        raise SourceMalformedResponse("Discord hydration requires exactly one complete snapshot")
    return tuple(accepted)
