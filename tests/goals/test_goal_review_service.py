import asyncio
import json
import subprocess
from datetime import timedelta
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.answering import PostgresGoalGapStore
from fyralis.app import compose_runtime
from fyralis.app.goal_review import GoalReviewService
from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.goals.test_goal_review_core import proposal, session
from tests.goals.test_goal_store import scenario as scenario


def test_goal_review_native_sdk_corrects_original_submission():
    review = session()
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)
        config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
        prefix = "mcp_servers.fyralis_search"
        token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]
        assert json.loads(config[prefix + ".enabled_tools"]) == [
            "search_goal_context",
            "read_goal_source",
            "submit_goal_review",
        ]

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                assert {t.name for t in (await sdk.list_tools()).tools} == {
                    "search_goal_context",
                    "read_goal_source",
                    "submit_goal_review",
                }
                found = await sdk.call_tool(
                    "search_goal_context", {"goal": "G1", "query": "integration"}
                )
                assert found.structured_content["sources"][0]["handle"] == "E3"
                failed = await sdk.call_tool("submit_goal_review", {"result": proposal()})
                assert not failed.structured_content["acknowledged"]
                await sdk.call_tool("read_goal_source", {"source": "E3"})
                passed = await sdk.call_tool("submit_goal_review", {"result": proposal()})
                assert passed.structured_content["acknowledged"]

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).review_goals(review)
    assert len(calls) == 1 and result["result"] == proposal()


class ReviewModel:
    calls = 0

    def review_goals(self, session):
        self.calls += 1
        packet = session.packet()
        sources = {s["handle"]: s for s in packet["sources"]}
        goals = {g["handle"]: g for g in packet["goals"]}
        pairs = []
        for pair in packet["pairs"]:
            support = list(dict.fromkeys(s for h in pair["goals"] for s in goals[h]["sources"][:1]))
            pairs.append(
                {
                    "pair": pair["handle"],
                    "verdict": "duplicate",
                    "reason": "Same declared Atlas launch outcome, owner and deadline.",
                    "missing_evidence": None,
                    "support": [{"source": s, "quote": sources[s]["text"]} for s in support],
                }
            )
        source = packet["sources"][0]
        draft = {
            "pairs": pairs,
            "connections": [
                {
                    "goal": packet["goals"][0]["handle"],
                    "objects": [packet["objects"][0]["handle"]],
                    "state_entries": [],
                    "relation": "context",
                    "reason": "Original launch commitment.",
                    "support": [{"source": source["handle"], "quote": source["text"]}],
                }
            ],
        }
        receipt = session.submit(draft)
        assert receipt["acknowledged"], receipt
        return session.completed_result()


def seed_pair(scenario):
    tenant, viewer, _, _, store, run, op, *_ = scenario
    first = store.apply(
        tenant, RunId("first"), viewer, (op(),), expected_publication_sequence=0
    ).versions[0]
    run("second")
    second = store.apply(
        tenant,
        RunId("second"),
        viewer,
        (op(goal_id="goal-atlas-duplicate"),),
        expected_publication_sequence=first.publication_sequence,
    ).versions[0]
    return first, second


def test_durable_review_connection_replay_and_consolidation(scenario, connection_factory, instant):
    first, second = seed_pair(scenario)
    tenant, viewer, _, _, store, _, _, retrieval, *_ = scenario
    model = ReviewModel()
    service = GoalReviewService(
        connection_factory,
        model=model,
        authorizer=lambda p, g: True,
        consolidation_authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    result = service.review(viewer, "one")
    assert result["status"] == "completed" and model.calls == 1
    connections = service.connections(viewer, first.goal_id)
    assert len(connections) == 1 and connections[0]["relation"] == "context"
    gap = PostgresGoalGapStore(connection_factory).get_view(viewer, first.version_id)
    assert gap.requested_generation > gap.completed_generation
    assert service.review(viewer, "one")["replayed"] and model.calls == 1
    assert service.run_once(viewer)["status"] == "not_due"
    merged = service.consolidate(viewer, result["review_id"], "P1", first.goal_id)
    assert not merged["replayed"]
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("inspect"))
    versions = store.load(tenant, viewer, snapshot, goal_ids=(first.goal_id, second.goal_id)).goals
    head = {g.goal_id: g for g in versions}
    assert head[first.goal_id].desired_state == first.desired_state
    assert head[second.goal_id].close_reason == "superseded"
    assert head[second.goal_id].superseded_by_goal_id == first.goal_id
    assert service.consolidate(viewer, result["review_id"], "P1", first.goal_id)["replayed"]
    assert (
        len(
            store.history(
                tenant,
                viewer,
                snapshot,
                goal_id=second.goal_id,
                publication_sequence=head[second.goal_id].publication_sequence,
            )
        )
        == 2
    )


def test_closed_metadata_revision_preserves_survivor_after_survivor_completion(
    scenario, connection_factory
):
    from fyralis.objects import ObjectKind
    from tests.retrieval.conftest import register_object

    first, second = seed_pair(scenario)
    tenant, viewer, sources, _, store, run, op, retrieval, registry, _ = scenario
    service = GoalReviewService(
        connection_factory,
        model=ReviewModel(),
        authorizer=lambda p, g: True,
        consolidation_authorizer=lambda p, g: True,
    )
    review = service.review(viewer, "metadata-consolidation")
    service.consolidate(viewer, review["review_id"], "P1", first.goal_id)
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("before-survivor-completion"))
    heads = {
        g.goal_id: g
        for g in store.load(
            tenant, viewer, snapshot, goal_ids=(first.goal_id, second.goal_id)
        ).goals
    }
    survivor, previous = heads[first.goal_id], heads[second.goal_id]
    run("complete-survivor")
    close = op(
        goal_id=survivor.goal_id,
        operation="close",
        expected_version=survivor.version,
        desired_state=survivor.desired_state,
        status="closed",
        close_reason="achieved",
        supporting_evidence_ids=survivor.supporting_evidence_ids,
        grounded_object_ids=survivor.grounded_object_ids,
        contextual_object_ids=survivor.contextual_object_ids,
        inherit_prior_support=True,
    )
    store.apply(
        tenant, RunId("complete-survivor"), viewer, (close,), expected_publication_sequence=0
    )
    person = register_object(
        registry, tenant, "Maya", "closed-metadata-person", kind=ObjectKind.PERSON
    )
    run("closed-metadata")
    revision = op(
        goal_id=previous.goal_id,
        operation="revise",
        expected_version=previous.version,
        desired_state=previous.desired_state,
        status="closed",
        close_reason="superseded",
        superseded_by_goal_id=previous.superseded_by_goal_id,
        supporting_evidence_ids=tuple(
            sorted({*previous.supporting_evidence_ids, sources[0].evidence_id})
        ),
        grounded_object_ids=previous.grounded_object_ids,
        contextual_object_ids=(*previous.contextual_object_ids, person.object_id),
        inherit_prior_support=True,
    )
    receipt = store.apply(
        tenant, RunId("closed-metadata"), viewer, (revision,), expected_publication_sequence=0
    )
    current = receipt.versions[0]
    assert current.status == "closed" and current.superseded_by_goal_id == survivor.goal_id
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("after-closed-metadata"))
    assert (
        store.resolve_consolidation(tenant, viewer, snapshot, current.goal_id) == survivor.goal_id
    )
    assert store.load(tenant, viewer, snapshot, object_ids=(person.object_id,)).goals == (current,)
    assert (
        store.apply(
            tenant, RunId("closed-metadata"), viewer, (revision,), expected_publication_sequence=0
        )
        == receipt
    )


def test_acknowledged_review_recovers_without_second_model_call(
    scenario, connection_factory, instant, monkeypatch
):
    seed_pair(scenario)
    viewer = scenario[1]
    model = ReviewModel()
    service = GoalReviewService(
        connection_factory, model=model, authorizer=lambda p, g: True, clock=FrozenClock(instant)
    )
    publish = service._publish
    monkeypatch.setattr(
        service,
        "_publish",
        lambda *a: (_ for _ in ()).throw(RuntimeError("fault after acknowledgment")),
    )
    with pytest.raises(RuntimeError, match="after acknowledgment"):
        service.review(viewer, "recover")
    monkeypatch.setattr(service, "_publish", publish)
    assert service.run_once(viewer)["status"] == "completed"
    assert model.calls == 1


def test_review_cadence_permissions_and_changed_goal_fence(scenario, connection_factory, instant):
    first, _ = seed_pair(scenario)
    viewer = scenario[1]
    model = ReviewModel()
    denied = GoalReviewService(connection_factory, model=model)
    with pytest.raises(PermissionError):
        denied.review(viewer, "denied")
    service = GoalReviewService(
        connection_factory, model=model, authorizer=lambda p, g: True, clock=FrozenClock(instant)
    )
    result = service.run_once(viewer)
    assert model.calls == 1 and result["status"] == "completed"
    assert service.run_once(viewer)["status"] == "not_due"
    with pytest.raises(PermissionError, match="separate authority"):
        service.consolidate(viewer, result["review_id"], "P1", first.goal_id)
    later = GoalReviewService(
        connection_factory,
        model=model,
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant + timedelta(days=1)),
    )
    assert later.run_once(viewer)["status"] == "completed"
    assert model.calls == 2


def test_composed_worker_and_learning_share_one_review_scope(scenario, connection_factory, instant):
    seed_pair(scenario)
    model = ReviewModel()
    app = compose_runtime(
        connection_factory,
        object(),
        goal_review_model=model,
        goal_review_authorizer=lambda p, g: True,
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
        clock=FrozenClock(instant),
    )
    # Zero refresh budget cannot accidentally spend a review call.
    assert app.goal_gap_worker.run_once(scenario[1], max_refreshes=0).goal_review is None
    assert model.calls == 0
    assert app.goal_reviews.run_once(scenario[1])["status"] == "completed"
    assert app.goal_reviews.run_once(scenario[1])["status"] == "not_due"


def test_automatic_consolidation_recovers_after_publication_without_model_replay(
    scenario, connection_factory, monkeypatch
):
    first, second = seed_pair(scenario)
    tenant, viewer, _, _, store, run, op, retrieval, *_ = scenario
    model = ReviewModel()
    service = GoalReviewService(
        connection_factory,
        model=model,
        authorizer=lambda p, g: True,
        consolidation_authorizer=lambda p, g: True,
    )
    finish = service._consolidate_nominations
    monkeypatch.setattr(
        service,
        "_consolidate_nominations",
        lambda *a: (_ for _ in ()).throw(RuntimeError("after publish")),
    )
    with pytest.raises(RuntimeError, match="after publish"):
        service.run_once(viewer)
    monkeypatch.setattr(service, "_consolidate_nominations", finish)
    recovered = service.run_once(viewer)
    assert recovered["replayed"] and model.calls == 1
    assert recovered["consolidations"][0]["status"] == "consolidated"
    snap = retrieval.freeze_snapshot(tenant, viewer, RunId("merged-read"))
    assert store.resolve_consolidation(tenant, viewer, snap, second.goal_id) == first.goal_id
    assert service.connections(viewer, second.goal_id) == service.connections(viewer, first.goal_id)
    # Existing explicit, evidence-supported REOPEN corrects a mistaken consolidation.
    run("reopen")
    store.apply(
        tenant,
        RunId("reopen"),
        viewer,
        (
            op(
                goal_id=second.goal_id,
                operation="reopen",
                expected_version=2,
                inherit_prior_support=True,
            ),
        ),
        expected_publication_sequence=0,
    )
    assert store.resolve_consolidation(tenant, viewer, snap, second.goal_id) == second.goal_id
    watermark = store.load(tenant, viewer, snap, goal_ids=(second.goal_id,)).publication_sequence
    assert (
        len(
            store.history(
                tenant, viewer, snap, goal_id=second.goal_id, publication_sequence=watermark
            )
        )
        == 3
    )


def test_consolidation_preserves_graph_and_rejects_then_corrects_self_dependency(
    scenario, connection_factory
):
    from fyralis.semantic_loop import PostgresGoalGraphStore
    from fyralis.semantic_loop.goal_graph import GoalGraphError
    from tests.goals.test_goal_graph import relation

    first, second = seed_pair(scenario)
    tenant, viewer, _, context, store, run, op, *_ = scenario
    run("third")
    third = store.apply(
        tenant,
        RunId("third"),
        viewer,
        (op(goal_id="goal-third", desired_state="Obtain a certificate"),),
        expected_publication_sequence=second.publication_sequence,
    ).versions[0]
    graph = PostgresGoalGraphStore(connection_factory)
    service = GoalReviewService(
        connection_factory,
        model=ReviewModel(),
        authorizer=lambda p, g: g.goal_id != third.goal_id,
        consolidation_authorizer=lambda p, g: True,
    )
    review = service.review(viewer, "graph-review")
    blocking = relation("between-duplicates", first.goal_id, second.goal_id)
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="dependency",
        relation=blocking,
        expected_version=0,
    )
    with pytest.raises(GoalGraphError, match="cycle"):
        service.consolidate(viewer, review["review_id"], "P1", first.goal_id)
    assert (
        len(
            store.load(
                tenant, viewer, context.snapshot, goal_ids=(first.goal_id, second.goal_id)
            ).goals
        )
        == 2
    )
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="correct-dependency",
        relation=blocking.model_copy(update={"status": "closed"}),
        expected_version=1,
    )
    edge = relation("real-dependency", second.goal_id, third.goal_id)
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="real-dependency",
        relation=edge,
        expected_version=0,
    )
    service.consolidate(viewer, review["review_id"], "P1", first.goal_id)
    projected = graph.load(tenant, viewer, context.snapshot, goal_id=first.goal_id)
    active = [r for r in projected.relations if r.status == "active"]
    assert [(r.parent_goal_id, r.child_goal_id) for r in active] == [(first.goal_id, third.goal_id)]
    with pytest.raises(GoalGraphError, match="cycle"):
        graph.write_relation(
            tenant,
            viewer,
            context.snapshot,
            command_id="alias-cycle",
            relation=relation("alias-cycle", third.goal_id, second.goal_id),
            expected_version=0,
        )
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT parent_goal_id FROM semantic_runs.goal_relation_versions "
                "WHERE relation_id='real-dependency'"
            ).fetchone()[0]
            == second.goal_id
        )


def test_changed_goal_rejects_publication_and_a_fresh_review_completes(
    scenario, connection_factory, monkeypatch
):
    first, _ = seed_pair(scenario)
    tenant, viewer, _, _, store, run, op, *_ = scenario
    model = ReviewModel()
    service = GoalReviewService(connection_factory, model=model, authorizer=lambda p, g: True)
    publish = service._publish

    def change_then_publish(principal, saved):
        run("changed-goal")
        store.apply(
            tenant,
            RunId("changed-goal"),
            viewer,
            (
                op(
                    goal_id=first.goal_id,
                    operation="revise",
                    expected_version=1,
                    inherit_prior_support=True,
                ),
            ),
            expected_publication_sequence=0,
        )
        return publish(principal, saved)

    monkeypatch.setattr(service, "_publish", change_then_publish)
    with pytest.raises(ValueError, match="Goal changed"):
        service.review(viewer, "stale-review")
    assert not service.connections(viewer, first.goal_id)
    monkeypatch.setattr(service, "_publish", publish)
    assert service.review(viewer, "fresh-review")["status"] == "completed"
    assert service.connections(viewer, first.goal_id) and model.calls == 2
