from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from fyralis.evaluation.long_horizon import LongHorizonCorpusManifest
from scripts.run_state_learning_companyyear_18k import (
    EXPECTED_CURSORS,
    INVOCATION_LIMITS,
    MANIFEST,
    SIGNAL_COUNT,
    _failed_invariants,
)
from scripts.run_state_only_companyyear_650 import materialize_prefix_corpus


def _passing_result() -> dict[str, Any]:
    return {
        "execution": {
            "invocation_next_ordinals": list(EXPECTED_CURSORS),
            "completed": True,
            "next_ordinal": SIGNAL_COUNT + 1,
            "total_ordinals": SIGNAL_COUNT,
            "counters": {"assimilation_routes": SIGNAL_COUNT},
        },
        "corpus_postgres": {
            "propositions": 0,
            "memory_commits": 0,
            "investigations": 0,
            "assimilation_batches": SIGNAL_COUNT // 10,
            "minimum_batch_size": 10,
            "maximum_batch_size": 10,
            "assimilation_batch_members": SIGNAL_COUNT,
        },
        "source_evidence_boundary": {
            "source_descriptors": 48,
            "source_descriptors_with_category_description": 48,
            "source_description_evidence_rows": 0,
            "source_description_state_rows": 0,
        },
        "corpus_state_quality": {
            "maximum_active_entries_per_effect": 1,
            "final_maximum_active_entries_per_scope": 1,
            "final_active_entries": 12,
            "final_active_scopes": 12,
            "non_project_entry_versions": 0,
            "unexpected_statement_count": 0,
            "duplicate_revisions": 0,
            "temporal_regressions": 0,
            "stale_only_entry_versions": 0,
            "ambiguous_only_adds": 0,
            "operations": {"add": 1, "revise": 1, "close": 1},
        },
        "periodic_learning": [
            {
                "disposition": "no_candidate",
                "provider_calls": 0,
                "from_learning_sequence": index,
                "through_learning_sequence": index + 1,
            }
            for index in range(len(INVOCATION_LIMITS))
        ],
        "learning_probe": {
            "failed_invariants": [],
            "learning_outcome": {"disposition": "written"},
            "learning_replay": {"replayed": True},
            "downstream_replay": {"replayed": True},
            "metrics": {"learning_provider_calls": 1},
            "retrieval_probe": {
                "expected_evidence_retrieved": True,
                "read_only": True,
            },
        },
        "question_checkpoints": [
            {
                "question": {"cites_state_basis": True, "read_only": True},
                "replay": {"read_only": True},
                "exact_replay": True,
            }
            for _ in INVOCATION_LIMITS
        ],
        "saved_question": {"cites_state_basis": True, "read_only": True},
        "replay": {"completed": True, "matched": True},
    }


def test_18k_gate_accepts_only_the_complete_composite_proof() -> None:
    assert _failed_invariants(_passing_result()) == []


@pytest.mark.parametrize(
    ("mutation", "expected_failure"),
    (
        (lambda result: result["execution"].update(completed=False), "all_18000_signals_completed"),
        (
            lambda result: result["periodic_learning"][0].update(provider_calls=1),
            "periodic_learning_checkpointed_without_false_candidate",
        ),
        (
            lambda result: result["corpus_state_quality"].update(final_active_entries=13),
            "bounded_project_state",
        ),
        (
            lambda result: result["corpus_state_quality"].update(temporal_regressions=1),
            "temporal_and_source_quality_guarded",
        ),
        (
            lambda result: result["question_checkpoints"][0].update(exact_replay=False),
            "checkpoint_questions_grounded_read_only_and_replayed",
        ),
        (
            lambda result: result["replay"].update(matched=False),
            "completed_replay_is_exact",
        ),
    ),
)
def test_18k_gate_rejects_missing_proof(
    mutation: Callable[[dict[str, Any]], None], expected_failure: str
) -> None:
    result = _passing_result()
    mutation(result)

    assert expected_failure in _failed_invariants(result)


def test_prefix_materializer_rejects_non_positive_count(tmp_path: Path) -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)

    with pytest.raises(ValueError, match="signal_count must be positive"):
        materialize_prefix_corpus(manifest, tmp_path, signal_count=0)
