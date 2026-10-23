"""Retired compact-wire codec retained only for archived diagnostic scripts.

Only operation-fixed structure is filled. Missing source text, targets, support,
inheritance choices or Goals are never inferred. The active native provider uses
the full wire; this module has no active runtime consumer.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

GUIDANCE = """
COMPACT STATE FIELDS
Emit named fields for the chosen operation only. State current/new: decision, stable_question,
current_answer, basis_evidence_handles. State current/existing: decision, belief, current_answer,
inherit_prior_support, basis_evidence_handles; null current_answer adds independent support to
the unchanged issued answer. State unaffected: decision and belief only, when review is required.
Do not emit admission_path or consequence explanations. Keep material meaning and qualifications
in the actual answer. Object rows still have object, beliefs and remove (use [] when empty).
Goal and identity fields retain their existing wire contract. A later amendment or recovered
draft uses the same State operation fields. Never shorten answers or Goals by dropping conditions.
"""


def _object(fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": fields,
        "required": list(fields),
    }


def _nonnull(schema: dict[str, Any]) -> dict[str, Any]:
    return next(v for v in schema["anyOf"] if v.get("type") != "null")


def schema(base: dict[str, Any]) -> dict[str, Any]:
    """Replace only native output choices; reuse the original bounds/references."""
    result = copy.deepcopy(base)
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
                        "decision": {"type": "string", "const": "current"},
                        "stable_question": _nonnull(old["stable_question"]),
                        "current_answer": _nonnull(old["current_answer"]),
                        "basis_evidence_handles": old["basis_evidence_handles"],
                    }
                ),
                _object(
                    {
                        "decision": {"type": "string", "const": "current"},
                        "belief": _nonnull(old["belief"]),
                        "current_answer": old["current_answer"],
                        "inherit_prior_support": old["inherit_prior_support"],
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
    return result


def expand_identity(value: Any) -> Any:
    """Typed identity validation still rejects invalid actions, anchors and fields."""
    default: Any
    result = copy.deepcopy(value)
    if not isinstance(result, dict):
        return result
    result.setdefault("finish", True)
    for source in result.get("sources", []) if isinstance(result.get("sources"), list) else []:
        if not isinstance(source, dict):
            continue
        source.setdefault("withdrawal_reason", None)
        decisions = source.get("decisions", {})
        if not isinstance(decisions, dict):
            continue
        for proposal in decisions.get("proposals", []):
            if not isinstance(proposal, dict):
                continue
            # These are the domain model's existing structural defaults. Meaningful
            # fields required by the selected action are checked by identity binding.
            for key, default in {
                "targets": [],
                "local_id": None,
                "name": None,
                "kind": None,
                "support": [],
                "author_fallback": False,
            }.items():
                proposal.setdefault(key, default)
            mention = proposal.get("mention")
            if isinstance(mention, dict):
                mention.setdefault("quote", None)
                mention.setdefault("occurrence", None)
    return result


def expand(value: dict[str, Any]) -> dict[str, Any]:
    default: Any
    defaults: dict[str, Any]
    result = copy.deepcopy(value)
    if "identity_batch" in result:
        result["identity_batch"] = expand_identity(result["identity_batch"])
    response = result.get("response")
    if not isinstance(response, dict):
        return result
    for owner in response.get("objects", []) if isinstance(response.get("objects"), list) else []:
        if not isinstance(owner, dict):
            continue
        for row in owner.get("beliefs", []) if isinstance(owner.get("beliefs"), list) else []:
            if not isinstance(row, dict):
                continue
            row.setdefault("admission_path", None)
            row.setdefault("consequence", None)
            if row.get("decision") == "unaffected":
                for key, default in {
                    "stable_question": None,
                    "current_answer": None,
                    "inherit_prior_support": False,
                    "basis_evidence_handles": [],
                }.items():
                    row.setdefault(key, default)
            elif "belief" not in row or row["belief"] is None:
                row.setdefault("belief", None)
                row.setdefault("inherit_prior_support", False)
            else:
                row.setdefault("stable_question", None)
    for goal in (
        response.get("goal_updates", []) if isinstance(response.get("goal_updates"), list) else []
    ):
        if not isinstance(goal, dict):
            continue
        operation = goal.get("operation")
        if operation == "add":
            defaults = {"goal": None, "close_reason": None, "inherit_prior_support": False}
        elif operation == "revise":
            defaults = {"owner": None, "close_reason": None}
        elif operation in {"close", "reopen"}:
            defaults = {
                "owner": None,
                "desired_state": None,
                "grounded_objects": [],
                "inherit_prior_support": True,
            }
            if operation == "reopen":
                defaults["close_reason"] = None
        else:
            defaults = {}
        for key, default in defaults.items():
            goal.setdefault(key, default)
    return result


def restore_truncated_belief_refs(
    value: dict[str, Any], issued_by_owner: Mapping[str, set[str]]
) -> dict[str, Any]:
    """Restore only an unambiguous missing final character of an issued State ID."""
    result = copy.deepcopy(value)
    response = result.get("response")
    if not isinstance(response, dict):
        return result
    for owner in response.get("objects", []):
        if not isinstance(owner, dict):
            continue
        owner_token = owner.get("object")
        if not isinstance(owner_token, str):
            continue
        choices = issued_by_owner.get(owner_token, set())
        for row in owner.get("beliefs", []):
            if not isinstance(row, dict):
                continue
            token = row.get("belief")
            if not isinstance(token, str) or not token.startswith("olste_") or token in choices:
                continue
            matches = [
                issued
                for issued in choices
                if len(issued) == len(token) + 1 and issued.startswith(token)
            ]
            if len(matches) == 1:
                row["belief"] = matches[0]
    return result


def compact(
    value: dict[str, Any], *, issued_questions: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """Render internal drafts/captured diagnostics; never invent semantic values."""
    absent: dict[str, Any]
    result = copy.deepcopy(value)
    response = result.get("response", {})
    for owner in response.get("objects", []):
        for row in owner.get("beliefs", []):
            row.pop("admission_path", None)
            row.pop("consequence", None)
            if row.get("decision") == "unaffected":
                absent = {
                    "stable_question": None,
                    "current_answer": None,
                    "inherit_prior_support": False,
                    "basis_evidence_handles": [],
                }
            elif row.get("belief") is None:
                absent = {"belief": None, "inherit_prior_support": False}
            else:
                absent = {"stable_question": None}
                if issued_questions and row.get("stable_question") == issued_questions.get(
                    row["belief"]
                ):
                    row.pop("stable_question", None)
            for key, default in absent.items():
                if key in row and row[key] == default:
                    del row[key]
    return result


def prompt(value: str) -> str:
    """Retire conflicting wire prose without editing company data or semantic policy."""
    import re

    data = re.compile(
        r"(BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n.*?\n"
        r"BELIEF_RECONCILIATION_REQUEST_JSON_END|^identity_sources=[^\n]*)",
        re.DOTALL | re.MULTILINE,
    )
    pieces = data.split(value)
    replacements = {
        ("uses belief:null and its stable_question"): ("uses its stable_question and omits belief"),
        (
            "An unaffected row has null stable_question, current_answer, "
            "admission_path and consequence, false\ninherit_prior_support, and an "
            "empty basis."
        ): ("An unaffected row names only its issued belief and decision."),
        ("ADD is belief:null with decision:current;"): (
            "ADD supplies stable_question and current_answer with decision:current;"
        ),
    }
    for index in range(0, len(pieces), 2):
        text = re.sub(
            r"ADMISSION PATHS\n.*?(?=CHANGES, SUPPORT AND CLOSURE\n)",
            "MATERIAL STATE MEANING\n"
            "Preserve source-established facts, documented acts and useful source-limited "
            "reports at their\nwarranted strength. Preserve changed understanding of issued "
            "questions and distinct\nunrepresented material questions. Practices, mechanisms, "
            "explanations, decisions and\noutcomes can qualify without a new immediate action "
            "or risk. Incidental details and\nrepetitions may remain Evidence. Attribution alone "
            "does not establish usefulness or truth.\n\n",
            pieces[index],
            flags=re.DOTALL,
        )
        text = re.sub(r"STAGING FIELD CONTRACT\n[^\n]*\n[^\n]*\n", "", text)
        for old, new in replacements.items():
            text = text.replace(old, new)
        pieces[index] = text
    return "".join(pieces)
