"Rich demo Goals use real native releases; no live model or company transport."

from datetime import UTC, datetime

import pytest

from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationDenied,
    ReviseGoalRequest,
)
from fyralis.app.goal_gaps import GoalGapDenied
from fyralis.app.goal_graph import GoalGraphDenied
from fyralis.foundation import ObjectId, PrincipalId
from fyralis.product.goals import ProductGoalService
from fyralis.retrieval import BootstrapMode, ContextTrigger
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    RunCapability,
    RunMode,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.production_style_goals import (
    SPECS,
    _GoalOnlyModel,
    finalize_production_style_goals,
    install_production_style_goals,
)
from tests.support.production_style_work import _run
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize(
    "question",
    (
        "What's blocking the F-77 release?",
        "Explain this saved Goal: " + SPECS["release"]["desired_state"],
    ),
)
def test_goal_fixture_delegates_native_product_ask_without_intercepting_its_text(question):
    class Ask:
        def __init__(self):
            self.requests = []
            self.response = SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(AnswerSegment(text="Ordinary Ask delegate.", factual=False),),
                        coverage_statement="Routing assertion only.",
                    ),
                )
            )

        def deliberate(self, request):
            self.requests.append(request)
            return self.response

    base = _request()
    context = base.context.model_copy(
        update={
            "mode": BootstrapMode.ANSWER,
            "trigger": ContextTrigger(mode=BootstrapMode.ANSWER, question=question),
        }
    )
    request = SemanticTurnRequest.model_validate_json(
        base.model_copy(
            update={
                "question_user_message": question,
                "mode": RunMode.QUESTION,
                "phase": SemanticPhase.FINALIZATION,
                "capabilities": frozenset({RunCapability.ANSWER}),
                "context": context,
                "allowed_tools": (SemanticToolName.ANSWER,),
            }
        ).model_dump_json()
    )
    assert request.allow_goal_gap is False and request.goal_next_context is None
    delegate = Ask()
    model = _GoalOnlyModel(delegate, {})
    assert model.deliberate(request) is delegate.response
    assert delegate.requests == [request]
    assert model.responses == 0 and model.last_error is None


def test_six_rich_native_goals_current_next_graph_replay_readonly_and_scope(
    connection_factory, tmp_path, tenant
):
    runtime, host, p, _, seed, _ = installed_company(
        connection_factory, tmp_path, tenant, datetime.now(UTC)
    )
    with connection_factory() as connection:
        initial_tools = {
            table: connection.execute(f"SELECT count(*) FROM tool_execution.{table}").fetchone()[0]
            for table in ("work", "actions", "grants")
        }
    delegate = runtime.semantic_loop._model
    directory = tmp_path / "rich-goals"
    context = install_production_style_goals(runtime, host, p, seed, directory)
    assert context.pop("_fresh_goal_setup") is True
    assert set(context["goal_ids"]) == set(context["source_ids"]) == set(SPECS)
    assert len(context["home_cards"]) == 6
    assert set(context["next_run_ids"]) == set(SPECS)
    assert runtime.semantic_loop._model.delegate is delegate
    product = ProductGoalService(
        connect=runtime.connect,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        authorizer=lambda actor, goal: (
            actor == p and str(goal.owner_object_id) in context["owner_ids"]
        ),
    )
    for key, goal_id in context["goal_ids"].items():
        focus = product.focus(p, goal_id)
        assert focus.gap.freshness == "current" and focus.gap.assessment_id
        assert focus.gap.brief.title == SPECS[key]["title"]
        assert context["source_ids"][key] in focus.gap.brief.evidence_ids
        assert 3 <= len(focus.gap.conditions) <= 5
        assert any(condition.status == "satisfied" for condition in focus.gap.conditions)
        assert any(condition.status != "satisfied" for condition in focus.gap.conditions)
        assert any(condition.interventions for condition in focus.gap.conditions)
        assert focus.latest_next.status == "completed"
        assert focus.latest_next.freshness == "current"
        assert focus.latest_next.answer.goal_next.status == "ready"
        assert focus.latest_next.acceptance is None
        if key == "release":
            assert focus.latest_next.run_id == context["next_run_ids"][key]
            execution = focus.latest_next.answer.goal_next.recommendation.execution
            assert execution is not None
            assert execution.model_dump(mode="json") == context["release_execution"]
        assert focus.goal.status == "active"  # Local files do not establish business fulfillment.
    graph = runtime.goal_graphs.read(p, context["goal_ids"]["operating_review"])
    assert len(graph.relations) == 5 and len(graph.routes) == 1

    def counts():
        with connection_factory() as connection:
            return {
                table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "evidence.items",
                    "semantic_runs.goal_versions",
                    "semantic_runs.goal_gap_assessments",
                    "semantic_runs.goal_next_runs",
                    "tool_execution.work",
                    "tool_execution.actions",
                    "tool_execution.grants",
                )
            }

    before = counts()
    assert all(before["tool_execution." + table] == value for table, value in initial_tools.items())
    model = runtime.semantic_loop._model
    calls = model.responses
    assert calls >= 12
    original_metadata = (directory / "production-style-goals.json").read_bytes()
    assert install_production_style_goals(runtime, host, p, seed, directory) == context
    assert counts() == before and model.responses == calls
    assert (
        install_production_style_goals(runtime, host, p, seed, directory, read_only=True) == context
    )
    assert product.focus(p, context["goal_ids"]["supplier"]).latest_next.freshness == "current"
    assert counts() == before and model.responses == calls
    assert (directory / "production-style-goals.json").read_bytes() == original_metadata

    other = p.model_copy(update={"principal_id": PrincipalId("unrelated-rich-demo-reader")})
    with pytest.raises(GoalGapDenied):
        runtime.goal_gaps.get(other, context["goal_ids"]["supplier"])
    with pytest.raises(GoalGraphDenied):
        runtime.goal_graphs.read(other, context["goal_ids"]["operating_review"])
    with pytest.raises(GoalDeclarationDenied):
        runtime.goal_declarations.create(
            other,
            CreateGoalRequest(
                command_id="unrelated-rich-goal",
                owner_object_id=seed.actor.object_id,
                desired_state="Unauthorized demo change",
            ),
        )
    assert counts() == before and model.responses == calls
    assert product.focus(p, context["goal_ids"]["supplier"]).gap.brief is not None

    # Reopening configuration preserves a genuine human revision rather than reseeding it.
    install_production_style_goals(runtime, host, p, seed, directory)
    old = runtime.goal_gaps.get(p, context["goal_ids"]["supplier"]).goal
    changed = runtime.goal_declarations.revise(
        p,
        ReviseGoalRequest(
            command_id="human-revised-supplier-scope",
            goal_id=old.goal_id,
            expected_version_id=old.version_id,
            desired_state=(
                "Supplier exceptions are reviewed with an explicit missing-date decision."
            ),
        ),
    )
    after_revision = counts()
    assert install_production_style_goals(runtime, host, p, seed, directory) == context
    assert counts() == after_revision
    current = runtime.goal_gaps.get(p, old.goal_id)
    assert current.goal.version_id == changed.goal.version_id
    assert current.goal.desired_state == changed.goal.desired_state
    assert ObjectId(context["people"]["Preparer"]) == seed.actor.object_id


def test_final_goal_setup_reassesses_late_native_work_and_preserves_origins(
    connection_factory, tmp_path, tenant
):
    runtime, host, p, _, seed, _ = installed_company(
        connection_factory, tmp_path, tenant, datetime.now(UTC)
    )
    directory = tmp_path / "final-goals"
    initial = install_production_style_goals(runtime, host, p, seed, directory)
    initial_bytes = (directory / "production-style-goals.json").read_bytes()
    release_id = initial["goal_ids"]["release"]
    original_next_id = initial["next_run_ids"]["release"]
    original_next = runtime.goal_next.read(p, release_id, original_next_id)
    original_assessments = {
        key: runtime.goal_gaps._store.history(p, goal_id).assessments[0]
        for key, goal_id in initial["goal_ids"].items()
    }
    frame = runtime.goal_next.launch_prepared_work(
        p,
        release_id,
        original_next_id,
        command_id="rich-finalization:release-work",
        proposal_digest=original_next.proposal_digest,
        values={},
        execution=runtime.capability_execution,
    )
    assert hasattr(frame, "request")
    frame = _run(host, p, frame.request.command_id)
    assert frame.status == "waiting"
    original_work = frame.model_dump_json()
    assert all(
        runtime.goal_gaps.get(p, goal_id, include_connections=False).current_gap.freshness
        == "stale"
        for goal_id in initial["goal_ids"].values()
    )

    def counts():
        with connection_factory() as connection:
            return {
                table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "evidence.items",
                    "semantic_runs.goal_versions",
                    "semantic_runs.goal_gap_assessments",
                    "semantic_runs.goal_next_runs",
                    "tool_execution.work",
                    "tool_execution.actions",
                    "tool_execution.grants",
                )
            }

    before = counts()
    saved_initial = install_production_style_goals(runtime, host, p, seed, directory)
    assert "_fresh_goal_setup" not in saved_initial
    assert (
        finalize_production_style_goals(runtime, host, p, seed, saved_initial, directory)
        == saved_initial
    )
    assert (
        finalize_production_style_goals(runtime, host, p, seed, initial, directory, read_only=True)
        == initial
    )
    assert counts() == before
    assert not (directory / "production-style-goals-final.json").exists()

    final = finalize_production_style_goals(runtime, host, p, seed, initial, directory)
    after = counts()
    assert final["initial_next_run_ids"] == initial["next_run_ids"]
    assert "_fresh_goal_setup" not in final
    assert (
        after["semantic_runs.goal_gap_assessments"]
        == before["semantic_runs.goal_gap_assessments"] + 6
    )
    assert after["semantic_runs.goal_next_runs"] == before["semantic_runs.goal_next_runs"] + 6
    assert all(
        after[table] == before[table]
        for table in before
        if table not in {"semantic_runs.goal_gap_assessments", "semantic_runs.goal_next_runs"}
    )
    for key, goal_id in final["goal_ids"].items():
        gap = runtime.goal_gaps.get(p, goal_id, include_connections=False).current_gap
        assert gap.freshness == "current" and gap.assessment_id
        run = runtime.goal_next.read(p, goal_id, final["next_run_ids"][key])
        assert run.freshness == "current" and run.gap_assessment_id == gap.assessment_id
        assert final["next_run_ids"][key] != initial["next_run_ids"][key]
        old = runtime.goal_next.read(p, goal_id, initial["next_run_ids"][key])
        assert old.freshness == "historical"
        records = runtime.goal_gaps._store.history(p, goal_id).assessments
        assert original_assessments[key] in records
    assert host.work.read_saved(p, frame.request.command_id).model_dump_json() == original_work
    original = runtime.goal_next.read(p, release_id, original_next_id)
    assert original.acceptance == original_next.acceptance
    assert frame.request.goal_next_run_id == original_next_id
    assert frame.request.goal_id == release_id
    assert frame.request.goal_version == original_next.goal_version_id
    assert (directory / "production-style-goals.json").read_bytes() == initial_bytes

    final_bytes = (directory / "production-style-goals-final.json").read_bytes()
    model_calls = runtime.semantic_loop._model.responses
    for read_only in (False, True):
        assert (
            install_production_style_goals(runtime, host, p, seed, directory, read_only=read_only)
            == final
        )
        assert (
            finalize_production_style_goals(
                runtime, host, p, seed, final, directory, read_only=read_only
            )
            == final
        )
    assert counts() == after and runtime.semantic_loop._model.responses == model_calls
    assert (directory / "production-style-goals-final.json").read_bytes() == final_bytes

    # A retained fresh setup context cannot turn a later human revision into a
    # fixture-authored refresh, even before another final-stage file exists.
    install_production_style_goals(runtime, host, p, seed, directory)
    goal = runtime.goal_gaps.get(p, final["goal_ids"]["supplier"]).goal
    revised = runtime.goal_declarations.revise(
        p,
        ReviseGoalRequest(
            command_id="human-after-rich-finalization",
            goal_id=goal.goal_id,
            expected_version_id=goal.version_id,
            desired_state="Supplier follow-up needs my separately reviewed missing-date rule.",
        ),
    )
    revised_counts = counts()
    untouched = directory / "unopened-finalization"
    with pytest.raises(ValueError, match="Human Goal changes"):
        finalize_production_style_goals(runtime, host, p, seed, initial, untouched)
    assert not untouched.exists()
    assert counts() == revised_counts and runtime.semantic_loop._model.responses == model_calls
    assert finalize_production_style_goals(runtime, host, p, seed, final, directory) == final
    assert runtime.goal_gaps.get(p, goal.goal_id).goal.version_id == revised.goal.version_id
    assert counts() == revised_counts


def test_explicit_gap_history_preserves_current_gate_and_complete_read_authority(
    connection_factory, tmp_path, tenant, monkeypatch
):
    """New evidence needs reassessment; history still rechecks every saved input."""
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, _, seed, _ = installed_company(
        connection_factory, tmp_path, tenant, datetime.now(UTC)
    )
    context = install_production_style_goals(runtime, host, p, seed, tmp_path / "history-goals")
    goal_id = context["goal_ids"]["release"]
    current = runtime.goal_gaps.get(p, goal_id, include_connections=False)
    assessment_id = current.current_gap.assessment_id
    saved = runtime.goal_gaps._store.get_assessment(p, assessment_id)
    commit_evidence(
        runtime.evidence,
        tenant,
        source="audit-update",
        item="1",
        content="A new local source arrived.",
    )
    calls = runtime.semantic_loop._model.responses
    assert (
        runtime.goal_gaps.get(p, goal_id, include_connections=False).current_gap.freshness
        == "stale"
    )
    historical = runtime.goal_gaps.history(p, goal_id, limit=1).assessments
    assert historical[0].assessment_id == assessment_id
    assert historical[0].freshness == "stale"
    assert historical[0].brief == current.current_gap.brief
    assert runtime.semantic_loop._model.responses == calls

    with monkeypatch.context() as patch:
        patch.setattr(runtime.goal_gaps, "_reader_authorizer", lambda *_: False)
        with pytest.raises(GoalGapDenied):
            runtime.goal_gaps.history(p, goal_id, limit=1)
    assert runtime.goal_gaps.history(p, goal_id, limit=1).assessments == historical

    # A saved Question includes inputs beyond the Goal declaration's own source.
    source_id = next(
        e
        for e in saved.released.receipt.evidence_ids
        if e not in current.goal.supporting_evidence_ids
    )
    with connection_factory() as connection:
        original = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(source_id)),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['history-not-permitted'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(source_id)),
        )
    assert runtime.goal_gaps.history(p, goal_id, limit=1).assessments == ()
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (original, str(tenant), str(source_id)),
        )
    assert runtime.goal_gaps.history(p, goal_id, limit=1).assessments == historical
    assert (
        runtime.goal_gaps.get(p, goal_id, include_connections=False).current_gap.freshness
        == "stale"
    )
    assert runtime.semantic_loop._model.responses == calls
