"""Shared scenario builders; contains no test cases."""

import copy

from fyralis.semantic_loop import (
    reconciliation_request,
)
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_shared_identity_core import final


def reviewed_fixture(payload, triggers):
    """Encode already-scripted test intentions in the new wire format, never used at runtime."""
    result = copy.deepcopy(payload)
    reviews = {
        h: {
            "evidence": h,
            "existing_answer_comparison": "Compare existing answers before the scripted changes.",
            "candidates": [],
            "no_additional_changes_reason": "Existing decisions cover this fixture source.",
        }
        for h in triggers
    }
    for obj in result["response"]["objects"]:
        new = [b for b in obj["beliefs"] if b["belief"] is None or b["current_answer"] is not None]
        obj["beliefs"] = [b for b in obj["beliefs"] if b not in new]
        for belief in new:
            source = next(
                (h for h in triggers if h in belief["basis_evidence_handles"]), triggers[0]
            )
            reviews[source]["no_additional_changes_reason"] = None
            reviews[source]["candidates"].append(
                {
                    "belief": belief["belief"],
                    "inherit_prior_support": belief.get(
                        "inherit_prior_support", belief.get("retains_existing_meaning")
                    ),
                    "question": belief["stable_question"],
                    "disposition": "state",
                    "object": obj["object"],
                    "current_answer": belief["current_answer"],
                    "admission_path": belief["admission_path"],
                    "consequence": belief["consequence"],
                    "reason": None,
                    "basis_evidence_handles": belief["basis_evidence_handles"],
                }
            )
    result["response"]["objects"] = [
        o for o in result["response"]["objects"] if o["beliefs"] or o["remove"]
    ]
    result["source_reviews"] = list(reviews.values())
    return result


def fixture():
    turn = native_turn()
    req = reconciliation_request(turn)
    payload = final(req.objects[0].object.token)
    payload["identity_batch"] = None
    payload["response"].pop("investigation_assessment")
    belief = payload["response"]["objects"][0]["beliefs"][0]
    belief["basis_evidence_handles"] = [req.trigger_evidence_handles[0].token]
    return req, reviewed_fixture(payload, [req.trigger_evidence_handles[0].token])
