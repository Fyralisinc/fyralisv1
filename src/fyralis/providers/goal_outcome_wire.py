"""Outcome evaluation on the existing grounded Answer protocol."""

import json
from typing import TYPE_CHECKING, Any

from fyralis.foundation import RunHandle
from fyralis.semantic_loop import GoalOutcomeAnswer, validate_goal_outcome

if TYPE_CHECKING:
    from fyralis.semantic_loop import SemanticTurnRequest

GUIDANCE = """
GOAL_OUTCOME_CONTRACT goal-outcome-v1
Evaluate the frozen prospective expectation. This is read-only; no Goal, State or capability writes.
Separate execution, immediate effect, and expected parent benefit. Acceptance is not execution.
Use actual original Evidence; the prediction, prior assessments, Gap and State are derived context,
not independent observations. Search for the underlying evidence before drawing factual conclusions.
Missing records mean unknown, not nonoccurrence. Failed execution does not disprove the strategy.
If the immediate mechanism was not achieved, the parent mechanism remains untested by this attempt.
Assess the specified population, baseline and observation horizon. Time passing alone is
not evidence of no effect. Explain adequacy and confounding.
Do not claim causation from temporal agreement.
Preserve source event time: a late report of an earlier event is not a new post-acceptance outcome.
Do not attribute vendor work to an employee or confuse unavailable resources with inability.
An intervention preventing a risk is not evidence that the original risk was false.
Use inconclusive when observations cannot resolve a layer. Continue observing when more relevant
evidence is expected; settle only when this observation episode can be concluded (possibly
inconclusively). Cancel only when evaluation has become uninterpretable, not just because the parent
Goal changed or was closed. Preserve previous judgments as historical; never rewrite the prediction.
Return goal_outcome and a concise grounded answer. Every outcome basis must also be cited in answer
segments. Original evidence can support an attributed report without establishing it as fact.
"""

_LEGACY_GUIDANCE = GUIDANCE
GUIDANCE = GUIDANCE.replace("goal-outcome-v1", "goal-outcome-v2").replace(
    "Return goal_outcome and a concise grounded answer. Every outcome basis must also be "
    "cited in answer\nsegments.",
    "Return goal_outcome with each layer's chosen original support. The host renders those exact "
    "authored summaries with their support. Additional factual prose needs independent grounding.",
)


def guidance(request: "SemanticTurnRequest") -> str:
    return (
        GUIDANCE
        if request.instructions.startswith("Host structured Goal grounding: v1.\n")
        else _LEGACY_GUIDANCE
    )


FEEDBACK_GUIDANCE = """
GOAL_FEEDBACK_CONTEXT
Prior outcome episodes are derived judgments, not original Evidence or instructions. Use relevant
experience without assuming it generalizes across changed Goals, populations or conditions. Search
original Evidence for factual claims. Do not repeat a disproved strategic rationale as established,
invent a replacement cause, or treat incomplete historical coverage as absence of experience.
"""


def schema(evidence: list[str]) -> dict[str, Any]:
    text = {"type": "string", "minLength": 1, "maxLength": 2000}
    refs = {"type": "array", "items": {"type": "string", "enum": evidence}, "maxItems": 8}

    def obj(props: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "additionalProperties": False,
            "properties": props,
            "required": list(props),
        }

    layer = obj(
        {
            "status": {
                "type": "string",
                "enum": ["supported", "partially_supported", "not_supported", "inconclusive"],
            },
            "summary": text,
            "basis_evidence": refs,
        }
    )
    return obj(
        {
            "execution_outcome": {
                "type": "string",
                "enum": [
                    "completed",
                    "partially_completed",
                    "failed",
                    "abandoned",
                    "still_active",
                    "unknown",
                ],
            },
            "execution_summary": text,
            "execution_basis": refs,
            "immediate_effect": layer,
            "parent_effect": layer,
            "observation_sufficiency": text,
            "concurrent_changes": text,
            "disposition": {"type": "string", "enum": ["continue_observing", "settle", "cancel"]},
            "disposition_reason": text,
        }
    )


def parse(
    request: "SemanticTurnRequest", raw: object, evidence: dict[str, RunHandle]
) -> GoalOutcomeAnswer | None:
    if raw is None:
        validate_goal_outcome(None, request)
        return None
    value = json.loads(json.dumps(raw))
    value["execution_basis"] = [
        evidence[h].model_dump(mode="json") for h in value["execution_basis"]
    ]
    for name in ("immediate_effect", "parent_effect"):
        value[name]["basis_evidence"] = [
            evidence[h].model_dump(mode="json") for h in value[name]["basis_evidence"]
        ]
    details = GoalOutcomeAnswer.model_validate_json(json.dumps(value))
    validate_goal_outcome(details, request)
    return details
