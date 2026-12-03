"""Saved Alpen failures and actual native boundaries; never launch a model."""

import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import LearningMaterialDelivery, material_entries
from fyralis.semantic_loop import (
    CapabilityReference,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
)
from fyralis.semantic_loop.capabilities import (
    CapabilityReview,
    CapabilityView,
    validate_capability_review,
)
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.learning_assessment import LearningReadCoverage
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    learning_publication_readiness,
)
from tests.providers.test_goal_gap_answer import request as goal_request
from tests.providers.test_goal_source_prerequisites import NativeSession
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import evidence_ledger as evidence_ledger
from tests.retrieval.conftest import object_registry as object_registry
from tests.support.goal_context_pages import collect_context, respects_page_target
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_scientific_learning import _runtime


def test_request_batch_field_parity_and_coverage_roundtrip():
    from fyralis.semantic_loop.scientific_learning import (
        LearningHypothesisBatchSearchRound,
        LearningHypothesisBatchSeed,
        LearningSearchRound,
        batch_learning_hypothesis_requests,
    )

    assert set(LearningHypothesisRequest.model_fields) - {
        "trajectories",
        "search_rounds",
        "repair",
    } == (set(LearningHypothesisBatchSeed.model_fields) - {"trajectory_ids", "search_rounds"})
    assert set(LearningSearchRound.model_fields) - {"trajectories"} == (
        set(LearningHypothesisBatchSearchRound.model_fields) - {"trajectory_ids"}
    )
    request = request_with_entries().model_copy(
        update={
            "read_coverage": LearningReadCoverage(
                mode="bounded",
                limits=("Only the selected report is assessed.",),
            )
        }
    )
    restored = batch_learning_hypothesis_requests((request,)).individual_requests()[0]
    assert restored == request
    assert restored.model_dump_json() == request.model_dump_json()


def trace():
    return json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract/alpen-20261030.json").read_text()
    )


def event(data, number, kind):
    return next(
        x for x in data["events"] if x["tool_call_ordinal"] == number and x["event"] == kind
    )


def test_saved_published_review_is_a_receipt_not_a_false_freshness_judgment():
    data = trace()
    views = tuple(
        CapabilityView.model_validate_json(json.dumps(v))
        for v in event(data, 10, "learning_tool_result")["result"]["capabilities"]
    )
    assert any(v.needs_review for v in views)
    writes = tuple(
        CapabilityReference(capability_id=v.record.capability_id, version=v.record.version)
        for v in views
    )
    review = CapabilityReview.model_validate_json(
        json.dumps(
            event(data, 11, "learning_tool_arguments")["arguments"]["result"]["capability_review"]
        )
    )
    validate_capability_review(review, statements=data["statements"], views=views, writes=writes)
    # Neither truthful receipt reporting nor omitting the old redundant list clears staleness.
    assert views[1].needs_review
    with pytest.raises(ValueError, match="outstanding review"):
        validate_capability_review(
            review.model_copy(update={"disposition": "retained"}),
            statements=data["statements"],
            views=views,
            writes=writes,
        )
    with pytest.raises(ValueError, match="exact committed"):
        validate_capability_review(
            review, statements=data["statements"], views=views, writes=writes[:1]
        )


def test_saved_coverage_survives_continuation_and_explicit_full_scope_still_blocks():
    data = trace()
    context = LearningHypothesisRequest.model_validate_json(json.dumps(data["coverage_context"]))
    bounded = LearningReadCoverage.model_validate_json(
        json.dumps(
            event(data, 20, "learning_tool_arguments")["arguments"]["publication"]["read_coverage"]
        )
    )
    legacy = context.model_dump_json()
    assert "read_coverage" not in json.loads(legacy)
    assert (
        learning_publication_readiness(context)["pending_reads"][0]["source_locator"] == "STR-4060"
    )
    continued = context.model_copy(update={"read_coverage": bounded})
    assert learning_publication_readiness(continued) is None
    full = LearningReadCoverage(mode="selected_scopes", limits=("The whole source is required.",))
    assert (
        learning_publication_readiness(continued, read_coverage=full)["status"] == "needs_material"
    )
    assert LearningHypothesisRequest.model_validate_json(legacy).model_dump_json() == legacy


def test_saved_revision_edges_are_visible_and_new_successor_invalidates_only_affected_projection():
    pair = trace()["lineage"]
    old = pair[0]
    new = next(x for x in pair if x["predecessor_entry_version_id"] == old["entry_version_id"])

    def entry(row, version):
        return LearningStateEntryVersion(**row, state_version=version, state_effect_digest="0" * 64)

    initial = entry(old, 1)
    successor = entry(new, 2)
    request = request_with_entries().model_copy(
        update={
            "trajectories": (
                LearningTrajectory(
                    trajectory_id="real-lineage",
                    episode_id="real-object",
                    access_scope_digest="1" * 64,
                    entries=(initial,),
                ),
            )
        }
    )
    delivery = LearningMaterialDelivery()
    delivery.context(request)
    expanded = request.model_copy(
        update={
            "trajectories": (
                request.trajectories[0].model_copy(update={"entries": (initial, successor)}),
            )
        }
    )
    projected = material_entries(expanded)
    assert projected[initial.entry_version_id].superseding_entry_version_ids == (
        successor.entry_version_id,
    )
    assert projected[successor.entry_version_id].statement == new["statement"]
    encoded = LearningHandles().issue(delivery.context(expanded).model_dump(mode="json"))
    old_row = next(x for x in encoded["index"] if x.get("superseding_entry_version_ids"))
    assert old_row["superseding_entry_version_ids"][0].startswith("S")
    assert delivery.context(expanded).index == ()


def test_saved_goal_scale_is_bounded_through_native_reads_and_explicit_restore():
    saved = trace()["goal_packet"]
    leads = saved["context_delta"]["source_leads"]["replace"]
    assert len(leads) == 411 and len(json.dumps(saved)) > 600_000
    turn = goal_request()
    evidence = turn.context.visible_evidence[0].handle
    entries = tuple(
        ObjectLocalStateEntryContext(
            entry=ObjectLocalStateEntryHandle(token=f"lead-{i}"),
            entry_version_id=f"facet-{i}",
            dimension=lead["question"],
            statement=lead["excerpt"],
            supporting_evidence_handles=(evidence,),
        )
        for i, lead in enumerate(leads)
    )
    turn = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=RunHandle(kind=HandleKind.OBJECT, token="object-1"),
                    entries=entries,
                ),
            ),
            "question_state_entry_version_ids": tuple(f"facet-{i}" for i in range(20)),
            "max_input_characters": 40_000,
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={"question": "Assess the Goal using original sources."}
                    )
                }
            ),
        }
    )
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    tools = provider._goal_reasoning_tools(NativeSession(turn))
    delivered = []

    async def invoke(command, environment):
        async with client(command, environment) as sdk:
            first = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            first = await collect_context(
                sdk, first, VisibleView(), limit=40_000, observed=delivered
            )
            assert (
                first["context_delta"]["source_lead_coverage"]["replace"][
                    "candidate_entries_omitted"
                ]
                == 391
            )
            assert len(first["context_delta"]["source_leads"]["replace"]) == 20
            assert all(
                x["original_references"] for x in first["context_delta"]["source_leads"]["replace"]
            )
            repeated = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert repeated["context_delta"] == {} and repeated["record_catalog_delta"] == {}
            assert len(json.dumps(repeated)) < len(json.dumps(first))
            restored = (
                await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            ).structured_content
            restored = await collect_context(
                sdk, restored, VisibleView(), limit=40_000, observed=delivered
            )
            assert restored["context_delta"] == first["context_delta"]
            assert restored["record_catalog_delta"] == first["record_catalog_delta"]
            assert all(respects_page_target(page, 40_000) for page in delivered)
            page = (
                await sdk.call_tool("read_goal_source", {"source": evidence.token})
            ).structured_content
            assert page["content"] == turn.context.visible_evidence[0].content

    # Use the same actual SDK connection helper as the saved publication gate.
    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        command = (
            "codex",
            "--config",
            f'mcp_servers.fyralis_search.url="{server.url}"',
            "--config",
            'mcp_servers.fyralis_search.bearer_token_env_var="token"',
            "--config",
            "mcp_servers.fyralis_search.tool_timeout_sec=30",
        )
        asyncio.run(invoke(command, {"token": server.token}))


def test_native_clock_reserves_goal_time_without_extra_contact_and_cold_replays(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    saved = json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract/normal.json").read_text()
    )
    clock = [0.0]
    observed = []
    goal = SimpleNamespace(
        started=False, completed=False, dispatched=False, turn=None, deferred=None
    )

    def start():
        goal.learning_run_inputs = (goal.before_start(),)
        goal.started = goal.completed = True
        goal.started_at = clock[0]

    goal.start = start

    def runner(command, prompt, workspace, timeout, environment, abort):
        assert timeout == 600
        assert "Select at most 1 useful questions" in prompt
        assert "first 200 seconds" in prompt

        async def invoke():
            async with client(command, environment) as sdk:
                for index, step in enumerate(saved["steps"]):
                    if index == 3:
                        clock[0] = 201.0
                        seed_id = step["arguments"]["seed_id"]
                        held = (
                            await sdk.call_tool(
                                "search_state_history",
                                {
                                    "seed_id": seed_id,
                                    "questions": ["A further research question"],
                                    "rationale": "This must preserve the remaining Goal allowance.",
                                },
                            )
                        ).structured_content
                        assert held["status"] == "research_time_reserved_for_goals"
                        assert held["session_time_budget"]["remaining_seconds"] == 399
                    reply = await sdk.call_tool(
                        step["tool"], current_authored_arguments(step["tool"], step["arguments"])
                    )
                    observed.append(reply.structured_content)
                    assert not reply.is_error
                    assert reply.structured_content.get("status") == step["original_status"]
                ended = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                assert ended["status"] == "completed"

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(
            executable="/providers-disabled/codex",
            timeout_seconds=200,
            learning_goal_timeout_seconds=600,
        ),
        tool_runner=runner,
    )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        provider,
        fallback_owner=True,
    )
    goal.principal = seed.principal
    with (
        patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]),
        patch.object(
            loop, "search_question", side_effect=AssertionError("No extra research may run")
        ),
    ):
        result = loop.run_pass_with_tools(frontier, seed, goal_reasoning=goal)
    assert result.status == "completed" and goal.completed and goal.started_at == 201
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT (model_request->>'max_questions')::int FROM semantic_runs.learning_batches"
        ).fetchone() == (1,)
    assert len(observed) == len(saved["steps"])
    replay = loop.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.outcomes == result.outcomes


def test_single_slot_claim_preserves_other_durable_work(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from psycopg.rows import dict_row

    from fyralis.semantic_loop.learning_pending import claim_work, enqueue_work, pending_rows
    from tests.support.semantic_loop_scientific_learning import ScientificModel

    _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    scope = (str(tenant), "single-slot-proof", "a" * 64)
    with connection_factory() as connection, connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            "SELECT * FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY learning_sequence LIMIT 3"
        ).fetchall()
        for i, row in enumerate(rows):
            enqueue_work(
                cursor,
                scope,
                key=f"subject:{i}",
                kind="subject",
                sources=[row],
                subject=row["object_id"],
            )
        claims = claim_work(
            cursor, scope, "bounded-claim", {r["entry_version_id"]: r for r in rows}, capacity=1
        )
        assert len(claims) == 1
        assert {r["work_key"] for r in pending_rows(cursor, scope)} == {"subject:1", "subject:2"}
        assert (
            cursor.execute(
                "SELECT count(*) FROM semantic_runs.learning_pending_work "
                "WHERE learning_scope='single-slot-proof'"
            ).fetchone()["count"]
            == 3
        )


def test_completed_goal_session_is_not_reused_by_later_worker_passes(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from functools import partial

    from fyralis.app.learning_worker import BackgroundLearningWorker
    from fyralis.retrieval import PostgresRetrieval
    from tests.support.app_background_learning import _batches
    from tests.support.observed_states import _seed_connected_observed_states
    from tests.support.semantic_loop_scientific_learning import ScientificModel

    seen = []

    class Model(ScientificModel):
        def run_learning_pass_with_tools(
            self, request, select, prepare, *, goal_reasoning=None, resume_seed_ids=None
        ):
            seen.append(goal_reasoning)
            super().run_learning_pass_with_tools(
                request, select, prepare, resume_seed_ids=resume_seed_ids
            )
            if goal_reasoning is not None:
                goal_reasoning.completed = True

    model = Model()
    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=70),
    ):
        loop, _, seed = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
        )
    _batches(connection_factory, seed.principal, 1, 5)
    goal = SimpleNamespace(principal=seed.principal, completed=False, started=False)
    worker = BackgroundLearningWorker(
        connection_factory, loop, PostgresRetrieval(connection_factory)
    )
    result = worker.run_once(
        seed.principal,
        max_passes=2,
        fallback_owner_object_id=seed.fallback_owner_object_id,
        goal_reasoning=goal,
    )
    assert result["status"] == "running", result
    assert len(seen) == 2 and seen[0] is goal and seen[1] is None
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                "WHERE learning_sequence>%s",
                (result["processed_through_sequence"],),
            ).fetchone()[0]
            > 0
        )
