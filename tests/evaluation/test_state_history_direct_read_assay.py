from scripts.run_state_history_direct_read_assay import (
    DIRECT_P95_LIMIT_MS,
    STORE_P95_LIMIT_MS,
    _percentile_nearest_rank,
    _plan_facts,
    _summary,
)


def test_nearest_rank_percentile_is_deterministic() -> None:
    samples = [4.0, 1.0, 3.0, 2.0, 5.0]

    assert _percentile_nearest_rank(samples, 0.5) == 3.0
    assert _percentile_nearest_rank(samples, 0.95) == 5.0


def test_h6_keeps_existing_index_only_when_plan_latency_and_rows_pass() -> None:
    plan = {
        "Plan": {
            "Node Type": "Sort",
            "Plans": [
                {
                    "Node Type": "Index Scan",
                    "Relation Name": "object_local_state_effects",
                    "Index Name": "object_local_state_latest_idx",
                }
            ],
        },
        "Planning Time": 0.1,
        "Execution Time": 0.2,
    }
    facts = _plan_facts(plan)
    direct = {"p95_ms": DIRECT_P95_LIMIT_MS}
    store = {"p95_ms": STORE_P95_LIMIT_MS}

    result = _summary(
        direct_latency=direct,
        store_latency=store,
        plan_facts=facts,
        direct_versions_match=True,
        store_versions_match=True,
    )

    assert facts["index_backed"] is True
    assert result == {
        "passed": True,
        "direct_query_index_backed": True,
        "direct_query_within_p95_limit": True,
        "store_load_within_p95_limit": True,
        "direct_versions_match": True,
        "store_versions_match": True,
        "new_index_recommended": False,
        "decision": "KEEP_EXISTING_OWNER_VERSION_INDEX",
    }


def test_h6_does_not_recommend_an_index_for_only_store_layer_latency() -> None:
    facts = {
        "index_backed": True,
    }

    result = _summary(
        direct_latency={"p95_ms": 1.0},
        store_latency={"p95_ms": STORE_P95_LIMIT_MS + 1.0},
        plan_facts=facts,
        direct_versions_match=True,
        store_versions_match=True,
    )

    assert result["passed"] is False
    assert result["new_index_recommended"] is False
    assert result["decision"] == "MEASURE_FIRST_FAILED_DO_NOT_ADD_INDEX_BLINDLY"
