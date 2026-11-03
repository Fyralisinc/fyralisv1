from __future__ import annotations

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.app.notion_ingestion import (
    NotionDataSourceIngestionService,
    NotionPageIngestionService,
)
from fyralis.app.notion_ingestion_capability import NotionV3AggregateCapability
from fyralis.app.notion_installation_authority import (
    ConnectionFactory,
    NotionAuthorityV1,
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.connectors import PostgresAcquisitionState, RawObjectReader
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import Clock
from fyralis.objects import ObjectRegistry


def notion_source_descriptor_v1(authority: NotionAuthorityV1) -> SourceDescriptor:
    """Return one stable descriptor shared by a workspace's page and data-source installations."""

    return SourceDescriptor(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        descriptor_version=1,
        source_type="notion",
        semantic_role="company knowledge document",
        authority_notes=(
            "authoritative only for complete revision-consistent selected Notion documents"
        ),
        freshness_notes=(
            "freshness follows the latest complete governed page family or closed data-source cycle"
        ),
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )


def build_persisted_notion_aggregate_capability(
    connect: ConnectionFactory,
    *,
    objects: RawObjectReader,
    clock: Clock,
) -> NotionV3AggregateCapability:
    """Construct the sole aggregate writer from shared durable PostgreSQL and raw-object ports."""

    evidence = EvidenceLedger(connect, clock=clock)
    projection = NotionDocumentProjectionService(
        evidence,
        ObjectRegistry(connect, evidence, clock=clock),
    )
    acquisition = PostgresAcquisitionState(connect)
    authority = PostgresNotionInstallationAuthorityStore(connect)
    authorization = PostgresNotionSingleOperatorAuthorizationStore(connect)

    def register_source(loaded: NotionAuthorityV1) -> None:
        evidence.register_source(notion_source_descriptor_v1(loaded))

    return NotionV3AggregateCapability(
        authority_store=authority,
        pages=NotionPageIngestionService(
            acquisition=acquisition,
            objects=objects,
            evidence=evidence,
            projection=projection,
        ),
        data_sources=NotionDataSourceIngestionService(
            acquisition=acquisition,
            objects=objects,
            evidence=evidence,
            projection=projection,
        ),
        page_authorization=authorization.load_page,
        data_source_authorization=authorization.load_data_source,
        source_registrar=register_source,
    )


__all__ = [
    "build_persisted_notion_aggregate_capability",
    "notion_source_descriptor_v1",
]
