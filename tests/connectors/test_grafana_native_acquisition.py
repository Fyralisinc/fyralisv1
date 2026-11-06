from __future__ import annotations

import ast
from pathlib import Path

from fyralis.connectors import grafana


def test_grafana_runtime_has_no_source_mcp_dependency() -> None:
    package = Path(grafana.__file__).parent
    for source in package.glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text())):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("fyralis.connectors.mcp"), source
                assert "mcp" not in (node.module or "").split("."), source
            elif isinstance(node, ast.Import):
                assert all(
                    not alias.name.startswith("fyralis.connectors.mcp") for alias in node.names
                ), source
    assert not any("mcp" in name.lower() for name in grafana.__all__)
    assert not hasattr(grafana, "GrafanaOwnedAcquisitionV1")


def test_grafana_has_only_the_native_qualification_runner() -> None:
    root = Path(__file__).resolve().parents[2]
    assert (root / "scripts/run_grafana_live_qualification.py").is_file()
    assert not (root / "scripts/run_grafana_mcp_live_qualification.py").exists()
