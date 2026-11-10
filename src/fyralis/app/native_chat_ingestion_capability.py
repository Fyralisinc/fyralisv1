from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.evidence_coordinator import EvidenceCapabilityRegistrationV1, TrustedAuthorityV1
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.native_chat_authority import NativeChatAuthorityObserverV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors import RawNormalizer
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
)

type NativeChatSource = Literal["telegram", "discord", "signal"]
ChatAuthorityLoader = Callable[[AuthorityAssertionV1], TrustedNativeChatAuthorityV1]
DescriptorLoader = Callable[[TrustedNativeChatAuthorityV1], SourceDescriptor]


def native_chat_ingestion_capability(
    *,
    source: NativeChatSource,
    ingress_kinds: frozenset[str],
    normalizer: RawNormalizer,
    authority_loader: ChatAuthorityLoader,
    accepted_normalizer_version: str,
    descriptor_loader: DescriptorLoader,
    coordinator: IngestionCoordinator,
    authorization: AuthorizationCoordinator,
) -> IngestionSourceCapabilityV1:
    """Compose one native chat source from raw replay through canonical Evidence."""

    if source not in {"telegram", "discord", "signal"}:
        raise ValueError("unsupported native chat capability")

    def load(assertion: AuthorityAssertionV1) -> TrustedNativeChatAuthorityV1:
        authority = authority_loader(assertion)
        if not isinstance(authority, TrustedNativeChatAuthorityV1):
            raise TypeError("native chat capability requires native chat authority")
        installation = authority.installation
        if (
            assertion.tenant_id != installation.tenant_id
            or assertion.source_instance_id != installation.source_instance_id
            or assertion.connector_installation_id != installation.connector_installation_id
            or assertion.installation_generation != installation.installation_generation
            or assertion.source_type != source
            or installation.source_type != source
        ):
            raise ValueError("native chat authority assertion mismatch")
        return authority

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedNativeChatAuthorityV1):
            raise TypeError("native chat capability requires native chat authority")
        return coordinator.coordinate_native_chat_v1(
            delivery, authority=authority, active_descriptor=active_descriptor
        )

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedNativeChatAuthorityV1):
            raise TypeError("native chat capability requires native chat authority")
        return descriptor_loader(authority)

    observer = NativeChatAuthorityObserverV1(authorization)

    def observe(envelope: NormalizedEnvelopeV1, authority: TrustedAuthorityV1) -> None:
        if not isinstance(authority, TrustedNativeChatAuthorityV1):
            raise TypeError("native chat capability requires native chat authority")
        observer(envelope, authority)

    return IngestionSourceCapabilityV1(
        source=source,
        raw_normalizer=RawNormalizerRegistrationV1(
            source=source,
            ingress_kinds=ingress_kinds,
            normalizer=normalizer,
        ),
        evidence_capability=EvidenceCapabilityRegistrationV1(
            source=source,
            accepted_normalizer_version=accepted_normalizer_version,
            authority_loader=load,
            descriptor_loader=descriptor,
            coordinator=coordinate,
            authority_observer=observe,
        ),
    )


__all__ = ["native_chat_ingestion_capability"]
