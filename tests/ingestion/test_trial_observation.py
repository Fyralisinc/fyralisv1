import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.ingestion import (
    NormalizedObservationV1,
    RawObjectLineageV1,
    SlackMessageObservationPayloadV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
    deserialize_normalized_observation_v1,
    observation_identity_digest_v1,
    serialize_normalized_observation_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "trial_observation_v1"


def observation(**changes: object) -> NormalizedObservationV1:
    values: dict[str, object] = {
        "schema_version": 1,
        "source_type": "slack",
        "authority_assertion": TrialSourceAuthorityAssertionV1(
            tenant_id="tenant-caf\u00e9",
            source_instance_id="slack:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=1,
        ),
        "provider_item_id": "C1:1704067201.000000",
        "provider_revision_id": "1704067201.000000",
        "immutable_event_id": "slack:C1:1704067201.000000:1704067201.000000",
        "payload": SlackMessageObservationPayloadV1(
            channel_id="C1",
            message_timestamp="1704067201.000000",
            thread_timestamp=None,
            text="Launch caf\u00e9 \u2713",
            truncated=False,
        ),
        "source_created_at": datetime(2024, 1, 1, 0, 0, 1, tzinfo=UTC),
        "source_updated_at": datetime(2024, 1, 1, 0, 0, 1, tzinfo=UTC),
        "author_locator": "slack:user:U1",
        "source_locator": "slack://T1/C1/1704067201.000000",
        "container_claim": SourceContainerClaimV1(
            reference_namespace="slack.channel.id",
            reference_value="C1",
            display_name="launches",
            object_kind="other",
        ),
        "attributes": (("zeta", "last"), ("alpha", "first")),
        "raw_objects": (
            RawObjectLineageV1(
                object_key="raw/" + "a" * 64 + ".json",
                content_digest="a" * 64,
                content_length=123,
            ),
        ),
        "normalizer_version": "trial-slack-normalizer-v1",
    }
    values.update(changes)
    return NormalizedObservationV1.model_validate(values, strict=True)


def test_observation_wire_is_strict_unicode_normalized_and_timezone_canonical() -> None:
    first = observation()
    decomposed = observation(
        authority_assertion=first.authority_assertion.model_copy(
            update={"tenant_id": "tenant-cafe\u0301"}
        ),
        source_created_at=datetime.fromisoformat("2024-01-01T05:45:01+05:45"),
        source_updated_at=datetime.fromisoformat("2024-01-01T05:45:01+05:45"),
    )
    assert serialize_normalized_observation_v1(first) == serialize_normalized_observation_v1(
        decomposed
    )
    assert (
        deserialize_normalized_observation_v1(serialize_normalized_observation_v1(first)) == first
    )
    assert first.attributes == (("alpha", "first"), ("zeta", "last"))

    unknown = first.model_dump(mode="json")
    unknown["unexpected"] = True
    with pytest.raises(ValidationError):
        NormalizedObservationV1.model_validate(unknown)
    wire = serialize_normalized_observation_v1(first).replace(
        b'"schema_version":1', b'"schema_version":2'
    )
    with pytest.raises(ValueError, match="unsupported"):
        deserialize_normalized_observation_v1(wire)


def test_observation_identity_excludes_raw_lineage_but_includes_provider_revision() -> None:
    first = observation()
    volatile_raw = first.model_copy(
        update={
            "raw_objects": (
                RawObjectLineageV1(
                    object_key="raw/" + "b" * 64 + ".json",
                    content_digest="b" * 64,
                    content_length=999,
                ),
            )
        }
    )
    revised = observation(
        provider_revision_id="1704067202.000000",
        immutable_event_id="slack:C1:1704067201.000000:1704067202.000000",
    )
    assert observation_identity_digest_v1(first) == observation_identity_digest_v1(volatile_raw)
    assert observation_identity_digest_v1(first) != observation_identity_digest_v1(revised)


def test_observation_rejects_inconsistent_source_grounding_and_time() -> None:
    first = observation()
    with pytest.raises(ValidationError, match="channel claim"):
        observation(
            container_claim=first.container_claim.model_copy(
                update={"reference_value": "another-channel"}
            )
        )
    with pytest.raises(ValidationError, match="identity"):
        observation(immutable_event_id="slack:C1:wrong")
    with pytest.raises(ValidationError, match="precede"):
        observation(source_updated_at=datetime(2023, 12, 31, tzinfo=UTC))


def test_observation_v1_golden_wire_fixture_is_immutable() -> None:
    fixture_file = FIXTURES / "slack_message.json"
    fixture_bytes = fixture_file.read_bytes()
    wire = fixture_bytes.rstrip(b"\n")
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))

    assert serialize_normalized_observation_v1(observation()) == wire
    assert deserialize_normalized_observation_v1(wire) == observation()
    assert (
        hashlib.sha256(fixture_bytes).hexdigest()
        == manifest["fixture_file_digests"][fixture_file.name]
    )
    assert hashlib.sha256(wire).hexdigest() == manifest["wire_digests"][fixture_file.name]
