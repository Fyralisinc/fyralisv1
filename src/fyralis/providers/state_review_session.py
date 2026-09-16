"""Native tool adapter for the single State review core and both existing wire envelopes."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from fyralis.providers import question_review
from fyralis.providers.state_change_review import StateChangeReview
from fyralis.semantic_loop import BeliefReconciliationRequest

GUIDANCE = """
FOCUSED STATE CHANGE REVIEW
The private stage_state_changes and amend_state_changes tools stage changes without publishing.
Before finalizing a revision, removal, potentially overlapping new answer, or no-change decision
whose trigger Evidence overlaps issued current answers, call
stage_state_changes(submission:<your complete proposed final envelope>). It returns one draft
and a bounded shortlist of possibly affected answers. Source checks may appear even without
proposed changes. Read the source checks, before/after, removed spans and evidence.
A match is not a contradiction or an instruction to make accounts agree. Compare attribution,
time, scope, criteria and modality. Preserve different grounded perspectives and genuinely
historical claims. Even one source can contradict itself without an established correction;
retain that uncertainty. Update a current answer only for supported correction or progression,
not merely a later or different report. State owner is not necessarily the speaker. Acknowledge
a preserved perspective or unresolved inconsistency with a source-grounded reason.
Preserve modality as well as content: an obligation, instruction, proposal or condition remains
one unless Evidence establishes fulfillment. A task marked Done does not independently prove
every earlier instruction was fulfilled. Keep an unconfirmed requirement as a requirement, not
as a completed action. Preserve independently supported qualifications or explain why they are
corrected, expired, historical, or relocated. If two answer components change independently,
give them independent questions. In particular, implementation/merge and acceptance can change
separately; check newly proposed question boundaries as well as removed text. Keep scope,
uncertainty and success criteria attached to the result they qualify. A project completion can
also change an employee's current assignment answer. This is not a mandatory KEEP for all State.
Use amend_state_changes(amendment:{digest:<draft_digest>,replacements:[],acknowledgements:[]}).
Replacement rows are {evidence:<source_review handle>,candidate_index:<issued index>,candidate:
<complete candidate or null>}; index equal to the current row count appends. Candidate fields are
belief, question, inherit_prior_support, disposition, object, current_answer, admission_path,
consequence, reason, basis_evidence_handles. Acknowledgements are {review_id,reason}. Acknowledge
current review IDs after amendments: new effects return new IDs. The changed candidate is the
single write, not another operation list. Read returned deltas; request Search when needed.
Once settled, final output is only {"result":{"reviewed_draft":"<draft_digest>"}}.
Never regenerate operations in final output. An ordinary direct envelope is accepted only
if trusted staging finds
no affected-answer review necessary. No-change without relevant source-check candidates or
genuinely new independent State can avoid an extra turn; put that direct envelope inside
{"result":<envelope>} in final output.
Tool staging takes the envelope directly, without a result wrapper. If context changes after
staging, stage again against current context and settle new review items.
Do not claim settlement if work remains.
"""


def terminal_schema(base: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    definitions = result.pop("$defs", {})
    return {
        "type": "object",
        "$defs": definitions,
        "additionalProperties": False,
        "required": ["result"],
        "properties": {
            "result": {
                "anyOf": [
                    result,
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["reviewed_draft"],
                        "properties": {"reviewed_draft": {"type": "string", "minLength": 1}},
                    },
                ]
            }
        },
    }


class StateReviewSession:
    def __init__(
        self, current_request: Callable[[], BeliefReconciliationRequest], *, ordinary: bool = False
    ) -> None:
        self._request = current_request
        self._ordinary = ordinary
        self._core = StateChangeReview()
        self.tools = {"stage": self.stage, "amend": self.amend}

    def stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = self._request()
        return self._core.stage(self._to_reviewed(payload, request), request)

    def amend(self, value: dict[str, Any]) -> dict[str, Any]:
        if set(value) - {"digest", "replacements", "acknowledgements"}:
            raise ValueError("unknown State amendment field")
        self._core.refresh(self._request())
        return self._core.amend(
            value["digest"], value.get("replacements"), value.get("acknowledgements")
        )

    def finalize(self, payload: dict[str, Any]) -> dict[str, Any]:
        if set(payload) != {"result"} or not isinstance(payload["result"], dict):
            raise ValueError("State finalization requires the result envelope")
        payload = payload["result"]
        if set(payload) == {"reviewed_draft"}:
            self._core.refresh(self._request())
            reviewed = self._core.finish(payload["reviewed_draft"])
        else:
            if self._core.has_draft:
                raise ValueError("A State draft already exists; finalize with reviewed_draft")
            # A direct terminal is a fast-path eligibility check, not a model-staged draft.
            # Keep it ephemeral so downstream identity rejection can correct that envelope.
            request = self._request()
            direct = StateChangeReview()
            packet = direct.stage(self._to_reviewed(payload, request), request)
            reviewed = direct.finish(packet["draft_digest"])
        if self._ordinary:
            result = question_review.normalize(reviewed, self._request())
            result.pop("identity_batch")
            return result
        return reviewed

    def _to_reviewed(
        self, payload: dict[str, Any], request: BeliefReconciliationRequest
    ) -> dict[str, Any]:
        if not self._ordinary or "source_reviews" in payload:
            return payload
        if set(payload) != {"response"} or payload["response"].get("kind") != "finalize":
            raise ValueError("State review requires a finalization envelope")
        result = copy.deepcopy(payload)
        result["identity_batch"] = None
        rows: dict[str, dict[str, Any]] = {
            h.token: {
                "evidence": h.token,
                "existing_answer_comparison": "Review the declared ordinary State changes.",
                "candidates": [],
                "no_additional_changes_reason": "No declared change for source.",
            }
            for h in request.trigger_evidence_handles
        }
        for owner in result["response"]["objects"]:
            retained = []
            for belief in owner["beliefs"]:
                if belief["belief"] is not None and belief["current_answer"] is None:
                    retained.append(belief)
                    continue
                source = next((h for h in belief["basis_evidence_handles"] if h in rows), None)
                if source is None:
                    raise ValueError("changed State requires a trigger citation")
                rows[source]["candidates"].append(
                    {
                        "belief": belief["belief"],
                        "question": belief["stable_question"],
                        "inherit_prior_support": belief.get(
                            "inherit_prior_support", belief.get("retains_existing_meaning", False)
                        ),
                        "disposition": "state",
                        "object": owner["object"],
                        "current_answer": belief["current_answer"],
                        "admission_path": belief["admission_path"],
                        "consequence": belief["consequence"],
                        "reason": None,
                        "basis_evidence_handles": belief["basis_evidence_handles"],
                    }
                )
                rows[source]["no_additional_changes_reason"] = None
            owner["beliefs"] = retained
        result["source_reviews"] = list(rows.values())
        return result
