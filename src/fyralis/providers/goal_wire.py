"""Goal sibling wire helpers; one existing reconciliation conversation owns generation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.semantic_loop import (
    MAX_GOAL_QUERIES_PER_CALL,
    GoalLookupCall,
    GoalRejection,
    GoalRejectionIssue,
    GoalUpdateCall,
    goal_digest,
)

if TYPE_CHECKING:
    from fyralis.semantic_loop import BeliefReconciliationRequest, SemanticTurnRequest

GUIDANCE = """
GOALS AND PROPOSED PURSUITS (goal-v1)
A Goal is a material intended outcome, capability or artifact pursued by an identifiable entity.
Its owner is that pursuing entity, which can be a company; owner does not mean an assigned person.
A company background Goal needs no individual assignee, active project, deadline or repeated
activity. Finite projects can be Goals when their resulting outcome matters beyond an incidental
action. Distinguish that outcome from its immediate steps. When Evidence supports that pursuit,
propose a Goal, even if a State entry also reports the plan. A Goal is never Evidence or
permission to execute actions.
State retains independent forecasts, customer promises, current readiness, constraints and actual
outcomes. An intended future readiness or reliability outcome can be a Goal when a grounded owner
is working toward it; planning or hardening toward that outcome is not merely routine activity.
Keep absent authorization, absent observation and explicit nonoccurrence separate. "Launch is not
approved" establishes missing permission, not that no launch occurred. "No launch is recorded"
establishes missing observation, not nonoccurrence. Assert that an event did not occur only when
Evidence establishes that claim; a Goal or approval condition cannot supply the missing fact.
Shared Evidence may support both when their meanings differ. A changed target never silently
changes a customer commitment. Progress updates State; changed intent revises the same Goal.
Use standing=declared only for explicit owner commitment supported by Evidence. Use
standing=inferred for supported tentative or background intent to pursue an outcome, such as
developing a product, integration or useful artifact, or making a system ready and reliable for a
future milestone. Preserve tentative scope and uncertainty;
actively pursuing distribution partners or building a focused ecosystem for a continuing product
can also be a future outcome. Use the issued configured company for supported company intent even
without an exact company-name occurrence binding. Other organizations require their resolved
identity. Context availability or an email domain alone does not establish company intent.
an inferred Goal is a proposal, never accepted intent or execution authority. An unowned idea,
forecast, completed fact, incidental action or possibility raised for someone else is State only.
Issue a grounded owner; do not guess an unidentified owner or invent desired outcomes from noise.
Explain the supporting evidence and material uncertainty in reason and desired_state. Repeated
activity alone is not sufficient without evidence of an intended outcome.
Keep desired_state about the future outcome. Put current implementation status and other context
in State or reason unless they actually qualify the desired outcome.
PURSUITS BEFORE STAGING
Read the trigger Evidence for material intended outcomes and pursuing entities. Compare a supported
pursuit with the Goal catalog, not with State. If both are supported
and no equivalent Goal exists, propose a grounded goal_update. A target already recorded in State
is not an existing Goal and is not a reason to omit it. The current direct schema omits per-source
Goal assessments, explanatory no-Goal rows and no-change lists. The host separately audits trigger
Evidence that was not cited by a published State or Goal operation.
Use inferred standing when the supported pursuit is an interpretation rather than an established
owner declaration. A named person's described effort can support that person's proposed pursuit;
it does not establish that person's authority to execute or commit the whole company. Company
intent may support a company Goal without identifying the person responsible for delivery.
Use inferred standing when that intent is interpreted. Do not assign a Goal
to a transcript/document merely because it contains the discussion. If ownership is materially
unresolved, use available identity/Search tools or omit the proposal rather than guessing.
Routine activity alone does not establish an intended outcome. Do not manufacture Goals or
explain the absence of a Goal for each source.
A request to use a machine or run a test can be an immediate action, even when phrased as "I want
to". A finite migration or implementation project can have a material lasting outcome; do not
discard that outcome because its implementation happens once. Require supported intent and scope.
Retain supported scope, timing and uncertainty; never convert a tentative target into a guarantee.
Preserve standing on REVISE/CLOSE/REOPEN; never promote an inferred Goal to declared automatically.
State retains independent forecasts, reported targets and uncertainty even when proposing a Goal.

Use lowercase operation literals: add, revise, close, reopen. The uppercase labels below explain
their meaning; they are not wire values.
ADD names an issued owner and complete desired_state; reuse an issued Goal for the same pursuit.
REVISE preserves pursuit identity and supplies the complete changed desired_state and grounding.
Set owner=null on REVISE; the owner is inherited from the issued Goal. Only ADD supplies an owner.
Preserve target history through revisions; do not turn a missed deadline into achievement by
moving it. CLOSE uses achieved, abandoned, superseded, invalidated or unmet. Invalidated corrects
an erroneous Goal; it does not invent abandonment. Passing a deadline alone does not end pursuit.
A source can be visible through Search before its own intake route is processed. Before ADD or
REVISE, compare the proposed desired_state with material later visible Evidence and the State
changes proposed in this same review for its grounded Objects, even when that Evidence is not a
trigger. If a later report undermines a named opportunity, do not newly present that opportunity
as currently advancing from older intent alone. Keep the prior Goal unchanged, or qualify the
changed path and explain the later report in reason with visible basis Evidence grounding. A setback
does not by itself prove that the owner abandoned the wider pursuit; never CLOSE on that basis.
A maintenance Goal records intent toward an ongoing condition. A single passing measurement does
not establish that the condition was achieved or maintained across an interval.
REOPEN restores the same supported pursuit after correction. CLOSE and REOPEN must set owner=null,
desired_state=null, grounded_objects=[], contextual_objects=[],
and inherit_prior_support=true; copy only the issued Goal
handle, not its existing owner or grounding. CLOSE requires close_reason; REOPEN sets it to null.
REVISE uses inherit_prior_support when earlier Evidence still establishes the meaning.
Every update cites visible basis_evidence. Unchanged Goals
need no update. A partial Goal catalog cannot establish absence. Compare an ADD with the Goals
already visible for its owner. If the source or visible memory points to an earlier version of
the same pursuit, use lookup_goals with the issued owner before deciding ADD versus REVISE.
Catalog incompleteness alone is not a reason to read every owner. Issued objects can narrow
discovery when recovering an omitted pursuit. Page a catalog with lookup_goals;
use goal with its issued handle to read target history. Copy only returned opaque cursors and
continue with {cursor:<returned token>} only. The host retains the original scope and page size.
Search discovers supporting original Evidence;
Goal lookup supplies orientation and cannot itself support factual claims or authority.
Lookup pages contain ordered Goal handles in goals/history, preserving page membership and cursors.
Definitions appear once in goals or goal_lookup_definitions; handles distinguish versions.
A history-only definition is orientation and never authorizes mutation of that historical version.
Choose the issued Goal owner from the full available context. Cite issued Evidence supporting
the intended outcome; that item need not carry an exact occurrence binding or author link to
the owner. The citation does not establish intent automatically. An additional
grounded_objects handle
may name an issued Object whose participation is part of the supported desired outcome even if
the cited Evidence has no explicit identity binding for that Object. contextual_objects may name
issued visible participants relevant to understanding the pursuit but not part of its desired
outcome. Neither kind of participant link grants ownership, authorship or a source occurrence.
Preserve uncertainty in desired_state or reason.
Goal orientation shows currently issued participant handles; omitted participant
handles do not erase an existing Goal's outcome or its canonical grounding.
grounded_objects contains the owner and any other Object whose future state or participation is
part of the desired outcome. Do not add a speaker merely because that person reported the pursuit;
the Evidence citation and reason retain attribution. For an organization pursuing distribution
partners, the organization alone is enough unless a particular partner's participation is itself
part of the desired outcome. Avoid adding an unidentified possible partner.
Use only issued Goal handles and Object/Evidence handles, never IDs or
versions. Goal proposals staged with State remain frozen through State amendments; do not
regenerate them at terminal finalization.
"""


def _lookup_variants(object_ref: dict[str, Any], goal_ref: dict[str, Any]) -> list[dict[str, Any]]:
    limit = {"type": "integer", "minimum": 1, "maximum": 32}
    objects = {"type": "array", "items": object_ref, "maxItems": 8, "uniqueItems": True}
    return [
        {
            "type": "object",
            "properties": {"owner": object_ref, "objects": objects, "limit": limit},
            "required": ["owner"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "owner": {"anyOf": [object_ref, {"type": "null"}]},
                "objects": {**objects, "minItems": 1},
                "limit": limit,
            },
            "required": ["objects"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {"goal": goal_ref, "limit": limit},
            "required": ["goal"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {"cursor": {"type": "string", "minLength": 1, "maxLength": 128}},
            "required": ["cursor"],
            "additionalProperties": False,
        },
    ]


def lookup_schema(request: BeliefReconciliationRequest) -> dict[str, Any]:
    objects = [item.object.token for item in request.object_catalog]
    goals = [item.handle.token for item in request.goals]
    variants = _lookup_variants(
        {"type": "string", "enum": objects}, {"type": "string", "enum": goals}
    )
    selected = [*(variants[:2] if objects else []), *(variants[2:3] if goals else []), variants[3]]
    for variant in selected:
        variant["required"] = list(variant["properties"])
    return {"anyOf": selected}


def native_lookup_schema(batch_enabled: bool) -> dict[str, Any]:
    """Fresh catalog, history and continuation are distinct model-facing operations."""
    reference = {"type": "string", "minLength": 1}
    variants = _lookup_variants(reference, reference)
    # The canonical store treats owner and objects as a union. Native callers
    # choose one scope so a focused Object read cannot silently become broad.
    variants[0]["properties"].pop("objects")
    variants[1]["properties"].pop("owner")
    single = {"anyOf": variants}
    if not batch_enabled:
        return single
    return {
        "anyOf": [
            *single["anyOf"],
            {
                "type": "object",
                "properties": {
                    "queries": {
                        "type": "array",
                        "items": single,
                        "minItems": 1,
                        "maxItems": MAX_GOAL_QUERIES_PER_CALL,
                    }
                },
                "required": ["queries"],
                "additionalProperties": False,
            },
        ]
    }


def parse_lookup(request: BeliefReconciliationRequest, raw: object) -> GoalLookupCall:
    if not isinstance(raw, dict) or set(raw) - {"owner", "objects", "goal", "cursor", "limit"}:
        raise ValueError("Goal lookup has unknown fields")
    if raw.get("cursor") is not None:
        # Continuation is a distinct operation. Its saved query owns all filters.
        return GoalLookupCall(cursor=raw["cursor"])
    objects = {item.object.token: item.object for item in request.object_catalog}
    goals = {item.handle.token: item.handle for item in request.goals}

    def issued(value: Any, catalog: dict[str, Any], field: str) -> Any:
        if not isinstance(value, str) or value not in catalog:
            raise ValueError(
                f"/{field}: use a currently issued {'Goal' if field == 'goal' else 'Object'} handle"
            )
        return catalog[value]

    raw_objects = raw.get("objects", ())
    if not isinstance(raw_objects, (list, tuple)):
        raise ValueError("/objects: supply an array of issued Object handles")
    return GoalLookupCall(
        owner=None if raw.get("owner") is None else issued(raw["owner"], objects, "owner"),
        objects=tuple(issued(item, objects, f"objects/{i}") for i, item in enumerate(raw_objects)),
        goal=None if raw.get("goal") is None else issued(raw["goal"], goals, "goal"),
        cursor=raw.get("cursor"),
        limit=raw.get("limit", 16),
    )


def parse_lookup_payload(request: BeliefReconciliationRequest, raw: object) -> dict[str, Any]:
    """Bind every independent lookup before invoking the host or recording any receipt."""
    if isinstance(raw, dict) and "queries" in raw:
        if set(raw) != {"queries"}:
            raise ValueError("Goal lookup batch has unknown fields")
        queries = raw["queries"]
        if not isinstance(queries, list) or not 1 <= len(queries) <= MAX_GOAL_QUERIES_PER_CALL:
            raise ValueError(f"Goal lookup batch requires 1..{MAX_GOAL_QUERIES_PER_CALL} queries")
        calls_list = []
        for index, item in enumerate(queries):
            try:
                calls_list.append(parse_lookup(request, item))
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f"/queries/{index}: {error}") from error
        calls = tuple(calls_list)
        return {"queries": [call.model_dump(mode="json") for call in calls]}
    return parse_lookup(request, raw).model_dump(mode="json")


def _token(value: Any) -> str:
    return str(value["token"] if isinstance(value, dict) else value)


def _definition(value: dict[str, Any]) -> dict[str, Any]:
    result = dict(value)
    for name in ("handle", "owner"):
        if name in result:
            result[name] = _token(result[name])
    for name in ("grounded_objects", "contextual_objects", "basis_evidence"):
        if name in result:
            result[name] = [_token(item) for item in result[name]]
    return result


def lookup_result(result: dict[str, Any]) -> dict[str, Any]:
    """Page membership references unique definitions delivered in the context delta."""
    if "results" in result:
        return {**result, "results": [lookup_result(page) for page in result["results"]]}
    return {
        **result,
        **{
            field: [_token(item["handle"]) if isinstance(item, dict) else item for item in items]
            for field in ("goals", "history")
            if isinstance(items := result.get(field), list)
        },
    }


def context(request: BeliefReconciliationRequest | SemanticTurnRequest) -> dict[str, object]:
    goals = [_definition(item.model_dump(mode="json")) for item in request.goals]
    known = {item["handle"] for item in goals}
    lookup_definitions: dict[str, dict[str, Any]] = {}
    for page in request.goal_lookup_results:
        for field in ("goals", "history"):
            for value in page.get(field, []):
                if isinstance(value, dict):
                    definition = _definition(value)
                    if definition["handle"] not in known:
                        lookup_definitions[definition["handle"]] = definition
    return {
        "goal_contract_version": "goal-v1",
        "goal_catalog_complete": request.goal_catalog_complete,
        **(
            {"goal_lookup_results": [lookup_result(page) for page in request.goal_lookup_results]}
            if request.goal_lookup_results
            else {}
        ),
        "goals": goals,
        **(
            {"goal_lookup_definitions": list(lookup_definitions.values())}
            if lookup_definitions
            else {}
        ),
    }


def schema(
    request: BeliefReconciliationRequest,
    *,
    dynamic: bool,
    contextual_participants: bool = False,
) -> dict[str, Any]:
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
            "standing": {"type": "string", "enum": ["declared", "inferred"]},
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
        if contextual_participants:
            fields["contextual_objects"] = {"type": "array", "items": objects, "maxItems": 32}
        if operation == "add":
            fields["inherit_prior_support"]["const"] = False
        if operation in {"close", "reopen"}:
            fields["inherit_prior_support"]["const"] = True
            fields["grounded_objects"]["maxItems"] = 0
            if contextual_participants:
                fields["contextual_objects"]["maxItems"] = 0
        variants.append(
            {
                "type": "object",
                "additionalProperties": False,
                "properties": fields,
                "required": list(fields),
            }
        )
    return {"type": "array", "items": {"anyOf": variants}, "maxItems": 16}


def assessment_schema(request: BeliefReconciliationRequest, *, dynamic: bool) -> dict[str, Any]:
    triggers = [item.token for item in request.trigger_evidence_handles]
    goals = [item.handle.token for item in request.goals if item.status == "active"]
    goal = (
        {"type": "string", "minLength": 1}
        if dynamic
        else {"type": "string", "enum": goals}
        if goals
        else {"type": "null"}
    )
    return {
        "type": "array",
        "minItems": len(triggers),
        "maxItems": len(triggers),
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["evidence", "disposition", "existing_goal", "reason"],
            "properties": {
                "evidence": {"type": "string", "pattern": r"^h_[a-zA-Z0-9_-]+$"}
                if dynamic
                else {"type": "string", "enum": triggers},
                "disposition": {"type": "string", "enum": ["update", "covered", "none"]},
                "existing_goal": {"anyOf": [goal, {"type": "null"}]},
                "reason": {"type": "string", "minLength": 1, "maxLength": 1000},
            },
        },
    }


def parse_assessed(
    request: BeliefReconciliationRequest, raw: object, assessments: object
) -> tuple[tuple[GoalUpdateCall, ...], GoalRejection | None]:
    """Require observable pursuit review without granting it independent write authority."""
    calls, rejection = parse(request, raw)
    if rejection is not None:
        return calls, rejection
    path = "/response/goal_assessments"
    try:
        if not isinstance(assessments, list):
            raise ValueError("Goal assessments must be an array")
        triggers = {item.token for item in request.trigger_evidence_handles}
        active = {item.handle.token for item in request.goals if item.status == "active"}
        updated = {handle.token for call in calls for handle in call.basis_evidence}
        seen: set[str] = set()
        for index, row in enumerate(assessments):
            path = f"/response/goal_assessments/{index}"
            if not isinstance(row, dict) or set(row) != {
                "evidence",
                "disposition",
                "existing_goal",
                "reason",
            }:
                raise ValueError("Goal assessment requires its complete shape")
            evidence, disposition, goal = row["evidence"], row["disposition"], row["existing_goal"]
            if not isinstance(evidence, str) or evidence not in triggers or evidence in seen:
                raise ValueError("Goal assessments must cover each trigger once")
            seen.add(evidence)
            if (
                not isinstance(row["reason"], str)
                or not row["reason"].strip()
                or len(row["reason"]) > 1000
            ):
                raise ValueError("Goal assessment requires a bounded reason")
            if disposition not in {"update", "covered", "none"}:
                raise ValueError("Unknown Goal assessment disposition")
            if (disposition == "update") != (evidence in updated):
                raise ValueError("Goal assessment disagrees with proposed operations")
            if disposition == "covered":
                if not isinstance(goal, str) or goal not in active:
                    raise ValueError("Goal coverage requires an issued active Goal")
            elif goal is not None:
                raise ValueError("Only covered assessments name an existing Goal")
        if seen != triggers:
            raise ValueError("Goal assessments must cover every trigger")
    except (ValueError, TypeError, KeyError) as error:
        return (), GoalRejection(
            error_code="goal_assessment_invalid",
            proposal_digest=goal_digest([raw, assessments]),
            issues=(
                GoalRejectionIssue(
                    path=path,
                    message=str(error),
                    next_action=(
                        "Correct the assessment to agree with issued Goals and proposed operations."
                    ),
                ),
            ),
        )
    return calls, None


def _parse_optional_assessments(
    request: BeliefReconciliationRequest, response: dict[str, Any]
) -> tuple[tuple[GoalUpdateCall, ...], GoalRejection | None]:
    """Read archived assessed receipts while current direct proposals omit review rows."""
    if "goal_assessments" in response:
        return parse_assessed(request, response.get("goal_updates"), response["goal_assessments"])
    return parse(request, response.get("goal_updates"))


def parse(
    request: BeliefReconciliationRequest, raw: object
) -> tuple[tuple[GoalUpdateCall, ...], GoalRejection | None]:
    """Reject only the separable Goal branch; never reinterpret invalid State as valid."""
    path = "/response/goal_updates"
    try:
        if not isinstance(raw, list):
            raise ValueError("Goal updates must be an array")
        owners = {item.object.token: item.object for item in request.object_catalog}
        evidence = {item.handle.token: item.handle for item in request.evidence}
        goals = {item.handle.token: item.handle for item in request.goals}
        calls = []
        for index, item in enumerate(raw):
            path = f"/response/goal_updates/{index}"
            if not isinstance(item, dict):
                raise ValueError("Goal update must be an object")
            fields = dict(item)
            # A tool discriminator is host-owned and is never accepted from this wire.
            required = {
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
            }
            if set(fields) not in (required, required | {"contextual_objects"}):
                raise ValueError(
                    "Goal update requires its complete wire shape; missing fields: "
                    + ", ".join(sorted(required - set(fields)))
                    + "; unexpected fields: "
                    + ", ".join(sorted(set(fields) - required - {"contextual_objects"}))
                )
            fields.setdefault("contextual_objects", [])
            for key, issued in (("owner", owners), ("goal", goals)):
                if fields.get(key) is not None:
                    path = f"/response/goal_updates/{index}/{key}"
                    if not isinstance(fields[key], str) or fields[key] not in issued:
                        raise ValueError("Use a currently issued handle for this field")
                    fields[key] = issued[fields[key]]
            for key, issued in (
                ("grounded_objects", owners),
                ("contextual_objects", owners),
                ("basis_evidence", evidence),
            ):
                path = f"/response/goal_updates/{index}/{key}"
                value = fields[key]
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise ValueError("Goal references must be arrays of issued handles")
                if any(token not in issued for token in value):
                    raise ValueError("Use only currently issued handles in this reference array")
                fields[key] = tuple(issued[token] for token in value)
            path = f"/response/goal_updates/{index}"
            calls.append(GoalUpdateCall.model_validate(fields))
        return tuple(calls), None
    except (ValidationError, ValueError, TypeError, KeyError) as error:
        issues = (
            tuple(
                GoalRejectionIssue(
                    path=path + "/" + "/".join(str(x) for x in issue["loc"]),
                    message=issue["msg"],
                    next_action=(
                        "Correct this Goal field according to the stated constraint; "
                        "preserve other rows."
                    ),
                )
                for issue in error.errors(include_input=False, include_context=False)
            )
            if isinstance(error, ValidationError)
            else (
                GoalRejectionIssue(
                    path=path,
                    message=str(error),
                    next_action=(
                        "Correct this Goal field; use the issued catalog and preserve other rows."
                    ),
                ),
            )
        )
        return (), GoalRejection(
            error_code="goal_proposal_invalid",
            proposal_digest=goal_digest(raw),
            issues=issues,
        )
