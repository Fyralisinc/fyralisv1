from __future__ import annotations

from collections.abc import Callable

from pydantic import ValidationError

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    ItemLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors.discord.normalization import DiscordNativeControlV1
from fyralis.connectors.signal.normalization import SignalNativeControlV1
from fyralis.connectors.signal.types import SignalNativeEventKindV1
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
)

ChatAuthorityLoader = Callable[[], TrustedNativeChatAuthorityV1]


class NativeChatAuthorityObserverV1:
    """Project a successfully stored chat snapshot into current item authority."""

    def __init__(self, authorization: AuthorizationCoordinator) -> None:
        self._authorization = authorization

    def __call__(
        self, envelope: NormalizedEnvelopeV1, authority: TrustedNativeChatAuthorityV1
    ) -> None:
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise TypeError("native chat authority observer requires a snapshot")
        payload = envelope.root.payload
        claim = payload.primary_object_claim
        accepted: dict[tuple[str, str], AccessLabel] = {
            (item.reference_namespace, item.reference_value): item.access
            for item in authority.accepted_references
        }
        access = accepted.get((claim.reference_namespace, claim.reference_value))
        if (
            access is None
            or payload.access_assertion.tenant_id != access.tenant_id
            or payload.access_assertion.required_compartments != access.required_compartments
            or payload.revision_order is None
        ):
            raise PermissionError("native chat snapshot is outside current conversation authority")
        installation = authority.installation
        version = payload.revision_order + 1
        self._authorization.record_item_snapshot(
            ScopeAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                scope_kind="item",
                reference_namespace="source.item.key",
                reference_value=payload.source_item_key,
                authority_version=version,
                access_state="allowed",
                required_compartments=access.required_compartments,
            ),
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=payload.source_item_key,
                authority_version=version,
                lifecycle_state="active",
            ),
        )


class DiscordLifecycleControlHandlerV1:
    """Restrict changed Discord items until an exact snapshot restores current content."""

    def __init__(
        self, *, authority: ChatAuthorityLoader, authorization: AuthorizationCoordinator
    ) -> None:
        self._authority = authority
        self._authorization = authorization

    def __call__(self, payload: bytes) -> None:
        try:
            control = DiscordNativeControlV1.model_validate_json(payload, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Discord lifecycle control") from error
        lifecycle = control.lifecycle
        if lifecycle is None or lifecycle.event_type not in {
            "MESSAGE_UPDATE",
            "MESSAGE_DELETE",
            "MESSAGE_DELETE_BULK",
        }:
            return
        authority = self._authority()
        installation = authority.installation
        if (
            installation.source_type != "discord"
            or control.authority_digest != authority.authority_digest
            or lifecycle.channel_id is None
        ):
            raise ValueError("Discord lifecycle control authority is stale")
        reference = f'["{lifecycle.guild_id}","{lifecycle.channel_id}"]'
        if not any(
            item.reference_namespace == "discord.channel.identity.v1"
            and item.reference_value == reference
            for item in authority.accepted_references
        ):
            raise PermissionError("Discord deletion is outside selected channels")
        message_ids = lifecycle.resource_id.split(",")
        self._authorization.record_item_lifecycle_batch(
            tuple(
                ItemLifecycleAuthorizationV1(
                    tenant_id=installation.tenant_id,
                    source_instance_id=installation.source_instance_id,
                    source_item_key=(
                        f"guild:{lifecycle.guild_id}:channel:{lifecycle.channel_id}:"
                        f"message:{message_id}"
                    ),
                    authority_version=int(lifecycle.observed_at.timestamp() * 1_000_000) + 1,
                    lifecycle_state=(
                        "retracted"
                        if lifecycle.event_type == "MESSAGE_UPDATE"
                        else "deleted"
                    ),
                )
                for message_id in message_ids
            )
        )


class SignalLifecycleControlHandlerV1:
    """Apply selected Signal remote/admin deletions before acknowledging their control offset."""

    def __init__(
        self, *, authority: ChatAuthorityLoader, authorization: AuthorizationCoordinator
    ) -> None:
        self._authority = authority
        self._authorization = authorization

    def __call__(self, payload: bytes) -> None:
        try:
            control = SignalNativeControlV1.model_validate_json(payload, strict=True)
        except ValidationError as error:
            raise ValueError("invalid Signal lifecycle control") from error
        observation = control.observation
        if observation.event_kind not in {
            SignalNativeEventKindV1.REMOTE_DELETE,
            SignalNativeEventKindV1.ADMIN_DELETE,
        }:
            return
        authority = self._authority()
        installation = authority.installation
        reference = (
            f'["{observation.account_aci}","{observation.conversation_id}"]'
        )
        if (
            installation.source_type != "signal"
            or control.authority_digest != authority.authority_digest
            or not any(
                item.reference_namespace == "signal.conversation.identity.v1"
                and item.reference_value == reference
                for item in authority.accepted_references
            )
            or observation.source_aci is None
            or observation.target_message_timestamp is None
        ):
            raise ValueError("Signal deletion lacks current selected-message authority")
        source_item_key = (
            f"account:{observation.account_aci}:{observation.conversation_id}:"
            f"author:{observation.source_aci}:message:{observation.target_message_timestamp}"
        )
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                source_item_key=source_item_key,
                authority_version=observation.envelope_timestamp + 1,
                lifecycle_state="deleted",
            )
        )


__all__ = [
    "DiscordLifecycleControlHandlerV1",
    "NativeChatAuthorityObserverV1",
    "SignalLifecycleControlHandlerV1",
]
