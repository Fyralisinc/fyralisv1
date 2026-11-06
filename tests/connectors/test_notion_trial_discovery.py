import json

from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
)
from tests.connectors.test_source_http import mock_source


def test_notion_discovers_all_shared_pages_and_data_sources_with_stable_order() -> None:
    me = json.dumps(
        {
            "object": "user",
            "id": "bot-1",
            "bot": {"workspace_id": "workspace-1", "workspace_name": "Acme"},
        }
    ).encode()
    first = json.dumps(
        {
            "object": "list",
            "results": [
                {
                    "object": "page",
                    "id": "39770bc4-6e41-8044-866e-d8d161a51864",
                    "url": "https://notion.example/atlas",
                    "properties": {
                        "title": {
                            "type": "title",
                            "title": [{"plain_text": "Project Atlas"}],
                        }
                    },
                },
                {
                    "object": "data_source",
                    "id": "49770bc4-6e41-8044-866e-d8d161a51864",
                    "url": "https://notion.example/risks",
                    "title": [{"plain_text": "Risk register"}],
                },
            ],
            "has_more": True,
            "next_cursor": "next",
        }
    ).encode()
    second = json.dumps(
        {
            "object": "list",
            "results": [
                {
                    "object": "page",
                    "id": "3d270bc4-6e41-800b-95fd-f7269997eb65",
                    "url": "https://notion.example/overview",
                    "properties": {},
                }
            ],
            "has_more": False,
            "next_cursor": None,
        }
    ).encode()
    with mock_source([(200, {}, me), (200, {}, first), (200, {}, second)]) as (
        base_url,
        requests,
    ):
        result = NotionDiscoveryClientV1(
            NotionDiscoveryConfigV1(
                base_url=base_url,
                notion_version="2022-06-28",
                http_limits=SourceHttpLimitsV1(),
                max_search_pages=3,
                page_size=100,
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-notion-token")),
        ).discover()

    assert result.workspace_identity == "workspace-1"
    assert [page.page_id for page in result.pages] == [
        "39770bc4-6e41-8044-866e-d8d161a51864",
        "3d270bc4-6e41-800b-95fd-f7269997eb65",
    ]
    assert result.pages[0].display_name == "Project Atlas"
    assert result.pages[1].display_name == "Untitled Notion page"
    assert [item.data_source_id for item in result.data_sources] == [
        "49770bc4-6e41-8044-866e-d8d161a51864"
    ]
    assert result.data_sources[0].display_name == "Risk register"
    assert [request[0] for request in requests] == ["/v1/users/me", "/v1/search", "/v1/search"]
    assert "synthetic-notion-token" not in result.model_dump_json()
