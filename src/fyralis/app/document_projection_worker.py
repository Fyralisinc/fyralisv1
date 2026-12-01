from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import Field

from fyralis.connectors import DurableDeliveryReceiptV1, RawDeliveryV1, ingestion_topic_v1
from fyralis.foundation import Contract, TenantId
from fyralis.ingestion import (
    DOCUMENT_PROJECTION_COMMAND_DOMAIN_V1,
    AuthorityAssertionV1,
    DocumentProjectionContractV1,
    DocumentProjectionEnvelopeV1,
    NormalizedRecordKindV1,
    deserialize_normalized_envelope,
)

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class DurableDocumentDeliveryConsumer(Protocol):
    def poll(self) -> RawDeliveryV1 | None: ...

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None: ...


class DocumentProjectionCompleteV1(Contract):
    outcome: Literal["DOCUMENT_PROJECTED"] = "DOCUMENT_PROJECTED"
    tenant_id: TenantId
    command_id: NonBlank
    projection_digest: Sha256Hex
    normalized_wire_digest: Sha256Hex
    evidence_count: Annotated[int, Field(ge=0)]
    retrieval_ready: Literal[True]


class DocumentProjectionCall(Protocol):
    def __call__(self, envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1: ...


class DocumentAuthorityCheck(Protocol):
    def __call__(self, assertion: AuthorityAssertionV1) -> None: ...


@dataclass(frozen=True)
class DocumentProjectionRegistrationV1:
    source: str
    accepted_normalizer_version: str
    projection_contracts: frozenset[DocumentProjectionContractV1]
    authority_check: DocumentAuthorityCheck
    projector: DocumentProjectionCall
    retire_delivery: Callable[[RawDeliveryV1, DocumentProjectionEnvelopeV1], bool] | None = None

    def __post_init__(self) -> None:
        ingestion_topic_v1("normalized", self.source)
        if not self.accepted_normalizer_version.strip():
            raise ValueError("document projection requires an explicit normalizer version")
        if not self.projection_contracts:
            raise ValueError("document projection requires an exact contract set")


class StaticDocumentProjectionRegistryV1:
    def __init__(self, registrations: Iterable[DocumentProjectionRegistrationV1]) -> None:
        values: dict[str, DocumentProjectionRegistrationV1] = {}
        for registration in registrations:
            if registration.source in values:
                raise ValueError("duplicate document projection registration")
            values[registration.source] = registration
        if not values:
            raise ValueError("document projection registry cannot be empty")
        self._registrations = values

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self._registrations))

    def resolve(self, source: str) -> DocumentProjectionRegistrationV1:
        try:
            return self._registrations[source]
        except KeyError as error:
            raise ValueError("source has no document projection capability") from error


@dataclass
class DocumentProjectionWorkerV1:
    consumer: DurableDocumentDeliveryConsumer
    registry: StaticDocumentProjectionRegistryV1

    def process_one(self) -> DocumentProjectionCompleteV1 | None:
        delivery = self.consumer.poll()
        if delivery is None:
            return None
        source = _normalized_source(delivery.stream_name)
        registration = self.registry.resolve(source)
        envelope = deserialize_normalized_envelope(delivery.message)
        if envelope.authority_assertion.source_type != source:
            raise ValueError("document projection topic source does not match its envelope")
        if (
            envelope.producer_versions.normalizer_version
            != registration.accepted_normalizer_version
        ):
            raise ValueError("document projection normalizer version is unsupported")
        if envelope.record_kind is not NormalizedRecordKindV1.DOCUMENT_PROJECTION or not isinstance(
            envelope.root, DocumentProjectionEnvelopeV1
        ):
            raise ValueError("document projection worker received a non-document envelope")
        document_envelope = envelope.root
        if document_envelope.command_domain != DOCUMENT_PROJECTION_COMMAND_DOMAIN_V1:
            raise ValueError("document projection command domain is unsupported")
        if document_envelope.payload.projection_contract not in registration.projection_contracts:
            raise ValueError("document projection contract is unsupported for source")
        if registration.retire_delivery is not None and registration.retire_delivery(
            delivery, document_envelope
        ):
            self.consumer.commit_durable(
                DurableDeliveryReceiptV1(
                    stream_name=delivery.stream_name,
                    partition=delivery.partition,
                    offset=delivery.offset,
                    message_digest=hashlib.sha256(delivery.message).hexdigest(),
                    outcome="QUARANTINED",
                )
            )
            return None
        registration.authority_check(document_envelope.authority_assertion)
        outcome = registration.projector(document_envelope)
        wire_digest = hashlib.sha256(delivery.message).hexdigest()
        if (
            outcome.tenant_id != document_envelope.authority_assertion.tenant_id
            or outcome.command_id != document_envelope.command_id_assertion
            or outcome.projection_digest != document_envelope.payload.projection_digest
            or outcome.normalized_wire_digest != wire_digest
        ):
            raise RuntimeError("document projector outcome does not match its trusted envelope")
        self.consumer.commit_durable(
            DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=wire_digest,
                outcome=outcome.outcome,
            )
        )
        return outcome

    def run_bounded(self, *, max_messages: int) -> tuple[DocumentProjectionCompleteV1, ...]:
        if max_messages < 1:
            raise ValueError("document projection bound must be positive")
        outcomes: list[DocumentProjectionCompleteV1] = []
        while len(outcomes) < max_messages:
            outcome = self.process_one()
            if outcome is None:
                break
            outcomes.append(outcome)
        return tuple(outcomes)


def _normalized_source(stream_name: str) -> str:
    prefix = "fyralis.v1.normalized."
    if not stream_name.startswith(prefix):
        raise ValueError("document delivery is outside the normalized manifest")
    source = stream_name[len(prefix) :]
    ingestion_topic_v1("normalized", source)
    return source


__all__ = [
    "DocumentProjectionCompleteV1",
    "DocumentProjectionRegistrationV1",
    "DocumentProjectionWorkerV1",
    "StaticDocumentProjectionRegistryV1",
]
