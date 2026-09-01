#!/usr/bin/env python3
import ast
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "fyralis"
RULES = json.loads((ROOT / "architecture" / "dependencies.json").read_text())


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    message: str


def _component(path: Path, source: Path) -> str | None:
    relative = path.relative_to(source)
    return relative.parts[0] if len(relative.parts) > 1 else None


def _imports(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.lineno, node.module))
    return found


def check_file(path: Path, source: Path = SOURCE) -> list[Violation]:
    owner = _component(path, source)
    if owner is None:
        return []
    core: list[str] = RULES["ordered_core"]
    adapters: dict[str, list[str]] = RULES["adapters"]
    violations: list[Violation] = []
    for line, module in _imports(path):
        parts = module.split(".")
        if len(parts) < 2 or parts[0] != "fyralis":
            continue
        target = parts[1]
        if target == owner:
            continue
        if owner in core:
            allowed = set(core[: core.index(owner) + 1])
            if owner == "app":
                allowed |= set(adapters) | {item for values in adapters.values() for item in values}
        else:
            allowed = set(adapters.get(owner, []))
        if target not in allowed:
            violations.append(
                Violation(path, line, f"{owner} cannot import later/unapproved component {target}")
            )
        if len(parts) > 2:
            violations.append(
                Violation(
                    path,
                    line,
                    f"cross-component import must use public package fyralis.{target}",
                )
            )
    return violations


def check_tree(source: Path = SOURCE) -> list[Violation]:
    return [violation for path in source.rglob("*.py") for violation in check_file(path, source)]


def main() -> int:
    paths = [Path(item).resolve() for item in sys.argv[1:]]
    violations = [item for path in paths for item in check_file(path)] if paths else check_tree()
    for item in violations:
        print(f"{item.path}:{item.line}: {item.message}")
    if violations:
        print(f"architecture: FAILED ({len(violations)} violation(s))")
        return 1
    print("architecture: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
