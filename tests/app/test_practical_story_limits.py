from fyralis_evaluation.companyyear import CorpusExecutionConfig


def test_width20_search_and_output_budget_reaches_semantic_config():
    config = CorpusExecutionConfig(
        assimilation_batch_size=20,
        bootstrap_max_characters=100_000,
        search_max_characters=100_000,
        search_max_results=100,
        max_search_rounds=3,
    )
    for state_only in (False, True):
        semantic = config.semantic_config(state_only=state_only)
        assert semantic.max_search_rounds == 3
        assert semantic.bootstrap_max_characters == semantic.search_max_characters == 100_000
        assert semantic.search_max_results == 100
        assert semantic.max_actions_per_finalization == 80
        assert semantic.max_evidence_references_per_finalization == 320
    assert "max_search_rounds" not in CorpusExecutionConfig().model_dump(mode="json")
