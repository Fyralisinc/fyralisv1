from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_projection_worker import (
    DocumentProjectionRegistrationV1,
    DocumentProjectionWorkerV1,
    DurableDocumentDeliveryConsumer,
    StaticDocumentProjectionRegistryV1,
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
class DocumentIngestionSourceCapabilityV1:
    """One document source's raw replay and sole canonical projection row."""

    source: str
    raw_normalizer: RawNormalizerRegistrationV1
    document_projection: DocumentProjectionRegistrationV1

    def __post_init__(self) -> None:
        if self.raw_normalizer.source != self.source:
            raise ValueError("document raw normalizer source differs from capability source")
        if self.document_projection.source != self.source:
            raise ValueError("document projection source differs from capability source")


class StaticDocumentIngestionCapabilitiesV1:
    def __init__(self, capabilities: Iterable[DocumentIngestionSourceCapabilityV1]) -> None:
        values: dict[str, DocumentIngestionSourceCapabilityV1] = {}
        for capability in capabilities:
            if capability.source in values:
                raise ValueError("duplicate document source ingestion capability")
            values[capability.source] = capability
        if not values:
            raise ValueError("document ingestion capability set cannot be empty")
        self._capabilities = values

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self._capabilities))

    def raw_normalizers(self) -> StaticRawNormalizerRegistry:
        return StaticRawNormalizerRegistry(
            capability.raw_normalizer for capability in self._capabilities.values()
        )

    def document_projections(self) -> StaticDocumentProjectionRegistryV1:
        return StaticDocumentProjectionRegistryV1(
            capability.document_projection for capability in self._capabilities.values()
        )


def compose_document_raw_normalizer_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: StaticDocumentIngestionCapabilitiesV1,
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


def compose_document_projection_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: StaticDocumentIngestionCapabilitiesV1,
    consumer: DurableDocumentDeliveryConsumer,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    worker = DocumentProjectionWorkerV1(
        consumer=consumer,
        registry=capabilities.document_projections(),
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


__all__ = [
    "DocumentIngestionSourceCapabilityV1",
    "StaticDocumentIngestionCapabilitiesV1",
    "compose_document_projection_role_process",
    "compose_document_raw_normalizer_role_process",
]
