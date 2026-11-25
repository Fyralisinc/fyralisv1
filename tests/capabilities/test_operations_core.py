"""Outcome/authority boundaries before operational persistence exists."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_inquiries import CapabilityRequestAssessment
from fyralis.semantic_loop.capability_operations import (
    AcceptanceInput,
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CapabilityRequestTerms,
    CommitmentInput,
    CreateCapabilityRequest,
    DeliveryReportInput,
    RequestAssessment,
    ResourceWindow,
    assessment_transition,
    new_request,
    resource_conflicts,
    transition,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation

AT = datetime(2026, 10, 23, 12, tzinfo=UTC)
CAP = CapabilityReference(capability_id="cement-dispatch", version=1)


def terms():
    return CapabilityRequestTerms(
        capability=CAP,
        provider_object_id=ObjectId("plant"),
        outcome="Deliver 120 tonnes of packaged cement",
        quantity=Decimal("120"),
        unit="tonne",
        destination="Customer gate A",
        specification="Grade 43, sealed bags",
        deliver_by=AT + timedelta(days=1),
        acceptance_criteria=("Weighbridge quantity", "Quality release"),
    )


def review(record, status="supported", run="review-1", version=1):
    return assessment_transition(
        record,
        RequestAssessment(
            learning_run_id=run,
            terms_version=record.terms_version,
            assessment=CapabilityRequestAssessment(
                capability=CapabilityReference(capability_id=CAP.capability_id, version=version),
                status=status,
                summary="Planner report supports the bounded request; no execution is established.",
                missing_conditions=() if status == "supported" else ("Unallocated stock",),
                observations=(
                    LearningObservation(entry_version_id="stock:1", quote="120 tonnes unallocated"),
                ),
            ),
        ),
    )


def requested():
    return new_request(
        "request-1",
        CreateCapabilityRequest(command_id="create", terms=terms()),
        actor=ObjectId("customer"),
        at=AT,
        evidence_id=EvidenceId("request-evidence"),
    )


def test_unknown_deadline_can_be_assessed_then_explicitly_corrected_before_commitment():
    record = new_request(
        "undated-request",
        CreateCapabilityRequest(
            command_id="undated", terms=terms().model_copy(update={"deliver_by": None})
        ),
        actor=ObjectId("customer"),
        at=AT,
        evidence_id=EvidenceId("undated-source"),
    )
    assert "not supplied" in record.terms.assessment_text()
    record = review(record)
    assert record.status == "needs_information"
    with pytest.raises(CapabilityRequestConflict, match="Confirm a delivery deadline"):
        act(record, "commit", commitment=commitment(record))
    record = act(record, "revise", terms=terms())
    assert record.assessment is None
    record = review(record)
    assert act(record, "commit", commitment=commitment(record)).status == "committed"


def command(record, action, **fields):
    return CapabilityOperationCommand(
        command_id=f"{action}-{record.version}",
        expected_version=record.version,
        action=action,
        **fields,
    )


def act(record, action, *, at=AT, current=True, collision=False, **fields):
    return transition(
        record,
        command(record, action, **fields),
        actor=ObjectId(
            {
                "commit": "planner",
                "start": "loader",
                "report": "loader",
                "accept": "customer-inspector",
            }.get(action, "planner")
        ),
        at=at,
        evidence_id=EvidenceId(f"{action}-evidence-{record.version}"),
        inputs_current=current,
        resource_collision=collision,
    )


def commitment(record, *, start=AT + timedelta(hours=2)):
    return CommitmentInput(
        assessment_run_id=record.assessment.learning_run_id,
        capability=record.assessment.assessment.capability,
        promised_by=AT + timedelta(hours=20),
        reservation_reference="Paper dispatch register, booking 31",
        inventory_evidence_ids=(EvidenceId("stock-paper-page-9"),),
        resources=(
            ResourceWindow(
                resource_object_id=ObjectId("loading-bay-1"),
                starts_at=start,
                ends_at=start + timedelta(hours=1),
            ),
        ),
    )


def committed():
    r = review(requested())
    return act(r, "commit", commitment=commitment(r))


def report(quantity="120", completed=True, **fields):
    return DeliveryReportInput(
        quantity=Decimal(quantity),
        unit="tonne",
        observed_at=AT + timedelta(hours=4),
        completed=completed,
        note="Weighbridge ticket 58 and dispatch register entry.",
        **fields,
    )


def acceptance(record, **changes):
    value = dict(
        report_evidence_id=record.report.evidence_id,
        confirmed_criteria=record.terms.acceptance_criteria,
        destination_confirmed=True,
        specification_confirmed=True,
        note="Ticket and grade release checked.",
    )
    return AcceptanceInput(**(value | changes))


def test_complete_request_needs_distinct_assessment_commitment_work_and_acceptance():
    r = requested()
    assert r.status == "requested"
    r = review(r)
    assert r.status == "ready" and r.commitment is None
    r = act(r, "commit", commitment=commitment(r))
    assert r.status == "committed" and r.report is None
    r = act(r, "start")
    r = act(r, "report", report=report("70", False), at=AT + timedelta(hours=5))
    assert r.status == "in_progress" and r.acceptance is None
    r = act(r, "report", report=report(), at=AT + timedelta(hours=5))
    assert r.status == "awaiting_acceptance"
    r = act(r, "accept", acceptance=acceptance(r), at=AT + timedelta(hours=6))
    assert r.status == "fulfilled" and r.acceptance.actor_object_id == ObjectId(
        "customer-inspector"
    )
    assert r.report.actor_object_id == ObjectId(
        "loader"
    ) and r.commitment.actor_object_id == ObjectId("planner")
    with pytest.raises(CapabilityRequestConflict, match="terminal"):
        act(r, "cancel", reason="Cannot undo actual delivery")


def test_missing_information_and_changed_inputs_require_supported_reassessment_and_reconfirmation():
    r = review(requested(), "unknown")
    assert r.status == "needs_information"
    with pytest.raises(CapabilityRequestConflict, match="Resolve"):
        act(r, "commit", commitment=commitment(r))
    r = review(r, run="after-planner-answer")
    r = act(r, "commit", commitment=commitment(r))
    with pytest.raises(CapabilityRequestConflict, match="reassess"):
        act(r, "start", current=False)
    r = review(r, run="updated-stock", version=2)
    assert r.status == "needs_reconfirmation"
    with pytest.raises(CapabilityRequestConflict, match="commitment"):
        act(r, "start")
    r = act(r, "commit", commitment=commitment(r))
    r = act(r, "start")
    assert r.status == "in_progress"


def test_resource_collision_then_alternative_booking_and_adjacent_windows():
    r = review(requested())
    first = commitment(r)
    with pytest.raises(CapabilityRequestConflict, match="already booked"):
        act(r, "commit", commitment=first, collision=True)
    other = commitment(r, start=first.resources[0].ends_at)
    assert not resource_conflicts(first.resources, other.resources)
    assert resource_conflicts(first.resources, first.resources)
    r = act(r, "commit", commitment=other)
    assert r.status == "committed"


def test_short_delivery_rejects_then_rework_completes_and_explicit_correction_is_historical():
    r = act(committed(), "start")
    r = act(r, "report", report=report("90"), at=AT + timedelta(hours=5))
    old = r.report
    with pytest.raises(CapabilityRequestConflict, match="short or late"):
        act(r, "accept", acceptance=acceptance(r), at=AT + timedelta(hours=5))
    r = act(r, "reject", reason="30 tonnes still missing")
    r = act(r, "report", report=report(), at=AT + timedelta(hours=5))
    with pytest.raises(CapabilityRequestConflict, match="explicitly correct"):
        act(r, "report", report=report("110"), at=AT + timedelta(hours=5))
    r = act(
        r,
        "report",
        report=report("110", corrects_evidence_id=r.report.evidence_id),
        at=AT + timedelta(hours=5),
    )
    assert old.evidence_id in r.evidence_ids and r.report.quantity == Decimal("110")
    r = act(r, "report", report=report(), at=AT + timedelta(hours=5))
    r = act(r, "accept", acceptance=acceptance(r), at=AT + timedelta(hours=6))
    assert r.status == "fulfilled"


def test_late_delivery_can_be_recorded_but_not_silently_accepted():
    r = act(committed(), "start")
    late = report().model_copy(update={"observed_at": AT + timedelta(days=2)})
    r = act(r, "report", report=late, at=AT + timedelta(days=2))
    with pytest.raises(CapabilityRequestConflict, match="short or late"):
        act(r, "accept", acceptance=acceptance(r), at=AT + timedelta(days=2))
    r = act(r, "fail", reason="Missed the agreed delivery deadline", at=AT + timedelta(days=2))
    assert r.report.quantity == Decimal("120") and r.status == "failed"


def test_exact_acceptance_and_stale_commands_can_be_corrected():
    r = act(committed(), "start")
    r = act(r, "report", report=report(), at=AT + timedelta(hours=5))
    for wrong in [
        acceptance(r, destination_confirmed=False),
        acceptance(r, confirmed_criteria=("Quality release",)),
        acceptance(r, report_evidence_id=EvidenceId("old-report")),
    ]:
        with pytest.raises(CapabilityRequestConflict):
            act(r, "accept", acceptance=wrong, at=AT + timedelta(hours=5))
    stale = command(r, "accept", acceptance=acceptance(r)).model_copy(
        update={"expected_version": r.version - 1}
    )
    with pytest.raises(CapabilityRequestConflict, match="reload"):
        transition(
            r,
            stale,
            actor=ObjectId("inspector"),
            at=AT + timedelta(hours=5),
            evidence_id=EvidenceId("accept"),
        )
    assert (
        act(r, "accept", acceptance=acceptance(r), at=AT + timedelta(hours=5)).status == "fulfilled"
    )


def test_revise_before_commit_invalidates_assessment_but_cannot_rewrite_accepted_terms():
    r = review(requested())
    new = r.terms.model_copy(update={"quantity": Decimal("130")})
    r = act(r, "revise", terms=new)
    assert r.assessment is None and r.terms_version == 2
    r = review(r)
    r = act(r, "commit", commitment=commitment(r))
    with pytest.raises(CapabilityRequestConflict, match="immutable"):
        act(r, "revise", terms=terms())
    r = act(r, "start")
    r = act(r, "report", report=report("40", False), at=AT + timedelta(hours=5))
    r = act(r, "cancel", reason="Customer cancelled remaining work", at=AT + timedelta(hours=5))
    assert r.report.quantity == Decimal("40") and r.status == "cancelled"


@pytest.mark.parametrize(
    "change",
    [
        {"quantity": Decimal("0")},
        {"deliver_by": datetime(2026, 10, 25)},
        {"unit": " "},
        {"acceptance_criteria": ("same", "same")},
    ],
)
def test_underspecified_or_incoherent_terms_require_explicit_correction(change):
    with pytest.raises(ValidationError):
        CapabilityRequestTerms(**(terms().model_dump() | change))
    assert requested().terms.quantity == Decimal("120")


def test_paper_information_appends_without_asserting_readiness_and_bad_dates_are_correctable():
    from fyralis.semantic_loop.capability_operations import CapabilityNoteInput

    record = requested()
    with pytest.raises(CapabilityRequestConflict, match="future"):
        act(
            record,
            "note",
            note=CapabilityNoteInput(
                text="Planner reported stock",
                reference="Paper book page 12",
                observed_at=AT + timedelta(hours=1),
            ),
        )
    updated = act(
        record,
        "note",
        note=CapabilityNoteInput(
            text="Planner reported stock", reference="Paper book page 12", observed_at=AT
        ),
    )
    assert updated.status == "requested" and updated.assessment is None
    assert len(updated.evidence_ids) == len(record.evidence_ids) + 1
    with pytest.raises(CapabilityRequestConflict, match="future"):
        act(updated, "revise", terms=terms().model_copy(update={"deliver_by": AT}))
    corrected = act(updated, "revise", terms=terms())
    assert corrected.terms_version == 2


@pytest.mark.parametrize("action", ["reject", "fail", "cancel"])
def test_blank_exception_reasons_must_be_corrected(action):
    with pytest.raises(ValidationError, match="Describe the reason"):
        command(requested(), action, reason="   ")
    assert command(requested(), action, reason="Dispatch book confirms the disruption").reason


def test_blank_acceptance_note_must_be_corrected():
    payload = dict(
        report_evidence_id="r",
        confirmed_criteria=("c",),
        destination_confirmed=True,
        specification_confirmed=True,
    )
    with pytest.raises(ValidationError, match="meaningful human note"):
        AcceptanceInput(**payload, note="  ")
    assert AcceptanceInput(**payload, note="Checked the actual delivery ticket").note


def test_delivery_at_promised_instant_can_be_accepted():
    record = act(committed(), "start")
    promised = record.commitment.promised_by
    delivery = report().model_copy(update={"observed_at": promised})
    record = act(record, "report", report=delivery, at=promised)
    accepted = act(record, "accept", acceptance=acceptance(record), at=promised)
    assert accepted.status == "fulfilled"
    assert accepted.acceptance.report_evidence_id == record.report.evidence_id
