#!/usr/bin/env python3
"""Current model/MCP/composition lifecycle gate; no providers or databases are executed."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS = ROOT / "src/fyralis/providers"
POLICY = json.loads((ROOT / "architecture/runtime_paths.json").read_text())
FAMILIES = POLICY["families"]
PRODUCER_FAMILY = POLICY["producer_families"]
MCP_FAMILIES = {scope: set(tools) for scope, tools in POLICY["mcp_scopes"].items()}


def model_producers():
    classes = {}
    for path in PROVIDERS.glob("*.py"):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.ClassDef):
                methods = {
                    child.name: child
                    for child in node.body
                    if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
                }
                assert node.name not in classes, "Provider class name must be unambiguous"
                classes[node.name] = (node, methods)
    sinks = {
        "_run_structured_stage",
        "_runner",
        "_tool_runner",
        "_send",
        "_invoke",
        "urlopen",
        "_transport",
        "runner",
        "deliberate",
        "deliberate_with_search",
        "embed",
    }
    edges, active = {}, set()
    for owner, (node, methods) in classes.items():
        for method, body in methods.items():
            calls = {
                call.func.attr if isinstance(call.func, ast.Attribute) else call.func.id
                for call in ast.walk(body)
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute | ast.Name)
            }
            key = (owner, method)
            edges[key] = {(owner, name) for name in calls if name in methods}
            for base in node.bases:
                if isinstance(base, ast.Name) and base.id in classes:
                    edges[key].update(
                        (base.id, name) for name in calls if name in classes[base.id][1]
                    )
            if calls & sinks:
                active.add(key)
    while expanded := active | {key for key, calls in edges.items() if calls & active}:
        if expanded == active:
            break
        active = expanded
    return {f"{owner}.{method}" for owner, method in active if not method.startswith("_")}


def mcp_registrations():
    tree = ast.parse((PROVIDERS / "codex_search_mcp.py").read_text())
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    result = set()
    for call in ast.walk(tree):
        if not (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr in {"tool", "add_tool"}
        ):
            continue
        name = next(
            (
                kw.value.value
                for kw in call.keywords
                if kw.arg == "name" and isinstance(kw.value, ast.Constant)
            ),
            None,
        )
        parent = parents[call]
        if call.func.attr == "add_tool":
            assert call.args and isinstance(call.args[0], ast.Name)
            name = name or call.args[0].id
        elif isinstance(parent, ast.FunctionDef):
            name = name or parent.name
        else:
            assert isinstance(parent, ast.Call) and isinstance(parent.args[0], ast.Name)
            name = name or parent.args[0].id
        while not (
            isinstance(parent, ast.FunctionDef)
            and (parent.name.startswith("_register") or parent.name == "__init__")
        ):
            parent = parents[parent]
        assert (parent.name, name) not in result
        result.add((parent.name, name))
    return result


def inventory_errors(producers, registrations):
    errors = []
    expected = set(PRODUCER_FAMILY)
    if producers != expected:
        errors.append(
            f"Provider lifecycle mismatch: unmapped={sorted(producers - expected)}, "
            f"retired/moved={sorted(expected - producers)}"
        )
    mapped = {(scope, tool) for scope, tools in MCP_FAMILIES.items() for tool in tools}
    if registrations != mapped:
        errors.append(
            f"MCP lifecycle mismatch: unmapped={sorted(registrations - mapped)}, "
            f"retired/moved={sorted(mapped - registrations)}"
        )
    return errors


def composition_errors(root, policy):
    errors, actual = [], set()
    for directory in ("src", "scripts", "demo", "fyralis_evaluation"):
        for path in (root / directory).rglob("*.py"):
            tree = ast.parse(path.read_text())
            aliases = {"compose_runtime"}
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    aliases.update(
                        a.asname or a.name for a in node.names if a.name == "compose_runtime"
                    )
            calls = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.Call)
                and (
                    (isinstance(node.func, ast.Name) and node.func.id in aliases)
                    or (
                        isinstance(node.func, ast.Attribute) and node.func.attr == "compose_runtime"
                    )
                )
            ]
            if not calls:
                continue
            relative = str(path.relative_to(root))
            actual.add(relative)
            declared = policy["composition_roots"].get(relative)
            if declared is None:
                errors.append(f"Unclassified composition root: {relative}")
                continue
            if declared["status"] == "qualification_only":
                continue
            modules = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom):
                    modules.add(node.module or "")
                    modules.update(f"{node.module}.{a.name}" for a in node.names)
                elif (
                    isinstance(node, ast.Call)
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and (
                        (isinstance(node.func, ast.Name) and node.func.id == "__import__")
                        or (
                            isinstance(node.func, ast.Attribute)
                            and node.func.attr == "import_module"
                        )
                    )
                ):
                    modules.add(node.args[0].value)
            for forbidden in policy["product_forbidden_imports"]:
                if any(m == forbidden or m.startswith(forbidden + ".") for m in modules):
                    errors.append(f"{relative}: qualification-only import {forbidden}")
            constructors = {
                n.func.id
                for n in ast.walk(tree)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            }
            for required in policy.get("required_constructors", {}).get(relative, ()):
                if required not in constructors:
                    errors.append(f"{relative}: current constructor {required} is absent")
            for keyword, expected in policy.get("current_bindings", {}).get(relative, {}).items():
                selected = [kw.value for call in calls for kw in call.keywords if kw.arg == keyword]
                if len(selected) != 1 or ast.dump(selected[0]) != ast.dump(
                    ast.parse(expected, mode="eval").body
                ):
                    errors.append(f"{relative}: current {keyword} binding changed")
    for missing in policy["composition_roots"].keys() - actual:
        errors.append(f"Declared composition root is absent: {missing}")
    return errors


def retired_errors(root, policy):
    errors = []
    retired = {row["symbol"] for row in policy["retired_symbols"]}
    for directory in ("src", "scripts", "demo", "fyralis_evaluation"):
        for path in (root / directory).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                name = (
                    node.name
                    if isinstance(node, (ast.FunctionDef, ast.ClassDef))
                    else node.id
                    if isinstance(node, ast.Name)
                    else node.attr
                    if isinstance(node, ast.Attribute)
                    else node.name
                    if isinstance(node, ast.alias)
                    else None
                )
                if name in retired:
                    errors.append(
                        f"{path.relative_to(root)}:{getattr(node, 'lineno', 0)}: "
                        f"retired symbol {name} is executable"
                    )
    return errors


def check_paths():
    errors = inventory_errors(model_producers(), mcp_registrations())
    for family, row in FAMILIES.items():
        if row["status"] not in {
            "active",
            "supported_optional",
            "qualification_only",
            "historical_compatibility",
        }:
            errors.append(f"{family}: lifecycle status is not explicit")
        if not row.get("owner") or any(not (ROOT / p).is_file() for p in row["proof"]):
            errors.append(f"{family}: owner/proof targets missing")
    errors.extend(composition_errors(ROOT, POLICY))
    errors.extend(retired_errors(ROOT, POLICY))
    material = ast.parse((PROVIDERS / "learning_material.py").read_text())
    delivery = next(
        node.value
        for node in material.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "LEARNING_DELIVERY_TOOLS" for t in node.targets)
    )
    protected = ast.literal_eval(delivery.args[0])
    required = MCP_FAMILIES["_register_learning_pass"] | {"lookup_investigations"}
    if protected != required:
        errors.append(
            f"Learning delivery/transport policy differs from registered tools: "
            f"missing={sorted(required - protected)}, stale={sorted(protected - required)}"
        )
    return errors


if __name__ == "__main__":
    failures = check_paths()
    if failures:
        raise SystemExit("\n".join(failures))
    print(
        f"Active paths: {len(PRODUCER_FAMILY)} provider entries, "
        f"{sum(map(len, MCP_FAMILIES.values()))} MCP registrations and "
        f"{len(POLICY['composition_roots'])} composition roots classified and checked"
    )
