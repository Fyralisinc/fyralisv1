"""Complete controlled mission, not authentic company or independent model evidence."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from fyralis.execution import WorkDecision
from tests.execution.test_runner import Script
from tests.support.alpen_work import CASE, AlpenWorkflow, P
from tests.tools.test_slack_work import slack as slack


def run(workflow, decisions):
    model = Script(decisions)
    workflow.work.runner.model = model
    frame = None
    for _ in decisions:
        frame = workflow.tick()
        assert frame.status != "needs_attention", frame.messages
    return frame


def invoke(workflow, tool, command, step, **arguments):
    return WorkDecision(
        kind="invoke",
        step_key=step,
        invocation=workflow.invocation(tool, command, **arguments),
    )


def test_complete_alpen_plan_wrong_report_correction_review_revision_repair_and_stop(
    connection_factory, tmp_path, slack
):
    remote, url = slack
    w = AlpenWorkflow(connection_factory, tmp_path / "packet", remote, url, Script([]))
    submitted = w.start()
    assert submitted.request.admission_id and submitted.request.planning_required
    original = submitted.request
    initial = run(
        w,
        [
            w.plan(1, "Obtain current execution evidence, prepare packet and request review"),
            invoke(w, "alpen.review.verify", "inspect", "inspect", resource_id=CASE),
            invoke(w, "slack.dm.open", "open-rohan", "request", resource_id="UROHAN"),
            invoke(
                w,
                "slack.dm.post",
                "ask-report",
                "request",
                resource_id="UROHAN",
                conversation_id="D123",
                text="Please send the F-77 R3 regression execution report.",
            ),
            w.wait("report-r3"),
        ],
    )
    assert initial.status == "waiting" and initial.plan_history
    expected = w.expect("ask-report", "UROHAN")
    wrong = w.reply(expected, "old-report", revision="R2")
    received = w.work.read(P, w.work_id)
    assert received.plan_needs_revision and received.status == "queued"
    assert w.verifier.verify(P, CASE).readiness == "unsatisfied"
    # A provider retry has no second wake and preserves the original budget.
    assert w.events.ingest(P, wrong).frame == received
    wrong_checked = run(
        w,
        [
            w.plan(2, "Rohan returned R2; request R3 without treating R2 acceptance as current"),
            invoke(w, "alpen.review.verify", "check-old", "inspect", resource_id=CASE),
            invoke(
                w,
                "slack.dm.post",
                "correct-report",
                "request",
                resource_id="UROHAN",
                conversation_id="D123",
                thread_ts=expected.thread_id,
                text="This report executed R2. F-77 currently requires the R3 regression run.",
            ),
            w.wait("corrected-report-r3"),
        ],
    )
    assert wrong_checked.status == "waiting"
    corrected_expectation = w.expect("correct-report", "UROHAN")
    w.reply(corrected_expectation, "current-report", revision="R3")
    after_report = run(
        w,
        [
            w.plan(3, "Current R3 execution arrived; assemble its exact source references"),
            invoke(
                w,
                "artifact.write",
                "packet-r3",
                "packet",
                resource_id="packet-workspace",
                path="review-packet.json",
                text=w.packet().model_dump_json(),
            ),
        ],
    )
    assert (
        "Finish the required earlier steps before this step: inspect" in after_report.messages[-1]
    )
    assert "packet" not in w.sources
    after_report = run(
        w,
        [
            invoke(w, "alpen.review.verify", "inspect-r3-current", "inspect", resource_id=CASE),
            invoke(
                w,
                "artifact.write",
                "packet-r3-after-current-inspection",
                "packet",
                resource_id="packet-workspace",
                path="review-packet.json",
                text=w.packet().model_dump_json(),
            ),
        ],
    )
    assert after_report.plan_needs_revision
    packet_r3 = w.sources["packet"]
    assert w.verifier.verify(P, CASE).readiness == "satisfied"
    reviewed = run(
        w,
        [
            w.plan(4, "The verified packet is ready; request the installed reviewer's disposition"),
            invoke(w, "alpen.review.verify", "inspect-r3-packet", "inspect", resource_id=CASE),
            invoke(w, "slack.dm.open", "open-reviewer", "review", resource_id="UOTHER"),
            invoke(
                w,
                "slack.dm.post",
                "handoff-r3",
                "review",
                resource_id="UOTHER",
                conversation_id="DOTHER",
                text="Review F-77 R3 packet " + str(packet_r3.evidence_id),
            ),
            w.wait("review-r3", "review"),
        ],
    )
    assert reviewed.status == "waiting" and w.verifier.verify(P, CASE).acceptance != "satisfied", (
        reviewed.messages[-8:]
    )
    review_expectation = w.expect("handoff-r3", "UOTHER")
    w.reply(review_expectation, "review-clarification-r3", disposition="changes_requested")
    assert w.verifier.verify(P, CASE).acceptance == "unsatisfied"
    run(
        w,
        [
            w.plan(5, "Reviewer requested clarification; answer before claiming acceptance"),
            invoke(
                w,
                "alpen.review.verify",
                "inspect-r3-review-correction",
                "inspect",
                resource_id=CASE,
            ),
            invoke(
                w,
                "slack.dm.post",
                "clarify-r3",
                "review",
                resource_id="UOTHER",
                conversation_id="DOTHER",
                thread_ts=review_expectation.thread_id,
                text="security_adequacy: not_assessed. Exact R3 packet: "
                + str(packet_r3.evidence_id),
            ),
            w.wait("review-r3-corrected", "review"),
        ],
    )
    w.reply(w.expect("clarify-r3", "UOTHER"), "review-accepted-r3", disposition="accepted")
    stable = run(
        w,
        [
            w.plan(6, "Verify the captured actual reviewer response before maintaining"),
            invoke(
                w, "alpen.review.verify", "inspect-r3-review-approval", "inspect", resource_id=CASE
            ),
            invoke(w, "alpen.review.verify", "accepted-r3", "verify", resource_id=CASE),
            WorkDecision(kind="complete", evidence_commands=("accepted-r3",)),
        ],
    )
    assert stable.status == "waiting" and stable.outcome.condition == "ready"
    assert w.verifier.verify(P, CASE).adequacy == "not_assessed"
    assert w.observe() == stable  # Stable polling creates no fresh evidence or extra contacts.
    calls_before_revision = stable.model_calls

    w.publish_finding("R4")
    changed = w.observe()
    assert changed.status == "queued" and changed.plan_needs_revision
    assert changed.invalidated_commands and changed.outcome.condition == "needs_work"
    assert w.verifier.verify(P, CASE).acceptance != "satisfied"
    revised = run(
        w,
        [
            w.plan(7, "Fix advanced to R4; old R3 report and acceptance are historical"),
            invoke(w, "alpen.review.verify", "inspect-r4-finding", "inspect", resource_id=CASE),
            invoke(
                w,
                "slack.dm.post",
                "ask-r4",
                "request",
                resource_id="UROHAN",
                conversation_id="D123",
                thread_ts=expected.thread_id,
                text="F-77 advanced to R4. Please provide its executed regression report.",
            ),
            w.wait("report-r4"),
        ],
    )
    assert revised.status == "waiting"
    w.reply(w.expect("ask-r4", "UROHAN"), "current-report-r4", revision="R4")
    old_sha = hashlib.sha256((w.root / "review-packet.json").read_bytes()).hexdigest()
    run(
        w,
        [
            w.plan(8, "R4 test evidence arrived; replace only the affected packet"),
            invoke(w, "alpen.review.verify", "inspect-r4-report", "inspect", resource_id=CASE),
            invoke(
                w,
                "artifact.write",
                "packet-r4",
                "packet",
                resource_id="packet-workspace",
                path="review-packet.json",
                text=w.packet().model_dump_json(),
                expected_sha256=old_sha,
            ),
        ],
    )
    packet_r4 = w.sources["packet"]
    assert packet_r4.evidence_id != packet_r3.evidence_id
    assert w.verifier.verify(P, CASE).readiness == "satisfied"
    run(
        w,
        [
            w.plan(9, "Request review of the replacement R4 packet"),
            invoke(w, "alpen.review.verify", "inspect-r4-packet", "inspect", resource_id=CASE),
            invoke(
                w,
                "slack.dm.post",
                "handoff-r4",
                "review",
                resource_id="UOTHER",
                conversation_id="DOTHER",
                thread_ts=review_expectation.thread_id,
                text="Review F-77 R4 replacement packet " + str(packet_r4.evidence_id),
            ),
            w.wait("review-r4", "review"),
        ],
    )
    last_expectation = w.expect("handoff-r4", "UOTHER")
    last_event = w.reply(last_expectation, "review-accepted-r4", disposition="accepted")
    repaired = run(
        w,
        [
            w.plan(10, "Verify actual R4 acceptance before continuing the mandate"),
            invoke(
                w, "alpen.review.verify", "inspect-r4-review-approval", "inspect", resource_id=CASE
            ),
            invoke(w, "alpen.review.verify", "accepted-r4", "verify", resource_id=CASE),
            WorkDecision(kind="complete", evidence_commands=("accepted-r4",)),
        ],
    )
    assert repaired.status == "waiting" and repaired.outcome.condition == "ready"
    assert repaired.request == original and repaired.model_calls > calls_before_revision
    assert len(repaired.plan_history) == 10 and repaired.model_calls <= original.max_model_calls
    assert w.ledger.get(P.tenant_id, packet_r3.evidence_id, P) == packet_r3
    assert json.loads(w.sources["finding"].candidate.content)["fix_revision"] == "R4"
    before_stop = len(remote["writes"])
    stopped = w.work.control_intent(
        P, w.work_id, command_id="stop-mandate", kind="cancel", message="Stop this mandate."
    )
    assert stopped.status == "cancelled"
    assert w.events.ingest(P, last_event).frame.status == "cancelled"
    assert w.work.tick(P, w.work_id).status == "cancelled"
    assert len(remote["writes"]) == before_stop
    w.source_allowed = False
    with pytest.raises(PermissionError):
        w.work.read(P, w.work_id)
    w.source_allowed = True
    assert w.work.read(P, w.work_id).status == "cancelled"
    if destination := os.environ.get("FYRALIS_COMPANY_WORK_RECEIPT"):
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        summary = {
            "basis": "controlled model decisions, localhost Slack, native PostgreSQL/Evidence",
            "request": original.model_dump(mode="json"),
            "final": {
                "status": stopped.status,
                "model_calls": stopped.model_calls,
                "tool_calls": stopped.tool_calls,
                "plan_versions": [plan.version for plan in stopped.plan_history],
                "condition": stopped.outcome.model_dump(mode="json"),
            },
            "verification": w.verifier.verify(P, CASE).model_dump(mode="json"),
            "confirmed_provider_writes": remote["writes"],
            "source_heads": {
                name: {
                    "evidence_id": str(evidence.evidence_id),
                    "digest": evidence.stable_payload_digest,
                    "author": evidence.candidate.author_locator,
                }
                for name, evidence in w.sources.items()
            },
            "steps": [
                {
                    "version": step["version"],
                    "status": step["status"],
                    "model_calls": step["model_calls"],
                    "tool_calls": step["tool_calls"],
                    "plans": len(step["plan_history"]),
                    "invalidated_commands": step["invalidated_commands"],
                }
                for step in w.timeline
            ],
            "not_qualified": [
                "authentic Alpen participants",
                "independent live model decisions",
                "provider freshness",
                "elapsed 48-hour operation",
                "security adequacy",
                "demonstration learning in this workflow",
                "CI execution in this workflow",
            ],
        }
        with path.open("x") as stream:
            json.dump(summary, stream, indent=2, sort_keys=True)
            stream.write("\n")
