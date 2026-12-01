"""Issued Goal references survive native phase changes and permit narrow draft correction."""

import asyncio
import copy
import json
from types import MethodType

import pytest

from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.foundation import EvidenceId, HandleKind, PrincipalContext, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.retrieval import ContextObject, make_run_handle
from tests.providers.test_goal_reference_continuity import boundary, issued, proposal, read_all
from tests.providers.test_goal_source_batches import sdk_for
from tests.providers.test_goal_source_prerequisites import NativeSession, _case


def absent_original(*, partial=False, changed=False):
    body = "The dated original leaves the delivery prerequisite unknown. " * (500 if partial else 1)
    port, tools, after = boundary(body=body)
    first = tools["read_goal_reasoning"]({})
    old = issued(first)["handle"]
    page = tools["read_goal_source"]({"source": old})
    assert page["complete"] is not partial
    canonical = EvidenceId("same-immutable-original")
    current = make_run_handle(
        after.context.tenant_id, after.context.snapshot, HandleKind.EVIDENCE, canonical
    )
    original = after.context.visible_evidence[0].model_copy(update={"handle": current})
    if changed:
        original = original.model_copy(update={"content": original.content + " Changed."})
    after = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": (original,)}),
            "model_evidence_handles": (current,),
        }
    )
    port.identities[current.token] = canonical
    port.value = after.model_copy(
        update={
            "context": after.context.model_copy(update={"visible_evidence": ()}),
            "model_evidence_handles": (),
            "object_local_states": (),
        }
    )
    port.principal = PrincipalContext(
        tenant_id=after.context.tenant_id, principal_id="viewer", policy_version=1
    )
    port.turn.request, port.turn.read_evidence = after, None
    acquired, denied = [], [False]

    def exact(value):
        assert value == canonical
        if denied[0]:
            raise ValueError("Original permission was withdrawn")
        acquired.append(value)
        port.value = after

    port.turn.reacquire_evidence = exact
    port.acquire_original = MethodType(GoalReasoningSession.acquire_original, port)
    return port, tools, proposal(first, old), acquired, denied, current, original


@pytest.mark.parametrize("partial", [False, True])
def test_submit_rebinds_only_an_actually_read_prior_original_without_model_readdressing(partial):
    port, tools, result, acquired, _, current, original = absent_original(partial=partial)
    reply = tools["submit_goal_reasoning"](result)
    assert len(acquired) == 1
    if partial:
        assert reply["status"] == "rejected"
        assert 0 < reply["original_sources"][0]["read_through"] < len(original.content)
        read_all(tools, reply["original_sources"][0])
        reply = tools["submit_goal_reasoning"](result)
    assert reply == {"status": "completed"}
    (call,) = port.accepted[0].calls
    assert call.segments[0].citation_handles[0] == current
    assert call.goal_next.recommendation.basis_evidence == (current,)
    assert len(acquired) == 1
    assert original.content


def test_submit_prior_original_withdrawal_then_restore_and_changed_body_explicit_reread():
    port, tools, result, acquired, denied, _, _ = absent_original()
    denied[0] = True
    for _ in range(4):
        with pytest.raises(ValueError, match="withdrawn"):
            tools["submit_goal_reasoning"](result)
    assert not acquired and not port.accepted
    denied[0] = False
    assert tools["submit_goal_reasoning"](result) == {"status": "completed"}

    port, tools, result, acquired, _, current, original = absent_original(changed=True)
    with pytest.raises(ValueError, match="Prior original changed"):
        tools["submit_goal_reasoning"](result)
    assert len(acquired) == 1 and not port.accepted
    packet = tools["read_goal_reasoning"]({})
    card = issued(packet)
    assert not card["complete"] and card["read_through"] == 0
    read_all(tools, card)
    # The operator explicitly selects the changed current original; no old-body alias.
    corrected = copy.deepcopy(result)
    corrected["result"]["calls"][0]["segments"][0]["citation_handles"] = [current.token]
    corrected["result"]["calls"][0]["goal_next"]["recommendation"].update(
        basis_evidence=[current.token]
    )
    assert tools["submit_goal_reasoning"](corrected) == {"status": "completed"}
    assert original.content.endswith(" Changed.")


@pytest.mark.parametrize("limit,accepted", [(1, False), (2, True)])
def test_actual_mcp_preflights_every_handoff_acquisition_before_native_work(limit, accepted):
    port, tools, result, acquired, _, _, _ = absent_original()

    async def actor():
        with CodexSearchMcpServer(
            None, goal_reasoning_tools=tools, tool_call_limit=limit
        ) as server:
            async with sdk_for(server) as sdk:
                reply = await sdk.call_tool("submit_goal_reasoning", result)
                assert reply.is_error is not accepted
                if accepted:
                    assert reply.structured_content == {"status": "completed"}
                else:
                    assert "budget exhausted" in str(reply)
                assert server._call_ordinal == 2

    asyncio.run(actor())
    assert bool(acquired) is accepted and bool(port.accepted) is accepted


def correction_case(kind="Person"):
    turn, good = _case()
    person = ContextObject(
        handle=RunHandle(kind=HandleKind.OBJECT, token="person-alex"),
        kind="person",
        canonical_name="Alex Rivera",
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (
                        *turn.context.resolved_objects,
                        person,
                        person.model_copy(
                            update={
                                "handle": RunHandle(kind=HandleKind.OBJECT, token="person-bea"),
                                "canonical_name": "Bea Rivera",
                            }
                        ),
                    ),
                }
            )
        }
    )
    if kind == "Person":
        intervention = {
            "person": person.handle.token,
            "kind": "confirm",
            "reason": "Timing is unknown.",
            "action": "Confirm issuer timing.",
            "intended_effect": "Clarify timing.",
            "priority": "uncertain",
            "priority_reason": "No urgency established.",
            "basis_evidence": ["e1"],
        }
        good["calls"][0]["goal_gap"]["conditions"][0]["interventions"] = [
            copy.deepcopy(intervention),
            copy.deepcopy(intervention),
        ]
        good["calls"][0]["goal_gap"]["conditions"][0]["interventions"][0]["person"] = "person-bea"
    broken = copy.deepcopy(good)
    if kind == "Person":
        broken["calls"][0]["goal_gap"]["conditions"][0]["interventions"][1]["person"] = "typo"
    else:
        broken["calls"][0]["segments"][0]["citation_handles"] = ["typo"]
    port = NativeSession(turn)
    tools = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex")
    )._goal_reasoning_tools(port)
    packet = tools["read_goal_reasoning"]({})
    for card in packet["original_sources"]:
        read_all(tools, card)
    return port, tools, turn, good, broken


@pytest.mark.parametrize("kind,desired", [("Person", "person-alex"), ("Evidence", "e1")])
def test_sdk_narrow_reference_repair_preserves_every_valid_draft_sibling(kind, desired):
    port, tools, turn, good, broken = correction_case(kind)
    original = copy.deepcopy(broken)

    async def actor():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                rejected = (
                    await sdk.call_tool("submit_goal_reasoning", {"result": broken})
                ).structured_content
                correction = rejected["reference_correction"]
                assert rejected["reference_issue"]["kind"] == kind
                if kind == "Person":
                    assert (
                        next(c for c in correction["choices"] if c["handle"] == desired)[
                            "canonical_name"
                        ]
                        == "Alex Rivera"
                    )
                choice = next(c["choice"] for c in correction["choices"] if c["handle"] == desired)
                rejected_choice = (
                    await sdk.call_tool(
                        "correct_goal_reasoning",
                        {
                            "choice": "invented",
                        },
                    )
                ).structured_content
                assert rejected_choice["status"] == "rejected"
                repaired = (
                    await sdk.call_tool(
                        "correct_goal_reasoning",
                        {
                            "choice": choice,
                        },
                    )
                ).structured_content
                assert repaired == {"status": "completed"}, repaired.get("reason")

    asyncio.run(actor())
    assert broken == original
    (call,) = port.accepted[0].calls
    parsed = _parse_transport_response(turn, json.dumps(good).encode(), strict_goal_gap=True)
    assert call == parsed.calls[0]


def test_narrow_repair_expires_on_new_question_or_replaced_full_draft():
    port, tools, _, _, broken = correction_case()
    rejected = tools["submit_goal_reasoning"]({"result": broken})
    correction = rejected["reference_correction"]
    turn = port.turn.current_turn()
    changed = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "snapshot": turn.context.snapshot.model_copy(
                        update={"scope_id": "another-question"}
                    ),
                }
            )
        }
    )
    port.turn.current_turn = lambda: changed
    with pytest.raises(ValueError, match="stale"):
        tools["correct_goal_reasoning"](
            {
                "correction_id": correction["correction_id"],
                "choice": "c1",
            }
        )
    assert not port.accepted
    port.turn.current_turn = lambda: turn
    new = tools["submit_goal_reasoning"]({"result": broken})["reference_correction"]
    with pytest.raises(ValueError, match="stale"):
        tools["correct_goal_reasoning"](
            {
                "correction_id": correction["correction_id"],
                "choice": "c1",
            }
        )
    choice = next(row["choice"] for row in new["choices"] if row["handle"] == "person-alex")
    assert tools["correct_goal_reasoning"](
        {
            "correction_id": new["correction_id"],
            "choice": choice,
        }
    ) == {"status": "completed"}


def test_narrow_reference_corrections_chain_then_preserve_complete_result():
    port, tools, turn, good, broken = correction_case()
    broken["calls"][0]["segments"][0]["citation_handles"] = ["another-typo"]
    rejected = tools["submit_goal_reasoning"]({"result": broken})
    previous = []
    for desired in ("person-alex", "e1"):
        correction = rejected["reference_correction"]
        assert correction["correction_id"] not in previous
        previous.append(correction["correction_id"])
        choice = next(row["choice"] for row in correction["choices"] if row["handle"] == desired)
        rejected = tools["correct_goal_reasoning"](
            {
                "correction_id": correction["correction_id"],
                "choice": choice,
            }
        )
    assert rejected == {"status": "completed"}
    assert port.accepted[0] == _parse_transport_response(
        turn, json.dumps(good).encode(), strict_goal_gap=True
    )


def test_changed_current_eligibility_denies_old_repair_choice_then_explicit_draft_completes():
    port, tools, turn, good, broken = correction_case()
    rejected = tools["submit_goal_reasoning"]({"result": broken})
    correction = rejected["reference_correction"]
    choice = next(row["choice"] for row in correction["choices"] if row["handle"] == "person-alex")
    changed = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": tuple(
                        obj
                        for obj in turn.context.resolved_objects
                        if obj.handle.token != "person-alex"
                    ),
                }
            )
        }
    )
    port.turn.current_turn = lambda: changed
    again = tools["correct_goal_reasoning"](
        {
            "correction_id": correction["correction_id"],
            "choice": choice,
        }
    )
    assert again["status"] == "rejected" and not port.accepted
    assert all(row["handle"] != "person-alex" for row in again["reference_correction"]["choices"])
    good["calls"][0]["goal_gap"]["conditions"][0]["interventions"] = []
    assert tools["submit_goal_reasoning"]({"result": good}) == {"status": "completed"}


def test_arbitrary_extra_dictionary_cannot_trigger_a_prior_original_acquisition():
    port, tools, result, acquired, _, _, _ = absent_original()
    old = result["result"]["calls"][0]["segments"][0]["citation_handles"][0]
    invalid = {
        "calls": [{"tool": "abstain", "reason": "No supported answer."}],
        "extra": {"citation_handles": [old]},
    }
    work = tools["_goal_submission_work"](
        {
            "tool": "submit_goal_reasoning",
            "arguments": {"result": invalid},
        }
    )
    assert work["additional_calls"] == 0 and not acquired and not port.accepted


def test_exhausted_format_allowance_precedes_any_implicit_original_acquisition():
    port, tools, result, acquired, _, _, _ = absent_original()
    bad = copy.deepcopy(result)
    bad["result"]["calls"][0]["segments"][0]["citation_handles"] = ["unissued"]
    bad["result"]["calls"][0]["goal_next"]["recommendation"]["basis_evidence"] = ["unissued"]
    for _ in range(3):
        assert tools["submit_goal_reasoning"](bad)["status"] == "rejected"
    assert not acquired
    with pytest.raises(CodexCliProtocolError, match="format correction exhausted"):
        tools["_goal_submission_work"](
            {
                "tool": "submit_goal_reasoning",
                "arguments": result,
            }
        )
    with pytest.raises(CodexCliProtocolError, match="format correction exhausted"):
        tools["submit_goal_reasoning"](result)
    assert not acquired and not port.accepted
