"""Follow bridge facts beyond initial history limits without changing authority."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_material import material_context, material_entries
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    PostgresScientificLearningLoop,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_captured_search_quote_becomes_citable_readable_and_serializable():
    data = json.loads(
        (Path(__file__).parent / "fixtures/learning_search_capacity.json").read_text()
    )
    request = LearningHypothesisRequest.model_validate_json(json.dumps(data["request"]))
    output = LearningHypothesisOutput.model_validate_json(json.dumps(data["output"]))
    with pytest.raises(ValueError, match="unissued observation"):
        validate_learning_assessment_references(request, output)
    loop = object.__new__(PostgresScientificLearningLoop)
    expanded = loop._merge_search_trajectories(request, request.search_rounds[0])
    assert len(expanded.trajectories) > 12
    validate_learning_assessment_references(expanded, output)
    assert "entry-db59e2e73f55cf727b38-v1" in material_entries(expanded)
    restored = LearningHypothesisRequest.model_validate_json(expanded.model_dump_json())
    assert restored == expanded
    validate_learning_assessment_references(restored, output)
    # A larger catalog is still not permission to fabricate support.
    case = output.assessment.cases[0]
    wrong = case.observations[0].model_copy(update={"quote": "Invented causal certainty"})
    altered = output.model_copy(
        update={
            "assessment": output.assessment.model_copy(
                update={"cases": (case.model_copy(update={"observations": (wrong,)}),)}
            )
        }
    )
    with pytest.raises(ValueError, match="unsupported quote"):
        validate_learning_assessment_references(restored, altered)


class ThreeSearchModel(ScientificModel):
    def test_learning_hypothesis(self, request):
        if len(request.search_rounds) < request.search_round_limit:
            self.hypothesis_requests.append(request)
            return fixture_output(
                request,
                decision="search",
                search_questions=(
                    f"Find rollback ownership bridge {len(request.search_rounds) + 1}",
                ),
                reason="Follow the next missing bridge.",
            )
        return super().test_learning_hypothesis(request)


def test_three_followup_searches_keep_base_width_publish_once_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ThreeSearchModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    ids = learning_compat.run_frontier_once(loop, frontier).seed_ids
    seed = seed.model_copy(update={"seed_id": ids[0]})
    with patch.object(
        loop._object_states,
        "search_many",
        wraps=loop._object_states.search_many,
    ) as search:
        outcome = learning_compat.run_next_seed(loop, seed)
        assert outcome.disposition == "learned_belief"
        assert outcome.search_count == 3 and outcome.provider_calls == 4
        assert [
            (c.kwargs["max_objects"], c.kwargs["max_entries"], c.kwargs["max_characters"])
            for c in search.call_args_list
        ] == [(8, 16, 16000)] * 3
        assert [len(r.search_rounds) for r in model.hypothesis_requests] == [0, 1, 2, 3]
        assert material_context(model.hypothesis_requests[-1]).remaining_search_rounds == 0
        assert learning_compat.run_next_seed(loop, seed).replayed
        assert search.call_count == 3 and len(model.hypothesis_requests) == 4
    last = model.hypothesis_requests[-1]
    assert (
        batch_learning_hypothesis_requests((last,)).individual_requests()[0].search_round_limit == 3
    )
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.searches WHERE semantic_run_id=%s", (ids[0],)
        ).fetchone() == (3,)
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchone() == (1,)


def test_native_search_budget_counts_successful_distinct_reads():
    data = json.loads(
        (Path(__file__).parent / "fixtures/learning_search_capacity.json").read_text()
    )
    data["request"]["search_rounds"] = []
    data["request"]["search_round_limit"] = 3
    request = LearningHypothesisRequest.model_validate_json(json.dumps(data["request"]))
    attempts = []

    def history(questions):
        attempts.append(questions)
        if len(attempts) == 1:
            raise ValueError("Rejected arguments; no Search completed")
        return {}

    _learning_controls = CodexCliProvider(CodexCliConfig())._learning_question_tools(
        request, history, lambda output: {}, lambda: request
    )
    search = _learning_controls.search
    with pytest.raises(ValueError, match="Rejected arguments"):
        search(("first bridge",))
    for q in ("first bridge", "second bridge", "third bridge"):
        search((q,))
    search(("third bridge",))  # Exact retry uses the host's journaled context.
    with pytest.raises(ValueError, match="allowance exhausted"):
        search(("fourth bridge",))


@pytest.mark.parametrize("round_number", [3, 4])
@pytest.mark.parametrize(
    "historical_contract",
    [
        None,
        "scientific-learning-v22",
        "scientific-learning-v23",
        "scientific-learning-v24",
        "scientific-learning-v25",
    ],
)
def test_later_search_round_failure_preserves_exact_request_and_one_retry(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    round_number,
    historical_contract,
):
    from fyralis.providers.codex_transport import CodexCliTimeout

    class Model(ThreeSearchModel):
        failed = None
        retried = None

        def test_learning_hypothesis(self, request):
            if len(request.search_rounds) == round_number - 1:
                if self.failed is None:
                    self.failed = request
                    raise CodexCliTimeout("settled later-round timeout")
                self.retried = request
            return super().test_learning_hypothesis(request)

    model = Model(write=True, contextualize_non_support=True, neutralize_first_non_support=True)
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    seed = seed.model_copy(update={"seed_id": sid})
    with pytest.raises(CodexCliTimeout):
        learning_compat.run_next_seed(loop, seed)
    if historical_contract:
        from psycopg.rows import dict_row

        from fyralis.semantic_loop.scientific_learning import _settled_seed_retry

        with connection_factory() as c:
            c.execute(
                "UPDATE semantic_runs.learning_batches "
                "SET contract_version=%s "
                "WHERE tenant_id=%s AND learning_run_id=%s",
                (historical_contract, str(tenant), str(frontier.learning_run_id)),
            )
            with c.cursor(row_factory=dict_row) as cursor:
                frozen_seed = cursor.execute(
                    "SELECT * FROM semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s",
                    (str(tenant), sid),
                ).fetchone()
                assert _settled_seed_retry(cursor, tenant, frozen_seed)
        assert loop._seed_search_round_limit(tenant, sid) == 3
        # Historical accounting stays interpretable, but a new prompt cannot resume old work.
        assert loop.recovery_blockers(
            seed.principal, seed.learning_scope, (frontier.learning_run_id,)
        ) == ("job belongs to a retired Learning contract",)
        return
    result = learning_compat.run_next_seed(loop, seed)
    assert model.retried == model.failed
    assert result.disposition == "learned_belief" and result.provider_calls == 5
    assert result.search_count == 3
    assert learning_compat.run_next_seed(loop, seed).replayed
    with connection_factory() as c:
        rows = c.execute(
            "SELECT attempt_number,status,request_digest FROM semantic_runs.attempts "
            "WHERE semantic_run_id=%s ORDER BY attempt_number",
            (sid,),
        ).fetchall()
        assert len(rows) == 5 and rows[round_number - 1][1] == "failed"
        assert rows[-1][0] == 5 and rows[-1][2] == rows[round_number - 1][2]


def test_native_three_searches_keep_journaled_context_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class Native(ScientificModel):
        def test_learning_hypothesis_with_tools(
            self, request, search, submit, current, *, reject_result=None
        ):
            for i in range(3):
                questions = (f"Find rollback history bridge {i + 1}",)
                context = search(questions)
                assert len(context["search_rounds"]) == i + 1
                assert search(questions) == context
            with pytest.raises(Exception, match="Search allowance"):
                search(("fourth distinct bridge",))
            output = super().test_learning_hypothesis(current())
            assert submit(output)["status"] == "accepted"
            return output

    model = Native(write=True, contextualize_non_support=True, neutralize_first_non_support=True)
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    sid = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    seed = seed.model_copy(update={"seed_id": sid})
    result = learning_compat.run_next_seed_with_tools(loop, seed)
    assert result.disposition == "learned_belief" and result.search_count == 3
    with patch.object(model, "test_learning_hypothesis_with_tools", side_effect=AssertionError):
        assert learning_compat.run_next_seed_with_tools(loop, seed).replayed


def test_selected_sources_beyond_twelve_objects_are_never_dropped(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
    from fyralis.semantic_loop.scientific_learning import ScientificLearningSeedRequest
    from tests.support.observed_states import _seed_connected_observed_states

    viewer, workflow, projects, _ = _seed_connected_observed_states(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        owner_count=13,
        paired=False,
    )
    snapshot = (
        PostgresRetrieval(connection_factory)
        .bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("thirteen-selected"),
                question="Compare the selected rollback histories",
            ),
        )
        .snapshot
    )
    request = ScientificLearningSeedRequest(
        tenant_id=tenant, principal=viewer, learning_scope="company", snapshot=snapshot
    )
    loop = object.__new__(PostgresScientificLearningLoop)
    loop._connect = connection_factory
    selected = tuple(f"learning-runtime-entry-{i}-v1" for i in range(1, 14))
    histories = loop._load_trajectories(request, selected, (workflow.object_id,))
    assert {e.entry_version_id for h in histories for e in h.entries} == set(selected)
    assert {e.object_id for h in histories for e in h.entries} == {p.object_id for p in projects}
