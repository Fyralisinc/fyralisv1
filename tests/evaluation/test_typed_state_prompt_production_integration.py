import json

from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_typed_state_prompt_production_integration import (
    DEFAULT_OUTPUT,
    INTEGRATION_VERSION,
    SOURCE_LIVE_PROMPTS_SHA256,
    SOURCE_LIVE_RECEIPT_SHA256,
    build_receipt,
)


def test_v21_cutover_receipt_is_historical_after_v24_activation() -> None:
    receipt = build_receipt()

    assert receipt["passed"] is False
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
    assert receipt["integration_version"] == INTEGRATION_VERSION
    assert receipt["active_prompt_version"] == PROMPT_VERSION
    assert receipt["runtime_cutover_implemented"] is True
    assert receipt["production_prompt_promoted"] is True
    assert receipt["source_live_classification"] == "TYPED_STATE_ADVERSARIAL_PASS"
    assert receipt["source_live_provider_calls"] == 8
    assert receipt["exact_live_case_count"] == 8
    matches = receipt["exact_live_matches"]
    assert len(matches) == 8
    assert all(not row["instruction_match"] for row in matches)
    assert all(not row["request_digest_match"] for row in matches)
    assert all(not row["rendered_prompt_match"] for row in matches)
    assert all(not row["rendered_prompt_digest_match"] for row in matches)
    assert all(not row["passed"] for row in matches)


def test_v21_modules_are_capability_and_context_shaped() -> None:
    receipt = build_receipt()

    assert all(receipt["module_proof"].values())
    assert receipt["source_live_receipt_sha256"] == SOURCE_LIVE_RECEIPT_SHA256
    assert receipt["source_live_prompt_log_sha256"] == SOURCE_LIVE_PROMPTS_SHA256


def test_v21_receipt_keeps_nonclaims_explicit() -> None:
    receipt = build_receipt()

    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["deployed"] is False
    assert receipt["production_operation_proven"] is False
    assert receipt["live_semantic_quality_reexecuted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["h2_or_h3_resumed"] is False
    assert receipt["retired_or_deleted"] == []


def test_checked_in_v21_receipt_is_preserved_when_current_version_advances() -> None:
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    current = build_receipt()

    assert frozen["passed"] is True
    assert frozen["active_prompt_version"] == "semantic-state-history-context-v21"
    assert current["passed"] is False
    assert current["active_prompt_version"] == "semantic-state-backed-answering-v40"
    excluded = {"active_prompt_version", "exact_live_matches", "passed", "runtime_files"}
    assert {key: value for key, value in frozen.items() if key not in excluded} == {
        key: value for key, value in current.items() if key not in excluded
    }
    assert [item["name"] for item in frozen["exact_live_matches"]] == [
        item["name"] for item in current["exact_live_matches"]
    ]
