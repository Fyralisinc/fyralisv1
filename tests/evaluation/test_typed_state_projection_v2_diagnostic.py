from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION
from scripts.run_scope_guard_adversarial_assay import build_requests as build_scope_requests
from scripts.run_typed_state_projection_v2_diagnostic import (
    ASSAY_VERSION,
    CASE_ORDER,
    FROZEN_EXPECTATIONS,
    LIFECYCLE_ACTION_DECISION,
    PHYSICAL_CALL_LIMIT,
    REPETITIONS_PER_CASE,
    REQUEST_ORDER,
    SCORER_VERSION,
    SOURCE_TYPED_V1_RECEIPT_SHA256,
    TYPED_CURRENT_STATE_PROJECTION,
    _scorer_controls,
    build_case_requests,
    build_provider_free_receipt,
    build_requests,
    classify,
    typed_projection,
)


def test_six_case_two_repetition_policy_is_frozen() -> None:
    assert ASSAY_VERSION == "typed-state-projection-v2"
    assert SCORER_VERSION == "typed-state-projection-score-v2"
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
    assert "Minimal transition history may remain" not in TYPED_CURRENT_STATE_PROJECTION
    assert "RETIRE when the operative relation no longer exists or applies" in (
        LIFECYCLE_ACTION_DECISION
    )
    assert "REPLACE when the operative relation remains in force" in LIFECYCLE_ACTION_DECISION
    assert "Do not narrow absence to the old value" in TYPED_CURRENT_STATE_PROJECTION
    assert len(TYPED_CURRENT_STATE_PROJECTION) == 853
    assert digest(TYPED_CURRENT_STATE_PROJECTION) == (
        "96d0368f1b4b4d53391c87c5e3b782233c7ed619ab78e1794392f2b155e94d93"
    )
    assert len(LIFECYCLE_ACTION_DECISION) == 452
    assert digest(LIFECYCLE_ACTION_DECISION) == (
        "938b9a1bf882d4ff5576ef7f75efb7a5110fd6c1c94d33ce47153d88fad1cf0b"
    )
    assert SOURCE_TYPED_V1_RECEIPT_SHA256 == (
        "98446e2fe9b1bed798b4240b4b7c6182422f0d8bc42a43e8cedf2137a32092eb"
    )


def test_typed_projection_changes_only_instructions_and_sits_in_state_core() -> None:
    source = build_scope_requests()["withdrawn_commitment"]
    typed = typed_projection(source)

    assert typed.model_dump(mode="json", exclude={"instructions"}) == source.model_dump(
        mode="json", exclude={"instructions"}
    )
    assert typed.instructions.count(TYPED_CURRENT_STATE_PROJECTION.rstrip()) == 1
    assert typed.instructions.count(LIFECYCLE_ACTION_DECISION.rstrip()) == 1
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
    assert LIFECYCLE_ACTION_DECISION.rstrip() not in typed.instructions
    assert "LIFECYCLE" not in typed.instructions


def test_each_repetition_is_exact_and_cases_retain_scope_guard() -> None:
    requests = build_requests()
    cases = build_case_requests()

    assert tuple(requests) == REQUEST_ORDER
    for case in CASE_ORDER:
        assert requests[f"{case}_1"] == requests[f"{case}_2"] == cases[case]
        assert "CONDITIONAL SCOPE" in cases[case].instructions
        assert TYPED_CURRENT_STATE_PROJECTION.rstrip() in cases[case].instructions
        assert LIFECYCLE_ACTION_DECISION.rstrip() in cases[case].instructions


def test_prompts_do_not_embed_expectations_or_scorer_names() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    for name, request in build_requests().items():
        case = name.rsplit("_", 1)[0]
        prompt = provider.render_prompt(request)
        expectation = next(item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == case)
        assert expectation not in prompt
        assert "same_dependency_frame_preserved" not in prompt
        assert "TYPED_STATE_PROJECTION_PASS" not in prompt


def test_independent_frame_and_paraphrase_scorer_controls_pass() -> None:
    controls = _scorer_controls()
    names = {str(item["name"]) for item in controls}

    assert len(controls) == 21
    assert all(item["passed"] for item in controls)
    assert sum(name.startswith("commitment_date_unset_positive_paraphrase_") for name in names) == 5
    assert sum(name.startswith("commitment_date_unset_negative_contrast_") for name in names) == 4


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
    assert receipt["source_control"]["all_source_requests_recovered"] is True
    assert receipt["source_control"]["v1_failure_shape_recovered"] is True
    assert receipt["source_control"]["date_unset_raw_semantics_recovered"] is True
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
