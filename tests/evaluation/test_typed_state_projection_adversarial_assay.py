from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_capability_shaped_prompt_assay import (
    ADVERSARIAL_ORDER,
    _scorer_controls,
)
from scripts.run_conditional_scope_diagnostic import SCOPED_ACTIVATION_AMENDMENT
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests
from scripts.run_typed_state_projection_adversarial_assay import (
    ASSAY_VERSION,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    REQUEST_ORDER,
    SOURCE_ADVERSARIAL_RECEIPT_SHA256,
    SOURCE_TYPED_V2_RECEIPT_SHA256,
    build_provider_free_receipt,
    build_requests,
    classify,
)
from scripts.run_typed_state_projection_v2_diagnostic import (
    LIFECYCLE_ACTION_DECISION,
    TYPED_CURRENT_STATE_PROJECTION,
    typed_projection,
)


def test_assay_scope_and_eight_call_policy_are_frozen() -> None:
    assert ASSAY_VERSION == "typed-state-projection-adversarial-v1"
    assert PHYSICAL_CALL_LIMIT == 8
    assert REQUEST_ORDER == ADVERSARIAL_ORDER
    assert len(REQUEST_ORDER) == 8
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == REQUEST_ORDER
    assert digest(FROZEN_EXPECTATIONS) == (
        "a763c61a77ab0b712484d7eae9047798cf6ac759e528b8f00d6a993310a475ac"
    )
    assert SOURCE_ADVERSARIAL_RECEIPT_SHA256 == (
        "e01bdc2619a544573157d671565640ae2193bde3a245ed34b17d11614bec5cd5"
    )
    assert SOURCE_TYPED_V2_RECEIPT_SHA256 == (
        "f7549dcfca06c3c983ff837d2a41fac90410e6de8055024079bb6c46765647d6"
    )


def test_guarded_requests_change_only_instructions() -> None:
    source = build_scope_requests()
    projected = build_requests()

    for name in REQUEST_ORDER:
        assert projected[name] == typed_projection(source[name])
        assert projected[name].model_dump(mode="json", exclude={"instructions"}) == source[
            name
        ].model_dump(mode="json", exclude={"instructions"})
        assert projected[name].instructions.count(SCOPED_ACTIVATION_AMENDMENT.rstrip()) == 1
        assert projected[name].instructions.count(TYPED_CURRENT_STATE_PROJECTION.rstrip()) == 1
        assert projected[name].instructions.count(LIFECYCLE_ACTION_DECISION.rstrip()) == (
            1 if projected[name].mutable_proposition_handles else 0
        )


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
        == "TYPED_STATE_ADVERSARIAL_PASS"
    )
    assert (
        classify(physical_calls=8, call_failures=(), case_results=one_failure)
        == "TYPED_STATE_ADVERSARIAL_FAILED"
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
    assert receipt["requires_fresh_post_preflight_live_authorization"] is True
    assert receipt["source_adversarial_control"]["all_source_requests_recovered"] is True
    assert receipt["source_adversarial_control"]["seven_pass_with_withdrawal_only_failure"] is True
    assert (
        receipt["source_adversarial_control"]["withdrawal_failed_only_clean_current_state"] is True
    )
    assert receipt["source_typed_v2_control"]["ten_of_twelve_mechanical_shape_recovered"] is True
    assert receipt["source_typed_v2_control"]["date_unset_false_negative_shape_recovered"] is True
    assert receipt["source_typed_v2_control"]["all_six_raw_semantic_frames_supported"] is True
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["semantic_conclusion"] is None
    assert len(prompts) == 8
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
