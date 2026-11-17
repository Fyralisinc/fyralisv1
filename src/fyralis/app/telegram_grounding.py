"""Intrinsic managed Telegram grounding from exact accepted source custody only."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from fyralis.connectors.telegram.managed import telegram_managed_source_item_key_v2
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput

if TYPE_CHECKING:
    from fyralis.app.grounding import GroundingWorkLease


def _dialog(lease: GroundingWorkLease) -> tuple[int, int]:
    claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
        lease.primary_object_claim, strict=True
    )
    try:
        values = json.loads(claim.reference_value)
    except (ValueError, TypeError) as error:
        raise ValueError("Telegram managed primary identity is malformed") from error
    if (
        lease.source_grounding_policy_version != "telegram-dialog-v2"
        or claim.object_kind != "other"
        or claim.relationship != "message_belongs_to_telegram_dialog"
        or claim.reference_namespace != "telegram.dialog.identity.v2"
        or claim.reference_value != lease.captured_primary_reference
        or type(values) is not list
        or len(values) != 2
        or any(type(value) is not int for value in values)
        or values[0] <= 0
        or values[1] == 0
        or json.dumps(values, separators=(",", ":")) != claim.reference_value
    ):
        raise ValueError("Telegram managed primary differs from exact accepted custody")
    return values[0], values[1]


def telegram_primary_registration_v2(lease: GroundingWorkLease) -> RegisterObjectRequest:
    """Register only the exact intrinsic account/dialog identity, never a named person."""
    account, chat = _dialog(lease)
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.OTHER,
        canonical_name=f"Telegram account {account} dialog {chat}",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace="telegram.dialog.identity.v2",
            value=lease.captured_primary_reference,
        ),
    )


def telegram_actor_registration_v2(lease: GroundingWorkLease) -> RegisterObjectRequest | None:
    """Register a typed provider actor only; names, employee links and audiences are absent."""
    account, chat = _dialog(lease)
    if lease.author_locator is None:
        return None
    match = re.fullmatch(
        r"telegram://([1-9][0-9]*)/(-?[1-9][0-9]*)/messages/([1-9][0-9]*)"
        r"#sender=(user|chat):(-?[1-9][0-9]*)&is_bot=(true|false)",
        lease.author_locator,
    )
    if match is None:
        raise ValueError("Telegram actor lacks an exact typed message locator")
    provider_account, provider_chat, _message, kind, actor, bot = match.groups()
    actor_id = int(actor)
    if (
        int(provider_account) != account
        or int(provider_chat) != chat
        or (kind == "user" and actor_id <= 0)
        or (kind == "chat" and bot != "false")
        or getattr(lease, "source_item_key", None)
        != telegram_managed_source_item_key_v2(account, chat, int(_message))
    ):
        raise ValueError("Telegram actor differs from captured account/dialog")
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.PERSON if kind == "user" and bot == "false" else ObjectKind.OTHER,
        canonical_name=f"Telegram {kind} {actor}",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace=f"telegram.actor.{kind}_id",
            value=actor,
        ),
    )


__all__ = ["telegram_actor_registration_v2", "telegram_primary_registration_v2"]
