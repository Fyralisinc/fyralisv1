"""Independent Goal pages bind together and produce one issued-context update."""

from contextlib import contextmanager

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider, goal_wire
from fyralis.semantic_loop import GoalLookupCall, reconciliation_request
from fyralis.semantic_loop.api import PreparedGoalLookupResult
from tests.providers.test_goal_reconciliation import request
from tests.support.providers_native_belief_search import native_turn


def test_batch_wire_preserves_order_and_independent_scopes():
    issued = request(existing=True)
    owner = issued.object_catalog[0].object
    goal = issued.goals[0].handle
    raw = {
        "queries": [
            {"owner": owner.token, "limit": 1, "cursor": "issued-next"},
            {"objects": [owner.token]},
            {"goal": goal.token, "limit": 32},
        ]
    }
    assert goal_wire.parse_lookup_payload(issued, raw) == {
        "queries": [
            GoalLookupCall(owner=owner, limit=1, cursor="issued-next").model_dump(mode="json"),
            GoalLookupCall(objects=(owner,)).model_dump(mode="json"),
            GoalLookupCall(goal=goal, limit=32).model_dump(mode="json"),
        ]
    }
    assert goal_wire.parse_lookup_payload(issued, {"owner": owner.token}) == GoalLookupCall(
        owner=owner
    ).model_dump(mode="json")


@pytest.mark.parametrize(
    "payload",
    [
        {"queries": []},
        {"queries": [{}] * 9},
        {"queries": "owner"},
        {"queries": [{}], "owner": "h_owner"},
        {"queries": [{"queries": [{}]}]},
        {"queries": [None]},
    ],
)
def test_batch_wire_rejects_invalid_envelopes(payload):
    with pytest.raises(ValueError):
        goal_wire.parse_lookup_payload(request(), payload)


def test_native_batch_binds_every_member_before_host_and_uses_prepared_turn(monkeypatch):
    first = native_turn()
    old = first.context.resolved_objects[0]
    new = old.model_copy(update={"handle": old.handle.model_copy(update={"token": "new-owner"})})
    refreshed = first.model_copy(
        update={
            "context": first.context.model_copy(
                update={"resolved_objects": (*first.context.resolved_objects, new)}
            ),
            "goal_lookup_results": ({"prior_page": "already delivered"},),
        }
    )
    provider = CodexCliProvider(CodexCliConfig())
    calls = []

    def current_turn():
        raise AssertionError("Goal operation already prepared and authorized the updated turn")

    def host(payload):
        calls.append(payload)
        return PreparedGoalLookupResult(
            result={"results": [{"complete": True, "query_index": i} for i in range(2)]},
            turn=refreshed,
        )

    @contextmanager
    def runner(*args, **kwargs):
        assert kwargs["goal_lookup_batch_enabled"]
        lookup = kwargs["lookup_goals"]
        with pytest.raises(ValueError, match="/queries/1: /owner: use a currently issued"):
            lookup({"queries": [{"owner": old.handle.token}, {"owner": new.handle.token}]})
        assert calls == []
        result = lookup({"queries": [{"owner": old.handle.token}, {"objects": [old.handle.token]}]})
        assert [page["query_index"] for page in result["results"]] == [0, 1]
        assert "goal_lookup_results" not in result["context_delta"]
        assert len(calls) == 1
        # Newly issued handles from the operation's context can be used next time.
        lookup({"owner": new.handle.token})
        assert len(calls) == 2
        raise RuntimeError("batch binding checked")
        yield

    monkeypatch.setattr(provider, "_search_runner", runner)
    with pytest.raises(RuntimeError, match="batch binding checked"):
        provider.propose_atomic_joint_batch(
            first, [], lambda _: None, lambda _: {}, current_turn, lookup_goals=host
        )
    issued = reconciliation_request(first).object_catalog[0].object
    assert calls[0] == {
        "queries": [
            GoalLookupCall(owner=issued).model_dump(mode="json"),
            GoalLookupCall(objects=(issued,)).model_dump(mode="json"),
        ]
    }
