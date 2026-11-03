from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

from fyralis.app.notion_documents import NotionDocumentProjectionReceiptV1
from fyralis.app.notion_ingestion import (
    NotionDataSourceIngestionService,
    NotionPageIngestionService,
)
from fyralis.connectors import (
    AcquisitionInstallationV1,
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from fyralis.evidence import DocumentEntitlement
from fyralis.foundation import PrincipalContext
from fyralis.ingestion import AuthorityAssertionV1

PageAuthorizationLoader = Callable[
    [NotionInstallationAuthorityV1, str],
    tuple[DocumentEntitlement, PrincipalContext],
]
DataSourceAuthorizationLoader = Callable[
    [NotionDataSourceAuthorityV1, str],
    tuple[PrincipalContext, Mapping[str, DocumentEntitlement]],
]


class NotionAuthorityStore(Protocol):
    def load_pages(self, assertion: AuthorityAssertionV1) -> NotionInstallationAuthorityV1: ...

    def load_data_sources(self, assertion: AuthorityAssertionV1) -> NotionDataSourceAuthorityV1: ...


@dataclass(frozen=True, slots=True)
class NotionV3AggregateCapability:
    """Admit complete Notion families without bypassing aggregate document semantics."""

    authority_store: NotionAuthorityStore
    pages: NotionPageIngestionService
    data_sources: NotionDataSourceIngestionService
    page_authorization: PageAuthorizationLoader
    data_source_authorization: DataSourceAuthorizationLoader

    def project_page(
        self,
        *,
        installation: AcquisitionInstallationV1,
        assertion: AuthorityAssertionV1,
        page_id: str,
    ) -> NotionDocumentProjectionReceiptV1:
        _validate_installation_assertion(installation, assertion)
        authority = self.authority_store.load_pages(assertion)
        _validate_loaded_authority(installation, authority)
        if not authority.enabled:
            raise ValueError("Notion page authority is inactive")
        canonical_page_id = canonical_notion_object_id(page_id)
        if canonical_page_id not in {item.page_id for item in authority.selected_pages}:
            raise ValueError("Notion page is outside current authority")
        entitlement, principal = self.page_authorization(authority, canonical_page_id)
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
        authority = self.authority_store.load_data_sources(assertion)
        _validate_loaded_authority(installation, authority)
        if not authority.enabled:
            raise ValueError("Notion data-source authority is inactive")
        canonical_data_source_id = canonical_notion_object_id(data_source_id)
        if canonical_data_source_id not in {
            item.data_source_id for item in authority.selected_data_sources
        }:
            raise ValueError("Notion data source is outside current authority")
        principal, supplied_entitlements = self.data_source_authorization(
            authority, canonical_data_source_id
        )
        entitlements = {
            canonical_notion_object_id(row_id): DocumentEntitlement.model_validate(
                entitlement.model_dump(mode="python"), strict=True
            )
            for row_id, entitlement in supplied_entitlements.items()
        }
        if len(entitlements) != len(supplied_entitlements):
            raise ValueError("Notion row entitlements contain duplicate canonical IDs")
        return self.data_sources.project_latest(
            installation=installation,
            authority=authority,
            data_source_id=canonical_data_source_id,
            entitlements=entitlements,
            principal=PrincipalContext.model_validate(
                principal.model_dump(mode="python"), strict=True
            ),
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
    authority: NotionInstallationAuthorityV1 | NotionDataSourceAuthorityV1,
) -> None:
    if (
        installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Notion loaded authority identity does not match the installation")


__all__ = ["NotionV3AggregateCapability"]
