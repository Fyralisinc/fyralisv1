from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_conditional_scope_diagnostic import REQUEST_ORDER, VARIANT_GROUPS
from scripts.run_conditional_scope_full_diagnostic import (
    FULL_DIAGNOSTIC_VERSION,
    PHYSICAL_CALL_LIMIT,
    SOURCE_PROMPT_LOG_SHA256,
    SOURCE_PROVIDER_FREE_RECEIPT_SHA256,
    build_provider_free_receipt,
    classify_full_run,
)


def test_full_diagnostic_execution_policy_is_exactly_twelve_without_a_stop() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert FULL_DIAGNOSTIC_VERSION == "conditional-scope-diagnostic-v2"
    assert PHYSICAL_CALL_LIMIT == 12
    assert len(REQUEST_ORDER) == 12
    assert len(prompts) == 12
    assert receipt["physical_call_count_if_live"] == 12
    assert receipt["physical_call_cap_if_live"] == 12
    assert receipt["complete_all_requests"] is True
    assert receipt["continue_after_call_or_semantic_failure"] is True
    assert receipt["control_hard_stop"] is False
    assert receipt["retries"] == 0


def test_full_diagnostic_preserves_source_receipts_but_detects_current_prompt_drift() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["source_provider_free_receipt_sha256"] == (SOURCE_PROVIDER_FREE_RECEIPT_SHA256)
    assert receipt["source_prompt_log_sha256"] == SOURCE_PROMPT_LOG_SHA256
    assert receipt["source_provider_free_passed"] is True
    assert receipt["prompt_log_byte_identity"] is False
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)


def test_full_run_classifications_separate_control_drift_from_variant_results() -> None:
    all_pass = {group: True for group in VARIANT_GROUPS}
    one_failure = {**all_pass, "scoped_guard_ambiguous": False}

    assert (
        classify_full_run(
            physical_calls=12,
            call_failures=(),
            control_reproduced=True,
            group_results=all_pass,
        )
        == "SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED"
    )
    assert (
        classify_full_run(
            physical_calls=12,
            call_failures=(),
            control_reproduced=False,
            group_results=all_pass,
        )
        == "VARIANT_PATTERN_SUPPORTED_WITH_CONTROL_DRIFT"
    )
    assert (
        classify_full_run(
            physical_calls=12,
            call_failures=(),
            control_reproduced=True,
            group_results=one_failure,
        )
        == "SCOPE_BOUNDARY_NOT_LOCALIZED"
    )
    assert (
        classify_full_run(
            physical_calls=12,
            call_failures=(),
            control_reproduced=False,
            group_results=one_failure,
        )
        == "CONTROL_DRIFT_AND_MIXED_VARIANTS"
    )


def test_full_run_classification_reports_call_failure_and_incomplete_count_first() -> None:
    all_pass = {group: True for group in VARIANT_GROUPS}

    assert (
        classify_full_run(
            physical_calls=11,
            call_failures=("scoped_guard_active_2",),
            control_reproduced=True,
            group_results=all_pass,
        )
        == "FULL_RUN_INCOMPLETE"
    )
    assert (
        classify_full_run(
            physical_calls=12,
            call_failures=("scoped_guard_active_2",),
            control_reproduced=True,
            group_results=all_pass,
        )
        == "FULL_RUN_CALL_FAILURE"
    )


def test_full_provider_free_receipt_makes_no_semantic_or_production_claim() -> None:
    receipt, _ = build_provider_free_receipt()

    assert receipt["passed"] is False
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["semantic_conclusion"] is None
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
