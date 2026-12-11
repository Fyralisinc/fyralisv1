"""CEO notifications retain native measurements and decision routes for all six presets."""

import csv
import io
import json
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_preset_runtime import _case_check
from fyralis.app.whatsapp_questions import _workspace_reply_text
from fyralis.app.whatsapp_workspace_outcomes import (
    WhatsAppWorkspaceOutcomeWorker,
    _staff_number,
    _staff_time,
)
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import RecordMeasurements, RecordMeasurementsResult
from fyralis.connectors.operations.workflow_records import (
    RecordProof,
    RecordVerification,
    evaluate_records,
)
from fyralis.execution import CompletionCheck, WorkWait
from fyralis.foundation import AccessLabel
from fyralis.tools import ToolInvocation, ToolRef, ToolResult
from tests.execution.test_runner import frame
from tests.tools.test_dispatch import NOW, P

CASES = json.loads(
    (Path(__file__).parents[1] / "fixtures/staff_taught_workflows/six_cases.json").read_text()
)


def staff_frame(tmp_path, case, status="completed"):
    kind = case["id"]
    preset = PRESETS[kind]
    label = AccessLabel(tenant_id=P.tenant_id)
    store = WorkArtifactService(
        {"records": (tmp_path, label)}, authorize=lambda principal, resource: principal == P
    )
    refs = {}
    for name, rows in case["fresh"].items():
        raw = io.StringIO(newline="")
        csv.writer(raw).writerows(rows)
        refs[name] = store.put(P, name, "records", name, raw.getvalue().encode(), "text/csv")
    primary, _, _, supplemental = preset.checks(refs)
    key = tuple(case["expected"]["key"])
    primary = _case_check(primary, key)
    measurements = RecordMeasurements(
        checks=(primary, *(_case_check(check, key) for check in supplemental))
    )
    measured = RecordMeasurementsResult(
        results=tuple(evaluate_records(store, P, check) for check in measurements.checks),
        complete=True,
    )
    # These are the same native contracts returned by measure/report/verify.
    report = refs[preset.sources[0]].model_copy(
        update={"resource_id": "reports", "artifact_id": "report.csv"}
    )
    verification = RecordVerification(request=primary, report=report)
    invocations = (
        ToolInvocation(
            command_id="measure",
            tool=ToolRef(tool_id="records.measure", version=1),
            arguments_json=measurements.model_dump_json(),
        ),
        ToolInvocation(
            command_id="verify",
            tool=ToolRef(tool_id="records.verify", version=1),
            arguments_json=verification.model_dump_json(),
        ),
    )
    results = (
        ToolResult(
            command_id="measure",
            tool=invocations[0].tool,
            status="completed",
            observed_at=NOW,
            access=label,
            data_json=measured.model_dump_json(),
        ),
        ToolResult(
            command_id="verify",
            tool=invocations[1].tool,
            status="completed",
            observed_at=NOW + timedelta(minutes=1),
            access=label,
            data_json=RecordProof(valid=True, complete=True, met=False).model_dump_json(),
        ),
    )
    original = frame(
        command_id="case-private-native-id",
        capability_id="jagadamba-staff:" + kind,
        capability_version=1,
    )
    return original.model_copy(
        update={
            "status": status,
            "results": results[:1] if status == "waiting" else results,
            "invocations": invocations[:1] if status == "waiting" else invocations,
            "verified_checks": {} if status == "waiting" else {"verified-case-report": "verify"},
            "wait": WorkWait(
                key="employee-reply",
                reason="external_event",
                question="Wait for the addressed employee's reply.",
                expires_at=NOW + timedelta(hours=1),
            )
            if status == "waiting"
            else None,
        }
    ), measured


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
@pytest.mark.parametrize("status", ["waiting", "completed"])
def test_all_six_outcomes_explain_real_native_measurements_and_workflow(tmp_path, case, status):
    current, measured = staff_frame(tmp_path, case, status)
    text = WhatsAppWorkspaceOutcomeWorker._text(current)
    # The native status response envelope uses the same staff renderer after
    # the full decision-review renderer retains its original priority.
    assert (
        _workspace_reply_text(
            {"operation": "work.read", "result": {"work": current.model_dump(mode="json")}}
        )
        == text
    )
    assert text.startswith(PRESETS[case["id"]].label)
    row = next(row for row in measured.results[0].rows if row.key == tuple(case["expected"]["key"]))
    assert " / ".join(row.key) in text
    assert _staff_number(row.value) in text
    if status == "completed":
        assert (
            "Report saved and checked against its source records at "
            + _staff_time(NOW + timedelta(minutes=1))
            in text
        )
    else:
        assert "Report saved and checked" not in text
        assert "Records checked at " + _staff_time(NOW) in text
        assert "report verification is not yet confirmed" in text
    assert "Check time is not the date of the source records." in text
    assert '/workspace work.read {"work_id": "case-private-native-id"}' in text
    assert "records.measure" not in text and "verified-case-report" not in text
    assert "Native assessment" not in text and "Confirmed operations" not in text
    assert "customer contacted" not in text and "dealer contacted" not in text
    assert "recipient delivered" not in text and "cash collected" not in text
    assert "promise confirmed" not in text
    if status == "waiting":
        assert text.count("Wait for the addressed employee's reply.") == 1
        assert "Staff response due by " in text
        assert "Your reply" not in text
        assert "Reply needed before " not in text
        assert _staff_time(current.wait.expires_at) in text
    else:
        assert "Investigation complete." in text
        assert "does not establish that the business exception is resolved" in text
    if case["id"] == "daily":
        assert "Cutoff: " + row.key[1] in text
        assert "exactly one opening-balance entry" in text
    if case["id"] == "orders":
        assert "original demand still unfulfilled" in text
    if case["id"] == "management":
        assert "positive current kWh per tonne" in text
        assert "no cost-rise threshold" in text
    if case["id"] == "lost_sales":
        assert "75% of the six-month average" in text
        assert "Six-month average: 84 tonnes" in text
        assert "or 63 tonnes" in text
        assert "later posted trading" in text


@pytest.mark.parametrize(
    "fault", ["invalidated-measure", "invalidated-verify", "unverified", "different-sources"]
)
def test_report_verification_is_never_inferred_from_completion(tmp_path, fault):
    current, _ = staff_frame(tmp_path, CASES[0])
    if fault.startswith("invalidated"):
        current = current.model_copy(
            update={"invalidated_commands": (fault.removeprefix("invalidated-"),)}
        )
    elif fault == "unverified":
        current = current.model_copy(update={"verified_checks": {}})
    else:
        invocation = current.invocations[-1]
        request = RecordVerification.model_validate_json(invocation.arguments_json)
        source = request.request.sources[0]
        changed = source.model_copy(
            update={"source": source.source.model_copy(update={"logical_revision": 2})}
        )
        request = request.model_copy(
            update={
                "request": request.request.model_copy(
                    update={"sources": (changed, *request.request.sources[1:])}
                )
            }
        )
        current = current.model_copy(
            update={
                "invocations": (
                    current.invocations[0],
                    invocation.model_copy(update={"arguments_json": request.model_dump_json()}),
                )
            }
        )
    text = WhatsAppWorkspaceOutcomeWorker._text(current)
    assert "Report saved and checked" not in text
    if fault != "invalidated-measure":
        assert "report verification is not yet confirmed" in text


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_retained_native_completion_receipts_verify_all_six_reports(tmp_path, case):
    current, _ = staff_frame(tmp_path, case)
    check = CompletionCheck(
        key="verified-case-report",
        description="Verify the saved report against its exact current originals.",
        tool=ToolRef(tool_id="records.verify", version=1),
        resource_ids=frozenset(),
        pointer="/valid",
        equals_json="true",
    )
    retained = current.model_copy(
        update={
            "request": current.request.model_copy(update={"checks": (check,)}),
            "verified_checks": {},
            "completion_commands": ("verify",),
        }
    )
    assert "Report saved and checked" in WhatsAppWorkspaceOutcomeWorker._text(retained)
    for changed in (
        retained.model_copy(update={"completion_commands": ()}),
        retained.model_copy(update={"invalidated_commands": ("verify",)}),
        retained.model_copy(update={"status": "failed"}),
    ):
        assert "Report saved and checked" not in WhatsAppWorkspaceOutcomeWorker._text(changed)


def test_actionable_decision_question_expiry_reply_and_full_review_are_preserved(tmp_path):
    current, _ = staff_frame(tmp_path, CASES[0], "waiting")
    question = "Review NPR 25000 and the proposed independent meter check. Approve or revise?"
    wait = WorkWait(
        key="ceo-choice",
        reason="human_decision",
        question=question,
        expires_at=NOW + timedelta(minutes=15),
    )
    current = current.model_copy(update={"wait": wait})
    text = WhatsAppWorkspaceOutcomeWorker._text(current)
    assert question in text and _staff_time(wait.expires_at) in text
    assert "Your reply or decision needed by " in text
    assert "Staff response due by " not in text
    assert "full evidence and proposed action" in text
    assert "/workspace work.control " in text
    command = json.loads(text.split("send /workspace work.control ")[1].splitlines()[0])
    assert command == {
        "work_id": current.request.command_id,
        "expected_version": current.version,
        "kind": "reply",
        "wait_key": "ceo-choice",
        "message": "YOUR REPLY",
    }
    assert "/workspace work.read" in text
    generic = frame().model_copy(
        update={
            "status": "waiting",
            "wait": wait.model_copy(
                update={"reason": "external_event", "question": "Wait for the bank update."}
            ),
        }
    )
    generic_text = WhatsAppWorkspaceOutcomeWorker._text(generic)
    assert "Work review · version 1: waiting." in generic_text
    assert "Wait for the bank update." in generic_text
    assert "Wait: ceo-choice; expires " + wait.expires_at.isoformat() in generic_text
    assert "Staff response due by " not in generic_text
    assert "Your reply or decision needed by " not in generic_text


def test_nonstaff_outcomes_keep_original_native_operations_checks_and_notes(tmp_path):
    current, _ = staff_frame(tmp_path, CASES[0])
    generic = current.model_copy(
        update={
            "request": current.request.model_copy(update={"capability_id": None}),
            "messages": ("Retain the independently verified source receipt.",),
        }
    )
    text = WhatsAppWorkspaceOutcomeWorker._text(generic)
    assert text.startswith("Work case-private-native-id · version 1: completed.")
    assert "Requested objective: " + generic.request.outcome in text
    assert "Confirmed operations: records.measure (measure), records.verify (verify)" in text
    assert "Verified checks: verified-case-report" in text
    assert "Latest native note: Retain the independently verified source receipt." in text


def test_oversized_decision_never_silently_truncates_question_or_review_route(tmp_path):
    current, _ = staff_frame(tmp_path, CASES[0], "waiting")
    # Native waits allow substantial questions. Preserve a complete route if the
    # combined evidence and question exceed the transport limit.
    wait = current.wait.model_copy(
        update={"reason": "human_decision", "question": "Evidence " * 1200}
    )
    text = WhatsAppWorkspaceOutcomeWorker._text(current.model_copy(update={"wait": wait}))
    assert len(text) <= 8192
    assert "Open the full review for all evidence, questions and required decisions." in text
    assert text.endswith('/workspace work.read {"work_id": "case-private-native-id"}')
