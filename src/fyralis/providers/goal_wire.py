"""Goal sibling wire helpers; one existing reconciliation conversation owns generation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.semantic_loop import GoalLookupCall, GoalRejection, GoalUpdateCall, goal_digest

if TYPE_CHECKING:
    from fyralis.semantic_loop import BeliefReconciliationRequest, SemanticTurnRequest

# Shared by ordinary reconciliation and the atomic joint source producer. Keep the
# selection decision identical even though those paths use different wire formats.
SELECTION_GUIDANCE = """
GOAL SELECTION (goal-selection-v3)
Create a Goal only when original Evidence supports a distinct pursuit worth tracking
independently: an intended result with its own purpose and scope for the pursuing entity.
Judge that at the source's actual scope and in relevant company context. Being useful,
independently implementable, long-lasting, or worded as "the goal is" does not by itself
establish a separate pursuit. Rephrasing a task as a capability does not supply missing intent.

Before ADD, distinguish the pursued result from the work that advances it. A local defect fix,
refactor, configuration change, test run or acceptance check ordinarily updates State about
the relevant work, constraint or progress. When it is a step in an issued Goal, retain that
meaning in State and reuse that Goal for actual intent or lifecycle changes. When no parent
Goal is established, retain the supported State without inventing a parent or promoting the
step merely to give it a Goal record. Ticket type, priority and parent fields are context,
not a deterministic classifier or proof of a Goal relationship.
Retain source-named parent work and the step's role in State, including when the parent has
no issued Goal handle. An unresolved parent identity does not erase that stated context.

Preserve genuine smaller engineering Goals: a bounded security decision, migration or release
can warrant independent tracking when Evidence establishes its distinct purpose and scope.
A supporting Goal can depend on or advance a larger one; independent tracking does not mean
independent execution or business-wide scale. Preserve the supported relationship and its
direction in the meaning; do not invent a relationship field absent from the active schema.
A company background pursuit needs no delivery assignee, deadline, active project or repeated
activity. Inferred standing still requires supported intent; it does not lower this selection
standard. A forecast, unowned idea or suggestion for another party alone is insufficient.
Standing describes the source's intent, not whether a model extracted it. Use declared for
explicit owner/company commitment established by the source and its authority for that claim;
an authorized speaker can report an already established commitment. Use inferred when intent
or the speaker's authority to establish that commitment remains an interpretation. Neither
background scope nor automatic extraction alone makes explicit intent inferred. Preserve
material timing uncertainty without inventing a meaning for ambiguous transcript wording.

Compare qualifying pursuits with issued Goals and use targeted Goal lookup when needed. For
current-intent comparison, request status="active" with a short source-specific query and the
relevant owner or Objects before paging the archive. Query matches desired_state text; try the
source's alternate wording or omit query when it is too narrow. Omit status to include historical
heads, use status="closed" for closed pursuits, or read an issued Goal's exact history. Filtered
completeness covers only that query/status/scope, never the whole company. A partial or filtered
view does not prove a new pursuit is absent. An equivalent pursuit reuses its identity;
State coverage alone does not replace a genuine Goal.
For ADD, use the existing reason to identify what source meaning establishes the independent
pursuit and distinguishes it from an implementation step or existing Goal. Keep desired_state
about the intended result and real constraints; preserve progress and uncertainty in State.
Missing verification evidence alone does not create an intention to perform new verification.

Before ADD, check whether the latest relevant source reports the proposed scope completed.
If it does, retain that reported completion in State; do not create a new active Goal for
the same scope just because deployment logs, measurements or acceptance proof are absent.
Separate reported completion from independent verification without turning that distinction
into unfinished intent. Only source-supported continuing or renewed pursuit can justify an
active Goal beyond the completed scope. An earlier pending optional extension remains distinct;
neither assume it completed nor turn its unresolved decision into a committed new pursuit.

For an existing misclassified step, inspect its original support and relevant context before
using CLOSE with invalidated. Preserve useful State and history; invalidation corrects the
extraction, not the company's intent. Scoped completion updates State and closes only a Goal
whose actual scope is established as achieved. A Done ticket does not settle a wider pursuit;
missing raw test logs do not undo the source's reported scoped completion. Ambiguous cases
remain unresolved rather than being closed to reach a desired catalog size.
An already-closed Goal may receive REVISE for source-supported participation or support only:
copy its exact desired_state. With inherit_prior_support=true, prior support and participants
are retained. To correct an unsupported participant or its field, set inherit_prior_support=false,
explicitly cite every prior supporting original plus the correction basis, and select the complete
remaining supported participants. The host preserves owner, standing, closure, close reason,
survivor and all prior supporting Evidence in either mode. Do not reopen completed work merely
to correct participation or revise its intended outcome through this closed-Goal metadata path.
For every participant addition, the original passage must attribute a consequential role to
that Person. A first-person action or a named request, decision, delivery or review can establish
that role. A source author reporting team progress or a passive activity report does not establish
that the author performed, requested, decided or reviewed the work. Keep the reported progress in
State and its source attribution without inventing a personal role or demanding a participant
revision from authorship alone.
grounded_objects contains the owner and any other Object whose future state or participation is
part of the desired outcome. contextual_objects contains material participants relevant to the
pursuit whose involvement is not itself part of that outcome. A requester, sponsor, reviewer or
decision maker belongs in contextual_objects unless their participation is itself part of the
desired outcome. Source reporter/author metadata alone establishes attribution, not a material
requesting or execution role. Apply this same distinction when reviewing an existing Goal.
"""

GUIDANCE = (
    SELECTION_GUIDANCE
    + """
GOALS AND PROPOSED PURSUITS (goal-v2)
A Goal is a material intended outcome, capability or artifact pursued by an identifiable entity.
Its owner is that pursuing entity, which can be a company; owner does not mean an assigned person.
A company background Goal needs no individual assignee, active project, deadline or repeated
activity. Apply GOAL SELECTION before proposing a distinct pursuit, even when a State entry
also reports the plan. A Goal is never Evidence or
permission to execute actions.
State retains independent forecasts, customer promises, current readiness, constraints and actual
outcomes. An intended future readiness or reliability outcome can be a Goal when a grounded owner
is pursuing it at an independently meaningful scope; retain its implementation steps in State.
Keep absent authorization, absent observation and explicit nonoccurrence separate. "Launch is not
approved" establishes missing permission, not that no launch occurred. "No launch is recorded"
establishes missing observation, not nonoccurrence. Assert that an event did not occur only when
Evidence establishes that claim; a Goal or approval condition cannot supply the missing fact.
Shared Evidence may support both when their meanings differ. A changed target never silently
changes a customer commitment. Progress updates State; changed intent revises the same Goal.
Apply GOAL SELECTION for standing. Supported tentative intent can include developing a product,
integration or useful artifact, or making a system ready and reliable for a future milestone.
Preserve tentative scope and uncertainty;
actively pursuing distribution partners or building a focused ecosystem for a continuing product
can also be a future outcome. Use the issued configured company for supported company intent even
without an exact company-name occurrence binding. Other organizations require their resolved
identity. Context availability or an email domain alone does not establish company intent.
An inferred Goal is a proposal, never accepted intent or execution authority. An unowned idea,
forecast, completed fact, incidental action or possibility raised for someone else is State only.
Issue a grounded owner; do not guess an unidentified owner or invent desired outcomes from noise.
Explain the supporting evidence and material uncertainty in reason and desired_state. Repeated
activity alone is not sufficient without evidence of an intended outcome.
Keep desired_state about the future outcome. Put current implementation status and other context
in State or reason unless they actually qualify the desired outcome.
PURSUITS BEFORE STAGING
Read the trigger Evidence for material intended outcomes and pursuing entities. Apply GOAL
SELECTION, then compare a qualifying pursuit with the Goal catalog, not with State. If supported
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
An issued superseded_by handle identifies the surviving pursuit after consolidation. Use that
Goal for later updates; reopen the retired duplicate only when original Evidence establishes that
the consolidation was mistaken or the source pursuit is now independently pursued.
REOPEN restores the same supported pursuit after correction. CLOSE and REOPEN must set owner=null,
desired_state=null, grounded_objects=[], contextual_objects=[],
and inherit_prior_support=true; copy only the issued Goal
handle, not its existing owner or grounding. CLOSE requires close_reason; REOPEN sets it to null.
REVISE uses inherit_prior_support when earlier Evidence still establishes the meaning.
Inherited support also retains the prior grounded and contextual participants. To replace earlier
support or remove an obsolete participant, revise with inherit_prior_support=false and explicitly
select the remaining supported references. Follow the shared grounded/contextual distinction.
A newly established or previously omitted material participant warrants REVISE even if the
intended outcome is unchanged. Reuse the same Goal and preserve its company owner, outcome and
standing; cite the participation Evidence, retain valid prior support, and explain the person's
role and scope in reason. Do not create a second pursuit or defer this link to a personal view.
Every update cites visible basis_evidence. Unchanged Goals
need no update. A partial Goal catalog cannot establish absence. Compare an ADD with the Goals
already visible for its owner. If the source or visible memory points to an earlier version of
the same pursuit, use lookup_goals with the issued owner before deciding ADD versus REVISE.
Catalog incompleteness alone is not a reason to read every owner. Issued objects can narrow
discovery when recovering an omitted pursuit. Page a catalog with lookup_goals;
use goal with its issued handle to read target history. Copy only returned opaque cursors and
send only the cursor; the host restores its saved scope and page size.
Search discovers supporting original Evidence;
Goal lookup supplies orientation and cannot itself support factual claims or authority.
The configured company's issued owner handle may represent source-supported company intent
without an occurrence binding; this does not establish intent automatically. Every other owner
must appear among the cited basis_evidence bound_object_handles or author_object_handle;
inherited prior Goal support may also ground a revision. An additional grounded_objects handle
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
)


def lookup_schema(request: BeliefReconciliationRequest) -> dict[str, Any]:
    objects = [item.object.token for item in request.object_catalog]
    goals = [item.handle.token for item in request.goals]

    def ref(tokens: list[str]) -> dict[str, Any]:
        return {"type": "string", "enum": tokens} if tokens else {"type": "null"}

    fields = {
        "owner": {"anyOf": [ref(objects), {"type": "null"}]},
        "objects": {"type": "array", "items": ref(objects), "uniqueItems": True},
        "goal": {"anyOf": [ref(goals), {"type": "null"}]},
        "cursor": {
            "anyOf": [{"type": "string", "minLength": 1, "maxLength": 128}, {"type": "null"}]
        },
        "limit": {"type": "integer", "minimum": 1, "maximum": 32},
        "query": {"type": "string", "maxLength": 512},
        "status": {"anyOf": [{"type": "string", "enum": ["active", "closed"]}, {"type": "null"}]},
    }
    return {
        "type": "object",
        "properties": fields,
        "required": ["owner", "objects", "goal", "cursor", "limit"],
        "additionalProperties": False,
    }


def parse_lookup(request: BeliefReconciliationRequest, raw: object) -> GoalLookupCall:
    if not isinstance(raw, dict) or set(raw) - {
        "owner",
        "objects",
        "goal",
        "cursor",
        "limit",
        "query",
        "status",
    }:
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
        query=raw.get("query", ""),
        status=raw.get("status"),
    )


def parse_lookup_payload(request: BeliefReconciliationRequest, raw: object) -> dict[str, Any]:
    """Bind every independent lookup before invoking the host or recording any receipt."""
    if isinstance(raw, dict) and "queries" in raw:
        if set(raw) != {"queries"}:
            raise ValueError("Goal lookup batch has unknown fields")
        queries = raw["queries"]
        if not isinstance(queries, list) or not queries:
            raise ValueError("Goal lookup batch requires at least one query")
        calls_list = []
        for index, item in enumerate(queries):
            try:
                calls_list.append(parse_lookup(request, item))
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError(f"/queries/{index}: {error}") from error
        calls = tuple(calls_list)
        return {"queries": [call.model_dump(mode="json") for call in calls]}
    return parse_lookup(request, raw).model_dump(mode="json")


def context(request: BeliefReconciliationRequest | SemanticTurnRequest) -> dict[str, object]:
    return {
        "goal_contract_version": "goal-v2",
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
                **({"superseded_by": item.superseded_by.token} if item.superseded_by else {}),
                "grounded_objects": [handle.token for handle in item.grounded_objects],
                "contextual_objects": [handle.token for handle in item.contextual_objects],
                "basis_evidence": [handle.token for handle in item.basis_evidence],
            }
            for item in request.goals
        ],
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
    try:
        if not isinstance(assessments, list):
            raise ValueError("Goal assessments must be an array")
        triggers = {item.token for item in request.trigger_evidence_handles}
        active = {item.handle.token for item in request.goals if item.status == "active"}
        updated = {handle.token for call in calls for handle in call.basis_evidence}
        seen: set[str] = set()
        for row in assessments:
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
    except (ValueError, TypeError, KeyError):
        return (), GoalRejection(
            error_code="goal_assessment_invalid", proposal_digest=goal_digest([raw, assessments])
        )
    return calls, None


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
                raise ValueError("Goal update requires its complete wire shape")
            fields.setdefault("contextual_objects", [])
            for key, issued in (("owner", owners), ("goal", goals)):
                if fields.get(key) is not None:
                    fields[key] = issued[fields[key]]
            for key, issued in (
                ("grounded_objects", owners),
                ("contextual_objects", owners),
                ("basis_evidence", evidence),
            ):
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
