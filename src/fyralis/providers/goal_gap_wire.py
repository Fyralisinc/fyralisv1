"""Strict optional Goal-gap answer branch; malformed proposals never discard the answer."""

import json
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from fyralis.foundation import RunHandle
from fyralis.semantic_loop import GoalGapAnswerDetails, GoalGapRejection, reject_goal_gap

if TYPE_CHECKING:
    from fyralis.semantic_loop import SemanticTurnRequest

GUIDANCE = """
GOAL_GAP_CONTRACT goal-gap-v2
This is a read-only Goal gap assessment. Answer with original Evidence and honest coverage.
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
    evidence_tokens: list[str], object_tokens: list[str], inquiry_ids: list[str]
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
    return nullable(
        _object(
            {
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
) -> tuple[GoalGapAnswerDetails | None, GoalGapRejection | None]:
    if raw is None:
        return None, None
    if not request.allow_goal_gap:
        return None, reject_goal_gap(raw, "goal_gap_not_enabled")
    try:
        if not isinstance(raw, dict):
            raise ValueError("Goal gap metadata must be an object")
        expected = {
            "supporting_inquiries",
            "next_review_at",
            "review_reason",
            "review_basis_evidence",
        }
        if set(raw) != expected or not isinstance(raw["supporting_inquiries"], list):
            raise ValueError("Goal gap metadata is incomplete")
        candidate_ids = {
            item.investigation_id
            for item in request.question_uncertainties
            if item.investigation_id is not None
        }
        proposals = []

        def handles(value: object, mapping: dict[str, RunHandle]) -> tuple[RunHandle, ...]:
            if not isinstance(value, list) or any(not isinstance(token, str) for token in value):
                raise ValueError("Expected issued handle strings")
            return tuple(mapping[str(token)] for token in value)

        for proposal in raw["supporting_inquiries"]:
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
                    "focus_objects": handles(proposal["focus_objects"], objects),
                    "basis_evidence": handles(proposal["basis_evidence"], evidence),
                }
            )
        details = GoalGapAnswerDetails.model_validate_json(
            json.dumps(
                {
                    **raw,
                    "supporting_inquiries": proposals,
                    "review_basis_evidence": handles(raw["review_basis_evidence"], evidence),
                },
                default=lambda item: item.model_dump(mode="json"),
            )
        )
        return details, None
    except (KeyError, TypeError, ValueError, ValidationError):
        return None, reject_goal_gap(raw)
