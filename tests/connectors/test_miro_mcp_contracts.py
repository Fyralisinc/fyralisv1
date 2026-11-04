import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.miro import (
    MIRO_COVERAGE_GAPS,
    MIRO_READ_TOOLS,
    MiroCoverageReceiptV2,
    MiroMcpAuthorityV2,
    build_miro_mcp_connector_v2,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import SourceInstanceId, TenantId

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "miro"


def _catalog() -> McpToolCatalogV1:
    value = json.loads((_FIXTURES / "catalog-v2.json").read_text())
    value["tools"] = tuple(value["tools"])
    return McpToolCatalogV1.model_validate(value)


def _authority(
    *,
    enabled: bool = True,
    catalog: McpToolCatalogV1 | None = None,
    mcp_changes: dict[str, object] | None = None,
) -> MiroMcpAuthorityV2:
    selected = _catalog() if catalog is None else catalog
    mcp_values: dict[str, object] = {
        "enabled": enabled,
        "tenant_id": "tenant-1",
        "source_instance_id": "miro:team-1",
        "connector_installation_id": "miro-installation",
        "installation_generation": 1,
        "source_type": "miro",
        "server_url": "https://mcp.miro.com",
        "credential_reference": "secret://vault/miro-token",
        "allowed_tool_names": MIRO_READ_TOOLS,
        "expected_tool_profile_digest": selected.profile_digest(MIRO_READ_TOOLS),
    }
    mcp_values.update({} if mcp_changes is None else mcp_changes)
    return MiroMcpAuthorityV2(
        enabled=enabled,
        tenant_id=TenantId("tenant-1"),
        source_instance_id=SourceInstanceId("miro:team-1"),
        connector_installation_id="miro-installation",
        installation_generation=1,
        team_id="team-1",
        mcp=McpInstallationAuthorityV1.model_validate(mcp_values),
    )


class _NeverClient:
    async def discover(self) -> McpToolCatalogV1:
        raise AssertionError("disabled authority constructed a client")

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        del tool_name, arguments
        raise AssertionError("disabled authority called a client")


def test_disabled_authority_fails_before_client_construction() -> None:
    constructed = 0

    def factory() -> _NeverClient:
        nonlocal constructed
        constructed += 1
        return _NeverClient()

    with pytest.raises(Exception, match="disabled"):
        build_miro_mcp_connector_v2(
            _authority(enabled=False),
            factory,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert constructed == 0


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"server_url": "https://community.example.test/miro"}, "official"),
        ({"allowed_tool_names": (*MIRO_READ_TOOLS, "board_delete")}, "qualified read"),
        ({"expected_tool_profile_digest": None}, "pinned"),
    ],
)
def test_authority_rejects_nonofficial_unpinned_or_write_profiles(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _authority(mcp_changes=changes)


def test_profile_is_current_read_only_and_explains_every_omitted_read_surface() -> None:
    assert "layout_read" not in MIRO_READ_TOOLS
    assert "canvas_search" in MIRO_READ_TOOLS
    assert "canvas_read_as_svg" in MIRO_READ_TOOLS
    combined = " ".join(MIRO_COVERAGE_GAPS)
    for omitted in (
        "board_show",
        "canvas_get_canvas_composer_skill",
        "canvas_load_format_skill",
        "canvas_get_html_upload_url",
        "image_get_upload_url",
        "prototype_get_upload_url",
        "image_get_url",
        "table_get_latest_update_history",
        "user_search_organization_users",
        "get_brand_context",
    ):
        assert omitted in combined


def test_selected_profile_ignores_unrelated_growth_but_detects_schema_drift() -> None:
    catalog = _catalog()
    digest = catalog.profile_digest(MIRO_READ_TOOLS)
    grown = catalog.model_copy(
        update={
            "tools": (
                *catalog.tools,
                McpToolDefinitionV1(
                    name="canvas_update_from_svg",
                    input_schema={"type": "object"},
                    annotations={"readOnlyHint": False},
                ),
            )
        }
    )
    changed = catalog.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"input_schema": {"type": "object"}})
                if tool.name == "canvas_read_as_svg"
                else tool
                for tool in catalog.tools
            )
        }
    )
    assert grown.profile_digest(MIRO_READ_TOOLS) == digest
    assert changed.profile_digest(MIRO_READ_TOOLS) != digest


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"observed_board_ids": ("other",)}, "escaped"),
        ({"excluded_board_ids": ("board-1",)}, "overlap"),
        ({"observed_board_ids": ()}, "undisposed"),
        ({"mcp_discoverable_coverage_complete": False}, "contradicts"),
    ],
)
def test_coverage_requires_exact_disjoint_terminal_dispositions(
    changes: dict[str, object], message: str
) -> None:
    values: dict[str, object] = {
        "team_id": "team-1",
        "discovery_methods": ("space_traversal", "team_board_search"),
        "discovered_board_ids": ("board-1",),
        "observed_board_ids": ("board-1",),
        "excluded_board_ids": (),
        "board_search_enumeration_available": True,
        "mcp_discoverable_coverage_complete": True,
        "board_capture_complete": True,
    }
    values.update(changes)
    with pytest.raises(ValidationError, match=message):
        MiroCoverageReceiptV2.model_validate(values)
