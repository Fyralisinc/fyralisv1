"""Delivery correction keeps constant base width while preserving research depth and replay."""

from unittest.mock import patch

from fyralis.semantic_loop.scientific_learning import batch_learning_hypothesis_requests
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


def test_native_delivery_correction_keeps_base_width_depth_publication_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    widths = (1, 1, 1, 1)
    model = PassModel()
    original = model.run_learning_pass_with_tools
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    contexts = []

    def run(request, select, prepare, **kwargs):
        def investigate(seed_id):
            question = prepare(seed_id)
            if not contexts:
                assert question.current().search_round_limit is None
                assert question.lookup_investigations is not None
                rejected = question.lookup_investigations(
                    {"question": "Who controls approval?", "focus_objects": ["unissued"]}
                )
                assert rejected["status"] == "rejected"
                assert rejected["eligible_focus_object_ids"] == sorted(
                    str(owner.object_id) for owner in question.current().owner_candidates
                )
                corrected = question.lookup_investigations(
                    {"question": "Who controls approval?", "resolution_need": "Approval records."}
                )
                assert corrected["reference_authority"] == "reuse_only"
                for n in range(4):
                    question.search((f"rollback ownership lead {n}",))
                context = question.current()
                contexts.append(context)
                rebuilt = batch_learning_hypothesis_requests((context,)).individual_requests()[0]
                assert rebuilt.search_rounds == context.search_rounds
                assert [r.breadth for r in context.search_rounds] == [None] * 4
                assert all(r.source_search.cutoff == seed.snapshot for r in context.search_rounds)
            return question

        original(request, select, investigate, **kwargs)

    model.run_learning_pass_with_tools = run
    with patch.object(loop._object_states, "search", wraps=loop._object_states.search) as search:
        result = loop.run_pass_with_tools(frontier, seed)
    assert len(result.outcomes) == 2 and result.outcomes[0].disposition == "learned_belief"
    assert [call.kwargs["max_objects"] for call in search.call_args_list] == [8 * w for w in widths]
    assert [r.source_search.request.budget.max_results for r in contexts[0].search_rounds] == [
        8 * w for w in widths
    ]
    with connection_factory() as connection:
        saved = connection.execute(
            "SELECT request_json FROM semantic_runs.searches WHERE semantic_run_id=%s "
            "ORDER BY search_ordinal",
            (contexts[0].seed_id,),
        ).fetchall()
    assert len(saved) == 4
    assert [r[0].get("breadth") for r in saved] == [None] * 4
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("no provider")
    ):
        assert loop.run_pass_with_tools(frontier, seed).replayed


def test_historical_v42_breadth_rounds_remain_losslessly_readable():
    from fyralis.semantic_loop.scientific_learning import LearningSearchRound
    from tests.support.providers_learning_material import request_with_entries

    request = request_with_entries()
    historical = LearningSearchRound(
        ordinal=1,
        questions=("Expand candidate coverage.",),
        breadth="expanded",
        trajectories=request.trajectories,
        result_digest="0" * 64,
    )
    original = request.model_copy(update={"search_rounds": (historical,)})
    rebuilt = batch_learning_hypothesis_requests((original,)).individual_requests()[0]
    assert rebuilt.search_rounds == original.search_rounds
    assert rebuilt.search_rounds[0].model_dump(mode="json")["breadth"] == "expanded"
