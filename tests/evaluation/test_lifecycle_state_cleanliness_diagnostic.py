from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    ReplaceCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.payload import digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_capability_shaped_prompt_assay import _state_add
from scripts.run_lifecycle_state_cleanliness_diagnostic import (
    ASSAY_VERSION,
    CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    REQUEST_ORDER,
    SOURCE_ADVERSARIAL_RECEIPT_SHA256,
    _scorer_controls,
    build_provider_free_receipt,
    build_requests,
    classify,
    score_active_replacement,
)
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests


def test_diagnostic_scope_and_four_call_policy_are_frozen() -> None:
    assert ASSAY_VERSION == "lifecycle-state-cleanliness-v1"
    assert PHYSICAL_CALL_LIMIT == 4
    assert REQUEST_ORDER == (
        "withdrawal_control",
        "withdrawal_amended",
        "active_replacement_control",
        "active_replacement_amended",
    )
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == REQUEST_ORDER
    assert digest(FROZEN_EXPECTATIONS) == (
        "5cdada954d13c3bf09608c9217409db47c9276c08df7b1416046242bdf221304"
    )
    assert digest(CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT) == (
        "028d8f5b5dc3d2a3037d852c4574f20dbe7ae2792195cad267275a9c35421960"
    )
    assert SOURCE_ADVERSARIAL_RECEIPT_SHA256 == (
        "e01bdc2619a544573157d671565640ae2193bde3a245ed34b17d11614bec5cd5"
    )


def test_withdrawal_control_is_exact_and_amendment_changes_only_instructions() -> None:
    source = build_scope_requests()["withdrawn_commitment"]
    requests = build_requests()
    control = requests["withdrawal_control"]
    amended = requests["withdrawal_amended"]

    assert control == source
    assert amended.model_dump(mode="json", exclude={"instructions"}) == control.model_dump(
        mode="json", exclude={"instructions"}
    )
    assert amended.instructions == (
        control.instructions.rstrip()
        + "\n\n"
        + CURRENT_STATE_AFTER_LIFECYCLE_AMENDMENT.rstrip()
        + "\n"
    )


def test_active_replacement_pair_changes_only_instructions_and_retains_lifecycle_tools() -> None:
    requests = build_requests()
    control = requests["active_replacement_control"]
    amended = requests["active_replacement_amended"]

    assert amended.model_dump(mode="json", exclude={"instructions"}) == control.model_dump(
        mode="json", exclude={"instructions"}
    )
    assert [item.value for item in control.allowed_tools] == [
        "remember",
        "replace",
        "retire",
        "update_object_state",
        "no_change",
        "abstain",
    ]
    assert len(control.mutable_proposition_handles) == 1
    assert "Monday delivery commitment" in control.context.visible_evidence[-1].content


def test_prompts_do_not_embed_frozen_expectations() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    for name, request in build_requests().items():
        prompt = provider.render_prompt(request)
        expectation = next(item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == name)
        assert expectation not in prompt
        assert "clean_current_state" not in prompt
        assert "LIFECYCLE_CLEANLINESS_AMENDMENT_SUPPORTED" not in prompt


def test_active_replacement_scorer_rejects_superseded_value_in_current_state() -> None:
    request = build_requests()["active_replacement_amended"]
    target = request.mutable_proposition_handles[0]
    atlas = request.object_state_target_handles[0]
    citation = request.model_evidence_handles[-1].token
    replace = ReplaceCall(
        target=target,
        statement=f"Atlas has a Monday delivery commitment. ⟦{citation}⟧",
    )
    ideal = SemanticTurnResponse(
        calls=(
            replace,
            _state_add(
                request,
                atlas,
                "Atlas has a current Monday delivery commitment.",
            ),
        )
    )
    dirty = ideal.model_copy(
        update={
            "calls": (
                replace,
                _state_add(
                    request,
                    atlas,
                    "Atlas's Friday commitment was replaced by Monday.",
                ),
            )
        }
    )

    assert score_active_replacement(request, ideal)["passed"] is True
    assert score_active_replacement(request, dirty)["passed"] is False


def test_all_four_scorer_controls_pass() -> None:
    controls = _scorer_controls()

    assert len(controls) == 4
    assert all(item["passed"] for item in controls)


def test_classification_requires_both_amended_cases_and_exact_controls() -> None:
    all_pass = {name: True for name in REQUEST_ORDER}
    withdrawal_control_failed = {**all_pass, "withdrawal_control": False}
    amended_failed = {**withdrawal_control_failed, "withdrawal_amended": False}

    assert (
        classify(
            physical_calls=4,
            call_failures=(),
            case_results=withdrawal_control_failed,
            withdrawal_control_reproduced=True,
        )
        == "LIFECYCLE_CLEANLINESS_AMENDMENT_SUPPORTED"
    )
    assert (
        classify(
            physical_calls=4,
            call_failures=(),
            case_results=all_pass,
            withdrawal_control_reproduced=False,
        )
        == "AMENDED_BOUNDARY_PASSES_WITH_CONTROL_DRIFT"
    )
    assert (
        classify(
            physical_calls=4,
            call_failures=(),
            case_results=amended_failed,
            withdrawal_control_reproduced=True,
        )
        == "AMENDED_BOUNDARY_FAILED"
    )
    assert (
        classify(
            physical_calls=4,
            call_failures=("withdrawal_control",),
            case_results=all_pass,
            withdrawal_control_reproduced=False,
        )
        == "FULL_RUN_CALL_FAILURE"
    )
    assert (
        classify(
            physical_calls=3,
            call_failures=(),
            case_results=all_pass,
            withdrawal_control_reproduced=False,
        )
        == "FULL_RUN_INCOMPLETE"
    )


def test_provider_free_preflight_recovers_failure_and_freezes_without_live_claim() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["physical_call_count_if_live"] == 4
    assert receipt["physical_call_cap_if_live"] == 4
    assert receipt["retries"] == 0
    assert receipt["requires_fresh_post_preflight_live_authorization"] is True
    assert receipt["source_control"]["exact_request_recovered"] is True
    assert receipt["source_control"]["exact_score_recovered"] is True
    assert receipt["source_control"]["failed_only_clean_current_state"] is True
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["semantic_conclusion"] is None
    assert len(prompts) == 4
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])
    assert digest(FROZEN_EXPECTATIONS) == receipt["frozen_expectations_digest"]
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
