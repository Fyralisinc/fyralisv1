from __future__ import annotations

import ast
from pathlib import Path


def test_fireflies_acquisition_has_no_source_mcp_dependency() -> None:
    root = Path(__file__).resolve().parents[2]
    package = root / "src/fyralis/connectors/fireflies"
    paths = [
        *package.glob("*.py"),
        root / "src/fyralis/connectors/fireflies_documents.py",
        root / "src/fyralis/app/fireflies_documents.py",
        root / "scripts/run_fireflies_live_qualification.py",
    ]

    assert not list(package.glob("mcp_*.py"))
    assert not (root / "scripts/run_fireflies_mcp_live_qualification.py").exists()
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                continue
            assert not any(
                name == "fyralis.connectors.mcp" or name.startswith("fyralis.connectors.mcp.")
                for name in modules
            ), path
