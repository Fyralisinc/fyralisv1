from __future__ import annotations

from collections.abc import Callable

from fyralis.app.evidence_coordinator import (
    AuthorityObserver,
    ConnectionFactory,
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.jira_authority import JiraAuthorizationProjector
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors import (
    NormalizationOutputV1,
    RawCaptureMessage,
    RawDeliveryV1,
    normalize_jira_resource_page_v3,
)
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedJiraAuthorityV1,
)

JiraDescriptorLoader = Callable[[TrustedJiraAuthorityV1], SourceDescriptor]


def jira_v3_raw_normalizer_registration(
    *,
    authority_store: PostgresJiraInstallationAuthorityStore,
    producer_versions: ProducerVersionsV1,
) -> RawNormalizerRegistrationV1:
    if producer_versions.normalizer_version != "jira-normalizer-v1":
        raise ValueError("Jira V3 capability requires jira-normalizer-v1")

    def normalize(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = authority_store.load(
            AuthorityAssertionV1(
                tenant_id=message.tenant_id,
                source_instance_id=message.source_instance_id,
                connector_installation_id=message.connector_installation_id,
                installation_generation=message.installation_generation,
                source_type="jira",
            )
        )
        return normalize_jira_resource_page_v3(
            message,
            raw_page,
            delivery,
            authority=authority,
            producer_versions=producer_versions,
        )

    return RawNormalizerRegistrationV1(
        source="jira", ingress_kinds=frozenset({"jira_poll"}), normalizer=normalize
    )


def jira_v3_ingestion_capability(
    *,
    authority_store: PostgresJiraInstallationAuthorityStore,
    producer_versions: ProducerVersionsV1,
    descriptor_loader: JiraDescriptorLoader,
    coordinator: IngestionCoordinator,
    authority_observer: AuthorityObserver | None = None,
    authority_connect: ConnectionFactory | None = None,
) -> IngestionSourceCapabilityV1:
    """Build the sole current Jira raw-to-Evidence capability row."""

    def load(assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        return authority_store.load(assertion)

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedJiraAuthorityV1):
            raise TypeError("Jira capability requires Jira authority")
        return descriptor_loader(authority)

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedJiraAuthorityV1):
            raise TypeError("Jira capability requires Jira authority")
        return coordinator.coordinate_jira_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
        )

    if authority_observer is None:
        projector = JiraAuthorizationProjector(authority_connect or coordinator._connect)

        def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
            if not isinstance(authority, TrustedJiraAuthorityV1):
                raise TypeError("Jira capability requires Jira authority")
            projector.observe(envelope, authority)

        authority_observer = observe

    return IngestionSourceCapabilityV1(
        source="jira",
        raw_normalizer=jira_v3_raw_normalizer_registration(
            authority_store=authority_store,
            producer_versions=producer_versions,
        ),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source="jira",
            accepted_normalizer_version=producer_versions.normalizer_version,
            authority_loader=load,
            descriptor_loader=descriptor,
            coordinator=coordinate,
            authority_observer=authority_observer,
        ),
    )
