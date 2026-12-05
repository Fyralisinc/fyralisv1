"""Deterministic local Python import closure for source-bound qualification receipts."""

import ast
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


def require_defined_runtime_names(root: Path) -> None:
    """Check the packaged Python for unresolved names before issuing or running a proof."""
    subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--select", "F821", "src/fyralis"],
        cwd=root,
        check=True,
    )


@lru_cache(maxsize=4096)
def imports(source: str) -> tuple[tuple[int, str], ...]:
    """Cache parsing by exact bytes; source hashing/authorization still runs on every gate."""
    result = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            result.extend((0, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = node.module or ""
            result.append((node.level, prefix))
            result.extend(
                (node.level, prefix + ("." if prefix else "") + a.name)
                for a in node.names
                if a.name != "*"
            )
    return tuple(result)


def local_dependencies(root: Path, seeds: set[Path]) -> set[Path]:
    seen, pending = set(), list(seeds)
    listings = {}

    def exact_file(path):
        if not path.is_file():
            return False
        parent = root
        for part in path.relative_to(root).parts:
            if parent not in listings:
                listings[parent] = {p.name for p in parent.iterdir()}
            if part not in listings[parent]:
                return False
            parent = parent / part
        return True

    while pending:
        path = pending.pop()
        if path in seen or path.suffix != ".py" or not exact_file(path):
            continue
        seen.add(path)
        relative = path.relative_to(root)
        package = list(relative.parts[:-1])
        names = []
        for level, name in imports(path.read_text()):
            base = package[: len(package) - level + 1] if level else []
            names.append(".".join([*base, *([name] if name else [])]))
        for name in names:
            parts = name.split(".")
            for size in range(1, len(parts) + 1):
                for base in (root, root / "src"):
                    candidate = base.joinpath(*parts[:size])
                    pending.extend([candidate.with_suffix(".py"), candidate / "__init__.py"])
    return seen
