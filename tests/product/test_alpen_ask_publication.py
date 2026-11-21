"""Saved Alpen publication, signed Ask admission and exact operational Jira readback."""

import asyncio
import json
import os
import runpy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.execution import PostgresWorkStore, WorkDecision, WorkRunner, WorkService
from fyralis.execution.contracts import WorkPlan, WorkPlanStep
from fyralis.execution.decisions import DecisionRequirementTemplate
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    GroundedReference,
    GroundedWorkAdmission,
)
from fyralis.execution.preparation import (
    NativeSlotResolver,
    ParameterizedWorkPreparer,
    PreparationAuthority,
    PreparationRecipe,
)
from fyralis.execution.preparation_contracts import (
    BoundStep,
    CompletionCheckTemplate,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
)
from fyralis.foundation import AccessLabel, EvidenceId, FrozenClock, PrincipalId
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import (
    PostgresActionExecutor,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    canonical_json,
)
from tests.product.test_goal_work_recovery_journey import BrowserRoutes
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.slack_jira_simulator import adf, company

ROOT = Path("artifacts/alpen-ask-publication-20261118")
PRIOR = ROOT.parent / "alpen-instruction-pause-recovery-20261118/test_alpen_recovery.py"
STEPS = (
    ("read-issue", ToolRef(tool_id="jira.issue.read", version=1)),
    ("publish-handover", ToolRef(tool_id="jira.comment.publish_once", version=1)),
    ("verify-comment", ToolRef(tool_id="jira.comments.read", version=1)),
)
READ, POST, VERIFY = tuple(ref for _, ref in STEPS)
MESSAGES = (
    "Publish Alpen's saved STR-4366 incident handover to the Jira issue and verify it is there.",
    "Post the archived Alpen incident handover on Jira STR-4366 and confirm the saved comment.",
)
OUTCOME = (
    "Read Jira issue STR-4366, then publish the exact saved Alpen handover once and independently "
    "read back the comment after approval."
)


class ControlledModel:
    def deliberate(self, request):
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(AnswerSegment(text="I will prepare the handover.", factual=False),),
                    coverage_statement="Controlled delegation.",
                    message_interpretation=MessageInterpretation(
                        work_outcome=OUTCOME,
                        work_kind="execute",
                        work_passage=request.question_user_message,
                    ),
                ),
            )
        )

    def next(self, context):
        frame = context.frame
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Read the current issue before exact approval and confirm the comment.",
                    steps=tuple(
                        WorkPlanStep(
                            key=key, action=key, depends_on=(STEPS[i - 1][0],) if i else ()
                        )
                        for i, (key, _) in enumerate(STEPS)
                    ),
                    completion_keys=tuple(check.key for check in frame.request.checks),
                ),
            )
        for key, tool in STEPS:
            if not any(row.tool == tool and row.status == "completed" for row in frame.results):
                args = {
                    constraint.pointer[1:]: json.loads(constraint.equals_json)
                    for constraint in frame.request.argument_constraints
                    if constraint.step_key == key
                }
                return WorkDecision(
                    kind="invoke",
                    step_key=key,
                    invocation=ToolInvocation(
                        command_id=key,
                        tool=tool,
                        arguments_json=canonical_json(args),
                    ),
                )
        return WorkDecision(kind="complete", evidence_commands=(frame.results[-1].command_id,))


def prepared_recipe(text):
    scope = ResourceSelector(slot="issue")
    return PreparationRecipe(
        PreparationTemplate(
            slots=(
                PreparationSlot(key="issue", type="reference", reference_kind="jira_issue"),
                PreparationSlot(
                    key="source", type="reference", reference_kind="alpen_reviewed_handover"
                ),
            ),
            resources=(scope,),
            checks=(
                CompletionCheckTemplate(
                    key="exact-jira-comment",
                    description="Confirm the exact handover is the only saved comment.",
                    tool=VERIFY,
                    pointer="/content_json",
                    expected=LiteralValue(
                        value=canonical_json(
                            {
                                "comments": [{"id": "800", "body": adf(text)}],
                                "maxResults": 100,
                                "startAt": 0,
                                "total": 1,
                            }
                        )
                    ),
                    resources=(scope,),
                    dependencies=(scope,),
                ),
            ),
            slot_arguments=(
                *(
                    SlotArgument(
                        target_step=key,
                        target_tool=tool,
                        argument_pointer="/resource_id",
                        source=SlotValue(slot="issue", field="native_id"),
                    )
                    for key, tool in STEPS
                ),
                SlotArgument(
                    target_step=STEPS[1][0],
                    target_tool=POST,
                    argument_pointer="/publication_id",
                    source=SlotValue(slot="source", field="native_id"),
                ),
                SlotArgument(
                    target_step=STEPS[1][0],
                    target_tool=POST,
                    argument_pointer="/text",
                    source=LiteralValue(value=text),
                ),
            ),
            decision_requirements=(
                DecisionRequirementTemplate(
                    key="exact-review",
                    question="Approve this exact handover on STR-4366?",
                    basis_steps=(STEPS[0][0],),
                    guarded_steps=(STEPS[1][0],),
                ),
            ),
        ),
        step_bindings=tuple(
            BoundStep(
                capability_id="reviewed-alpen-handover",
                capability_version=1,
                local_step_key=key,
                key=key,
                tools=(ref,),
            )
            for key, ref in STEPS
        ),
    )


def build(connect, tenant, clock, model, text, original, url):
    seed = compose_runtime(connect, model, clock=clock)
    p = principal(tenant)
    operators = tuple(
        p.model_copy(update={"principal_id": PrincipalId(name)})
        for name in ("alpen-operator-alpha", "alpen-operator-beta")
    )
    policies = tuple(
        GoalHostPolicy(
            principal=actor,
            company_name="Alpen sandbox",
            actor_object_id=register_object(
                seed.objects, tenant, name, str(actor.principal_id)
            ).object_id,
        )
        for actor, name in zip(operators, ("Alpen operator A", "Alpen operator B"), strict=True)
    )
    source = commit_evidence(
        seed.evidence,
        tenant,
        source="verified-alpen-replay",
        item="STR-4366",
        content=text,
        locator="jira://simulator/STR-4366",
    )
    label = AccessLabel(tenant_id=tenant)
    deadline = clock.now() + timedelta(hours=1)
    connection = ToolConnection(
        connection_id="alpen-jira-test",
        tenant_id=tenant,
        provider="jira",
        actor_id="simulated-alpen-jira",
        generation=1,
    )
    account = OperationalAccount.model_validate(
        {
            "provider": "jira",
            "actor_id": connection.actor_id,
            "connection_id": connection.connection_id,
            "mode": "simulator",
            "generation": 1,
            "base_url": url,
            "credential": {"variable_name": "FYRALIS_ALPEN_PUBLICATION_SIM"},
            "resource_labels": {"100": frozenset()},
        }
    )
    refs = tuple(ref for _, ref in STEPS)
    grants = {
        (actor.principal_id, ref): ToolGrant(
            grant_id=f"{actor.principal_id}:{ref.tool_id}",
            issuer_id="simulator-account-owner",
            tenant_id=tenant,
            principal_id=actor.principal_id,
            tool=ref,
            connection_id=connection.connection_id,
            connection_generation=1,
            effect="write" if ref == POST else "read",
            resource_ids=frozenset({"100"}),
            valid_until=deadline,
        )
        for actor in operators
        for ref in refs
    }

    def connection_for(key):
        return connection if key == connection.connection_id else None

    dispatcher = ToolDispatcher(
        connections=connection_for,
        grants=lambda actor, ref: grants.get((actor.principal_id, ref)),
        effects=PostgresActionExecutor(connect),
        clock=clock,
    )
    for binding in operational_bindings(account, tenant_id=tenant, read_connection=connection_for):
        if binding.ref in refs:
            dispatcher.register(binding)

    candidates = tuple(
        CompanyReferenceCandidate(
            reference=GroundedReference(
                key=key,
                native_kind=kind,
                native_id=native_id,
                connection_id=connection.connection_id,
                source_reference=str(source.evidence_id),
                source_version=source.stable_payload_digest,
                access=label,
            ),
            aliases=names,
            is_default=True,
        )
        for key, kind, native_id, names in (
            ("issue", "jira_issue", "100", ("STR-4366",)),
            (
                "source",
                "alpen_reviewed_handover",
                "alpen:" + original["original_id"],
                (
                    "archived Alpen incident handover",
                    "Alpen's saved STR-4366 incident handover",
                    "Alpen STR-4366 incident handover",
                ),
            ),
        )
    )

    def authorized(who, ref):
        current = seed.evidence.get(tenant, EvidenceId(ref.source_reference), who)
        return current is not None and current.stable_payload_digest == ref.source_version

    admission = GroundedWorkAdmission(connect)
    resolver = NativeSlotResolver(
        candidates=lambda actor: candidates if actor in operators else (),
        current=authorized,
    )
    recipe = prepared_recipe(text)
    builder = ParameterizedWorkPreparer(
        admission,
        recipe=lambda who, command: recipe,
        authority=lambda who, command: (
            PreparationAuthority(
                "shared-alpen-handover", 1, refs, frozenset({"100"}), 9, 9, deadline
            )
            if who in operators
            else None
        ),
        resolve_reference=resolver,
        reference_authorized=authorized,
        reference_current=resolver.current,
        tools=dispatcher.discover,
    )
    requests = []

    def select(who, command):
        requests.append(command)
        return command

    service = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, model, clock=clock),
        authorize=admission.authorize,
        labels=admission.labels,
        authorize_input=builder.authorize_input,
        input_is_current=builder.input_is_current,
        prepare_command_request=builder.prepare_command_request,
        prepare_intent_command=select,
    )
    runtime = compose_runtime(connect, model, clock=clock, work=service)
    return runtime, service, policies, requests


def ask(browser, request_id, message):
    async def run():
        code, _, body = await browser.send(
            "POST",
            "/api/ask",
            {"question": message, "message_text": message, "request_id": request_id},
        )
        assert code in (200, 202), body
        async with asyncio.timeout(480):
            while body.get("status") in ("pending", "running"):
                await asyncio.sleep(0.4)
                code, _, body = await browser.send("GET", "/api/ask/" + body["conversation_id"])
                assert code in (200, 202), body
        assert "work" in body.get("message_receipt", {}), body
        return body["message_receipt"]["work"]

    return asyncio.run(run())


def advance(service, actor, work_id, target):
    for _turn in range(12):
        work = service.tick(actor, work_id)
        if work.status in ("waiting", "needs_attention", "failed", "completed"):
            break
    assert work.status == target, (_turn, work.status, work.messages, work.results)
    return work


def approve(browser, path, frame):
    wait = frame["wait"]
    body = {
        "command_id": "approve-exact-publication",
        "expected_version": frame["version"],
        "kind": "reply",
        "wait_key": wait["key"],
        "decision": {"choice": "approve", "basis_digest": wait["decision"]["basis_digest"]},
    }
    return browser.request("POST", path + "/control", body)["work"]


def test_alpen_ask_shared_publication(connection_factory, tenant, tmp_path, monkeypatch, request):
    live = os.getenv("FYRALIS_ALPEN_ASK_PUBLICATION_LIVE")
    harness = runpy.run_path(str(ROOT / "qualify.py")) if live else None
    historical = runpy.run_path(str(PRIOR))
    text, original = historical["saved_replay"]()
    issue = historical["read"](historical["SIMULATOR"])["issues"]["100"]
    monkeypatch.setenv("FYRALIS_ALPEN_PUBLICATION_SIM", "loopback-simulator-only")
    clock = FrozenClock(datetime.now(UTC))

    def exercise(model, emit):
        with company(tmp_path, existing_issue=issue) as (jira, url):
            runtime, service, policies, requests = build(
                connection_factory, tenant, clock, model, text, original, url
            )
            sessions = tuple(BrowserRoutes(runtime, policy, tmp_path) for policy in policies)
            rows = tuple(
                ask(browser, f"alpen-shared-handover-{index}", message)
                for index, (browser, message) in enumerate(zip(sessions, MESSAGES, strict=True))
            )
            ids = tuple(row["request"]["command_id"] for row in rows)
            assert len(set(ids)) == 2
            assert len(requests) == 2 and all("publication_id" not in c.values for c in requests)
            expected = "alpen:" + original["original_id"]
            assert all(expected not in canonical_json(c.values) for c in requests)
            assert all(expected not in c.instruction for c in requests)
            paths = tuple(f"/api/work/{key}" for key in ids)
            approvals = []
            for key, path, browser, policy in zip(ids, paths, sessions, policies, strict=True):
                advance(service, policy.principal, key, "waiting")
                reopened = browser.request("GET", path)["work"]
                prompt = reopened["wait"]["decision"]
                args = json.loads(prompt["action"]["arguments_json"])
                assert args == {"resource_id": "100", "publication_id": expected, "text": text}
                approvals.append((prompt["basis_digest"], approve(browser, path, reopened)))
            assert approvals[0][0] != approvals[1][0]
            assert not jira["writes"]
            emit(
                "exact-approvals",
                {
                    "work": ids,
                    "publication_id": expected,
                    "source": original,
                    "approvals": [entry[0] for entry in approvals],
                },
            )

            # The second approval exists before the first publication. Both workers settle the
            # exact same Jira effect under separate decision receipts and Work provenance.
            lines = []
            for key, path, policy in zip(ids, paths, policies, strict=True):
                advance(service, policy.principal, key, "completed")
                reopened = BrowserRoutes(runtime, policy, tmp_path).request("GET", path)["work"]
                assert reopened["status"] == "completed" and len(reopened["decision_receipts"]) == 1
                verified = next(
                    result
                    for result in reopened["results"]
                    if result["command_id"] in reopened["completion_commands"]
                )
                assert verified["tool"] == VERIFY.model_dump()
                page = json.loads(json.loads(verified["data_json"])["content_json"])
                assert page["total"] == 1 and page["comments"][0]["body"] == adf(text)
                write = next(
                    result for result in reopened["results"] if result["tool"] == POST.model_dump()
                )
                assert json.loads(write["data_json"])["native_id"] == page["comments"][0]["id"]
                lines.append(
                    {
                        "url": "/?" + urlencode({"view": "work", "work": key}),
                        "route": path,
                        "status": reopened["status"],
                        "native_comment_id": page["comments"][0]["id"],
                        "verified_by": verified["command_id"],
                        "plan_versions": [plan["version"] for plan in reopened["plan_history"]],
                    }
                )
            writes = [item for item in jira["writes"] if item[0].endswith("/comment")]
            assert len(writes) == 1 and len(jira["comments"]["100"]) == 1
            emit(
                "result",
                {
                    "work": lines,
                    "publication_id": expected,
                    "jira_comment_POSTs": len(writes),
                    "source": original,
                    "Ask_messages": MESSAGES,
                },
            )

    if harness:
        with harness["qualification"](ROOT, request.node.name) as (model, emit):
            exercise(model, emit)
    else:
        exercise(ControlledModel(), lambda *_: None)
