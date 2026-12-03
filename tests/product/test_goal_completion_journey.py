"""Retained legacy recovery: one Work -> two people -> native approval -> verification.

The semantic/Work models below are explicit provider-free controls, not autonomous
model qualification. Slack/Jira are a stateful loopback simulator.
"""

import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.app.decision_http import DecisionHttpApp
from fyralis.app.decisions import DecisionCommitRequest, DecisionService
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.app.goal_work import ASSESS, READ, VERIFY
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep, WorkRecordList, WorkWait
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind, ObjectPublicationFence, ObjectRegistry
from fyralis.product.goals import ProductGoalApiHttpApp
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    AuthorityBinding,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_gap import GoalGapAnswerDetails, GoalGapCondition
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolConnection, ToolGrant, ToolInvocation, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from scripts.serve_company_preview import compose_company_profile
from tests.execution.test_modular_company_preparation import installed_company
from tests.retrieval.conftest import register_object
from tests.support.slack_jira_simulator import company


def ref(name):
    return ToolRef(tool_id=name, version=1)


TOOLS = (
    READ,
    ASSESS,
    VERIFY,
    *(
        ref(n)
        for n in (
            "slack.dm.open",
            "slack.dm.post",
            "slack.dm.thread.read",
            "artifact.write_text",
            "artifact.head",
            "jira.comment.create",
            "jira.comments.read",
        )
    ),
)


class SemanticControl:
    """Answers only from issued records; no paid or external model transport exists."""

    def deliberate(self, request):
        if request.allow_goal_gap:
            marker = "Native admitted completion basis (acceptance terms, never a grant):\n"
            basis, _ = json.JSONDecoder().raw_decode(
                request.context.trigger.question.split(marker, 1)[1]
            )
            assert any(
                basis["basis"]["desired_state"] in e.content
                for e in request.context.visible_evidence
            ), "Original acceptance terms must be issued before optional Work reports"
            assert (
                "goal.verify checks this assessment afterwards" in request.context.trigger.question
            )
            assert (
                "Work-authored plans and reports cannot add acceptance terms"
                in request.context.trigger.question
            )
            # Inspect the initial issuance, before a scripted Search can rescue a
            # missing handoff. Originals must reach the ordinary Goal reasoner.
            issued = []
            for e in request.context.visible_evidence:
                try:
                    issued.append(json.loads(e.content))
                except ValueError:
                    continue
            replies = {v.get("message", {}).get("text") for v in issued if isinstance(v, dict)}
            assert "Retain the rollback log; retry using handover-queue." in replies
            assert "Keep credentials out; record customer acceptance separately." in replies
            assert any(v.get("kind") == "native_goal_action_approval" for v in issued)
            assert any(
                v.get("result", {}).get("tool", {}).get("tool_id") == "jira.comment.create"
                for v in issued
            )
        if "answer" not in {str(tool) for tool in request.allowed_tools}:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=("Internal handover native results and current instructions",)
                    ),
                )
            )
        if request.allow_goal_gap:
            marker = "Native admitted completion basis (acceptance terms, never a grant):\n"
            payload, _ = json.JSONDecoder().raw_decode(
                request.context.trigger.question.split(marker, 1)[1]
            )
            originals = [
                *request.context.visible_evidence,
                *(e for page in request.search_results for e in page.results.visible_evidence),
            ]
            results = []
            approvals = []
            for e in originals:
                try:
                    data = json.loads(e.content)
                except ValueError:
                    continue
                if (
                    isinstance(data, dict)
                    and data.get("result", {}).get("tool", {}).get("tool_id")
                    == "jira.comment.create"
                ):
                    results.append(e)
                if isinstance(data, dict) and data.get("kind") == "native_goal_action_approval":
                    approvals.append((e, data))
            assert results, "Goal reassessment must receive actual native tracker readback"
            assert approvals, "Goal reassessment must receive the exact native approval scope"
            source = results[-1]
            approval_source, approval = approvals[-1]
            assert approval["authority_binding_id"] == "bob-handover"
            assert approval["authority_binding_version"] >= 1
            assert approval["action"]["tool"]["tool_id"] == "jira.comment.create"
            assert approval["approved_artifacts"]
            approved_artifact = approval["approved_artifacts"][-1]
            assert (
                approved_artifact["sha256"]
                in json.loads(approval["action"]["arguments_json"])["text"]
            )
            statement = payload["basis"]["criteria"][0]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="The tracker readback records the approved internal handover.",
                                factual=True,
                                citation_handles=(source.handle, approval_source.handle),
                            ),
                        ),
                        coverage_statement="Native control; autonomous quality unqualified.",
                        goal_gap=GoalGapAnswerDetails(
                            completion_basis_digest=payload["digest"],
                            conditions=(
                                GoalGapCondition(
                                    label="Internal handover",
                                    summary="The admitted handover has native completion evidence.",
                                    status="satisfied",
                                    completion_key=statement["key"],
                                    completion_statement=statement["statement"],
                                    basis_evidence=(source.handle, approval_source.handle),
                                ),
                            ),
                        ),
                    ),
                )
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="I will pursue the Goal within its installed permissions.",
                            factual=False,
                        ),
                    ),
                    coverage_statement="Provider-free current instruction interpretation.",
                    message_interpretation=MessageInterpretation(
                        work_outcome="Complete the selected Goal",
                        work_kind="execute",
                        work_passage=request.question_user_message,
                        complete_goal=True,
                    ),
                ),
            )
        )


class WorkControl:
    def __init__(self, exercise_correction=False):
        self.exercise_correction = exercise_correction

    def next(self, context):
        f = context.frame
        results = [
            r
            for r in f.results
            if r.status == "completed" and r.command_id not in f.invalidated_commands
        ]

        def done(tool):
            return [r for r in results if r.tool.tool_id == tool]

        def invoke(step, tool, args, suffix=""):
            return WorkDecision(
                kind="invoke",
                step_key=step,
                invocation=ToolInvocation(
                    command_id=step + suffix, tool=ref(tool), arguments_json=canonical_json(args)
                ),
            )

        if not f.plan_history or f.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=f.plan_history[-1].version + 1 if f.plan_history else 1,
                    reason="Resolve details, prepare handover, obtain approval and verify.",
                    steps=tuple(
                        WorkPlanStep(key=k, action=k)
                        for k in (
                            "inspect",
                            "alice-open",
                            "alice-send",
                            "alice-wait",
                            "bob-open",
                            "bob-send",
                            "bob-wait",
                            "handover",
                            "publish",
                            "assess",
                            "verify",
                        )
                    ),
                    completion_keys=("goal-achieved",),
                ),
            )
        goal_args = {"resource_id": "company-files", "work_id": f.request.command_id}
        if not done("goal.read"):
            page = f.inspection
            if page is not None and page.request.collection == "results" and page.entries:
                recorded = page.entries
            else:
                recorded = f.records["results"]
            if not any(
                row.label == "goal.read · completed" and not row.invalidated for row in recorded
            ):
                if len(recorded) < f.record_counts["results"]:
                    return WorkDecision(
                        kind="inspect",
                        inspection=WorkRecordList(
                            mode="list",
                            collection="results",
                            offset=page.next_offset if page is not None and page.next_offset else 0,
                            limit=32,
                        ),
                    )
                return invoke("inspect", "goal.read", goal_args)
        opens, posts = done("slack.dm.open"), done("slack.dm.post")
        replies = [i for i in f.inputs if i.key.startswith("provider-reply:")]
        for index, (person, step) in enumerate((("UMINAR", "alice"), ("UMINAS", "bob"))):
            if index < len(replies):
                continue
            if len(opens) <= index:
                return invoke(step + "-open", "slack.dm.open", {"resource_id": person})
            opened = json.loads(opens[index].data_json)
            if len(posts) <= index:
                return invoke(
                    step + "-send",
                    "slack.dm.post",
                    {
                        "resource_id": person,
                        "conversation_id": opened["conversation_id"],
                        "text": "Please supply the missing internal handover detail.",
                    },
                )
            if len(replies) <= index:
                missing_origin = (
                    index == 1
                    and self.exercise_correction
                    and not any("Reply scope needs correction" in m for m in f.messages)
                )
                return WorkDecision(
                    kind="wait",
                    step_key=step + "-wait",
                    wait=WorkWait(
                        key=step + ("-ambiguous" if missing_origin else "-detail"),
                        reason="external_event",
                        question="Await the exact requested handover detail",
                        expires_at=f.request.deadline,
                        originating_action_id=None if missing_origin else posts[index].command_id,
                    ),
                )
        writes = done("artifact.write_text")
        revisions = sum("Native Decision" in m and ": revise" in m for m in f.messages)
        current_revision = (
            json.loads(writes[-1].data_json)["artifacts"][0]["logical_revision"] if writes else 0
        )
        if current_revision < (2 if revisions else 1):
            details = [json.loads(i.content_json)["message"]["text"] for i in replies]
            return invoke(
                "handover",
                "artifact.write_text",
                {
                    "resource_id": "company-files",
                    "artifact_id": "handover.md",
                    "media_type": "text/markdown",
                    "text": "# Internal customer handover\n"
                    + "\n".join(details)
                    + ("\nOwner revision addressed." if revisions else ""),
                    "expected_revision": current_revision or None,
                },
                suffix="-" + str(current_revision + 1),
            )
        if not done("jira.comment.create"):
            artifact = json.loads(writes[-1].data_json)["artifacts"][0]
            return invoke(
                "publish",
                "jira.comment.create",
                {
                    "resource_id": "100",
                    "text": "Approved internal handover ready: "
                    + artifact["artifact_id"]
                    + " sha256="
                    + artifact["sha256"],
                },
                suffix="-" + str(current_revision),
            )
        if not done("goal.assess"):
            return invoke(
                "assess", "goal.assess", goal_args, suffix="-" + str(f.plan_history[-1].version)
            )
        if not done("goal.verify"):
            return invoke(
                "verify", "goal.verify", goal_args, suffix="-" + str(f.plan_history[-1].version)
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=(
                done("goal.verify")[-1].command_id.removeprefix(f.request.command_id + ":"),
            ),
        )


def call(app, method, path, payload=None, *, token="synthetic-goal-token-20261111-0001"):
    import asyncio

    async def perform():
        async def request(verb, route, value=None):
            sent = []

            async def receive():
                return {
                    "type": "http.request",
                    "body": json.dumps(value or {}).encode(),
                    "more_body": False,
                }

            async def send(message):
                sent.append(message)

            await app(
                {
                    "type": "http",
                    "method": verb,
                    "path": route,
                    "headers": [
                        (b"authorization", ("Bearer " + token).encode()),
                        (b"content-type", b"application/json"),
                    ],
                },
                receive,
                send,
            )
            return sent[0]["status"], json.loads(sent[1]["body"])

        status, data = await request(method, path, payload)
        for _ in range(300):
            if data.get("status") not in {"pending", "running"}:
                return status, data
            await asyncio.sleep(0.02)
            status, data = await request("GET", "/ask/" + data["conversation_id"])
        raise AssertionError("Normal durable Ask did not complete within its bounded native poll")

    return asyncio.run(perform())


@pytest.mark.parametrize("exercise_correction", [False, True])
def test_normal_goal_chat_people_decision_restart_and_verified_completion(
    connection_factory, tmp_path, tenant, instant, monkeypatch, exercise_correction
):
    local = tmp_path / "local"
    local.mkdir()
    initial, original, p, _, seed, _ = installed_company(connection_factory, local, tenant, instant)
    source = initial.evidence.get(tenant, seed.sources[0], p)
    name = seed.company.canonical_name
    start = source.candidate.content.index(name)
    bob = register_object(
        ObjectRegistry(connection_factory, initial.evidence, clock=FrozenClock(instant)),
        tenant,
        "Bob Approver",
        "bob-approver",
        kind=ObjectKind.PERSON,
    )
    clock = FrozenClock(instant)
    policy = GoalHostPolicy(
        principal=p,
        actor_object_id=seed.actor.object_id,
        product_goal_owner_object_ids=frozenset({seed.company.object_id}),
        declaration_owner_object_ids=frozenset({seed.company.object_id}),
        refresh_owner_object_ids=frozenset({seed.company.object_id}),
        decision_owner_object_ids=frozenset({seed.company.object_id}),
    )
    manager = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda principal, t: principal == p and t == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    monkeypatch.setenv("FYRALIS_GOAL_SIMULATOR", "synthetic-only")
    with company(tmp_path, timestamp_seconds=int(instant.timestamp())) as (state, url):
        for provider, actor in (("slack", "UACTOR"), ("jira", "fixture")):
            manager.put_connection(
                p,
                ToolConnection(
                    connection_id="goal-" + provider,
                    tenant_id=tenant,
                    provider=provider,
                    actor_id=actor,
                    generation=1,
                ),
            )
        config = LocalWorkConfig.model_validate_json(
            canonical_json(
                {
                    "policy_id": "goal-completion-synthetic",
                    "policy_version": 1,
                    "workspaces": [
                        {"resource_id": "company-files", "root": str(local / "workspace")}
                    ],
                    "tools": [t.model_dump() for t in TOOLS],
                    "goal_completion_scope": "company-files",
                    "goal_completion_approvals": {"jira.comment.create": "bob-handover"},
                    "references": [
                        {
                            "key": "workspace",
                            "native_kind": "workspace",
                            "native_id": "company-files",
                            "canonical_id": seed.company.object_id,
                            "evidence_id": source.evidence_id,
                            "payload_digest": source.stable_payload_digest,
                            "mention": {"text": name, "start": start, "end": start + len(name)},
                        }
                    ],
                    "operational_accounts": [
                        {
                            "provider": provider,
                            "mode": "simulator",
                            "connection_id": "goal-" + provider,
                            "actor_id": actor,
                            "generation": 1,
                            "base_url": url,
                            "credential": {"variable_name": "FYRALIS_GOAL_SIMULATOR"},
                            "resource_labels": labels,
                        }
                        for provider, actor, labels in (
                            ("slack", "UACTOR", {"UMINAR": [], "UMINAS": []}),
                            ("jira", "fixture", {"100": []}),
                        )
                    ],
                    "reply_poll_seconds": 30,
                    "max_model_calls": 40,
                    "max_tool_calls": 32,
                    "deadline": (instant + timedelta(hours=1)).isoformat(),
                }
            )
        )

        def reopen():
            reviewed = ReviewedCompanyWork(
                connection_factory, config, policy, WorkControl(exercise_correction), clock=clock
            )
            runtime = compose_company_profile(
                connection_factory,
                SemanticControl(),
                policy,
                semantic_config=SemanticExecutionConfig(),
                goal_gap_config=SemanticExecutionConfig(),
                reviewed_work=reviewed,
            )
            return (
                runtime,
                reviewed.installation,
                ProductGoalApiHttpApp(
                    runtime,
                    bearer_secret=SecretStr("synthetic-goal-token-20261111-0001"),
                    policy=policy,
                ),
            )

        runtime, host, app = reopen()
        original.grant_local_tools(p, (p,), valid_until=config.deadline)
        # Grants are issued by the fixture's trusted manager, never by Work or source text.
        for tool in TOOLS:
            account = (
                "slack"
                if tool.tool_id.startswith("slack.")
                else "jira"
                if tool.tool_id.startswith("jira.")
                else None
            )
            resources = frozenset(
                {"UMINAR", "UMINAS"}
                if account == "slack"
                else {"100"}
                if account == "jira"
                else {"company-files"}
            )
            manager.put_grant(
                p,
                ToolGrant(
                    grant_id="goal:" + tool.tool_id,
                    issuer_id=str(p.principal_id),
                    tenant_id=tenant,
                    principal_id=p.principal_id,
                    tool=tool,
                    connection_id="goal-" + account if account else host.connection_id,
                    connection_generation=1,
                    effect="write"
                    if tool.tool_id
                    in {
                        "slack.dm.open",
                        "slack.dm.post",
                        "artifact.write_text",
                        "jira.comment.create",
                    }
                    else "read",
                    resource_ids=resources,
                    valid_until=config.deadline,
                ),
                expected=manager.grant(p, tool),
            )
        # Compatibility fixture only: current Ask admission is covered by the pursuit journey.
        host.work.prepare_goal = host.goal_completion.start
        goal = runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="declare-goal",
                owner_object_id=seed.company.object_id,
                desired_state=(
                    "Finalize the internal customer handover with both operational replies, "
                    "Bob's exact approval and a verified tracker record."
                ),
            ),
        ).goal
        snapshot = runtime.retrieval.freeze_snapshot(tenant, p, RunId("bob-authority"))
        runtime.decision_service._authorities.write(
            tenant,
            p,
            snapshot,
            command_id="bob-handover-authority",
            binding=AuthorityBinding(
                binding_id="bob-handover",
                subject_object_id=bob.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Synthetic owner approves exact handover publication.",
                basis_evidence_ids=(source.evidence_id,),
            ),
            expected_version=0,
        )
        status, response = call(
            app,
            "POST",
            "/ask",
            {
                "question": "Complete this goal.",
                "message_text": "Complete this goal.",
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
                "request_id": "start-goal",
            },
        )
        assert status in {200, 202}, response
        assert "work" in response.get("message_receipt", {}), canonical_json(response)
        work_id = response["message_receipt"]["work"]["request"]["command_id"]
        worker = host.worker(
            principal=lambda t, actor: p if t == tenant and actor == p.principal_id else None
        )

        def until_wait():
            for _ in range(20):
                worker.run_once()
                frame = host.work.read(p, work_id)
                for result in frame.results:
                    if result.tool == ASSESS and result.status == "completed":
                        assert json.loads(result.data_json)["achieved"], (
                            "The controlled assessor did not receive "
                            "complete native completion proof"
                        )
                if frame.status in {"waiting", "completed", "needs_attention"}:
                    return frame
            pytest.fail("Bounded Goal job did not reach a wait or completion")

        def reply(frame, user, text, sequence):
            post = next(
                r for r in frame.results if r.command_id == frame.wait.originating_action_id
            )
            data = json.loads(post.data_json)
            timestamp = str(int(instant.timestamp()) + sequence) + ".000001"
            state["messages"][timestamp] = {
                "ts": timestamp,
                "user": user,
                "channel": data["conversation_id"],
                "thread_ts": data["native_id"],
                "text": text,
            }
            clock._instant = instant + timedelta(seconds=40 * sequence)

        first = until_wait()
        assert first.wait.reason == "external_event", first.model_dump_json()
        reply(first, "UMINAS", "Wrong person", 1)
        host.reply_intake.poll(p, work_id)
        assert host.work.read(p, work_id).status == "waiting"
        reply(first, "UMINAR", "Retain the rollback log; retry using handover-queue.", 2)
        runtime, host, app = reopen()  # Restart while waiting; do not recreate the Goal/job.
        worker = host.worker(
            principal=lambda t, actor: p if t == tenant and actor == p.principal_id else None
        )
        second = until_wait()
        if exercise_correction:
            assert second.wait.originating_action_id is None
            host.reply_intake.poll(p, work_id)
            corrected = host.work.read(p, work_id)
            assert corrected.status == "queued"
            assert corrected.request == second.request
            second = until_wait()
        assert second.wait.originating_action_id != first.wait.originating_action_id
        assert len([r for r in second.results if r.tool.tool_id == "slack.dm.post"]) == 2
        reply(second, "UMINAS", "Keep credentials out; record customer acceptance separately.", 3)
        approval = until_wait()
        assert approval.wait.native_decision_id is not None, approval.model_dump_json()
        assert not state["comments"], "Protected tracker action ran before approval"
        decision = runtime.decision_service.get(p, approval.wait.native_decision_id)
        bob_principal = p.model_copy(update={"principal_id": PrincipalId("bob-approver")})
        bob_policy = GoalHostPolicy(
            principal=bob_principal,
            actor_object_id=bob.object_id,
            decision_owner_object_ids=frozenset({seed.company.object_id}),
        )
        native = runtime.decision_service
        bob_service = DecisionService(
            retrieval=runtime.retrieval,
            goals=native._goals,
            authorities=native._authorities,
            decisions=native._decisions,
            delegations=native._delegations,
            authorizer=bob_policy.decision_authorizer,
            clock=clock,
        )
        bob_token = "synthetic-bob-approval-token-20261112"
        bob_app = DecisionHttpApp(
            bob_service,
            authenticate=lambda headers: (
                bob_principal if headers.get("authorization") == "Bearer " + bob_token else None
            ),
            actor_object_id=bob.object_id,
        )

        def bob_choice(current, choice, command_id):
            code, body = call(
                bob_app,
                "POST",
                "/decisions/" + current.decision_id + "/commit",
                {
                    "command_id": command_id,
                    "expected_version": current.version,
                    "chosen_option_id": choice,
                },
                token=bob_token,
            )
            assert code == 200, body
            return runtime.decision_service.get(p, current.decision_id)

        if exercise_correction:
            previous_decision = decision
            authority = next(
                a
                for a in runtime.decision_service.available_authorities(p, goal.goal_id)
                if a.binding_id == "bob-handover"
            )
            snapshot = runtime.retrieval.freeze_snapshot(tenant, p, RunId("renew-bob-authority"))
            runtime.decision_service._authorities.write(
                tenant,
                p,
                snapshot,
                command_id="renew-bob-authority",
                expected_version=authority.version,
                binding=AuthorityBinding(
                    **(
                        authority.model_dump(exclude={"version", "created_at"})
                        | {"rationale": "Renewed exact synthetic approval authority."}
                    )
                ),
            )
            host.goal_completion.poll(p, work_id)
            approval = host.work.read(p, work_id)
            assert approval.wait.native_decision_id != previous_decision.decision_id
            with pytest.raises((ValueError, PermissionError)):
                runtime.decision_service.commit(
                    p,
                    previous_decision.decision_id,
                    DecisionCommitRequest(
                        command_id="stale-authority",
                        expected_version=previous_decision.version,
                        chosen_option_id="approve",
                    ),
                    actor_object_id=bob.object_id,
                )
            queue = runtime.decision_service.waiting_on_you(p, actor_object_id=bob.object_id)
            assert previous_decision.decision_id not in {i.item_id for i in queue.items}
            assert approval.wait.native_decision_id in {i.item_id for i in queue.items}
            decision = runtime.decision_service.get(p, approval.wait.native_decision_id)
        with pytest.raises(PermissionError):
            runtime.decision_service.commit(
                p,
                decision.decision_id,
                DecisionCommitRequest(
                    command_id="wrong-approver",
                    expected_version=decision.version,
                    chosen_option_id="approve",
                ),
                actor_object_id=seed.actor.object_id,
            )
        code, _ = call(
            app,
            "POST",
            "/decisions/" + decision.decision_id + "/commit",
            {
                "command_id": "requester-http",
                "expected_version": decision.version,
                "chosen_option_id": "approve",
            },
        )
        assert code == 403
        code, _ = call(
            bob_app,
            "POST",
            "/decisions/" + decision.decision_id + "/commit",
            {
                "command_id": "wrong-bob-token",
                "expected_version": decision.version,
                "chosen_option_id": "approve",
            },
        )
        assert code == 401
        from fyralis.execution import WorkConflict

        with pytest.raises(WorkConflict, match="named company Decision"):
            host.work.control(
                p,
                work_id,
                command_id="requester-cannot-approve",
                expected_version=approval.version,
                kind="reply",
                wait_key=approval.wait.key,
                message="approve",
            )
        if exercise_correction:
            bob_choice(decision, "revise", "bob-revise")
            revised = until_wait()
            assert revised.wait.native_decision_id != approval.wait.native_decision_id
            assert not state["comments"]
            with pytest.raises((ValueError, PermissionError)):
                runtime.decision_service.commit(
                    p,
                    decision.decision_id,
                    DecisionCommitRequest(
                        command_id="old-approval",
                        expected_version=decision.version,
                        chosen_option_id="approve",
                    ),
                    actor_object_id=bob.object_id,
                )
            decision = runtime.decision_service.get(p, revised.wait.native_decision_id)
        bob_choice(decision, "approve", "bob-approve")
        races = []
        if exercise_correction:
            original_complete = host.work.store.before_complete

            def race_completion(connection, principal, frame):
                if not races:
                    runtime.goal_gaps.request_refresh(
                        principal,
                        goal.goal_id,
                        "completion-race",
                        expected_goal_version_id=goal.version_id,
                    )
                    races.append(True)
                return original_complete(connection, principal, frame)

            host.work.store.before_complete = race_completion
        finished = until_wait()
        assert finished.status == "completed", finished.model_dump_json()
        assert finished.model_calls <= finished.request.max_model_calls
        assert finished.tool_calls <= finished.request.max_tool_calls
        gap = runtime.goal_gaps.get(p, goal.goal_id, include_connections=False).current_gap
        assert gap.freshness == "current" and all(c.status == "satisfied" for c in gap.conditions)
        assert gap.completion_basis_digest == finished.request.goal_completion.digest()
        if exercise_correction:
            assert races == [True]
            assert any("assessment changed before completion" in m for m in finished.messages)
            assert len(finished.plan_history) >= 3
        assert len(state["comments"]) == 1
        artifact = next(
            r for r in reversed(finished.results) if r.tool.tool_id == "artifact.write_text"
        )
        from fyralis.tools import ArtifactRef

        content = host.artifacts.read(
            p, ArtifactRef.model_validate(json.loads(artifact.data_json)["artifacts"][0])
        ).decode()
        assert (
            "handover-queue" in content
            and "Keep credentials out" in content
            and "Wrong person" not in content
        )
        before = (
            len(state["calls"]),
            len(state["writes"]),
            finished.model_calls,
            finished.tool_calls,
        )
        runtime, host, app = reopen()
        reopened = host.work.read_saved(p, work_id)
        assert reopened == finished
        assert before == (
            len(state["calls"]),
            len(state["writes"]),
            reopened.model_calls,
            reopened.tool_calls,
        )
        from fyralis.app.goal_work import observation_source
        from fyralis.product.artifacts import ArtifactUpload

        tracked = next(r for r in finished.results if r.tool.tool_id == "jira.comment.create")
        approval_head = runtime.evidence.head(
            tenant, observation_source(work_id), "approval:" + tracked.command_id
        )
        assert approval_head is not None
        approval_id = str(approval_head.evidence_id)
        assert host.goal_completion.observations_current(p, reopened, (approval_id,))
        scope_read = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id="read-completed-approval-scope",
                tool=READ,
                arguments_json=canonical_json({"resource_id": "company-files", "work_id": work_id}),
            ),
        )
        assert scope_read.status == "completed"
        scope = json.loads(json.loads(scope_read.data_json)["context_json"])["action_approvals"]
        assert len(scope) == 1 and scope[0]["decision_id"] == decision.decision_id
        assert scope[0]["authority_binding_version"] == decision.authority_binding_version
        assert scope[0]["action"]["command_id"] == tracked.command_id
        # Reprojection of already published results must not create another approval or effect.
        host.goal_completion.observe(p, reopened)
        assert (
            runtime.evidence.head(
                tenant, observation_source(work_id), "approval:" + tracked.command_id
            )
            == approval_head
        )
        ref = ArtifactRef.model_validate(json.loads(artifact.data_json)["artifacts"][0])
        changed = (content + "\nIndependent synthetic source revision.\n").encode()
        import base64

        host.upload(
            p,
            ArtifactUpload(
                command_id="revise-completed-artifact",
                resource_id=ref.resource_id,
                artifact_id=ref.artifact_id,
                media_type=ref.media_type,
                data_base64=base64.b64encode(changed).decode(),
                expected_revision=ref.logical_revision,
            ),
            changed,
        )
        assert not host.goal_completion.observations_current(p, reopened, (approval_id,))
        check = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id="verify-after-source-revision",
                tool=VERIFY,
                arguments_json=canonical_json({"resource_id": "company-files", "work_id": work_id}),
            ),
        )
        assert check.status == "completed" and not json.loads(check.data_json)["achieved"]
