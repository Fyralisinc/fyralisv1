import json
from types import SimpleNamespace
from typing import cast

import pytest

from fyralis.app.discord_grounding import (
    discord_actor_registration_v1,
    discord_primary_registration_v1,
)
from fyralis.app.grounding import GroundingWorkLease
from fyralis.objects import ObjectKind
from tests.app.test_source_activation_discord import normalized
from tests.app.test_source_onboarding_discord_runtime import _authority, _message


def lease(**changes):
    authority = _authority().model_copy(update={"enabled": True})
    payload = normalized(authority, json.dumps([_message()]).encode()).root.payload
    values = dict(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_grounding_policy_version="discord-channel-v1",
        primary_object_claim=payload.primary_object_claim.model_dump(mode="python"),
        captured_primary_reference=payload.primary_object_claim.reference_value,
        source_item_key=payload.source_item_key,
        author_locator=payload.author_locator,
    )
    return cast(GroundingWorkLease, SimpleNamespace(**(values | changes)))


def test_discord_intrinsic_channel_and_actor_match_actual_native_output():
    work = lease()
    primary = discord_primary_registration_v1(work)
    assert primary.kind is ObjectKind.OTHER
    assert primary.source_reference.namespace == "discord.channel.identity.v1"
    assert primary.source_reference.value == work.captured_primary_reference
    actor = discord_actor_registration_v1(work)
    assert actor is not None and actor.kind is ObjectKind.OTHER
    assert actor.source_reference.namespace == "discord.actor.user_id"
    assert actor.source_reference.value == "400000000000000001"


@pytest.mark.parametrize(
    "changes",
    [
        {"source_item_key": "guild:42:channel:43:message:44"},
        {"source_grounding_policy_version": "discord-unknown"},
        {"captured_primary_reference": '["42","43"]'},
        {"source_item_key": None},
    ],
)
def test_discord_grounding_rejects_changed_exact_custody(changes):
    with pytest.raises(ValueError):
        discord_primary_registration_v1(lease(**changes))
    with pytest.raises(ValueError):
        discord_actor_registration_v1(lease(**changes))


@pytest.mark.parametrize(
    "locator", ["discord:user:alice", "discord:user:0", "discord:user:42:other", "user:42"]
)
def test_discord_actor_requires_provider_id_locator(locator):
    with pytest.raises(ValueError):
        discord_actor_registration_v1(lease(author_locator=locator))
