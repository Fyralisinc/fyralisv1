from __future__ import annotations

from collections.abc import Callable

from fyralis.app.evidence_coordinator import (
    AuthorityObserver,
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
)
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    trusted_github_authority_v1,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors import (
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
    normalize_github_resource_page_v3,
)
from fyralis.connectors.github import normalize_github_webhook_control_v1
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    ProducerVersionsV1,
    TrustedGitHubAuthorityV1,
)

GitHubDescriptorLoader = Callable[[TrustedGitHubAuthorityV1], SourceDescriptor]


def github_v3_raw_normalizer_registration(
    *,
    authority_store: PostgresGitHubInstallationAuthorityStore,
    producer_versions: ProducerVersionsV1,
) -> RawNormalizerRegistrationV1:
    if producer_versions.normalizer_version != "github-normalizer-v1":
        raise ValueError("GitHub V3 capability requires github-normalizer-v1")

    def normalize(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = trusted_github_authority_v1(
            authority_store.load(
                AuthorityAssertionV1(
                    tenant_id=message.tenant_id,
                    source_instance_id=message.source_instance_id,
                    connector_installation_id=message.connector_installation_id,
                    installation_generation=message.installation_generation,
                    source_type="github",
                )
            )
        )
        if (
            isinstance(message, RawCaptureMessageV3)
            and message.ingress_kind == "github_webhook_wakeup"
        ):
            return (
                normalize_github_webhook_control_v1(
                    message, raw_page, delivery, authority=authority
                ),
            )
        return normalize_github_resource_page_v3(
            message,
            raw_page,
            delivery,
            authority=authority,
            producer_versions=producer_versions,
        )

    return RawNormalizerRegistrationV1(
        source="github",
        ingress_kinds=frozenset({"github_poll", "github_webhook_wakeup"}),
        normalizer=normalize,
    )


def github_v3_ingestion_capability(
    *,
    authority_store: PostgresGitHubInstallationAuthorityStore,
    producer_versions: ProducerVersionsV1,
    descriptor_loader: GitHubDescriptorLoader,
    coordinator: IngestionCoordinator,
    authority_observer: AuthorityObserver | None = None,
) -> IngestionSourceCapabilityV1:
    """Build the sole current GitHub work raw-to-Evidence capability row."""

    def load(assertion: AuthorityAssertionV1) -> TrustedGitHubAuthorityV1:
        return trusted_github_authority_v1(authority_store.load(assertion))

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedGitHubAuthorityV1):
            raise TypeError("GitHub capability requires GitHub authority")
        return descriptor_loader(authority)

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedGitHubAuthorityV1):
            raise TypeError("GitHub capability requires GitHub authority")
        return coordinator.coordinate_github_v1(
            delivery, authority=authority, active_descriptor=active_descriptor
        )

    return IngestionSourceCapabilityV1(
        source="github",
        raw_normalizer=github_v3_raw_normalizer_registration(
            authority_store=authority_store,
            producer_versions=producer_versions,
        ),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source="github",
            accepted_normalizer_version=producer_versions.normalizer_version,
            authority_loader=load,
            descriptor_loader=descriptor,
            coordinator=coordinate,
            authority_observer=authority_observer,
        ),
    )
