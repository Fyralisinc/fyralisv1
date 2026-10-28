"""Verify this publication's captured source and named regression targets without providers."""

import ast
import hashlib
import json
from pathlib import Path


def main() -> None:
    receipt = Path(__file__).resolve().parent
    root = receipt.parents[3]
    exceptions = {
        "docs/learnings/current.md": "dated publication record added",
        "docs/learnings/journey.md": "dated publication record added",
        "docs/learnings/decisions.md": "source selection recorded",
        "docs/learnings/learnings.md": "actual executable selection lesson recorded",
        "docs/reports/learning-system-expert-review-20261011.docx": (
            "unrelated artifact preserved in original checkout"
        ),
    }
    failures = []
    checked = 0
    for entry in json.loads((receipt / "source-manifest.json").read_text()):
        name = entry["path"]
        if name in exceptions:
            continue
        path = root / name
        if entry.get("missing"):
            if path.exists():
                failures.append(f"Expected absent input: {name}")
            continue
        if not path.is_file():
            failures.append(f"Missing input: {name}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != entry["sha256"]:
            failures.append(f"Changed input: {name}")
        checked += 1
    assertions = json.loads((receipt / "selected-assertions.json").read_text())
    for name, expected in assertions.items():
        path = root / name
        if not path.is_file():
            failures.append(f"Missing test target: {name}")
            continue
        present = {
            node.name
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for missing in sorted(set(expected) - present):
            failures.append(f"Missing assertion: {name}::{missing}")
    result = {
        "captured_source_paths_checked": checked,
        "selected_test_files": len(assertions),
        "selected_named_test_functions": sum(map(len, assertions.values())),
        "explicit_exceptions": exceptions,
        "failures": failures,
        "scope": (
            "exact selected source and assertion presence; not unmerged behavior equivalence "
            "or a complete runtime gate"
        ),
    }
    print(json.dumps(result, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
