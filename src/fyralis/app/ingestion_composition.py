from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from fyralis.app.commands import RuntimeRole
from fyralis.app.evidence_coordinator import (
    ConnectionFactory,
    ControlHandler,
    DurableDeliveryConsumer,
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.raw_normalizer import (
    RawDeliveryConsumer,
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import NormalizationBroker, RawObjectReader


def _no_cleanup() -> None:
    return None


@dataclass(frozen=True)
class IngestionSourceCapabilityV1:
    """One source's complete raw-to-canonical application registration."""

    source: str
    raw_normalizer: RawNormalizerRegistrationV1
    evidence_capability: EvidenceCapabilityRegistrationV1

    def __post_init__(self) -> None:
        if self.raw_normalizer.source != self.source:
            raise ValueError("raw normalizer source differs from the capability source")
        if self.evidence_capability.source != self.source:
            raise ValueError("Evidence capability source differs from the capability source")


class StaticIngestionCapabilitiesV1:
    """Closed full-path source rows shared by the two ingestion process compositions."""

    def __init__(self, capabilities: Iterable[IngestionSourceCapabilityV1]) -> None:
        values: dict[str, IngestionSourceCapabilityV1] = {}
        for capability in capabilities:
            if capability.source in values:
                raise ValueError("duplicate source ingestion capability")
            values[capability.source] = capability
        if not values:
            raise ValueError("ingestion capability set cannot be empty")
        self._capabilities = values

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self._capabilities))

    def raw_normalizers(self) -> StaticRawNormalizerRegistry:
        return StaticRawNormalizerRegistry(
            capability.raw_normalizer for capability in self._capabilities.values()
        )

    def evidence_capabilities(self) -> StaticEvidenceCapabilityRegistry:
        return StaticEvidenceCapabilityRegistry(
            capability.evidence_capability for capability in self._capabilities.values()
        )


class RawNormalizerCapabilitiesV1(Protocol):
    @property
    def sources(self) -> tuple[str, ...]: ...

    def raw_normalizers(self) -> StaticRawNormalizerRegistry: ...


def compose_raw_normalizer_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: RawNormalizerCapabilitiesV1,
    consumer: RawDeliveryConsumer,
    objects: RawObjectReader,
    broker: NormalizationBroker,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    worker = RawNormalizerWorker(
        consumer=consumer,
        objects=objects,
        broker=broker,
        registry=capabilities.raw_normalizers(),
    )
    return compose_ingestion_role_process(
        RuntimeRole.RAW_NORMALIZER,
        environment,
        process_one=worker.process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


def compose_evidence_coordinator_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: StaticIngestionCapabilitiesV1,
    consumer: DurableDeliveryConsumer,
    connect: ConnectionFactory,
    clock: Callable[[], datetime],
    cluster_id: str,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
    control_handlers: Mapping[str, ControlHandler] | None = None,
) -> RoleProcess:
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(connect, clock=clock),
        cluster_id=cluster_id,
        control_handlers={} if control_handlers is None else control_handlers,
    )
    return compose_ingestion_role_process(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        process_one=worker.process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )
