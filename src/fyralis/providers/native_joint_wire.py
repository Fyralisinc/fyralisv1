"""Compact model-facing native wire with deterministic expansion to canonical input.

Only operation-fixed structure is omitted. Answers, identity judgments, support,
Goal meaning and explanations required by current admission stay model-authored.
"""

from __future__ import annotations

import copy
from typing import Any

INPUT_DEFAULTS: dict[str, dict[str, Any]] = {
    "object_catalog": {"aliases": []},
    "objects": {"write_scope": "direct", "current_beliefs": []},
    "current_beliefs": {"basis_quality_flags": [], "effective_at": None},
    "evidence": {"quality_flags": [], "references": [], "predecessor_revision_key": None},
    "goals": {"close_reason": None, "contextual_objects": []},
}


def compact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Factor repeated empty/default metadata; retain every record and semantic value.

    Defaults are explicit in the packet and apply only to the named row type.
    Delta delivery uses this same projection, including null removals when a field
    returns to its default. Canonical requests and authorization are untouched.
    """
    result = copy.deepcopy(payload)
    result["field_defaults"] = copy.deepcopy(INPUT_DEFAULTS)
    for section, defaults in INPUT_DEFAULTS.items():
        rows = (
            [
                belief
                for owner in result.get("objects", [])
                for belief in owner.get("current_beliefs", [])
            ]
            if section == "current_beliefs"
            else result.get(section, [])
        )
        for row in rows:
            for field, default in defaults.items():
                if field in row and row[field] == default:
                    del row[field]
    return result


INITIAL_PACKET_GUIDANCE = (
    'Only in the initial packet, a string in objects abbreviates {"object":that handle}; '
    "apply field_defaults normally. identity_source_defaults supplies omitted fields of initial "
    "identity_sources cards only. Later tool results and context_delta keep their declared "
    "formats.\n"
)

_INITIAL_SOURCE_DEFAULTS: dict[str, Any] = {
    "protocol": "compact-v1",
    "context": [],
    "accepted": False,
    "pending_decisions": None,
    "pending_issue": None,
    "withdrawal_reason": None,
    "accepted_local_references": [],
    "initial_exact_lookup_complete": False,
    "initial_affiliation_candidates": [],
}


def compact_initial_packet(
    payload: dict[str, Any], sources: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Pack initial serialization only; host delivery state keeps ordinary complete rows.

    A bare handle replaces only an exact one-field Object row, preserving its order.
    Source defaults apply only where every source originally supplied that field, so
    independently restoring defaults also preserves intentionally absent metadata.
    """
    result = copy.deepcopy(payload)
    if "objects" in result:
        result["objects"] = [
            owner["object"] if set(owner) == {"object"} else owner for owner in result["objects"]
        ]
    defaults = {
        key: copy.deepcopy(value)
        for key, value in _INITIAL_SOURCE_DEFAULTS.items()
        if sources
        and all(key in source for source in sources)
        and any(source[key] == value for source in sources)
    }
    packed_sources = copy.deepcopy(sources)
    for source in packed_sources:
        for key, value in defaults.items():
            if source[key] == value:
                del source[key]
    if defaults:
        result["identity_source_defaults"] = defaults
    return result, packed_sources


def _object(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": fields,
        "required": list(fields),
    }


def _nonnull(schema: dict[str, Any]) -> dict[str, Any]:
    return next(branch for branch in schema["anyOf"] if branch.get("type") != "null")


def _unique_references(row: dict[str, Any], *fields: str) -> None:
    """Normalize set-like wire arrays without changing their semantic members."""
    for field in fields:
        values = row.get(field)
        if isinstance(values, list) and all(isinstance(value, str) for value in values):
            row[field] = list(dict.fromkeys(values))


def schema(base: dict[str, Any]) -> dict[str, Any]:
    """Remove only fields whose value is fixed by the selected operation."""
    result = copy.deepcopy(base)
    definitions = result["$defs"]
    for batch in result["properties"]["identity_batch"].get("anyOf", []):
        if batch.get("type") == "object":
            batch["properties"].pop("finish")  # Atomic submission always finishes.
            batch["required"] = list(batch["properties"])
    identity = definitions["IdentityWireProposal"]
    old_identity = identity["properties"]
    identity_variants = []
    for action in ("match", "create", "ambiguous", "unresolved", "not_entity"):
        fields = {
            "action": {"type": "string", "const": action},
            "decision_key": old_identity["decision_key"],
            "subject": old_identity["subject"],
        }
        if action in {"match", "ambiguous"}:
            targets = copy.deepcopy(old_identity["targets"])
            targets["minItems"] = 2 if action == "ambiguous" else 1
            fields["targets"] = targets
        if action == "create":
            for name in ("local_id", "name", "kind"):
                field = old_identity[name]
                fields[name] = _nonnull(field) if "anyOf" in field else field
        for name in ("support", "reason", "author_fallback"):
            fields[name] = old_identity[name]
        identity_variants.append(_object(fields))
    definitions["IdentityWireProposal"] = {"anyOf": identity_variants}
    for response in result["properties"]["response"]["anyOf"]:
        fields = response["properties"]
        if "objects" not in fields:
            continue
        beliefs = fields["objects"]["items"]["properties"]["beliefs"]
        old = beliefs["items"]["properties"]
        beliefs["items"] = {
            "anyOf": [
                _object(
                    {
                        "stable_question": _nonnull(old["stable_question"]),
                        "current_answer": _nonnull(old["current_answer"]),
                        "admission_path": _nonnull(old["admission_path"]),
                        "consequence": _nonnull(old["consequence"]),
                        "basis_evidence_handles": old["basis_evidence_handles"],
                        "contextual_objects": old["contextual_objects"],
                    }
                ),
                _object(
                    {
                        "belief": _nonnull(old["belief"]),
                        "current_answer": _nonnull(old["current_answer"]),
                        "inherit_prior_support": old["inherit_prior_support"],
                        "admission_path": _nonnull(old["admission_path"]),
                        "consequence": _nonnull(old["consequence"]),
                        "basis_evidence_handles": old["basis_evidence_handles"],
                        "contextual_objects": old["contextual_objects"],
                    }
                ),
                _object(
                    {
                        "belief": _nonnull(old["belief"]),
                        "basis_evidence_handles": old["basis_evidence_handles"],
                    }
                ),
                _object(
                    {
                        "decision": {"type": "string", "const": "unaffected"},
                        "belief": _nonnull(old["belief"]),
                    }
                ),
            ]
        }
        for goal in fields.get("goal_updates", {}).get("items", {}).get("anyOf", []):
            operation = goal["properties"]["operation"]["const"]
            fixed = {
                "add": {"goal", "inherit_prior_support", "close_reason"},
                "revise": {"owner", "close_reason"},
                "close": {
                    "owner",
                    "desired_state",
                    "grounded_objects",
                    "contextual_objects",
                    "inherit_prior_support",
                },
                "reopen": {
                    "owner",
                    "desired_state",
                    "grounded_objects",
                    "contextual_objects",
                    "inherit_prior_support",
                    "close_reason",
                },
            }[operation]
            goal["properties"] = {
                name: field for name, field in goal["properties"].items() if name not in fixed
            }
            goal["required"] = list(goal["properties"])
        opening = fields["open_investigations"]["items"]["properties"]
        fields["open_investigations"]["items"] = {
            "anyOf": [
                _object(
                    {
                        **opening,
                        "novelty_reason": _nonnull(opening["novelty_reason"]),
                        "reuse_investigation_id": {"type": "null"},
                    }
                ),
                _object(
                    {
                        **opening,
                        "novelty_reason": {"type": "null"},
                        "reuse_investigation_id": _nonnull(opening["reuse_investigation_id"]),
                    }
                ),
            ]
        }
    return result


def expand(proposal: dict[str, Any]) -> dict[str, Any]:
    """Fill structural defaults only; never infer meaning or support."""
    result = copy.deepcopy(proposal)
    identity = result.get("identity_batch")
    if isinstance(identity, dict):
        identity.setdefault("finish", True)
        for source in identity.get("sources", []):
            for row in source.get("decisions", {}).get("proposals", []):
                if row.get("action") == "create":
                    row.setdefault("targets", [])
                else:
                    row.setdefault("local_id", None)
                    row.setdefault("name", None)
                    row.setdefault("kind", None)
                    if row.get("action") in {"unresolved", "not_entity"}:
                        row.setdefault("targets", [])
    response = result.get("response")
    if not isinstance(response, dict):
        return result
    for owner in response.get("objects", []):
        for row in owner.get("beliefs", []):
            row.setdefault("decision", "current")
            if row.get("decision") == "unaffected":
                state_defaults: dict[str, Any] = {
                    "stable_question": None,
                    "current_answer": None,
                    "inherit_prior_support": False,
                    "admission_path": None,
                    "consequence": None,
                    "basis_evidence_handles": [],
                    "contextual_objects": [],
                }
            elif row.get("belief") is None:
                state_defaults = {"belief": None, "inherit_prior_support": False}
            elif "current_answer" not in row:
                state_defaults = {
                    "stable_question": None,
                    "current_answer": None,
                    "inherit_prior_support": False,
                    "admission_path": None,
                    "consequence": None,
                    "contextual_objects": [],
                }
            else:
                state_defaults = {"stable_question": None}
            for name, value in state_defaults.items():
                row.setdefault(name, value)
            _unique_references(row, "contextual_objects", "basis_evidence_handles")
    for goal in response.get("goal_updates", []):
        operation = goal.get("operation")
        if operation == "add":
            goal_defaults: dict[str, Any] = {
                "goal": None,
                "inherit_prior_support": False,
                "close_reason": None,
            }
        elif operation == "revise":
            goal_defaults = {"owner": None, "close_reason": None}
        elif operation in {"close", "reopen"}:
            goal_defaults = {
                "owner": None,
                "desired_state": None,
                "grounded_objects": [],
                "contextual_objects": [],
                "inherit_prior_support": True,
            }
            if operation == "reopen":
                goal_defaults["close_reason"] = None
        else:
            continue
        for name, value in goal_defaults.items():
            goal.setdefault(name, value)
        _unique_references(goal, "grounded_objects", "contextual_objects", "basis_evidence")
    return result
