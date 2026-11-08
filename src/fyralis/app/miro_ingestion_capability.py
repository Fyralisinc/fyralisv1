"""Production Miro raw normalization with persisted capture context."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.app.bounded_source_ingestion_capability import (
    DescriptorLoader,
    bounded_source_ingestion_capability,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.miro_runtime_checkpoint import PostgresMiroCheckpointStore
from fyralis.connectors.miro import (
    MiroInstallationV1,
    MiroRawNormalizerV1,
    MiroRejected,
    trusted_miro_authority_v1,
)
from fyralis.connectors.runtime import (
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    TrustedBoundedSourceAuthorityV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
LoadMiroAuthorityV1 = Callable[[], MiroInstallationV1 | None]


class PersistedMiroRawNormalizerV1:
    def __init__(
        self,
        *,
        connect: ConnectionFactory,
        load_authority: LoadMiroAuthorityV1,
    ) -> None:
        self._connect = connect
        self._load_authority = load_authority

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        authority = self._load_authority()
        if authority is None or not authority.enabled:
            raise MiroRejected("Miro normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV3):
            raise MiroRejected("Miro normalization requires raw capture v3")
        store = PostgresMiroCheckpointStore(self._connect, authority)
        checkpoint = store.checkpoint_for_message(message)
        return MiroRawNormalizerV1(authority, checkpoint)(
            message, raw_page, delivery
        )


def build_persisted_miro_ingestion_capability(
    *,
    connect: ConnectionFactory,
    load_authority: LoadMiroAuthorityV1,
    descriptor_loader: DescriptorLoader,
    coordinator: IngestionCoordinator,
) -> IngestionSourceCapabilityV1:
    def authority_loader(
        assertion: AuthorityAssertionV1,
    ) -> TrustedBoundedSourceAuthorityV1:
        authority = load_authority()
        if authority is None or not authority.enabled:
            raise MiroRejected("Miro canonical authority is unavailable")
        trusted = trusted_miro_authority_v1(authority)
        installation = trusted.installation
        if (
            assertion.tenant_id != installation.tenant_id
            or assertion.source_instance_id != installation.source_instance_id
            or assertion.connector_installation_id
            != installation.connector_installation_id
            or assertion.installation_generation
            != installation.installation_generation
            or assertion.source_type != "miro"
        ):
            raise MiroRejected("Miro canonical authority assertion differs")
        return trusted

    return bounded_source_ingestion_capability(
        source="miro",
        ingress_kinds=frozenset({"native_poll"}),
        normalizer=PersistedMiroRawNormalizerV1(
            connect=connect, load_authority=load_authority
        ),
        authority_loader=authority_loader,
        accepted_normalizer_version="miro-evidence-v1",
        descriptor_loader=descriptor_loader,
        coordinator=coordinator,
    )


__all__ = [
    "PersistedMiroRawNormalizerV1",
    "build_persisted_miro_ingestion_capability",
]
