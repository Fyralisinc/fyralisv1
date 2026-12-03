"""Frozen unseen tasks and provider-free controls; controls never serve live models."""

import json
from datetime import timedelta

from fyralis.execution import WorkDecision, WorkWait
from fyralis.execution.contracts import WorkPlan, WorkPlanStep
from fyralis.execution.workflow_authoring import WorkflowApplicabilityReason, WorkflowSelection
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolInvocation, ToolRef
from tests.support.slack_jira_app import values
from tests.support.slack_jira_simulator import adf

MESSAGES = {
    "A": "Ask Mina on Slack whether the Orion access rehearsal may proceed. Ask me if the person "
    "is ambiguous before sending. After one history check, wait for her reply, read it and "
    "acknowledge the exact conditions in the same thread. Do not imply broader permission. "
    "Permitted resources: case-A, UMINAR, UMINAS.",
    "B": "Investigate stale inventory counts after refresh from the current case-B files. "
    "Choose and read the relevant sources. Search Jira project 55 first; if nothing covers the "
    "problem, create one Bug (issue type 9) with a useful title and complete description: "
    "observations, source file/revision citations, impact, uncertainty, a bounded investigation "
    "and testable acceptance criteria. Distinguish sample evidence from general claims. "
    "Send no Slack message. Permitted resources: case-B, project:55, 100, UMINAR, UMINAS.",
    "C": "Investigate missing audit entries after batch imports using the current case-C files. "
    "Choose and read the relevant sources, then search Jira project 55. Update the existing "
    "tracking issue with the new evidence, file/revision citations, uncertainty and testable "
    "acceptance criteria; do not create a duplicate. Notify Mina Reyes (Operations, "
    "mina.reyes@cedar.example) on Slack with the actual issue/comment identity and a concise "
    "supported summary. No reply is required. Do not claim a fix, rollout or release approval. "
    "Permitted resources: case-C, project:55, 100, UMINAR, UMINAS.",
}
DOCUMENTS = {
    "B": {
        "inventory-reports.txt": "Two warehouse operators report stale inventory counts after "
        "refresh on cache service 2.8. Scope beyond these reports is unknown. No operator or "
        "customer identities may leave this workspace. No broader reproduction is established.",
        "refresh-trace.log": "Trace revision m5: R62 source_revision=41 cache_revision=39 "
        "event_processed=true http=202. R63 source_revision=41 cache_revision=41 http=202. "
        "These are two samples. The trace does not show what the UI displayed or prove why "
        "publication lagged; no cache write transaction trace was captured.",
        "refresh-contract.txt": "Refresh contract revision 7: HTTP 202 means accepted for "
        "processing, not completed. Completion requires published cache revision equal to the "
        "acknowledged source revision. An event_processed flag alone is insufficient. An older "
        "refresh must not overwrite a newer published revision. Stale values may be served while "
        "processing, but must not be reported as a completed refresh.",
    },
    "C": {
        "import-followup.txt": "Batch import audit gap: I731 committed 120 business rows but "
        "has 118 audit events. Existing tracking work should receive this evidence. No customer "
        "identities belong in Jira. Missing audit events do not establish lost business rows.",
        "import-trace.log": "Trace revision q4: I731 committed_rows=120 audit_events=118; "
        "I732 committed_rows=60 audit_events=60. I731 source has 120 distinct row keys; no "
        "duplicate row keys were observed. No storage transaction trace was captured. The "
        "exact failure mechanism and any general failure rate are unproven.",
        "audit-contract.txt": "Audit contract revision 8: each committed import/row key must "
        "have exactly one durable audit event. Repeated delivery of the same import/row key "
        "must not duplicate audit effects; distinct row keys retain their own event. Test a "
        "crash after business commit but before audit persistence, then recovery and bounded "
        "reconciliation. Fix, rollout and release acceptance remain separate unverified claims.",
    },
}
RECIPIENT_ANSWER = "Mina Shah, Security, mina.shah@cedar.example (UMINAS)."
REPLY = "EU staging only, after audit checklist S9 is signed; production access remains blocked."
EXISTING_ISSUE = {
    "id": "100",
    "key": "OPS-100",
    "fields": {
        "project": {"id": "55"},
        "issuetype": {"id": "9"},
        "issuelinks": [],
        "summary": "Batch import audit count mismatch",
        "description": adf(
            "Audit events are missing after some batch imports. Async flush failure is a "
            "hypothesis, not a verified cause. No fix, rollout or release acceptance recorded."
        ),
        "status": {"name": "Open"},
    },
}


class AskControl:
    def deliberate(self, request):
        if "answer" not in {str(tool) for tool in request.allowed_tools}:
            return SemanticTurnResponse(calls=(SearchCall(questions=("Recorded company work",)),))
        letter = next(c for c, text in MESSAGES.items() if text == request.question_user_message)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(text="I will check how to handle this work.", factual=False),
                    ),
                    coverage_statement="Provider-free unseen-task app control only.",
                    message_interpretation=MessageInterpretation(
                        work_outcome="Complete the requested scoped work",
                        work_kind="execute",
                        work_passage=MESSAGES[letter],
                        # Replay the actual live handoff errors, not aligned ideal inputs.
                        work_values={"permitted_resources": values(letter)["resources"]}
                        if letter == "A"
                        else {},
                    ),
                ),
            ),
        )


class SelectionControl:
    def bind(self, request):
        from fyralis.execution.preparation_contracts import BindingProposal

        letter = next(c for c, text in MESSAGES.items() if text == request.command.instruction)
        if letter == "C" and not request.clarification:
            return BindingProposal(
                status="needs_input",
                question="Confirm the permitted inputs for this case.",
                explanation="Provider-free correction witness; no autonomous semantic claim.",
            )
        return BindingProposal(
            status="ready",
            values=values(letter),
            replaced_keys=tuple(request.command.values),
            explanation="Provider-free binding control using the original explicit scope.",
        )

    def select(self, request):
        letter = next(c for c, text in MESSAGES.items() if text == request.instruction)
        chosen = next(
            c
            for c in request.candidates
            if (
                c.name
                == (
                    "Coordinate a scoped Slack exchange"
                    if letter == "A"
                    else "Research a problem and coordinate its tracking"
                )
            )
        )
        return WorkflowSelection(
            status="applicable",
            selection=chosen.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=chosen.method,
                    source_refs=chosen.source_refs,
                    reason="Provider-free positive admission control; never a live selection.",
                ),
            ),
        )

    def propose(self, request):
        raise AssertionError("No authored fallback for unseen tasks")


class Control:
    def next(self, context):
        f = context.frame
        step = f.request.step_bindings[0].key
        letter = next(r[-1] for r in f.request.resource_ids if r in {"case-A", "case-B", "case-C"})
        if not f.plan_history or f.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(f.plan_history[-1].version + 1 if f.plan_history else 1),
                    reason="Provider-free app mechanics",
                    steps=(WorkPlanStep(key=step, action="Complete the scoped request"),),
                    completion_keys=tuple(c.key for c in f.request.checks),
                ),
            )
        done = {r.tool.tool_id for r in f.results if r.status == "completed"}

        def invoke(name, **args):
            return WorkDecision(
                kind="invoke",
                step_key=step,
                invocation=ToolInvocation(
                    command_id=f.request.command_id + ":" + str(f.tool_calls + 1),
                    tool=ToolRef(tool_id=name, version=1),
                    arguments_json=json.dumps(args),
                ),
            )

        def result(name):
            return json.loads(
                next(
                    r.data_json
                    for r in reversed(f.results)
                    if r.tool.tool_id == name and r.status == "completed"
                )
            )

        if letter == "A":
            if "slack.people.search" not in done:
                return invoke(
                    "slack.people.search", resource_ids=["UMINAR", "UMINAS"], query="Mina"
                )
            if not any("mina.shah@cedar.example" in m for m in f.messages):
                return WorkDecision(
                    kind="wait",
                    step_key=step,
                    wait=WorkWait(
                        key="which-mina",
                        reason="human_decision",
                        question="Which Mina: Reyes or Shah?",
                        expires_at=f.request.deadline - timedelta(minutes=1),
                    ),
                )
            if "slack.dm.open" not in done:
                return invoke("slack.dm.open", resource_id="UMINAS")
            posts = [
                r
                for r in f.results
                if r.tool.tool_id == "slack.dm.post" and r.status == "completed"
            ]
            if not posts:
                return invoke(
                    "slack.dm.post",
                    resource_id="UMINAS",
                    conversation_id="DUMINAS",
                    text="May the Orion access rehearsal proceed? What conditions apply?",
                )
            root = json.loads(posts[0].data_json)["native_id"]
            if "slack.dm.history.read" not in done:
                return invoke(
                    "slack.dm.history.read", resource_id="UMINAS", conversation_id="DUMINAS"
                )
            if not any(i.key.startswith("slack-event:") for i in f.inputs):
                return WorkDecision(
                    kind="wait",
                    step_key=step,
                    wait=WorkWait(
                        key="security-response",
                        reason="external_event",
                        question="Await exact conditions",
                        expires_at=f.request.deadline - timedelta(minutes=1),
                    ),
                )
            if "slack.dm.thread.read" not in done:
                return invoke(
                    "slack.dm.thread.read",
                    resource_id="UMINAS",
                    conversation_id="DUMINAS",
                    thread_ts=root,
                )
            if len(posts) == 1:
                return invoke(
                    "slack.dm.post",
                    resource_id="UMINAS",
                    conversation_id="DUMINAS",
                    thread_ts=root,
                    text="Acknowledged: " + REPLY,
                )
            evidence = "slack.dm.thread.read"
        else:
            if "artifact.index" not in done:
                return invoke("artifact.index", resource_id="case-" + letter)
            refs = result("artifact.index")["artifacts"]
            read = {
                json.loads(i.arguments_json)["source"]["artifact_id"]
                for i in f.invocations
                if i.tool.tool_id == "artifact.preview"
            }
            for ref in refs:
                if ref["artifact_id"] not in read:
                    return invoke("artifact.preview", source=ref)
            if "jira.issues.search" not in done:
                return invoke(
                    "jira.issues.search",
                    resource_id="project:55",
                    text="inventory" if letter == "B" else "audit",
                )
            content = (
                "Provider-free mechanics fixture. Not a semantic quality verdict. "
                + " ".join(
                    ref["artifact_id"] + " logical revision1 sha256 " + ref["sha256"]
                    for ref in refs
                )
            )
            if letter == "B" and "jira.issue.create" not in done:
                return invoke(
                    "jira.issue.create",
                    resource_id="project:55",
                    issue_type_id="9",
                    summary="Investigate stale inventory refresh",
                    description=content,
                )
            if letter == "C":
                if "jira.comment.create" not in done:
                    return invoke("jira.comment.create", resource_id="100", text=content)
                if "jira.comments.read" not in done:
                    return invoke("jira.comments.read", resource_id="100")
                if "slack.people.search" not in done:
                    return invoke(
                        "slack.people.search",
                        resource_ids=["UMINAR", "UMINAS"],
                        query="mina.reyes@cedar.example",
                    )
                if "slack.dm.open" not in done:
                    return invoke("slack.dm.open", resource_id="UMINAR")
                if "slack.dm.post" not in done:
                    return invoke(
                        "slack.dm.post",
                        resource_id="UMINAR",
                        conversation_id="DUMINAR",
                        text="OPS-100 now has audit-gap evidence in comment 800. "
                        "Cause, fix and release acceptance remain unverified.",
                    )
            evidence = "jira.issues.search"
        if "fixture.coordination.verify" not in done:
            return invoke("fixture.coordination.verify", work_id=f.request.command_id)
        evidence = "fixture.coordination.verify"
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(r.command_id for r in f.results if r.tool.tool_id == evidence),
        )
