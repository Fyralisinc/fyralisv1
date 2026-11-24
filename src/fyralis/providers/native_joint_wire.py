"""Compact model-facing native wire with deterministic expansion to canonical input.

Only operation-fixed structure is omitted. Answers, identity judgments, support,
Goal meaning and explanations required by current admission stay model-authored.
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from typing import Any


def referenced_strings(value: Any) -> Iterator[str]:
    """Exact strings for intersecting an already-authorized catalog, never authority."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from referenced_strings(child)
    elif isinstance(value, (tuple, list)):
        for child in value:
            yield from referenced_strings(child)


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
    # The shared host already defines omitted identity work as an exact no-op.
    # Advertise that supported default instead of making the tool contradict it.
    if "identity_batch" in result.get("required", []):
        result["required"].remove("identity_batch")
    definitions = result["$defs"]
    identity_batch = result["properties"]["identity_batch"]
    for branch in identity_batch.get("anyOf", []):
        if "finish" in branch.get("properties", {}):
            branch["properties"].pop("finish")
            branch["required"].remove("finish")
    source = definitions["IdentityWireSourceDecisions"]
    source["required"].remove("withdrawal_reason")
    mention = definitions["IdentityWireMention"]
    mention["properties"].pop("quote")  # Passage mode fixes this to null.
    mention["properties"].pop("occurrence")  # Host resolves the selected mention choice.
    # A unique occurrence is a host-resolved default. A repeated name still
    # requires an explicit issued choice; omitting it never picks a referent.
    mention["properties"]["choice"] = {"type": "string", "minLength": 1}
    mention["required"] = ["text", "passage"]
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
        variant = _object(fields)
        # Additional support and author-fallback intent remain explicit when
        # selected. Their canonical empty/false defaults require no authored
        # scaffolding on every ordinary decision.
        for name in ("support", "author_fallback"):
            variant["required"].remove(name)
        if action == "create":
            # Omission retains the canonical empty default for existing compact
            # callers; a namesake distinction is a model-authored semantic choice.
            variant["properties"]["distinct_from"] = {
                **copy.deepcopy(old_identity["distinct_from"]),
                "description": "Issued source-specific candidate selectors or earlier local "
                "creations this new namesake is distinct from. Requires exact trigger support "
                "and a source-backed reason. Omit or use [] when no distinction is needed.",
            }
        identity_variants.append(variant)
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
    return result


def expand(proposal: dict[str, Any]) -> dict[str, Any]:
    """Fill structural defaults only; never infer meaning or support."""

    def rows(value: Any, path: str) -> Iterator[dict[str, Any]]:
        if not isinstance(value, list):
            raise ValueError(f"{path} must be an array")
        for index, row in enumerate(value):
            if not isinstance(row, dict):
                raise ValueError(f"{path}/{index} must be an object")
            yield row

    result = copy.deepcopy(proposal)
    if "response" in result:
        result.setdefault("identity_batch", None)
    identity = result.get("identity_batch")
    if isinstance(identity, dict):
        identity.setdefault("finish", True)
        for source in rows(identity.get("sources", []), "identity_batch/sources"):
            # Omission grants no withdrawal. The identity host still requires a
            # source-backed reason before removing any pending decision.
            source.setdefault("withdrawal_reason", None)
            decisions = source.get("decisions", {})
            if not isinstance(decisions, dict):
                raise ValueError("identity decisions must be an object")
            for row in rows(decisions.get("proposals", []), "identity proposals"):
                mention = row.get("mention", {})
                if not isinstance(mention, dict):
                    raise ValueError("identity mention must be an object")
                mention.setdefault("quote", None)
                mention.setdefault("occurrence", None)
                row.setdefault("distinct_from", [])
                row.setdefault("support", [])
                row.setdefault("author_fallback", False)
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
    for owner in rows(response.get("objects", []), "response/objects"):
        for row in rows(owner.get("beliefs", []), "beliefs"):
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
    for goal in rows(response.get("goal_updates", []), "response/goal_updates"):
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
