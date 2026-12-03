"""Small current-authorized reading projection; no inference or second facts store."""

from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.semantic_loop import (
    CapabilityEpisode,
    CapabilityHandoff,
    CapabilityStep,
    CurrentInquiry,
)

if TYPE_CHECKING:
    from .compose import RuntimeApplication


class UnderstandingContext(Contract):
    owner_object_id: ObjectId
    subject_object_id: ObjectId | None = None
    since: datetime | None = None
    offset: int = Field(default=0, ge=0, le=1024)

    @model_validator(mode="after")
    def dated(self) -> "UnderstandingContext":
        if self.since is not None and self.since.tzinfo is None:
            raise ValueError("The reading period requires a timezone")
        return self


class UnderstandingEntry(Contract):
    entry_version_id: str
    statement: str
    formation: Literal["observed", "synthesized"]
    updated_at: datetime
    effective_at: datetime | None
    evidence_ids: tuple[EvidenceId, ...]


class OperatingKnowledge(Contract):
    capability_id: str
    version: int
    name: str
    outcome: str
    conditions: tuple[str, ...]
    exclusions: tuple[str, ...]
    unknowns: tuple[str, ...]
    steps: tuple[CapabilityStep, ...]
    handoffs: tuple[CapabilityHandoff, ...]
    episodes: tuple[CapabilityEpisode, ...]
    needs_review: bool


class WorkUnderstanding(Contract):
    owner_object_id: ObjectId
    subject_object_id: ObjectId
    subject_name: str
    context: UnderstandingContext
    entries: tuple[UnderstandingEntry, ...]
    practices: tuple[OperatingKnowledge, ...]
    inquiries: tuple[CurrentInquiry, ...]
    next_offset: int | None
    coverage: str


def read_understanding(
    app: "RuntimeApplication",
    principal: PrincipalContext,
    request: UnderstandingContext,
    allowed_owners: frozenset[ObjectId],
) -> WorkUnderstanding:
    if request.owner_object_id not in allowed_owners:
        raise PermissionError("Understanding scope unavailable")
    subject_id = request.subject_object_id or request.owner_object_id
    owner = app.objects.get(principal.tenant_id, request.owner_object_id, principal)
    subject = app.objects.get(principal.tenant_id, subject_id, principal)
    if owner is None or subject is None:
        raise PermissionError("Understanding subject unavailable")
    snapshot = app.retrieval.freeze_snapshot(
        principal.tenant_id, principal, RunId("understanding-read")
    )
    states = app.object_states.load(principal.tenant_id, principal, snapshot, (subject_id,))
    rows = sorted(
        (e for target in states.targets if target.current for e in target.current.active_entries),
        key=lambda e: (e.created_at, e.entry_version_id),
        reverse=True,
    )
    if request.since:
        rows = [e for e in rows if e.created_at >= request.since]
    page = rows[request.offset : request.offset + 20]
    entries = tuple(
        UnderstandingEntry(
            entry_version_id=e.entry_version_id,
            statement=e.statement,
            formation=e.formation_mode,
            updated_at=e.created_at,
            effective_at=e.effective_at,
            evidence_ids=tuple(dict.fromkeys((*e.basis_evidence_ids, *e.support_evidence_ids))),
        )
        for e in page
    )
    with app.connect() as c:
        ids = c.execute(
            "SELECT investigation_id FROM semantic_runs.investigations WHERE tenant_id=%s "
            "AND focus_object_ids && %s::text[] ORDER BY last_evaluated_evidence_sequence DESC,investigation_id LIMIT 20",
            (str(principal.tenant_id), [str(subject_id)]),
        ).fetchall()
    inquiries = tuple(
        i
        for i in app.investigations.read_current(principal, tuple(row[0] for row in ids))
        if i.status != "unavailable"
    )
    practices = tuple(
        OperatingKnowledge(
            capability_id=v.record.capability_id,
            version=v.record.version,
            name=v.record.definition.name,
            outcome=v.record.definition.outcome,
            conditions=v.record.definition.conditions,
            exclusions=v.record.definition.exclusions,
            unknowns=v.record.definition.unknowns,
            steps=v.record.definition.steps,
            handoffs=v.record.definition.handoffs,
            episodes=v.record.episodes,
            needs_review=v.needs_review,
        )
        for v in app.capabilities.catalog(principal, (subject_id,), limit=8)
    )
    return WorkUnderstanding(
        owner_object_id=owner.object_id,
        subject_object_id=subject.object_id,
        subject_name=subject.canonical_name,
        context=request,
        entries=entries,
        practices=practices,
        inquiries=inquiries,
        next_offset=request.offset + 20 if len(rows) > request.offset + 20 else None,
        coverage="Current visible entries and up to 20 related inquiries / 8 descriptive practices. "
        "The period filters when understanding was updated, not when an event happened. "
        "Closed historical entries and undiscovered sources are not an exhaustive change log. "
        "Reported practice is not approved procedure or execution permission.",
    )
