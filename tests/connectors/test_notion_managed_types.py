"""Versioned managed parent stays distinct from legacy family views."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_data_source_view_v2,
    managed_notion_page_view_v2,
    managed_notion_scope_ids_v2,
)
from tests.connectors.test_notion_data_source_acquisition import _authority as data_authority
from tests.connectors.test_notion_governed_acquisition import _authority as page_authority


def parent():
    pages = page_authority()
    return ManagedNotionAuthorityV2(
        maximum_rows_per_data_source=20,
        **{
            key: getattr(pages, key)
            for key in (
                "enabled",
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
                "workspace_id",
            )
        },
        selected_pages=pages.selected_pages,
        selected_data_sources=data_authority().selected_data_sources,
    )


def test_managed_parent_digest_contains_both_families_and_prefixed_scope():
    value = parent()
    pages = managed_notion_page_view_v2(value)
    tables = managed_notion_data_source_view_v2(value)
    assert pages.selected_pages == value.selected_pages
    assert tables.selected_data_sources == value.selected_data_sources
    assert (
        len(
            {
                notion_authority_digest_v1(value),
                notion_authority_digest_v1(pages),
                notion_authority_digest_v1(tables),
            }
        )
        == 3
    )
    assert managed_notion_scope_ids_v2(value) == ("data_source:data-source-atlas", "page:page-root")
    assert notion_authority_digest_v1(value) != notion_authority_digest_v1(
        value.model_copy(update={"selected_data_sources": ()})
    )


def test_empty_duplicate_and_foreign_resource_selections_are_rejected():
    value = parent().model_dump(mode="python")
    with pytest.raises(ValidationError, match="bounded nonempty"):
        ManagedNotionAuthorityV2.model_validate(
            dict(value, selected_pages=(), selected_data_sources=())
        )
    with pytest.raises(ValidationError, match="unique"):
        ManagedNotionAuthorityV2.model_validate(
            dict(value, selected_pages=parent().selected_pages * 2)
        )
    with pytest.raises(ValidationError, match="installation tenant"):
        ManagedNotionAuthorityV2.model_validate(dict(value, tenant_id="foreign"))
