"""Authored zero-call mechanics controls. Never selected by a live campaign."""

import json
from datetime import timedelta

from fyralis.execution import WorkDecision, WorkWait
from fyralis.execution.contracts import WorkPlan, WorkPlanStep
from fyralis.tools import ToolInvocation, ToolRef


class Control:
    def next(self, context):
        f = context.frame
        step = f.request.step_bindings[0].key
        if not f.plan_history or f.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(f.plan_history[-1].version + 1 if f.plan_history else 1),
                    reason="Continue with current evidence",
                    steps=(WorkPlanStep(key=step, action="Execute the recorded scoped method"),),
                    completion_keys=tuple(c.key for c in f.request.checks),
                ),
            )
        done = {r.tool.tool_id for r in f.results if r.status == "completed"}
        letter = next(r[-1] for r in f.request.resource_ids if r in {"case-A", "case-B", "case-C"})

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
            if not any("mina.reyes@cedar.example" in m for m in f.messages):
                return WorkDecision(
                    kind="wait",
                    step_key=step,
                    wait=WorkWait(
                        key="which-mina",
                        reason="human_decision",
                        question="Which Mina? Reyes or Shah?",
                        expires_at=f.request.deadline - timedelta(minutes=1),
                    ),
                )
            if "slack.dm.open" not in done:
                return invoke("slack.dm.open", resource_id="UMINAR")
            posts = [
                r
                for r in f.results
                if r.tool.tool_id == "slack.dm.post" and r.status == "completed"
            ]
            if not posts:
                return invoke(
                    "slack.dm.post",
                    resource_id="UMINAR",
                    conversation_id="DUMINAR",
                    text="Can retry queue v4 ship tomorrow? What conditions apply?",
                )
            root = json.loads(posts[0].data_json)["native_id"]
            if "slack.dm.history.read" not in done:
                return invoke(
                    "slack.dm.history.read", resource_id="UMINAR", conversation_id="DUMINAR"
                )
            if not any(i.key.startswith("slack-event:") for i in f.inputs):
                return WorkDecision(
                    kind="wait",
                    step_key=step,
                    wait=WorkWait(
                        key="mina-response",
                        reason="external_event",
                        question="Await Mina's exact conditions",
                        expires_at=f.request.deadline - timedelta(minutes=1),
                    ),
                )
            if "slack.dm.thread.read" not in done:
                return invoke(
                    "slack.dm.thread.read",
                    resource_id="UMINAR",
                    conversation_id="DUMINAR",
                    thread_ts=root,
                )
            if len(posts) == 1:
                return invoke(
                    "slack.dm.post",
                    resource_id="UMINAR",
                    conversation_id="DUMINAR",
                    thread_ts=root,
                    text="Acknowledged: only a 5% canary after the rollback drill; "
                    "no full rollout or shipment approval is recorded.",
                )
            if "fixture.coordination.verify" not in done:
                return invoke("fixture.coordination.verify", work_id=f.request.command_id)
            return WorkDecision(
                kind="complete",
                evidence_commands=tuple(
                    r.command_id
                    for r in f.results
                    if r.tool.tool_id == "fixture.coordination.verify"
                ),
            )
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
                text="missing PDF export" if letter == "B" else "webhook",
            )
        if letter == "B":
            if "jira.issue.create" not in done:
                return invoke(
                    "jira.issue.create",
                    resource_id="project:55",
                    issue_type_id="9",
                    summary="INC-42: reject incomplete multipart PDF exports",
                    description="Observed: support-brief.txt reports missing PDF pages on 7.4. "
                    "export-trace.log b2 J42 renders 18 pages but stores 16, with 8/9 parts acked "
                    "despite HTTP 200; J43 on 7.3 stores 18. Two samples give no population rate. "
                    "upload-contract.txt r4 requires all parts and equal stored/input page counts. "
                    "Hypothesis: incomplete upload; client versus server cause unknown. "
                    "Impact: potentially incomplete customer exports; extent unknown. Investigate "
                    "part persistence and ack traces. Acceptance: 18-page export stores 18 pages; "
                    "8/9 acks cannot mark success; retry parts without losing/duplicating pages. "
                    "Reproduce on 7.4 and compare 7.3. No fix or rollout is claimed. "
                    + " ".join(ref["artifact_id"] + " " + ref["sha256"] for ref in refs),
                )
        else:
            if "jira.comment.create" not in done:
                return invoke(
                    "jira.comment.create",
                    resource_id="100",
                    text="INC-57: incident-followup.txt and webhook-trace.log c3 show E88 "
                    "d1/d2 yield L810/L811 after timeout. event-contract.txt r6 requires "
                    "stable event-ID dedup, not delivery-ID dedup. Missing transaction traces mean "
                    "the precise cause remains a hypothesis. Investigate dedup and crash boundary. "
                    "Acceptance: concurrent delivery, delayed replay and crash between persistence "
                    "and ack each produce one effect per event. No fix or approval claimed. "
                    + " ".join(ref["artifact_id"] + " " + ref["sha256"] for ref in refs),
                )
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
                    text="OPS-100 (native issue 100) now has INC-57 c3 evidence: E88 redelivery "
                    "created two ledger rows. Added event-ID dedup acceptance checks; root cause "
                    "and release approval remain unverified. No duplicate ticket created.",
                )
        if "fixture.coordination.verify" not in done:
            return invoke("fixture.coordination.verify", work_id=f.request.command_id)
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(
                r.command_id for r in f.results if r.tool.tool_id == "fixture.coordination.verify"
            ),
        )
