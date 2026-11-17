"""Managed Discord REST core contracts; provider network remains loopback-only."""

import hashlib
import json
from types import SimpleNamespace

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.discord.normalization import DiscordRawNormalizerV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
)
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    ProducerVersionsV1,
    adapt_native_chat_snapshot_v1,
    deserialize_normalized_envelope,
)
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, _authority, _message
from tests.connectors.test_chat_native_transport import NOW

VERSIONS = ProducerVersionsV1(
    connector_version="discord-native-v1",
    parser_version="v1",
    normalizer_version="discord-native-v2",
)


def normalized(authority, raw):
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            capture_id=hashlib.sha256(
                str(authority.installation_generation).encode() + raw
            ).hexdigest()[:32],
            captured_at=NOW,
            ingress_kind="discord_rest",
            resource_kind="channel_messages",
            resource_id=ENGINEERING + "/start",
            stream_name="fyralis.v1.raw.discord",
        ),
        SimpleNamespace(
            installation_generation=authority.installation_generation,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.discord", partition=0, offset=0, message=broker.messages[0]
    )
    (output,) = DiscordRawNormalizerV1(authority, producer_versions=VERSIONS)(
        deserialize_raw_capture_message(delivery.message), raw, delivery
    )
    return deserialize_normalized_envelope(output.payload)


def test_discord_managed_same_message_successor_preserves_candidate_digest():
    original = _authority().model_copy(update={"enabled": True})
    successor = original.model_copy(
        update={"installation_generation": original.installation_generation + 1}
    )
    raw = json.dumps([_message()]).encode()
    candidates = []
    for authority in (original, successor):
        selection = CurrentDiscordSelectionV1(authority, (ENGINEERING,))
        descriptor = SourceDescriptor(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            source_type="discord",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            descriptor_version=1,
            semantic_role="selected channel message",
            authority_notes="current managed authority",
            freshness_notes="fixture",
        )
        adapted = adapt_native_chat_snapshot_v1(
            normalized(authority, raw),
            authority=selection.trusted_authority(),
            active_descriptor=descriptor,
        )
        assert isinstance(adapted, AdaptedEvidenceCommandV1)
        candidates.append(adapted)
    assert candidates[0].candidate.source_item_key == candidates[1].candidate.source_item_key
    assert candidates[0].candidate.revision_key == candidates[1].candidate.revision_key
    assert candidates[0].candidate_digest == candidates[1].candidate_digest


def test_discord_selected_read_denies_new_channel_before_transport():
    import pytest

    from fyralis.app.source_activation_discord import read_selected_discord_page_v1

    calls = []
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    with pytest.raises(PermissionError):
        read_selected_discord_page_v1(
            selection,
            channel_id="200000000000000077",
            before="900000000000000001",
            execute=lambda request: calls.append(request),
        )
    assert not calls


def test_discord_selected_rest_real_body_position_and_access_outcomes():
    from datetime import UTC, datetime

    import pytest
    from pydantic import SecretStr

    from fyralis.app.source_activation_discord import (
        discord_page_position_v1,
        read_selected_discord_page_v1,
    )
    from fyralis.connectors.discord import DiscordOnboardingRestClientV1
    from fyralis.connectors.http import (
        SourceAccessOrExistenceUnknown,
        SourceHttpLimitsV1,
        SourceHttpUnavailable,
    )
    from tests.connectors.test_source_http import mock_source

    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    raw = json.dumps([_message()]).encode()
    with mock_source(
        [
            (200, {"Content-Type": "application/json"}, raw),
            (429, {"Content-Type": "application/json"}, b'{"retry_after":2}'),
            (403, {"Content-Type": "application/json"}, b"{}"),
        ]
    ) as (base_url, requests):
        client = DiscordOnboardingRestClientV1(
            SecretStr("fixture"),
            base_url=base_url,
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=3,
        )
        assert (
            read_selected_discord_page_v1(
                selection,
                channel_id=ENGINEERING,
                before="900000000000000001",
                execute=client.execute,
            )
            == raw
        )
        position, complete, count = discord_page_position_v1(
            selection,
            channel_id=ENGINEERING,
            before="900000000000000001",
            raw=raw,
            lower_bound=datetime(2026, 11, 1, tzinfo=UTC),
        )
        assert (position, complete, count) == ("300000000000000001", True, 1)
        with pytest.raises(SourceHttpUnavailable) as error:
            read_selected_discord_page_v1(
                selection, channel_id=ENGINEERING, before=position, execute=client.execute
            )
        assert error.value.retry_after_seconds == 2
        with pytest.raises(SourceAccessOrExistenceUnknown):
            read_selected_discord_page_v1(
                selection, channel_id=ENGINEERING, before=position, execute=client.execute
            )
        assert len(requests) == 3
