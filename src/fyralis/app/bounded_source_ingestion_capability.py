from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fyralis.app.evidence_coordinator import EvidenceCapabilityRegistrationV1, TrustedAuthorityV1
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors import (
    RawNormalizer,
    trusted_ashby_authority_v1,
    trusted_aws_authority_v1,
    trusted_figma_authority_v1,
    trusted_hibob_authority_v1,
    trusted_miro_authority_v1,
)
from fyralis.evidence import SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    TrustedBoundedSourceAuthorityV1,
)

type BoundedSourceName = Literal["ashby", "aws", "figma", "hibob", "miro"]
DescriptorLoader = Callable[[TrustedBoundedSourceAuthorityV1], SourceDescriptor]
BoundedAuthorityLoader = Callable[[AuthorityAssertionV1], TrustedBoundedSourceAuthorityV1]


def bounded_source_ingestion_capability(
    *,
    source: BoundedSourceName,
    ingress_kinds: frozenset[str],
    normalizer: RawNormalizer,
    authority_loader: BoundedAuthorityLoader,
    accepted_normalizer_version: str,
    descriptor_loader: DescriptorLoader,
    coordinator: IngestionCoordinator,
) -> IngestionSourceCapabilityV1:
    if source not in {"ashby", "aws", "figma", "hibob", "miro"}:
        raise ValueError("unsupported bounded source capability")

    def load(assertion: AuthorityAssertionV1) -> TrustedBoundedSourceAuthorityV1:
        authority = authority_loader(assertion)
        if not isinstance(authority, TrustedBoundedSourceAuthorityV1):
            raise TypeError("bounded capability requires bounded authority")
        installation = authority.installation
        if (
            assertion.tenant_id != installation.tenant_id
            or assertion.source_instance_id != installation.source_instance_id
            or assertion.connector_installation_id != installation.connector_installation_id
            or assertion.installation_generation != installation.installation_generation
            or assertion.source_type != installation.source_type
        ):
            raise ValueError("bounded source authority assertion mismatch")
        return authority

    def coordinate(
        delivery: NormalizedDeliveryV1,
        authority: TrustedAuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        if not isinstance(authority, TrustedBoundedSourceAuthorityV1):
            raise TypeError("bounded source capability requires bounded authority")
        return coordinator.coordinate_bounded_source_v1(
            delivery,
            authority=authority,
            active_descriptor=active_descriptor,
        )

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        if not isinstance(authority, TrustedBoundedSourceAuthorityV1):
            raise TypeError("bounded source capability requires bounded authority")
        return descriptor_loader(authority)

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
        ),
    )


__all__ = [
    "bounded_source_ingestion_capability",
    "trusted_ashby_authority_v1",
    "trusted_aws_authority_v1",
    "trusted_figma_authority_v1",
    "trusted_hibob_authority_v1",
    "trusted_miro_authority_v1",
]
