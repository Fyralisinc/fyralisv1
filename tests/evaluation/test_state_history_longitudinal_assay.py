import json
from collections.abc import Callable
from pathlib import Path

import pytest
from psycopg import Connection

from scripts.run_state_history_longitudinal_assay import (
    ASSAY_VERSION,
    PHYSICAL_CALL_LIMIT,
    PUBLIC_BASELINE_STATE_VERSION,
    RESTRICTED_STATE_VERSION,
    RESTRICTED_SUBSTANCE,
    SIGNALS,
    ProviderFreeH7Model,
    _execution_config,
    _runtime_manifest,
    _validated_preflight,
    build_provider_free_receipt,
    execute_h7,
    main,
    validate_contract,
)


def test_h7_contract_is_five_exact_ten_signal_batches_without_answer_leakage() -> None:
    validate_contract()

    assert len(SIGNALS) == 50
    assert [item.ordinal for item in SIGNALS] == list(range(1, 51))
    assert [len(SIGNALS[index : index + 10]) for index in range(0, 50, 10)] == [
        10,
        10,
        10,
        10,
        10,
    ]
    assert (
        RESTRICTED_SUBSTANCE.casefold() not in " ".join(item.content for item in SIGNALS).casefold()
    )
    config = _execution_config("provider-free-test", "frozen-test")
    assert config.search_max_results == 24
    assert config.search_max_characters == 24_000


def test_provider_free_h7_uses_automatic_history_exact_lineage_and_zero_call_replay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    execution = execute_h7(
        connection_factory,
        ProviderFreeH7Model(),
        provider_id="provider-free-state-history-h7-test",
        model_version="frozen-h7-responses-v1",
    )

    assert execution["passed"] is True
    assert execution["automatic_history_selection"] is True
    assert execution["oracle_history_injection"] is False
    assert execution["signal_count"] == 50
    assert execution["batch_size"] == 10
    assert execution["semantic_attempts"] == 8
    assert execution["physical_call_limit"] == PHYSICAL_CALL_LIMIT == 10
    assert execution["reactivation"] == {
        "legal_cause": True,
        "capacity_rule": True,
        "review_counterexample": True,
    }
    batches = execution["batches"]
    assert [item["state_version"] for item in batches] == [
        PUBLIC_BASELINE_STATE_VERSION + index for index in range(1, 6)
    ]
    assert all(item["passed"] and item["replay_verified"] for item in batches)
    assert all(item["formation_history_exact"] for item in batches)
    assert all(item["restricted_history_filtered"] for item in batches)
    assert all(RESTRICTED_STATE_VERSION not in item["history"]["versions"] for item in batches)
    assert batches[3]["history"]["versions"] == [2, 3, 4]
    assert batches[4]["history"]["versions"] == [2, 3, 4, 5]
    assert batches[3]["searches"] == batches[4]["searches"] == 1
    assert set(batches[3]["required_search_ordinals"]) <= set(
        batches[3]["search_evidence_ordinals"]
    )
    assert set(batches[4]["required_search_ordinals"]) <= set(
        batches[4]["search_evidence_ordinals"]
    )
    assert execution["reconciliation"]["passed"] is True
    assert execution["final_memory"]["contract_50_count"] == 0
    assert execution["final_memory"]["contract_52_count"] == 1
    assert execution["final_memory"]["bc9_count"] == 1
    assert execution["final_memory"]["counterexample_count"] == 1
    assert batches[4]["duplicate_signal_29_has_proposition_basis"] is False
    assert RESTRICTED_SUBSTANCE.casefold() not in json.dumps(execution).casefold()


def test_provider_free_h7_receipt_is_deterministic_and_runner_is_immutable(
    postgres_database_url: str,
    tmp_path: Path,
) -> None:
    output = tmp_path / "provider-free.json"

    assert (
        main(
            (
                "--provider-free",
                "--database-url",
                postgres_database_url,
                "--output",
                str(output),
            )
        )
        == 0
    )
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["summary"]["passed"] is True
    assert receipt["assay_version"] == ASSAY_VERSION
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["execution"]["semantic_attempts"] == 8
    assert receipt["execution"]["physical_call_limit"] == 10

    with pytest.raises(SystemExit):
        main(
            (
                "--provider-free",
                "--database-url",
                postgres_database_url,
                "--output",
                str(output),
            )
        )


def test_build_provider_free_receipt_records_passing_h4_dependency(
    postgres_database_url: str,
) -> None:
    receipt = build_provider_free_receipt(postgres_database_url)

    assert receipt["summary"]["passed"] is True
    assert receipt["dependency_receipts"]["h4"]["passed"] is True
    assert receipt["dependency_receipts"]["h4"]["h5_activation_candidate"] is False
    assert receipt["runtime_manifest"]["digest"]


def test_frozen_provider_free_preflight_rejects_changed_runtime_bytes() -> None:
    with pytest.raises(RuntimeError, match="runtime bytes differ"):
        _validated_preflight(_runtime_manifest(include_git=False))
