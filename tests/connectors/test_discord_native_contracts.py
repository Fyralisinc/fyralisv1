from __future__ import annotations

import pytest

from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordNativeAuthorityV1,
    DiscordNativeIngestionError,
    build_discord_native_connector_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore


def authority(*, enabled: bool = True) -> DiscordNativeAuthorityV1:
    return DiscordNativeAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-discord",
        source_instance_id="discord:guild:200000000000000002",
        connector_installation_id="discord-installation",
        installation_generation=7,
        application_id="100000000000000001",
        bot_user_id="110000000000000001",
        guild_id="200000000000000002",
        bot_token_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_DISCORD_BOT_TOKEN"),
        granted_intents=DISCORD_NATIVE_INTENTS,
    )


def test_disabled_connector_stops_before_client_construction() -> None:
    auth = authority(enabled=False)
    constructed = False

    def factory() -> object:
        nonlocal constructed
        constructed = True
        return object()

    with pytest.raises(DiscordNativeIngestionError, match="disabled"):
        build_discord_native_connector_v1(
            auth,
            factory,
            current_authority=lambda: auth,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert constructed is False


def test_required_and_unknown_intents_fail_closed() -> None:
    base = authority().model_dump(mode="python")
    with pytest.raises(ValueError, match="omits required"):
        DiscordNativeAuthorityV1.model_validate(
            {**base, "granted_intents": frozenset({"GUILDS"})}, strict=True
        )
    with pytest.raises(ValueError, match="unknown"):
        DiscordNativeAuthorityV1.model_validate(
            {**base, "granted_intents": frozenset((*DISCORD_NATIVE_INTENTS, "DIRECT_MESSAGES"))},
            strict=True,
        )


def test_authority_drift_stops_before_client_construction() -> None:
    auth = authority()
    newer = auth.model_copy(update={"installation_generation": 8})
    constructed = False

    def factory() -> object:
        nonlocal constructed
        constructed = True
        return object()

    with pytest.raises(DiscordNativeIngestionError, match="changed"):
        build_discord_native_connector_v1(
            auth,
            factory,
            current_authority=lambda: newer,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert constructed is False


def test_exact_channel_authority_is_unique_and_disjoint() -> None:
    base = authority().model_dump(mode="python")
    channel = "300000000000000003"
    with pytest.raises(ValueError, match="unique"):
        DiscordNativeAuthorityV1.model_validate(
            {**base, "admitted_channel_ids": (channel, channel)}, strict=True
        )
    with pytest.raises(ValueError, match="disjoint"):
        DiscordNativeAuthorityV1.model_validate(
            {
                **base,
                "admitted_channel_ids": (channel,),
                "excluded_channel_ids": (channel,),
            },
            strict=True,
        )

    exact = authority().model_copy(update={"admitted_channel_ids": (channel,)})
    assert exact.admits_channel(channel) is True
    assert exact.admits_channel("400000000000000004") is False
