"""Compose native jobs/profile ingestion through the existing bounded sole writer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Literal

from fyralis.app.bounded_source_ingestion_capability import (
    DescriptorLoader,
    bounded_source_ingestion_capability,
)
from fyralis.app.hr_source_authority import (
    ConnectionFactory,
    HRConfigurationV1,
    HRSourceAuthorizationProjectorV1,
    current_hr_authority_v1,
)
from fyralis.app.ingestion_composition import IngestionSourceCapabilityV1
from fyralis.app.source_activation_ashby import PersistedAshbyRawNormalizerV1
from fyralis.app.source_activation_hibob import PersistedHiBobRawNormalizerV1
from fyralis.connectors.ashby.native import AshbyAuthorityV1
from fyralis.connectors.hibob.native import HiBobInstallationV1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawDeliveryV1
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedBoundedSourceAuthorityV1,
)

HR_MANAGED_PRODUCER_VERSIONS = {
    "ashby": ProducerVersionsV1(
        connector_version="ashby-native-v1",
        parser_version="ashby-job-v1",
        normalizer_version="ashby-envelope-v2",
    ),
    "hibob": ProducerVersionsV1(
        connector_version="hibob-native-v1",
        parser_version="hibob-profile-v1",
        normalizer_version="hibob-envelope-v2",
    ),
}


def build_persisted_hr_ingestion_capability_v1(
    *,
    source: Literal["ashby", "hibob"],
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    load_authority: Callable[[], HRConfigurationV1 | None],
    descriptor_loader: DescriptorLoader,
    coordinator: IngestionCoordinator,
    retire_delivery: Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool] | None = None,
) -> IngestionSourceCapabilityV1:
    """Keep source authority and current access on one existing capability path."""

    def load_ashby() -> AshbyAuthorityV1 | None:
        value = load_authority()
        if value is not None and not isinstance(value, AshbyAuthorityV1):
            raise TypeError("Ashby capability received another source authority")
        return value

    def load_hibob() -> HiBobInstallationV1 | None:
        value = load_authority()
        if value is not None and not isinstance(value, HiBobInstallationV1):
            raise TypeError("HiBob capability received another source authority")
        return value

    def authority_loader(assertion: AuthorityAssertionV1) -> TrustedBoundedSourceAuthorityV1:
        value = load_ashby() if source == "ashby" else load_hibob()
        if value is None:
            raise PermissionError("HR canonical authority is unavailable")
        trusted = current_hr_authority_v1(authority_connect, value)
        if assertion.model_dump() != trusted.installation.model_dump(exclude={"active"}):
            raise PermissionError("HR canonical assertion differs from current authority")
        return trusted

    versions = HR_MANAGED_PRODUCER_VERSIONS[source]
    normalizer = (
        PersistedAshbyRawNormalizerV1(
            state=PostgresAcquisitionState(connect),
            load_authority=load_ashby,
            producer_versions=versions,
        )
        if source == "ashby"
        else PersistedHiBobRawNormalizerV1(
            state=PostgresAcquisitionState(connect),
            load_authority=load_hibob,
            producer_versions=versions,
        )
    )
    capability = bounded_source_ingestion_capability(
        source=source,
        ingress_kinds=(
            frozenset({"ashby_jobs_page", "ashby_webhook_wakeup"})
            if source == "ashby"
            else frozenset({"native_poll", "native_webhook"})
        ),
        normalizer=normalizer,
        authority_loader=authority_loader,
        accepted_normalizer_version=versions.normalizer_version,
        descriptor_loader=descriptor_loader,
        coordinator=coordinator,
    )
    projector = HRSourceAuthorizationProjectorV1(authority_connect, load_authority)
    return replace(
        capability,
        evidence_capability=replace(
            capability.evidence_capability,
            authority_observer=projector.observe,
            retire_delivery=retire_delivery,
        ),
    )
