"""Domain-neutral, source-backed maintained conditions; legacy review bytes stay separate."""

import hashlib
import json
from datetime import datetime, timedelta
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract, EvidenceId, SourceInstanceId
from fyralis.tools import ToolRef

Key = Annotated[str, Field(min_length=1, max_length=200)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
ConditionStatus = Literal["satisfied", "unsatisfied", "unknown"]


class MaintainedCondition(Contract):
    format_version: Literal[2] = 2
    subject_ids: tuple[Key, ...] = Field(min_length=1, max_length=100)
    fresh_for_seconds: int = Field(ge=1, le=2_678_400)
    ends_at: datetime
    max_repairs: int = Field(ge=0, le=1000)

    @model_validator(mode="after")
    def coherent(self) -> "MaintainedCondition":
        if self.ends_at.tzinfo is None or len(set(self.subject_ids)) != len(self.subject_ids):
            raise ValueError("Mandate requires aware expiry and unique exact subjects")
        return self


class ConditionSourceReceipt(Contract):
    evidence_id: EvidenceId
    payload_digest: Digest
    source_instance_id: SourceInstanceId
    source_item_key: Key
    revision_key: Key
    author_locator: str | None
    recorded_at: datetime
    access: AccessLabel

    @model_validator(mode="after")
    def aware(self) -> "ConditionSourceReceipt":
        if self.recorded_at.tzinfo is None:
            raise ValueError("Source receipt time requires a timezone")
        return self


def condition_source_digest(sources: tuple[ConditionSourceReceipt, ...]) -> str:
    values = sorted(
        (s.model_dump(mode="json") for s in sources), key=lambda s: str(s["evidence_id"])
    )
    raw = json.dumps(values, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def condition_input_key(subject_id: str, check_key: str) -> str:
    return "observation:" + hashlib.sha256(json.dumps([subject_id, check_key]).encode()).hexdigest()


class ConditionObservation(Contract):
    subject_id: Key
    check_key: Key
    checker: ToolRef
    cursor: int = Field(ge=1)
    observed_at: datetime
    complete: bool
    status: ConditionStatus
    reason_code: Key
    sources: tuple[ConditionSourceReceipt, ...] = Field(max_length=32)
    source_vector_digest: Digest
    access: AccessLabel

    @model_validator(mode="after")
    def coherent(self) -> "ConditionObservation":
        if self.observed_at.tzinfo is None:
            raise ValueError("Observation time requires a timezone")
        identities = [(s.source_instance_id, s.source_item_key) for s in self.sources]
        if len(set(identities)) != len(identities):
            raise ValueError("Observation source locations must be unique")
        if self.source_vector_digest != condition_source_digest(self.sources):
            raise ValueError("Observation source vector digest differs from its exact receipts")
        if any(
            s.access.tenant_id != self.access.tenant_id
            or not s.access.required_compartments <= self.access.required_compartments
            for s in self.sources
        ):
            raise ValueError("Observation access must include every source compartment")
        if self.status != "unknown" and self.complete and not self.sources:
            raise ValueError("A known complete condition requires native source receipts")
        return self


class ConditionAssessment(Contract):
    format_version: Literal[2] = 2
    condition: Literal["ready", "needs_work", "unknown", "ended"]
    observations: tuple[ConditionObservation, ...]
    repair_subjects: tuple[str, ...]
    reasons: tuple[str, ...]


class ConditionCheck(Protocol):
    key: str
    tool: ToolRef
    depends_on_resource_ids: frozenset[str]


def assess_conditions(
    mandate: MaintainedCondition,
    checks: tuple[ConditionCheck, ...],
    previous: tuple[ConditionObservation, ...],
    incoming: tuple[ConditionObservation, ...],
    now: datetime,
) -> ConditionAssessment:
    """Assess installed checks only; this pure function cannot authenticate caller receipts."""
    if now.tzinfo is None:
        raise ValueError("Assessment time requires a timezone")
    check_map = {check.key: check for check in checks}
    if not checks or len(check_map) != len(checks):
        raise ValueError("Maintained checks require unique keys")
    population = set(mandate.subject_ids)
    if any(
        not c.depends_on_resource_ids or not c.depends_on_resource_ids <= population for c in checks
    ):
        raise ValueError("Maintained checks require exact admitted subject dependencies")
    required = {(subject, c.key): c for c in checks for subject in c.depends_on_resource_ids}
    current = {
        (o.subject_id, o.check_key): o for o in previous if (o.subject_id, o.check_key) in required
    }
    changed: set[str] = set()
    for item in incoming:
        identity = (item.subject_id, item.check_key)
        check = required.get(identity)
        if check is None:
            continue
        if item.checker != check.tool:
            raise ValueError("Observation checker differs from the exact admitted check tool")
        if item.observed_at > now:
            raise ValueError("Future observations cannot establish current condition")
        old = current.get(identity)
        if old is not None and item.cursor <= old.cursor:
            if item.cursor == old.cursor and item != old:
                raise ValueError("Same condition cursor has conflicting observations")
            continue
        if old is not None and (
            item.source_vector_digest == old.source_vector_digest
            and item.status == old.status
            and item.complete == old.complete
            and item.access == old.access
            and item.checker == old.checker
        ):
            # Polling unchanged original evidence cannot refresh a fact or consume repairs.
            continue
        current[identity] = item
        changed.add(item.subject_id)
    selected = tuple(current[k] for k in sorted(required) if k in current)
    if now >= mandate.ends_at:
        return ConditionAssessment(
            condition="ended", observations=selected, repair_subjects=(), reasons=("mandate_ended",)
        )
    unknown, failed, reasons = False, False, []
    for identity, check in sorted(required.items()):
        observed = current.get(identity)
        available = (
            observed is not None
            and observed.checker == check.tool
            and observed.complete
            and bool(observed.sources)
            and observed.observed_at <= now
            and now < observed.observed_at + timedelta(seconds=mandate.fresh_for_seconds)
        )
        status = observed.status if available and observed is not None else "unknown"
        if status == "unsatisfied":
            failed = True
        elif status == "unknown":
            unknown = True
        if status != "satisfied":
            reasons.append(f"{identity[0]}:{identity[1]}:{status}")
    return ConditionAssessment(
        condition="needs_work" if failed else "unknown" if unknown else "ready",
        observations=selected,
        repair_subjects=tuple(s for s in mandate.subject_ids if s in changed),
        reasons=tuple(reasons),
    )
