from __future__ import annotations

from fyralis.app.notion_aggregate_composition import notion_source_descriptor_v1
from fyralis.connectors import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
)
from fyralis.evidence import RevisionCapability
from fyralis.foundation import AccessLabel


def test_page_and_data_source_installations_share_one_stable_workspace_source_descriptor() -> None:
    access = AccessLabel(
        tenant_id="tenant-notion-composition",
        required_compartments=frozenset({"notion.page:page-root"}),
    )
    pages = NotionInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-notion-composition",
        source_instance_id="notion:workspace-1",
        connector_installation_id="notion-pages",
        installation_generation=1,
        workspace_id="workspace-1",
        selected_pages=(
            NotionTrustedPageV1(
                page_id="page-root",
                display_name="Root",
                access=access,
            ),
        ),
    )
    data_sources = NotionDataSourceAuthorityV1(
        enabled=True,
        tenant_id="tenant-notion-composition",
        source_instance_id="notion:workspace-1",
        connector_installation_id="notion-data-sources",
        installation_generation=4,
        workspace_id="workspace-1",
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id="data-source-root",
                display_name="Tracker",
                access=AccessLabel(
                    tenant_id="tenant-notion-composition",
                    required_compartments=frozenset({"notion.data_source:data-source-root"}),
                ),
            ),
        ),
    )

    page_descriptor = notion_source_descriptor_v1(pages)
    data_source_descriptor = notion_source_descriptor_v1(data_sources)

    assert page_descriptor == data_source_descriptor
    assert page_descriptor.descriptor_version == 1
    assert page_descriptor.source_type == "notion"
    assert page_descriptor.semantic_role == "company knowledge document"
    assert page_descriptor.revision_capability is RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
