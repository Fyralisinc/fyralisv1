from __future__ import annotations

from collections.abc import Callable

from fyralis.app.evidence_coordinator import EvidenceCapabilityRegistrationV1, TrustedAuthorityV1
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.runtime import RawNormalizer
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    TrustedDiscordAuthorityV1,
)

DiscordAuthorityLoader = Callable[[AuthorityAssertionV1], TrustedDiscordAuthorityV1]
DiscordDescriptorLoader = Callable[[TrustedDiscordAuthorityV1], SourceDescriptor]


def discord_v3_ingestion_capability(
    *,
    normalizer: RawNormalizer,
    authority_loader: DiscordAuthorityLoader,
    descriptor_loader: DiscordDescriptorLoader,
    coordinator: IngestionCoordinator,
) -> IngestionSourceCapabilityV1:
    """Build Discord's current raw-to-Evidence capability row."""

    def load(assertion: AuthorityAssertionV1) -> TrustedDiscordAuthorityV1:
        authority = authority_loader(assertion)
        if not isinstance(authority, TrustedDiscordAuthorityV1):
            raise TypeError("Discord capability requires Discord authority")
        installation = authority.installation
        if (
            assertion.tenant_id != installation.tenant_id
            or assertion.source_instance_id != installation.source_instance_id
            or assertion.connector_installation_id != installation.connector_installation_id
            or assertion.installation_generation != installation.installation_generation
            or assertion.source_type != "discord"
        ):
            raise ValueError("Discord authority assertion mismatch")
        return authority

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedDiscordAuthorityV1):
            raise TypeError("Discord capability requires Discord authority")
        return descriptor_loader(authority)

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedDiscordAuthorityV1):
            raise TypeError("Discord capability requires Discord authority")
        return coordinator.coordinate_discord_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
        )

    return IngestionSourceCapabilityV1(
        source="discord",
        raw_normalizer=RawNormalizerRegistrationV1(
            source="discord",
            ingress_kinds=frozenset({"discord_rest"}),
            normalizer=normalizer,
        ),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source="discord",
            accepted_normalizer_version="discord-native-evidence-v1",
            authority_loader=load,
            descriptor_loader=descriptor,
            coordinator=coordinate,
        ),
    )
