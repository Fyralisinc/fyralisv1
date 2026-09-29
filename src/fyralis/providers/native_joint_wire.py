"""Compact model-facing native wire with deterministic expansion to canonical input.

Only operation-fixed structure is omitted. Answers, identity judgments, support,
Goal meaning and explanations required by current admission stay model-authored.
"""

from __future__ import annotations

import copy
from typing import Any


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
    mention = definitions["IdentityWireMention"]
    mention["properties"].pop("quote")  # Passage mode fixes this to null.
    mention["required"] = list(mention["properties"])
    identity = definitions["IdentityWireProposal"]
    old_identity = identity["properties"]
    identity_variants = []
    for action in ("match", "create", "ambiguous", "unresolved", "not_entity"):
        fields = {
            "action": {"type": "string", "const": action},
            "mention": old_identity["mention"],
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
        current = {"type": "string", "const": "current"}
        beliefs["items"] = {
            "anyOf": [
                _object(
                    {
                        "decision": current,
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
                        "decision": current,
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
                        "decision": current,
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
        for source in identity.get("sources", []):
            for row in source.get("decisions", {}).get("proposals", []):
                row.get("mention", {}).setdefault("quote", None)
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
