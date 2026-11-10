import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.jira import normalize_jira_raw_page_v1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
    NormalizationDeliveryError,
    NormalizationOutputKindV1,
    RawCaptureCommandV1,
    RawDeliveryV1,
    capture_raw_page_v1,
    deliver_raw_message_v1,
    deserialize_raw_capture_message_v1,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_jira_acquisition_runtime import client, config, fixture, mock_jira

FIXTURES = Path(__file__).parent / "fixtures" / "jira" / "acquisition_v1"
NOW = datetime(2026, 9, 4, 8, 0, tzinfo=UTC)


def _authority(*, generation: int = 7) -> TrustedJiraAuthorityV1:
    tenant_id = TenantId("tenant-synthetic")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant_id,
            source_instance_id=SourceInstanceId("jira:synthetic"),
            connector_installation_id="installation-synthetic",
            installation_generation=generation,
            source_type="jira",
        ),
        allowed_project_ids=frozenset({"10001"}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id="10001",
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset({"jira.project:10001"}),
                ),
            ),
        ),
        native_signal_type=None,
    )


def _captured(name: str = "page_1.json"):
    with mock_jira([(200, {}, fixture(name))]) as (base_url, _):
        configuration = config(base_url)
        page = client(configuration).fetch_page(next_page_token=None, updated_since=None)
    command = RawCaptureCommandV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id="0123456789abcdef0123456789abcdef",
        ingress_kind="jira_poll",
        stream_name="raw.synthetic.v1",
    )
    objects = InMemoryRawObjectStore()
    from fyralis.connectors.runtime import InMemoryRawBroker

    raw_broker = InMemoryRawBroker()
    receipt = capture_raw_page_v1(command, page, objects=objects, broker=raw_broker)
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=raw_broker.messages[0],
    )
    return objects, delivery


def _versions() -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version="jira-local-v1",
        parser_version="jira-adf-v1",
        normalizer_version="jira-normalizer-v1",
    )


def test_raw_capture_message_has_a_strict_versioned_decoder() -> None:
    _, delivery = _captured()
    decoded = deserialize_raw_capture_message_v1(delivery.message)
    assert decoded.schema_version == "raw-capture-message-v1"
    assert decoded.tenant_id == "tenant-synthetic"

    with pytest.raises(ValueError, match="unsupported raw capture message"):
        deserialize_raw_capture_message_v1(
            delivery.message.replace(b'"raw-capture-message-v1"', b'"raw-capture-message-v2"')
        )
    with pytest.raises(ValueError, match="invalid raw capture message"):
        deserialize_raw_capture_message_v1(delivery.message[:-1] + b',"extra":true}')


def test_sanitized_jira_page_normalizes_to_the_immutable_envelope_fixture() -> None:
    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    outputs = normalize_jira_raw_page_v1(
        raw,
        raw_page=objects.read(raw.object_key),
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )

    assert len(outputs) == 1
    assert outputs[0].kind == NormalizationOutputKindV1.NORMALIZED_ENVELOPE
    expected = (FIXTURES / "expected_normalized_page_1.json").read_bytes().rstrip(b"\n")
    assert outputs[0].payload == expected
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    assert isinstance(envelope, NormalizedEnvelopeV1)
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    assert envelope.root.payload.content == "Café deployment is blocked 🚧"
    assert envelope.root.payload.source_updated_at == datetime(2026, 8, 31, 21, 30, tzinfo=UTC)
    assert envelope.root.payload.attributes == (("jira_issue_key", "SAFE-1"),)
    assert envelope.root.payload.primary_object_claim.reference_value == "10001"
    assert envelope.authority_assertion.tenant_id == _authority().installation.tenant_id
    assert envelope.authority_assertion.source_instance_id == (
        _authority().installation.source_instance_id
    )
    assert envelope.authority_assertion.installation_generation == 7


def test_empty_description_produces_control_not_evidence_or_deletion() -> None:
    objects, delivery = _captured("page_2.json")
    raw = deserialize_raw_capture_message_v1(delivery.message)
    outputs = normalize_jira_raw_page_v1(
        raw,
        raw_page=objects.read(raw.object_key),
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )
    assert len(outputs) == 1
    assert outputs[0].kind == NormalizationOutputKindV1.CONTROL
    assert b'"reason":"empty_description"' in outputs[0].payload
    assert b"deleted" not in outputs[0].payload
    assert b"retracted" not in outputs[0].payload


def test_delivery_commits_raw_offset_only_after_all_outputs_are_confirmed() -> None:
    objects, delivery = _captured()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda raw, page, item: normalize_jira_raw_page_v1(
            raw,
            raw_page=page,
            delivery=item,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        ),
    )
    assert receipt.outcome == "normalized"
    assert offsets.committed("raw.synthetic.v1", 0) == 0
    assert len(broker.messages) == 1

    replay = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda raw, page, item: normalize_jira_raw_page_v1(
            raw,
            raw_page=page,
            delivery=item,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        ),
    )
    assert replay == receipt
    assert broker.publish_count == 1


def test_publish_failure_or_receipt_mismatch_never_commits_raw_offset() -> None:
    objects, delivery = _captured()
    offsets = InMemoryRawOffsetStore()
    broker = InMemoryNormalizationBroker(fail_publishes=True)
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=offsets,
            normalizer=lambda raw, page, item: normalize_jira_raw_page_v1(
                raw,
                raw_page=page,
                delivery=item,
                authority=_authority(),
                producer_versions=_versions(),
                normalized_at=NOW,
            ),
        )
    assert offsets.committed("raw.synthetic.v1", 0) is None

    class WrongStreamBroker(InMemoryNormalizationBroker):
        def publish_confirmed(self, output):
            receipt = super().publish_confirmed(output)
            return receipt.model_copy(update={"stream_name": "normalized.wrong.v1"})

    with pytest.raises(NormalizationDeliveryError, match="mismatched receipt"):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=WrongStreamBroker(),
            offsets=offsets,
            normalizer=lambda raw, page, item: normalize_jira_raw_page_v1(
                raw,
                raw_page=page,
                delivery=item,
                authority=_authority(),
                producer_versions=_versions(),
                normalized_at=NOW,
            ),
        )
    assert offsets.committed("raw.synthetic.v1", 0) is None


def test_partial_multi_output_publish_does_not_commit_raw_offset_and_replays_safely() -> None:
    objects, delivery = _captured()
    broker = InMemoryNormalizationBroker(fail_after=1)
    offsets = InMemoryRawOffsetStore()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    output = normalize_jira_raw_page_v1(
        raw,
        raw_page=objects.read(raw.object_key),
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )[0]
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=offsets,
            normalizer=lambda *_: (output, output.model_copy(update={"message_key": "0" * 64})),
        )
    assert broker.publish_count == 1
    assert offsets.committed("raw.synthetic.v1", 0) is None

    broker.fail_after = None
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: (output, output.model_copy(update={"message_key": "0" * 64})),
    )
    assert receipt.outcome == "normalized"
    assert broker.publish_count == 2
    assert offsets.committed("raw.synthetic.v1", 0) == 0


def test_missing_or_changed_raw_object_is_confirmed_to_dlq_before_offset_commit() -> None:
    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    objects._objects[raw.object_key] += b" "  # provider-free corruption injection
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: pytest.fail("corrupt raw bytes must not reach the normalizer"),
    )
    assert receipt.outcome == "dlq"
    assert broker.messages[0].kind == NormalizationOutputKindV1.DLQ
    assert b'"reason":"raw_object_digest_mismatch"' in broker.messages[0].payload
    assert fixture("page_1.json") not in broker.messages[0].payload
    assert offsets.committed("raw.synthetic.v1", 0) == 0


def test_malformed_jira_payload_is_quarantined_without_a_deletion_inference() -> None:
    objects, delivery = _captured()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: (_ for _ in ()).throw(ValueError("malformed response")),
    )
    assert receipt.outcome == "dlq"
    assert b'"reason":"normalization_rejected"' in broker.messages[0].payload
    assert b"deleted" not in broker.messages[0].payload
    assert offsets.committed("raw.synthetic.v1", 0) == 0


def test_dlq_publish_failure_does_not_commit_and_generation_mismatch_fails_closed() -> None:
    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    objects._objects[raw.object_key] += b" "
    offsets = InMemoryRawOffsetStore()
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=InMemoryNormalizationBroker(fail_publishes=True),
            offsets=offsets,
            normalizer=lambda *_: (),
        )
    assert offsets.committed("raw.synthetic.v1", 0) is None

    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    with pytest.raises(ValueError, match="generation"):
        normalize_jira_raw_page_v1(
            raw,
            raw_page=objects.read(raw.object_key),
            delivery=delivery,
            authority=_authority(generation=8),
            producer_versions=_versions(),
            normalized_at=NOW,
        )


def test_same_revision_different_content_keeps_command_identity_for_later_conflict() -> None:
    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    original = objects.read(raw.object_key)
    changed = original.replace(b"blocked", b"delayed")
    first = normalize_jira_raw_page_v1(
        raw,
        raw_page=original,
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )[0]
    changed_raw = raw.model_copy(
        update={
            "object_content_digest": hashlib.sha256(changed).hexdigest(),
            "object_content_length": len(changed),
        }
    )
    second = normalize_jira_raw_page_v1(
        changed_raw,
        raw_page=changed,
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )[0]
    first_envelope = deserialize_normalized_envelope(first.payload)
    second_envelope = deserialize_normalized_envelope(second.payload)
    assert first_envelope.command_id_assertion == second_envelope.command_id_assertion
    assert first_envelope.root.payload.revision_key == second_envelope.root.payload.revision_key
    assert hashlib.sha256(first.payload).digest() != hashlib.sha256(second.payload).digest()


def test_delivery_lineage_and_processing_time_change_wire_not_command_identity() -> None:
    objects, delivery = _captured()
    raw = deserialize_raw_capture_message_v1(delivery.message)
    first = normalize_jira_raw_page_v1(
        raw,
        raw_page=objects.read(raw.object_key),
        delivery=delivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW,
    )[0]
    redelivery = delivery.model_copy(update={"partition": 4, "offset": 91})
    second = normalize_jira_raw_page_v1(
        raw,
        raw_page=objects.read(raw.object_key),
        delivery=redelivery,
        authority=_authority(),
        producer_versions=_versions(),
        normalized_at=NOW.replace(microsecond=1),
    )[0]
    first_envelope = deserialize_normalized_envelope(first.payload)
    second_envelope = deserialize_normalized_envelope(second.payload)
    assert first.payload != second.payload
    assert first_envelope.command_id_assertion == second_envelope.command_id_assertion
    assert first_envelope.root.payload == second_envelope.root.payload
