from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]
CONNECTORS = ROOT / "src/fyralis/connectors"
APP = ROOT / "src/fyralis/app"


def test_source_acquisition_mcp_runtime_is_absent() -> None:
    assert not any((CONNECTORS / "mcp").glob("*.py"))
    assert not (CONNECTORS / "acquisition_ownership.py").exists()
    assert not any(APP.glob("*_mcp_onboarding.py"))
    assert not any(APP.glob("*_mcp_onboarding_http.py"))
    assert not (APP / "mcp_near_live_runtime.py").exists()
    assert not (APP / "slack_mcp_runtime.py").exists()


def test_source_connectors_do_not_import_source_mcp_runtime() -> None:
    for path in CONNECTORS.rglob("*.py"):
        if path.parts[-2:] == ("operations", "mcp.py"):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("fyralis.connectors.mcp"), path
            elif isinstance(node, ast.Import):
                assert not any(
                    alias.name.startswith("fyralis.connectors.mcp") for alias in node.names
                ), path


def test_model_search_and_approved_operation_mcp_remain_separate() -> None:
    assert (ROOT / "src/fyralis/providers/codex_search_mcp.py").is_file()
    assert (CONNECTORS / "operations/mcp.py").is_file()
