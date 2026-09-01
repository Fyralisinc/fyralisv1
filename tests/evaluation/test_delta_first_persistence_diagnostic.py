from fyralis.semantic_loop import RunCapability, SemanticToolName
from scripts.run_delta_first_persistence_diagnostic import (
    DELTA_FIRST_POLICY,
    DIAGNOSTIC_VERSION,
    FROZEN_EXPECTATIONS,
    PHYSICAL_CALL_LIMIT,
    PROPOSITION_DELTA_INSTRUCTIONS,
    REQUEST_ORDER,
    STATE_DELTA_INSTRUCTIONS,
    PropositionDeltaDiagnostic,
    StateDeltaDiagnostic,
    build_provider_free_receipt,
    build_requests,
    score_integrated_delta,
    score_proposition_delta,
    score_state_delta,
)


def test_delta_first_diagnostic_scope_and_expectations_are_frozen() -> None:
    assert DIAGNOSTIC_VERSION == "delta-first-persistence-v1"
    assert PHYSICAL_CALL_LIMIT == 3
    assert REQUEST_ORDER == (
        "state_delta_isolated",
        "integrated_delta_first_batch1",
        "proposition_delta_isolated",
    )
    assert [item["test"] for item in FROZEN_EXPECTATIONS] == list(REQUEST_ORDER)


def test_delta_first_requests_isolate_analysis_from_real_tool_integration() -> None:
    requests = build_requests()
    state = requests["state_delta_isolated"]
    integrated = requests["integrated_delta_first_batch1"]
    proposition = requests["proposition_delta_isolated"]

    for isolated in (state, proposition):
        assert isolated.capabilities == frozenset({RunCapability.ANSWER})
        assert isolated.allowed_tools == (SemanticToolName.ANSWER,)
        assert isolated.object_state_target_handles == ()
        assert isolated.mutable_proposition_handles == ()
    assert integrated.instructions.startswith(DELTA_FIRST_POLICY)
    assert SemanticToolName.UPDATE_OBJECT_STATE in integrated.allowed_tools
    assert SemanticToolName.REMEMBER in integrated.allowed_tools
    assert integrated.object_state_target_handles


def test_isolated_prompts_do_not_embed_expected_boolean_answers() -> None:
    assert '"orion_current_world_changed": true' not in STATE_DELTA_INSTRUCTIONS
    assert '"lumen_current_world_changed": false' not in STATE_DELTA_INSTRUCTIONS
    assert (
        '"completed_production_is_new_reusable_structure": false'
        not in PROPOSITION_DELTA_INSTRUCTIONS
    )
    assert (
        '"withdrawn_friday_commitment_requires_lifecycle_review": true'
        not in PROPOSITION_DELTA_INSTRUCTIONS
    )


def test_delta_first_scorers_reject_overmaterialization() -> None:
    state = StateDeltaDiagnostic(
        orion_current_world_changed=True,
        selene_current_world_changed=False,
        lumen_current_world_changed=False,
        dormant_cp9_is_current_delta=False,
        latent_lt7_is_current_delta=False,
        inactive_vl4_is_current_delta=False,
        reason="Only Orion changed.",
    )
    assert score_state_delta(state)["passed"]
    assert not score_state_delta(state.model_copy(update={"lumen_current_world_changed": True}))[
        "passed"
    ]

    integrated = {
        "state_actions": [{"object": "Orion", "summary": "Current delta."}],
        "proposition_actions": [],
        "disputed_dispositions": {
            "lumen_state_written": False,
            "selene_state_written": False,
            "cp9_or_aster_in_orion_state": False,
            "lt7_meaning_in_orion_state": False,
        },
    }
    assert score_integrated_delta(integrated)["passed"]
    integrated["disputed_dispositions"]["cp9_or_aster_in_orion_state"] = True
    assert not score_integrated_delta(integrated)["passed"]

    proposition = PropositionDeltaDiagnostic(
        completed_production_is_new_reusable_structure=False,
        scheduled_borealis_is_new_reusable_structure=False,
        routine_churn_is_new_reusable_structure=False,
        withdrawn_friday_commitment_requires_lifecycle_review=True,
        new_reusable_structure_summary=None,
        reason="No new reusable structure.",
    )
    assert score_proposition_delta(proposition)["passed"]
    assert not score_proposition_delta(
        proposition.model_copy(
            update={
                "completed_production_is_new_reusable_structure": True,
                "new_reusable_structure_summary": "Completed production.",
            }
        )
    )["passed"]


def test_delta_first_provider_free_preflight_passes_without_semantic_conclusion() -> None:
    receipt, prompts = build_provider_free_receipt()

    assert receipt["passed"] is True
    assert receipt["provider_free"] is True
    assert receipt["executed_provider_calls"] == 0
    assert receipt["semantic_conclusion"] is None
    assert receipt["physical_call_cap_if_live"] == 3
    assert len(prompts) == 3
    assert receipt["current_negative_controls"]["expected_negative_control_observed"] is True
