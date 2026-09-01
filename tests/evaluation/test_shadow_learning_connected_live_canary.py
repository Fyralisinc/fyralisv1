import json
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from fyralis.semantic_loop.learning import (
    ShadowLearningProposal,
    assess_shadow_learning_candidate,
    counterexample_review_digest,
)
from scripts.run_shadow_learning_connected_live_canary import (
    PREFLIGHT,
    _cases,
    _load_connected_state_histories,
    _render_prompt,
    _runtime_digest,
    _validate_preflight,
    main,
)


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database)))


def test_frozen_connected_shadow_preflight_matches_current_runtime_bytes() -> None:
    receipt = _validate_preflight(PREFLIGHT, _runtime_digest())

    assert receipt["case_input_digest"]
    assert receipt["learning_state_writes"] == 0


@pytest.mark.postgres
def test_provider_free_connected_shadow_uses_exact_persisted_pairs(
    tmp_path: Path,
) -> None:
    receipt_path = tmp_path / "preflight.json"
    run_root = tmp_path / "runs"
    database: str | None = None
    try:
        assert (
            main(
                (
                    "--provider-free",
                    "--receipt",
                    str(receipt_path),
                    "--run-root",
                    str(run_root),
                )
            )
            == 0
        )
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        database = receipt["database"]["name"]

        assert receipt["passed"] is True
        assert receipt["physical_model_calls"] == 0
        assert receipt["learning_state_writes"] == 0
        assert receipt["history_source"]["reader"] == ("PostgresObjectLocalStateStore.load_history")
        assert receipt["history_source"]["connection_authority"] == (
            "persisted State-entry grounded_object_ids"
        )
        assert receipt["history_source"]["process_history_versions"] == [1, 3, 5]
        assert receipt["history_source"]["disconnected_pair_rejected"] is True
        assert all(
            len(object_ids) == 2
            for object_ids in receipt["history_source"]["trajectory_object_ids"].values()
        )
        assert [item["model_output"]["decision"] for item in receipt["cases"]] == [
            "propose",
            "propose",
            "no_candidate",
            "no_candidate",
            "no_candidate",
        ]
        assert all(item["passed"] for item in receipt["cases"])
        assert receipt["state_counts_before_learning"] == receipt["state_counts_after_learning"]
        assert receipt["state_counts_after_learning"] == {
            "observed_state_effects": 12,
            "observed_state_entry_versions": 12,
            "propositions": 0,
            "memory_commits": 0,
            "investigations": 0,
        }

        base, names, history_proof = _load_connected_state_histories(f"postgresql:///{database}")
        shared_rule = _cases(base, history_proof, names)[3].context
        positive_prompt = _render_prompt(_cases(base, history_proof, names)[0], names)
        assert "Never include a" in positive_prompt
        assert "counterexample_trajectory_id" in positive_prompt
        proposal = ShadowLearningProposal(
            candidate_id="shared-rule-must-not-learn",
            dimension="manual sign-off pattern",
            statement="Projects governed by R-7 repeatedly require manual sign-off.",
            owner_object_id=shared_rule.eligible_owner_ids_nearest_first[0],
            basis_trajectory_ids=tuple(
                sorted(item.trajectory_id for item in shared_rule.trajectories)
            ),
            basis_entry_version_ids=tuple(
                sorted(
                    {
                        entry.entry_version_id
                        for item in shared_rule.trajectories
                        for entry in item.entries
                    }
                )
            ),
            counterexample_review_digest=counterexample_review_digest(
                shared_rule.counterexample_review
            ),
        )
        assessment = assess_shadow_learning_candidate(shared_rule, proposal)

        assert assessment.disposition == "rejected"
        assert "overlapping_basis_entries" in assessment.rejection_reasons
        assert assessment.would_write is False
    finally:
        if database is not None:
            _drop_database(database)
