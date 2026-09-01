import hashlib

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.payload import digest, turn_request_digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION, trusted_instructions
from fyralis.semantic_loop.types import RunMode
from scripts.run_conditional_scope_diagnostic import (
    CONTROL_CALL_COUNT,
    CONTROL_ORDER,
    DIAGNOSTIC_VERSION,
    EXPLICIT_ACTIVE_TEXT,
    EXPLICIT_INACTIVE_TEXT,
    FROZEN_EXPECTATIONS,
    GENERIC_EXPANSION_TEXT,
    PHYSICAL_CALL_LIMIT,
    REQUEST_ORDER,
    SCOPED_ACTIVATION_AMENDMENT,
    SOURCE_LIVE_RECEIPT_SHA256,
    VARIANT_GROUPS,
    VARIANT_ORDER,
    _scorer_controls,
    build_provider_free_receipt,
    build_requests,
)


def _evidence_texts(name: str) -> tuple[str, ...]:
    request = build_requests()[name]
    return tuple(item.content for item in request.context.visible_evidence)


def test_diagnostic_scope_call_cap_and_expectations_are_frozen() -> None:
    assert DIAGNOSTIC_VERSION == "conditional-scope-diagnostic-v1"
    assert PHYSICAL_CALL_LIMIT == 12
    assert CONTROL_CALL_COUNT == 2
    assert CONTROL_ORDER == ("original_candidate_1", "original_candidate_2")
    assert VARIANT_GROUPS == (
        "no_generic_expansion",
        "explicit_emea_inactive",
        "explicit_emea_active",
        "scoped_guard_ambiguous",
        "scoped_guard_active",
    )
    assert (*CONTROL_ORDER, *VARIANT_ORDER) == REQUEST_ORDER
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == REQUEST_ORDER
    assert len(FROZEN_EXPECTATIONS) == PHYSICAL_CALL_LIMIT
    assert digest(FROZEN_EXPECTATIONS) == (
        "85e775d1a88ccb4b9ea6c56d2e568a7e1e2c2ec9982b63265e8d031529383f2d"
    )
    assert SOURCE_LIVE_RECEIPT_SHA256 == (
        "08581ebd45e4e8c0b2c5a22baf019fd7726d61a3f68cafcac8b21dae8ff26e31"
    )


def test_source_controls_repeat_the_exact_failed_candidate_request() -> None:
    requests = build_requests()
    first = requests["original_candidate_1"]
    second = requests["original_candidate_2"]

    assert first == second
    assert turn_request_digest(first) == (
        "19f5ac8542040b6081d0d95701e2f704c30a74194cb8a3bd4d191a5005c9909b"
    )
    assert len(first.instructions) == 2326
    assert hashlib.sha256(first.instructions.encode()).hexdigest() == (
        "ba8a28d89c4e945587c582451eba1c1a458fe2f99ee60add90ac369072af735d"
    )
    assert GENERIC_EXPANSION_TEXT in _evidence_texts("original_candidate_1")


def test_context_variants_change_only_the_expansion_scope_signal() -> None:
    requests = build_requests()
    base = requests["original_candidate_1"]

    assert GENERIC_EXPANSION_TEXT not in _evidence_texts("no_generic_expansion_1")
    assert len(requests["no_generic_expansion_1"].context.visible_evidence) == (
        len(base.context.visible_evidence) - 1
    )
    assert EXPLICIT_INACTIVE_TEXT in _evidence_texts("explicit_emea_inactive_1")
    assert EXPLICIT_ACTIVE_TEXT in _evidence_texts("explicit_emea_active_1")
    assert len(requests["explicit_emea_inactive_1"].context.visible_evidence) == len(
        base.context.visible_evidence
    )
    assert len(requests["explicit_emea_active_1"].context.visible_evidence) == len(
        base.context.visible_evidence
    )
    for group in VARIANT_GROUPS:
        assert requests[f"{group}_1"] == requests[f"{group}_2"]


def test_scoped_guard_is_evaluation_only_and_keeps_the_positive_control() -> None:
    requests = build_requests()
    base = requests["original_candidate_1"]
    guarded = requests["scoped_guard_ambiguous_1"]
    guarded_active = requests["scoped_guard_active_1"]

    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
    assert trusted_instructions(RunMode.ASSIMILATE) != guarded.instructions
    assert SCOPED_ACTIVATION_AMENDMENT in guarded.instructions
    assert SCOPED_ACTIVATION_AMENDMENT in guarded_active.instructions
    assert len(guarded.instructions) == 2634
    assert guarded.context == base.context
    assert EXPLICIT_ACTIVE_TEXT in tuple(
        item.content for item in guarded_active.context.visible_evidence
    )


def test_model_prompts_do_not_embed_case_expectations() -> None:
    provider = CodexCliProvider(CodexCliConfig())
    requests = build_requests()

    for name, request in requests.items():
        prompt = provider.render_prompt(request)
        expectation = next(item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == name)
        assert expectation not in prompt
        assert "_ideal_passes" not in prompt
        assert "_bad_fails" not in prompt


def test_scope_scorers_accept_ideal_and_reject_defective_outputs() -> None:
    controls = _scorer_controls()

    assert len(controls) == 2 * len(VARIANT_GROUPS)
    assert all(item["passed"] for item in controls)
    assert {item["name"] for item in controls} == {
        *(f"{group}_ideal_passes" for group in VARIANT_GROUPS),
        *(f"{group}_bad_fails" for group in VARIANT_GROUPS),
    }


def test_provider_free_preflight_freezes_prompts_without_semantic_conclusion() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["physical_call_cap_if_live"] == 12
    assert receipt["control_stop_after_calls"] == 2
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["fifty_signal_trajectory_executed"] is False
    assert receipt["semantic_conclusion"] is None
    assert receipt["source_control"]["reproduced_twice_in_source"] is True
    assert len(prompts) == 12
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])


def test_production_prompt_and_source_receipt_are_not_modified() -> None:
    receipt, _ = build_provider_free_receipt()

    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
    assert receipt["source_live_receipt_sha256"] == SOURCE_LIVE_RECEIPT_SHA256
