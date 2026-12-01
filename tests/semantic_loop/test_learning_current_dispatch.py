"""The current runtime has one research protocol; old assays require an explicit adapter."""

from tests.semantic_loop.test_native_learning_pass import pass_runtime as pass_runtime


def test_current_loop_exposes_native_dispatch_without_historical_fallback(pass_runtime):
    loop, frontier, request, model = pass_runtime()
    for retired in (
        "run_frontier_once",
        "run_next_seed",
        "run_next_seed_with_tools",
        "run_seed_batch",
    ):
        assert not hasattr(loop, retired), retired
    result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed" and len(result.outcomes) == 2 and model.sessions == 1
    assert loop.run_pass_with_tools(frontier, request).replayed and model.sessions == 1
