from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from fyralis.app.notion_documents import NotionDocumentProjectionReceiptV1
from fyralis.app.notion_ingestion import (
    NotionDataSourceIngestionService,
    NotionPageIngestionService,
)
from fyralis.app.notion_installation_authority import NotionAuthority, notion_authority_digest_v1
from fyralis.app.notion_visibility_observation import NotionVisibilityObserverV1
from fyralis.connectors import (
    AcquisitionInstallationV1,
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_data_source_view_v2,
    managed_notion_page_view_v2,
)
from fyralis.evidence import DocumentEntitlement
from fyralis.foundation import PrincipalContext
from fyralis.ingestion import AuthorityAssertionV1

PageAuthorizationLoader = Callable[
    [NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2, str],
    tuple[DocumentEntitlement, PrincipalContext],
]
DataSourceAuthorizationLoader = Callable[
    [NotionDataSourceAuthorityV1 | ManagedNotionAuthorityV2, str],
    tuple[PrincipalContext, DocumentEntitlement],
]
NotionSourceRegistrar = Callable[[NotionAuthority], None]


class NotionAuthorityStore(Protocol):
    def load(self, assertion: AuthorityAssertionV1) -> NotionAuthority: ...


@dataclass(frozen=True, slots=True)
class NotionV3AggregateCapability:
    """Admit complete Notion families without bypassing aggregate document semantics."""

    authority_store: NotionAuthorityStore
    pages: NotionPageIngestionService
    data_sources: NotionDataSourceIngestionService
    page_authorization: PageAuthorizationLoader
    data_source_authorization: DataSourceAuthorizationLoader
    source_registrar: NotionSourceRegistrar
    visibility_observer: NotionVisibilityObserverV1 | None = None

    def project_page(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        page_id: str,
    ) -> NotionDocumentProjectionReceiptV1:
        _validate_installation_assertion(installation, assertion)
        parent = self.authority_store.load(assertion)
        _validate_loaded_authority(installation, parent)
        authority = (
            managed_notion_page_view_v2(parent)
            if isinstance(parent, ManagedNotionAuthorityV2)
            else parent
        )
        if not isinstance(authority, NotionInstallationAuthorityV1):
            raise ValueError("Notion authority has no selected page family")
        _validate_loaded_authority(installation, authority)
        if not authority.enabled:
            raise ValueError("Notion page authority is inactive")
        canonical_page_id = canonical_notion_object_id(page_id)
        if canonical_page_id not in {item.page_id for item in authority.selected_pages}:
            raise ValueError("Notion page is outside current authority")
        page_parent = parent if isinstance(parent, ManagedNotionAuthorityV2) else authority
        entitlement, principal = self.page_authorization(page_parent, canonical_page_id)
        self.source_registrar(parent)
        if isinstance(parent, ManagedNotionAuthorityV2):
            return self.pages.project_managed_latest(
                installation=installation,
                authority=parent,
                page_id=canonical_page_id,
                entitlement=entitlement,
                principal=principal,
            )
        return self.pages.project_latest(
            installation=installation,
            authority=authority,
            page_id=canonical_page_id,
            entitlement=DocumentEntitlement.model_validate(
                entitlement.model_dump(mode="python"), strict=True
            ),
            principal=PrincipalContext.model_validate(
                principal.model_dump(mode="python"), strict=True
            ),
        )

    def project_data_source(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        data_source_id: str,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        _validate_installation_assertion(installation, assertion)
        parent = self.authority_store.load(assertion)
        _validate_loaded_authority(installation, parent)
        authority = (
            managed_notion_data_source_view_v2(parent)
            if isinstance(parent, ManagedNotionAuthorityV2)
            else parent
        )
        if not isinstance(authority, NotionDataSourceAuthorityV1):
            raise ValueError("Notion authority has no selected data-source family")
        _validate_loaded_authority(installation, authority)
        if not authority.enabled:
            raise ValueError("Notion data-source authority is inactive")
        canonical_data_source_id = canonical_notion_object_id(data_source_id)
        if canonical_data_source_id not in {
            item.data_source_id for item in authority.selected_data_sources
        }:
            raise ValueError("Notion data source is outside current authority")
        data_parent = parent if isinstance(parent, ManagedNotionAuthorityV2) else authority
        principal, entitlement = self.data_source_authorization(
            data_parent, canonical_data_source_id
        )
        self.source_registrar(parent)
        if isinstance(parent, ManagedNotionAuthorityV2):
            return self.data_sources.project_managed_latest(
                installation=installation,
                authority=parent,
                data_source_id=canonical_data_source_id,
                entitlements=entitlement,
                principal=principal,
            )
        return self.data_sources.project_latest(
            installation=installation,
            authority=authority,
            data_source_id=canonical_data_source_id,
            entitlements=DocumentEntitlement.model_validate(
                entitlement.model_dump(mode="python"), strict=True
            ),
            principal=PrincipalContext.model_validate(
                principal.model_dump(mode="python"), strict=True
            ),
        )

    def project_data_source_row(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        data_source_id: str,
        row_id: str,
        closing_capture_id: str,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...] | None:
        _validate_installation_assertion(installation, assertion)
        parent = self.authority_store.load(assertion)
        _validate_loaded_authority(installation, parent)
        if not isinstance(parent, ManagedNotionAuthorityV2):
            return None  # Explicit legacy contracts retain whole-family publication.
        data_source_id = canonical_notion_object_id(data_source_id)
        if data_source_id not in {item.data_source_id for item in parent.selected_data_sources}:
            raise ValueError("Notion row data source is outside current authority")
        principal, entitlement = self.data_source_authorization(parent, data_source_id)
        self.source_registrar(parent)
        return self.data_sources.project_managed_row(
            installation=installation,
            authority=parent,
            data_source_id=data_source_id,
            row_id=row_id,
            closing_capture_id=closing_capture_id,
            entitlements=entitlement,
            principal=principal,
        )


def _validate_installation_assertion(
    installation: AcquisitionInstallationV1,
    assertion: AuthorityAssertionV1,
) -> None:
    if installation.source_type != "notion" or assertion.source_type != "notion":
        raise ValueError("Notion capability requires a Notion installation identity")
    if (
        installation.tenant_id != assertion.tenant_id
        or installation.source_instance_id != assertion.source_instance_id
        or installation.connector_installation_id != assertion.connector_installation_id
        or installation.installation_generation != assertion.installation_generation
    ):
        raise ValueError("Notion installation identity does not match its authority assertion")
    if not installation.enabled:
        raise ValueError("Notion acquisition installation is inactive")


def _validate_loaded_authority(
    installation: AcquisitionInstallationV1,
    authority: NotionAuthority,
) -> None:
    if isinstance(authority, ManagedNotionAuthorityV2) and (
        notion_authority_digest_v1(authority) != installation.authority_digest
    ):
        raise ValueError("Notion managed parent digest does not match the installation")
    if (
        installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Notion loaded authority identity does not match the installation")


__all__ = ["NotionV3AggregateCapability"]
