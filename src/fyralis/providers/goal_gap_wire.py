"""Strict optional Goal-gap answer branch; malformed proposals never discard the answer."""

import json
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.foundation import RunHandle
from fyralis.providers.wire_references import IssuedReferenceError, ReferenceKind, resolve_handles
from fyralis.semantic_loop import (
    GoalGapAnswerDetails,
    GoalGapRejection,
    goal_gap_people,
    reject_goal_gap,
)

if TYPE_CHECKING:
    from fyralis.semantic_loop import CapabilityView, SemanticTurnRequest

GUIDANCE = """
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


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": list(properties),
    }


def schema(
    evidence_tokens: list[str],
    object_tokens: list[str],
    inquiry_ids: list[str],
    person_tokens: list[str] | None = None,
    capability_context: tuple["CapabilityView", ...] = (),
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

    proposal = _object(
        {
            "question": text(1000),
            "materiality": text(1000),
            "resolution_need": text(2000),
            "focus_objects": array(object_tokens, 1),
            "basis_evidence": array(evidence_tokens, 1),
            "reviewed_investigation_ids": array(inquiry_ids, maximum=32),
            "novelty_reason": nullable(text(2000)),
            "reuse_investigation_id": nullable({"type": "string", "enum": inquiry_ids}),
        }
    )
    condition = _object(
        {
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
    if capability_context:
        from fyralis.providers.capability_wire import capability_schema
        from fyralis.semantic_loop import CapabilityUse

        condition["properties"]["capability_uses"] = {
            "type": "array",
            "maxItems": 8,
            "items": capability_schema(CapabilityUse),
        }
        condition["required"].append("capability_uses")
    return nullable(
        _object(
            {
                "brief": _object(
                    {
                        "title": text(96),
                        "position": text(500),
                        "basis_evidence": array(evidence_tokens, 1),
                    }
                ),
                "conditions": {"type": "array", "maxItems": 8, "items": condition},
                "supporting_inquiries": {"type": "array", "maxItems": 3, "items": proposal},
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
            set(raw) != expected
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
            return resolve_handles(value, mapping, field="goal_gap." + field, kind=kind)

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
        conditions = []
        for index, condition in enumerate(raw["conditions"]):
            if not isinstance(condition, dict) or set(condition) - {"capability_uses"} != {
                "label",
                "summary",
                "status",
                "basis_evidence",
                "interventions",
            }:
                raise ValueError("Gap condition is incomplete")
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
        details = GoalGapAnswerDetails.model_validate_json(
            json.dumps(
                {
                    **raw,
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
        return None, reject_goal_gap(raw)
