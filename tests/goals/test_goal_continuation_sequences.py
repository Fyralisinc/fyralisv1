"""Offline interaction gates require ordinary pagination mistakes to succeed safely."""

import asyncio
import json
import random
from pathlib import Path

import httpx2
import pytest
from jsonschema import Draft202012Validator
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import goal_wire
from fyralis.providers.assimilation_handles import AssimilationHandles
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import NoChangeCall, SemanticRunRequest, SemanticTurnResponse
from fyralis.semantic_loop.goals import GoalLookupCall
from tests.goals.test_goal_lookup_runtime import PagesThenWrite, seeded


def test_saved_v45_trace_through_mcp_database_and_recovery(connection_factory, monkeypatch):
    app, current = seeded(connection_factory, PagesThenWrite())
    refs = AssimilationHandles()
    owners = {o.canonical_name: o.handle for o in current.context.resolved_objects}
    issued = refs.issue({"owner": owners["Rook"].token, "objects": [owners["Atlas"].token]})
    labels = {
        "R34": issued["owner"],
        "R31": issued["objects"][0],
        "R63": issued["owner"],
        "R74": issued["objects"][0],
        "R14": issued["owner"],
        "R36": issued["owner"],
        "R53": issued["objects"][0],
        "R68": issued["owner"],
        "R12": issued["owner"],
    }
    trace = json.loads((Path(__file__).parent / "fixtures/v45_goal_pagination.json").read_text())
    calls = []

    def lookup(query):
        nonlocal current
        projected = app.semantic_loop.preview_identity_turn(current)
        from fyralis.semantic_loop import reconciliation_request

        payload = goal_wire.parse_lookup_payload(reconciliation_request(projected), query)
        current, receipts, result = app.semantic_loop.lookup_goals(current, payload)
        calls.append(receipts)
        return goal_wire.lookup_result(result.result)

    def remap(value):
        if isinstance(value, dict):
            return {k: remap(v) for k, v in value.items()}
        if isinstance(value, list):
            return [remap(v) for v in value]
        return labels.get(value, value) if isinstance(value, str) else value

    async def exercise(server):
        nonlocal current
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            schema = next(
                t.input_schema
                for t in (await session.list_tools()).tools
                if t.name == "lookup_goals"
            )
            # The published interface makes a continuation cursor-only.
            Draft202012Validator(schema).validate({"query": {"cursor": "R477"}})
            assert not Draft202012Validator(schema).is_valid(trace["calls"][2])
            first = await session.call_tool("lookup_goals", remap(trace["calls"][0]))
            assert not first.is_error
            page = first.structured_content["results"][4]
            labels["R477"] = page["next_cursor"]
            labels.update({f"R{461 + i}": token for i, token in enumerate(page["goals"][:7])})
            second = await session.call_tool("lookup_goals", remap(trace["calls"][1]))
            assert not second.is_error
            assert len(current.prior_goal_lookups) == 12
            # Persisted request reconstruction cannot lose the cursor-to-query binding.
            current = SemanticRunRequest.model_validate_json(current.model_dump_json())
            third = await session.call_tool("lookup_goals", remap(trace["calls"][2]))
            assert not third.is_error
            result = third.structured_content["results"][0]
            assert result["complete"] and result["next_cursor"] is None
            assert len(result["goals"]) == 3
            assert result["continuation"]["objects"] == [issued["owner"]]
            assert result["continuation"]["owner"] is None
            assert result["continuation"]["limit"] == 32
            assert third.structured_content["tool_budget"]["remaining_calls"] == 29
            continuation = calls[2][0]
            assert continuation.call.objects == (owners["Rook"],)
            assert continuation.call.owner is None
            assert [v.goal_id for v in continuation.snapshot.goals] == [
                f"lookup-goal-{i:02}" for i in range(32, 35)
            ]

    with CodexSearchMcpServer(
        lambda _: None,
        lookup_goals=lookup,
        references=refs,
        goal_lookup_batch_enabled=True,
        stop_on_rejection=True,
    ) as server:
        asyncio.run(exercise(server))
    assert len(current.prior_goal_lookups) == 15

    class NoChange:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            return SemanticTurnResponse(calls=(NoChangeCall(reason="Offline pagination gate."),))

    model = NoChange()
    app.semantic_loop._model = model
    mark = app.journal.mark_terminal
    attempts = []

    def interrupt(request, lease, outcome):
        attempts.append(outcome)
        if len(attempts) == 1:
            raise RuntimeError("offline injected terminal interruption")
        return mark(request, lease, outcome)

    monkeypatch.setattr(app.journal, "mark_terminal", interrupt)
    with pytest.raises(RuntimeError, match="offline injected"):
        app.semantic_loop.run(current)
    recovered = app.semantic_loop.run(
        SemanticRunRequest.model_validate_json(current.model_dump_json())
    )
    assert recovered.disposition.value == "completed_no_change"
    assert model.calls == 1  # Scripted response is replayed, never requested again.
    with connection_factory() as connection:
        stored = connection.execute(
            "SELECT goal_lookups FROM semantic_runs.runs WHERE semantic_run_id=%s",
            (str(current.semantic_run_id),),
        ).fetchone()[0]
    assert len(stored) == 15
    assert stored[12]["call"]["objects"] == [owners["Rook"].model_dump(mode="json")]


@pytest.mark.parametrize("seed", [2, 11, 31])
def test_generated_interleavings_preserve_scope_pages_and_duplicate_reads(connection_factory, seed):
    app, current = seeded(connection_factory, PagesThenWrite())
    owners = {o.canonical_name: o.handle for o in current.context.resolved_objects}
    queries = [
        GoalLookupCall(owner=owners["Rook"], limit=7),
        GoalLookupCall(objects=(owners["Atlas"],), limit=9),
        GoalLookupCall(owner=owners["Atlas"], limit=2),
    ]
    current, _, first = app.semantic_loop.lookup_goals(
        current, {"queries": [q.model_dump(mode="json") for q in queries]}
    )
    assert first.result["results"][2]["complete"]
    assert first.result["results"][2]["goals"] == []
    pending = [
        (i, p["next_cursor"]) for i, p in enumerate(first.result["results"]) if p["next_cursor"]
    ]
    seen = [list(r.snapshot.goals) for r in current.prior_goal_lookups]
    rng = random.Random(seed)
    while pending:
        index, cursor = pending.pop(rng.randrange(len(pending)))
        # Deliberately vary redundant fields; the issued continuation remains authoritative.
        query = GoalLookupCall(cursor=cursor, owner=owners["Atlas"], limit=rng.randint(1, 32))
        current, receipts, result = app.semantic_loop.lookup_goals(
            current, query.model_dump(mode="json")
        )
        assert receipts[0].call.model_copy(update={"cursor": None}) == queries[index]
        seen[index].extend(receipts[0].snapshot.goals)
        before = current
        current, duplicate, _ = app.semantic_loop.lookup_goals(current, {"cursor": cursor})
        assert duplicate[0].snapshot == receipts[0].snapshot
        assert duplicate[0].ordinal == len(before.prior_goal_lookups) + 1
        current = SemanticRunRequest.model_validate_json(current.model_dump_json())
        if result.result["next_cursor"]:
            pending.append((index, result.result["next_cursor"]))
    for pages in seen[:2]:
        assert [v.goal_id for v in pages] == [f"lookup-goal-{i:02}" for i in range(35)]
    assert len(current.prior_goal_lookups) > 8
    # Missing or foreign cursors fail before expensive preparation or any page read.
    app.semantic_loop._preview_identity_state = lambda _: pytest.fail("invalid cursor read")
    with pytest.raises(ValueError, match="cursor_not_issued"):
        app.semantic_loop.lookup_goals(current, {"cursor": "foreign-session-token"})


def test_continuation_rechecks_access_and_bad_batch_cannot_save_partial_reads(connection_factory):
    from fyralis.retrieval import RetrievalStaleSnapshot
    from tests.goals.test_goal_lookup_runtime import revocable_support

    app, current = seeded(connection_factory, PagesThenWrite())
    current, revoke = revocable_support(app, current)
    owner = next(o.handle for o in current.context.resolved_objects if o.canonical_name == "Rook")
    current, _, first = app.semantic_loop.lookup_goals(
        current, GoalLookupCall(owner=owner, limit=1).model_dump(mode="json")
    )
    cursor = first.result["next_cursor"]
    assert cursor
    original = current.model_dump_json()
    with pytest.raises(ValueError, match="cursor_not_issued"):
        app.semantic_loop.lookup_goals(
            current, {"queries": [{"cursor": cursor}, {"cursor": "not-issued"}]}
        )
    assert current.model_dump_json() == original
    revoke()
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        app.semantic_loop.lookup_goals(current, {"cursor": cursor})


def test_continuation_uses_frozen_goal_watermark_after_new_publication(connection_factory):
    from fyralis.semantic_loop.goals import GoalOperation
    from tests.goals.test_goal_runtime import request_for

    app, current = seeded(connection_factory, PagesThenWrite())
    owner = next(o.handle for o in current.context.resolved_objects if o.canonical_name == "Rook")
    current, receipts, first = app.semantic_loop.lookup_goals(
        current, GoalLookupCall(owner=owner, limit=32).model_dump(mode="json")
    )
    old = receipts[0].snapshot.goals[0]
    owner_object = app.objects.get(current.tenant_id, old.owner_object_id, current.principal)
    atlas_id = next(i for i in old.grounded_object_ids if i != old.owner_object_id)
    atlas = app.objects.get(current.tenant_id, atlas_id, current.principal)
    later = request_for(app, current.tenant_id, current.principal, owner_object, atlas, "later")
    app.journal.begin_or_load(later)
    source = (
        app.retrieval.expose(current.tenant_id, current.principal, later.context)
        .evidence[0]
        .evidence_id
    )
    app.goals.apply(
        current.tenant_id,
        later.semantic_run_id,
        current.principal,
        (
            GoalOperation(
                goal_id="lookup-goal-99",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=old.owner_object_id,
                desired_state="A newly declared later pursuit.",
                grounded_object_ids=old.grounded_object_ids,
                operation_evidence_ids=(source,),
                supporting_evidence_ids=(source,),
                reason="Later publication outside the frozen view.",
                access_scope_digest=later.context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=receipts[0].snapshot.publication_sequence,
    )
    current = SemanticRunRequest.model_validate_json(current.model_dump_json())
    _, next_receipts, page = app.semantic_loop.lookup_goals(
        current, {"cursor": first.result["next_cursor"]}
    )
    assert [v.goal_id for v in next_receipts[0].snapshot.goals] == [
        "lookup-goal-32",
        "lookup-goal-33",
        "lookup-goal-34",
    ]
    assert page.result["complete"]
    assert page.result["publication_sequence"] == first.result["publication_sequence"]
