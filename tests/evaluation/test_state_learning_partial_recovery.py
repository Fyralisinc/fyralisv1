from typing import Any

import pytest

from scripts.prove_state_learning_partial_recovery import _failed_invariants


def _passing_result() -> dict[str, Any]:
    return {
        "source_next_ordinal": 12_511,
        "database_committed_through_ordinal": 12_520,
        "first_recovery_next_ordinal": 12_521,
        "second_recovery_next_ordinal": 12_521,
        "database_unchanged_after_first": True,
        "database_unchanged_after_second": True,
        "event_type_counts_before": {"runtime_trace": 12_513, "signal_processed": 12_520},
        "event_type_counts_after_first": {
            "runtime_batch_trace": 1,
            "runtime_trace": 12_520,
            "signal_processed": 12_520,
        },
        "event_type_counts_after_second": {
            "runtime_batch_trace": 1,
            "runtime_trace": 12_520,
            "signal_processed": 12_520,
        },
        "source_artifacts_unchanged": True,
        "provider_calls": 0,
    }


def test_partial_recovery_accepts_only_exact_idempotent_catchup() -> None:
    assert _failed_invariants(_passing_result()) == []


@pytest.mark.parametrize(
    "mutation, expected",
    (
        (
            lambda result: result.update(first_recovery_next_ordinal=12_511),
            "first_recovery_caught_up",
        ),
        (
            lambda result: result.update(database_unchanged_after_first=False),
            "canonical_database_unchanged",
        ),
        (
            lambda result: result["event_type_counts_after_second"].update(runtime_batch_trace=2),
            "one_shared_batch_trace_written",
        ),
        (
            lambda result: result["event_type_counts_after_first"].update(runtime_trace=12_519),
            "all_pending_trace_references_completed",
        ),
    ),
)
def test_partial_recovery_rejects_missing_proof(mutation: Any, expected: str) -> None:
    result = _passing_result()
    mutation(result)
    assert expected in _failed_invariants(result)
