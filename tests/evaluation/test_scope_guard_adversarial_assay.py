from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_capability_shaped_prompt_assay import (
    ADVERSARIAL_ORDER,
    _scorer_controls,
)
from scripts.run_capability_shaped_prompt_assay import (
    build_requests as build_capability_requests,
)
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT
from scripts.run_scope_guard_adversarial_assay import (
    ASSAY_VERSION,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    REQUEST_ORDER,
    SOURCE_SCOPE_RECEIPT_SHA256,
    build_provider_free_receipt,
    build_requests,
    classify,
)


def test_assay_scope_and_eight_call_policy_are_frozen() -> None:
    assert ASSAY_VERSION == "scope-guard-adversarial-v1"
    assert PHYSICAL_CALL_LIMIT == 8
    assert REQUEST_ORDER == ADVERSARIAL_ORDER
    assert len(REQUEST_ORDER) == 8
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == REQUEST_ORDER
    assert digest(FROZEN_EXPECTATIONS) == (
        "a763c61a77ab0b712484d7eae9047798cf6ac759e528b8f00d6a993310a475ac"
    )
    assert SOURCE_SCOPE_RECEIPT_SHA256 == (
        "2148b429563e05910d42b8e5f7e1d77cd7b9d5c2dde0634a9979416e2bc064a5"
    )


def test_guarded_requests_change_only_instructions() -> None:
    source = build_capability_requests()
    guarded = build_requests()

    for name in REQUEST_ORDER:
        assert guarded[name].model_dump(mode="json", exclude={"instructions"}) == source[
            name
        ].model_dump(mode="json", exclude={"instructions"})
        assert guarded[name].instructions == (
            source[name].instructions.rstrip()
            + "\n\n"
            + SCOPED_ACTIVATION_AMENDMENT.rstrip()
            + "\n"
        )
        assert SCOPED_ACTIVATION_AMENDMENT in guarded[name].instructions


def test_guarded_prompts_do_not_embed_case_expectations() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    for name, request in build_requests().items():
        prompt = provider.render_prompt(request)
        expectation = next(item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == name)
        assert expectation not in prompt
        assert "_ideal_passes" not in prompt
        assert "_bad_fails" not in prompt


def test_existing_scorer_controls_remain_valid_for_all_eight_cases() -> None:
    controls = _scorer_controls()

    assert len(controls) == 16
    assert all(item["passed"] for item in controls)


def test_classifications_require_all_eight_physical_calls_and_cases() -> None:
    all_pass = {name: True for name in REQUEST_ORDER}
    one_failure = {**all_pass, "routine_no_change": False}

    assert (
        classify(physical_calls=8, call_failures=(), case_results=all_pass)
        == "SCOPE_GUARD_ADVERSARIAL_PASS"
    )
    assert (
        classify(physical_calls=8, call_failures=(), case_results=one_failure)
        == "SCOPE_GUARD_ADVERSARIAL_FAILED"
    )
    assert (
        classify(
            physical_calls=8,
            call_failures=("routine_no_change",),
            case_results=all_pass,
        )
        == "FULL_RUN_CALL_FAILURE"
    )
    assert (
        classify(physical_calls=7, call_failures=(), case_results=all_pass) == "FULL_RUN_INCOMPLETE"
    )


def test_provider_free_preflight_freezes_full_run_without_semantic_claim() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["physical_call_count_if_live"] == 8
    assert receipt["physical_call_cap_if_live"] == 8
    assert receipt["complete_all_requests"] is True
    assert receipt["continue_after_call_or_semantic_failure"] is True
    assert receipt["retries"] == 0
    assert receipt["source_scope_control"]["guarded_boundary_passed_four_of_four"] is True
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["semantic_conclusion"] is None
    assert len(prompts) == 8
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
