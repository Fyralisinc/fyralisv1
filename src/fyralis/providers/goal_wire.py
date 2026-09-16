"""Goal sibling wire helpers; one existing reconciliation conversation owns generation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.semantic_loop import GoalLookupCall, GoalRejection, GoalUpdateCall, goal_digest

if TYPE_CHECKING:
    from fyralis.semantic_loop import BeliefReconciliationRequest, SemanticTurnRequest

GUIDANCE = """
DECLARED GOALS (goal-v1)
A Goal is a named owner's continuing pursuit, never Evidence or permission to execute actions.
State retains independent forecasts, customer promises, readiness, constraints and actual outcomes.
Keep absent authorization, absent observation and explicit nonoccurrence separate. "Launch is not
approved" establishes missing permission, not that no launch occurred. "No launch is recorded"
establishes missing observation, not nonoccurrence. Assert that an event did not occur only when
Evidence establishes that claim; a Goal or approval condition cannot supply the missing fact.
Shared Evidence may support both when their meanings differ. A changed target never silently
changes a customer commitment. Progress updates State; changed intent revises the same Goal.
Use goal_updates only for supported declared intent and actual lifecycle changes. Attribute the
owner from the declaration and its authority, not merely its author or a mentioned organization.
Repeated activity alone does not establish company intent. Keep ambiguous attributed intent in
State; inferred Goals are not admitted in this release.
ADD names an issued owner and complete desired_state; reuse an issued Goal for the same pursuit.
REVISE preserves pursuit identity and supplies the complete changed desired_state and grounding.
Preserve target history through revisions; do not turn a missed deadline into achievement by
moving it. CLOSE uses achieved, abandoned, superseded, invalidated or unmet. Invalidated corrects
an erroneous Goal; it does not invent abandonment. Passing a deadline alone does not end pursuit.
A maintenance goal requires support for its complete interval, not a single passing measurement.
REOPEN restores the same supported pursuit after correction. CLOSE and REOPEN must set owner=null,
desired_state=null, grounded_objects=[], and inherit_prior_support=true; copy only the issued Goal
handle, not its existing owner or grounding. CLOSE requires close_reason; REOPEN sets it to null.
REVISE uses inherit_prior_support when earlier Evidence still establishes the meaning.
Every update cites visible basis_evidence including current trigger Evidence. Unchanged Goals
need no update. Goal support accounts for its trigger; no_change applies only when neither State
nor Goal changes. A partial Goal catalog cannot establish absence. Before ADD with incomplete
coverage, use lookup_goals with the issued owner to finish that owner's catalog; issued objects
can narrow discovery when recovering an omitted pursuit. Page an omitted catalog with lookup_goals;
use goal with its issued handle to read target history. Copy only returned opaque cursors and
preserve the exact lookup scope while paging. Search discovers supporting original Evidence;
Goal lookup supplies orientation and cannot itself support factual claims or authority.
Use only issued Goal handles and Object/Evidence handles, never IDs or
versions. Goal proposals staged with State remain frozen through State amendments; do not
regenerate them at terminal finalization.
"""


def lookup_schema(request: BeliefReconciliationRequest) -> dict[str, Any]:
    objects = [item.object.token for item in request.object_catalog]
    goals = [item.handle.token for item in request.goals]

    def ref(tokens: list[str]) -> dict[str, Any]:
        return {"type": "string", "enum": tokens} if tokens else {"type": "null"}

    fields = {
        "owner": {"anyOf": [ref(objects), {"type": "null"}]},
        "objects": {"type": "array", "items": ref(objects), "maxItems": 8},
        "goal": {"anyOf": [ref(goals), {"type": "null"}]},
        "cursor": {
            "anyOf": [{"type": "string", "minLength": 1, "maxLength": 128}, {"type": "null"}]
        },
        "limit": {"type": "integer", "minimum": 1, "maximum": 32},
    }
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def parse_lookup(request: BeliefReconciliationRequest, raw: object) -> GoalLookupCall:
    if not isinstance(raw, dict) or set(raw) != {"owner", "objects", "goal", "cursor", "limit"}:
        raise ValueError("Goal lookup requires owner, objects, goal, cursor and limit")
    objects = {item.object.token: item.object for item in request.object_catalog}
    goals = {item.handle.token: item.handle for item in request.goals}
    return GoalLookupCall(
        owner=None if raw["owner"] is None else objects[raw["owner"]],
        objects=tuple(objects[item] for item in raw["objects"]),
        goal=None if raw["goal"] is None else goals[raw["goal"]],
        cursor=raw["cursor"],
        limit=raw["limit"],
    )


def context(request: BeliefReconciliationRequest | SemanticTurnRequest) -> dict[str, object]:
    return {
        "goal_contract_version": "goal-v1",
        "goal_catalog_complete": request.goal_catalog_complete,
        **(
            {"goal_lookup_results": list(request.goal_lookup_results)}
            if request.goal_lookup_results
            else {}
        ),
        "goals": [
            {
                "handle": item.handle.token,
                "owner": item.owner.token,
                "desired_state": item.desired_state,
                "standing": item.standing,
                "status": item.status,
                "close_reason": item.close_reason,
                "grounded_objects": [handle.token for handle in item.grounded_objects],
                "basis_evidence": [handle.token for handle in item.basis_evidence],
            }
            for item in request.goals
        ],
    }


def schema(request: BeliefReconciliationRequest, *, dynamic: bool) -> dict[str, Any]:
    def reference(tokens: list[str], *, goal: bool = False) -> dict[str, Any]:
        if dynamic:
            return (
                {"type": "string", "minLength": 1}
                if goal
                else {"type": "string", "pattern": r"^h_[a-zA-Z0-9_-]+$"}
            )
        return {"type": "string", "enum": tokens} if tokens else {"type": "null"}

    objects = reference([item.object.token for item in request.object_catalog])
    evidence = reference([item.handle.token for item in request.evidence])
    goals = reference([item.handle.token for item in request.goals], goal=True)
    variants = []
    for operation in ("add", "revise", "close", "reopen"):
        fields: dict[str, Any] = {
            "operation": {"type": "string", "const": operation},
            "goal": {"type": "null"} if operation == "add" else goals,
            "owner": objects if operation == "add" else {"type": "null"},
            "desired_state": {"type": "string", "minLength": 1, "maxLength": 4000}
            if operation in {"add", "revise"}
            else {"type": "null"},
            "standing": {"type": "string", "const": "declared"},
            "grounded_objects": {"type": "array", "items": objects, "maxItems": 32},
            "basis_evidence": {"type": "array", "items": evidence, "minItems": 1, "maxItems": 8},
            "inherit_prior_support": {"type": "boolean"},
            "close_reason": {
                "type": "string",
                "enum": ["achieved", "abandoned", "superseded", "invalidated", "unmet"],
            }
            if operation == "close"
            else {"type": "null"},
            "reason": {"type": "string", "minLength": 1, "maxLength": 1000},
        }
        if operation == "add":
            fields["inherit_prior_support"]["const"] = False
        if operation in {"close", "reopen"}:
            fields["inherit_prior_support"]["const"] = True
            fields["grounded_objects"]["maxItems"] = 0
        variants.append(
            {
                "type": "object",
                "additionalProperties": False,
                "properties": fields,
                "required": list(fields),
            }
        )
    return {"type": "array", "items": {"anyOf": variants}, "maxItems": 16}


def parse(
    request: BeliefReconciliationRequest, raw: object
) -> tuple[tuple[GoalUpdateCall, ...], GoalRejection | None]:
    """Reject only the separable Goal branch; never reinterpret invalid State as valid."""
    try:
        if not isinstance(raw, list):
            raise ValueError("Goal updates must be an array")
        owners = {item.object.token: item.object for item in request.object_catalog}
        evidence = {item.handle.token: item.handle for item in request.evidence}
        goals = {item.handle.token: item.handle for item in request.goals}
        calls = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("Goal update must be an object")
            fields = dict(item)
            # A tool discriminator is host-owned and is never accepted from this wire.
            if set(fields) != {
                "operation",
                "goal",
                "owner",
                "desired_state",
                "standing",
                "grounded_objects",
                "basis_evidence",
                "inherit_prior_support",
                "close_reason",
                "reason",
            }:
                raise ValueError("Goal update requires its complete wire shape")
            for key, issued in (("owner", owners), ("goal", goals)):
                if fields.get(key) is not None:
                    fields[key] = issued[fields[key]]
            for key, issued in (("grounded_objects", owners), ("basis_evidence", evidence)):
                value = fields[key]
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise ValueError("Goal references must be arrays of issued handles")
                fields[key] = tuple(issued[token] for token in value)
            calls.append(GoalUpdateCall.model_validate(fields))
        return tuple(calls), None
    except (ValidationError, ValueError, TypeError, KeyError):
        return (), GoalRejection(
            error_code="goal_proposal_invalid", proposal_digest=goal_digest(raw)
        )
