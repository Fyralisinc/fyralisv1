from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from typing import cast

from fyralis.app.notion_documents import (
    NotionDocumentProjectionReceiptV1,
    NotionDocumentProjectionService,
)
from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.app.notion_rich_revision import PostgresNotionRichRevisionResolverV1
from fyralis.app.notion_visibility_observation import (
    NotionVisibilityObserverV1,
    record_notion_unavailable_v1,
)
from fyralis.connectors import (
    AcquisitionInstallationV1,
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    PostgresAcquisitionState,
    RawCustodyReceiptV3,
    RawObjectReader,
    adapt_notion_data_source_row_capture_v1,
    adapt_notion_document_capture_v1,
    canonical_notion_object_id,
    load_notion_v3_capture_receipts,
    prepare_notion_data_source_capture_from_v3,
    prepare_notion_document_capture_from_v3_receipts,
)
from fyralis.connectors.notion.coverage import (
    NotionCoverageIssueV1,
    NotionCoverageLimited,
    NotionUnsupportedCoverage,
)
from fyralis.connectors.notion.managed_documents import (
    ManagedNotionDocumentAdaptationV2,
    ManagedNotionDocumentAdaptationV3,
    managed_notion_row_adaptation_v2,
    managed_notion_row_document_key_v2,
)
from fyralis.connectors.notion.managed_replay import (
    ManagedNotionPreparedDataSourceWindowV2,
    ManagedNotionPreparedRowObservationV1,
    prepare_managed_notion_data_source_capture_from_v3_v2,
    prepare_managed_notion_row_observation_from_v3_v1,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_data_source_view_v2,
    managed_notion_page_view_v2,
)
from fyralis.connectors.notion.replay import (
    NotionPreparedDataSourceWindowV1,
    NotionUnsupportedDocumentCapture,
)
from fyralis.connectors.notion_documents import NotionDocumentAdaptationV1, _document_blocks
from fyralis.evidence import DocumentEntitlement, DocumentEvidenceWriter
from fyralis.foundation import PrincipalContext

NotionCoverageRecorder = Callable[
    [AcquisitionInstallationV1, str, RawCustodyReceiptV3, tuple[NotionCoverageIssueV1, ...]], None
]


@dataclass(frozen=True, slots=True)
class NotionPageIngestionService:
    """Compose durable V3 page custody through the existing aggregate document authority."""

    acquisition: PostgresAcquisitionState
    objects: RawObjectReader
    evidence: DocumentEvidenceWriter
    projection: NotionDocumentProjectionService
    record_coverage: NotionCoverageRecorder | None = None

    def project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionInstallationAuthorityV1,
        page_id: str,
        entitlement: DocumentEntitlement,
        principal: PrincipalContext,
    ) -> NotionDocumentProjectionReceiptV1:
        return self._project_latest(
            installation=installation,
            authority=authority,
            page_id=page_id,
            entitlement=entitlement,
            principal=principal,
            managed_authority=None,
        )

    def project_managed_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: ManagedNotionAuthorityV2,
        page_id: str,
        entitlement: DocumentEntitlement,
        principal: PrincipalContext,
    ) -> NotionDocumentProjectionReceiptV1:
        if notion_authority_digest_v1(authority) != installation.authority_digest:
            raise ValueError("Notion managed parent digest does not match the installation")
        view = managed_notion_page_view_v2(authority)
        if view is None:
            raise ValueError("Notion managed authority has no page selection")
        return self._project_latest(
            installation=installation,
            authority=view,
            page_id=page_id,
            entitlement=entitlement,
            principal=principal,
            managed_authority=authority,
        )

    def _project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionInstallationAuthorityV1,
        page_id: str,
        entitlement: DocumentEntitlement,
        principal: PrincipalContext,
        managed_authority: ManagedNotionAuthorityV2 | None,
    ) -> NotionDocumentProjectionReceiptV1:
        if installation.source_type != "notion":
            raise ValueError("Notion page ingestion requires a Notion installation")
        if type(authority) is not NotionInstallationAuthorityV1:
            raise TypeError("Notion page ingestion requires exact trusted authority")
        trusted = NotionInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        canonical_page_id = canonical_notion_object_id(page_id)
        if not trusted.enabled or canonical_page_id not in {
            item.page_id for item in trusted.selected_pages
        }:
            raise ValueError("Notion page is outside current enabled authority")
        if (
            installation.tenant_id != trusted.tenant_id
            or installation.source_instance_id != trusted.source_instance_id
            or installation.connector_installation_id != trusted.connector_installation_id
            or installation.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Notion page installation does not match trusted authority")
        attempts = self.acquisition.completed_attempts_between_latest_fences(
            installation,
            resource_id_prefix=f"page/{canonical_page_id}/",
            fence_resource_id=f"page/{canonical_page_id}/metadata",
        )
        receipts: list[RawCustodyReceiptV3] = []
        for attempt in attempts:
            if not isinstance(attempt.receipt, RawCustodyReceiptV3):
                raise ValueError("Notion page ingestion requires complete V3 custody receipts")
            receipts.append(attempt.receipt)
        try:
            prepared = prepare_notion_document_capture_from_v3_receipts(
                tuple(receipts),
                objects=self.objects,
                authority=trusted,
                page_id=canonical_page_id,
            )
        except NotionUnsupportedDocumentCapture as error:
            if str(principal.principal_id) != "notion-ingestion":
                raise
            # Verify supported body semantics too; coverage cannot mask malformed content.
            with suppress(NotionUnsupportedCoverage):
                _document_blocks(
                    canonical_page_id,
                    error.block_pages,
                    locator="notion://coverage",
                    attachment_inventory=None,
                    attachment_pages=(),
                )
            observed_grant = _managed_capture_entitlement(entitlement, principal, receipts[-1])
            record_notion_unavailable_v1(
                self.evidence,
                installation,
                document_key=f"notion:page:{canonical_page_id}",
                grant=observed_grant,
                capture_id=receipts[-1].capture_id,
                captured_at=receipts[-1].captured_at,
                coverage_unavailable=True,
            )
            issues = (NotionCoverageIssueV1.from_error(f"page/{canonical_page_id}", error),)
            if self.record_coverage is not None:
                self.record_coverage(
                    installation, f"page/{canonical_page_id}", receipts[-1], issues
                )
            raise NotionCoverageLimited(issues) from error
        if managed_authority is not None:
            _opening, _blocks, closing_metadata = prepared.document_pages()
            parent = json.loads(closing_metadata.raw_response).get("parent")
            if (
                isinstance(parent, dict)
                and parent.get("type") == "data_source_id"
                and (
                    parent.get("data_source_id")
                    in {item.data_source_id for item in managed_authority.selected_data_sources}
                )
            ):
                raise ValueError(
                    "Select a row through its data source or as a standalone page, not both"
                )
        entitlement = _managed_capture_entitlement(entitlement, principal, receipts[-1])
        document_key = f"notion:page:{canonical_page_id}"
        lineage = self.evidence.current_document_lineage(
            trusted.tenant_id,
            trusted.source_instance_id,
            document_key,
        )
        predecessor_revision_key = (
            None
            if lineage is None
            else lineage.predecessor_revision_key
            if lineage.current_revision_key == prepared.inventory.revision_key
            else lineage.current_revision_key
        )
        opening, blocks, closing = prepared.document_pages()
        try:
            adaptation = adapt_notion_document_capture_v1(
                prepared.inventory,
                opening,
                blocks,
                closing,
                authority=trusted,
                entitlement=entitlement,
                predecessor_revision_key=predecessor_revision_key,
                attachment_inventory=prepared.attachment_inventory,
                attachment_pages=prepared.attachment_pages(),
            )
        except NotionUnsupportedCoverage as error:
            if str(principal.principal_id) != "notion-ingestion":
                raise
            record_notion_unavailable_v1(
                self.evidence,
                installation,
                document_key=document_key,
                grant=entitlement,
                capture_id=receipts[-1].capture_id,
                captured_at=receipts[-1].captured_at,
                coverage_unavailable=True,
            )
            issues = (NotionCoverageIssueV1.from_error(f"page/{canonical_page_id}", error),)
            if self.record_coverage is not None:
                self.record_coverage(
                    installation, f"page/{canonical_page_id}", receipts[-1], issues
                )
            raise NotionCoverageLimited(issues) from error
        result = self.projection.project(
            adaptation,
            principal=principal,
            command_id=_projection_command_id(adaptation.model_dump(mode="json")),
        )
        if self.record_coverage is not None:
            self.record_coverage(installation, f"page/{canonical_page_id}", receipts[-1], ())
        return result


@dataclass(frozen=True, slots=True)
class NotionDataSourceIngestionService:
    """Compose one closed V3 data-source cycle through the aggregate document authority."""

    acquisition: PostgresAcquisitionState
    objects: RawObjectReader
    evidence: DocumentEvidenceWriter
    projection: NotionDocumentProjectionService

    visibility_observer: NotionVisibilityObserverV1 | None = None
    record_coverage: NotionCoverageRecorder | None = None
    rich_revisions: PostgresNotionRichRevisionResolverV1 | None = None

    def project_managed_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: ManagedNotionAuthorityV2,
        data_source_id: str,
        entitlements: DocumentEntitlement | Mapping[str, DocumentEntitlement],
        principal: PrincipalContext,
        _row_observation: tuple[str, str] | None = None,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        if notion_authority_digest_v1(authority) != installation.authority_digest:
            raise ValueError("Notion managed parent digest does not match the installation")
        view = managed_notion_data_source_view_v2(authority)
        if view is None:
            raise ValueError("Notion managed authority has no selected data sources")
        return self._project_latest(
            installation=installation,
            authority=view,
            data_source_id=data_source_id,
            entitlements=entitlements,
            principal=principal,
            managed_authority=authority,
            row_observation=_row_observation,
        )

    def project_managed_row(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: ManagedNotionAuthorityV2,
        data_source_id: str,
        row_id: str,
        closing_capture_id: str,
        entitlements: DocumentEntitlement,
        principal: PrincipalContext,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        return self.project_managed_latest(
            installation=installation,
            authority=authority,
            data_source_id=data_source_id,
            entitlements=entitlements,
            principal=principal,
            _row_observation=(canonical_notion_object_id(row_id), closing_capture_id),
        )

    def project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionDataSourceAuthorityV1,
        data_source_id: str,
        entitlements: DocumentEntitlement | Mapping[str, DocumentEntitlement],
        principal: PrincipalContext,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        return self._project_latest(
            installation=installation,
            authority=authority,
            data_source_id=data_source_id,
            entitlements=entitlements,
            principal=principal,
            managed_authority=None,
        )

    def _project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionDataSourceAuthorityV1,
        data_source_id: str,
        entitlements: Mapping[str, DocumentEntitlement] | DocumentEntitlement,
        principal: PrincipalContext,
        managed_authority: ManagedNotionAuthorityV2 | None,
        row_observation: tuple[str, str] | None = None,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        if installation.source_type != "notion":
            raise ValueError("Notion data-source ingestion requires a Notion installation")
        if type(authority) is not NotionDataSourceAuthorityV1:
            raise TypeError("Notion data-source ingestion requires exact trusted authority")
        trusted = NotionDataSourceAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        canonical_data_source_id = canonical_notion_object_id(data_source_id)
        if not trusted.enabled or canonical_data_source_id not in {
            item.data_source_id for item in trusted.selected_data_sources
        }:
            raise ValueError("Notion data source is outside current enabled authority")
        if (
            installation.tenant_id != trusted.tenant_id
            or installation.source_instance_id != trusted.source_instance_id
            or installation.connector_installation_id != trusted.connector_installation_id
            or installation.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Notion data-source installation does not match trusted authority")
        if row_observation is not None:
            if managed_authority is None:
                raise ValueError("Notion row observations require current managed authority")
            row_id, closing_capture_id = row_observation
            prefix = f"data_source/{canonical_data_source_id}/page/{row_id}/"
            attempts = self.acquisition.completed_current_member_attempts(
                installation,
                cycle_resource_id=f"data_source/{canonical_data_source_id}/query",
                schema_resource_id=f"data_source/{canonical_data_source_id}/schema",
                member_resource_prefix=prefix,
                closing_resource_id=prefix + "metadata",
                closing_capture_id=closing_capture_id,
            )
        else:
            attempts = self.acquisition.completed_attempts_before_latest_cycle_start(
                installation,
                resource_id_prefix=f"data_source/{canonical_data_source_id}/",
                cycle_resource_id=f"data_source/{canonical_data_source_id}/query",
            )
        receipts: list[RawCustodyReceiptV3] = []
        for attempt in attempts:
            if not isinstance(attempt.receipt, RawCustodyReceiptV3):
                raise ValueError(
                    "Notion data-source ingestion requires complete V3 custody receipts"
                )
            receipts.append(attempt.receipt)
        captures = load_notion_v3_capture_receipts(tuple(receipts), objects=self.objects)
        prepared: (
            ManagedNotionPreparedDataSourceWindowV2
            | ManagedNotionPreparedRowObservationV1
            | NotionPreparedDataSourceWindowV1
        )
        coverage: list[NotionCoverageIssueV1] = []
        observations: list[tuple[str, RawCustodyReceiptV3, tuple[NotionCoverageIssueV1, ...]]] = []
        if managed_authority is not None:
            if self.visibility_observer is None or type(entitlements) is not DocumentEntitlement:
                raise ValueError(
                    "Notion managed row coverage requires its native visibility owner and grant"
                )
            managed_prepared: (
                ManagedNotionPreparedDataSourceWindowV2 | ManagedNotionPreparedRowObservationV1
            )
            if row_observation is not None:
                managed_prepared = prepare_managed_notion_row_observation_from_v3_v1(
                    captures,
                    authority=managed_authority,
                    data_source_id=canonical_data_source_id,
                    row_id=row_observation[0],
                )
            else:
                managed_prepared = prepare_managed_notion_data_source_capture_from_v3_v2(
                    captures,
                    authority=managed_authority,
                    data_source_id=canonical_data_source_id,
                )
            prepared = managed_prepared
            coverage.extend(
                NotionCoverageIssueV1.from_error(f"data_source/{canonical_data_source_id}", error)
                for error in managed_prepared.schema_coverage
            )
            if set(prepared.inventory.row_page_ids).intersection(
                page.page_id for page in managed_authority.selected_pages
            ):
                raise ValueError(
                    "Select rows through their data source or as standalone pages, not both"
                )
            for point in managed_prepared.unavailable_points:
                record_notion_unavailable_v1(
                    self.evidence,
                    installation,
                    document_key=managed_notion_row_document_key_v2(
                        canonical_data_source_id, point.row_id
                    ),
                    grant=entitlements,
                    capture_id=point.capture_id,
                    captured_at=point.captured_at,
                )
            query_order = prepared.inventory.query_page_digests[-1][1]
            query_receipts = tuple(
                receipt
                for receipt in receipts
                if receipt.broker_receipt.offset == query_order
                and receipt.broker_receipt.partition == prepared.inventory.delivery_partition
            )
            if len(query_receipts) != 1:
                raise ValueError("Notion complete query lacks its exact verified closing receipt")
            returned_keys = {
                managed_notion_row_document_key_v2(canonical_data_source_id, row_id)
                for row_id in prepared.inventory.row_page_ids
            }
            if row_observation is None:
                for key in self.visibility_observer.known_data_source_keys(
                    installation, canonical_data_source_id, managed_authority, entitlements
                ):
                    if key not in returned_keys:
                        record_notion_unavailable_v1(
                            self.evidence,
                            installation,
                            document_key=key,
                            grant=entitlements,
                            capture_id=query_receipts[0].capture_id,
                            captured_at=query_receipts[0].captured_at,
                        )
            for unsupported_point in managed_prepared.unsupported_points:
                point_receipts = [
                    receipt
                    for receipt in receipts
                    if receipt.capture_id == unsupported_point.capture_id
                ]
                if len(point_receipts) != 1:
                    raise ValueError("Notion unsupported row lacks its exact closing receipt")
                _managed_capture_entitlement(entitlements, principal, point_receipts[0])
                # Property coverage does not mask malformed supported body content.
                with suppress(NotionUnsupportedCoverage):
                    _document_blocks(
                        unsupported_point.row_id,
                        unsupported_point.block_pages,
                        locator="notion://coverage",
                        attachment_inventory=None,
                        attachment_pages=(),
                        data_source_id=canonical_data_source_id,
                    )
                record_notion_unavailable_v1(
                    self.evidence,
                    installation,
                    document_key=managed_notion_row_document_key_v2(
                        canonical_data_source_id, unsupported_point.row_id
                    ),
                    grant=entitlements,
                    capture_id=unsupported_point.capture_id,
                    captured_at=unsupported_point.captured_at,
                    coverage_unavailable=True,
                )
                coverage.append(
                    NotionCoverageIssueV1.from_error(
                        f"data_source/{canonical_data_source_id}/page/{unsupported_point.row_id}",
                        unsupported_point.error,
                    )
                )
                observations.append((coverage[-1].resource_id, point_receipts[0], (coverage[-1],)))
            expected_rows = set(managed_prepared.available_row_ids)
        else:
            prepared = prepare_notion_data_source_capture_from_v3(
                captures,
                authority=trusted,
                data_source_id=canonical_data_source_id,
            )
            expected_rows = set(prepared.inventory.row_page_ids)
        if type(entitlements) is DocumentEntitlement:
            inherited = DocumentEntitlement.model_validate(
                entitlements.model_dump(mode="python"), strict=True
            )
            supplied_entitlements = {row_id: inherited for row_id in expected_rows}
        else:
            supplied_entitlements = {}
            for row_id, entitlement in cast(
                Mapping[str, DocumentEntitlement], entitlements
            ).items():
                canonical_row_id = canonical_notion_object_id(row_id)
                if canonical_row_id in supplied_entitlements:
                    raise ValueError("Notion row entitlements contain a duplicate canonical row")
                if type(entitlement) is not DocumentEntitlement:
                    raise TypeError("Notion row entitlement must be exact")
                supplied_entitlements[canonical_row_id] = DocumentEntitlement.model_validate(
                    entitlement.model_dump(mode="python"), strict=True
                )
            if set(supplied_entitlements) != expected_rows:
                raise ValueError("Notion entitlements must cover exactly every returned row")

        projected: list[NotionDocumentProjectionReceiptV1] = []
        for row_id in sorted(expected_rows):
            row = prepared.row_capture(row_id)
            if row.property_capture is None:
                raise ValueError("Notion row lacks complete required property custody")
            document_key = (
                managed_notion_row_document_key_v2(canonical_data_source_id, row_id)
                if managed_authority is not None
                else f"notion:page:{row_id}"
            )
            if managed_authority is not None:
                assert self.visibility_observer is not None
                relevant_receipts = tuple(
                    receipt
                    for receipt in receipts
                    if receipt.resource_id == f"data_source/{canonical_data_source_id}/query"
                    or receipt.resource_id.startswith(
                        f"data_source/{canonical_data_source_id}/page/{row_id}/"
                    )
                )
                if not self.visibility_observer.permits_fresh_row_family(
                    installation, document_key, relevant_receipts
                ):
                    continue
            lineage = self.evidence.current_document_lineage(
                trusted.tenant_id,
                trusted.source_instance_id,
                document_key,
            )
            predecessor_revision_key = (
                None
                if lineage is None
                else lineage.predecessor_revision_key
                if lineage.current_revision_key == row.inventory.revision_key
                else lineage.current_revision_key
            )
            closing_receipts = [
                receipt
                for receipt in receipts
                if receipt.broker_receipt.partition == row.closing_metadata.delivery_partition
                and receipt.broker_receipt.offset == row.closing_metadata.delivery_order
            ]
            if len(closing_receipts) != 1:
                raise ValueError("Notion row closing metadata lacks its exact verified V3 receipt")
            current_entitlement = _managed_capture_entitlement(
                supplied_entitlements[row_id], principal, closing_receipts[0]
            )
            try:
                adaptation = adapt_notion_data_source_row_capture_v1(
                    row.inventory,
                    prepared.inventory,
                    prepared.query,
                    row.block_pages,
                    row.closing_metadata,
                    authority=trusted,
                    entitlement=current_entitlement,
                    property_capture=row.property_capture,
                    attachment_inventory=row.attachment_inventory,
                    attachment_pages=row.attachment_pages,
                    predecessor_revision_key=predecessor_revision_key,
                )
            except NotionUnsupportedCoverage as error:
                if managed_authority is None:
                    raise
                record_notion_unavailable_v1(
                    self.evidence,
                    installation,
                    document_key=document_key,
                    grant=supplied_entitlements[row_id],
                    capture_id=closing_receipts[0].capture_id,
                    captured_at=closing_receipts[0].captured_at,
                    coverage_unavailable=True,
                )
                coverage.append(
                    NotionCoverageIssueV1.from_error(
                        f"data_source/{canonical_data_source_id}/page/{row_id}", error
                    )
                )
                observations.append(
                    (coverage[-1].resource_id, closing_receipts[0], (coverage[-1],))
                )
                continue
            projected_adaptation: (
                NotionDocumentAdaptationV1
                | ManagedNotionDocumentAdaptationV2
                | ManagedNotionDocumentAdaptationV3
            ) = (
                managed_notion_row_adaptation_v2(
                    adaptation,
                    authority=managed_authority,
                    data_source_id=canonical_data_source_id,
                )
                if managed_authority is not None
                else adaptation
            )
            if managed_authority is not None and (
                any(
                    key in dict(adaptation.occurrence.attributes)
                    for key in (
                        "notion_formula_evaluation",
                        "notion_rollup_evaluation",
                        "notion_files_column_representation",
                    )
                )
                or (
                    lineage is not None
                    and lineage.current_revision_key.startswith("notion-rich-v3:")
                )
            ):
                if self.rich_revisions is None:
                    raise ValueError(
                        "Notion computed projection requires its native revision verifier"
                    )
                assert isinstance(projected_adaptation, ManagedNotionDocumentAdaptationV2)
                projected_adaptation = self.rich_revisions.resolve(
                    projected_adaptation,
                    installation=installation,
                    authority=managed_authority,
                    closing_receipt=closing_receipts[0],
                )
            projected.append(
                self.projection.project(
                    projected_adaptation,
                    principal=principal,
                    command_id=_projection_command_id(projected_adaptation.model_dump(mode="json")),
                )
            )
            if managed_authority is not None:
                observations.append(
                    (
                        f"data_source/{canonical_data_source_id}/page/{row_id}",
                        closing_receipts[0],
                        (),
                    )
                )
        if managed_authority is not None and self.record_coverage is not None:
            for resource_id, receipt, issues in observations:
                self.record_coverage(installation, resource_id, receipt, issues)
            if row_observation is None:
                schema_issues = tuple(
                    issue
                    for issue in coverage
                    if issue.resource_id == f"data_source/{canonical_data_source_id}"
                )
                self.record_coverage(
                    installation,
                    f"data_source/{canonical_data_source_id}",
                    query_receipts[0],
                    schema_issues,
                )
        if coverage:
            raise NotionCoverageLimited(tuple(coverage), projection_count=len(projected))
        return tuple(projected)


def _managed_capture_entitlement(
    entitlement: DocumentEntitlement,
    principal: PrincipalContext,
    closing_receipt: RawCustodyReceiptV3,
) -> DocumentEntitlement:
    """Observe an unchanged native service grant at its verified complete provider capture.

    This is not a new grant. Allowed principals, reviewed labels and the current native policy
    witness remain unchanged. Legacy explicit operator observations retain their stale guard.
    """
    if str(principal.principal_id) != "notion-ingestion" or not (
        entitlement.source_acl_version or ""
    ).startswith("notion-ingestion-service-v1:"):
        return entitlement
    if closing_receipt.captured_at < entitlement.observed_at:
        raise ValueError("Notion managed capture predates its current service authorization")
    return entitlement.model_copy(update={"observed_at": closing_receipt.captured_at})


def _projection_command_id(adaptation: object) -> str:
    payload = json.dumps(
        adaptation,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"notion-v3-page:{hashlib.sha256(payload).hexdigest()}"


__all__ = ["NotionDataSourceIngestionService", "NotionPageIngestionService"]
