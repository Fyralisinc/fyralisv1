"""Lossless entry deltas and deduplicated Goal page membership on the provider wire."""

import copy
import json
from types import SimpleNamespace

from fyralis.providers import goal_wire
from fyralis.providers.identity_wire import ReconciliationDelta, state_entry_upserts
from fyralis.semantic_loop.goals import GoalHandle
from tests.providers.test_goal_reconciliation import request


def test_ordinary_reconciliation_prompt_explains_entry_delta_merge():
    from fyralis.providers.codex_cli import _belief_reconciliation_prompt

    prompt = _belief_reconciliation_prompt(request())
    assert "current_beliefs:{remove,upsert,order?}" in prompt
    assert "replace/add the complete upsert" in prompt
    assert "an empty delta preserves it" in prompt


def apply_objects(context, delta):
    """Independent model of the documented merge protocol, used only for proof."""
    result = copy.deepcopy(context)
    rows = {owner["object"]: owner for owner in result["objects"]}
    for handle in delta.get("objects", {}).get("remove", []):
        rows.pop(handle)
    for patch in delta.get("objects", {}).get("upsert", []):
        owner = rows.setdefault(patch["object"], {})
        patch = copy.deepcopy(patch)
        entries = patch.pop("current_beliefs", "absent")
        owner.update(patch)
        if isinstance(entries, dict):
            prior = {entry["belief"]: entry for entry in owner.get("current_beliefs", [])}
            for handle in entries["remove"]:
                prior.pop(handle)
            for entry in entries["upsert"]:
                prior[entry["belief"]] = entry
            owner["current_beliefs"] = [
                prior[handle] for handle in entries.get("order", list(prior))
            ]
        elif entries != "absent":
            owner["current_beliefs"] = entries
    result["objects"] = list(rows.values())
    return result


def test_entry_delta_reconstructs_changes_removals_insertions_and_order():
    initial = {
        "objects": [
            {
                "object": "owner",
                "write_scope": "direct",
                "current_beliefs": [
                    {"belief": "a", "current_answer": "Unchanged answer"},
                    {"belief": "b", "current_answer": "Old answer", "old_field": "removed"},
                    {"belief": "c", "current_answer": "Removed answer"},
                ],
            }
        ]
    }
    revised = copy.deepcopy(initial)
    revised["objects"][0]["current_beliefs"] = [
        {"belief": "d", "current_answer": "New answer"},
        {"belief": "b", "current_answer": "Revised answer"},
        initial["objects"][0]["current_beliefs"][0],
    ]
    delivery = ReconciliationDelta(initial)
    delta = delivery.update(revised)
    patch = delta["objects"]["upsert"][0]
    assert patch["current_beliefs"]["remove"] == ["c"]
    assert [item["belief"] for item in state_entry_upserts(patch)] == ["d", "b"]
    assert patch["current_beliefs"]["order"] == ["d", "b", "a"]
    assert "Unchanged answer" not in json.dumps(delta)
    assert apply_objects(initial, delta) == revised
    assert delivery.update(revised) == {}
    empty = copy.deepcopy(revised)
    empty["objects"][0]["current_beliefs"] = []
    empty_delta = delivery.update(empty)
    assert apply_objects(revised, empty_delta) == empty
    assert state_entry_upserts(empty_delta["objects"]["upsert"][0]) == []
    assert initial["objects"][0]["current_beliefs"][1]["old_field"] == "removed"


def test_entry_delta_retains_new_owner_lists_and_delivers_reordering_without_text():
    first = {"objects": []}
    second = {"objects": [{"object": "o", "current_beliefs": [{"belief": "a"}, {"belief": "b"}]}]}
    delivery = ReconciliationDelta(first)
    delta = delivery.update(second)
    assert isinstance(delta["objects"]["upsert"][0]["current_beliefs"], list)
    assert apply_objects(first, delta) == second
    third = copy.deepcopy(second)
    third["objects"][0]["current_beliefs"].reverse()
    delta = delivery.update(third)
    assert delta["objects"]["upsert"][0]["current_beliefs"] == {
        "remove": [],
        "upsert": [],
        "order": ["b", "a"],
    }
    assert apply_objects(second, delta) == third
    assert delivery.update({"objects": []}) == {"objects": {"remove": ["o"], "upsert": []}}


def test_goal_pages_share_definitions_without_losing_membership_metadata_or_versions():
    current = (
        request(existing=True)
        .goals[0]
        .model_copy(update={"version": 2, "desired_state": "Unique current outcome"})
    )
    historical = current.model_copy(
        update={
            "handle": GoalHandle(token="goal-historical"),
            "version": 1,
            "desired_state": "Unique earlier outcome",
        }
    )
    latest = current.model_dump(mode="json")
    earlier = historical.model_dump(mode="json")
    pages = (
        {
            "goals": [latest],
            "history": [],
            "complete": False,
            "next_cursor": "opaque-next",
            "publication_sequence": 8,
            "scope": {"owner": current.owner.token},
        },
        {
            "goals": [latest],
            "history": [latest, earlier],
            "complete": True,
            "next_cursor": None,
            "publication_sequence": 8,
            "scope": {"objects": [current.owner.token]},
        },
    )
    original = copy.deepcopy(pages)
    packet = goal_wire.context(
        SimpleNamespace(goals=(current,), goal_lookup_results=pages, goal_catalog_complete=False)
    )
    encoded = json.dumps(packet)
    assert encoded.count("Unique current outcome") == 1
    assert encoded.count("Unique earlier outcome") == 1
    definitions = {
        item["handle"]: item for item in [*packet["goals"], *packet["goal_lookup_definitions"]]
    }
    assert definitions[current.handle.token]["version"] == 2
    assert definitions[historical.handle.token]["version"] == 1
    for before, after in zip(pages, packet["goal_lookup_results"], strict=True):
        assert {k: v for k, v in after.items() if k not in {"goals", "history"}} == {
            k: v for k, v in before.items() if k not in {"goals", "history"}
        }
        for field in ("goals", "history"):
            assert after[field] == [item["handle"]["token"] for item in before[field]]
            for raw, handle in zip(before[field], after[field], strict=True):
                restored = definitions[handle]
                for name in ("desired_state", "standing", "status", "close_reason", "version"):
                    assert restored[name] == raw[name]
                assert restored["owner"] == raw["owner"]["token"]
                for name in ("grounded_objects", "contextual_objects", "basis_evidence"):
                    assert restored[name] == [item["token"] for item in raw[name]]
    assert goal_wire.lookup_result({"results": list(pages)}) == {
        "results": packet["goal_lookup_results"]
    }
    assert pages == original


def test_native_goal_tool_delivers_definitions_once_across_repeated_scopes(monkeypatch):
    from contextlib import contextmanager

    import pytest

    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop.api import PreparedGoalLookupResult
    from fyralis.semantic_loop.goals import GoalContext
    from tests.support.providers_native_belief_search import native_turn

    initial = native_turn()
    owner = initial.context.resolved_objects[0].handle
    goal = GoalContext(
        handle=GoalHandle(token="current-pursuit"),
        owner=owner,
        desired_state="Unique new outcome to deliver exactly once",
        version=2,
    )
    support = RunHandle(kind=HandleKind.EVIDENCE, token="h_goal_support")
    prior = goal.model_copy(
        update={
            "handle": GoalHandle(token="prior-pursuit"),
            "version": 1,
            "basis_evidence": (support,),
        }
    )
    page = {
        "goals": [goal.model_dump(mode="json")],
        "history": [prior.model_dump(mode="json")],
        "complete": True,
        "next_cursor": None,
    }
    prepared = initial.model_copy(update={"goals": (goal,), "goal_lookup_results": (page,)})
    provider = CodexCliProvider(CodexCliConfig())

    def current():
        raise AssertionError("Tool already supplied its authorized prepared turn")

    @contextmanager
    def runner(*args, **kwargs):
        lookup = kwargs["lookup_goals"]
        navigation = kwargs["evidence_navigation"]
        first = lookup({"owner": owner.token})
        assert first["goals"] == [goal.handle.token]
        assert first["history"] == [prior.handle.token]
        assert json.dumps(first).count(goal.desired_state) == 2  # One per distinct version.
        assert "goal_lookup_definitions" in first["context_delta"]
        read = navigation.read([{"evidence": support.token, "start": 0, "end": 100}])
        assert read["reads"][0]["passages"][0]["text"] == "Older Goal support text."
        again = lookup({"objects": [owner.token]})
        assert again["goals"] == first["goals"]
        assert again["history"] == first["history"]
        assert goal.desired_state not in json.dumps(again)
        assert again["context_delta"] == {}
        raise RuntimeError("wire verified")
        yield

    monkeypatch.setattr(provider, "_search_runner", runner)
    with pytest.raises(RuntimeError, match="wire verified"):
        provider.propose_atomic_joint_batch(
            initial,
            [],
            lambda _: None,
            lambda _: {},
            current,
            lookup_goals=lambda _: PreparedGoalLookupResult(result=page, turn=prepared),
            read_evidence_contents=lambda handles: {
                handle: "Older Goal support text." for handle in handles if handle == support.token
            },
        )
