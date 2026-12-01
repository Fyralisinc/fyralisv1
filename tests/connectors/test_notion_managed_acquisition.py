from __future__ import annotations

import pytest

from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.connectors.notion.client import NotionAcquisitionError
from fyralis.connectors.notion.managed_acquisition import (
    ManagedNotionResourceClientV2,
    managed_notion_acquisition_installation_v2,
    managed_notion_selected_resources_v2,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.notion.types import NotionTrialLimitsV1
from tests.connectors.test_notion_data_source_acquisition import (
    _authority as table_authority,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _credential,
    _query_page,
)
from tests.connectors.test_notion_governed_acquisition import (
    _authority as page_authority,
)
from tests.connectors.test_notion_governed_acquisition import _fixture
from tests.connectors.test_notion_shared_credentials import EMPTY_QUERY
from tests.connectors.test_source_http import mock_source


def _config(origin: str) -> ManagedNotionInstallationConfigV2:
    return ManagedNotionInstallationConfigV2(
        tenant_id="tenant-synthetic",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=4,
        enabled=True,
        base_url=origin,
        expected_workspace_identity="notion-workspace-synthetic",
        authorized_bot_id="bot-synthetic",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
        selected_pages=page_authority().selected_pages,
        selected_data_sources=table_authority().selected_data_sources,
        http_limits=SourceHttpLimitsV1(),
        limits=NotionTrialLimitsV1(page_size=2, max_pages=10, max_depth=4),
    )


def _resources(config: ManagedNotionInstallationConfigV2):
    authority = managed_notion_authority_v2(config)
    installation = managed_notion_acquisition_installation_v2(
        authority, authority_digest="a" * 64, credential_reference="secret://synthetic/notion"
    )
    return managed_notion_selected_resources_v2(installation, authority)


def test_mixed_client_routes_both_families_and_fences_whole_parent_changes() -> None:
    with mock_source(
        [
            (200, {}, _fixture("me.json")),
            (200, {}, _fixture("page.json")),
            (200, {}, _fixture("me.json")),
            (200, {}, EMPTY_QUERY),
        ]
    ) as (origin, requests):
        config = _config(origin)
        current = [managed_notion_authority_v2(config)]
        client = ManagedNotionResourceClientV2(
            config, _credential(), current_authority=lambda: current[0]
        )
        resources = _resources(config)
        assert len(resources) == 3
        page = next(item for item in resources if item.resource_id.startswith("page/"))
        query = next(item for item in resources if item.resource_id.endswith("/query"))
        assert client.fetch(page, cursor=None).resource_kind == "notion_page_metadata"
        assert client.fetch(query, cursor=None).resource_kind == "notion_data_source_query"
        current[0] = current[0].model_copy(update={"selected_data_sources": ()})
        with pytest.raises(NotionAcquisitionError, match="authority changed"):
            client.fetch(page, cursor=None)
        assert len(requests) == 4


def test_overlapping_page_and_table_requires_corrected_reviewed_scope() -> None:
    with mock_source(
        [
            (200, {}, _fixture("me.json")),
            (200, {}, _query_page(page_id="page-root", next_cursor=None)),
            (200, {}, _fixture("me.json")),
            (200, {}, _query_page(page_id="page-root", next_cursor=None)),
        ]
    ) as (origin, requests):
        config = _config(origin)
        authority = managed_notion_authority_v2(config)
        client = ManagedNotionResourceClientV2(
            config, _credential(), current_authority=lambda: authority
        )
        query = next(item for item in _resources(config) if item.resource_id.endswith("/query"))
        with pytest.raises(NotionAcquisitionError, match="Review a successor scope"):
            client.fetch(query, cursor=None)
        corrected = config.model_copy(update={"installation_generation": 5, "selected_pages": ()})
        reviewed = managed_notion_authority_v2(corrected)
        successor = ManagedNotionResourceClientV2(
            corrected, _credential(), current_authority=lambda: reviewed
        )
        next_query = next(
            item for item in _resources(corrected) if item.resource_id.endswith("/query")
        )
        assert successor.fetch(next_query, cursor=None).complete
        assert len(requests) == 4
