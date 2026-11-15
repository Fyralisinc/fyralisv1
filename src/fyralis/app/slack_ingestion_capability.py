from __future__ import annotations

from collections.abc import Callable

from fyralis.app.evidence_coordinator import (
    AuthorityObserver,
    ConnectionFactory,
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    trusted_slack_authority_v1,
)
from fyralis.connectors import (
    NormalizationOutputV1,
    RawCaptureMessage,
    RawDeliveryV1,
    SlackInstallationAuthorityV1,
    normalize_slack_raw_v3,
)
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    TrustedSlackAuthorityV1,
)

SlackDescriptorLoader = Callable[[TrustedSlackAuthorityV1], SourceDescriptor]


def slack_v3_raw_normalizer_registration(
    *, authority_store: PostgresSlackInstallationAuthorityStore
) -> RawNormalizerRegistrationV1:
    def normalize(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = authority_store.load(
            AuthorityAssertionV1(
                tenant_id=message.tenant_id,
                source_instance_id=message.source_instance_id,
                connector_installation_id=message.connector_installation_id,
                installation_generation=message.installation_generation,
                source_type="slack",
            )
        )
        return normalize_slack_raw_v3(
            message,
            raw_page,
            delivery,
            authority=authority,
        )

    return RawNormalizerRegistrationV1(
        source="slack",
        ingress_kinds=frozenset({"slack_poll", "slack_event", "slack_file"}),
        normalizer=normalize,
    )


def slack_v3_ingestion_capability(
    *,
    authority_store: PostgresSlackInstallationAuthorityStore,
    descriptor_loader: SlackDescriptorLoader,
    coordinator: IngestionCoordinator,
    authority_observer: AuthorityObserver | None = None,
    authority_connect: ConnectionFactory | None = None,
) -> IngestionSourceCapabilityV1:
    """Build the sole current Slack raw-to-Evidence capability row."""

    projector = SlackAuthorizationProjector(authority_connect or coordinator._connect)
    reconciled: TrustedSlackAuthorityV1 | None = None

    def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
        nonlocal reconciled
        if not isinstance(authority, TrustedSlackAuthorityV1):
            raise TypeError("Slack capability requires Slack authority")
        if reconciled != authority:
            projector.reconcile_authority(
                authority, authority_version=authority.installation.installation_generation
            )
            reconciled = authority
        projector.observe(envelope, authority)

    def load_installation(
        assertion: AuthorityAssertionV1,
    ) -> SlackInstallationAuthorityV1:
        return authority_store.load(assertion)

    def load_evidence(assertion: AuthorityAssertionV1) -> TrustedSlackAuthorityV1:
        return trusted_slack_authority_v1(load_installation(assertion))

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedSlackAuthorityV1):
            raise TypeError("Slack capability requires Slack authority")
        return descriptor_loader(authority)

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedSlackAuthorityV1):
            raise TypeError("Slack capability requires Slack authority")
        return coordinator.coordinate_slack_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
        )

    return IngestionSourceCapabilityV1(
        source="slack",
        raw_normalizer=slack_v3_raw_normalizer_registration(authority_store=authority_store),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source="slack",
            accepted_normalizer_version="slack-governed-v1",
            authority_loader=load_evidence,
            descriptor_loader=descriptor,
            coordinator=coordinate,
            authority_observer=authority_observer or observe,
        ),
    )
