from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests
from scripts.run_typed_state_projection_diagnostic import (
    ASSAY_VERSION,
    CASE_ORDER,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    REPETITIONS_PER_CASE,
    REQUEST_ORDER,
    SOURCE_LIFECYCLE_RECEIPT_SHA256,
    TYPED_CURRENT_STATE_PROJECTION,
    _scorer_controls,
    build_case_requests,
    build_provider_free_receipt,
    build_requests,
    classify,
    typed_projection,
)


def test_six_case_two_repetition_policy_is_frozen() -> None:
    assert ASSAY_VERSION == "typed-state-projection-v1"
    assert CASE_ORDER == (
        "commitment_withdrawn",
        "commitment_date_unset",
        "commitment_replaced",
        "dependency_satisfied",
        "ownership_reassigned",
        "constraint_removed",
    )
    assert REPETITIONS_PER_CASE == 2
    assert PHYSICAL_CALL_LIMIT == 12
    assert len(REQUEST_ORDER) == 12
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == CASE_ORDER
    assert digest(FROZEN_EXPECTATIONS) == (
        "ad579e5a14d5358ec6fd5b022cf5f0008f1354dd4b6d48ba46b2ec3cedd2e91d"
    )
    assert len(TYPED_CURRENT_STATE_PROJECTION) == 765
    assert digest(TYPED_CURRENT_STATE_PROJECTION) == (
        "8a0225bb23f4ccb5c8faeec112fb98225415e64e93ede1026a539d6e4e6cf3cf"
    )
    assert SOURCE_LIFECYCLE_RECEIPT_SHA256 == (
        "4ba32ab40cffa611cf17d83573467f307f797c600c1d47c9b25fe9a5f49c578c"
    )


def test_typed_projection_changes_only_instructions_and_sits_in_state_core() -> None:
    source = build_scope_requests()["withdrawn_commitment"]
    typed = typed_projection(source)

    assert typed.model_dump(mode="json", exclude={"instructions"}) == source.model_dump(
        mode="json", exclude={"instructions"}
    )
    assert typed.instructions.count(TYPED_CURRENT_STATE_PROJECTION.rstrip()) == 1
    assert typed.instructions.index(
        TYPED_CURRENT_STATE_PROJECTION.rstrip()
    ) < typed.instructions.index("PROPOSITIONS")
    assert "LIFECYCLE" in typed.instructions


def test_typed_projection_is_always_on_without_lifecycle_targets() -> None:
    source = build_scope_requests()["active_conditional"]
    assert not source.mutable_proposition_handles
    assert "LIFECYCLE" not in source.instructions

    typed = typed_projection(source)

    assert TYPED_CURRENT_STATE_PROJECTION.rstrip() in typed.instructions
    assert "LIFECYCLE" not in typed.instructions


def test_each_repetition_is_exact_and_cases_retain_scope_guard() -> None:
    requests = build_requests()
    cases = build_case_requests()

    assert tuple(requests) == REQUEST_ORDER
    for case in CASE_ORDER:
        assert requests[f"{case}_1"] == requests[f"{case}_2"] == cases[case]
        assert "CONDITIONAL SCOPE" in cases[case].instructions
        assert TYPED_CURRENT_STATE_PROJECTION.rstrip() in cases[case].instructions


def test_prompts_do_not_embed_expectations_or_scorer_names() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    for name, request in build_requests().items():
        case = name.rsplit("_", 1)[0]
        prompt = provider.render_prompt(request)
        expectation = next(item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == case)
        assert expectation not in prompt
        assert "same_dependency_frame_preserved" not in prompt
        assert "TYPED_STATE_PROJECTION_PASS" not in prompt


def test_twelve_independent_scorer_controls_pass() -> None:
    controls = _scorer_controls()

    assert len(controls) == 12
    assert all(item["passed"] for item in controls)


def test_classification_requires_all_twelve_calls_and_six_cases() -> None:
    all_pass = {case: True for case in CASE_ORDER}
    one_failure = {**all_pass, "commitment_date_unset": False}

    assert (
        classify(physical_calls=12, call_failures=(), case_results=all_pass)
        == "TYPED_STATE_PROJECTION_PASS"
    )
    assert (
        classify(physical_calls=12, call_failures=(), case_results=one_failure)
        == "TYPED_STATE_PROJECTION_FAILED"
    )
    assert (
        classify(
            physical_calls=12,
            call_failures=("commitment_withdrawn_1",),
            case_results=all_pass,
        )
        == "FULL_RUN_CALL_FAILURE"
    )
    assert (
        classify(physical_calls=11, call_failures=(), case_results=all_pass)
        == "FULL_RUN_INCOMPLETE"
    )


def test_provider_free_preflight_freezes_matrix_without_live_claim() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["case_count"] == 6
    assert receipt["repetitions_per_case_if_live"] == 2
    assert receipt["physical_call_count_if_live"] == 12
    assert receipt["physical_call_cap_if_live"] == 12
    assert receipt["retries"] == 0
    assert receipt["requires_fresh_post_preflight_live_authorization"] is True
    assert receipt["source_control"]["withdrawal_request_recovered"] is True
    assert receipt["source_control"]["replacement_request_recovered"] is True
    assert receipt["source_control"]["withdrawal_failed_only_clean_state"] is True
    assert receipt["source_control"]["replacement_failed_only_clean_state"] is True
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["semantic_conclusion"] is None
    assert len(prompts) == 12
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])
    assert digest(FROZEN_EXPECTATIONS) == receipt["frozen_expectations_digest"]
    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
