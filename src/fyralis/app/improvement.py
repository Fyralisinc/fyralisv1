"""Native adoption and measurement custody precede improvement arithmetic."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from fyralis.app.condition_observer import ConditionEvidenceObserver, ConditionSource
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.execution import (
    CaseMeasurement,
    ConditionSourceReceipt,
    compare_measurements,
)
from fyralis.foundation import Clock, Contract, PrincipalContext, SystemClock

EvaluationStatus = Literal[
    "proposal", "adopted_unmeasured", "observed_on_cases", "no_observed_improvement", "unknown"
]


class ProgramVersion(Contract):
    capability_id: str = Field(min_length=1, max_length=200)
    capability_version: int = Field(ge=1)
    binding_version: int = Field(ge=1)
    qualified_artifact_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class NativeMeasurement(Contract):
    work_id: str = Field(min_length=1, max_length=200)
    case_id: str = Field(min_length=1, max_length=200)
    version: ProgramVersion
    correct: bool
    manual_actions: int = Field(ge=0)
    elapsed_seconds: float = Field(ge=0, allow_inf_nan=False)
    measured_at: datetime

    @model_validator(mode="after")
    def aware(self) -> "NativeMeasurement":
        if self.measured_at.tzinfo is None:
            raise ValueError("Measurement time requires a timezone")
        return self


class AdoptionFact(Contract):
    version: ProgramVersion
    adopted: bool
    adopted_at: datetime

    @model_validator(mode="after")
    def aware(self) -> "AdoptionFact":
        if self.adopted_at.tzinfo is None:
            raise ValueError("Adoption time requires a timezone")
        return self


class EvaluationManifest(Contract):
    evaluation_id: str = Field(min_length=1, max_length=200)
    proposal_reference: str = Field(min_length=1, max_length=200)
    baseline: ProgramVersion
    candidate: ProgramVersion
    case_ids: tuple[str, ...] = Field(min_length=1, max_length=100)
    excluded_case_ids: tuple[str, ...] = Field(default=(), max_length=100)
    primary_metric: Literal["correctness", "manual_actions", "elapsed_seconds"]
    frozen_at: datetime
    window_start: datetime
    window_end: datetime
    max_manual_actions_increase: int | None = Field(default=None, ge=0)
    max_elapsed_seconds_increase: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_incorrect_cases: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def coherent(self) -> "EvaluationManifest":
        if any(t.tzinfo is None for t in (self.frozen_at, self.window_start, self.window_end)):
            raise ValueError("Evaluation times require timezones")
        if not self.frozen_at <= self.window_start < self.window_end:
            raise ValueError("Freeze the manifest before its observation window")
        if len(set(self.case_ids)) != len(self.case_ids) or set(self.case_ids) & set(
            self.excluded_case_ids
        ):
            raise ValueError("Use unique held-out cases outside demonstrations and qualification")
        if self.baseline == self.candidate:
            raise ValueError("Baseline and candidate must identify different exact versions")
        return self


@dataclass(frozen=True)
class EvaluationSources:
    adoption: ConditionSource
    before: Mapping[str, ConditionSource]
    after: Mapping[str, ConditionSource]


class ImprovementResult(Contract):
    evaluation_id: str
    status: EvaluationStatus
    reason: str
    metrics_json: str = "{}"
    sources: tuple[ConditionSourceReceipt, ...] = ()
    limit: str = "Source-valid observed cases only; no general causal or business-value claim"


class ImprovementService:
    def __init__(
        self,
        evidence: EvidenceLedger,
        *,
        evaluations: Mapping[str, tuple[EvaluationManifest, EvaluationSources]],
        read_adoption: Callable[[PrincipalContext, ProgramVersion], bool],
        read_measurement: Callable[[PrincipalContext, str], NativeMeasurement],
        source_current: Callable[[PrincipalContext, Evidence], bool] | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.evidence = evidence
        self.evaluations = dict(evaluations)
        self.read_adoption, self.read_measurement = read_adoption, read_measurement
        self.observer = ConditionEvidenceObserver(evidence, source_current=source_current)
        self.clock = clock or SystemClock()

    def read(self, principal: PrincipalContext, evaluation_id: str) -> ImprovementResult:
        pair = self.evaluations.get(evaluation_id)
        if pair is None:
            raise PermissionError("Evaluation is not installed for this principal")
        manifest, locations = pair
        receipts: list[ConditionSourceReceipt] = []

        def unknown(reason: str) -> ImprovementResult:
            return ImprovementResult(evaluation_id=evaluation_id, status="unknown", reason=reason)

        def load(location: ConditionSource) -> Evidence:
            head = self.evidence.head(
                principal.tenant_id, location.source_instance_id, location.source_item_key
            )
            item = (
                self.evidence.get(principal.tenant_id, head.evidence_id, principal)
                if head
                else None
            )
            if item is None or not self.observer.source_current(principal, item):
                raise PermissionError("Evaluation source is unavailable")
            receipts.append(self.observer.receipt(item))
            return item

        try:
            adoption = AdoptionFact.model_validate_json(load(locations.adoption).candidate.content)
            if adoption.version != manifest.candidate:
                return unknown("Correct the adopted version to the exact frozen candidate")
            if not adoption.adopted or not self.read_adoption(principal, manifest.candidate):
                return ImprovementResult(
                    evaluation_id=evaluation_id,
                    status="proposal",
                    reason="Exact candidate adoption is not confirmed",
                )
            if adoption.adopted_at > self.clock.now():
                return unknown("Future adoption cannot establish current adoption")
            if not locations.before and not locations.after:
                if not self.read_adoption(principal, manifest.candidate) or any(
                    not self.observer.receipt_is_current(principal, r) for r in receipts
                ):
                    return unknown("Adoption source changed; retry")
                return ImprovementResult(
                    evaluation_id=evaluation_id,
                    status="adopted_unmeasured",
                    reason="Acquire independent matched later cases",
                    sources=tuple(receipts),
                )
            if set(locations.before) != set(manifest.case_ids) or set(locations.after) != set(
                manifest.case_ids
            ):
                return unknown("Measurement sources must cover the exact frozen matched cases")
            before: list[NativeMeasurement] = []
            after: list[NativeMeasurement] = []
            work_ids: set[str] = set()
            for side, version, target in (
                (locations.before, manifest.baseline, before),
                (locations.after, manifest.candidate, after),
            ):
                for case_id in manifest.case_ids:
                    item = load(side[case_id])
                    fact = NativeMeasurement.model_validate_json(item.candidate.content)
                    if fact.case_id != case_id or fact.version != version:
                        return unknown("Correct the measurement case and exact executed version")
                    if fact.work_id in work_ids:
                        return unknown(
                            "Independent matched cases require distinct native work receipts"
                        )
                    work_ids.add(fact.work_id)
                    if (
                        not manifest.window_start
                        <= fact.measured_at
                        <= min(manifest.window_end, self.clock.now())
                    ):
                        return unknown("Measurement is outside the frozen observation window")
                    if version == manifest.candidate and fact.measured_at < adoption.adopted_at:
                        return unknown("Candidate measurement predates adoption")
                    if self.read_measurement(principal, fact.work_id) != fact:
                        return unknown(
                            "Measurement differs from its authorized native work/oracle receipt"
                        )
                    target.append(fact)
            if not self.read_adoption(principal, manifest.candidate) or any(
                not self.observer.receipt_is_current(principal, receipt) for receipt in receipts
            ):
                return unknown("Source or adoption changed during measurement; retry")
            import json

            metrics = compare_measurements(
                tuple(
                    CaseMeasurement(
                        case_id=f.case_id,
                        correct=f.correct,
                        manual_actions=f.manual_actions,
                        elapsed_seconds=f.elapsed_seconds,
                        source_receipt=f.work_id,
                    )
                    for f in before
                ),
                tuple(
                    CaseMeasurement(
                        case_id=f.case_id,
                        correct=f.correct,
                        manual_actions=f.manual_actions,
                        elapsed_seconds=f.elapsed_seconds,
                        source_receipt=f.work_id,
                    )
                    for f in after
                ),
            )
            guards = all(not b.correct or a.correct for b, a in zip(before, after, strict=True))
            guards &= sum(not a.correct for a in after) <= manifest.max_incorrect_cases
            manual_gain = sum(b.manual_actions for b in before) - sum(
                a.manual_actions for a in after
            )
            seconds_gain = sum(b.elapsed_seconds for b in before) - sum(
                a.elapsed_seconds for a in after
            )
            if manifest.max_manual_actions_increase is not None:
                guards &= -manual_gain <= manifest.max_manual_actions_increase
            if manifest.max_elapsed_seconds_increase is not None:
                guards &= -seconds_gain <= manifest.max_elapsed_seconds_increase
            gain = (
                sum(a.correct for a in after) > sum(b.correct for b in before)
                if manifest.primary_metric == "correctness"
                else manual_gain > 0
                if manifest.primary_metric == "manual_actions"
                else seconds_gain > 0
            )
            status: EvaluationStatus = (
                "adopted_unmeasured"
                if len(before) < 2
                else "observed_on_cases"
                if guards and gain
                else "no_observed_improvement"
            )
            metrics["status"] = status
            metrics["primary_metric"] = manifest.primary_metric
            metrics["regression_guards_passed"] = guards
            return ImprovementResult(
                evaluation_id=evaluation_id,
                status=status,
                reason="Native matched measurements and frozen regression guards",
                metrics_json=json.dumps(metrics, sort_keys=True),
                sources=tuple(receipts),
            )
        except (PermissionError, ValueError, TypeError):
            return unknown("Measurement sources are unavailable or malformed; correct and retry")
