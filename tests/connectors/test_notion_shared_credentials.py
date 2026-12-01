"""The two resource families must observe one rotating HTTP credential state."""

from dataclasses import replace

from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpClient, SourceRuntimeCredentialV1
from fyralis.connectors.notion.governed import (
    NotionDataSourceResourceClientV1,
    NotionResourceClientV1,
    notion_selected_data_source_resources_v1,
    notion_selected_page_resources_v1,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _config as data_source_config,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _credential,
    _me,
)
from tests.connectors.test_notion_data_source_acquisition import (
    _installation as data_source_installation,
)
from tests.connectors.test_notion_governed_acquisition import (
    _config as page_config,
)
from tests.connectors.test_notion_governed_acquisition import (
    _fixture,
)
from tests.connectors.test_notion_governed_acquisition import (
    _installation as page_installation,
)
from tests.connectors.test_source_http import mock_source

EMPTY_QUERY = b'{"object":"list","results":[],"has_more":false,"next_cursor":null}'


def test_page_and_database_clients_share_rotations_in_both_directions() -> None:
    exchanges: list[int] = []

    def refresh() -> SourceRuntimeCredentialV1:
        exchanges.append(len(exchanges) + 1)
        return SourceRuntimeCredentialV1(secret=SecretStr(f"fresh-{exchanges[-1]}"))

    responses = [
        (401, {}, b"{}"),
        (200, {}, _me()),
        (200, {}, _fixture("page.json")),
        (200, {}, _me()),
        (401, {}, b"{}"),
        (200, {}, EMPTY_QUERY),
        (200, {}, _fixture("page.json")),
    ]
    with mock_source(responses) as (origin, requests):
        pages = replace(page_config(origin), notion_version="2025-09-03")
        tables = data_source_config(origin)
        http = SourceHttpClient(
            base_url=origin,
            credential=SourceRuntimeCredentialV1(secret=_credential().secret),
            limits=pages.http_limits,
            default_headers={"Notion-Version": "2025-09-03"},
            credential_refresh=refresh,
            request_budget=7,
        )
        page_client = NotionResourceClientV1(
            pages, _credential(), current_authority=lambda: pages.authority, http_client=http
        )
        table_client = NotionDataSourceResourceClientV1(
            tables, _credential(), current_authority=lambda: tables.authority, http_client=http
        )
        page = notion_selected_page_resources_v1(
            page_installation(pages.authority), authority=pages.authority
        )[0]
        query = next(
            resource
            for resource in notion_selected_data_source_resources_v1(
                data_source_installation(tables.authority), authority=tables.authority
            )
            if resource.resource_id.endswith("/query")
        )
        assert page_client.fetch(page, cursor=None).complete
        assert table_client.fetch(query, cursor=None).complete
        assert page_client.fetch(page, cursor=None).complete

    assert exchanges == [1, 2]
    assert [token for _, token in requests] == [
        "Bearer synthetic-notion-token",
        "Bearer fresh-1",
        "Bearer fresh-1",
        "Bearer fresh-1",
        "Bearer fresh-1",
        "Bearer fresh-2",
        "Bearer fresh-2",
    ]
    assert not responses


def test_standalone_database_client_uses_the_existing_single_refresh_callback() -> None:
    exchanges: list[str] = []

    def refresh() -> SourceRuntimeCredentialV1:
        exchanges.append("refresh")
        return SourceRuntimeCredentialV1(secret=SecretStr("fresh"))

    with mock_source([(401, {}, b"{}"), (200, {}, _me()), (200, {}, EMPTY_QUERY)]) as (
        origin,
        requests,
    ):
        config = data_source_config(origin)
        client = NotionDataSourceResourceClientV1(
            config,
            _credential(),
            current_authority=lambda: config.authority,
            credential_refresh=refresh,
        )
        query = next(
            resource
            for resource in notion_selected_data_source_resources_v1(
                data_source_installation(config.authority), authority=config.authority
            )
            if resource.resource_id.endswith("/query")
        )
        assert client.fetch(query, cursor=None).complete
    assert exchanges == ["refresh"]
    assert [token for _, token in requests] == [
        "Bearer synthetic-notion-token",
        "Bearer fresh",
        "Bearer fresh",
    ]
