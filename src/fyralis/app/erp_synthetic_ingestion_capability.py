"""Closed qualification composition; reuse the existing normalization/canonical workers."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fyralis.app.erp_synthetic_authority import (
    ConnectionFactory,
    current_erp_synthetic_authority_v1,
    observe_erp_synthetic_authority_v1,
)
from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
    native_source_descriptor,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.runtime.acquisition import AcquisitionInstallationV1
from fyralis.connectors.runtime.kafka import KafkaConfirmedPublisher, KafkaNormalizationBroker
from fyralis.connectors.runtime.types import RawDeliveryV1
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.ingestion.coordinator import IngestionCoordinator
from fyralis.ingestion.erp_synthetic import ERP_NORMALIZER_VERSION, TrustedErpSyntheticAuthorityV1
from fyralis.ingestion.outcomes import IngestionDeliveryOutcomeV1, NormalizedDeliveryV1
from fyralis.ingestion.types import AuthorityAssertionV1, NormalizedEnvelopeV1


def erp_synthetic_broker_for_delivery_v1(
    publisher: KafkaConfirmedPublisher, delivery: RawDeliveryV1, *, topic_partitions: int
) -> KafkaNormalizationBroker:
    """Bind every outcome of one native ERP delivery to its existing raw partition."""
    if (
        not 1 <= topic_partitions <= 256
        or delivery.stream_name != "fyralis.v1.raw.erp_synthetic"
        or not 0 <= delivery.partition < topic_partitions
    ):
        raise ValueError("synthetic raw delivery partition scope differs")
    return KafkaNormalizationBroker(publisher, partition_key=f"{delivery.partition:064x}")


def erp_synthetic_raw_registration_v1() -> RawNormalizerRegistrationV1:
    return RawNormalizerRegistrationV1(
        source="erp_synthetic",
        ingress_kinds=frozenset({"erp_synthetic_poll"}),
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )


def erp_synthetic_evidence_registration_v1(
    connect: ConnectionFactory,
    installations: tuple[AcquisitionInstallationV1, ...],
    *,
    authority_connect: ConnectionFactory,
    clock: Callable[[], datetime],
) -> EvidenceCapabilityRegistrationV1:
    by_identity = {
        (str(item.tenant_id), str(item.source_instance_id), item.connector_installation_id): item
        for item in installations
    }
    if not installations or len(by_identity) != len(installations):
        raise ValueError("synthetic capability requires unique approved installations")
    ledger = EvidenceLedger(connect)
    descriptor_ledger = EvidenceLedger(authority_connect)
    coordinator = IngestionCoordinator(
        connect, ledger, clock=clock, accepted_normalizer_version=ERP_NORMALIZER_VERSION
    )

    def load(assertion: AuthorityAssertionV1) -> TrustedErpSyntheticAuthorityV1:
        key = (
            str(assertion.tenant_id),
            str(assertion.source_instance_id),
            assertion.connector_installation_id,
        )
        expected = by_identity.get(key)
        if (
            expected is None
            or assertion.installation_generation != expected.installation_generation
            or assertion.source_type != "erp_synthetic"
        ):
            raise PermissionError("synthetic delivery installation is not approved")
        return current_erp_synthetic_authority_v1(authority_connect, expected)

    def coordinate(
        delivery: NormalizedDeliveryV1, authority: TrustedAuthorityV1, descriptor: SourceDescriptor
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedErpSyntheticAuthorityV1):
            raise TypeError("synthetic capability requires synthetic authority")
        return coordinator.coordinate_erp_synthetic_v1(
            delivery, authority=authority, active_descriptor=descriptor
        )

    def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
        if not isinstance(authority, TrustedErpSyntheticAuthorityV1):
            raise TypeError("synthetic capability requires synthetic authority")
        observe_erp_synthetic_authority_v1(authority_connect, envelope, authority)

    return EvidenceCapabilityRegistrationV1(
        source="erp_synthetic",
        accepted_normalizer_version=ERP_NORMALIZER_VERSION,
        authority_loader=load,
        descriptor_loader=lambda authority: native_source_descriptor(descriptor_ledger, authority),
        coordinator=coordinate,
        authority_observer=observe,
    )
