from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.notion.mcp_capabilities import notion_capability_preview_v1
from fyralis.connectors.notion.mcp_results import (
    notion_content_references_v1,
    notion_identity_v1,
    notion_paginated_results_v1,
    notion_result_object_v1,
)
from fyralis.connectors.notion.mcp_types import (
    NotionMcpAuthProfile,
    NotionMcpCategory,
    NotionMcpCoverageDisposition,
    NotionMcpCoverageV1,
    NotionMcpCycleManifestV1,
    NotionMcpInstallationAuthorityV1,
    NotionMcpResourceKind,
)

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)


def _generic_authority(**changes: object) -> McpInstallationAuthorityV1:
    values: dict[str, object] = {
        "enabled": True,
        "tenant_id": "tenant-alpen",
        "source_instance_id": "notion:alpen",
        "connector_installation_id": "notion-alpen",
        "installation_generation": 1,
        "source_type": "notion",
        "server_url": "https://mcp.notion.com/mcp",
        "credential_reference": "secret://vault/notion-alpen",
        "allowed_tool_names": ("notion-fetch", "notion-get-self"),
    }
    values.update(changes)
    return McpInstallationAuthorityV1(**values)


def _authority(**changes: object) -> NotionMcpInstallationAuthorityV1:
    generic = changes.pop("mcp", _generic_authority())
    values: dict[str, object] = {
        "enabled": True,
        "tenant_id": "tenant-alpen",
        "source_instance_id": "notion:alpen",
        "connector_installation_id": "notion-alpen",
        "installation_generation": 1,
        "auth_profile": NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY,
        "expected_workspace_id": "workspace-alpen",
        "expected_workspace_name": "Alpen",
        "expected_principal_id": "user-fyralis",
        "expected_principal_email": "FYRALIS-NOTION@ALPEN.COM",
        "mcp": generic,
    }
    values.update(changes)
    return NotionMcpInstallationAuthorityV1(**values)


def _exchange(
    tool: str,
    structured: object | None = None,
    *,
    text: str | None = None,
) -> McpCapturedExchangeV1:
    result: dict[str, object] = {"isError": False}
    if structured is not None:
        result["structuredContent"] = structured
    if text is not None:
        result["content"] = [{"type": "text", "text": text}]
    return McpCapturedExchangeV1(
        tenant_id="tenant-alpen",
        source_instance_id="notion:alpen",
        connector_installation_id="notion-alpen",
        installation_generation=1,
        source_type="notion",
        server_url="https://mcp.notion.com/mcp",
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tool_catalog_digest="a" * 64,
        tool_profile_digest="b" * 64,
        tool_definition=McpToolDefinitionV1(name=tool, input_schema={"type": "object"}),
        resource_kind="notion_control",
        resource_id=tool,
        arguments={},
        result=result,
        observed_at=NOW,
    )


def test_oauth_authority_binds_company_principal_and_generic_mcp() -> None:
    authority = _authority()

    assert authority.expected_principal_email == "fyralis-notion@alpen.com"
    assert authority.mcp.source_type == "notion"

    with pytest.raises(ValidationError, match="company principal"):
        _authority(expected_principal_id=None)
    with pytest.raises(ValidationError, match="official hosted endpoint"):
        _authority(
            mcp=_generic_authority(server_url="https://example.com/mcp"),
        )


def test_workspace_token_authority_requires_explicit_seed() -> None:
    with pytest.raises(ValidationError, match="requires approved seed"):
        _authority(
            auth_profile=NotionMcpAuthProfile.WORKSPACE_TOKEN_GOVERNED,
            expected_principal_id=None,
            expected_principal_email=None,
        )

    authority = _authority(
        auth_profile=NotionMcpAuthProfile.WORKSPACE_TOKEN_GOVERNED,
        expected_principal_id=None,
        expected_principal_email=None,
        approved_seed_urls=(
            "https://www.notion.so/alpen/Launch-Plan-123456781234123412341234567890ab",
        ),
    )
    assert authority.approved_seed_urls


def test_identity_is_strict_and_retains_workspace_and_user() -> None:
    identity = notion_identity_v1(
        _exchange(
            "notion-get-self",
            {
                "workspace": {"id": "workspace-alpen", "name": "Alpen"},
                "user": {
                    "type": "person",
                    "id": "user-fyralis",
                    "name": "Fyralis Notion",
                    "email": "FYRALIS-NOTION@ALPEN.COM",
                },
            },
        )
    )

    assert identity.workspace_id == "workspace-alpen"
    assert identity.user_email == "fyralis-notion@alpen.com"


def test_result_parser_accepts_one_strict_json_text_block_only() -> None:
    value = notion_result_object_v1(
        _exchange("notion-search", text='{"results":[{"id":"one"}]}')
    )
    assert value == {"results": [{"id": "one"}]}

    with pytest.raises(Exception, match="strict JSON"):
        notion_result_object_v1(_exchange("notion-search", text='{"id":1,"id":2}'))


def test_result_parser_uses_derived_json_without_rewriting_provider_result() -> None:
    exchange = _exchange("notion-search", text='{"results":[{"id":"one"}]}').model_copy(
        update={"derived_structured_content": {"results": [{"id": "one"}]}}
    )

    assert notion_result_object_v1(exchange) == {"results": [{"id": "one"}]}
    assert "structuredContent" not in exchange.result


def test_cursor_parser_keeps_empty_page_continuation() -> None:
    results, cursor = notion_paginated_results_v1(
        _exchange("notion-list-private-pages", {"results": [], "nextCursor": "next-2"})
    )

    assert results == ()
    assert cursor == "next-2"


def test_markdown_discovers_nested_notion_resources_without_title_identity() -> None:
    references = notion_content_references_v1(
        """
<page url="https://www.notion.so/alpen/Child-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa">Child</page>
<folder url="https://www.notion.so/alpen/Folder-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb">Folder</folder>
<database url="https://www.notion.so/alpen/DB-cccccccccccccccccccccccccccccccc"
 data-source-url="collection://dddddddddddddddddddddddddddddddd">DB</database>
Use view://view_123 and <mention-page
 url="https://www.notion.so/alpen/Mention-eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee">M</mention-page>.
""",
        parent_id="ffffffff-ffff-ffff-ffff-ffffffffffff",
    )

    assert {(item.kind, item.resource_id) for item in references} == {
        (NotionMcpResourceKind.PAGE, "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
        (NotionMcpResourceKind.FOLDER, "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
        (NotionMcpResourceKind.DATABASE, "cccccccc-cccc-cccc-cccc-cccccccccccc"),
        (NotionMcpResourceKind.DATA_SOURCE, "dddddddd-dddd-dddd-dddd-dddddddddddd"),
        (NotionMcpResourceKind.VIEW, "view_123"),
        (NotionMcpResourceKind.PAGE, "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"),
    }


def test_current_app_notion_sidebar_url_has_stable_identity() -> None:
    from fyralis.connectors.notion.mcp_results import notion_id_from_target_v1

    assert notion_id_from_target_v1(
        "https://app.notion.com/0123456789abcdef0123456789abcdef"
    ) == "01234567-89ab-cdef-0123-456789abcdef"
    assert notion_id_from_target_v1(
        "01234567-89ab-cdef-0123-456789abcdef"
    ) == "01234567-89ab-cdef-0123-456789abcdef"
    assert notion_id_from_target_v1(
        "page-slug-0123456789abcdef0123456789abcdef"
    ) == "01234567-89ab-cdef-0123-456789abcdef"
    assert notion_id_from_target_v1(
        "{{https://app.notion.com/0123456789abcdef0123456789abcdef}}"
    ) == "01234567-89ab-cdef-0123-456789abcdef"


def test_cycle_manifest_requires_an_explicit_disposition_for_all_fifteen_categories() -> None:
    coverage = tuple(
        NotionMcpCoverageV1(
            category=category,
            disposition=NotionMcpCoverageDisposition.COMPLETE,
        )
        for category in NotionMcpCategory
    )
    manifest = NotionMcpCycleManifestV1(
        tenant_id="tenant-alpen",
        source_instance_id="notion:alpen",
        connector_installation_id="notion-alpen",
        installation_generation=1,
        auth_profile=NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY,
        workspace_id="workspace-alpen",
        principal_id="user-fyralis",
        observed_at=NOW,
        tool_catalog_digest="a" * 64,
        exchange_digests=(),
        resources=(),
        coverage=coverage,
    )
    assert len(manifest.coverage) == 15
    assert len(manifest.digest) == 64

    with pytest.raises(ValidationError, match="every requested category"):
        NotionMcpCycleManifestV1(
            **{**manifest.model_dump(), "coverage": coverage[:-1]},
        )


def test_capability_preview_exposes_oauth_and_token_gaps_without_overclaiming() -> None:
    from fyralis.connectors.mcp import McpToolCatalogV1

    oauth_tools = tuple(
        McpToolDefinitionV1(name=name, input_schema={"type": "object"})
        for name in {
            "notion-get-self",
            "notion-get-tool-access",
            "notion-fetch",
            "notion-search",
            "notion-get-users",
            "notion-get-teams",
            "notion-get-groups",
            "notion-list-private-pages",
            "notion-list-shared-pages",
            "notion-list-favorite-pages",
            "notion-list-recent-pages",
            "notion-query-data-sources",
            "notion-get-comments",
            "notion-list-page-backlinks",
            "notion-view-version",
            "notion-get-version-changes",
            "notion-query-meeting-notes",
            "notion-get-file-download-urls",
            "notion-get-enabled-skills",
            "notion-download-skill",
            "notion-search-agents",
            "notion-query-sessions",
            "notion-list-session-events",
            "notion-read-session-event",
        }
    )
    catalog = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tools=oauth_tools,
    )

    preview = notion_capability_preview_v1(_authority(), catalog, {})
    by_category = {item.category: item for item in preview}
    assert by_category[NotionMcpCategory.IDENTITY].disposition == "incomplete"
    assert by_category[NotionMcpCategory.CONNECTED_SOURCES].disposition == "not_requested"
    assert by_category[NotionMcpCategory.COLLABORATION].tool_names == (
        "notion-get-comments",
    )

    token_authority = _authority(
        auth_profile=NotionMcpAuthProfile.WORKSPACE_TOKEN_GOVERNED,
        expected_principal_id=None,
        expected_principal_email=None,
        approved_seed_urls=(
            "https://www.notion.so/alpen/Launch-Plan-123456781234123412341234567890ab",
        ),
    )
    token_tools = tuple(
        item
        for item in oauth_tools
        if item.name
        in {
            "notion-get-self",
            "notion-get-tool-access",
            "notion-fetch",
            "notion-search",
            "notion-get-users",
            "notion-query-data-sources",
            "notion-get-comments",
            "notion-get-file-download-urls",
        }
    )
    token_catalog = catalog.model_copy(update={"tools": token_tools})
    token_preview = notion_capability_preview_v1(token_authority, token_catalog, {})
    token_by_category = {item.category: item for item in token_preview}
    assert token_by_category[NotionMcpCategory.PAGES].disposition == "incomplete"
    assert token_by_category[NotionMcpCategory.SIDEBAR].disposition == "unavailable"
    assert token_by_category[NotionMcpCategory.VERSION_HISTORY].disposition == "unavailable"


def test_capability_preview_surfaces_plan_requirements() -> None:
    from fyralis.connectors.mcp import McpToolCatalogV1

    catalog = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tools=(
            McpToolDefinitionV1(
                name="notion-query-meeting-notes", input_schema={"type": "object"}
            ),
        ),
    )
    preview = notion_capability_preview_v1(
        _authority(),
        catalog,
        {"query_meeting_notes": {"status": "plan_required"}},
    )
    by_category = {item.category: item for item in preview}
    assert by_category[NotionMcpCategory.MEETING_NOTES].disposition == "plan_required"
