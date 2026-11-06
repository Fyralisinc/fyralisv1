from __future__ import annotations

import ast
from pathlib import Path

import fyralis.connectors.github as github
from fyralis.connectors.github import GitHubCollectionV1

_PACKAGE = Path(__file__).parents[2] / "src" / "fyralis" / "connectors" / "github"


def test_github_public_source_boundary_is_native_only() -> None:
    assert all("mcp" not in collection.value for collection in GitHubCollectionV1)
    assert all("mcp" not in name.casefold() for name in github.__all__)
    assert not (_PACKAGE / "mcp_ingestion.py").exists()
    assert not (_PACKAGE / "mcp_pull_context.py").exists()
    assert not (_PACKAGE / "mcp_adoption.py").exists()


def test_github_runtime_modules_do_not_import_source_mcp_transport() -> None:
    for path in sorted(_PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        assert not any(module.startswith("fyralis.connectors.mcp") for module in imports), path


def test_historical_code_receipt_module_has_no_acquisition_worker() -> None:
    from fyralis.connectors.github import mcp_code

    assert hasattr(mcp_code, "GitHubMcpCodeSourceReceiptV1")
    assert not hasattr(mcp_code, "GitHubMcpCodeMaterializerV1")
    assert not hasattr(mcp_code, "custody_github_mcp_code_materialization_v1")
