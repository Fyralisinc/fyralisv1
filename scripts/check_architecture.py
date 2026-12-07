#!/usr/bin/env python3
import ast
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "fyralis"
RULES = json.loads((ROOT / "architecture" / "dependencies.json").read_text())
BASELINE = ROOT / "architecture" / "dependency_violations.json"


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    message: str


def _component(path: Path, source: Path) -> str | None:
    relative = path.relative_to(source)
    return relative.parts[0] if len(relative.parts) > 1 else None


def _matches_module_prefix(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(f"{prefix}.")


def _monitored_import_prefixes() -> frozenset[str]:
    component_prefixes = {
        f"fyralis.{component}" for component in [*RULES["ordered_core"], *RULES["adapters"]]
    }
    forbidden_prefixes = set(RULES.get("forbidden_runtime_import_prefixes", []))
    scoped_prefixes = {
        prefix
        for prefixes in RULES.get("scoped_forbidden_imports", {}).values()
        for prefix in prefixes
    }
    external_prefixes = set(RULES.get("external_import_owners", {}))
    return frozenset(component_prefixes | forbidden_prefixes | scoped_prefixes | external_prefixes)


def _resolve_from_module(node: ast.ImportFrom, path: Path, source: Path) -> str:
    if node.level == 0:
        return node.module or ""

    relative = path.relative_to(source)
    package_parts = [source.name, *relative.parts[:-1]]
    parents_to_remove = node.level - 1
    if parents_to_remove >= len(package_parts):
        return f"{'.' * node.level}{node.module or ''}"
    anchor = package_parts[: len(package_parts) - parents_to_remove]
    if node.module:
        anchor.extend(node.module.split("."))
    return ".".join(anchor)


def _imports(path: Path, source: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found: list[tuple[int, str]] = []
    monitored_prefixes = _monitored_import_prefixes()
    importlib_names = {"importlib"}
    import_module_names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            importlib_names.update(
                alias.asname or alias.name for alias in node.names if alias.name == "importlib"
            )
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "importlib":
            import_module_names.update(
                alias.asname or alias.name for alias in node.names if alias.name == "import_module"
            )

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = _resolve_from_module(node, path, source)
            if module:
                found.append((node.lineno, module))
            if any(_matches_module_prefix(module, prefix) for prefix in monitored_prefixes):
                continue
            found.extend(
                (node.lineno, candidate)
                for alias in node.names
                if alias.name != "*"
                if (candidate := f"{module}.{alias.name}") in monitored_prefixes
            )
        elif (
            isinstance(node, ast.Call)
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            function = node.func
            is_builtin_import = isinstance(function, ast.Name) and function.id == "__import__"
            is_bare_import_module = (
                isinstance(function, ast.Name) and function.id in import_module_names
            )
            is_importlib_call = (
                isinstance(function, ast.Attribute)
                and function.attr == "import_module"
                and isinstance(function.value, ast.Name)
                and function.value.id in importlib_names
            )
            if is_builtin_import or is_bare_import_module or is_importlib_call:
                found.append((node.lineno, node.args[0].value))
    return list(dict.fromkeys(found))


def _scoped_owner(path: Path, source: Path) -> str:
    relative = path.relative_to(source)
    return "/".join(relative.parts[:-1])


def check_file(path: Path, source: Path = SOURCE) -> list[Violation]:
    owner = _component(path, source)
    core: list[str] = RULES["ordered_core"]
    adapters: dict[str, list[str]] = RULES["adapters"]
    forbidden_prefixes: list[str] = RULES.get("forbidden_runtime_import_prefixes", [])
    external_import_owners: dict[str, list[str]] = RULES.get("external_import_owners", {})
    scoped_forbidden: dict[str, list[str]] = RULES.get("scoped_forbidden_imports", {})
    scoped_owner = _scoped_owner(path, source)
    relative_path = path.relative_to(source).as_posix()
    violations: list[Violation] = []
    for line, module in _imports(path, source):
        for prefix, allowed_paths in external_import_owners.items():
            if _matches_module_prefix(module, prefix) and relative_path not in allowed_paths:
                allowed = ", ".join(allowed_paths)
                violations.append(
                    Violation(path, line, f"external import {prefix} is restricted to {allowed}")
                )
        for prefix in forbidden_prefixes:
            if _matches_module_prefix(module, prefix):
                violations.append(
                    Violation(path, line, f"runtime import prefix {prefix} is forbidden")
                )
        if owner is None:
            continue
        for scope, prefixes in scoped_forbidden.items():
            if scoped_owner != scope and not scoped_owner.startswith(f"{scope}/"):
                continue
            for prefix in prefixes:
                if _matches_module_prefix(module, prefix):
                    violations.append(
                        Violation(
                            path,
                            line,
                            f"{scope} cannot import forbidden component {prefix}",
                        )
                    )
        parts = module.split(".")
        if len(parts) < 2 or parts[0] != "fyralis":
            continue
        target = parts[1]
        if target == owner:
            continue
        # Native bridges bind existing owners through these exact imports only.
        native_bridge_import = module in RULES.get("native_bridge_imports", {}).get(
            relative_path, []
        )
        if owner in core:
            allowed = set(core[: core.index(owner) + 1])
            if owner == "app":
                allowed |= set(adapters) | {item for values in adapters.values() for item in values}
        else:
            allowed = set(adapters.get(owner, []))
        if target not in allowed and not native_bridge_import:
            violations.append(
                Violation(path, line, f"{owner} cannot import later/unapproved component {target}")
            )
        declared_public = any(
            _matches_module_prefix(module, prefix)
            for prefix in RULES.get("public_import_prefixes", [])
        )
        if len(parts) > 2 and not (native_bridge_import or declared_public):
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


def load_violation_baseline(path: Path = BASELINE) -> Counter[tuple[str, str]]:
    """Load exact known debt without binding it to formatting-sensitive line numbers."""
    payload = json.loads(path.read_text())
    if payload.get("format") != "fyralis-architecture-violations-v1":
        raise ValueError("architecture violation baseline format is unsupported")
    return Counter(
        {(item["path"], item["message"]): item["count"] for item in payload.get("violations", [])}
    )


def unbaselined_violations(
    violations: list[Violation], baseline: Counter[tuple[str, str]] | None = None
) -> list[Violation]:
    """Return only violations beyond the reviewed path/message multiplicities."""
    remaining = (baseline or load_violation_baseline()).copy()
    regressions: list[Violation] = []
    for violation in violations:
        key = (violation.path.relative_to(SOURCE).as_posix(), violation.message)
        if remaining[key] > 0:
            remaining[key] -= 1
        else:
            regressions.append(violation)
    return regressions


def main() -> int:
    paths = [Path(item).resolve() for item in sys.argv[1:]]
    all_violations = (
        [item for path in paths for item in check_file(path)] if paths else check_tree()
    )
    violations = all_violations if paths else unbaselined_violations(all_violations)
    for item in violations:
        print(f"{item.path}:{item.line}: {item.message}")
    if violations:
        print(f"architecture: FAILED ({len(violations)} violation(s))")
        return 1
    if paths:
        print("architecture: PASS")
    else:
        print(
            "architecture: PASS "
            f"({len(all_violations)} reviewed baseline violation(s); no new violations)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
