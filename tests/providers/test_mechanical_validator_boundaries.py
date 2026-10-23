"""Valid source judgments must survive every mechanical staging layer."""

import copy
import json

import pytest

from fyralis.foundation import HandleKind, ObjectId, RunHandle
from fyralis.objects import (
    IdentityCandidate,
    IdentityOutput,
    IdentityProposal,
    IdentitySupport,
    Mention,
    ObjectKind,
    validate_identity_output,
)
from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review, reconciliation_request
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.tools import InvestigateCall, UpdateObjectStateCall
from fyralis.semantic_loop.types import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    SemanticToolName,
)
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.objects_identity_core import context
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_state_change_review import case


@pytest.mark.parametrize("operation", ("add", "revise", "close", "support"))
def test_state_operations_can_use_issued_search_evidence_without_unrelated_trigger(operation):
    existing = operation != "add"
    request, archived = case("Old answer", "New answer", existing=existing)
    payload = question_review.normalize(archived, request)
    searched = request.evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_search_support"),
            "source_item_key": "independent-search-source",
        }
    )
    request = request.model_copy(update={"evidence": (*request.evidence, searched)})
    owner = payload["response"]["objects"][0]
    belief = owner["beliefs"][0]
    belief["basis_evidence_handles"] = [searched.handle.token]
    if operation == "close":
        owner["remove"] = [
            {
                "belief": belief["belief"],
                "disposition": "resolved",
                "reason": "The issued Search source establishes completion.",
                "basis_evidence_handles": [searched.handle.token],
            }
        ]
        owner["beliefs"] = []
    elif operation == "support":
        belief["current_answer"] = "Old answer"
    normalized = question_review.normalize(payload, request)
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": normalized["response"]}).encode()
    )
    calls = compile_reconciliation(request, output).calls
    state = next(c for c in calls if isinstance(c, UpdateObjectStateCall))
    assert len(getattr(state, operation)) == 1
    selected = getattr(state, operation)[0]
    if operation == "support":
        assert selected.evidence_handle == searched.handle
    else:
        assert selected.basis_evidence_handles == (searched.handle,)


def test_unchanged_answer_with_redundant_inheritance_flag_is_support():
    request, archived = case("Old answer", "Old answer", existing=True)
    payload = question_review.normalize(archived, request)
    belief = payload["response"]["objects"][0]["beliefs"][0]
    belief["inherit_prior_support"] = True
    belief["admission_path"] = belief["consequence"] = None
    output = _parse_belief_reconciliation_response(
        request, json.dumps({"response": payload["response"]}).encode()
    )
    state = next(
        c
        for c in compile_reconciliation(request, output).calls
        if isinstance(c, UpdateObjectStateCall)
    )
    assert len(state.support) == 1 and not state.revise


def test_search_only_citations_do_not_authorize_unissued_evidence():
    request, archived = case("Old", "New")
    payload = question_review.normalize(archived, request)
    payload["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = ["h_invented"]
    with pytest.raises(ValueError, match="issued Evidence"):
        question_review.normalize(payload, request)


def test_investigation_can_be_seeded_by_issued_search_evidence():
    from fyralis.semantic_loop.belief_reconciliation import BeliefReconciliationOutput

    request, _ = case("Old", "New")
    searched = request.evidence[0].model_copy(
        update={"handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_search_seed")}
    )
    request = request.model_copy(
        update={
            "evidence": (*request.evidence, searched),
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    opening = InvestigateCall(
        focus_objects=(request.objects[0].object,),
        question="What remains unresolved?",
        materiality="The missing approval affects delivery.",
        resolution_need="Find the original approval record.",
        seed_evidence_handles=(searched.handle,),
    )
    output = BeliefReconciliationOutput(open_investigations=(opening,))
    assert opening in compile_reconciliation(request, output).calls


def test_complete_corrected_proposal_is_revalidated_after_rejection():
    request, payload = case("Old", "Rejected")
    seen = []

    def validate(proposal, _):
        seen.append(copy.deepcopy(proposal))
        return ("unsupported_target",) if len(seen) == 1 else ()

    session = StateReviewSession(lambda: request, validator=validate)
    rejected = session.stage(payload)
    assert not rejected["settled"]
    corrected = copy.deepcopy(payload)
    corrected["source_reviews"][0]["candidates"][0]["current_answer"] = "Corrected"
    accepted = session.stage(corrected)
    assert accepted["settled"] and len(seen) == 2
    final = session.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    assert final == corrected
    with pytest.raises(ValueError, match="repair digest"):
        session.amend({"repair_digest": rejected["repair_digest"], "replacements": []})


def test_source_supported_collective_can_match_two_namesakes():
    ctx = context("Both Atlas projects will receive testing support.")
    ctx = ctx.model_copy(
        update={
            "candidates": tuple(
                IdentityCandidate(object_id=ObjectId(oid), name="Atlas", kind=ObjectKind.PROJECT)
                for oid in ("atlas-east", "atlas-west")
            )
        }
    )
    proposal = IdentityProposal(
        action="match",
        targets=("atlas-east", "atlas-west"),
        mention=Mention(text="Atlas", start=5, end=10),
        support=(IdentitySupport(evidence_id=ctx.trigger.evidence_id, quote=ctx.trigger.text),),
        reason="The source explicitly refers to both independently identified Atlas projects.",
    )
    assert validate_identity_output(ctx, IdentityOutput(proposals=(proposal,))).proposals == (
        proposal,
    )


@pytest.mark.parametrize("new_entry", (False, True))
@pytest.mark.parametrize("changed", (False, True))
@pytest.mark.parametrize("issued_owner", (False, True))
def test_identity_upsert_reviews_new_owners_not_unrelated_entries(new_entry, changed, issued_owner):
    initial = native_turn()
    owner = initial.object_state_target_handles[0]
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="existing-entry"),
        dimension="Current status",
        statement="Existing answer",
        supporting_evidence_handles=initial.model_evidence_handles,
    )
    state = ObjectLocalStateContext(object_handle=owner, entries=(entry,))
    initial = initial.model_copy(update={"object_local_states": (state,)})
    full = initial
    if not issued_owner:
        initial = initial.model_copy(
            update={
                "object_local_states": (),
                "object_state_target_handles": (),
                "context": initial.context.model_copy(
                    update={
                        "resolved_objects": (),
                        "visible_evidence": tuple(
                            item.model_copy(
                                update={
                                    "bound_object_handles": (),
                                    "author_object_handle": None,
                                    "references": (),
                                }
                            )
                            for item in initial.context.visible_evidence
                        ),
                    }
                ),
            }
        )
    current = initial
    calls = 0

    def apply(_):
        nonlocal current, calls
        calls += 1
        replacement = (
            entry.model_copy(
                update={
                    "entry": ObjectLocalStateEntryHandle(token="new-entry"),
                    "dimension": "Another status",
                }
            )
            if new_entry
            else entry.model_copy(update={"basis_quality_flags": ("new_metadata",)})
        )
        current = full.model_copy(
            update={
                "object_local_states": (
                    state.model_copy(
                        update={"entries": (entry, replacement) if new_entry else (replacement,)}
                    ),
                )
            }
        )
        return {"state_ready": True, "local_to_object_ids": {}}

    class Upsert(ScriptedReviewProvider):
        supports_identity_selectors = True

        def _run_structured_stage(self, **kwargs):
            request = reconciliation_request(initial, identity_pending=not issued_owner)
            submission = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [
                        {
                            "object": owner.token,
                            "remove": [],
                            "beliefs": [
                                {
                                    "belief": entry.entry.token,
                                    "decision": "current" if changed else "unaffected",
                                    "stable_question": None,
                                    "current_answer": "Changed answer" if changed else None,
                                    "inherit_prior_support": False,
                                    "admission_path": "existing_consequence" if changed else None,
                                    "consequence": (
                                        "Updates the existing status." if changed else None
                                    ),
                                    "basis_evidence_handles": (
                                        [request.trigger_evidence_handles[0].token]
                                        if changed
                                        else []
                                    ),
                                }
                            ],
                        }
                    ],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }
            packet = self.scripted_review_tools["stage"](submission)
            if not issued_owner and changed:
                assert packet["error"] == "existing_state_not_reviewed"
                submission["identity_batch"] = None
                packet = self.scripted_review_tools["stage"](submission)
            assert packet["settled"], packet
            return json.dumps({"result": {"reviewed_draft": packet["draft_digest"]}}).encode()

    provider = Upsert(CodexCliConfig())
    output = provider.reconcile_identity_batch(
        initial,
        (),
        lambda _: None,
        apply,
        None,
        lambda: current,
        validate_proposal=lambda _: (),
    )
    if changed:
        assert output.objects[0].beliefs[0].statement == "Changed answer"
    else:
        assert not any(
            isinstance(call, UpdateObjectStateCall)
            for call in compile_reconciliation(reconciliation_request(current), output).calls
        )
    assert calls == 1
