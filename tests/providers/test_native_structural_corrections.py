"""Issued structural corrections keep semantic siblings through native cold recovery."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexCliTimeout
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    SemanticToolName,
    reconciliation_request,
)
from fyralis.semantic_loop.belief_reconciliation import compile_reconciliation
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client
from tests.support.providers_native_belief_search import native_turn


def _fixture(kind):
    turn = native_turn()
    owner = turn.context.resolved_objects[0]
    source = turn.model_evidence_handles[0]
    other = owner.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="h_other"),
            "canonical_name": "Strata",
        }
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(update={"resolved_objects": (owner, other)}),
        }
    )
    response = {
        "kind": "finalize",
        "objects": [],
        "open_investigations": [],
        "investigation_decisions": [],
    }
    if kind == "state":
        entry = ObjectLocalStateEntryHandle(token="olste_capacity")
        turn = turn.model_copy(
            update={
                "object_local_states": (
                    ObjectLocalStateContext(
                        object_handle=owner.handle,
                        entries=(
                            ObjectLocalStateEntryContext(
                                entry=entry,
                                dimension="What is capacity?",
                                statement="Capacity is 14 jobs.",
                                supporting_evidence_handles=(source,),
                            ),
                        ),
                    ),
                )
            }
        )
        row = {
            "decision": "current",
            "stable_question": "What is capacity?",
            "current_answer": "Capacity is 15 jobs.",
            "admission_path": "existing_consequence",
            "consequence": "Capacity constrains release.",
            "basis_evidence_handles": [source.token],
            "contextual_objects": [],
        }
        sibling = {
            **row,
            "stable_question": "Who reviews release?",
            "current_answer": "Nora reviews release.",
        }
        response["objects"] = [
            {"object": owner.handle.token, "beliefs": [row, sibling], "remove": []}
        ]
        target = {"path": "/response/objects/0/beliefs/0", "kind": "state_belief"}
    else:
        turn = turn.model_copy(
            update={
                "capabilities": turn.capabilities | {RunCapability.GOAL},
                "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
                "goal_catalog_complete": True,
            }
        )
        row = {
            "operation": "add",
            "owner": other.handle.token,
            "desired_state": "Release Atlas after capacity review.",
            "standing": "inferred",
            "grounded_objects": [owner.handle.token],
            "contextual_objects": [],
            "basis_evidence": [source.token],
            "reason": "The source describes release work.",
        }
        sibling = {
            **row,
            "desired_state": "Retain the separate Strata rollout.",
            "reason": "The source describes a distinct rollout.",
        }
        response["goal_updates"] = [row, sibling]
        target = {"path": "/response/goal_updates/0", "kind": "goal_row"}
    return (
        turn,
        {"identity_batch": None, "response": response},
        {
            "code": "canonical_admission_rejected",
            "targets": [target],
        },
    )


def _exercise(kind):
    turn, previous, feedback = _fixture(kind)
    checkpoints, validations, compiled = [], [], []
    selected_question = (
        "What is capacity?" if kind == "state" else "Release Atlas after capacity review."
    )
    sibling_question = (
        "Who reviews release?" if kind == "state" else "Retain the separate Strata rollout."
    )
    semantic_field = "stable_question" if kind == "state" else "desired_state"
    answer_field = "current_answer" if kind == "state" else "reason"

    def validate(value):
        req = reconciliation_request(turn)
        parsed = _parse_belief_reconciliation_response(
            req, json.dumps({"response": value["response"]}).encode()
        )
        result = compile_reconciliation(req, parsed)
        assert result.goal_rejection is None
        compiled.append(result)
        validations.append(copy.deepcopy(value))

    def invoke(transport, restored=None):
        provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
        return provider.review_atomic_joint_proposal(
            turn,
            previous,
            feedback,
            current_turn=lambda: turn,
            validate_atomic_joint=validate,
            state_checkpoint=checkpoints.append,
            restored_state=restored,
        )

    def first(command, prompt, workspace, timeout, environment, abort=None):
        packet = json.loads(
            prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                "\nPROPOSAL_TARGET_REVIEW_JSON_END"
            )[0]
        )

        async def correct():
            async with client(command, environment) as sdk:
                draft = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
                # An unissued choice is actionable and cannot reach canonical validation.
                foreign = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "updates": [
                                        {"target": "Dnot-issued", "fields": {answer_field: "bad"}}
                                    ],
                                }
                            },
                        ),
                    )
                ).structured_content
                assert not foreign["settled"] and "current edit_targets" in str(foreign)
                assert validations == []
                # Selecting a real sibling does not authorize changing that sibling.
                denied = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "updates": [
                                        {
                                            "target": draft_choice(draft, label=sibling_question),
                                            "fields": {answer_field: "Silently changed sibling."},
                                        }
                                    ],
                                }
                            },
                        ),
                    )
                ).structured_content
                assert not denied["settled"] and "unselected sibling" in str(denied)
                assert validations == []
                pending = denied
                if kind == "state":
                    owner = next(
                        o
                        for o in draft["submission"]["response"]["objects"]
                        if any(b.get(semantic_field) == selected_question for b in o["beliefs"])
                    )
                    selected = next(
                        b for b in owner["beliefs"] if b.get(semantic_field) == selected_question
                    )
                    original_sibling = next(
                        b
                        for o in draft["submission"]["response"]["objects"]
                        for b in o["beliefs"]
                        if b.get(semantic_field) == sibling_question
                    )
                    issued_state = next(
                        o for o in packet["current_state"] if o["object"] == owner["object"]
                    )
                    existing = next(
                        b
                        for b in issued_state["current_beliefs"]
                        if b["stable_question"] == selected_question
                    )
                    replacement = {
                        **selected,
                        "belief": existing["belief"],
                        "inherit_prior_support": False,
                    }
                    replacement.pop("stable_question")
                    collection = draft_choice(
                        pending, kind="collection", label="beliefs", owner=owner["object"]
                    )
                else:
                    selected = next(
                        g
                        for g in draft["submission"]["response"]["goal_updates"]
                        if g[semantic_field] == selected_question
                    )
                    original_sibling = next(
                        g
                        for g in draft["submission"]["response"]["goal_updates"]
                        if g[semantic_field] == sibling_question
                    )
                    correct_owner = next(
                        o["object"]["token"]
                        for o in packet["issued_objects"]
                        if o["canonical_name"] == "Atlas"
                    )
                    replacement = {**selected, "owner": correct_owner}
                    collection = draft_choice(pending, kind="collection", label="goal_updates")
                # Replacing the selected row may append it after a sibling. The host
                # owns alignment; the actor does not count or reconstruct sibling rows.
                accepted = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "updates": [
                                        {
                                            "target": draft_choice(pending, label=sibling_question),
                                            "fields": {
                                                answer_field: original_sibling[answer_field]
                                            },
                                        }
                                    ],
                                    "removals": [draft_choice(pending, label=selected_question)],
                                    "additions": [{"target": collection, "value": replacement}],
                                }
                            },
                        ),
                    )
                ).structured_content
                assert accepted["settled"], accepted
                assert len(validations) == 1

        asyncio.run(correct())
        # Preserve a real acknowledged candidate while losing the terminal response.
        raise subprocess.TimeoutExpired(command, timeout)

    with pytest.raises(CodexCliTimeout):
        invoke(first)
    saved = copy.deepcopy(checkpoints[-1])
    assert saved["feedback"]["settled"]
    before = copy.deepcopy(validations[-1])

    def cold(command, prompt, workspace, timeout, environment, abort=None):
        assert "NATIVE DRAFT RECOVERY" in prompt

        async def finish():
            async with client(command, environment) as sdk:
                draft = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
                assert draft["requires_validation"] and draft["edit_targets"]
                receipt = (
                    await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {"updates": []},
                            },
                        ),
                    )
                ).structured_content
                assert receipt["settled"]
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(finish()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = invoke(cold, saved)
    assert result == before == validations[-1]
    assert len(validations) == 2
    if kind == "state":
        rows = result["response"]["objects"][0]["beliefs"]
        revised = next(b for b in rows if b["belief"] == "olste_capacity")
        assert revised["current_answer"] == "Capacity is 15 jobs."
        assert revised["stable_question"] is None
        assert (
            next(b for b in rows if b["stable_question"] == sibling_question)
            == (expand(previous)["response"]["objects"][0]["beliefs"][1])
        )
        assert compiled[-1].calls[0].revise[0].entry.token == "olste_capacity"
    else:
        rows = result["response"]["goal_updates"]
        revised = next(g for g in rows if g["desired_state"] == selected_question)
        original = expand(previous)["response"]["goal_updates"][0]
        assert revised["owner"] == "h_object_1"
        assert all(revised[key] == original[key] for key in ("goal", "operation", "desired_state"))
        assert (
            next(g for g in rows if g["desired_state"] == sibling_question)
            == (expand(previous)["response"]["goal_updates"][1])
        )
        assert all(call.tool == "update_goal" for call in compiled[-1].calls)


def test_selected_new_state_becomes_existing_entry_without_rebuilding_sibling():
    _exercise("state")


def test_selected_goal_owner_correction_preserves_pursuit_and_sibling():
    _exercise("goal")
