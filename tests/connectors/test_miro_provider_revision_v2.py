"""Current provider-time snapshots and explicit historical Miro replay remain distinct."""

from datetime import UTC, datetime

import pytest

from fyralis.connectors.miro import (
    MiroRawNormalizerV1,
    MiroRawNormalizerV2,
    MiroRejected,
    run_canary_v2,
)
from fyralis.connectors.runtime import RawCaptureMessageV3, RawDeliveryV1
from fyralis.ingestion import deserialize_normalized_envelope
from tests.connectors.test_miro_native import BOARD, Run, authority, raw


def records(timestamp="2026-11-06T01:02:03.123456Z", content="Exact"):
    run = Run(authority(enabled=True, maximum_pages=100))
    run.client.responses[2] = raw({**BOARD, "modifiedAt": timestamp})
    run.client.responses[3] = raw(
        {
            "data": [
                {
                    "id": "item1",
                    "type": "text",
                    "modifiedAt": timestamp,
                    "data": {"content": content},
                }
            ],
            "size": 1,
            "limit": 10,
        }
    )
    result = []
    for index in range(4):
        checkpoint = run.checkpoints.current
        run.step(canary=False)
        if checkpoint.kind not in {"board", "items"}:
            continue
        message = RawCaptureMessageV3.model_validate_json(run.broker.messages[index], strict=True)
        delivery = RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=index,
            message=run.broker.messages[index],
        )
        result.append((run, checkpoint, message, delivery, run.objects.read(message.object_key)))
    return result


def test_current_v2_binds_provider_time_and_semantics_with_unknown_author():
    expected = datetime(2026, 11, 6, 1, 2, 3, 123456, tzinfo=UTC)
    for run, checkpoint, message, delivery, body in records():
        normalizer = MiroRawNormalizerV2(run.config, checkpoint)
        first = normalizer(message, body, delivery)
        assert first == MiroRawNormalizerV2(run.config, checkpoint)(message, body, delivery)
        envelope = deserialize_normalized_envelope(first[0].payload)
        assert envelope.producer_versions.normalizer_version == "miro-evidence-v2"
        payload = envelope.root.payload
        assert payload.source_updated_at == expected and payload.author_locator is None
        assert (
            payload.revision_order == int(expected.timestamp()) * 1_000_000 + expected.microsecond
        )
        assert payload.revision_key.startswith(f"miro-native-v2:{payload.revision_order}:")
        legacy = deserialize_normalized_envelope(
            MiroRawNormalizerV1(run.config, checkpoint)(message, body, delivery)[0].payload
        )
        assert legacy.producer_versions.normalizer_version == "miro-evidence-v1"
        assert legacy.root.payload.revision_order is None


@pytest.mark.parametrize("timestamp", [None, "not-time", "2026-11-06T01:02:03", "2026-11-06"])
def test_v2_missing_or_malformed_time_rejects_before_canonical_envelope(timestamp):
    for run, checkpoint, message, delivery, body in records(timestamp):
        with pytest.raises(MiroRejected, match="provider modifiedAt"):
            MiroRawNormalizerV2(run.config, checkpoint)(message, body, delivery)


def test_v2_equal_timestamp_different_semantics_has_distinct_revision_same_order():
    def item(content):
        run, checkpoint, message, delivery, body = records(content=content)[1]
        return deserialize_normalized_envelope(
            MiroRawNormalizerV2(run.config, checkpoint)(message, body, delivery)[0].payload
        ).root.payload

    first, changed = item("Exact"), item("Corrected")
    assert (
        first.revision_order == changed.revision_order
        and first.revision_key != changed.revision_key
    )


def test_v2_canary_rejects_missing_provider_time_then_fresh_review_corrects():
    failed = Run()
    with pytest.raises(MiroRejected, match="provider modifiedAt"):
        run_canary_v2(
            failed.config,
            failed.initial,
            client=failed.client,
            objects=failed.objects,
            reader=failed.objects,
            broker=failed.broker,
            checkpoints=failed.checkpoints,
            current_authority=lambda: failed.config,
        )
    assert (
        failed.objects.write_count == 3
    )  # Keep the failed board's sealed custody, not an approval.
    corrected = Run()
    corrected.client.responses[2] = raw({**BOARD, "modifiedAt": "2026-11-06T01:02:03Z"})
    values = {
        "data": [
            {
                "id": "item1",
                "type": "text",
                "modifiedAt": "2026-11-06T01:02:03Z",
                "data": {"content": "Exact"},
            }
        ],
        "size": 1,
        "limit": 10,
    }
    corrected.client.responses[3] = raw(values)
    receipt = run_canary_v2(
        corrected.config,
        corrected.initial,
        client=corrected.client,
        objects=corrected.objects,
        reader=corrected.objects,
        broker=corrected.broker,
        checkpoints=corrected.checkpoints,
        current_authority=lambda: corrected.config,
    )
    assert receipt.completed_checkpoint.kind == "done" and len(receipt.raw_digests) == 4
    assert failed.objects.write_count == 3
