"""Strict optional Goal-gap answer branch; malformed proposals never discard the answer."""

import hashlib
import json
from copy import deepcopy
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.foundation import RunHandle
from fyralis.providers.answer_wire import current as current_answer_wire
from fyralis.providers.wire_references import IssuedReferenceError, ReferenceKind, resolve_handles
from fyralis.semantic_loop import (
    GoalGapAnswerDetails,
    GoalGapRejection,
    InvestigationLookupItem,
    goal_gap_people,
    has_current_gap_grounding,
    inquiry_review_coverage,
    rank_open_inquiries,
    reject_goal_gap,
)

if TYPE_CHECKING:
    from fyralis.semantic_loop import (
        AnswerCall,
        CapabilityRecord,
        CapabilityView,
        SemanticTurnRequest,
    )

_EXECUTION_GUIDANCE = """
GOAL_GAP_CONTRACT execution check
Return one answer with goal_gap. The host renders the title, position, achievement
and conditions as the cited answer. State verified progress and each material condition
that still changes what the assignment must do. Keep each condition to one short sentence.
Use only supplied original Evidence handles. Cite the actual observation that supports
each conclusion, keeping dates, scope, contrary facts and meaningful unknowns.
A completed Work item or an approval alone does not prove the declared outcome.
Do not convert an approved proposal into a publication or invent an additional Goal term.
Name any missing observation precisely for Next. Only answer existing issued factual
inquiries when the supplied originals resolve them. Propose a review time only when
an original establishes a consequential future boundary.
"""

_ASSESSMENT_GUIDANCE = """
answered_inquiries may settle only issued inquiry IDs whose actual question is answered by
cited originals. Explain the answer and cite its basis. Unrelated open inquiries stay open.
When NATIVE_GOAL_ASSESSMENT_CONTEXT is supplied, return achievement with status achieved,
not_achieved or undetermined, rationale and factually cited original basis_evidence.
Evaluate the declared business outcome. Completed Work proves execution, not parent benefit.
Gap conditions are revisable hypotheses, not additional owner acceptance requirements.
This answer IS the current assessment. Do not require prior final assessment or goal.verify.
Work-authored plans/reports cannot add Goal terms. Preserve real business approvals and evidence.
When the native question supplies an admitted completion basis, retain its exact digest and
each criterion's completion_key/completion_statement. Assess all criteria with original result
Evidence; preserve additional blockers and unknowns. Otherwise these completion fields are null.
"""

LEGACY_GUIDANCE = """
GOAL_GAP_CONTRACT goal-gap-v13
This is a read-only Goal gap assessment. Answer with original Evidence and honest coverage.
Include a brief for a busy founder: title is the existing desired outcome in at most 14 words
and 96 characters, never a new or expanded commitment. Name the outcome simply; put the work
stages and qualifications in the position and conditions rather than listing them in the title.
position is at most 500 characters. Aim for two complete sentences and at most 350 characters;
leave individual tickets and older background in conditions and the full answer. Finish every
sentence and word; rewrite more briefly instead of using all 500 characters or clipping the ending.
Lead with where the pursuit stands, then the most consequential remaining condition or unknown.
Preserve dates, attribution, disagreement and limitations. Do not convert a plan, promise or old
report into current achievement. Do not invent a progress percentage. Brief basis_evidence must
be original Evidence cited in the factual answer. The brief is assessed understanding, not intent.
Date factual reports from their original Evidence source_created_at/source_updated_at or an
explicit date in that source. Dates in Goal wording, State summaries or a prior assessment are
orientation and may be mistaken; do not copy them when the original source disagrees. recorded_at
is arrival time, not the report date. If the event date is uncertain, preserve that uncertainty.
Summarize the important progress and remaining gate across the whole factual answer, using the
latest relevant dated reports. Do not let one old or peripheral ticket replace the broader position.
If the answer establishes partial progress, preserve that progress and its date in the brief;
unknown overall completion does not erase known work. Cite the sources establishing that position.
The conditions branch structures up to eight material conditions that define the current distance
to the desired outcome. Give each a concise label, its evidenced current status, a short summary,
and original Evidence already cited by the factual answer. A condition may be satisfied only when
Evidence establishes that result. Missing observation is unknown, not unsatisfied or blocked.
Each condition summary should preserve relevant known progress, severity priorities and later
updates, even when full satisfaction remains unknown. Its basis must support that condition and
summary, not merely name an audit or a related ticket. Before finalizing, compare brief.position
and each condition.summary with every later dated factual segment. Carry material later progress
into the compact fields even while completion remains unknown, and cite the later source there.
Allocate the brief's limited citations to the claims actually made in its position, including
the latest material progress. Older background citations cannot support a later reported change.
Check for omitted prerequisites or disagreements as well.
For each unresolved condition, assess useful interventions for ALL materially supported people
together. Use interventions=[] when none is justified. Each intervention names an issued Person
Object, why THEIR involvement matters, a concrete proposed action and its intended effect on this
condition. This is shared goal understanding, not a personal dashboard reconstruction. A Person
need not already be a Goal participant if original Evidence establishes this specific need.
Mere mention, authorship, seniority or a CEO title is insufficient. Preserve delegation: a sponsor
is not automatically the next actor. Look for later resolution, reassignment or a delegated final
decision before recommending involvement. A satisfied condition has no intervention.
Review both the operating actor and any specifically named Person whose clarification, answer or
approval that action requires. Preserve delegated ownership; an evidenced request for a
counterpart's input can warrant that counterpart's own confirm intervention. Do not infer a
counterpart from title or merely being mentioned.
When an original report says one Person needs a choice, answer or discussion with another,
assess the input needed from each Person separately. An action assigned to the operating Person
that merely says to consult the other Person does not represent the other's input need. If later
resolution or final delegation is unconfirmed, give that required counterpart a dated confirm
intervention to establish whether their input is still needed; do not claim a present blocker.
Omit it when later evidence resolves the request or shows the operating Person can decide alone.
kind=act requires supported outstanding work where this Person can help (decide, clarify, provide
input, or unblock someone); it never grants authority to execute or send. kind=confirm means the
useful move is to confirm a consequential unknown, not a claim that work is blocked by the Person.
Do not manufacture a person to ask for every unknown. Keep historical as-of dates and uncertainty
in reason. action must say the concrete subject and, if supported, whom to coordinate with.
intended_effect explains what can move forward, not a guaranteed result. priority=now requires
evidenced urgency or a live dependency; next means a supported next step; uncertain means ordering
is not established. An old P0 mention alone does not establish urgency today. priority_reason must
explain the evidence and uncertainty. Every intervention basis must appear in a factual answer
segment supporting the Person, need and rationale. Do not turn an inferred Goal into an adopted
commitment. Retain known delegation/resolution in the answer even when no intervention remains.
The optional goal_gap branch proposes at most three material supporting inquiries; it does not
open, resolve or otherwise write anything. Do not turn every missing detail into an inquiry.
Each inquiry must explain what its answer would change, what original Evidence would resolve it,
and cite issued focus Objects and original Evidence establishing why it is needed. Existing
question_uncertainties are orientation, not factual Evidence. Review all relevant issued inquiry
IDs; reuse an equivalent unresolved inquiry instead of duplicating it. For a new inquiry explain
its concrete novelty. Use only the explicitly issued inquiry IDs, never fabricate IDs.
A target/forecast match is not readiness. Keep approval, observation and occurrence separate.
Absent approval proves neither occurrence nor nonoccurrence. Report the supported approval
status; leave whether the event happened unknown unless separate Evidence establishes it.
Absence of observation is also not proof of nonoccurrence. Do not invent causes, thresholds
or completion.
Frame scheduled future checks prospectively; do not infer their outcome or rule out a
separately evidenced earlier replacement.
Propose next_review_at only when original Evidence establishes a specific future check/date whose
arrival could materially change the gap. Include its rationale and basis Evidence. The host decides
whether to schedule it. Do not invent a polling cadence or timer merely because uncertainty exists.
If no justified future boundary exists, use null date/reason and empty review_basis_evidence.
"""


GUIDANCE = (
    LEGACY_GUIDANCE.replace("goal-gap-v13", "goal-gap-v14", 1)
    .replace(
        "Answer with original Evidence and honest coverage.",
        "Answer from qualified State with its declared version and full original support, "
        "or from directly read original Evidence. Preserve honest coverage.",
    )
    .replace(
        "Brief basis_evidence must\nbe original Evidence cited in the factual answer.",
        "Brief basis_evidence must\nbe original Evidence supporting its position.",
    )
    .replace(
        "and original Evidence already cited by the factual answer.",
        "and original Evidence supporting that summary.",
    )
    .replace(
        "Every intervention basis must appear in a factual answer\n"
        "segment supporting the Person, need and rationale.",
        "Each intervention reason must be a factual statement supported by its own basis. "
        "The host expresses that reason with its citations when they are not yet factual "
        "in the answer; do not repeat citations in unrelated prose merely to pass a guard. "
        "Keep additional facts and qualifications in the ordinary answer segments.",
    )
)
GUIDANCE += (
    "The host records the inquiry candidates delivered with this turn; omit "
    "reviewed_investigation_ids. Compare their meaning before selecting reuse or explaining "
    "novelty. Delivery is not proof that a candidate was semantically reviewed.\n"
)


def guidance(request: "SemanticTurnRequest") -> str:
    if not request.allow_goal_gap:
        return ""
    current_pursuit = request.instructions.startswith(
        "Host Goal grounding contract: goal-gap-v16.\n"
    )
    if is_execution_check(request):
        execution = _EXECUTION_GUIDANCE
        if current_pursuit:
            execution = execution.replace(
                "GOAL_GAP_CONTRACT execution check",
                "GOAL_GAP_CONTRACT goal-gap-v16 execution check",
                1,
            )
        context = request.goal_assessment_context
        assert context is not None
        if any(source.verified_lookup is not None for source in context.sources):
            execution += (
                "\nverified_work_lookups gives the executed lookup arguments for each linked original. "
                "Use those arguments with that original's result to judge what was checked. "
                "A planned query can omit values learned during Work.\n"
            )
        if context.success_criteria:
            return execution + (
                "\nReport exactly one condition per admitted success_criteria key as completion_key. "
                "Use the indicated original source and item when required. A timed condition uses "
                "when the event occurred at the source, including later-arriving evidence of that event. "
                "For an exact native write, use its recorded completion as the proven upper bound. "
                "The independent readback may arrive after that cutoff. A timed native read uses "
                "when the observation was recorded. Require an authoritative current source "
                "revision only for a criterion with requires_current_state=true. For other native "
                "read criteria, use the completed observation and its required fields at the "
                "recorded time. A null resource revision does not by itself invalidate that read. "
                "For work_proof, an original marked execution_record is not an eligible witness. "
                "Require a matching original marked native_verification for that criterion. "
                "Keep any criterion without its eligible proof unresolved. A weaker result such as "
                "Sent cannot satisfy delivery.\n"
            )
        return execution
    result = GUIDANCE if has_current_gap_grounding(request) else LEGACY_GUIDANCE
    if current_pursuit:
        result = result.replace("goal-gap-v14", "goal-gap-v16", 1)
    if request.goal_assessment_context is not None:
        result += _ASSESSMENT_GUIDANCE
    if current_answer_wire(request) and not goal_gap_people(request):
        result = result.replace(
            "Use interventions=[] when none is justified.",
            "No eligible Person choices are issued; omit interventions. "
            "The host supplies its only permitted empty value.",
        )
    if current_answer_wire(request) and capability_choices(request.capability_context):
        result += (
            " For capability_uses choose an issued GC selector and the step keys listed for "
            "that choice in the response schema. Use [] where no issued step applies. "
            "The host binds the exact capability ID and version.\n"
        )
    return result


def delivered_inquiry_review(
    request: "SemanticTurnRequest", question: object, resolution_need: object, reuse_id: object
) -> list[str]:
    """Bind delivered candidates at the proposal's scope, as canonical admission does.

    Focus affects ordering, not membership in rank_open_inquiries. Current availability,
    source access, novelty and reuse authority remain checked by the canonical writer.
    """
    if not isinstance(question, str) or not isinstance(resolution_need, str):
        raise ValueError("Inquiry question and resolution need must be text")
    delivered = tuple(
        InvestigationLookupItem(
            investigation_id=item.investigation_id,
            question=item.question,
            resolution_need=item.resolution_need,
            focus_object_ids=(),
        )
        for item in request.question_uncertainties
        if item.investigation_id is not None
    )
    candidates = rank_open_inquiries(
        delivered, "" if reuse_id else question, "" if reuse_id else resolution_need, ()
    )
    return list(
        inquiry_review_coverage(tuple(item.investigation_id for item in delivered), candidates)
    )


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


def capability_choices(
    capability_context: tuple["CapabilityView", ...],
) -> dict[str, "CapabilityRecord"]:
    """One issued selector map for the schema, display and exact native expansion."""
    return {
        "GC"
        + hashlib.sha256(
            json.dumps([view.record.capability_id, view.record.version]).encode()
        ).hexdigest()[:12]: view.record
        for view in capability_context
        if view.record.status == "active"
    }


class _UnissuedCapabilityStep(ValueError):
    code = "goal_gap_capability_or_step_not_issued"

    def __init__(self, reason: str) -> None:
        super().__init__(f"{self.code}: {reason}")


def inquiry_array_schema(
    item_schema: dict[str, Any],
    *,
    max_items: int,
    remaining: int | None,
    reuse_key: str = "reuse_investigation_id",
) -> dict[str, Any]:
    """Issue supported shape bounds; canonical admission counts mixed new/reuse rows."""
    item = deepcopy(item_schema)
    result: dict[str, Any] = {"type": "array", "maxItems": max_items, "items": item}
    if remaining == 0:
        reuse = item["properties"][reuse_key]
        if "anyOf" in reuse:
            variants = [value for value in reuse["anyOf"] if value != {"type": "null"}]
            item["properties"][reuse_key] = (
                variants[0] if len(variants) == 1 else {"anyOf": variants}
            )
    if remaining is not None:
        result["description"] = (
            f"Remaining tenant capacity for NEW inquiries: {remaining}. "
            f"At most {max_items} total rows, including reuse. "
            f"Rows with {reuse_key}=null consume new capacity; explicit existing reuse does not. "
            "Canonical admission enforces the new-row count; preserve facts and unresolved "
            "meaning when no new slot is available."
        )
    return result


def is_execution_check(request: "SemanticTurnRequest") -> bool:
    context = request.goal_assessment_context
    return request.allow_goal_gap and context is not None and context.execution_check


def schema(
    evidence_tokens: list[str],
    object_tokens: list[str],
    inquiry_ids: list[str],
    person_tokens: list[str] | None = None,
    capability_context: tuple["CapabilityView", ...] = (),
    remaining_new_investigations: int | None = None,
    *,
    execution_check: bool = False,
    criterion_keys: tuple[str, ...] = (),
) -> dict[str, Any]:
    def array(tokens: list[str], minimum: int = 0, maximum: int = 8) -> dict[str, Any]:
        return {
            "type": "array",
            "items": {"type": "string", "enum": tokens},
            "minItems": minimum,
            "maxItems": maximum,
        }

    def text(maximum: int) -> dict[str, Any]:
        return {"type": "string", "minLength": 1, "maxLength": maximum}

    def nullable(value: dict[str, Any]) -> dict[str, Any]:
        return {"anyOf": [value, {"type": "null"}]}

    if execution_check:
        basis = array(evidence_tokens, 1)
        return _object(
            {
                "achievement": _object(
                    {
                        "status": {
                            "type": "string",
                            "enum": ["achieved", "not_achieved", "undetermined"],
                        },
                        "rationale": text(360),
                        "basis_evidence": basis,
                    }
                ),
                "brief": _object(
                    {
                        "title": text(96),
                        "position": text(350),
                        "basis_evidence": basis,
                    }
                ),
                "conditions": {
                    "type": "array",
                    "minItems": len(criterion_keys) or 1,
                    "maxItems": len(criterion_keys) or 8,
                    "items": _object(
                        {
                            **(
                                {"completion_key": {"type": "string", "enum": list(criterion_keys)}}
                                if criterion_keys
                                else {}
                            ),
                            "label": text(100),
                            "summary": text(240),
                            "status": {
                                "type": "string",
                                "enum": ["satisfied", "unsatisfied", "blocked", "unknown"],
                            },
                            "basis_evidence": array(evidence_tokens, 1, 4),
                        }
                    ),
                },
                "answered_inquiries": {
                    "type": "array",
                    "maxItems": 3 if inquiry_ids else 0,
                    "items": _object(
                        {
                            "investigation_id": {"type": "string", "enum": inquiry_ids}
                            if inquiry_ids
                            else text(200),
                            "answer": text(240),
                            "basis_evidence": array(evidence_tokens, 1, 4),
                        }
                    ),
                },
                "next_review_at": nullable({"type": "string", "format": "date-time"}),
                "review_reason": nullable(text(240)),
                "review_basis_evidence": array(evidence_tokens, maximum=4),
            }
        )

    proposal = _object(
        {
            "question": text(1000),
            "materiality": text(1000),
            "resolution_need": text(2000),
            "focus_objects": array(object_tokens, 1),
            "basis_evidence": array(evidence_tokens, 1),
            "novelty_reason": nullable(text(2000)),
            "reuse_investigation_id": nullable({"type": "string", "enum": inquiry_ids}),
        }
    )
    condition = _object(
        {
            "completion_key": nullable(text(200)),
            "completion_statement": nullable(text(4000)),
            "label": text(120),
            "summary": text(500),
            "status": {
                "type": "string",
                "enum": ["satisfied", "unsatisfied", "blocked", "unknown"],
            },
            "basis_evidence": array(evidence_tokens, 1),
            "interventions": {
                "type": "array",
                "maxItems": 0 if person_tokens == [] else 8,
                "items": _object(
                    {
                        "person": (
                            {"type": "string", "enum": person_tokens}
                            if person_tokens
                            else {"type": "string"}
                        )
                        if person_tokens is not None
                        else {"type": "string", "enum": object_tokens},
                        "kind": {"type": "string", "enum": ["act", "confirm"]},
                        "reason": text(500),
                        "action": text(500),
                        "intended_effect": text(500),
                        "priority": {"type": "string", "enum": ["now", "next", "uncertain"]},
                        "priority_reason": text(500),
                        "basis_evidence": array(evidence_tokens, 1),
                    }
                ),
            },
        }
    )
    if person_tokens == []:
        # No Person can be chosen: this empty value is known by the host. With
        # eligible people, an explicit empty list remains a semantic decision.
        condition["properties"].pop("interventions")
        condition["required"].remove("interventions")
    choices = capability_choices(capability_context)
    if choices:
        from fyralis.providers.capability_wire import capability_schema
        from fyralis.semantic_loop import CapabilityUse

        fields = capability_schema(CapabilityUse)["properties"]
        variants = []
        for selector, record in choices.items():
            steps = [step.key for step in record.definition.steps]
            variants.append(
                _object(
                    {
                        **fields,
                        "capability": {
                            "type": "string",
                            "enum": [selector],
                            "description": record.definition.name,
                        },
                        "step_keys": {
                            **fields["step_keys"],
                            "items": {"type": "string", "enum": steps},
                        },
                    }
                )
            )
        condition["properties"]["capability_uses"] = {
            "type": "array",
            "maxItems": 8,
            "items": variants[0] if len(variants) == 1 else {"anyOf": variants},
        }
        condition["required"].append("capability_uses")
    return nullable(
        _object(
            {
                "achievement": nullable(
                    _object(
                        {
                            "status": {
                                "type": "string",
                                "enum": ["achieved", "not_achieved", "undetermined"],
                            },
                            "rationale": text(2000),
                            "basis_evidence": array(evidence_tokens, 1),
                        }
                    )
                ),
                "answered_inquiries": {
                    "type": "array",
                    "maxItems": 3,
                    "items": _object(
                        {
                            "investigation_id": text(1000),
                            "answer": text(2000),
                            "basis_evidence": array(evidence_tokens, 1),
                        }
                    ),
                },
                "completion_basis_digest": nullable(
                    {"type": "string", "pattern": "^[a-f0-9]{64}$"}
                ),
                "brief": _object(
                    {
                        "title": text(96),
                        "position": text(500),
                        "basis_evidence": array(evidence_tokens, 1),
                    }
                ),
                "conditions": {"type": "array", "maxItems": 8, "items": condition},
                "supporting_inquiries": inquiry_array_schema(
                    proposal, max_items=3, remaining=remaining_new_investigations
                ),
                "next_review_at": nullable({"type": "string", "format": "date-time"}),
                "review_reason": nullable(text(2000)),
                "review_basis_evidence": array(evidence_tokens),
            }
        )
    )


def parse(
    request: "SemanticTurnRequest",
    raw: object,
    *,
    evidence: dict[str, RunHandle],
    objects: dict[str, RunHandle],
    strict: bool = False,
    object_aliases: dict[str, RunHandle] | None = None,
) -> tuple[GoalGapAnswerDetails | None, GoalGapRejection | None]:
    if raw is None:
        return None, None
    if not request.allow_goal_gap:
        return None, reject_goal_gap(raw, "goal_gap_not_enabled")
    try:
        if not isinstance(raw, dict):
            raise ValueError("Goal gap metadata must be an object")
        expected = {
            "brief",
            "conditions",
            "supporting_inquiries",
            "next_review_at",
            "review_reason",
            "review_basis_evidence",
        }
        if (
            set(raw) - {"completion_basis_digest", "achievement", "answered_inquiries"} != expected
            or not isinstance(raw["conditions"], list)
            or not isinstance(raw["supporting_inquiries"], list)
        ):
            raise ValueError(
                f"Goal gap metadata fields: missing={sorted(expected - set(raw))}, "
                f"unexpected={sorted(set(raw) - expected)}; conditions and supporting_inquiries "
                "must be arrays"
            )
        candidate_ids = {
            item.investigation_id
            for item in request.question_uncertainties
            if item.investigation_id is not None
        }
        proposals = []

        def handles(
            value: object,
            mapping: dict[str, RunHandle],
            field: str,
            kind: ReferenceKind = "Evidence",
        ) -> tuple[RunHandle, ...]:
            return resolve_handles(
                value,
                mapping,
                field="goal_gap." + field,
                kind=kind,
                aliases=object_aliases if kind in {"Object", "Person"} else None,
            )

        people = {handle.token: handle for handle in goal_gap_people(request)}

        brief = raw["brief"]
        if not isinstance(brief, dict) or set(brief) != {"title", "position", "basis_evidence"}:
            raise ValueError("Goal brief requires title, position and original Evidence")
        brief = {
            **brief,
            "basis_evidence": handles(brief["basis_evidence"], evidence, "brief.basis_evidence"),
        }

        for index, proposal in enumerate(raw["supporting_inquiries"]):
            if not isinstance(proposal, dict):
                raise ValueError("Inquiry proposal must be an object")
            proposal = dict(proposal)
            if current_answer_wire(request) and "reviewed_investigation_ids" in proposal:
                raise ValueError("goal_gap_reviewed_investigation_ids_host_owned")
            proposal.setdefault(
                "reviewed_investigation_ids",
                delivered_inquiry_review(
                    request,
                    proposal.get("question"),
                    proposal.get("resolution_need"),
                    proposal.get("reuse_investigation_id"),
                ),
            )
            expected_proposal = {
                "question",
                "materiality",
                "resolution_need",
                "focus_objects",
                "basis_evidence",
                "reviewed_investigation_ids",
                "novelty_reason",
                "reuse_investigation_id",
            }
            if set(proposal) != expected_proposal:
                raise ValueError("Inquiry proposal is incomplete")
            reviewed = proposal["reviewed_investigation_ids"]
            if not isinstance(reviewed, list) or any(
                not isinstance(item, str) or item not in candidate_ids for item in reviewed
            ):
                raise ValueError("Unissued inquiry reference")
            proposals.append(
                {
                    **proposal,
                    "focus_objects": handles(
                        proposal["focus_objects"],
                        objects,
                        f"supporting_inquiries[{index}].focus_objects",
                        "Object",
                    ),
                    "basis_evidence": handles(
                        proposal["basis_evidence"],
                        evidence,
                        f"supporting_inquiries[{index}].basis_evidence",
                    ),
                }
            )
        current = current_answer_wire(request)
        choices = capability_choices(request.capability_context)
        conditions = []
        for index, condition in enumerate(raw["conditions"]):
            if isinstance(condition, dict) and not people:
                if current_answer_wire(request) and "interventions" in condition:
                    raise ValueError(
                        "goal_gap_interventions_host_owned_without_people: omit interventions; "
                        "no eligible Person choices were issued"
                    )
                # Explicit unbounded historical DTO fixtures can retain their
                # old empty field. Current authored requests cannot copy it.
                condition = {"interventions": [], **condition}
            if not isinstance(condition, dict) or set(condition) - {
                "capability_uses",
                "completion_key",
                "completion_statement",
            } != {
                "label",
                "summary",
                "status",
                "basis_evidence",
                "interventions",
            }:
                raise ValueError("Gap condition is incomplete")
            condition = dict(condition)
            if current and choices and ("capability_uses" not in condition):
                raise ValueError(
                    "goal_gap_capability_uses_required: select applicable issued capabilities "
                    "or explicitly choose [] when none applies"
                )
            if current and not choices and ("capability_uses" in condition):
                raise ValueError("goal_gap_capability_uses_not_enabled")
            uses = []
            for use in condition.get("capability_uses", []):
                use = dict(use)
                ref = use.get("capability")
                if current and not isinstance(ref, str):
                    raise _UnissuedCapabilityStep(
                        "goal_gap_capability_metadata_host_owned: choose one issued GC selector"
                    )
                if isinstance(ref, str):
                    record = choices.get(ref)
                    if record is None:
                        raise _UnissuedCapabilityStep(
                            "Select an issued capability or use an empty list."
                        )
                    keys = use.get("step_keys")
                    if isinstance(keys, list) and all(isinstance(key, str) for key in keys):
                        issued_steps = {step.key for step in record.definition.steps}
                        if not set(keys) <= issued_steps:
                            raise _UnissuedCapabilityStep(
                                f"Select only step keys issued for {ref} or omit the capability use."
                            )
                    use["capability"] = {
                        "capability_id": record.capability_id,
                        "version": record.version,
                    }
                uses.append(use)
            if "capability_uses" in condition:
                condition["capability_uses"] = uses
            conditions.append(
                {
                    **condition,
                    "interventions": [
                        {
                            **item,
                            "person": handles(
                                [item["person"]],
                                people,
                                f"conditions[{index}].interventions[{i}].person",
                                "Person",
                            )[0],
                            "basis_evidence": handles(
                                item["basis_evidence"],
                                evidence,
                                f"conditions[{index}].interventions[{i}].basis_evidence",
                            ),
                        }
                        for i, item in enumerate(condition["interventions"])
                    ],
                    "basis_evidence": handles(
                        condition["basis_evidence"], evidence, f"conditions[{index}].basis_evidence"
                    ),
                }
            )
        achievement = raw.get("achievement")
        if achievement is not None:
            if not isinstance(achievement, dict):
                raise ValueError("Goal achievement must be an object")
            achievement = {
                **achievement,
                "basis_evidence": handles(
                    achievement["basis_evidence"], evidence, "achievement.basis_evidence"
                ),
            }
        answered = raw.get("answered_inquiries", [])
        if not isinstance(answered, list) or any(
            not isinstance(i, dict)
            or set(i) != {"investigation_id", "answer", "basis_evidence"}
            or i["investigation_id"] not in candidate_ids
            for i in answered
        ):
            raise ValueError("Inquiry answers require issued IDs and complete original basis")
        details = GoalGapAnswerDetails.model_validate_json(
            json.dumps(
                {
                    **raw,
                    "achievement": achievement,
                    "answered_inquiries": [
                        {
                            **i,
                            "basis_evidence": handles(
                                i["basis_evidence"], evidence, "answered_inquiries.basis_evidence"
                            ),
                        }
                        for i in raw.get("answered_inquiries", [])
                        if isinstance(i, dict)
                    ],
                    "brief": brief,
                    "conditions": conditions,
                    "supporting_inquiries": proposals,
                    "review_basis_evidence": handles(
                        raw["review_basis_evidence"], evidence, "review_basis_evidence"
                    ),
                },
                default=lambda item: item.model_dump(mode="json"),
            )
        )
        return details, None
    except (KeyError, TypeError, ValueError, ValidationError) as error:
        if strict:
            if isinstance(error, IssuedReferenceError):
                raise
            raise ValueError(f"Invalid Goal gap metadata: {error}") from error
        code = error.code if isinstance(error, _UnissuedCapabilityStep) else "goal_gap_invalid"
        return None, reject_goal_gap(raw, code)


def execution_answer(
    request: "SemanticTurnRequest",
    raw: object,
    evidence: dict[str, RunHandle],
) -> "AnswerCall":
    """Publish one bounded verdict using the existing typed answer and Evidence admission."""
    from fyralis.semantic_loop import AnswerCall, AnswerSegment

    fields = {
        "achievement",
        "brief",
        "conditions",
        "answered_inquiries",
        "next_review_at",
        "review_reason",
        "review_basis_evidence",
    }
    if not isinstance(raw, dict) or set(raw) != fields:
        raise ValueError("Execution check requires the compact goal_gap fields")
    if len(json.dumps(raw, ensure_ascii=False)) > 6500:
        raise ValueError("Execution check exceeds its concise response limit")
    if not isinstance(raw["conditions"], list) or not raw["conditions"]:
        raise ValueError("Execution check requires current Goal conditions")
    if not isinstance(raw["achievement"], dict) or set(raw["achievement"]) != {
        "status",
        "rationale",
        "basis_evidence",
    }:
        raise ValueError("Execution check requires a cited achievement verdict")
    context = request.goal_assessment_context
    criteria = {item.key: item.statement for item in context.success_criteria} if context else {}
    conditions = []
    for condition in raw["conditions"]:
        if not isinstance(condition, dict) or set(condition) != {
            "label",
            "summary",
            "status",
            "basis_evidence",
        } | ({"completion_key"} if criteria else set()):
            raise ValueError("Execution conditions require label, summary, status and Evidence")
        if criteria and condition["completion_key"] not in criteria:
            raise ValueError("Use an admitted Goal criterion key")
        conditions.append(
            {
                **condition,
                **(
                    {"interventions": []}
                    if goal_gap_people(request) or not current_answer_wire(request)
                    else {}
                ),
                **({"capability_uses": []} if request.capability_context else {}),
                **(
                    {"completion_statement": criteria[condition["completion_key"]]}
                    if criteria
                    else {}
                ),
            }
        )
    if criteria and (
        len(conditions) != len(criteria)
        or {item["completion_key"] for item in conditions} != criteria.keys()
    ):
        raise ValueError("One evaluation is required for every admitted Goal criterion")
    details, _ = parse(
        request,
        {**raw, "conditions": conditions, "supporting_inquiries": []},
        evidence=evidence,
        objects={},
        strict=True,
    )
    assert details is not None and details.brief is not None and details.achievement is not None
    segments = [
        (details.brief.position, details.brief.basis_evidence),
        (details.achievement.rationale, details.achievement.basis_evidence),
        *((f"{item.label}. {item.summary}", item.basis_evidence) for item in details.conditions),
        *((item.answer, item.basis_evidence) for item in details.answered_inquiries),
    ]
    if details.review_reason is not None:
        segments.append((details.review_reason, details.review_basis_evidence))
    return AnswerCall(
        segments=tuple(
            AnswerSegment(text=text, factual=True, citation_handles=basis)
            for text, basis in dict.fromkeys(segments)
        ),
        coverage_statement="Current declared outcome checked against the cited original records.",
        goal_gap=details,
    )
