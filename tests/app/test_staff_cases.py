"""Scheduler regression with a real upload, source authority, Work host, and case journal."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.staff_cases import StaffCaseReplyReview, StaffCaseService, StaffCaseSubscription
from fyralis.app.staff_question_work import SEND, SendQuestion, SentQuestion
from fyralis.connectors.operations.workflow_records import RecordCheck, RecordSource
from fyralis.execution import CapabilityBindingRef
from fyralis.foundation import FrozenClock
from fyralis.tools import ToolInvocation, ToolRef, ToolRejected
from tests.support.staff_workflow_host import mount_staff_workflow_host


def test_case_reversal_after_unknown_uses_same_subject_and_repairs_interrupted_issue(
    connection_factory, tmp_path, monkeypatch
):
    clock = FrozenClock(datetime.now(UTC))
    pilot = mount_staff_workflow_host(
        connection_factory,
        tmp_path,
        clock=clock,
        ask_model=object(),
        work_model=object(),
        author_model=object(),
        sources=("original-terms", "posted-movements"),
        staff=("staff-a",),
    )
    p = pilot.principals[pilot.owner]
    terms = pilot.source("original-terms", "positions", [{"id": "A", "due": 120, "ccy": "NPR"}])
    movements = pilot.source("posted-movements", "actual", [{"id": "A", "paid": 0, "ccy": "NPR"}])

    def post(rows, revision):
        return pilot.source(
            "posted-movements",
            "actual",
            [{"id": k, "paid": v, "ccy": "NPR"} for k, v in rows],
            revision,
        )

    rule = RecordCheck(
        sources=(
            RecordSource(source=terms, keys=("id",), value="due", unit="ccy"),
            RecordSource(source=movements, keys=("id",), value="paid", unit="ccy"),
        ),
        operation="difference",
        comparison="gt",
        threshold="0",
    )
    opening = rule.model_copy(update={"threshold": "100"})
    settlement = rule.model_copy(update={"comparison": "le"})
    spec = StaffCaseSubscription(
        authoring_id="taught",
        opening=opening,
        settlement=settlement,
        key_slots={"record": 0},
        source_slots={"revision": {"check": "settlement", "index": 1, "field": "logical_revision"}},
        ends_at=clock.now() + timedelta(days=1),
        progress_source=1,
        text_slots={"description": "Please check {key_0} for {value} NPR"},
        max_cases=1,
        max_runs=2,
    )
    method = CapabilityBindingRef(
        capability_id="published", capability_version=2, binding_version=3
    )
    frame = SimpleNamespace(
        phase="reusable",
        method=method,
        command=SimpleNamespace(instruction="use the taught procedure", outcome="verified result"),
        draft=None,
    )
    binding = SimpleNamespace(
        preparation=SimpleNamespace(
            slots=[
                SimpleNamespace(key=name, required=True)
                for name in ("record", "revision", "description")
            ],
        )
    )
    service = pilot.work.staff_cases
    # The separate signed Ask collections proof supplies real publication and Work issuance.
    # Force an interruption between issue and acknowledgment at those two boundaries.
    monkeypatch.setattr(service.authoring.store, "read", lambda actor, name: frame)
    monkeypatch.setattr(pilot.work.execution, "read", lambda *args: binding)
    issued = {}

    def prepare(actor, command):
        assert actor == p and command.selection == method
        issued.setdefault(command.command_id, command)
        assert issued[command.command_id] == command
        return SimpleNamespace(
            request=SimpleNamespace(
                capability_id=method.capability_id,
                capability_version=method.capability_version,
                execution_binding_version=method.binding_version,
                command_id=command.command_id,
            )
        )

    receipts = []
    monkeypatch.setattr(pilot.work.work, "prepare_command", prepare)
    monkeypatch.setattr(
        pilot.work.work,
        "read",
        lambda actor, work: SimpleNamespace(status="completed", results=tuple(receipts)),
    )
    sid = "monitor"
    assert service.subscribe(p, sid, spec, expected_method=method) == method
    with pytest.raises(PermissionError):
        service.subscribe(
            p, "wrong-pin", spec, expected_method=method.model_copy(update={"binding_version": 4})
        )
    (reserved,) = service._reserve(p, sid)
    assert not service.cases(p, sid)[0].work_ids
    prepare(
        p, reserved
    )  # Mimic death after native Work committed and before the journal recorded its receipt.
    service = StaffCaseService(pilot.work, service.authoring)
    service.poll(p)
    (first,) = service.cases(p, sid)
    assert first.status == "open" and first.value == "120"
    assert first.work_ids == (reserved.command_id,) and len(issued) == 1
    assert reserved.values == {
        "record": "A",
        "revision": 1,
        "description": "Please check A for 120 NPR",
    }
    outbound = SendQuestion(case_id=first.case_id, recipient="staff-a", question="What quantity?")
    invocation = ToolInvocation(
        tool=SEND, command_id="ask", arguments_json=outbound.model_dump_json()
    )
    with pytest.raises(ToolRejected, match="exact business case"):
        service.validate_write(
            p,
            prepare(p, reserved),
            invocation.model_copy(
                update={
                    "arguments_json": outbound.model_copy(
                        update={"case_id": "unrelated"}
                    ).model_dump_json()
                }
            ),
        )
    receipt = pilot.work.dispatcher.invoke(p, invocation)
    assert receipt.status == "completed", receipt.feedback
    receipts.append(receipt)
    question_id = SentQuestion.model_validate_json(receipt.data_json).native_id
    employee = pilot.principals["staff-a"]
    pilot.mailbox.reply(employee, question_id, "original", "I expect 80.")
    original = StaffCaseReplyReview(
        question_id=question_id,
        message_id="original",
        amount="80",
        due_at=clock.now() + timedelta(hours=12),
    )
    observed = service.review_reply(p, sid, first.case_id, original)
    assert (observed.progress.status, observed.progress.baseline, observed.progress.unit) == (
        "pending",
        "0",
        "NPR",
    )
    service.poll(p)
    assert len(issued) == 1
    post((("A", 50),), 1)
    service.poll(p)
    (partial,) = service.cases(p, sid)
    assert partial.status == "open" and partial.value == "70"
    assert (partial.progress.status, partial.progress.posted) == ("partial", "50")
    pilot.mailbox.reply(employee, question_id, "correction", "The promise was 40.")
    correction = original.model_copy(update={"message_id": "correction", "amount": "40"})
    reviewed = service.review_reply(p, sid, first.case_id, correction)
    assert reviewed.status == "open" and reviewed.progress.status == "kept"
    assert (reviewed.progress.baseline, reviewed.progress.posted) == ("0", "50")
    assert service.subscribe(p, sid, spec, expected_method=method) == method
    post((("A", 120),), 2)
    write = ToolInvocation(
        tool=ToolRef(tool_id="records.report", version=1), command_id="write", arguments_json="{}"
    )
    with pytest.raises(ToolRejected, match="no longer"):
        service.validate_write(p, prepare(p, reserved), write)
    service.poll(p)
    (closed,) = service.cases(p, sid)
    assert closed.status == "verified" and closed.due_at is None and closed.sources[1].evidence_id
    post((("B", 40),), 3)
    service.poll(p)
    uncertain = service.cases(p, sid)[0]
    assert uncertain.status == "unknown" and uncertain.progress.status == "unknown"
    assert uncertain.progress.posted is None
    post((("A", 60),), 4)
    service.poll(p)
    (reopened,) = service.cases(p, sid)
    assert (
        reopened.case_id == first.case_id and reopened.status == "open" and reopened.value == "60"
    )
    assert len(issued) == 2 and len(reopened.work_ids) == 2
    assert issued[reopened.work_ids[-1]].values["revision"] == 5
    service.pause(p, sid)
    with pytest.raises(ToolRejected):
        service.validate_write(p, prepare(p, issued[reopened.work_ids[-1]]), write)
