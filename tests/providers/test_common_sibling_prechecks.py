"""Known Goal/inquiry mechanical faults correct inside the actual common native roots."""

import asyncio
import copy
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from jsonschema import validate

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, SemanticToolName, reconciliation_request
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from fyralis.semantic_loop.goals import GoalContext, GoalHandle
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    InvestigationActivationRoute,
    InvestigationHandle,
)
from tests.providers.test_native_state_precheck_laws import law_case, validated_turn
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client


def sibling_case(kind):
    turn, payload, owner, _, _ = law_case()
    for row in payload["response"]["objects"][0]["beliefs"]:
        row.pop("contextual_objects", None)
    source = turn.context.visible_evidence[0].handle
    known_goal = "goal:" + "a" * 24
    known_inquiry = "ih_current"
    if "goal" in kind:
        turn = turn.model_copy(
            update={
                "capabilities": turn.capabilities | {RunCapability.GOAL},
                "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
                "goals": (
                    GoalContext(
                        handle=GoalHandle(token=known_goal),
                        owner=owner,
                        desired_state="Deliver the Atlas milestone.",
                        standing="inferred",
                        basis_evidence=(source,),
                        version=1,
                    ),
                ),
            }
        )
        valid = {
            "operation": "revise",
            "goal": known_goal,
            "owner": None,
            "desired_state": "Deliver the Atlas milestone.",
            "standing": "inferred",
            "grounded_objects": [],
            "basis_evidence": [source.token],
            "inherit_prior_support": False,
            "close_reason": None,
            "reason": "Retain this source-backed pursuit.",
        }
        payload["response"]["goal_updates"] = [copy.deepcopy(valid)]
        if kind == "unknown_goal":
            payload["response"]["goal_updates"][0]["goal"] = "goal:" + "f" * 24
        else:
            payload["response"]["goal_updates"].append(copy.deepcopy(valid))
    else:
        turn = turn.model_copy(
            update={
                "allowed_tools": (*turn.allowed_tools, SemanticToolName.CONTINUE_INVESTIGATION),
                "activated_investigations": (
                    ActivatedInvestigation(
                        handle=InvestigationHandle(token=known_inquiry),
                        focus_object_handles=(owner,),
                        question="Who supplies the missing approval?",
                        materiality="Blocks access.",
                        resolution_need="The governing approval decision.",
                        created_at=datetime(2026, 10, 1, tzinfo=UTC),
                        created_evidence_sequence=1,
                        last_evaluated_evidence_sequence=1,
                        matching_evidence_handles=(source,),
                        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
                    ),
                ),
            }
        )
        valid = {
            "investigation": known_inquiry,
            "disposition": "keep_open",
            "reason": "The decision is still needed.",
            "evidence_handles": [source.token],
            "working_state": "Approval remains unclear.",
            "next_needed": "Read the governing decision.",
            "durability": None,
        }
        payload["response"]["investigation_decisions"] = [copy.deepcopy(valid)]
        if kind == "unknown_inquiry":
            payload["response"]["investigation_decisions"][0]["investigation"] = "ih_unissued"
        else:
            payload["response"]["investigation_decisions"][0].update(
                disposition="resolved",
                working_state=None,
                next_needed=None,
                durability="local_only",
            )
    return validated_turn(turn), payload, valid


@pytest.mark.parametrize("shared", [False, True], ids=["ordinary", "shared"])
@pytest.mark.parametrize(
    "kind", ["unknown_goal", "duplicate_goal", "unknown_inquiry", "unallowed_inquiry"]
)
def test_common_native_sibling_rejection_corrects_then_completes_without_losing_state(shared, kind):
    turn, payload, valid = sibling_case(kind)
    if not shared:
        payload.pop("identity_batch")
    original_state = copy.deepcopy(payload["response"]["objects"])
    seen = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        issued = valid["goal"] if "goal" in kind else valid["investigation"]
        assert issued in prompt  # The scripted choice must actually be delivered.

        async def interact():
            async with client(command, environment) as sdk:
                tool = next(
                    t for t in (await sdk.list_tools()).tools if t.name == "stage_state_changes"
                )
                validate({"submission": payload}, tool.input_schema)
                rejected = (
                    await assess_fixture_support(
                        sdk, await sdk.call_tool("stage_state_changes", {"submission": payload})
                    )
                ).structured_content
                assert not rejected["settled"], rejected
                seen.append(rejected)
                field = "goal" if "goal" in kind else "investigation"
                target = next(
                    row["target"]
                    for row in rejected["edit_targets"]
                    if row["kind"] == "fields" and field in row.get("fields", ())
                )
                if kind == "unknown_goal":
                    collection = next(
                        row["target"]
                        for row in rejected["edit_targets"]
                        if row["kind"] == "collection" and row["label"] == "goal_updates"
                    )
                    edits = {
                        "removals": [target],
                        "additions": [{"target": collection, "value": valid}],
                    }
                elif kind == "duplicate_goal":
                    edits = {"removals": [target]}
                else:
                    edits = {"updates": [{"target": target, "fields": valid}]}
                accepted = (
                    await assess_fixture_support(
                        sdk, await sdk.call_tool("amend_state_changes", {"amendment": edits})
                    )
                ).structured_content
                assert accepted["settled"], accepted
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(interact()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    if shared:
        output = provider.reconcile_identity_batch(
            turn,
            [],
            lambda _: None,
            lambda _: {"state_ready": True, "local_to_object_ids": {}},
            lambda _: {},
            lambda: turn,
        )
    else:
        output = provider.reconcile_beliefs_with_search(turn, lambda _: None, lambda: turn)
    assert len(seen) == 1
    assert (
        output.objects[0].beliefs[0].statement == original_state[0]["beliefs"][0]["current_answer"]
    )
    if "goal" in kind:
        assert len(output.goal_updates) == 1 and output.goal_updates[0].goal.token == valid["goal"]
        assert output.goal_rejection is None
    else:
        assert output.investigation_decisions[0].investigation.token == valid["investigation"]
    compiled = compile_reconciliation(reconciliation_request(turn), output)
    assert any(call.tool == SemanticToolName.UPDATE_OBJECT_STATE for call in compiled.calls)


def joint_local_case():
    turn, payload, owner, _, _ = law_case()
    turn = turn.model_copy(
        update={
            "capabilities": turn.capabilities | {RunCapability.GOAL},
            "allowed_tools": (
                *turn.allowed_tools,
                SemanticToolName.UPDATE_GOAL,
                SemanticToolName.OPEN_INVESTIGATION,
            ),
        }
    )
    turn = validated_turn(turn)
    payload["identity_batch"] = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "mention": {"text": "New project", "passage": "S1/P1"},
                            "local_id": "N1",
                            "name": "New project",
                            "kind": "project",
                            "reason": "Named project; S1/N1 remains prose here.",
                        }
                    ]
                },
            }
        ],
        "finish": True,
    }
    payload["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = ["S1/N1"]
    payload["response"]["objects"][0]["beliefs"][0]["current_answer"] = (
        "Literal h_pending_53312f4e31 and S1/N1 remain in this answer."
    )
    new_row = copy.deepcopy(payload["response"]["objects"][0])
    new_row.update(object="S1/N1")
    new_row["beliefs"][0].update(
        belief=None,
        stable_question="New project requirement?",
        current_answer="The new project needs an access milestone.",
        inherit_prior_support=False,
        admission_path="direct_durable",
        contextual_objects=[],
    )
    payload["response"]["objects"].append(new_row)
    payload["response"]["goal_updates"] = [
        {
            "operation": "add",
            "goal": None,
            "owner": "S1/N1",
            "desired_state": "Deliver the access milestone described as S1/N1.",
            "standing": "inferred",
            "grounded_objects": ["S1/N1"],
            "contextual_objects": [],
            "basis_evidence": ["h_trigger"],
            "inherit_prior_support": False,
            "close_reason": None,
            "reason": "Source-backed intent.",
        }
    ]
    payload["response"]["open_investigations"] = [
        {
            "focus_objects": ["S1/N1"],
            "question": "Who supplies approval for S1/N1?",
            "materiality": "The access milestone is blocked.",
            "resolution_need": "A governing decision.",
            "reviewed_investigation_ids": [],
            "novelty_reason": "A distinct unresolved decision.",
            "reuse_investigation_id": None,
            "seed_evidence_handles": ["h_trigger"],
        }
    ]
    return turn, payload, owner


def test_declared_local_state_goal_and_inquiry_validate_without_binding_then_bind_exactly():
    from fyralis.foundation import HandleKind, ObjectId
    from fyralis.providers import parse_belief_reconciliation_response, validate_known_state
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import resolve_initial_state

    turn, payload, owner = joint_local_case()
    request = reconciliation_request(turn, identity_pending=True)
    original = copy.deepcopy(payload)
    original_request = request.model_dump_json()
    assert validate_known_state(payload, request) == payload
    assert request.model_dump_json() == original_request
    assert all(row.object.token != "S1/N1" for row in request.object_catalog)
    identifier = ObjectId("00000000-0000-0000-0000-000000000009")
    created = make_run_handle(
        turn.context.tenant_id, turn.context.snapshot, HandleKind.OBJECT, identifier
    )
    bound_turn = turn.model_copy(
        update={
            "object_state_target_handles": (*turn.object_state_target_handles, created),
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (
                        *turn.context.resolved_objects,
                        turn.context.resolved_objects[0].model_copy(
                            update={
                                "handle": created,
                                "canonical_name": "New project",
                                "kind": "project",
                            }
                        ),
                    )
                }
            ),
        }
    )
    bound_turn = validated_turn(bound_turn)
    bound = json.loads(
        resolve_initial_state(
            copy.deepcopy(payload),
            {
                "local_to_object_ids": {"S1": {"N1": identifier}},
            },
            bound_turn,
        )
    )
    context = reconciliation_request(bound_turn)
    parsed = parse_belief_reconciliation_response(
        context, json.dumps({"response": bound["response"]}).encode()
    )
    compiled = compile_reconciliation(context, parsed)
    assert (
        next(call for call in compiled.calls if call.tool == SemanticToolName.UPDATE_GOAL).owner
        == created
    )
    assert (
        next(
            call for call in compiled.calls if call.tool == SemanticToolName.UPDATE_GOAL
        ).desired_state
        == (payload["response"]["goal_updates"][0]["desired_state"])
    )
    assert next(
        call for call in compiled.calls if call.tool == SemanticToolName.OPEN_INVESTIGATION
    ).focus_objects == (created,)
    assert next(
        call
        for call in compiled.calls
        if call.tool == SemanticToolName.UPDATE_OBJECT_STATE and call.object == owner
    ).revise[0].contextual_objects == (created,)
    assert (
        next(
            call
            for call in compiled.calls
            if call.tool == SemanticToolName.UPDATE_OBJECT_STATE and call.object == created
        )
        .add[0]
        .statement
        == "The new project needs an access milestone."
    )
    assert payload == original


@pytest.mark.parametrize(
    "place",
    [
        "owner",
        "context",
        "goal",
        "inquiry",
        "duplicate_declaration",
        "private_placeholder",
        "unknown_placeholder",
    ],
)
def test_provisional_validation_does_not_authorize_undeclared_or_duplicate_local_references(place):
    from fyralis.providers import validate_known_state

    turn, payload, _ = joint_local_case()
    if place == "owner":
        payload["response"]["objects"][1]["object"] = "S2/N1"
    elif place == "context":
        payload["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = ["S2/N1"]
    elif place == "goal":
        payload["response"]["goal_updates"][0]["owner"] = "S2/N1"
    elif place == "inquiry":
        payload["response"]["open_investigations"][0]["focus_objects"] = ["S2/N1"]
    elif place == "private_placeholder":
        payload["response"]["goal_updates"][0]["owner"] = "h_pending_53312f4e31"
    elif place == "unknown_placeholder":
        payload["response"]["goal_updates"][0]["owner"] = "h_pending_unissued"
    else:
        declarations = payload["identity_batch"]["sources"][0]["decisions"]["proposals"]
        declarations.append(copy.deepcopy(declarations[0]))
    original = copy.deepcopy(payload)
    with pytest.raises(ValueError):
        validate_known_state(payload, reconciliation_request(turn, identity_pending=True))
    assert payload == original


@pytest.mark.parametrize("field", ["owner", "grounded_objects", "contextual_objects"])
@pytest.mark.parametrize(
    "submitted", ["S21/N2", "h_unissued_object", "h_pending_5332312f5332312f4e31"]
)
def test_goal_object_reference_feedback_corrects_exact_field_before_settlement(field, submitted):
    from fyralis.providers.state_review_session import StateReviewSession

    turn, payload, owner = joint_local_case()
    source = payload["identity_batch"]["sources"][0]
    source["source"] = "S21"
    creation = source["decisions"]["proposals"][0]
    creation["local_id"] = "S21/N1"
    creation["mention"]["passage"] = "S21/P1"
    declared = "S21/N1"
    payload["response"]["objects"] = payload["response"]["objects"][:1]
    payload["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    payload["response"]["open_investigations"] = []
    goal = payload["response"]["goal_updates"][0]
    goal.update(owner=owner.token, grounded_objects=[owner.token], contextual_objects=[])
    goal[field] = submitted if field == "owner" else [submitted]
    original_state = copy.deepcopy(payload["response"]["objects"])
    original = copy.deepcopy(payload)
    request = reconciliation_request(turn, identity_pending=True)
    original_request = request.model_dump_json()
    checkpoints = []
    session = StateReviewSession(lambda: request, checkpoint=checkpoints.append)

    rejected = session.stage_issued(payload)
    assert not rejected["settled"]
    path = f"/response/goal_updates/0/{field}" + ("" if field == "owner" else "/0")
    assert rejected["canonical_feedback"]["targets"] == [{"path": path, "kind": "goal_row"}]
    assert submitted in rejected["canonical_feedback"]["error"]
    assert "source-qualified creation reference" in rejected["canonical_feedback"]["error"]
    target = next(
        row["target"]
        for row in rejected["edit_targets"]
        if row["kind"] == "fields" and "goal" in row.get("fields", ())
    )
    # Recovery uses the same issued edit and current authorization after interruption.
    restored = StateReviewSession(lambda: request, restored=checkpoints[-1])
    settled = restored.amend_issued(
        {
            "updates": [
                {
                    "target": target,
                    "fields": {
                        field: declared if field == "owner" else [declared],
                    },
                }
            ],
        }
    )
    assert settled["settled"], settled
    restored.read_issued({})
    final = restored.finalize({"result": {"done": True}})
    assert final["response"]["goal_updates"][0][field] == (
        declared if field == "owner" else [declared]
    )
    assert final["response"]["objects"] == original_state
    assert payload == original and request.model_dump_json() == original_request
