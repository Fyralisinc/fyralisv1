from fyralis_evaluation.synthesis_pressure import (
    SynthesisCandidateCluster,
    SynthesisPressureReason,
    SynthesisPressureThresholds,
    observe_synthesis_pressure,
)


def test_synthesis_pressure_is_quiet_inside_every_bound() -> None:
    candidate = SynthesisCandidateCluster(
        cluster_key="project:atlas",
        proposition_handles=("P1", "P2"),
        reconstruction_characters=500,
        prompt_characters=1_000,
        basis_closure_items=3,
    )

    observation = observe_synthesis_pressure(candidate)

    assert not observation.triggered
    assert observation.reasons == ()


def test_synthesis_pressure_reports_each_observed_reason_in_stable_order() -> None:
    candidate = SynthesisCandidateCluster(
        cluster_key="project:atlas",
        proposition_handles=("P1", "P2", "P3"),
        reconstruction_characters=301,
        proposition_lane_omissions=2,
        topology_warning_count=1,
        prompt_characters=401,
        basis_closure_items=3,
    )
    thresholds = SynthesisPressureThresholds(
        max_current_propositions=2,
        max_reconstruction_characters=300,
        max_prompt_characters=400,
        max_basis_closure_items=2,
    )

    first = observe_synthesis_pressure(candidate, thresholds)
    replay = observe_synthesis_pressure(candidate, thresholds)

    assert first == replay
    assert first.triggered
    assert first.reasons == (
        SynthesisPressureReason.PROPOSITION_DENSITY,
        SynthesisPressureReason.RECONSTRUCTION_SIZE,
        SynthesisPressureReason.PROPOSITION_LANE_OMISSION,
        SynthesisPressureReason.TOPOLOGY_FRAGMENTATION,
        SynthesisPressureReason.PROMPT_SIZE,
        SynthesisPressureReason.BASIS_CLOSURE_SIZE,
    )


def test_synthesis_pressure_has_no_canonical_mutation_surface() -> None:
    fields = set(SynthesisCandidateCluster.model_fields)

    assert "actions" not in fields
    assert "memory_writer" not in fields
    assert "semantic_model" not in fields
