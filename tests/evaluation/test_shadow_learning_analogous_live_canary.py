import json
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from fyralis.objects import ObjectKind
from scripts.run_shadow_learning_analogous_live_canary import (
    PREFLIGHT,
    _cases,
    _load_analogous_state_histories,
    _render_prompt,
    _runtime_digest,
    _statement_is_qualified,
    _validate_analogous_cohort,
    _validate_preflight,
    main,
)


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database)))


def test_frozen_analogous_shadow_preflight_matches_current_runtime_bytes() -> None:
    receipt = _validate_preflight(PREFLIGHT, _runtime_digest())

    assert receipt["case_input_digest"]
    assert receipt["learning_state_writes"] == 0


def test_qualified_contrast_does_not_require_counterexample_name_in_statement() -> None:
    assert _statement_is_qualified(
        "Across reviewed projects, missing rollback owners were associated with approval waits; "
        "by contrast, the reviewed project with a preassigned rollback owner had no wait. This "
        "association does not establish causation."
    )


@pytest.mark.postgres
def test_provider_free_analogous_shadow_uses_reviewed_project_histories(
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
        assert receipt["history_source"]["analogy_authority"] == (
            "frozen reviewed same-kind Project cohort"
        )
        assert receipt["history_source"]["direct_connections_used"] is False
        assert receipt["history_source"]["object_kind"] == "project"
        assert receipt["history_source"]["repeated_object_cohort_rejected"] is True
        assert all(
            len(object_ids) == 1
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
            "observed_state_effects": 8,
            "observed_state_entry_versions": 8,
            "propositions": 0,
            "memory_commits": 0,
            "investigations": 0,
        }

        base, names, history_proof = _load_analogous_state_histories(f"postgresql:///{database}")
        cases = _cases(base, history_proof)
        positive_prompt = _render_prompt(cases[0], names)
        assert "similarity is not a relationship" in positive_prompt
        assert "Never include a" in positive_prompt
        assert "counterexample_trajectory_id" in positive_prompt
        assert 'share the word "blocked"' in positive_prompt

        object_kinds = {
            entry.object_id: ObjectKind.PROJECT
            for trajectory in base.trajectories
            for entry in trajectory.entries
        }
        with pytest.raises(ValueError, match="repeats one Object"):
            _validate_analogous_cohort((base.trajectories[0], base.trajectories[0]), object_kinds)
    finally:
        if database is not None:
            _drop_database(database)
