"""Trusted, separately receipted inquiry admission after read-only assessment release."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Literal, cast

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import Field

from fyralis.answering import GapAssessment, ReleasedQuestionAnswer
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock, Contract, EvidenceId, HandleKind, ObjectId, PrincipalContext
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    CurrentInquiry,
    GoalGapInquiryProposal,
    GoalNextQuestion,
    InvestigationCapacityExceeded,
    InvestigationOpenEffect,
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    SemanticExecutionConfig,
    normalize_investigation_question,
)
from fyralis.semantic_loop.goal_gap import GoalInquiryAnswer
from fyralis.semantic_loop.investigations import InvestigationDecisionEffect
from fyralis.semantic_loop.types import InvestigationDisposition, InvestigationDurability


class GapSupportingQuestion(Contract):
    investigation_id: str
    question: str
    resolution_need: str
    materiality: str
    assessed_inquiry_revision: str | None = None
    current: CurrentInquiry | None = Field(default=None, exclude_if=lambda v: v is None)


class GapInquiryAdmission(Contract):
    status: Literal["none", "admitted", "rejected"]
    questions: tuple[GapSupportingQuestion, ...] = ()
    rejection_code: str | None = None


def settlement_effects(
    released: ReleasedQuestionAnswer,
    settlements: tuple[GoalInquiryAnswer, ...],
    originals: Any,
    *,
    first_ordinal: int,
) -> tuple[InvestigationDecisionEffect, ...]:
    """One deterministic effect construction for publication and verified consumption."""
    snapshot = released.receipt.request.snapshot
    assert snapshot is not None
    evidence = {
        make_run_handle(
            released.answer.tenant_id, snapshot, HandleKind.EVIDENCE, str(e.evidence_id)
        ): e
        for e in originals
    }
    factual = {
        c.handle
        for segment in released.answer.segments
        if segment.factual
        for c in segment.citations
    }
    effects = []
    for ordinal, item in enumerate(settlements, first_ordinal):
        if not set(item.basis_evidence) <= factual:
            raise ValueError("Inquiry answer is not factually cited")
        cited = tuple(evidence[h] for h in item.basis_evidence)
        effects.append(
            InvestigationDecisionEffect(
                effect_ordinal=ordinal,
                investigation_id=item.investigation_id,
                disposition=InvestigationDisposition.RESOLVED,
                reason=item.answer,
                evidence_ids=tuple(e.evidence_id for e in cited),
                matched_evidence_sequence=max(e.evidence_sequence for e in cited),
                durability=InvestigationDurability.LOCAL_ONLY,
            )
        )
    return tuple(effects)


def _inquiry_openings(
    principal: PrincipalContext,
    released: ReleasedQuestionAnswer,
    proposals: tuple[GoalGapInquiryProposal, ...],
    access: tuple[str, ...],
    *,
    extra_evidence_ids: tuple[EvidenceId, ...] = (),
    extra_object_ids: tuple[ObjectId, ...] = (),
) -> tuple[InvestigationOpenEffect, ...]:
    """Bind bounded semantic intent separately from complete host-owned input access."""
    receipt = released.receipt
    if receipt.request.principal != principal:
        raise PermissionError("Inquiry inputs belong to another principal")
    snapshot = receipt.request.snapshot
    if snapshot is None:
        raise ValueError("Inquiry inputs require the released snapshot")
    evidence_ids = tuple(sorted(set(receipt.evidence_ids) | set(extra_evidence_ids)))
    object_ids = tuple(sorted(set(receipt.object_ids) | set(extra_object_ids)))
    evidence = {
        make_run_handle(principal.tenant_id, snapshot, HandleKind.EVIDENCE, str(eid)): eid
        for eid in evidence_ids
    }
    objects = {
        make_run_handle(principal.tenant_id, snapshot, HandleKind.OBJECT, str(oid)): oid
        for oid in object_ids
    }
    openings = []
    for ordinal, proposal in enumerate(proposals, 1):
        if not set(proposal.basis_evidence) <= evidence.keys():
            raise ValueError("unissued inquiry basis; choose sources issued in the released input")
        if not set(proposal.focus_objects) <= objects.keys():
            raise ValueError("unissued inquiry focus; choose Objects issued in the released input")
        openings.append(
            InvestigationOpenEffect(
                effect_ordinal=ordinal,
                question=proposal.question,
                normalized_question=normalize_investigation_question(proposal.question),
                materiality=proposal.materiality,
                resolution_need=proposal.resolution_need,
                focus_object_ids=tuple(sorted({objects[h] for h in proposal.focus_objects})),
                seed_evidence_ids=tuple(sorted({evidence[h] for h in proposal.basis_evidence})),
                input_evidence_ids=evidence_ids,
                input_object_ids=object_ids,
                access_compartments=access,
                reviewed_investigation_ids=proposal.reviewed_investigation_ids,
                novelty_reason=proposal.novelty_reason,
                reuse_investigation_id=proposal.reuse_investigation_id,
            )
        )
    return tuple(openings)


def admit_inquiry_proposals(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
    principal: PrincipalContext,
    released: ReleasedQuestionAnswer,
    proposals: tuple[GoalGapInquiryProposal, ...],
    *,
    config: SemanticExecutionConfig,
    clock: Clock,
    extra_evidence_ids: tuple[EvidenceId, ...] = (),
    extra_object_ids: tuple[ObjectId, ...] = (),
    settlements: tuple[GoalInquiryAnswer, ...] = (),
) -> GapInquiryAdmission:
    """Shared canonical opening; caller owns the outer transaction and origin receipt."""
    answer = released.answer
    try:
        # Savepoint rolls back a partial group but preserves the valid root answer.
        with connect() as connection, connection.transaction():
            receipt = released.receipt
            evidence_ids = tuple(
                sorted(set(receipt.evidence_ids) | set(extra_evidence_ids), key=str)
            )
            # Keep every potentially influential input for access. Semantic seeds and
            # focus come from the independently admitted, bounded proposal below.
            originals = EvidenceLedger(cast(Any, connect)).get_many(
                principal.tenant_id, evidence_ids, principal
            )
            if {item.evidence_id for item in originals} != set(evidence_ids):
                raise ValueError("inquiry input is no longer accessible")
            access = tuple(
                sorted(
                    set().union(
                        *(item.candidate.access.required_compartments for item in originals)
                    )
                )
            )
            snapshot = receipt.request.snapshot
            assert snapshot is not None
            store = PostgresInvestigationStore(cast(Any, connect), clock=clock)
            questions = []
            openings = _inquiry_openings(
                principal,
                released,
                proposals,
                access,
                extra_evidence_ids=extra_evidence_ids,
                extra_object_ids=extra_object_ids,
            )
            for opening in openings:
                store.validate_opening(
                    principal.tenant_id,
                    principal,
                    opening,
                    evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
                    snapshot=snapshot,
                )
            decisions = settlement_effects(
                released, settlements, originals, first_ordinal=len(openings) + 1
            )
            store.apply_effects(
                principal.tenant_id,
                answer.question_run_id,
                tuple(openings),
                tuple(decisions),
                max_open=config.max_open_investigations_per_tenant,
                inactivity_window=config.investigation_inactivity_window,
                principal=principal,
                snapshot=snapshot,
            )
            # Read the store's canonical ordinal admissions rather than inventing IDs or
            # pairing separate opened/reused arrays by position.
            identities = dict(
                connection.execute(
                    "SELECT effect_ordinal,investigation_id FROM "
                    "semantic_runs.investigation_opening_admissions "
                    "WHERE tenant_id=%s AND semantic_run_id=%s",
                    (str(principal.tenant_id), str(answer.question_run_id)),
                ).fetchall()
            )
            for ordinal, proposal in enumerate(proposals, 1):
                inquiry_id = identities.get(ordinal)
                if inquiry_id is None:
                    raise ValueError("inquiry admission has no canonical identity")
                questions.append(
                    GapSupportingQuestion(
                        investigation_id=inquiry_id,
                        question=proposal.question,
                        resolution_need=proposal.resolution_need,
                        materiality=proposal.materiality,
                        assessed_inquiry_revision=next(
                            (
                                read.digest
                                for read in receipt.inputs.inquiries
                                if read.investigation_id == inquiry_id
                            ),
                            None,
                        ),
                    )
                )
            result = GapInquiryAdmission(status="admitted", questions=tuple(questions))
    except (
        ValueError,
        PermissionError,
        InvestigationStoreConflict,
        InvestigationCapacityExceeded,
    ):
        result = GapInquiryAdmission(status="rejected", rejection_code="inquiry_admission_rejected")
    return result


def admit_supporting_inquiries(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
    principal: PrincipalContext,
    assessment: GapAssessment,
    *,
    config: SemanticExecutionConfig,
    clock: Clock,
) -> GapInquiryAdmission:
    """Caller owns the outer publication transaction; all proposals succeed or reject together."""
    answer = assessment.released.answer
    details = answer.goal_gap
    result = GapInquiryAdmission(status="none")
    if answer.goal_gap_rejection is not None:
        result = GapInquiryAdmission(
            status="rejected", rejection_code=answer.goal_gap_rejection.error_code
        )
    elif details is not None and (details.supporting_inquiries or details.answered_inquiries):
        result = admit_inquiry_proposals(
            connect,
            principal,
            assessment.released,
            details.supporting_inquiries,
            settlements=details.answered_inquiries,
            config=config,
            clock=clock,
        )
    with connect() as connection:
        connection.execute(
            "INSERT INTO semantic_runs.goal_gap_inquiry_admissions VALUES (%s,%s,%s) "
            "ON CONFLICT (tenant_id,assessment_id) DO NOTHING",
            (
                str(principal.tenant_id),
                assessment.assessment_id,
                Jsonb(result.model_dump(mode="json")),
            ),
        )
    return result


def read_inquiry_admission(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
    principal: PrincipalContext,
    assessment_id: str,
) -> GapInquiryAdmission:
    with connect() as connection:
        row = connection.execute(
            "SELECT record FROM semantic_runs.goal_gap_inquiry_admissions "
            "WHERE tenant_id=%s AND assessment_id=%s",
            (str(principal.tenant_id), assessment_id),
        ).fetchone()
    return (
        GapInquiryAdmission(status="none")
        if row is None
        else GapInquiryAdmission.model_validate_json(json.dumps(row[0]))
    )


def current_inquiry_admission(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
    principal: PrincipalContext,
    admission: GapInquiryAdmission,
) -> GapInquiryAdmission:
    """Enrich a read only; persisted admission remains the exact historical receipt."""
    current = {
        item.investigation_id: item
        for item in PostgresInvestigationStore(cast(Any, connect)).read_current(
            principal, tuple(q.investigation_id for q in admission.questions)
        )
    }
    return admission.model_copy(
        update={
            "questions": tuple(
                q.model_copy(update={"current": current[q.investigation_id]})
                for q in admission.questions
            )
        }
    )


def current_next_inquiry(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
    principal: PrincipalContext,
    released: ReleasedQuestionAnswer,
    assessment_id: str,
    accepted_inquiry_id: str | None = None,
    *,
    admission: GapInquiryAdmission | None = None,
) -> CurrentInquiry | None:
    proposal = (
        None if released.answer.goal_next is None else released.answer.goal_next.recommendation
    )
    if not isinstance(proposal, GoalNextQuestion) or proposal.purpose != "factual":
        return None
    identifier = proposal.reuse_investigation_id or accepted_inquiry_id
    if identifier is None:
        # New factual Next is canonically admitted with this exact assessment.
        # No search or semantic identity choice: use its existing admission record.
        admission = admission or read_inquiry_admission(connect, principal, assessment_id)
        identifier = next(
            (q.investigation_id for q in admission.questions if q.question == proposal.question),
            None,
        )
    if identifier is None:
        return None  # A genuinely unadmitted proposal has no canonical current record.
    return PostgresInvestigationStore(cast(Any, connect)).read_current(principal, (identifier,))[0]
