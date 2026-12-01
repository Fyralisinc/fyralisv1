"""One governed resource owner and rotating HTTP state for a reviewed mixed scope."""

from __future__ import annotations

import json
from collections.abc import Callable

from fyralis.connectors.http import SourceHttpClient, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import AcquisitionInstallationV1, AcquisitionResourceV1

from .client import NotionAcquisitionError
from .governed import (
    NotionDataSourceResourceClientV1,
    NotionProviderFreeAcquisitionConfigV1,
    NotionProviderFreeDataSourceConfigV1,
    NotionResourceClientV1,
    NotionResourcePageV1,
    notion_selected_data_source_resources_v1,
    notion_selected_page_resources_v1,
)
from .managed_types import (
    ManagedNotionAuthorityV2,
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
    managed_notion_data_source_view_v2,
    managed_notion_page_view_v2,
)
from .types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionRuntimeCredentialV1,
    canonical_notion_object_id,
)


def managed_notion_acquisition_installation_v2(
    authority: ManagedNotionAuthorityV2, *, authority_digest: str, credential_reference: str
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="notion",
        authority_digest=authority_digest,
        credential_reference=credential_reference,
        enabled=authority.enabled,
        max_concurrent_leases=1,
    )


def managed_notion_selected_resources_v2(
    installation: AcquisitionInstallationV1, authority: ManagedNotionAuthorityV2
) -> tuple[AcquisitionResourceV1, ...]:
    pages = managed_notion_page_view_v2(authority)
    data_sources = managed_notion_data_source_view_v2(authority)
    return (
        *(notion_selected_page_resources_v1(installation, authority=pages) if pages else ()),
        *(
            notion_selected_data_source_resources_v1(installation, authority=data_sources)
            if data_sources
            else ()
        ),
    )


class ManagedNotionResourceClientV2:
    def __init__(
        self,
        configuration: ManagedNotionInstallationConfigV2,
        credential: NotionRuntimeCredentialV1,
        *,
        current_authority: Callable[[], ManagedNotionAuthorityV2],
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._authority = managed_notion_authority_v2(configuration)
        self._current = current_authority
        self._limits = configuration.limits
        self._http_limits = configuration.http_limits
        self._http = SourceHttpClient(
            base_url=configuration.base_url,
            credential=SourceRuntimeCredentialV1(secret=credential.secret),
            limits=configuration.http_limits,
            default_headers={"Notion-Version": configuration.notion_version},
            credential_refresh=credential_refresh,
        )
        pages = managed_notion_page_view_v2(self._authority)
        tables = managed_notion_data_source_view_v2(self._authority)
        self._pages = (
            NotionResourceClientV1(
                NotionProviderFreeAcquisitionConfigV1(
                    authority=pages,
                    base_url=configuration.base_url,
                    notion_version=configuration.notion_version,
                    http_limits=configuration.http_limits,
                    expected_bot_id=configuration.authorized_bot_id,
                    page_size=configuration.limits.page_size,
                    max_pages_per_resource=configuration.limits.max_pages,
                    max_depth=configuration.limits.max_depth,
                ),
                credential,
                current_authority=self._current_page_authority,
                http_client=self._http,
            )
            if pages
            else None
        )
        self._tables = (
            NotionDataSourceResourceClientV1(
                NotionProviderFreeDataSourceConfigV1(
                    authority=tables,
                    base_url=configuration.base_url,
                    notion_version=configuration.notion_version,
                    http_limits=configuration.http_limits,
                    expected_bot_id=configuration.authorized_bot_id,
                    page_size=configuration.limits.page_size,
                    max_pages_per_resource=configuration.limits.max_pages,
                    max_depth=configuration.limits.max_depth,
                ),
                credential,
                current_authority=self._current_data_source_authority,
                http_client=self._http,
            )
            if tables
            else None
        )

    def _current_page_authority(self) -> NotionInstallationAuthorityV1:
        self.assert_current_authority()
        authority = managed_notion_page_view_v2(self._authority)
        if authority is None:
            raise NotionAcquisitionError("Notion page family is not selected")
        return authority

    def _current_data_source_authority(self) -> NotionDataSourceAuthorityV1:
        self.assert_current_authority()
        authority = managed_notion_data_source_view_v2(self._authority)
        if authority is None:
            raise NotionAcquisitionError("Notion data-source family is not selected")
        return authority

    @property
    def max_pages(self) -> int:
        return self._limits.max_pages

    @property
    def max_depth(self) -> int:
        return self._limits.max_depth

    @property
    def max_response_bytes(self) -> int:
        return self._http_limits.max_response_bytes

    def assert_current_authority(self) -> None:
        if not self._authority.enabled or self._current() != self._authority:
            raise NotionAcquisitionError("Notion managed resource authority changed")

    def fetch(self, resource: AcquisitionResourceV1, *, cursor: str | None) -> NotionResourcePageV1:
        self.assert_current_authority()
        if resource.resource_id.startswith("page/") and self._pages is not None:
            page = self._pages.fetch(resource, cursor=cursor)
        elif resource.resource_id.startswith("data_source/") and self._tables is not None:
            page = self._tables.fetch(resource, cursor=cursor)
            if page.resource_kind == "notion_data_source_query":
                selected_pages = {item.page_id for item in self._authority.selected_pages}
                if any(
                    canonical_notion_object_id(row["id"]) in selected_pages
                    for row in json.loads(page.raw_response)["results"]
                ):
                    raise NotionAcquisitionError(
                        "A selected page belongs to a selected data source. "
                        "Review a successor scope selecting the table or its individual page."
                    )
        else:
            raise NotionAcquisitionError(
                "Notion resource is outside the reviewed resource families"
            )
        self.assert_current_authority()
        return page
