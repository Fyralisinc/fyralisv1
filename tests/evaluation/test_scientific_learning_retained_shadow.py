from scripts.run_scientific_learning_retained_shadow import (
    DEFAULT_CALL_LIMIT,
    DEFAULT_MAX_SEEDS,
    DEFAULT_MAX_TRANSITIONS,
    EXPECTED_SOURCE_DUMP_SHA256,
    _preflight_payload,
)


def test_retained_shadow_preflight_is_zero_call_and_bounded() -> None:
    payload = _preflight_payload()

    assert payload["provider_free"] is True
    assert payload["physical_model_calls"] == 0
    assert payload["passed"] is True
    assert payload["runtime"]["source_dump_sha256"] == EXPECTED_SOURCE_DUMP_SHA256
    assert payload["bounds"] == {
        "frontier_batches": 1,
        "max_transitions": DEFAULT_MAX_TRANSITIONS,
        "max_seeds": DEFAULT_MAX_SEEDS,
        "physical_call_limit": DEFAULT_CALL_LIMIT,
    }
