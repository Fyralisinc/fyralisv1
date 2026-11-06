from __future__ import annotations

import hashlib
import json
from datetime import datetime

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.native_chat_authority import (
    DiscordLifecycleControlHandlerV1,
    SignalLifecycleControlHandlerV1,
)
from fyralis.connectors.discord.normalization import (
    DiscordRawNormalizerV1,
    discord_authority_digest_v1,
)
from fyralis.connectors.runtime import deserialize_raw_capture_message
from fyralis.connectors.signal.normalization import SignalRawNormalizerV1
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
)
from tests.connectors.test_chat_native_transport import VERSIONS, captured
from tests.connectors.test_discord_native_ingestion import FIXTURES as DISCORD_FIXTURES
from tests.connectors.test_signal_native_ingestion import raw as signal_raw


def _trusted(source: str, native: object, reference: str, compartments: frozenset[str]):
    namespace = {
        "discord": "discord.channel.identity.v1",
        "signal": "signal.conversation.identity.v1",
    }[source]
    digest = native.authority_digest if source == "signal" else discord_authority_digest_v1(native)
    return TrustedNativeChatAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            installation_generation=native.installation_generation,
            source_type=source,
        ),
        authority_digest=digest,
        accepted_references=(
            TrustedNativeChatReferenceV1(
                reference_namespace=namespace,
                reference_value=reference,
                access=AccessLabel(
                    tenant_id=native.tenant_id, required_compartments=compartments
                ),
            ),
        ),
    )


@pytest.mark.parametrize("source", ["discord", "signal"])
def test_native_chat_delete_control_retracts_exact_canonical_item(
    source: str, connection_factory
) -> None:
    if source == "discord":
        raw = (DISCORD_FIXTURES / "gateway_delete.json").read_bytes()
        native, _objects, delivery = captured(
            source,
            raw,
            ingress="discord_gateway",
            resource_kind="discord_gateway_dispatch",
            resource_id="dispatch",
        )
        (output,) = DiscordRawNormalizerV1(native, producer_versions=VERSIONS)(
            deserialize_raw_capture_message(delivery.message), raw, delivery
        )
        control = json.loads(output.payload)
        lifecycle = control["lifecycle"]
        reference = json.dumps(
            [lifecycle["guild_id"], lifecycle["channel_id"]], separators=(",", ":")
        )
        trusted = _trusted(
            source,
            native,
            reference,
            frozenset(
                {
                    f"discord:guild:{lifecycle['guild_id']}:channel:"
                    f"{lifecycle['channel_id']}"
                }
            ),
        )
        handler = DiscordLifecycleControlHandlerV1(
            authority=lambda: trusted,
            authorization=AuthorizationCoordinator(connection_factory),
        )
        expected_key = (
            f"guild:{lifecycle['guild_id']}:channel:{lifecycle['channel_id']}:"
            f"message:{lifecycle['resource_id']}"
        )
        expected_version = int(
            datetime.fromisoformat(lifecycle["observed_at"].replace("Z", "+00:00")).timestamp()
            * 1_000_000
        ) + 1
    else:
        raw = signal_raw("remote_delete.json")
        native, _objects, delivery = captured(
            source,
            raw,
            ingress="signal_linked_device_event",
            resource_kind="signal_cli_receive_notification",
            resource_id=hashlib.sha256(raw).hexdigest(),
        )
        (output,) = SignalRawNormalizerV1(native, producer_versions=VERSIONS)(
            deserialize_raw_capture_message(delivery.message), raw, delivery
        )
        control = json.loads(output.payload)
        observation = control["observation"]
        reference = json.dumps(
            [observation["account_aci"], observation["conversation_id"]],
            separators=(",", ":"),
        )
        trusted = _trusted(
            source,
            native,
            reference,
            frozenset(
                {
                    f"signal:account:{native.account_aci}:owner:"
                    f"{native.account_owner_principal_id}"
                }
            ),
        )
        handler = SignalLifecycleControlHandlerV1(
            authority=lambda: trusted,
            authorization=AuthorizationCoordinator(connection_factory),
        )
        expected_key = (
            f"account:{observation['account_aci']}:{observation['conversation_id']}:"
            f"author:{observation['source_aci']}:message:"
            f"{observation['target_message_timestamp']}"
        )
        expected_version = observation["envelope_timestamp"] + 1

    handler(output.payload)

    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_item_key, lifecycle_state, authority_version "
            "FROM ingestion.item_lifecycle_heads"
        ).fetchone() == (expected_key, "deleted", expected_version)


def test_partial_discord_update_retracts_stale_content_until_rest_rehydration(
    connection_factory,
) -> None:
    raw = json.dumps(
        {
            "op": 0,
            "s": 44,
            "t": "MESSAGE_UPDATE",
            "d": {
                "id": "700000000000000007",
                "channel_id": "300000000000000003",
                "guild_id": "200000000000000002",
                "edited_timestamp": "2026-11-04T04:00:00Z",
            },
        },
        separators=(",", ":"),
    ).encode()
    native, _objects, delivery = captured(
        "discord",
        raw,
        ingress="discord_gateway",
        resource_kind="discord_gateway_dispatch",
        resource_id="dispatch",
    )
    (output,) = DiscordRawNormalizerV1(native, producer_versions=VERSIONS)(
        deserialize_raw_capture_message(delivery.message), raw, delivery
    )
    control = json.loads(output.payload)
    lifecycle = control["lifecycle"]
    reference = json.dumps(
        [lifecycle["guild_id"], lifecycle["channel_id"]], separators=(",", ":")
    )
    trusted = _trusted(
        "discord",
        native,
        reference,
        frozenset(
            {
                f"discord:guild:{lifecycle['guild_id']}:channel:"
                f"{lifecycle['channel_id']}"
            }
        ),
    )

    DiscordLifecycleControlHandlerV1(
        authority=lambda: trusted,
        authorization=AuthorizationCoordinator(connection_factory),
    )(output.payload)

    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_item_key, lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchone() == (
            "guild:200000000000000002:channel:300000000000000003:"
            "message:700000000000000007",
            "retracted",
        )
