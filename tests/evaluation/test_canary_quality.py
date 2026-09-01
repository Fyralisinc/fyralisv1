from fyralis.evaluation import (
    CanaryBatchObservation,
    CanaryQualityThresholds,
    assess_canary_quality,
)


def _batch(
    ordinal: int,
    *,
    routine: int = 20,
    retained: int = 0,
    evidence_characters: int = 2_000,
    proposition_characters: int = 0,
    single: int = 0,
    multi: int = 0,
    actions: int = 0,
    repairs: int = 0,
    repair_drift: int = 0,
    state_effects: int = 0,
    perspective_required: int = 0,
    unqualified_perspectives: int = 0,
    multi_status_contexts: int = 0,
    unresolved_multi_status: int = 0,
    noise_copies: int = 0,
    redundant_writes: int = 0,
    active_dimension_losses: int = 0,
    unlabeled_active_entries: int = 0,
    exact_dimension_collisions: int = 0,
    expected: int = 0,
    captured: int = 0,
) -> CanaryBatchObservation:
    first = (ordinal - 1) * 20 + 1
    return CanaryBatchObservation(
        batch_id=f"batch-{ordinal}",
        first_ordinal=first,
        last_ordinal=first + 19,
        routine_evidence_count=routine,
        routine_evidence_with_basis_count=retained,
        routine_evidence_characters=evidence_characters,
        new_proposition_count=single + multi,
        new_proposition_characters=proposition_characters,
        single_evidence_propositions=single,
        multi_evidence_propositions=multi,
        action_count=actions,
        semantic_repair_count=repairs,
        repair_topology_drift_count=repair_drift,
        state_effect_count=state_effects,
        state_perspective_required_count=perspective_required,
        state_unqualified_perspective_count=unqualified_perspectives,
        state_multi_status_context_count=multi_status_contexts,
        state_unresolved_multi_status_count=unresolved_multi_status,
        state_noise_copy_count=noise_copies,
        state_redundant_write_count=redundant_writes,
        state_active_dimension_loss_count=active_dimension_losses,
        state_unlabeled_active_entry_count=unlabeled_active_entries,
        state_exact_dimension_collision_count=exact_dimension_collisions,
        expected_durable_facts=expected,
        captured_durable_facts=captured,
    )


def test_window_monitor_stops_the_observed_high_retention_regime() -> None:
    batches = tuple(
        _batch(
            ordinal,
            routine=20,
            retained=18,
            evidence_characters=2_000,
            proposition_characters=1_800,
            single=18,
            actions=19,
        )
        for ordinal in range(1, 7)
    )

    assessment = assess_canary_quality(
        batches,
        CanaryQualityThresholds(),
        next_ordinal=121,
    )

    assert len(assessment.windows) == 2
    assert assessment.windows[-1].routine_retention_ppm == 900_000
    assert assessment.windows[-1].compression_milli == 1_111
    assert assessment.stop is not None
    assert assessment.stop.reason == "consecutive_quality_windows"
    assert assessment.stop.next_ordinal == 121
    assert set(assessment.stop.failed_metrics) == {
        "routine_retention",
        "character_compression",
        "single_evidence_basis",
        "actions_per_batch",
    }


def test_zero_memory_does_not_pass_when_hidden_durable_facts_were_missed() -> None:
    batches = tuple(_batch(ordinal, expected=2, captured=0) for ordinal in range(1, 7))

    assessment = assess_canary_quality(
        batches,
        CanaryQualityThresholds(),
        next_ordinal=121,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "consecutive_quality_windows"
    assert assessment.stop.failed_metrics == ("immediate_durable_recall",)


def test_repair_topology_drift_stops_after_the_current_durable_batch() -> None:
    assessment = assess_canary_quality(
        (_batch(1, repair_drift=1),),
        CanaryQualityThresholds(),
        next_ordinal=21,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "repair_topology_drift"
    assert assessment.stop.last_completed_batch == "batch-1"


def test_two_consecutive_repaired_batches_stop_before_a_live_copy_regime_can_continue() -> None:
    assessment = assess_canary_quality(
        tuple(_batch(ordinal, repairs=1) for ordinal in range(1, 8)),
        CanaryQualityThresholds(),
        next_ordinal=141,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "consecutive_repaired_batches"
    assert assessment.stop.window_start == 1
    assert assessment.stop.window_end == 40
    assert assessment.stop.last_completed_batch == "batch-2"
    assert assessment.stop.observed_values == {
        "consecutive_repaired_batches": 2,
        "semantic_repair_count": 2,
    }


def test_one_repaired_batch_does_not_poison_a_later_healthy_batch() -> None:
    assessment = assess_canary_quality(
        (_batch(1, repairs=1), _batch(2), _batch(3, repairs=1)),
        CanaryQualityThresholds(),
        next_ordinal=61,
    )

    assert assessment.stop is None


def test_useful_qualified_routine_state_is_not_a_quality_failure() -> None:
    assessment = assess_canary_quality(
        (
            _batch(
                1,
                state_effects=2,
                perspective_required=2,
                multi_status_contexts=1,
            ),
        ),
        CanaryQualityThresholds(),
        next_ordinal=21,
    )

    assert assessment.stop is None


def test_state_epistemic_violations_are_advisory_by_default() -> None:
    assessment = assess_canary_quality(
        (
            _batch(
                1,
                state_effects=4,
                perspective_required=4,
                unqualified_perspectives=3,
                multi_status_contexts=2,
                unresolved_multi_status=1,
                active_dimension_losses=1,
            ),
        ),
        CanaryQualityThresholds(),
        next_ordinal=21,
    )

    assert assessment.stop is None


def test_explicit_historical_state_epistemic_threshold_still_decodes_and_stops() -> None:
    assessment = assess_canary_quality(
        (
            _batch(
                1,
                state_effects=4,
                perspective_required=4,
                unqualified_perspectives=3,
                multi_status_contexts=2,
                unresolved_multi_status=1,
                active_dimension_losses=1,
            ),
        ),
        CanaryQualityThresholds(state_epistemic_violations_hard=0),
        next_ordinal=21,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "state_epistemic_quality"
    assert assessment.stop.last_completed_batch == "batch-1"
    assert assessment.stop.failed_metrics == (
        "state_unqualified_perspective",
        "state_unresolved_multi_status",
        "state_active_dimension_loss",
    )
    assert assessment.stop.observed_values == {
        "state_effect_count": 4,
        "state_perspective_required_count": 4,
        "state_unqualified_perspective_count": 3,
        "state_multi_status_context_count": 2,
        "state_unresolved_multi_status_count": 1,
        "state_noise_copy_count": 0,
        "state_redundant_write_count": 0,
        "state_active_dimension_loss_count": 1,
        "state_unlabeled_active_entry_count": 0,
        "state_exact_dimension_collision_count": 0,
    }


def test_dimension_contract_violations_stop_the_state_canary_immediately() -> None:
    assessment = assess_canary_quality(
        (_batch(1, unlabeled_active_entries=1, exact_dimension_collisions=2),),
        CanaryQualityThresholds(state_epistemic_violations_hard=0),
        next_ordinal=21,
    )

    assert assessment.stop is not None
    assert assessment.stop.reason == "state_epistemic_quality"
    assert assessment.stop.failed_metrics == (
        "state_unlabeled_active_entry",
        "state_exact_dimension_collision",
    )


def test_healthy_sparse_windows_do_not_stop() -> None:
    batches = tuple(
        _batch(
            ordinal,
            retained=2,
            proposition_characters=400,
            single=1,
            multi=1,
            actions=2,
            expected=1,
            captured=1,
        )
        for ordinal in range(1, 7)
    )

    assessment = assess_canary_quality(
        batches,
        CanaryQualityThresholds(),
        next_ordinal=121,
    )

    assert assessment.stop is None
    assert all(not item.failed_metrics for item in assessment.windows)
