from collections.abc import Sequence
from statistics import median
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class CanaryQualityThresholds(Contract):
    """Frozen evaluation policy for one bounded CompanyYear canary."""

    window_batches: Annotated[int, Field(ge=2, le=20)] = 5
    consecutive_failed_windows: Annotated[int, Field(ge=1, le=5)] = 2
    routine_retention_warning_ppm: Annotated[int, Field(ge=0, le=1_000_000)] = 250_000
    routine_retention_hard_ppm: Annotated[int, Field(ge=0, le=1_000_000)] = 400_000
    compression_warning_milli: Annotated[int, Field(ge=0)] = 3_000
    compression_hard_milli: Annotated[int, Field(ge=0)] = 2_000
    single_evidence_warning_ppm: Annotated[int, Field(ge=0, le=1_000_000)] = 800_000
    actions_per_batch_hard: Annotated[int, Field(ge=1)] = 12
    consecutive_repaired_batches_hard: Annotated[int, Field(ge=1, le=20)] = 2
    state_epistemic_violations_hard: Annotated[int, Field(ge=0)] | None = None
    rendered_prompt_character_limit: Annotated[int, Field(ge=1)] = 60_000
    immediate_durable_recall_hard_ppm: Annotated[int, Field(ge=0, le=1_000_000)] = 800_000

    @model_validator(mode="after")
    def ordered_thresholds(self) -> "CanaryQualityThresholds":
        if self.routine_retention_warning_ppm > self.routine_retention_hard_ppm:
            raise ValueError("retention warning must not exceed the hard threshold")
        if self.compression_warning_milli < self.compression_hard_milli:
            raise ValueError("compression warning must not be below the hard threshold")
        return self


class CanaryBatchObservation(Contract):
    batch_id: str
    first_ordinal: Annotated[int, Field(ge=1)]
    last_ordinal: Annotated[int, Field(ge=1)]
    routine_evidence_count: Annotated[int, Field(ge=0)] = 0
    routine_evidence_with_basis_count: Annotated[int, Field(ge=0)] = 0
    routine_evidence_characters: Annotated[int, Field(ge=0)] = 0
    new_proposition_count: Annotated[int, Field(ge=0)] = 0
    new_proposition_characters: Annotated[int, Field(ge=0)] = 0
    single_evidence_propositions: Annotated[int, Field(ge=0)] = 0
    multi_evidence_propositions: Annotated[int, Field(ge=0)] = 0
    action_count: Annotated[int, Field(ge=0)] = 0
    semantic_repair_count: Annotated[int, Field(ge=0)] = 0
    repair_topology_drift_count: Annotated[int, Field(ge=0)] = 0
    state_effect_count: Annotated[int, Field(ge=0)] = 0
    state_perspective_required_count: Annotated[int, Field(ge=0)] = 0
    state_unqualified_perspective_count: Annotated[int, Field(ge=0)] = 0
    state_multi_status_context_count: Annotated[int, Field(ge=0)] = 0
    state_unresolved_multi_status_count: Annotated[int, Field(ge=0)] = 0
    state_noise_copy_count: Annotated[int, Field(ge=0)] = 0
    state_redundant_write_count: Annotated[int, Field(ge=0)] = 0
    state_active_dimension_loss_count: Annotated[int, Field(ge=0)] = 0
    state_unlabeled_active_entry_count: Annotated[int, Field(ge=0)] = 0
    state_exact_dimension_collision_count: Annotated[int, Field(ge=0)] = 0
    rendered_prompt_characters: tuple[Annotated[int, Field(ge=0)], ...] = ()
    expected_durable_facts: Annotated[int, Field(ge=0)] = 0
    captured_durable_facts: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def coherent_counts(self) -> "CanaryBatchObservation":
        if self.last_ordinal < self.first_ordinal:
            raise ValueError("canary batch ordinals must be ordered")
        if self.routine_evidence_with_basis_count > self.routine_evidence_count:
            raise ValueError("routine basis count cannot exceed routine Evidence count")
        if self.captured_durable_facts > self.expected_durable_facts:
            raise ValueError("captured durable facts cannot exceed expected durable facts")
        if self.state_unqualified_perspective_count > self.state_perspective_required_count:
            raise ValueError("unqualified State perspectives cannot exceed required perspectives")
        if self.state_unresolved_multi_status_count > self.state_multi_status_context_count:
            raise ValueError("unresolved State contexts cannot exceed multi-status contexts")
        return self


class CanaryQualityWindow(Contract):
    first_batch_id: str
    last_batch_id: str
    window_start: Annotated[int, Field(ge=1)]
    window_end: Annotated[int, Field(ge=1)]
    routine_evidence_count: Annotated[int, Field(ge=0)]
    routine_evidence_with_basis_count: Annotated[int, Field(ge=0)]
    routine_retention_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    compression_milli: Annotated[int, Field(ge=0)] | None
    single_evidence_basis_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    maximum_actions_per_batch: Annotated[int, Field(ge=0)]
    rendered_prompt_p50: Annotated[int, Field(ge=0)] | None
    rendered_prompt_maximum: Annotated[int, Field(ge=0)] | None
    semantic_repair_count: Annotated[int, Field(ge=0)]
    repair_topology_drift_count: Annotated[int, Field(ge=0)]
    state_effect_count: Annotated[int, Field(ge=0)]
    state_perspective_required_count: Annotated[int, Field(ge=0)]
    state_unqualified_perspective_count: Annotated[int, Field(ge=0)]
    state_multi_status_context_count: Annotated[int, Field(ge=0)]
    state_unresolved_multi_status_count: Annotated[int, Field(ge=0)]
    state_noise_copy_count: Annotated[int, Field(ge=0)]
    state_redundant_write_count: Annotated[int, Field(ge=0)]
    state_active_dimension_loss_count: Annotated[int, Field(ge=0)]
    state_unlabeled_active_entry_count: Annotated[int, Field(ge=0)]
    state_exact_dimension_collision_count: Annotated[int, Field(ge=0)]
    immediate_durable_recall_ppm: Annotated[int, Field(ge=0, le=1_000_000)] | None
    failed_metrics: tuple[str, ...] = ()


class CanaryQualityStop(Contract):
    reason: Literal[
        "repair_topology_drift",
        "consecutive_repaired_batches",
        "state_epistemic_quality",
        "rendered_prompt_limit",
        "consecutive_quality_windows",
    ]
    window_start: Annotated[int, Field(ge=1)]
    window_end: Annotated[int, Field(ge=1)]
    failed_metrics: tuple[str, ...]
    observed_values: dict[str, int | None]
    configured_thresholds: CanaryQualityThresholds
    last_completed_batch: str
    next_ordinal: Annotated[int, Field(ge=1)]


class CanaryQualityAssessment(Contract):
    batches_observed: Annotated[int, Field(ge=0)]
    windows: tuple[CanaryQualityWindow, ...] = ()
    stop: CanaryQualityStop | None = None


def assess_canary_quality(
    batches: Sequence[CanaryBatchObservation],
    thresholds: CanaryQualityThresholds,
    *,
    next_ordinal: int,
) -> CanaryQualityAssessment:
    """Evaluate completed durable batches; never inspect provider-visible oracle content."""

    windows = tuple(_window(items, thresholds) for items in _trailing_windows(batches, thresholds))
    failed_window_streak = 0
    repaired_batch_streak = 0
    repaired_streak_start = 0
    window_index = 0
    for batch_index, latest in enumerate(batches, start=1):
        if latest.repair_topology_drift_count:
            return CanaryQualityAssessment(
                batches_observed=len(batches),
                windows=windows,
                stop=_stop(
                    "repair_topology_drift",
                    latest.first_ordinal,
                    latest.last_ordinal,
                    ("repair_topology_drift",),
                    {
                        "repair_topology_drift_count": latest.repair_topology_drift_count,
                    },
                    thresholds,
                    latest.batch_id,
                    next_ordinal,
                ),
            )
        state_violations = _state_epistemic_violations(latest)
        if (
            thresholds.state_epistemic_violations_hard is not None
            and state_violations > thresholds.state_epistemic_violations_hard
        ):
            return CanaryQualityAssessment(
                batches_observed=len(batches),
                windows=windows,
                stop=_stop(
                    "state_epistemic_quality",
                    latest.first_ordinal,
                    latest.last_ordinal,
                    _state_failed_metrics(latest),
                    _state_observed_values(latest),
                    thresholds,
                    latest.batch_id,
                    next_ordinal,
                ),
            )
        if latest.semantic_repair_count:
            if repaired_batch_streak == 0:
                repaired_streak_start = latest.first_ordinal
            repaired_batch_streak += 1
        else:
            repaired_batch_streak = 0
        if repaired_batch_streak >= thresholds.consecutive_repaired_batches_hard:
            return CanaryQualityAssessment(
                batches_observed=len(batches),
                windows=windows,
                stop=_stop(
                    "consecutive_repaired_batches",
                    repaired_streak_start,
                    latest.last_ordinal,
                    ("consecutive_repaired_batches",),
                    {
                        "consecutive_repaired_batches": repaired_batch_streak,
                        "semantic_repair_count": sum(
                            item.semantic_repair_count
                            for item in batches[batch_index - repaired_batch_streak : batch_index]
                        ),
                    },
                    thresholds,
                    latest.batch_id,
                    next_ordinal,
                ),
            )
        maximum = max(latest.rendered_prompt_characters, default=0)
        if maximum > thresholds.rendered_prompt_character_limit:
            return CanaryQualityAssessment(
                batches_observed=len(batches),
                windows=windows,
                stop=_stop(
                    "rendered_prompt_limit",
                    latest.first_ordinal,
                    latest.last_ordinal,
                    ("rendered_prompt_maximum",),
                    {"rendered_prompt_maximum": maximum},
                    thresholds,
                    latest.batch_id,
                    next_ordinal,
                ),
            )
        if batch_index < thresholds.window_batches:
            continue
        latest_window = windows[window_index]
        window_index += 1
        failed_window_streak = failed_window_streak + 1 if _window_failed(latest_window) else 0
        if failed_window_streak >= thresholds.consecutive_failed_windows:
            return CanaryQualityAssessment(
                batches_observed=len(batches),
                windows=windows,
                stop=_stop(
                    "consecutive_quality_windows",
                    latest_window.window_start,
                    latest_window.window_end,
                    latest_window.failed_metrics,
                    _observed_values(latest_window),
                    thresholds,
                    latest_window.last_batch_id,
                    next_ordinal,
                ),
            )
    return CanaryQualityAssessment(batches_observed=len(batches), windows=windows)


def _trailing_windows(
    batches: Sequence[CanaryBatchObservation], thresholds: CanaryQualityThresholds
) -> tuple[Sequence[CanaryBatchObservation], ...]:
    size = thresholds.window_batches
    return tuple(batches[end - size : end] for end in range(size, len(batches) + 1))


def _window(
    batches: Sequence[CanaryBatchObservation], thresholds: CanaryQualityThresholds
) -> CanaryQualityWindow:
    routine = sum(item.routine_evidence_count for item in batches)
    retained = sum(item.routine_evidence_with_basis_count for item in batches)
    evidence_characters = sum(item.routine_evidence_characters for item in batches)
    proposition_characters = sum(item.new_proposition_characters for item in batches)
    single = sum(item.single_evidence_propositions for item in batches)
    multi = sum(item.multi_evidence_propositions for item in batches)
    prompts = [value for item in batches for value in item.rendered_prompt_characters]
    expected = sum(item.expected_durable_facts for item in batches)
    captured = sum(item.captured_durable_facts for item in batches)
    retention = _ratio_ppm(retained, routine)
    compression = (
        None
        if proposition_characters == 0
        else evidence_characters * 1_000 // proposition_characters
    )
    single_ratio = _ratio_ppm(single, single + multi)
    immediate_recall = _ratio_ppm(captured, expected)
    failed: list[str] = []
    if retention is not None and retention > thresholds.routine_retention_hard_ppm:
        failed.append("routine_retention")
    if compression is not None and compression < thresholds.compression_hard_milli:
        failed.append("character_compression")
    if (
        retention is not None
        and retention > thresholds.routine_retention_warning_ppm
        and single_ratio is not None
        and single_ratio > thresholds.single_evidence_warning_ppm
    ):
        failed.append("single_evidence_basis")
    maximum_actions = max((item.action_count for item in batches), default=0)
    if maximum_actions > thresholds.actions_per_batch_hard:
        failed.append("actions_per_batch")
    if (
        immediate_recall is not None
        and immediate_recall < thresholds.immediate_durable_recall_hard_ppm
    ):
        failed.append("immediate_durable_recall")
    return CanaryQualityWindow(
        first_batch_id=batches[0].batch_id,
        last_batch_id=batches[-1].batch_id,
        window_start=batches[0].first_ordinal,
        window_end=batches[-1].last_ordinal,
        routine_evidence_count=routine,
        routine_evidence_with_basis_count=retained,
        routine_retention_ppm=retention,
        compression_milli=compression,
        single_evidence_basis_ppm=single_ratio,
        maximum_actions_per_batch=maximum_actions,
        rendered_prompt_p50=None if not prompts else int(median(prompts)),
        rendered_prompt_maximum=max(prompts, default=None),
        semantic_repair_count=sum(item.semantic_repair_count for item in batches),
        repair_topology_drift_count=sum(item.repair_topology_drift_count for item in batches),
        state_effect_count=sum(item.state_effect_count for item in batches),
        state_perspective_required_count=sum(
            item.state_perspective_required_count for item in batches
        ),
        state_unqualified_perspective_count=sum(
            item.state_unqualified_perspective_count for item in batches
        ),
        state_multi_status_context_count=sum(
            item.state_multi_status_context_count for item in batches
        ),
        state_unresolved_multi_status_count=sum(
            item.state_unresolved_multi_status_count for item in batches
        ),
        state_noise_copy_count=sum(item.state_noise_copy_count for item in batches),
        state_redundant_write_count=sum(item.state_redundant_write_count for item in batches),
        state_active_dimension_loss_count=sum(
            item.state_active_dimension_loss_count for item in batches
        ),
        state_unlabeled_active_entry_count=sum(
            item.state_unlabeled_active_entry_count for item in batches
        ),
        state_exact_dimension_collision_count=sum(
            item.state_exact_dimension_collision_count for item in batches
        ),
        immediate_durable_recall_ppm=immediate_recall,
        failed_metrics=tuple(failed),
    )


def _window_failed(window: CanaryQualityWindow) -> bool:
    materialization = {
        "routine_retention",
        "character_compression",
        "single_evidence_basis",
        "actions_per_batch",
    }
    return (
        len(materialization & set(window.failed_metrics)) >= 2
        or "immediate_durable_recall" in window.failed_metrics
    )


def _ratio_ppm(numerator: int, denominator: int) -> int | None:
    return None if denominator == 0 else numerator * 1_000_000 // denominator


def _observed_values(window: CanaryQualityWindow) -> dict[str, int | None]:
    return {
        "routine_evidence_count": window.routine_evidence_count,
        "routine_evidence_with_basis_count": window.routine_evidence_with_basis_count,
        "routine_retention_ppm": window.routine_retention_ppm,
        "compression_milli": window.compression_milli,
        "single_evidence_basis_ppm": window.single_evidence_basis_ppm,
        "maximum_actions_per_batch": window.maximum_actions_per_batch,
        "rendered_prompt_p50": window.rendered_prompt_p50,
        "rendered_prompt_maximum": window.rendered_prompt_maximum,
        "semantic_repair_count": window.semantic_repair_count,
        "state_effect_count": window.state_effect_count,
        "state_perspective_required_count": window.state_perspective_required_count,
        "state_unqualified_perspective_count": window.state_unqualified_perspective_count,
        "state_multi_status_context_count": window.state_multi_status_context_count,
        "state_unresolved_multi_status_count": window.state_unresolved_multi_status_count,
        "state_noise_copy_count": window.state_noise_copy_count,
        "state_redundant_write_count": window.state_redundant_write_count,
        "state_active_dimension_loss_count": window.state_active_dimension_loss_count,
        "state_unlabeled_active_entry_count": window.state_unlabeled_active_entry_count,
        "state_exact_dimension_collision_count": window.state_exact_dimension_collision_count,
        "immediate_durable_recall_ppm": window.immediate_durable_recall_ppm,
    }


def _state_epistemic_violations(batch: CanaryBatchObservation) -> int:
    return (
        batch.state_unqualified_perspective_count
        + batch.state_unresolved_multi_status_count
        + batch.state_noise_copy_count
        + batch.state_redundant_write_count
        + batch.state_active_dimension_loss_count
        + batch.state_unlabeled_active_entry_count
        + batch.state_exact_dimension_collision_count
    )


def _state_failed_metrics(batch: CanaryBatchObservation) -> tuple[str, ...]:
    fields = (
        ("state_unqualified_perspective", batch.state_unqualified_perspective_count),
        ("state_unresolved_multi_status", batch.state_unresolved_multi_status_count),
        ("state_noise_copy", batch.state_noise_copy_count),
        ("state_redundant_write", batch.state_redundant_write_count),
        ("state_active_dimension_loss", batch.state_active_dimension_loss_count),
        ("state_unlabeled_active_entry", batch.state_unlabeled_active_entry_count),
        ("state_exact_dimension_collision", batch.state_exact_dimension_collision_count),
    )
    return tuple(name for name, value in fields if value)


def _state_observed_values(batch: CanaryBatchObservation) -> dict[str, int | None]:
    return {
        "state_effect_count": batch.state_effect_count,
        "state_perspective_required_count": batch.state_perspective_required_count,
        "state_unqualified_perspective_count": batch.state_unqualified_perspective_count,
        "state_multi_status_context_count": batch.state_multi_status_context_count,
        "state_unresolved_multi_status_count": batch.state_unresolved_multi_status_count,
        "state_noise_copy_count": batch.state_noise_copy_count,
        "state_redundant_write_count": batch.state_redundant_write_count,
        "state_active_dimension_loss_count": batch.state_active_dimension_loss_count,
        "state_unlabeled_active_entry_count": batch.state_unlabeled_active_entry_count,
        "state_exact_dimension_collision_count": batch.state_exact_dimension_collision_count,
    }


def _stop(
    reason: Literal[
        "repair_topology_drift",
        "consecutive_repaired_batches",
        "state_epistemic_quality",
        "rendered_prompt_limit",
        "consecutive_quality_windows",
    ],
    window_start: int,
    window_end: int,
    failed_metrics: tuple[str, ...],
    observed_values: dict[str, int | None],
    thresholds: CanaryQualityThresholds,
    last_completed_batch: str,
    next_ordinal: int,
) -> CanaryQualityStop:
    return CanaryQualityStop(
        reason=reason,
        window_start=window_start,
        window_end=window_end,
        failed_metrics=failed_metrics,
        observed_values=observed_values,
        configured_thresholds=thresholds,
        last_completed_batch=last_completed_batch,
        next_ordinal=next_ordinal,
    )
