from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from fyralis.app.grounding import GroundingWorkLease
from fyralis.app.telegram_grounding import (
    telegram_actor_registration_v2,
    telegram_primary_registration_v2,
)
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.objects import ObjectKind
from tests.app.test_telegram_managed_native import _output
from tests.connectors.test_telegram_normalization import _configuration


def _lease(**changes):
    configuration = _configuration()
    envelope = deserialize_normalized_envelope(_output(configuration).payload)
    payload = envelope.root.payload
    fields = dict(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        source_grounding_policy_version="telegram-dialog-v2",
        primary_object_claim=payload.primary_object_claim.model_dump(mode="python"),
        captured_primary_reference=payload.primary_object_claim.reference_value,
        author_locator=payload.author_locator,
        source_item_key=payload.source_item_key,
    )
    return cast(GroundingWorkLease, SimpleNamespace(**(fields | changes)))


def test_primary_registration_is_exact_stable_intrinsic_dialog():
    lease = _lease()
    request = telegram_primary_registration_v2(lease)
    assert request.kind is ObjectKind.OTHER
    assert request.source_reference.namespace == "telegram.dialog.identity.v2"
    assert request.source_reference.value == lease.captured_primary_reference
    assert request.tenant_id == lease.tenant_id


@pytest.mark.parametrize(
    "changes",
    [
        {"captured_primary_reference": "[900000001,-42]"},
        {"source_grounding_policy_version": "telegram-unconfigured-v1"},
        {"captured_primary_reference": "[900000001, -100103]"},
    ],
)
def test_primary_registration_rejects_changed_custody_or_policy(changes):
    with pytest.raises(ValueError, match="exact accepted custody"):
        telegram_primary_registration_v2(_lease(**changes))


def test_actor_registration_uses_exact_typed_provider_id_with_no_employee_mapping():
    original = _lease()
    lease = _lease(author_locator=original.author_locator.replace("&is_bot=true", "&is_bot=false"))
    actor = telegram_actor_registration_v2(lease)
    assert actor is not None
    assert actor.kind is ObjectKind.PERSON
    assert actor.source_reference.namespace == "telegram.actor.user_id"
    assert actor.source_reference.value.isdecimal()
    assert actor.canonical_name == f"Telegram user {actor.source_reference.value}"


@pytest.mark.parametrize(
    "changes",
    [
        {"author_locator": "telegram://42/-100103/messages/7001#sender=user:501&is_bot=false"},
        {"author_locator": "telegram://900000001/-42/messages/7001#sender=user:501&is_bot=false"},
        {"author_locator": "telegram://900000001/-100103/messages/42#sender=user:501&is_bot=false"},
        {"author_locator": "telegram://900000001/-100103/messages/7001#sender=501"},
        {
            "author_locator": "telegram://900000001/-100103/messages/7001#sender=user:alice&is_bot=false"
        },
        {"source_item_key": None},
    ],
)
def test_actor_registration_rejects_wrong_message_scope_untyped_or_named_identity(changes):
    with pytest.raises(ValueError, match="Telegram actor"):
        telegram_actor_registration_v2(_lease(**changes))


def test_actor_bot_or_chat_never_registers_as_person():
    lease = _lease()
    locator = lease.author_locator
    for suffix in ("user:501&is_bot=true", "chat:-42&is_bot=false"):
        actor = telegram_actor_registration_v2(
            _lease(author_locator=locator.split("#sender=")[0] + "#sender=" + suffix)
        )
        assert actor is not None and actor.kind is ObjectKind.OTHER
