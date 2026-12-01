"""Keep the qualified Telegram source boundary native without touching shared MCP."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_telegram_source_has_no_source_mcp_or_alternate_client_boundary() -> None:
    paths = sorted(
        {
            *ROOT.glob("src/fyralis/connectors/telegram/**/*.py"),
            *ROOT.glob("src/fyralis/connectors/telegram_*.py"),
            *ROOT.glob("src/fyralis/app/telegram*.py"),
            *ROOT.glob("scripts/*telegram*.py"),
            *ROOT.glob("tests/connectors/test_telegram*.py"),
            *ROOT.glob("tests/app/test_telegram*.py"),
            *ROOT.glob("tests/scripts/test_telegram*.py"),
        }
    )
    assert paths
    violations: list[str] = []
    forbidden = ("fyralis.connectors.mcp", "mcp", "telethon", "pyrogram")
    for path in paths:
        relative = path.relative_to(ROOT)
        if "mcp" in path.stem.lower():
            violations.append(f"{relative}: source MCP file")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, (ast.Name, ast.Attribute))
                and (node.func.id if isinstance(node.func, ast.Name) else node.func.attr)
                in {"import_module", "__import__"}
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                names = [node.args[0].value]
            else:
                continue
            if any(
                name == prefix or name.startswith(f"{prefix}.")
                for name in names
                for prefix in forbidden
            ):
                violations.append(f"{relative}:{node.lineno}: {names}")
    assert not violations, "Telegram must use the official TDLib boundary:\n" + "\n".join(
        violations
    )
