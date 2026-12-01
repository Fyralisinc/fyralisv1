from __future__ import annotations

from psycopg.rows import dict_row

from fyralis.app.notion_documents import NotionDocumentProjectionService
from fyralis.app.notion_ingestion import (
    NotionCoverageRecorder,
    NotionDataSourceIngestionService,
    NotionPageIngestionService,
)
from fyralis.app.notion_ingestion_capability import NotionV3AggregateCapability
from fyralis.app.notion_installation_authority import (
    ConnectionFactory,
    NotionAuthority,
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.notion_rich_revision import PostgresNotionRichRevisionResolverV1
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.app.notion_visibility_observation import NotionVisibilityObserverV1
from fyralis.connectors import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    PostgresAcquisitionState,
    RawObjectReader,
)
from fyralis.connectors.notion.managed_documents import managed_notion_row_document_key_v2
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from fyralis.objects import ObjectRegistry


def notion_source_descriptor_v1(authority: NotionAuthority) -> SourceDescriptor:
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


class _NotionStructuralEvidenceReader:
    """Arrival reads only after exact current native service policy; never a serving reader."""

    def __init__(self, connect: ConnectionFactory, evidence: EvidenceLedger) -> None:
        self._connect = connect
        self._evidence = evidence

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        }

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        if str(principal.principal_id) != "notion-ingestion":
            return self._evidence.get(tenant_id, evidence_id, principal)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT item.source_instance_id,attribute.attribute_value AS page_id,"
                "data_source.attribute_value AS data_source_id,head.document_key,"
                "native.connector_installation_id,native.installation_generation "
                "FROM evidence.items item JOIN evidence.document_revision_sections section "
                "ON section.tenant_id=item.tenant_id AND section.evidence_id=item.evidence_id "
                "JOIN evidence.document_heads head ON head.tenant_id=section.tenant_id "
                "AND head.source_instance_id=section.source_instance_id AND "
                "head.document_key=section.document_key "
                "AND head.current_revision_key=section.revision_key "
                "JOIN evidence.document_revision_attributes attribute ON "
                "attribute.tenant_id=head.tenant_id "
                "AND attribute.source_instance_id=head.source_instance_id AND "
                "attribute.document_key=head.document_key "
                "AND attribute.revision_key=head.current_revision_key AND "
                "attribute.attribute_key='source_primary_reference_value' "
                "LEFT JOIN evidence.document_revision_attributes data_source ON "
                "data_source.tenant_id=head.tenant_id "
                "AND data_source.source_instance_id=head.source_instance_id "
                "AND data_source.document_key=head.document_key "
                "AND data_source.revision_key=head.current_revision_key "
                "AND data_source.attribute_key='notion_data_source_id' "
                "JOIN connector_runtime.ingestion_installations native ON "
                "native.tenant_id=item.tenant_id "
                "AND native.source_instance_id=item.source_instance_id AND "
                "native.source_type='notion' "
                "WHERE item.tenant_id=%s AND item.evidence_id=%s",
                (tenant_id, evidence_id),
            )
            rows = cursor.fetchall()
        if len(rows) != 1:
            return None
        row = rows[0]
        authority = PostgresNotionInstallationAuthorityStore(self._connect).load(
            AuthorityAssertionV1(
                tenant_id=tenant_id,
                source_instance_id=row["source_instance_id"],
                connector_installation_id=row["connector_installation_id"],
                installation_generation=row["installation_generation"],
                source_type="notion",
            )
        )
        policy = PostgresNotionSingleOperatorAuthorizationStore(self._connect)
        if row["data_source_id"] is not None:
            if not isinstance(authority, (NotionDataSourceAuthorityV1, ManagedNotionAuthorityV2)):
                return None
            expected_key = (
                managed_notion_row_document_key_v2(row["data_source_id"], row["page_id"])
                if isinstance(authority, ManagedNotionAuthorityV2)
                else f"notion:page:{row['page_id']}"
            )
            if row["document_key"] != expected_key:
                return None
            expected, _entitlement = policy.load_data_source(authority, row["data_source_id"])
        else:
            if not isinstance(authority, (NotionInstallationAuthorityV1, ManagedNotionAuthorityV2)):
                return None
            if row["document_key"] != f"notion:page:{row['page_id']}":
                return None
            _entitlement, expected = policy.load_page(authority, row["page_id"])
        if principal != expected:
            return None
        return self._evidence.get_for_grounding(tenant_id, evidence_id, principal)

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            value
            for key in evidence_ids
            if (value := self.get(tenant_id, key, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            value.evidence_id for value in self.get_many(tenant_id, evidence_ids, principal)
        )

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._evidence.through_sequence(tenant_id, maximum_sequence, principal)


def build_persisted_notion_aggregate_capability(
    connect: ConnectionFactory,
    *,
    objects: RawObjectReader,
    clock: Clock,
    record_coverage: NotionCoverageRecorder | None = None,
) -> NotionV3AggregateCapability:
    """Construct the sole aggregate writer from shared durable PostgreSQL and raw-object ports."""

    evidence = EvidenceLedger(connect, clock=clock)
    projection = NotionDocumentProjectionService(
        evidence,
        ObjectRegistry(connect, _NotionStructuralEvidenceReader(connect, evidence), clock=clock),
    )
    acquisition = PostgresAcquisitionState(connect)
    authority = PostgresNotionInstallationAuthorityStore(connect)
    authorization = PostgresNotionSingleOperatorAuthorizationStore(connect)
    visibility = NotionVisibilityObserverV1(connect, objects=objects, evidence=evidence)

    def register_source(loaded: NotionAuthority) -> None:
        evidence.register_source(notion_source_descriptor_v1(loaded))

    return NotionV3AggregateCapability(
        authority_store=authority,
        pages=NotionPageIngestionService(
            acquisition=acquisition,
            objects=objects,
            evidence=evidence,
            projection=projection,
            record_coverage=record_coverage,
        ),
        data_sources=NotionDataSourceIngestionService(
            rich_revisions=PostgresNotionRichRevisionResolverV1(connect),
            visibility_observer=visibility,
            acquisition=acquisition,
            objects=objects,
            evidence=evidence,
            projection=projection,
            record_coverage=record_coverage,
        ),
        page_authorization=authorization.load_page,
        data_source_authorization=authorization.load_data_source,
        source_registrar=register_source,
        visibility_observer=visibility,
    )


__all__ = [
    "build_persisted_notion_aggregate_capability",
    "notion_source_descriptor_v1",
]
