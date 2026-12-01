"""Keep Notion acquisition native after retiring the additive source-MCP path."""

import ast
from pathlib import Path

import fyralis.connectors.notion as notion


def test_notion_package_has_no_source_mcp_acquisition_imports() -> None:
    package = Path(notion.__file__).parent
    violations: list[str] = []
    for path in sorted(package.rglob("*.py")):
        if path.name.startswith("mcp_"):
            violations.append(str(path.relative_to(package)))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
                modules.extend(alias.name for alias in node.names)
            else:
                continue
            if any("mcp" in module.split(".") or "mcp_" in module for module in modules):
                violations.append(f"{path.relative_to(package)}:{node.lineno}")
    assert not violations, violations


def test_notion_public_boundary_retains_native_acquisition_and_replay() -> None:
    assert {
        "NotionClientV1",
        "NotionDiscoveryClientV1",
        "NotionResourceClientV1",
        "NotionDataSourceResourceClientV1",
        "NotionGovernedAcquisitionWorker",
        "prepare_notion_document_capture_from_v3",
        "prepare_notion_data_source_capture_from_v3",
        "restrictive_notion_authority_delta_v1",
        "restrictive_notion_data_source_authority_delta_v1",
    } <= set(notion.__all__)
    assert all("mcp" not in name.lower() for name in notion.__all__)
