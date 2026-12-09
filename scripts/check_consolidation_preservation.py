"""Static tripwire for current test gates and the focused incoming-behavior inventory.

This checks executable targets and retained assertion expressions, not semantic equivalence.
No application imports, test execution, database access or Git mutation are performed.
"""

from __future__ import annotations

import ast
import hashlib
import json
import shlex
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("scripts/consolidation_guarantees.json")
REQUIRED_HISTORY_GUARANTEES = frozenset(
    [
        "sap-b1-leased-state-refresh",
        "gateway-core-native-channel-source-parity",
        "native-state-source-assessment",
        "native-simulated-source-founder-recovery",
        "validated-provider-completion-and-native-fault-settlement",
        "learning-host-contact-checkpoint-and-page-reuse",
        "structural-host-work-owner-bounds",
        "learning-verified-receipt-and-source-work",
        "learning-provider-inquiry-complete-operation-batching",
        "learning-complete-host-performance-qualification",
        "semantic-contract-ownership",
        "qualified-product-answer-preservation",
        "learning-complete-authorization-batching",
        "active-path-lifecycle-and-learning-delivery",
        "native-goal-read-ownership",
        "native-host-operation-work",
        "product-comparison-packet-delivery",
        "product-context-budget-discoverability",
        "pilot-native-interaction-qualification",
        "original-source-choice-discoverability",
        "goal-budget-hold-saved-recovery",
        "product-followup-exact-source-references",
        "goal-source-batch-delivery",
        "goal-flow-core-continuity",
        "goal-host-work-owned-boundaries",
        "goal-dominant-host-work",
        "goal-current-coverage-work",
        "goal-saved-next-denial",
        "ask-material-coverage-identity-support",
        "goal-proposal-scoped-inquiry-bookkeeping",
        "product-original-source-input-boundary",
        "learning-complete-operation-reuse",
        "goal-native-identity-continuity",
        "company-learning-intent-conformance",
        "learning-provider-callback-phase-continuity",
        "learning-cross-cycle-core-closure",
        "company-harness-product-integration",
        "native-goal-context-pagination",
        "assimilation-known-source-review-recovery",
        "assimilation-selective-state-originals",
        "goal-callback-and-source-work",
        "assimilation-boundary-correction-laws",
        "existing-binding-and-read-work",
        "model-host-bookkeeping-ownership",
        "learning-audit-closure",
        "host-owned-model-bookkeeping",
        "publication-context-reuse",
        "exact-authored-context-and-checked-original-acquisition",
        "partial-state-completeness-and-conflict-metadata",
        "single-final-state-selection-and-selected-hydration",
        "keyed-belief-delivery",
        "single-bootstrap-assimilation-preparation",
        "pure-state-routing-feature-invariance",
        "single-score-and-history-read-work",
        "single-admission-and-draft-identity",
        "transactional-read-revisions",
        "incremental-batch-workspace",
        "exact-sparse-preparation",
        "shared-turn-fresh-parity",
        "goal-pre-resolution-reuse",
        "document-search-preservation",
        "failed-preparation-no-coverage",
        "transaction-failure-delivery",
        "owner-only-discovery",
        "bounded-related-hydration",
        "shared-question-corpus",
        "provider-free-test-transport",
        "safe-embedding-diagnostic",
        "document-continuation",
        "authorized-eof-feedback",
        "native-goal-query-allowance",
        "native-goal-text-pages",
        "host-owned-goal-continuation",
        "empty-nondirect-scope",
        "goal-basis-original-read",
        "normal-search-exhaustion",
        "per-need-relevance",
        "incremental-context-advancement",
        "lexical-common-preparation",
        "native-staging-composed-work",
        "source-shaped-goal-participation",
        "goal-read-citation-flow",
        "notion-source-section-discovery",
        "search-budget-envelope",
        "learning-operation-owned-correction",
        "learning-publication-prerequisites",
        "learning-source-read-correction-contract",
        "generic-state-wire-roundtrip",
        "acknowledged-learning-publication",
        "operation-lifecycle-aggregate",
        "current-reference-binding",
        "explicit-state-lookup-handoff",
        "native-review-short-goal-references",
        "native-read-identity-publication-work",
        "native-review-state-impact",
        "author-only-core-assimilation",
        "scoped-goal-and-context-work",
        "atomic-author-host-owned-references",
        "learning-known-reference-continuity",
    ]
)


def pytest_targets(makefile: str) -> dict[str, list[str]]:
    """Read pytest arguments and inherited Make target coverage."""
    targets: dict[str, list[str]] = {}
    dependencies: dict[str, list[str]] = {}
    owner = ""
    for line in makefile.replace("\\\n", " ").splitlines():
        if line and not line[0].isspace() and ":" in line and not line.startswith("#"):
            owner, declared = line.split(":", 1)
            dependencies[owner] = declared.split()
        if not line.startswith("\t"):
            continue
        words = shlex.split(line, comments=True)
        if "pytest" not in words:
            continue
        arguments = words[words.index("pytest") + 1 :]
        targets.setdefault(owner, []).extend(
            value
            for value in arguments
            if value == "tests" or value.startswith(("tests/", "demo/"))
        )
    resolved: dict[str, list[str]] = {}

    def inherited(name: str, seen: frozenset[str] = frozenset()) -> list[str]:
        if name in seen:
            return []
        expanded = list(targets.get(name, ()))
        for dependency in dependencies.get(name, ()):
            expanded.extend(inherited(dependency, seen | {name}))
        return list(dict.fromkeys(expanded))

    for name in dependencies.keys() | targets.keys():
        if selected := inherited(name):
            resolved[name] = selected
    return resolved


def learning_host_gate_errors(makefile: str) -> list[str]:
    """Keep the complete-operation checker as the required failure-enforcing recipe."""
    dependencies = None
    commands: list[list[str]] = []
    owner = ""
    for line in makefile.replace("\\\n", " ").splitlines():
        if line and not line[0].isspace() and ":" in line and not line.startswith("#"):
            owner, declared = line.split(":", 1)
            if owner == "qualify-learning-host":
                dependencies = declared.split()
        elif line.startswith("\t") and owner == "qualify-learning-host":
            commands.append(shlex.split(line, comments=True))
    errors = []
    if dependencies is None or "consolidation-check" not in dependencies:
        errors.append("complete Learning host qualification target or prerequisite is missing")
    expected = [
        "python3",
        "scripts/check_learning_host_qualification.py",
        "--evidence",
        "$(LEARNING_HOST_EVIDENCE)",
        "--runtime-root",
        "$(LEARNING_HOST_RUNTIME)",
    ]
    if commands != [expected]:
        errors.append(
            "qualify-learning-host must execute the exact failure-enforcing checker command"
        )
    return errors


def select_symbol(source: str, parts: list[str]) -> ast.AST | None:
    node: ast.AST = ast.parse(source)
    for part in parts:
        name = part.split("[", 1)[0]
        found = next(
            (
                item
                for item in getattr(node, "body", ())
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and item.name == name
            ),
            None,
        )
        if found is None:
            return None
        node = found
    return node


def node_error(root: Path, target: str) -> str | None:
    path, *parts = target.split("::")
    file = root / path
    if not file.exists():
        return f"missing path: {target}"
    if parts and (not file.is_file() or select_symbol(file.read_text(), parts) is None):
        return f"missing pytest node: {target}"
    return None


def witness_digest(node: ast.AST) -> str:
    """Normalize optional AST fields across supported Python versions."""

    def value(item: Any) -> Any:
        if isinstance(item, ast.AST):
            return {
                "node": type(item).__name__,
                **{
                    name: value(child)
                    for name, child in ast.iter_fields(item)
                    if child is not None and child != []
                },
            }
        if isinstance(item, list):
            return [value(child) for child in item]
        if isinstance(item, (bytes, complex)) or item is Ellipsis:
            return {"literal": repr(item)}
        return item

    return hashlib.sha256(
        json.dumps(value(node), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def composed_native_boundary_errors(node: ast.AST) -> list[str]:
    """Do not replace the complete native boundary with another isolated validator test.

    These are structural obligations, not proof of execution or performance. The reviewed
    complete witness/setup fingerprints and its executed aggregate assertions remain required.
    """
    nodes = tuple(ast.walk(node))
    calls = [item for item in nodes if isinstance(item, ast.Call)]
    constructors = {item.func.id for item in calls if isinstance(item.func, ast.Name)}
    native_class = any(
        isinstance(item, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "CodexCliProvider" for base in item.bases)
        for item in nodes
    )
    tools = {
        item.args[0].value
        for item in calls
        if isinstance(item.func, ast.Attribute)
        and item.func.attr == "call_tool"
        and item.args
        and isinstance(item.args[0], ast.Constant)
        and isinstance(item.args[0].value, str)
    }
    errors = []
    if (
        not native_class
        or not {"client", "SharedIdentityBatchRunner", "CodexCliProvider"} <= constructors
    ):
        errors.append(
            "composed native proof must use the real Codex provider, MCP client and batch runner"
        )
    if not {"stage_state_changes", "amend_state_changes"} <= tools:
        errors.append(
            "composed native proof must traverse stage, scoped amendment "
            "and author-only publication tools"
        )
    if "submit_core_goal_participation" in tools:
        errors.append("composed native proof cannot dispatch the retired core Goal reviewer")
    no_reviewer = False
    for statement in nodes:
        if not isinstance(statement, ast.Assert):
            continue
        for expression in ast.walk(statement.test):
            if not isinstance(expression, ast.Compare) or len(expression.comparators) != 1:
                continue
            if not (len(expression.ops) == 1 and isinstance(expression.ops[0], ast.Eq)):
                continue
            left, right = expression.left, expression.comparators[0]
            if not isinstance(left, ast.Attribute):
                continue
            if left.attr == "contacts" and isinstance(right, ast.List):
                no_reviewer |= [getattr(item, "value", None) for item in right.elts] == ["author"]
            if left.attr in {"review_calls", "core_review_calls"}:
                no_reviewer |= isinstance(right, ast.Constant) and right.value == 0
    if not no_reviewer:
        errors.append("composed native proof must assert zero core reviewer calls")
    if not any(isinstance(item, ast.Attribute) and item.attr == "replayed" for item in nodes):
        errors.append("composed native proof must retain cold replay")
    return errors


def check(root: Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    makefile = (root / "Makefile").read_text()
    gates = pytest_targets(makefile)
    for gate, targets in gates.items():
        for target in targets:
            if error := node_error(root, target):
                errors.append(f"{gate}: {error}")
    if manifest.get("format") != "consolidation-guarantees-v2":
        errors.append("unsupported consolidation guarantee manifest format")
        return errors
    guarantees = manifest.get("guarantees", [])
    if not {row["id"] for row in guarantees} >= REQUIRED_HISTORY_GUARANTEES:
        errors.append("historically lost requirements cannot be removed from the gate")
    ids = [row["id"] for row in guarantees]
    if "learning-complete-host-performance-qualification" in ids:
        errors.extend(learning_host_gate_errors(makefile))
    if len(set(ids)) != len(ids) or not ids:
        errors.append("guarantees must have distinct nonempty ids")
    if set(ids) != set(manifest["required_guarantee_ids"]):
        errors.append("required incoming behavior mapping was removed or left unmapped")
    for row in guarantees:
        label = row["id"]
        if not row.get("incoming") or not row.get("requirement"):
            errors.append(f"{label}: missing incoming behavior evidence or requirement")
        if not row.get("implementations") or not row.get("tests"):
            errors.append(
                f"{label}: missing current implementation or executable assertion targets"
            )
        for implementation in row["implementations"]:
            path = root / implementation["path"]
            if (
                not path.is_file()
                or select_symbol(path.read_text(), implementation["symbol"].split(".")) is None
            ):
                errors.append(f"{label}: missing implementation {implementation}")
        for proof in row["tests"]:
            target = proof["target"]
            if error := node_error(root, target):
                errors.append(f"{label}: {error}")
                continue
            path, *parts = target.split("::")
            node = select_symbol((root / path).read_text(), parts)
            if not parts or not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                errors.append(f"{label}: proof must name a concrete pytest function: {target}")
                continue
            if label in {"native-staging-composed-work", "goal-read-citation-flow"}:
                errors.extend(
                    f"{label}: {error}" for error in composed_native_boundary_errors(node)
                )
                if label == "goal-read-citation-flow" and not any(
                    isinstance(item, ast.Call)
                    and isinstance(item.func, ast.Attribute)
                    and item.func.attr == "call_tool"
                    and item.args
                    and isinstance(item.args[0], ast.Constant)
                    and item.args[0].value == "read_evidence"
                    for item in ast.walk(node)
                ):
                    errors.append(f"{label}: composed proof must read the issued original")
            expected_body = proof.get("body_sha256")
            if expected_body != witness_digest(node):
                errors.append(f"{label}: witness setup/body changed without review: {target}")
            for setup in proof.get("setup", []):
                file = root / setup["path"]
                setup_node = (
                    select_symbol(file.read_text(), setup["symbol"].split("."))
                    if file.is_file()
                    else None
                )
                if setup_node is None or setup["body_sha256"] != witness_digest(setup_node):
                    errors.append(f"{label}: witness fixture/setup changed: {setup}")
            for fixture in proof.get("fixture_files", []):
                file = root / fixture["path"]
                if (
                    not file.is_file()
                    or hashlib.sha256(file.read_bytes()).hexdigest() != fixture["sha256"]
                ):
                    errors.append(f"{label}: witness input file changed: {fixture['path']}")
            # Exact AST equality permits formatting changes but requires an explicit mapping
            # update when a substantive assertion is removed, weakened or replaced.
            assertions = {
                ast.dump(item.test) for item in ast.walk(node) if isinstance(item, ast.Assert)
            }
            required = proof.get("assertions", [])
            if not required:
                errors.append(f"{label}: no substantive assertion bound for {target}")
            for expression in required:
                if ast.dump(ast.parse(expression, mode="eval").body) not in assertions:
                    errors.append(f"{label}: required assertion absent in {target}: {expression}")
            raises = {
                ast.dump(item.context_expr)
                for statement in ast.walk(node)
                if isinstance(statement, (ast.With, ast.AsyncWith))
                for item in statement.items
            }
            for expression in proof.get("raises", []):
                if ast.dump(ast.parse(expression, mode="eval").body) not in raises:
                    errors.append(f"{label}: required rejection absent in {target}: {expression}")
            gate = proof["gate"]
            declared = gates.get(gate, [])
            if not any(
                target == item
                if "::" in item
                else path == item or path.startswith(item.rstrip("/") + "/")
                for item in declared
            ):
                errors.append(f"{label}: {target} is not selected by {gate}")
    obligations = {
        "src/fyralis/providers/assimilation_handles.py": {"native-review-short-goal-references"},
        "tests/app/test_assimilation_short_references.py": {"native-review-short-goal-references"},
        "tests/app/test_document_continuation.py": {"document-continuation"},
        "tests/goals/test_goal_continuation_sequences.py": {"host-owned-goal-continuation"},
        "tests/goals/test_shared_goal_preparation.py": {
            "native-goal-query-allowance",
            "native-goal-text-pages",
            "goal-basis-original-read",
        },
        "src/fyralis/semantic_loop/state_embeddings.py": {"per-need-relevance"},
    }
    omissions = manifest.get("incoming_path_dispositions", [])
    paths = [row["path"] for row in omissions]
    digest = hashlib.sha256(json.dumps(sorted(paths), separators=(",", ":")).encode()).hexdigest()
    if digest != manifest["incoming_paths_sha256"]:
        errors.append(
            "incoming path disposition inventory changed; account for every declared path"
        )
    if len(paths) != len(set(paths)):
        errors.append("incoming path dispositions contain duplicates")
    for row in omissions:
        if row.get("disposition") not in {"replaced", "retired_contract", "restored"}:
            errors.append(f"{row['path']}: missing explicit lifecycle disposition")
        if not row.get("reason") or not row.get("limits"):
            errors.append(f"{row['path']}: missing replacement reason or proof limits")
        required = obligations.get(row["path"], set())
        if not required <= set(row.get("guarantee_ids", [])):
            errors.append(f"{row['path']}: original independent behavior is not mapped")
        if set(row.get("guarantee_ids", [])) - set(ids):
            errors.append(f"{row['path']}: references an unknown behavior guarantee")
        for path in row.get("current_paths", []):
            if not (root / path).exists():
                errors.append(f"{row['path']}: missing declared current replacement {path}")
    return errors


def main() -> int:
    errors = check(ROOT, json.loads((ROOT / MANIFEST).read_text()))
    if errors:
        print("Consolidation preservation check failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Current Makefile pytest targets and focused implementation/assertion mappings exist.")
    print("This static check does not execute those tests or prove semantic/performance parity.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
