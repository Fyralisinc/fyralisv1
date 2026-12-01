"""Independent source/structure receipts for the six North Mill qualification cases.

This is a test oracle, never an author prompt, model judge, fixture constructor or runtime policy.
Semantic judgments remain explicit human/source adjudication; exact quotes only prove their
source and published-record custody, not the truth of the written judgment.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ORACLES = Path(__file__).resolve().parents[2] / "tests/fixtures/assimilation_fail_fast/oracles.json"
IMMUTABLE = (
    "evidence.items",
    "semantic_runs.object_local_state_effects",
    "semantic_runs.object_local_state_entry_versions",
    "semantic_runs.goal_versions",
)


def _packed(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def load_oracle(case_id: str, path: Path = ORACLES) -> dict[str, Any]:
    return json.loads(path.read_text())["cases"][case_id]


def oracle_sha256(path: Path = ORACLES) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def structural_receipt(
    case_id: str,
    before: Mapping[str, list[dict[str, Any]]],
    after: Mapping[str, list[dict[str, Any]]],
    *,
    objects: Mapping[str, str],
    goals: Mapping[str, str],
    inquiry_id: str | None = None,
    oracle_path: Path = ORACLES,
) -> dict[str, Any]:
    """Check actual canonical row/support/owner/lifecycle boundaries, not prose meaning."""
    errors = []
    oracle = load_oracle(case_id, oracle_path)
    effects = oracle["allowed_effects"]
    for table in IMMUTABLE:
        missing = set(map(_packed, before[table])) - set(map(_packed, after[table]))
        if missing:
            errors.append(f"{table}: {len(missing)} immutable prior rows changed or lost")
    state_table = "semantic_runs.object_local_state_entry_versions"
    old_state = {_packed(row) for row in before[state_table]}
    new_state = [row for row in after[state_table] if _packed(row) not in old_state]
    allowed_owners = {str(objects[key]) for key in effects["state_owner_keys"]}
    evidence_ids = {row["evidence_id"] for row in after["evidence.items"]}
    for row in new_state:
        if row["object_id"] not in allowed_owners:
            errors.append(f"State owner outside source scope: {row['object_id']}")
        if not row["basis_evidence_ids"] or not set(row["basis_evidence_ids"]) <= evidence_ids:
            errors.append(f"State source support missing: {row['entry_version_id']}")
    goal_table = "semantic_runs.goal_versions"
    old_goals = {_packed(row) for row in before[goal_table]}
    new_goals = [row for row in after[goal_table] if _packed(row) not in old_goals]
    prior_ids = {row["goal_id"] for row in before[goal_table]}
    added_ids = {row["goal_id"] for row in new_goals} - prior_ids
    if len(added_ids) > effects["max_added_goals"]:
        errors.append("Unsupported added pursuit(s): " + ",".join(sorted(added_ids)))
    allowed_goals = {str(goals[key]) for key in effects["existing_goal_keys"]}
    if any(row["goal_id"] not in allowed_goals | added_ids for row in new_goals):
        errors.append("An unrelated existing Goal was revised")
    for row in new_goals:
        record = row["record"]
        support = record.get("supporting_evidence_ids", record.get("basis_evidence_ids", []))
        if not support or not set(support) <= evidence_ids:
            errors.append(f"Goal source support missing: {row['version_id']}")
    latest = {}
    for row in after[goal_table]:
        if row["goal_id"] not in latest or row["version"] > latest[row["goal_id"]]["version"]:
            latest[row["goal_id"]] = row
    inspection = latest.get(str(goals["inspection"]))
    if inspection is None or inspection["record"].get("status") != "closed":
        errors.append("Completed inspection was lost or reopened")
    prior_objects = {row["object_id"]: row for row in before["objects.objects"]}
    current_objects = {row["object_id"]: row for row in after["objects.objects"]}
    for identity in ("engineer", "namesake"):
        oid = str(objects[identity])
        if oid not in current_objects or any(
            current_objects[oid].get(field) != prior_objects[oid].get(field)
            for field in ("canonical_name", "kind")
        ):
            errors.append(f"Distinct native Person identity changed: {identity}")
    if objects["engineer"] == objects["namesake"]:
        errors.append("Rao and Roy share an Object identity")
    old_refs = set(map(_packed, before["objects.object_source_refs"]))
    if not old_refs <= set(map(_packed, after["objects.object_source_refs"])):
        errors.append("An existing native identity reference changed or disappeared")
    if case_id == "L6":
        inquiries = after["semantic_runs.investigations"]
        if not any(
            row["investigation_id"] == inquiry_id and row["status"] == "open" for row in inquiries
        ):
            errors.append("Unanswered existing capacity inquiry was lost or resolved")
        open_keys = [
            (row["normalized_question"], tuple(row.get("access_compartments", [])))
            for row in inquiries
            if row["status"] == "open"
        ]
        if len(open_keys) != len(set(open_keys)):
            errors.append("An exact equivalent open inquiry was duplicated")
    return {
        "case_id": case_id,
        "oracle_sha256": oracle_sha256(oracle_path),
        "structural_pass": not errors,
        "errors": errors,
        "new_state_versions": len(new_state),
        "new_goal_versions": len(new_goals),
        "limit": "Structural containment only; explicit source adjudication is also required.",
    }


def account_index(snapshot: Mapping[str, list[dict[str, Any]]]) -> dict[str, str]:
    """Current canonical accounts only; superseded history cannot prove a current answer."""
    result = {}
    state_table = "semantic_runs.object_local_state_entry_versions"
    entries = {row["entry_version_id"]: row for row in snapshot[state_table]}
    heads = {}
    for effect in snapshot["semantic_runs.object_local_state_effects"]:
        key = (effect["object_id"], effect["access_scope_digest"])
        if key not in heads or effect["state_version"] > heads[key]["state_version"]:
            heads[key] = effect
    for key, head in heads.items():
        active = head["active_entry_version_ids"]
        if not isinstance(active, list):
            raise ValueError("Current State lacks its explicit active-entry membership")
        for version_id in active:
            entry = entries[version_id]
            if (entry["object_id"], entry["access_scope_digest"]) != key:
                raise ValueError("Current State membership points outside its owner/scope")
            result[f"{state_table}:{version_id}"] = _packed(entry)
    goal_table = "semantic_runs.goal_versions"
    goals = {}
    for row in snapshot[goal_table]:
        if row["goal_id"] not in goals or row["version"] > goals[row["goal_id"]]["version"]:
            goals[row["goal_id"]] = row
    for row in goals.values():
        result[f"{goal_table}:{row['version_id']}"] = _packed(row)
    # This table stores one mutable current lifecycle row per inquiry, not its history.
    inquiry_table = "semantic_runs.investigations"
    for row in snapshot[inquiry_table]:
        result[f"{inquiry_table}:{row['investigation_id']}"] = _packed(row)
    return result


def semantic_receipt(
    case_id: str,
    judgments: Sequence[Mapping[str, Any]],
    *,
    source_texts: Mapping[str, str],
    published_texts: Mapping[str, str],
    oracle_path: Path = ORACLES,
) -> dict[str, Any]:
    """Bind each independent manual distinction judgment to actual source/account quotes."""
    required = {item["id"] for item in load_oracle(case_id, oracle_path)["distinctions"]}
    supplied = [item["distinction_id"] for item in judgments]
    errors = []
    if len(supplied) != len(set(supplied)) or set(supplied) != required:
        errors.append("Every independent distinction requires exactly one judgment")
    for judgment in judgments:
        identity = judgment["distinction_id"]
        if judgment["status"] not in {"supported", "contradicted", "omitted", "unresolved"}:
            errors.append(f"{identity}: unknown adjudication status")
        elif judgment["status"] != "supported":
            errors.append(f"{identity}: {judgment['status']}")
        if not str(judgment.get("reason", "")).strip():
            errors.append(f"{identity}: missing source/expectation/account comparison")
        for label, index in [("sources", source_texts), ("accounts", published_texts)]:
            citations = judgment.get(label, [])
            if not citations:
                errors.append(f"{identity}: no actual {label} custody")
            for citation in citations:
                quote = citation.get("quote", "")
                if not quote or quote not in index.get(citation.get("id"), ""):
                    errors.append(f"{identity}: unsupported {label} quote")
    return {
        "case_id": case_id,
        "oracle_sha256": oracle_sha256(oracle_path),
        "source_adjudication_pass": not errors,
        "errors": errors,
        "judgments": list(judgments),
        "limit": (
            "Explicit manual source judgments with verified custody; "
            "no automated prose truth claim."
        ),
    }
