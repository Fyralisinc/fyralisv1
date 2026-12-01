from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.app.document_ingestion_composition import (
    DocumentIngestionSourceCapabilityV1,
    StaticDocumentIngestionCapabilitiesV1,
)
from fyralis.app.document_projection_worker import (
    DocumentProjectionCompleteV1,
    DocumentProjectionRegistrationV1,
    DocumentProjectionWorkerV1,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.document_projection import (
    DocumentRawNormalizerV1,
    decode_document_projection_v1,
)
from fyralis.connectors.fireflies_documents import FirefliesMeetingAnalysisDocumentV1
from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    NormalizationOutputKindV1,
    RawDeliveryV1,
)
from fyralis.ingestion import (
    DocumentProjectionEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_document_source_replay import _case

NOW = datetime(2026, 11, 6, 12, tzinfo=UTC)
CONTRACTS = {
    "fireflies": "fireflies.transcript.document.v1",
    "gmail": "gmail.message.document.v1",
    "google_calendar": "google_calendar.event.document.v1",
}


def _normalizer(source: str):  # type: ignore[no-untyped-def]
    config, raw, message, replay = _case(source)

    def replay_exact(message, raw_page, delivery):  # type: ignore[no-untyped-def]
        del delivery
        return replay(message, raw_page, configuration=config, revision_order=1)

    def contract(adaptation):  # type: ignore[no-untyped-def]
        del adaptation
        return CONTRACTS[source]

    return (
        raw,
        message,
        DocumentRawNormalizerV1(
            source=source,  # type: ignore[arg-type]
            replay=replay_exact,
            projection_contract=contract,
            producer_versions=ProducerVersionsV1(
                connector_version="provider-free-v1",
                parser_version="provider-free-v1",
                normalizer_version=f"{source}-document-v1",
            ),
            normalized_at=lambda: NOW,
        ),
    )


@pytest.mark.parametrize("source", tuple(CONTRACTS))
def test_document_transport_seals_and_decodes_exact_source_contract(source: str) -> None:
    raw, message, normalizer = _normalizer(source)
    delivery = RawDeliveryV1(
        stream_name=f"fyralis.v1.raw.{source}",
        partition=0,
        offset=0,
        message=json.dumps(
            message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode(),
    )

    outputs = normalizer(message, raw, delivery)
    assert outputs
    assert all(item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in outputs)
    for output in outputs:
        envelope = deserialize_normalized_envelope(output.payload)
        assert isinstance(envelope.root, DocumentProjectionEnvelopeV1)
        decoded = decode_document_projection_v1(envelope.root)
        assert decoded.model_dump(mode="json") == json.loads(envelope.payload.projection_json)
    if source == "fireflies":
        assert any(
            isinstance(
                decode_document_projection_v1(deserialize_normalized_envelope(item.payload).root),
                FirefliesMeetingAnalysisDocumentV1,
            )
            for item in outputs
        )


def test_valid_empty_document_replay_emits_typed_control() -> None:
    raw, message, _normalizer_value = _normalizer("gmail")
    normalizer = DocumentRawNormalizerV1(
        source="gmail",
        replay=lambda _message, _raw, _delivery: (),
        projection_contract=lambda _adaptation: "gmail.message.document.v1",
        producer_versions=ProducerVersionsV1(
            connector_version="v1", parser_version="v1", normalizer_version="v1"
        ),
        normalized_at=lambda: NOW,
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.gmail", partition=0, offset=0, message=b"raw-message"
    )
    (output,) = normalizer(message, raw, delivery)
    assert output.kind is NormalizationOutputKindV1.CONTROL
    assert json.loads(output.payload) == {
        "capture_id": message.capture_id,
        "raw_digest": hashlib.sha256(raw).hexdigest(),
        "reason": "no_projectable_document",
        "schema_version": "document-normalization-control-v1",
        "source": "gmail",
    }


def test_projection_worker_verifies_authority_and_commits_after_projection() -> None:
    raw, message, normalizer = _normalizer("gmail")
    raw_delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.gmail", partition=0, offset=0, message=b"raw-message"
    )
    (output,) = normalizer(message, raw, raw_delivery)
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.normalized.gmail",
        partition=0,
        offset=4,
        message=output.payload,
    )
    commits: list[DurableDeliveryReceiptV1] = []

    class Consumer:
        def __init__(self) -> None:
            self.remaining = [delivery]

        def poll(self) -> RawDeliveryV1 | None:
            return self.remaining.pop() if self.remaining else None

        def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
            commits.append(receipt)

    checked = []

    def authority_check(assertion) -> None:  # type: ignore[no-untyped-def]
        checked.append(assertion)
        assert assertion.connector_installation_id == message.connector_installation_id

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        decoded = decode_document_projection_v1(envelope)
        assert decoded.model_dump(mode="json") == json.loads(envelope.payload.projection_json)
        return DocumentProjectionCompleteV1(
            tenant_id=envelope.authority_assertion.tenant_id,
            command_id=envelope.command_id_assertion,
            projection_digest=envelope.payload.projection_digest,
            normalized_wire_digest=hashlib.sha256(delivery.message).hexdigest(),
            evidence_count=1,
            retrieval_ready=True,
        )

    registration = DocumentProjectionRegistrationV1(
        source="gmail",
        accepted_normalizer_version="gmail-document-v1",
        projection_contracts=frozenset({"gmail.message.document.v1"}),
        authority_check=authority_check,
        projector=project,
    )
    capability = DocumentIngestionSourceCapabilityV1(
        source="gmail",
        raw_normalizer=RawNormalizerRegistrationV1(
            source="gmail", ingress_kinds=frozenset({"gmail_poll"}), normalizer=normalizer
        ),
        document_projection=registration,
    )
    capabilities = StaticDocumentIngestionCapabilitiesV1((capability,))
    outcome = DocumentProjectionWorkerV1(
        consumer=Consumer(), registry=capabilities.document_projections()
    ).process_one()

    assert outcome is not None and outcome.retrieval_ready
    assert checked
    assert commits[0].outcome == "DOCUMENT_PROJECTED"


def test_projection_worker_rejects_stale_authority_before_projection_or_commit() -> None:
    raw, message, normalizer = _normalizer("gmail")
    raw_delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.gmail", partition=0, offset=0, message=b"raw-message"
    )
    (output,) = normalizer(message, raw, raw_delivery)
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.normalized.gmail",
        partition=0,
        offset=0,
        message=output.payload,
    )

    class Consumer:
        def poll(self) -> RawDeliveryV1:
            return delivery

        def commit_durable(self, _receipt: DurableDeliveryReceiptV1) -> None:
            raise AssertionError("stale authority cannot commit")

    registration = DocumentProjectionRegistrationV1(
        source="gmail",
        accepted_normalizer_version="gmail-document-v1",
        projection_contracts=frozenset({"gmail.message.document.v1"}),
        authority_check=lambda _assertion: (_ for _ in ()).throw(ValueError("stale")),
        projector=lambda _envelope: (_ for _ in ()).throw(
            AssertionError("stale authority cannot project")
        ),
    )
    with pytest.raises(ValueError, match="stale"):
        DocumentProjectionWorkerV1(
            consumer=Consumer(),
            registry=StaticDocumentIngestionCapabilitiesV1(
                (
                    DocumentIngestionSourceCapabilityV1(
                        source="gmail",
                        raw_normalizer=RawNormalizerRegistrationV1(
                            source="gmail",
                            ingress_kinds=frozenset({"gmail_poll"}),
                            normalizer=normalizer,
                        ),
                        document_projection=registration,
                    ),
                )
            ).document_projections(),
        ).process_one()


@pytest.mark.parametrize("fault", ["topic", "version", "contract"])
def test_invalid_document_never_reaches_retirement_hook_or_commit(fault):
    raw, message, normalizer = _normalizer("gmail")
    (output,) = normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.gmail", partition=0, offset=0, message=b"fixture"
        ),
    )
    delivery = RawDeliveryV1(
        stream_name=(
            "fyralis.v1.normalized.google_calendar"
            if fault == "topic"
            else "fyralis.v1.normalized.gmail"
        ),
        partition=0,
        offset=1,
        message=output.payload,
    )

    def forbidden(*args):
        raise AssertionError("invalid source contract must not retire/project/commit")

    class Consumer:
        def poll(self):
            return delivery

        commit_durable = forbidden

    registration = DocumentProjectionRegistrationV1(
        source="gmail",
        accepted_normalizer_version="wrong" if fault == "version" else "gmail-document-v1",
        projection_contracts=frozenset(
            {"google_calendar.event.document.v1"}
            if fault == "contract"
            else {"gmail.message.document.v1"}
        ),
        authority_check=forbidden,
        projector=forbidden,
        retire_delivery=forbidden,
    )
    from fyralis.app.document_projection_worker import StaticDocumentProjectionRegistryV1

    with pytest.raises(ValueError):
        DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=StaticDocumentProjectionRegistryV1((registration,))
        ).process_one()
