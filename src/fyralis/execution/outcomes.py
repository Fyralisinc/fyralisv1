"""Pure bounded maintenance: exact cases, dependency cursors, freshness and targeted repair."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract


class MaintainedOutcome(Contract):
    release: str = Field(min_length=1, max_length=200)
    finding_ids: tuple[str, ...] = Field(min_length=1, max_length=100)
    desired: Literal["review_ready", "review_accepted"]
    fresh_for_seconds: int = Field(ge=1, le=2_678_400)
    ends_at: datetime
    max_repairs: int = Field(ge=0, le=1000)

    @model_validator(mode="after")
    def coherent(self) -> "MaintainedOutcome":
        if self.ends_at.tzinfo is None or len(set(self.finding_ids)) != len(self.finding_ids):
            raise ValueError("Mandate requires a timezone and exact unique findings")
        return self


class ReviewObservation(Contract):
    access: AccessLabel | None = Field(default=None, exclude_if=lambda value: value is None)
    finding_id: str
    cursor: int = Field(ge=1)
    observed_at: datetime
    complete: bool
    repository: str | None = None
    fix_revision: str | None = None
    executed_revision: str | None = None
    test_artifact_id: str | None = None
    accepted_revision: str | None = None
    acceptance_source_id: str | None = None
    readiness_status: Literal["satisfied", "unsatisfied", "unknown"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    acceptance_status: Literal["satisfied", "unsatisfied", "unknown"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    verification_digest: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
        exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def aware(self) -> "ReviewObservation":
        if self.observed_at.tzinfo is None:
            raise ValueError("Observation time requires a timezone")
        return self


class OutcomeAssessment(Contract):
    condition: Literal["ready", "needs_work", "unknown", "ended"]
    observations: tuple[ReviewObservation, ...]
    repair_findings: tuple[str, ...]
    reasons: tuple[str, ...]


def assess_outcome(
    mandate: MaintainedOutcome,
    previous: tuple[ReviewObservation, ...],
    incoming: tuple[ReviewObservation, ...],
    now: datetime,
) -> OutcomeAssessment:
    current = {item.finding_id: item for item in previous}
    changed: set[str] = set()
    for incoming_item in incoming:
        if incoming_item.finding_id not in mandate.finding_ids:
            continue
        if incoming_item.observed_at > now:
            raise ValueError("Future observations cannot establish current condition")
        old = current.get(incoming_item.finding_id)
        if old is not None and incoming_item.cursor <= old.cursor:
            if incoming_item.cursor == old.cursor and incoming_item != old:
                raise ValueError("The same dependency cursor has conflicting observations")
            continue
        current[incoming_item.finding_id] = incoming_item
        if old is None or (
            old.repository,
            old.fix_revision,
            old.executed_revision,
            old.test_artifact_id,
            old.accepted_revision,
            old.acceptance_source_id,
            old.complete,
            old.readiness_status,
            old.acceptance_status,
            old.verification_digest,
        ) != (
            incoming_item.repository,
            incoming_item.fix_revision,
            incoming_item.executed_revision,
            incoming_item.test_artifact_id,
            incoming_item.accepted_revision,
            incoming_item.acceptance_source_id,
            incoming_item.complete,
            incoming_item.readiness_status,
            incoming_item.acceptance_status,
            incoming_item.verification_digest,
        ):
            changed.add(incoming_item.finding_id)
    selected = tuple(current[key] for key in mandate.finding_ids if key in current)
    if now >= mandate.ends_at:
        return OutcomeAssessment(
            condition="ended",
            observations=selected,
            repair_findings=(),
            reasons=("Mandate ended; no new effects.",),
        )
    missing, needs, reasons = False, False, []
    repairs = []
    for finding in mandate.finding_ids:
        item = current.get(finding)
        if (
            item is None
            or not item.complete
            or now >= item.observed_at + timedelta(seconds=mandate.fresh_for_seconds)
        ):
            missing = True
            reasons.append(f"Acquire current complete observations for {finding}")
            if finding in changed:
                repairs.append(finding)
            continue
        if not all(
            (item.repository, item.fix_revision, item.executed_revision, item.test_artifact_id)
        ):
            missing = True
            reasons.append(f"Acquire exact finding/fix/test references for {finding}")
            if finding in changed:
                repairs.append(finding)
        elif item.fix_revision != item.executed_revision:
            needs = True
            reasons.append(f"Repair test evidence for current fix of {finding}")
            if finding in changed:
                repairs.append(finding)
        elif item.readiness_status == "unknown" or (
            mandate.desired == "review_accepted" and item.acceptance_status == "unknown"
        ):
            missing = True
            reasons.append(f"Acquire source-backed review verification for {finding}")
            if finding in changed:
                repairs.append(finding)
        elif item.readiness_status == "unsatisfied":
            needs = True
            reasons.append(f"Repair current execution/checklist/packet requirements for {finding}")
            if finding in changed:
                repairs.append(finding)
        elif mandate.desired == "review_accepted" and (
            item.accepted_revision != item.fix_revision
            or not item.acceptance_source_id
            or item.acceptance_status == "unsatisfied"
        ):
            needs = True
            reasons.append(f"Acquire review acceptance for current revision of {finding}")
            if finding in changed:
                repairs.append(finding)
    return OutcomeAssessment(
        condition="unknown" if missing else "needs_work" if needs else "ready",
        observations=selected,
        repair_findings=tuple(repairs),
        reasons=tuple(reasons),
    )
