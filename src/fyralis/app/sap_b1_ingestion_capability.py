"""Explicit SAP binding to existing raw and canonical process capabilities."""

from collections.abc import Callable
from datetime import datetime

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
    native_source_descriptor,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.app.sap_b1_authority import (
    ConnectionFactory,
    current_sap_b1_authority_v1,
    observe_sap_b1_authority_v1,
)
from fyralis.connectors.runtime import AcquisitionInstallationV1, RawDeliveryV1
from fyralis.connectors.runtime.kafka import KafkaConfirmedPublisher, KafkaNormalizationBroker
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.ingestion.coordinator import IngestionCoordinator
from fyralis.ingestion.outcomes import IngestionDeliveryOutcomeV1, NormalizedDeliveryV1
from fyralis.ingestion.sap_b1 import (
    SAP_GROUNDING_POLICY,
    SAP_NORMALIZER_VERSION,
    TrustedSapB1AuthorityV1,
)
from fyralis.ingestion.types import AuthorityAssertionV1, NormalizedEnvelopeV1


def sap_b1_raw_registration_v1(
    bindings: dict[tuple[str, str], tuple[SapB1ConfigV1, ...]],
) -> RawNormalizerRegistrationV1:
    return RawNormalizerRegistrationV1(
        source="sap_b1",
        ingress_kinds=frozenset({"sap_b1_poll"}),
        normalizer=SapB1RawNormalizerV1(bindings),
    )


def sap_b1_broker_for_delivery_v1(
    publisher: KafkaConfirmedPublisher, delivery: RawDeliveryV1, *, topic_partitions: int
) -> KafkaNormalizationBroker:
    if (
        delivery.stream_name != "fyralis.v1.raw.sap_b1"
        or not 1 <= topic_partitions <= 256
        or not 0 <= delivery.partition < topic_partitions
    ):
        raise ValueError("SAP raw partition scope differs")
    return KafkaNormalizationBroker(publisher, partition_key=f"{delivery.partition:064x}")


def sap_b1_evidence_registration_v1(
    connect: ConnectionFactory,
    installations: tuple[AcquisitionInstallationV1, ...],
    *,
    authority_connect: ConnectionFactory,
    clock: Callable[[], datetime],
) -> EvidenceCapabilityRegistrationV1:
    approved = {
        (str(i.tenant_id), str(i.source_instance_id), i.connector_installation_id): i
        for i in installations
    }
    if not approved or len(approved) != len(installations):
        raise ValueError("SAP requires unique approved installations")
    coordinator = IngestionCoordinator(
        connect,
        EvidenceLedger(connect),
        clock=clock,
        accepted_normalizer_version=SAP_NORMALIZER_VERSION,
        source_grounding_policy_version=SAP_GROUNDING_POLICY,
    )
    descriptors = EvidenceLedger(authority_connect)

    def load(assertion: AuthorityAssertionV1) -> TrustedSapB1AuthorityV1:
        installation = approved.get(
            (
                str(assertion.tenant_id),
                str(assertion.source_instance_id),
                assertion.connector_installation_id,
            )
        )
        if (
            installation is None
            or assertion.source_type != "sap_b1"
            or assertion.installation_generation != installation.installation_generation
        ):
            raise PermissionError("SAP delivery installation not approved")
        return current_sap_b1_authority_v1(authority_connect, installation)

    def coordinate(
        delivery: NormalizedDeliveryV1, authority: TrustedAuthorityV1, descriptor: SourceDescriptor
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedSapB1AuthorityV1):
            raise TypeError("SAP capability requires SAP authority")
        return coordinator.coordinate_sap_b1_v1(
            delivery, authority=authority, active_descriptor=descriptor
        )

    def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
        if not isinstance(authority, TrustedSapB1AuthorityV1):
            raise TypeError("SAP observer requires SAP authority")
        observe_sap_b1_authority_v1(authority_connect, envelope, authority)

    return EvidenceCapabilityRegistrationV1(
        source="sap_b1",
        accepted_normalizer_version=SAP_NORMALIZER_VERSION,
        authority_loader=load,
        descriptor_loader=lambda a: native_source_descriptor(descriptors, a),
        coordinator=coordinate,
        authority_observer=observe,
    )
