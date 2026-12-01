"""Reviewed normal host: native outbound request, durable reply intake, resumed Work."""

import json
from datetime import timedelta

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep, WorkWait
from fyralis.execution.preparation_contracts import AskPreparationContext, PreparationCommand
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectPublicationFence
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import ToolConnection, ToolGrant, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import ProposalWorkModel
from tests.execution.test_workflow_authoring_service import command
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.slack_jira_simulator import company


def reply_draft(request):
    names = {
        key: ToolRef(tool_id=tool, version=1).model_dump()
        for key, tool in (
            ("open", "slack.dm.open"),
            ("send", "slack.dm.post"),
            ("read", "slack.dm.thread.read"),
        )
    }
    scope = {"slot": "recipient"}
    return WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": request.draft_id,
                "name": "Request and record missing evidence",
                "provider_object_id": request.provider_object_id,
                "outcome": {
                    "description": "Record the actual response to one native request",
                    "outputs": ["Confirmed request and original reply"],
                },
                "context": {
                    "applicability": ["One recipient, one thread, finite wait"],
                    "sources": [
                        {"reference": e.reference, "kind": "instruction", "revision": e.revision}
                        for e in request.examples
                    ],
                },
                "method": {
                    "steps": [
                        {
                            "key": key,
                            "action": key,
                            "tools": [tool],
                            "depends_on": []
                            if key == "open"
                            else ["open"]
                            if key == "send"
                            else ["send"],
                        }
                        for key, tool in names.items()
                    ],
                    "rules": [
                        {
                            "key": "native",
                            "description": "Record native thread custody",
                            "enforcement": "check",
                            "target": "native",
                            "explanation": "Does not approve the reply's business proposal",
                        }
                    ],
                },
                "checks": {
                    "coverage": [
                        {
                            "rule_key": "native",
                            "check_key": "native",
                            "profile_id": "native-thread-page",
                        }
                    ]
                },
                "limits": {
                    "scope": "One scoped direct recipient",
                    "effects": ["read", "write"],
                    "stop_conditions": ["Missing authority or finite wait ended"],
                },
                "preparation": {
                    "slots": [
                        {"key": "recipient", "type": "reference", "reference_kind": "slack_user"}
                    ],
                    "resources": [scope],
                    "checks": [
                        {
                            "key": "native",
                            "description": "Read the complete response page",
                            "tool": names["read"],
                            "pointer": "/complete",
                            "expected": {"kind": "literal", "value": True},
                            "resources": [scope],
                        }
                    ],
                    "slot_arguments": [
                        {
                            "target_step": key,
                            "target_tool": tool,
                            "argument_pointer": "/resource_id",
                            "source": {"kind": "slot", "slot": "recipient", "field": "native_id"},
                        }
                        for key, tool in names.items()
                    ]
                    + [
                        {
                            "target_step": "send",
                            "target_tool": names["send"],
                            "argument_pointer": "/text",
                            "source": {
                                "kind": "literal",
                                "value": "Please supply the missing evidence.",
                            },
                        }
                    ],
                    "handoffs": [
                        {
                            "source_step": "open",
                            "target_step": key,
                            "source_tool": names["open"],
                            "target_tool": names[key],
                            "output_pointer": "/conversation_id",
                            "argument_pointer": "/conversation_id",
                        }
                        for key in ("send", "read")
                    ]
                    + [
                        {
                            "source_step": "send",
                            "target_step": "read",
                            "source_tool": names["send"],
                            "target_tool": names["read"],
                            "output_pointer": "/native_id",
                            "argument_pointer": "/thread_ts",
                        }
                    ],
                },
            }
        )
    )


class Proposal:
    def select(self, request):
        return WorkflowSelection(status="no_applicable_method")

    def propose(self, request):
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=reply_draft(request),
            explanation="Authored native mechanics proposal",
        )


class ReplyModel:
    def next(self, context):
        f = context.frame
        if not f.plan_history or f.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(f.plan_history[-1].version + 1 if f.plan_history else 1),
                    reason="Follow the reviewed request and inspect the native response",
                    steps=tuple(
                        WorkPlanStep(key=s.key, action=s.local_step_key)
                        for s in f.request.step_bindings
                    ),
                    completion_keys=("native",),
                ),
            )
        if any(
            r.tool.tool_id == "slack.dm.post" and r.status == "completed" for r in f.results
        ) and not any(i.key.startswith("provider-reply:") for i in f.inputs):
            return WorkDecision(
                kind="wait",
                step_key=next(s.key for s in f.request.step_bindings if s.local_step_key == "read"),
                wait=WorkWait(
                    key="missing-evidence",
                    reason="external_event",
                    question="Wait for the requested original evidence",
                    expires_at=f.request.deadline,
                ),
            )
        # Reuse the normal typed argument/handoff controller while keeping host-only
        # polling receipts outside the model's executable step accounting.
        bound = f.model_copy(
            update={"results": tuple(r for r in f.results if r.command_id in f.invocation_steps)}
        )
        return ProposalWorkModel(None).next(context.model_copy(update={"frame": bound}))


def test_reviewed_reply_intake_restart_budget_correlation_and_completion(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    local = tmp_path / "local"
    local.mkdir()
    runtime, _original, p, _, seed, _ = installed_company(
        connection_factory, local, tenant, instant
    )
    source = runtime.evidence.get(tenant, seed.sources[0], p)
    name = seed.actor.canonical_name
    start = source.candidate.content.index(name)
    tools = tuple(
        ToolRef(tool_id=n, version=1)
        for n in ("slack.dm.open", "slack.dm.post", "slack.dm.thread.read")
    )
    profile = TrustedVerificationProfile(
        profile_id="native-thread-page",
        tool=tools[-1],
        pointer="/complete",
        semantics="One complete native read page, not business acceptance",
    )
    clock = FrozenClock(instant)
    manager = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda actor, t: actor == p and t == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    manager.put_connection(
        p,
        ToolConnection(
            connection_id="reply-slack",
            tenant_id=tenant,
            provider="slack",
            actor_id="UACTOR",
            generation=1,
        ),
    )
    monkeypatch.setenv("FYRALIS_REPLY_SIMULATOR", "simulator-only")
    simulator = tmp_path / "simulator"
    simulator.mkdir()
    with company(simulator, timestamp_seconds=int(instant.timestamp())) as (state, url):
        authoring = WorkflowAuthoringPolicy(
            policy_id="reply-methods",
            version=1,
            provider_object_id=str(seed.company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(p.principal_id),
                    actor_object_id=str(seed.actor.object_id),
                    rights=("author", "use"),
                ),
            ),
            tools=tools,
            resource_ids=frozenset({"UMINAR"}),
            profiles=(profile,),
            expires_at=instant + timedelta(hours=1),
        )
        config = LocalWorkConfig.model_validate_json(
            canonical_json(
                {
                    "policy_id": "finite-reply-host",
                    "policy_version": 1,
                    "workspaces": [
                        {"resource_id": "company-files", "root": str(local / "workspace")}
                    ],
                    "tools": [r.model_dump() for r in tools],
                    "workflow_authoring": authoring.model_dump(mode="json"),
                    "references": [
                        {
                            "key": "recipient",
                            "native_kind": "slack_user",
                            "native_id": "UMINAR",
                            "canonical_id": str(seed.actor.object_id),
                            "evidence_id": str(source.evidence_id),
                            "payload_digest": source.stable_payload_digest,
                            "mention": {"text": name, "start": start, "end": start + len(name)},
                        }
                    ],
                    "operational_accounts": [
                        {
                            "provider": "slack",
                            "mode": "simulator",
                            "connection_id": "reply-slack",
                            "actor_id": "UACTOR",
                            "generation": 1,
                            "base_url": url,
                            "credential": {"variable_name": "FYRALIS_REPLY_SIMULATOR"},
                            "resource_labels": {"UMINAR": []},
                        }
                    ],
                    "reply_poll_seconds": 30,
                    "max_model_calls": 12,
                    "max_tool_calls": 8,
                    "deadline": (instant + timedelta(hours=1)).isoformat(),
                }
            )
        )
        policy = GoalHostPolicy(
            principal=p,
            actor_object_id=seed.actor.object_id,
            capability_provider_object_id=seed.company.object_id,
        )

        def reopen():
            reviewed = ReviewedCompanyWork(
                connection_factory,
                config,
                policy,
                ReplyModel(),
                clock=clock,
                workflow_authoring_model=Proposal(),
            )
            current = compose_runtime(
                connection_factory,
                NoSemanticCalls(),
                clock=clock,
                company_work_installation=reviewed.installation,
                demonstration_authorizer=reviewed.demonstration_authorizer,
            )
            reviewed.bind(current)
            return reviewed.installation, current.workflow_authoring

        host, teaching = reopen()
        assert not state["calls"] and host.reply_intake is not None
        for ref in tools:
            manager.put_grant(
                p,
                ToolGrant(
                    grant_id="reply:" + ref.tool_id,
                    issuer_id=str(p.principal_id),
                    tenant_id=tenant,
                    principal_id=p.principal_id,
                    tool=ref,
                    connection_id="reply-slack",
                    connection_generation=1,
                    effect="read" if ref == tools[-1] else "write",
                    resource_ids=frozenset({"UMINAR"}),
                    valid_until=config.deadline,
                ),
                expected=manager.grant(p, ref),
            )
        saved = teaching.begin(
            p,
            PreparationCommand(
                command_id="reply-request",
                instruction="Request and record the missing evidence from the recipient.",
                outcome="Record the actual response to one native request",
                context=AskPreparationContext(question_run_id="reply-request"),
                values={"recipient": "UMINAR"},
            ),
        )
        for i in range(3):
            if saved["phase"] == "review":
                break
            saved = teaching.command(
                p, saved["authoring_id"], command(saved, "advance:" + str(i), "advance")
            )
        assert saved["phase"] == "review", saved
        saved = teaching.command(
            p, saved["authoring_id"], command(saved, "approve", "approve_trial")
        )
        work_id = saved["trial_work_id"]
        for _ in range(5):
            waiting = host.work.tick(p, work_id)
            if waiting.status == "waiting":
                break
        assert waiting.status == "waiting" and len(state["writes"]) == 2, waiting.model_dump_json()
        post = next(r for r in waiting.results if r.tool == tools[1])
        record = json.loads(post.data_json)
        root = record["native_id"]
        host, _ = reopen()
        original_grant = manager.grant(p, tools[-1])
        revoked_grant = original_grant.model_copy(update={"revoked": True})
        manager.put_grant(p, revoked_grant, expected=original_grant)
        calls = len(state["calls"])
        host.reply_intake.poll(p, work_id)
        assert len(state["calls"]) == calls
        assert host.work.read(p, work_id).tool_calls == waiting.tool_calls
        manager.put_grant(p, original_grant, expected=revoked_grant)
        host.reply_intake.poll(p, work_id)
        first = host.work.read(p, work_id)
        assert first.status == "waiting" and first.tool_calls == waiting.tool_calls + 1
        calls = len(state["calls"])
        host, _ = reopen()
        host.reply_intake.poll(p, work_id)
        assert len(state["calls"]) == calls
        clock._instant = instant + timedelta(seconds=40)
        wrong = str(int(instant.timestamp()) + 1) + ".000002"
        right = str(int(instant.timestamp()) + 2) + ".000003"
        state["messages"][wrong] = {
            "ts": wrong,
            "user": "UMINAS",
            "channel": record["conversation_id"],
            "thread_ts": root,
            "text": "Wrong person: ship everything",
        }
        host.reply_intake.poll(p, work_id)
        assert host.work.read(p, work_id).status == "waiting"
        clock._instant = instant + timedelta(seconds=80)
        state["messages"][right] = {
            "ts": right,
            "user": "UMINAR",
            "channel": record["conversation_id"],
            "thread_ts": root,
            "text": "Actual bounded evidence; no approval",
        }
        host, _ = reopen()
        worker = host.worker(principal=lambda t, a: p if a == p.principal_id else None)
        for _ in range(5):
            worker.run_once()
            done = host.work.read(p, work_id)
            if done.status == "completed":
                break
        assert done.status == "completed", done.model_dump_json()
        replies = [i for i in done.inputs if i.key.startswith("provider-reply:")]
        assert (
            len(replies) == 1
            and right in replies[0].content_json
            and wrong not in replies[0].content_json
        )
        assert len(state["writes"]) == 2 and done.tool_calls <= done.request.max_tool_calls
        count = len(state["calls"])
        host.reply_intake.poll(p, work_id)
        assert len(state["calls"]) == count
        version = done.version
        delivery = host.reply_intake.events.replay(p, "reply-slack", right)
        assert delivery.status == "delivered" and host.work.read(p, work_id).version == version
