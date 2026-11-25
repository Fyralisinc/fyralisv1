"""Native delivery keeps untouched beliefs without retransmitting their text."""

import asyncio
import copy
import json
from types import SimpleNamespace

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.assimilation_handles import AssimilationHandles
from fyralis.providers.codex_cli import _belief_reconciliation_payload, _native_repair_prompt
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.identity_wire import (
    RECONCILIATION_DELTA_GUIDANCE,
    ReconciliationDelta,
    reconciliation_belief_upserts,
)
from fyralis.semantic_loop import reconciliation_request
from tests.support.providers_native_belief_search import native_turn


def _consume_owner(previous, patch):
    """Independent host view consumer; complete entries replace earlier versions."""
    current = {
        key: copy.deepcopy(value) for key, value in patch.items() if key != "current_beliefs"
    }
    if "current_beliefs" in previous:
        current["current_beliefs"] = copy.deepcopy(previous["current_beliefs"])
    for field, value in patch.items():
        if field != "current_beliefs" or isinstance(value, list):
            current[field] = copy.deepcopy(value)
            continue
        beliefs = {row["belief"]: row for row in current.get("current_beliefs", [])}
        for key in value["remove"]:
            beliefs.pop(key)
        for row in value["upsert"]:
            complete = copy.deepcopy(row)
            reference = complete.pop("current_answer_from_belief", None)
            if reference is not None:
                assert reference == row["belief"]
                complete["current_answer"] = beliefs[reference]["current_answer"]
            beliefs[row["belief"]] = complete
        order = value.get("order", list(beliefs))
        current[field] = [beliefs[key] for key in order]
    return current


def test_existing_owner_delivers_only_changed_beliefs_with_exact_membership_and_order():
    untouched = {
        "belief": "B1",
        "stable_question": "Readiness?",
        "current_answer": "Retained answer. " * 400,
        "formation_mode": "observed",
    }
    old = {
        "object": "O1",
        "write_scope": "direct",
        "current_beliefs": [
            untouched,
            {"belief": "B2", "stable_question": "Old issue?", "current_answer": "Blocked."},
        ],
    }
    new_belief = {"belief": "B3", "stable_question": "Capacity?", "current_answer": "Unknown."}
    after = {**old, "current_beliefs": [new_belief, untouched]}
    tracker = ReconciliationDelta({"objects": [old]})
    patch = tracker.update({"objects": [after]})["objects"]["upsert"][0]
    assert patch == {
        "object": "O1",
        "write_scope": "direct",
        "current_beliefs": {
            "remove": ["B2"],
            "upsert": [new_belief],
            "order": ["B3", "B1"],
        },
    }
    assert untouched["current_answer"] not in json.dumps(patch)
    assert reconciliation_belief_upserts(patch) == [new_belief]
    assert _consume_owner(old, patch) == after
    assert tracker.update({"objects": [after]}) == {}
    corrected = {
        **after,
        "current_beliefs": [
            {**new_belief, "current_answer": "Two machines available."},
            untouched,
        ],
    }
    correction = tracker.update({"objects": [corrected]})["objects"]["upsert"][0]
    assert correction["current_beliefs"] == {
        "remove": [],
        "upsert": [{**new_belief, "current_answer": "Two machines available."}],
    }
    assert _consume_owner(after, correction) == corrected
    assert reconciliation_belief_upserts(old) == old["current_beliefs"]
    assert reconciliation_belief_upserts({"object": "O1"}) == []


def test_belief_metadata_change_and_reordering_do_not_repeat_answer_or_look_new():
    old = {
        "object": "O1",
        "current_beliefs": [
            {"belief": "B1", "current_answer": "Preserved source-backed answer.", "basis": ["E1"]},
            {"belief": "B2", "current_answer": "Another answer."},
        ],
    }
    after = {
        **old,
        "current_beliefs": [
            old["current_beliefs"][1],
            {**old["current_beliefs"][0], "basis": ["E1", "E2"]},
        ],
    }
    patch = ReconciliationDelta({"objects": [old]}).update({"objects": [after]})
    owner = patch["objects"]["upsert"][0]
    assert owner["current_beliefs"] == {
        "remove": [],
        "upsert": [{"belief": "B1", "basis": ["E1", "E2"], "current_answer_from_belief": "B1"}],
        "order": ["B2", "B1"],
    }
    assert "Preserved source-backed answer." not in json.dumps(patch)
    assert "Another answer." not in json.dumps(patch)
    assert _consume_owner(old, owner) == after
    seen = {row["belief"] for row in old["current_beliefs"]}
    assert [row for row in reconciliation_belief_upserts(owner) if row["belief"] not in seen] == []
    empty = ReconciliationDelta({"objects": [old]}).update(
        {"objects": [{**old, "current_beliefs": []}]}
    )["objects"]["upsert"][0]
    assert _consume_owner(old, empty)["current_beliefs"] == []
    assert reconciliation_belief_upserts(empty) == []


def test_complete_changed_entry_drops_removed_fields_without_resending_other_entries():
    beliefs = [
        {
            "belief": f"B{i}",
            "stable_question": f"Question {i}?",
            "current_answer": f"Answer {i}. " * 300,
            "basis": ["E1"],
        }
        for i in range(128)
    ]
    beliefs[7]["old_orientation"] = "This field no longer exists."
    old = {"object": "O1", "write_scope": "direct", "current_beliefs": beliefs}
    changed = {key: value for key, value in beliefs[7].items() if key != "old_orientation"}
    changed["basis"] = ["E1", "E2"]
    after = {**old, "current_beliefs": [*beliefs[:7], changed, *beliefs[8:]]}
    unrelated = {
        "object": "O2",
        "current_beliefs": [
            {
                "belief": "Other",
                "current_answer": "Unrelated supported answer." * 1000,
            }
        ],
    }
    tracker = ReconciliationDelta({"objects": [old, unrelated]})
    delta = tracker.update({"objects": [after, unrelated]})
    assert len(delta["objects"]["upsert"]) == 1
    patch = delta["objects"]["upsert"][0]
    displayed = {key: value for key, value in changed.items() if key != "current_answer"}
    displayed["current_answer_from_belief"] = changed["belief"]
    assert reconciliation_belief_upserts(patch) == [displayed]
    assert _consume_owner(old, patch) == after
    assert "old_orientation" not in json.dumps(patch)
    assert beliefs[6]["current_answer"] not in json.dumps(patch)
    assert "Unrelated supported answer." not in json.dumps(patch)
    assert len(json.dumps(delta)) < len(json.dumps(changed)) + 500
    assert tracker.update({"objects": [after, unrelated]}) == {}
    patch["current_beliefs"]["upsert"][0]["basis"].append("foreign")
    assert after["current_beliefs"][7]["basis"] == ["E1", "E2"]


def test_nested_belief_delta_survives_native_mcp_references_and_correction_prompt():
    old = {
        "object": "owner",
        "current_beliefs": [
            {"belief": "old-belief", "current_answer": "Retain this answer."},
        ],
    }
    added = {"belief": "new-belief", "current_answer": "New supported answer.", "basis": ["source"]}
    after = {**old, "current_beliefs": [*old["current_beliefs"], added]}
    references = AssimilationHandles()
    shown_old = references.issue(old)
    delivery = ReconciliationDelta({"objects": [old]})
    canonical = delivery.update({"objects": [after]})

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            result = await session.call_tool("search_memory", {"questions": ["Find capacity"]})
            assert not result.is_error
            shown = result.structured_content["context_delta"]
            assert references.decode(shown) == canonical
            merged = _consume_owner(shown_old, shown["objects"]["upsert"][0])
            assert merged == references.issue(after)
            assert "Retain this answer." not in json.dumps(result.model_dump(mode="json"))
            upserts = reconciliation_belief_upserts(shown["objects"]["upsert"][0])
            assert len(upserts) == 1
            assert references.decode(upserts[0])["belief"] == "new-belief"
            repair = _native_repair_prompt({"code": "canonical_admission_rejected"}, shown)
            packet = json.loads(repair.split("\n", 2)[2])
            assert RECONCILIATION_DELTA_GUIDANCE in packet["instruction"]
            assert packet["context_delta"] == shown

    with CodexSearchMcpServer(
        lambda _: SimpleNamespace(model_dump=lambda **_: {}),
        refresh_context=lambda: canonical,
        references=references,
    ) as server:
        asyncio.run(exercise(server))


def test_author_receives_explicit_state_coverage_and_clears_resolved_omissions():
    turn = native_turn()
    initial = _belief_reconciliation_payload(reconciliation_request(turn))
    assert "state_discovery_omissions" not in initial
    code = "additional_authorized_state_scopes_not_in_current_mutation_head"
    partial = _belief_reconciliation_payload(
        reconciliation_request(
            turn.model_copy(
                update={
                    "state_discovery_omissions": (code,),
                }
            )
        )
    )
    assert partial["state_discovery_omissions"] == [code]
    delivery = ReconciliationDelta(initial)
    assert delivery.update(partial)["state_discovery_omissions"] == {"replace": [code]}
    assert delivery.update(partial) == {}
    assert delivery.update(initial)["state_discovery_omissions"] == {"replace": None}
    assert "do not infer absent knowledge" in RECONCILIATION_DELTA_GUIDANCE
