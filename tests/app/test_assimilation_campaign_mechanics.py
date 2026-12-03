"""Small fail-fast controls and purposeful in-memory mutations of existing witnesses."""

import json
import random
import traceback

import pytest

from fyralis.app import compose_runtime
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.providers import ScriptedProvider, goal_participation_review
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.app import test_catalog_state_lookup_flow as catalog
from tests.providers import test_participation_reference_binding as references
from tests.providers import test_reviewer_short_references as short_choices
from tests.semantic_loop import test_explicit_state_read_selection as state_read
from tests.support.app_background_learning import _batches
from tests.support.app_shared_identity_batch import staged


def _record_detection(record_property, mutation, error):
    def leaves(value):
        if isinstance(value, BaseExceptionGroup):
            return [leaf for child in value.exceptions for leaf in leaves(child)]
        return [value]

    failures = leaves(error.value)
    assert all(isinstance(value, (AssertionError, StopIteration)) for value in failures)
    frames = [
        {
            "file": entry.filename,
            "line": entry.lineno,
            "function": entry.name,
            "statement": entry.line or "",
        }
        for value in failures
        for entry in traceback.extract_tb(value.__traceback__)
    ]
    record_property("mutation_detection", json.dumps({"mutation": mutation, "frames": frames}))
    return frames


def test_binding_order_mutation_is_detected_by_actual_native_read_feedback(
    monkeypatch, record_property
):
    original = goal_participation_review.validate_references
    calls = []

    def skip_native_binding(inputs, value):
        calls.append(value)
        if len(calls) == 1:
            return goal_participation_review.ParticipationReview.model_validate_json(
                json.dumps(value)
            )
        return original(inputs, value)

    monkeypatch.setattr(goal_participation_review, "validate_references", skip_native_binding)
    with pytest.raises((AssertionError, ExceptionGroup)) as rejected:
        references.test_actual_mcp_binds_current_references_before_read_advice_then_corrects("goal")
    frames = _record_detection(record_property, "binding_after_navigation", rejected)
    assert len(calls) == 1
    assert any("startswith(path" in frame["statement"] for frame in frames)


def test_hidden_explicit_owner_mutation_is_detected_under_protected_overflow(
    monkeypatch, record_property
):
    original = state_read._object_local_state_contexts

    def hide_requested_owner(request, state):
        return original(request.model_copy(update={"state_read_selections": ()}), state)

    monkeypatch.setattr(state_read, "_object_local_state_contexts", hide_requested_owner)
    with pytest.raises(StopIteration) as rejected:
        state_read.test_explicit_read_survives_protected_overflow_and_repeats_without_growth()
    frames = _record_detection(record_property, "hide_explicit_owner", rejected)
    assert any("selected = next" in frame["statement"] for frame in frames)


def test_missing_correction_lookup_mutation_is_detected_at_actual_registered_tools(
    connection_factory, tenant, monkeypatch, record_property
):
    original = CodexSearchMcpServer._register_identity_batch
    removed = []

    def remove_correction_lookup(self, tools, strict):
        if tools is not None and "apply" not in tools:
            removed.append(tuple(tools))
            return
        return original(self, tools, strict)

    monkeypatch.setattr(CodexSearchMcpServer, "_register_identity_batch", remove_correction_lookup)
    with pytest.raises((AssertionError, ExceptionGroup)) as rejected:
        catalog.test_catalog_owner_lookup_preserves_account_under_protected_overflow_and_cold_replays(
            connection_factory, tenant, False, "correction", monkeypatch, record_property
        )
    frames = _record_detection(record_property, "remove_correction_lookup", rejected)
    assert removed == [("lookup",)]
    assert any('"lookup_objects" in tools' in frame["statement"] for frame in frames)


def test_alias_projection_mutation_is_detected_by_the_existing_actual_native_witness(
    monkeypatch, record_property
):
    short_choices.test_native_boundary_witness_detects_removing_the_short_choice_projection(
        monkeypatch
    )
    record_property(
        "mutation_detection",
        json.dumps(
            {
                "mutation": "remove_alias_projection",
                "witness": (
                    "test_actual_native_tool_corrects_an_unknown_short_choice_and_returns_canonical_review"
                ),
                "detected": True,
            }
        ),
    )


def test_valid_other_goal_on_selected_row_corrects_through_actual_mcp(monkeypatch):
    original_inputs = references.inputs
    original_bind = goal_participation_review.validate_references
    diagnostics = []

    def selected_row():
        current = original_inputs()
        current["proposal"]["response"]["goal_updates"] = [
            {"operation": "revise", "goal": references.AUDIT}
        ]
        return current

    def bind(current, value):
        try:
            return original_bind(current, value)
        except ValueError as error:
            diagnostics.append(str(error))
            raise

    monkeypatch.setattr(references, "inputs", selected_row)
    monkeypatch.setattr(references, "TYPO", "goal-other")
    monkeypatch.setattr(goal_participation_review, "validate_references", bind)
    references.test_actual_mcp_binds_current_references_before_read_advice_then_corrects("goal")
    assert len(diagnostics) == 1
    assert diagnostics[0].startswith("/gaps/0/goal: must match the selected Goal row")


@pytest.mark.parametrize("seed", [0, 71])
def test_four_to_five_batch_frontier_records_no_research_and_excludes_failed_work(
    connection_factory, tenant, monkeypatch, seed, record_property
):
    app, _, viewer = staged(connection_factory, tenant, ("North Mill awaits a measured capacity.",))

    class NoResearch:
        def __getattr__(self, name):
            raise AssertionError("The cadence boundary must not execute Learning research: " + name)

    worker = BackgroundLearningWorker(connection_factory, NoResearch(), app.retrieval)
    recorded = []

    def record(principal, job, **kwargs):
        recorded.append(job)
        return {
            "status": "recorded",
            "job_id": job["job_id"],
            "through_batch_count": job["through_batch_count"],
        }

    monkeypatch.setattr(worker, "_execute", record)
    order = list(range(1, 5))
    random.Random(seed).shuffle(order)
    for number in order:
        _batches(connection_factory, viewer, number, number)
        assert worker.run_once(viewer)["status"] == "not_due"
    _batches(connection_factory, viewer, 5, 5)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE workflow_assimilation.batches SET status='failed' "
            "WHERE tenant_id=%s AND batch_id='batch-5'",
            (str(tenant),),
        )
    assert worker.run_once(viewer)["status"] == "not_due" and not recorded
    _batches(connection_factory, viewer, 6, 6)
    result = worker.run_once(viewer)
    assert result["status"] == "recorded" and result["through_batch_count"] == 5
    assert set(recorded[0]["batch_ids"]) == {f"batch:batch-{n}" for n in (1, 2, 3, 4, 6)}
    assert recorded[0]["observed_through_sequence"] == 0
    for _ in range(3):
        assert worker.run_once(viewer) == result
    assert {job["job_id"] for job in recorded} == {result["job_id"]}
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone() == (1,)
    record_property(
        "cadence_frontier",
        json.dumps(
            {
                "seed": seed,
                "delivery_order": order,
                "failed_batch_excluded": "batch-5",
                "job_id": result["job_id"],
                "batch_ids": sorted(recorded[0]["batch_ids"]),
                "learning_research_calls": 0,
            }
        ),
    )


def test_zero_work_handoff_completes_once_and_restart_does_not_redeliver(
    connection_factory, tenant, monkeypatch, record_property
):
    app, _, viewer = staged(connection_factory, tenant, ("North Mill has no learned State yet.",))

    class NoResearchModel:
        calls = 0

        def discover_learning(self, *args, **kwargs):
            self.calls += 1
            raise AssertionError("Cadence qualification must not call a research model")

        test_learning_hypothesis = discover_learning
        run_learning_pass_with_tools = discover_learning

    model = NoResearchModel()
    learning_app = compose_runtime(
        connection_factory, ScriptedProvider(()), scientific_learning_model=model
    )
    loop = learning_app.scientific_learning_loop
    assert loop is not None
    calls = []
    original = loop.run_pass_with_tools

    def record(frontier, seed, **kwargs):
        outcome = original(frontier, seed, **kwargs)
        calls.append((frontier, seed, outcome))
        assert outcome.provider_sessions == 0 and not outcome.outcomes
        return outcome

    monkeypatch.setattr(loop, "run_pass_with_tools", record)
    worker = BackgroundLearningWorker(connection_factory, loop, app.retrieval)
    _batches(connection_factory, viewer, 1, 4)
    assert worker.run_once(viewer)["status"] == "not_due" and not calls
    _batches(connection_factory, viewer, 5, 5)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE workflow_assimilation.batches SET status='failed' "
            "WHERE tenant_id=%s AND batch_id='batch-5'",
            (str(tenant),),
        )
    assert worker.run_once(viewer)["status"] == "not_due" and not calls
    _batches(connection_factory, viewer, 6, 6)
    completed = worker.run_once(viewer)
    assert completed["status"] == "completed" and completed["through_batch_count"] == 5
    assert len(calls) == 1 and model.calls == 0
    assert calls[0][0].observed_through_sequence == 0
    assert worker.run_once(viewer)["status"] == "not_due"
    restarted = BackgroundLearningWorker(connection_factory, loop, app.retrieval)
    assert restarted.run_once(viewer)["status"] == "not_due"
    assert len(calls) == 1 and model.calls == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT batch_ids,status,through_batch_count "
            "FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall() == [([f"batch:batch-{n}" for n in (1, 2, 3, 4, 6)], "completed", 5)]
    record_property(
        "completed_zero_work_frontier",
        json.dumps(
            {
                "job_id": completed["job_id"],
                "through_batch_count": 5,
                "provider_sessions": 0,
                "repeated_delivery": "not_due",
                "fresh_worker": "not_due",
            }
        ),
    )
