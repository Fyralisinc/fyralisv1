"""Figma persisted replay and current native authority on the sole canonical owner."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from psycopg import Connection

from fyralis.app.bounded_source_ingestion_capability import (
    DescriptorLoader,
    bounded_source_ingestion_capability,
)
from fyralis.app.figma_authority import (
    CurrentApprovedFigmaAuthorityV1,
    FigmaAuthorizationProjector,
    current_figma_authority_v1,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.source_activation_figma import PersistedFigmaRawNormalizerV1
from fyralis.connectors.figma import FigmaError
from fyralis.connectors.runtime import PostgresAcquisitionState, RawDeliveryV1, RawObjectReader
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedBoundedSourceAuthorityV1,
)

FIGMA_MANAGED_PRODUCER_VERSIONS = ProducerVersionsV1(
    connector_version="figma-native-v1",
    parser_version="figma-rest-file-v1",
    normalizer_version="figma-file-snapshot-v2",
)

ConnectionFactory = Callable[[], Connection[Any]]


def build_persisted_figma_ingestion_capability(
    *,
    connect: ConnectionFactory,
    state: PostgresAcquisitionState,
    reader: RawObjectReader,
    load_authority: CurrentApprovedFigmaAuthorityV1,
    descriptor_loader: DescriptorLoader,
    coordinator: IngestionCoordinator,
    authority_connect: ConnectionFactory,
    retire_delivery: Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool] | None = None,
) -> IngestionSourceCapabilityV1:
    projector = FigmaAuthorizationProjector(authority_connect, load_authority)

    def authority_loader(assertion: AuthorityAssertionV1) -> TrustedBoundedSourceAuthorityV1:
        authority = load_authority()
        if authority is None or not authority.enabled:
            raise FigmaError(
                "Figma canonical authority is unavailable; verify and activate selection"
            )
        trusted = current_figma_authority_v1(authority_connect, authority)
        if assertion.model_dump() != trusted.installation.model_dump(exclude={"active"}):
            raise FigmaError("Figma canonical authority assertion differs; use current generation")
        return trusted

    def observe(envelope: NormalizedEnvelopeV1, authority: Any) -> None:
        if not isinstance(authority, TrustedBoundedSourceAuthorityV1):
            raise TypeError("Figma capability requires bounded Figma authority")
        projector.observe(envelope, authority)

    capability = bounded_source_ingestion_capability(
        source="figma",
        ingress_kinds=frozenset({"figma_rest", "figma_webhook"}),
        normalizer=PersistedFigmaRawNormalizerV1(
            state=state,
            reader=reader,
            load_authority=load_authority,
            producer_versions=FIGMA_MANAGED_PRODUCER_VERSIONS,
        ),
        authority_loader=authority_loader,
        accepted_normalizer_version="figma-file-snapshot-v2",
        descriptor_loader=descriptor_loader,
        coordinator=coordinator,
    )
    return replace(
        capability,
        evidence_capability=replace(
            capability.evidence_capability,
            authority_observer=observe,
            retire_delivery=retire_delivery,
        ),
    )
