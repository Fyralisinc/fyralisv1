import hashlib

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunMode, SemanticToolName
from fyralis.semantic_loop.payload import digest, turn_request_digest
from fyralis.semantic_loop.prompts import PROMPT_VERSION, trusted_instructions
from scripts.run_capability_shaped_prompt_assay import (
    ADVERSARIAL_ORDER,
    ASSAY_VERSION,
    CANDIDATE_ASSIMILATION_CORE,
    CANDIDATE_HISTORICAL_STATE_MODULE,
    CANDIDATE_LIFECYCLE_MODULE,
    CANDIDATE_RECONCILIATION_MODULE,
    CANDIDATE_SEARCH_MODULE,
    FROZEN_EXPECTATIONS,
    PAIR_CALL_COUNT,
    PAIR_ORDER,
    PHYSICAL_CALL_LIMIT,
    PROPOSAL_SHA256,
    REQUEST_ORDER,
    _file_sha256,
    _proposal_module_proof,
    _scorer_controls,
    build_provider_free_receipt,
    build_requests,
    candidate_instructions,
)


def test_assay_scope_and_proposal_source_are_frozen() -> None:
    assert ASSAY_VERSION == "capability-shaped-prompt-v1"
    assert PHYSICAL_CALL_LIMIT == 12
    assert PAIR_CALL_COUNT == 4
    assert PAIR_ORDER == (
        "a_existing_1",
        "b_candidate_1",
        "a_existing_2",
        "b_candidate_2",
    )
    assert ADVERSARIAL_ORDER == (
        "active_conditional",
        "considered_conditional",
        "inactive_important_rule",
        "active_cross_object_dependency",
        "completed_one_off_prerequisite",
        "withdrawn_commitment",
        "conflicting_attributed_perspectives",
        "routine_no_change",
    )
    assert (*PAIR_ORDER, *ADVERSARIAL_ORDER) == REQUEST_ORDER
    assert tuple(item["test"] for item in FROZEN_EXPECTATIONS) == REQUEST_ORDER
    assert len(FROZEN_EXPECTATIONS) == PHYSICAL_CALL_LIMIT
    assert digest(FROZEN_EXPECTATIONS) == (
        "0763cb983076c363d46441a6ed0f481a050b8fdae591cfdcda00d3ff555ef57c"
    )
    assert PROPOSAL_SHA256 == ("109ed4c489c0c54732a57a3ccc6fbb2b283aea47fd12e562c0664069eb53b3af")


def test_candidate_modules_match_the_reviewer_proposal_exactly() -> None:
    proof = _proposal_module_proof()

    assert len(proof) == 5
    assert all(item["passed"] for item in proof)
    assert [item["characters"] for item in proof] == [2033, 292, 295, 161, 251]
    assert [item["sha256"] for item in proof] == [
        hashlib.sha256(item.encode()).hexdigest()
        for item in (
            CANDIDATE_ASSIMILATION_CORE,
            CANDIDATE_SEARCH_MODULE,
            CANDIDATE_HISTORICAL_STATE_MODULE,
            CANDIDATE_LIFECYCLE_MODULE,
            CANDIDATE_RECONCILIATION_MODULE,
        )
    ]


def test_candidate_composer_is_capability_and_context_shaped() -> None:
    core = candidate_instructions()
    search = candidate_instructions(search_available=True)
    all_modules = candidate_instructions(
        search_available=True,
        historical_state_present=True,
        lifecycle_available=True,
        reconciliation=True,
    )

    assert core == CANDIDATE_ASSIMILATION_CORE
    assert search == (
        CANDIDATE_ASSIMILATION_CORE.rstrip() + "\n\n" + CANDIDATE_SEARCH_MODULE.rstrip() + "\n"
    )
    assert all_modules.index("SEARCH") < all_modules.index("HISTORICAL STATE")
    assert all_modules.index("HISTORICAL STATE") < all_modules.index("LIFECYCLE")
    assert all_modules.index("LIFECYCLE") < all_modules.index("RECONCILIATION")
    for stale_attractor in (
        "likely next developments",
        "Preserve useful independent dimensions",
        "complete valuable effect",
        "Update useful Object state",
        "Finalization budget",
        "one flat calls list",
        "Use only issued handles",
    ):
        assert stale_attractor not in all_modules


def test_ab_repetitions_preserve_the_frozen_v20_control_after_v21_cutover() -> None:
    requests = build_requests()
    existing = requests["a_existing_1"]
    candidate = requests["b_candidate_1"]

    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
    assert trusted_instructions(RunMode.ASSIMILATE) != candidate.instructions
    assert turn_request_digest(existing) == (
        "4d59edd1cc27f830365c0d3e4220fb83e3631f7195f68e391a8f27188be3a124"
    )
    assert len(existing.instructions) == 9549
    assert len(candidate.instructions) == 2326
    assert requests["a_existing_2"] == existing
    assert requests["b_candidate_2"] == candidate
    assert existing.model_dump(mode="json", exclude={"instructions"}) == candidate.model_dump(
        mode="json", exclude={"instructions"}
    )
    assert existing.context == candidate.context
    assert existing.allowed_tools == candidate.allowed_tools
    assert existing.object_state_target_handles == candidate.object_state_target_handles
    assert existing.mutable_proposition_handles == candidate.mutable_proposition_handles
    assert candidate.instructions == candidate_instructions(search_available=True)


def test_adversarial_cases_use_real_write_schemas_without_embedded_expectations() -> None:
    provider = CodexCliProvider(CodexCliConfig())
    requests = build_requests()

    for case_id in ADVERSARIAL_ORDER:
        request = requests[case_id]
        prompt = provider.render_prompt(request)
        expectation = next(
            item["expected"] for item in FROZEN_EXPECTATIONS if item["test"] == case_id
        )

        assert request.instructions.startswith("Assimilate the visible Evidence into Fyralis.")
        assert SemanticToolName.UPDATE_OBJECT_STATE in request.allowed_tools
        assert SemanticToolName.REMEMBER in request.allowed_tools
        assert SemanticToolName.NO_CHANGE in request.allowed_tools
        assert SemanticToolName.ANSWER not in request.allowed_tools
        assert SemanticToolName.SEARCH_MEMORY not in request.allowed_tools
        assert request.object_state_target_handles
        assert expectation not in prompt
        assert "_ideal_passes" not in prompt
        assert "_bad_fails" not in prompt

    withdrawal = requests["withdrawn_commitment"]
    assert withdrawal.mutable_proposition_handles
    assert SemanticToolName.REPLACE in withdrawal.allowed_tools
    assert SemanticToolName.RETIRE in withdrawal.allowed_tools
    assert "LIFECYCLE" in withdrawal.instructions
    for case_id in set(ADVERSARIAL_ORDER) - {"withdrawn_commitment"}:
        assert not requests[case_id].mutable_proposition_handles
        assert "LIFECYCLE" not in requests[case_id].instructions


def test_scorers_accept_ideal_actions_and_reject_one_defect_per_case() -> None:
    controls = _scorer_controls()

    assert len(controls) == 2 * len(ADVERSARIAL_ORDER)
    assert all(item["passed"] for item in controls)
    assert {item["name"] for item in controls} == {
        *(f"{case_id}_ideal_passes" for case_id in ADVERSARIAL_ORDER),
        *(f"{case_id}_bad_fails" for case_id in ADVERSARIAL_ORDER),
    }


def test_provider_free_preflight_has_no_semantic_or_production_conclusion() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["physical_call_cap_if_live"] == 12
    assert receipt["pair_stop_after_calls"] == 4
    assert receipt["production_changes"] is False
    assert receipt["production_prompt_promoted"] is False
    assert receipt["semantic_conclusion"] is None
    assert receipt["current_negative_control"]["observed"] is True
    assert len(prompts) == 12
    assert [item["name"] for item in prompts] == list(REQUEST_ORDER)
    assert all(item["passed"] for item in receipt["request_preflight"])
    assert all(item["passed"] for item in receipt["scorer_controls"])
    assert receipt["ab_instruction_reduction"] == {
        "existing_characters": 9549,
        "candidate_characters": 2326,
        "candidate_fraction": 2326 / 9549,
    }


def test_proposal_file_digest_is_stable() -> None:
    from scripts.run_capability_shaped_prompt_assay import PROPOSAL

    assert _file_sha256(PROPOSAL) == PROPOSAL_SHA256
