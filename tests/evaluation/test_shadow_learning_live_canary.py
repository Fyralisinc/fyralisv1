import json
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from scripts.run_shadow_learning_live_canary import (
    CASE_IDS,
    PREFLIGHT,
    _LearningModelOutput,
    _output_schema,
    _runtime_digest,
    _validate_preflight,
    main,
)


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database)))


def test_shadow_learning_output_schema_requires_explicit_empty_no_candidate_shape() -> None:
    schema = _output_schema()

    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    value = _LearningModelOutput(
        decision="no_candidate",
        statement=None,
        owner_object_id=None,
        basis_trajectory_ids=(),
        basis_entry_version_ids=(),
        addressed_counterexample_trajectory_ids=(),
        reason="The histories do not justify a new pattern.",
    )
    assert value.decision == "no_candidate"


def test_frozen_shadow_learning_preflight_matches_current_runtime_bytes() -> None:
    receipt = _validate_preflight(PREFLIGHT, _runtime_digest())

    assert receipt["case_input_digest"]
    assert receipt["learning_state_writes"] == 0


@pytest.mark.postgres
def test_provider_free_shadow_learning_live_preflight_uses_persisted_history(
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
        assert receipt["provider_free"] is True
        assert receipt["physical_model_calls"] == 0
        assert receipt["learning_state_writes"] == 0
        assert receipt["history_source"]["reader"] == ("PostgresObjectLocalStateStore.load_history")
        assert receipt["history_source"]["current_state_version"] == 6
        assert receipt["history_source"]["loaded_history_versions"] == [1, 3, 5]
        assert receipt["history_source"]["trajectory_state_versions"] == [1, 3, 5]
        assert tuple(item["case_id"] for item in receipt["cases"]) == CASE_IDS
        assert all(item["passed"] for item in receipt["cases"])
        assert receipt["state_counts_before_learning"] == receipt["state_counts_after_learning"]
        assert receipt["state_counts_after_learning"] == {
            "observed_state_effects": 6,
            "observed_state_entry_versions": 6,
            "propositions": 0,
            "memory_commits": 0,
            "investigations": 0,
        }
    finally:
        if database is not None:
            _drop_database(database)
