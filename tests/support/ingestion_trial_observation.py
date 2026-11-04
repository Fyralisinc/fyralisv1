"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime

from fyralis.ingestion import (
    NormalizedObservationV1,
    RawObjectLineageV1,
    SlackMessageObservationPayloadV1,
    SourceContainerClaimV1,
    TrialSourceAuthorityAssertionV1,
)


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
