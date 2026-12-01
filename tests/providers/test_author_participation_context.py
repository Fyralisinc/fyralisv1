"""Captured source comparisons and native compilation; no fresh model judgments."""

import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import goal_participation_review as review
from fyralis.providers.codex_cli import (
    _native_joint_payload,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.semantic_loop.belief_reconciliation import (
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    compile_reconciliation,
)
from fyralis.semantic_loop.goals import GoalContext, GoalHandle, GoalUpdateCall
from tests.providers.test_goal_reconciliation import request as existing_request

FIXTURE = Path(__file__).parent / "fixtures/goal_selection/alpen-live-participation-split.json"
COMPANY = "h_625bc3df7544dbe2b9d00ef6"
SYSTEM = "h_11854112e318a58148793cb5"
DESIGNER = "h_821ed2d54de05b7fb8cc39c7"
CHECKPOINT_REVIEWER = "h_44d08202ad25ba32c3344b3c"
TECHNICAL_REVIEWER = "h_e440fdb90202b0129784e263"
INCIDENTAL = "h_incidental_reporter"
OTHER_PERSON = "h_unrelated_signoff_person"


def handle(token):
    return RunHandle(kind=HandleKind.OBJECT, token=token)


def captured_request(*, closed=False):
    case = json.loads(FIXTURE.read_text())
    base = existing_request()
    evidence = []
    for source in case["sources"].values():
        assert hashlib.sha256(source["content"].encode()).hexdigest() == source["content_sha256"]
        evidence.append(
            ReconciliationEvidence(
                handle=RunHandle(kind=HandleKind.EVIDENCE, token=source["handle"]),
                content=source["content"],
                source_handle=base.sources[0].handle,
                signal_type=base.signal_types[0].signal_type,
                recorded_at=datetime.fromisoformat(source["recorded_at"]),
                source_created_at=datetime.fromisoformat(source["source_created_at"]),
                source_updated_at=datetime.fromisoformat(source["source_updated_at"]),
                source_item_key=source["source_item_key"],
                parent_item_id=source["parent_item_id"],
                author_object_handle=handle(source["author_object"]),
                bound_object_handles=tuple(handle(p) for p in source["bound_objects"]),
            )
        )
    old = case["historical_goal"]
    historical = GoalContext(
        handle=GoalHandle(token=old["handle"]),
        owner=handle(COMPANY),
        desired_state=old["desired_state"],
        standing=old["standing"],
        status="closed" if closed else "active",
        close_reason="achieved" if closed else None,
        grounded_objects=(handle(SYSTEM), handle(COMPANY)),
        contextual_objects=(),
        basis_evidence=(evidence[2].handle,),
        version=old["version"],
    )
    fee_original = evidence[2].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_fee_original"),
            "content": "The EE fee model charges users for execution and proving overhead.",
            "author_object_handle": handle(INCIDENTAL),
            "bound_object_handles": (handle(INCIDENTAL),),
        }
    )
    fee = historical.model_copy(
        update={
            "handle": GoalHandle(token="goal-fee"),
            "desired_state": "Establish the user-charged EE execution fee model.",
            "basis_evidence": (fee_original.handle,),
        }
    )
    catalog = tuple(
        ReconciliationIssuedObject(
            object=handle(token),
            canonical_name=name,
            kind=kind,
        )
        for token, name, kind in (
            (COMPANY, "Alpen", "organization"),
            (SYSTEM, "OL", "system"),
            (DESIGNER, "slack:user:U06ME6KP30T", "person"),
            (CHECKPOINT_REVIEWER, "slack:user:U08DYJ60LKT", "person"),
            (TECHNICAL_REVIEWER, "slack:user:U07FBUTAMUN", "person"),
            (INCIDENTAL, "Incidental reporter", "person"),
            (OTHER_PERSON, "Unrelated signoff recipient", "person"),
        )
    )
    request = base.model_copy(
        update={
            "evidence": (*evidence, fee_original),
            "trigger_evidence_handles": (evidence[0].handle, evidence[1].handle),
            "goals": (historical, fee),
            "object_catalog": catalog,
            "objects": (
                ReconciliationObjectContext(
                    object=handle(COMPANY),
                    kind="organization",
                    canonical_name="Alpen",
                    write_scope="direct",
                    beliefs=(),
                ),
            ),
            "company_state_fallback_handle": handle(COMPANY),
        }
    )
    return case, request


def complete_proposal(request):
    design, checkpoint, historical, _ = request.evidence
    new = {
        "operation": "add",
        "goal": None,
        "owner": COMPANY,
        "desired_state": "Develop an agreed high-level VK predicate upgrade architecture.",
        "standing": "inferred",
        "grounded_objects": [COMPANY, SYSTEM],
        "contextual_objects": [DESIGNER, CHECKPOINT_REVIEWER],
        "basis_evidence": [design.handle.token, checkpoint.handle.token],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The designer requested review; a reviewer raised a checkpoint case.",
    }
    old = {
        **new,
        "operation": "revise",
        "goal": request.goals[0].handle.token,
        "owner": None,
        "desired_state": request.goals[0].desired_state,
        "contextual_objects": [DESIGNER, TECHNICAL_REVIEWER],
        "basis_evidence": [historical.handle.token],
        "inherit_prior_support": True,
        "reason": (
            "The original credits the upgrade designer and continuity reviewer; "
            "implementation remains unconfirmed."
        ),
    }
    return {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [new, old],
        },
    }


def test_native_author_pursuit_context_has_one_goal_view_and_explicit_legacy_comparisons():
    _, request = captured_request()
    before = request.model_dump_json()
    packet = _native_joint_payload(request)
    shared = packet["participation_context"]
    assert "current_goals" not in shared
    assert packet["goals"] == review.context(request)["current_goals"]
    assert len(packet["goals"]) == 2 and packet["goals"][0]["version"] == 7
    assert json.dumps(packet).count(request.goals[0].desired_state) == 1
    historical = shared["pursuit_sources"][0]
    assert historical == {
        "goal": request.goals[0].handle.token,
        "visible_basis_evidence": [request.evidence[2].handle.token],
        "unlinked_source_people": [
            {
                "object": TECHNICAL_REVIEWER,
                "evidence": [request.evidence[2].handle.token],
            }
        ],
    }
    # The source's credited designer is not a pre-bound occurrence. Keep the full
    # original and issued identity; do not fabricate a source binding to find them.
    assert "<@U06ME6KP30T>" in packet["evidence"][2]["content"]
    assert DESIGNER in {o["handle"] for o in packet["object_catalog"]}
    child = shared["source_lineage"][1]
    assert child["parent_item_id"] == "1782449076.345959"
    assert child["author_object"] == CHECKPOINT_REVIEWER
    assert request.model_dump_json() == before


def test_source_people_comparisons_do_not_transfer_roles_or_deliver_unread_basis():
    _, request = captured_request(closed=True)
    before = request.model_dump_json()
    old = request.goals[0]
    unread = RunHandle(kind=HandleKind.EVIDENCE, token="h_unread_original")
    request = request.model_copy(
        update={
            "goals": (
                old.model_copy(update={"basis_evidence": (*old.basis_evidence, unread)}),
                request.goals[1],
            ),
        }
    )
    packet = _native_joint_payload(request)
    comparison = packet["participation_context"]["pursuit_sources"][0]
    assert comparison["visible_basis_evidence"] == [request.evidence[2].handle.token]
    assert unread.token not in comparison["visible_basis_evidence"]
    assert OTHER_PERSON not in json.dumps(comparison)
    assert INCIDENTAL not in json.dumps(comparison)  # Different Goal's own original.
    assert packet["goals"][0]["close_reason"] == "achieved"
    assert packet["goals"][0]["desired_state"] == old.desired_state
    # Being listed as an unlinked source author is not a role assertion or update.
    assert "goal_updates" not in packet
    invalid = request.model_copy(
        update={
            "goals": (old.model_copy(update={"status": "closed", "close_reason": "invalidated"}),),
        }
    )
    assert not _native_joint_payload(invalid)["participation_context"]["pursuit_sources"]
    assert json.loads(before)["goals"][0]["close_reason"] == "achieved"

    # Visible source pointers remain navigation when the actual source is long;
    # they cannot turn a preview into an original-read receipt or unlock a link.
    long_source = request.evidence[2].model_copy(
        update={
            "content": request.evidence[2].content + "\n" + "Scope context. " * 200,
        }
    )
    long_request = request.model_copy(
        update={
            "evidence": (*request.evidence[:2], long_source, request.evidence[3]),
        }
    )
    current = _native_joint_payload(long_request)
    navigation = EvidenceNavigation(
        {**current, "evidence": current["evidence"][:2]}, lambda: current
    )
    visible = navigation.project({"evidence": {"upsert": current["evidence"]}})
    assert visible["evidence"]["upsert"][2]["content"] is None
    proposal = complete_proposal(long_request)
    assert review.validate_proposal_sources(long_request, proposal, navigation.delivered_originals)
    navigation.read(
        [{"evidence": long_source.handle.token, "start": 0, "end": len(long_source.content)}]
    )
    assert not review.validate_proposal_sources(
        long_request, proposal, navigation.delivered_originals
    )


@pytest.mark.parametrize("closed", [False, True])
def test_source_shaped_new_and_legacy_roles_compile_without_wrong_pursuit_transfer(closed):
    _, request = captured_request(closed=closed)
    proposal = complete_proposal(request)
    assert not review.validate_proposal_sources(
        request, proposal, {e.handle.token for e in request.evidence}
    )
    parsed = _parse_belief_reconciliation_response(
        request, json.dumps({"response": proposal["response"]}).encode()
    )
    compiled = compile_reconciliation(request, parsed)
    assert compiled.goal_rejection is None
    goals = [call for call in compiled.calls if isinstance(call, GoalUpdateCall)]
    assert len(goals) == 2
    assert goals[0].contextual_objects == (handle(DESIGNER), handle(CHECKPOINT_REVIEWER))
    assert goals[1].contextual_objects == (handle(DESIGNER), handle(TECHNICAL_REVIEWER))
    assert goals[1].desired_state == request.goals[0].desired_state
    assert goals[1].inherit_prior_support is True
    assert request.goals[0].close_reason == ("achieved" if closed else None)
    assert all(call.goal != request.goals[1].handle for call in goals)
    assert OTHER_PERSON not in json.dumps(proposal) and INCIDENTAL not in json.dumps(proposal)
    packet = review.packet(request, proposal)
    assert (
        review.feedback(
            packet,
            {
                "complete": True,
                "reviewed_evidence": packet["trigger_evidence"],
                "gaps": [],
                "observations": [],
            },
        )
        is None
    )  # Scripted semantic judgment, not fresh-model completeness proof.


def test_wrong_pursuit_review_can_be_explicitly_corrected_without_changing_valid_goals():
    _, request = captured_request()
    proposal = complete_proposal(request)
    before = copy.deepcopy(proposal)
    packet = review.packet(request, proposal)
    source = request.evidence[2]
    wrong = {
        "complete": False,
        "reviewed_evidence": packet["trigger_evidence"],
        "observations": [],
        "gaps": [
            {
                "goal_index": 2,
                "goal": request.goals[1].handle.token,
                "evidence": source.handle.token,
                "quote": (
                    "The new program must retain the ability to decode and hash the old layout "
                    "before migrating it."
                ),
                "reason": "Incorrectly transfer a VK reviewer to a fee pursuit by shared topic.",
                "pursuit_support": [
                    {
                        "evidence": source.handle.token,
                        "quote": "Applied to STR-4122, the required flow is:",
                    }
                ],
            }
        ],
    }
    with pytest.raises(ValueError, match="issued basis"):
        review.feedback(packet, wrong)
    corrected = {
        **wrong,
        "complete": True,
        "gaps": [],
        "observations": [
            {
                "evidence": source.handle.token,
                "quote": wrong["gaps"][0]["quote"],
                "reason": "The migration review does not establish involvement in the EE fee pursuit.",
            }
        ],
    }
    assert review.feedback(packet, corrected) is None
    assert proposal == before  # Correcting review scope never discards valid role links.
