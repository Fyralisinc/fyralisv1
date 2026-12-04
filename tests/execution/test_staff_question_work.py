import json
from datetime import timedelta

import pytest

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.jagadamba_staff_runner import staff_workflow_decision
from fyralis.app.staff_question_work import READ, SEND
from fyralis.app.staff_questions import StaffQuestions
from fyralis.execution import (
    CompletionCheck,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkWait,
    operation_id,
)
from fyralis.execution.contracts import ArgumentConstraint, InvocationInputReference
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.execution.preparation_contracts import ArgumentHandoff, DraftBoundStep, StepRequirement
from fyralis.foundation import FrozenClock, PrincipalId, TenantId
from fyralis.tools import ToolConnection, ToolGrant, ToolInvocation, canonical_json
from tests.execution.test_company_work_installation import NoModel
from tests.execution.test_runner import Script, frame
from tests.retrieval.conftest import principal
from tests.tools.test_dispatch import NOW


@pytest.mark.parametrize("issued", [False, True], ids=["model", "issued"])
def test_reviewed_staff_handoffs_wait_for_each_exact_question(connection_factory, issued):
    tenant = TenantId("staff-handoffs")
    owner = principal(tenant)
    staff = {
        role: owner.model_copy(update={"principal_id": PrincipalId(role)})
        for role in ("sales", "finance")
    }
    mailbox = StaffQuestions(
        connection_factory, str(tenant), frozenset({str(owner.principal_id), *staff})
    )
    threads = (
        ("sales", "Where is the delivery?", "Butwal"),
        ("finance", "What is the credit limit?", "61 bags"),
        ("sales", "What did the customer cancel?", "27 bags"),
    )
    plan_steps, bindings, constraints, handoffs, checks = [], [], [], [], []
    decisions = []
    previous = None
    for i, (role, question, answer) in enumerate(threads):
        send, read = f"send-{i}", f"read-{i}"
        for step, tool in ((send, SEND), (read, READ)):
            plan_steps.append(
                WorkPlanStep(key=step, action=step, depends_on=(previous,) if previous else ())
            )
            bindings.append(
                DraftBoundStep(
                    key=step,
                    local_step_key=step,
                    draft_evidence_id="reviewed",
                    draft_digest="f" * 64,
                    tools=(tool,),
                )
            )
            constraints.append(
                ArgumentConstraint(
                    step_key=step, tool=tool, pointer="/recipient", equals_json=canonical_json(role)
                )
            )
            previous = step
        constraints.extend(
            ArgumentConstraint(
                step_key=send, tool=SEND, pointer=path, equals_json=canonical_json(value)
            )
            for path, value in (("/case_id", "order-31"), ("/question", question))
        )
        handoffs.append(
            ArgumentHandoff(
                source_step=send,
                source_tool=SEND,
                output_pointer="/native_id",
                target_step=read,
                target_tool=READ,
                argument_pointer="/question_id",
            )
        )
        checks.append(
            CompletionCheck(
                key=read,
                description="Read the corrected, addressed reply",
                tool=READ,
                resource_ids=frozenset({"staff-sim:" + role}),
                pointer="/replies/1/text",
                equals_json=canonical_json(answer),
            )
        )
        decisions.extend(
            (
                WorkDecision(
                    kind="invoke",
                    step_key=send,
                    invocation=ToolInvocation(
                        tool=SEND,
                        command_id=send,
                        arguments_json=canonical_json(
                            {
                                "case_id": "order-31",
                                "recipient": role,
                                "question": question,
                            }
                        ),
                    ),
                ),
                WorkDecision(
                    kind="invoke",
                    step_key=read,
                    invocation=ToolInvocation(
                        tool=READ,
                        command_id=read,
                        arguments_json=canonical_json({"recipient": role, "question_id": None}),
                    ),
                    input_references=(
                        InvocationInputReference(
                            target_pointer="/question_id",
                            source_command_id=send,
                            output_pointer="/native_id",
                        ),
                    ),
                ),
            )
        )

    work_id = "reviewed-order"
    req = frame(
        command_id=work_id,
        planning_required=True,
        tools=(SEND, READ),
        resource_ids=frozenset("staff-sim:" + role for role in staff),
        step_bindings=tuple(bindings),
        step_requirements=tuple(
            StepRequirement(step_key=step.key, depends_on=step.depends_on)
            for step in plan_steps
            if step.depends_on
        ),
        argument_constraints=tuple(constraints),
        handoffs=tuple(handoffs),
        checks=tuple(checks),
        max_model_calls=0 if issued else 8,
        max_tool_calls=12,
    ).request
    model = (
        Script(
            [
                WorkDecision(
                    kind="plan",
                    plan=WorkPlan(
                        version=1,
                        reason="Check all three independent questions.",
                        steps=tuple(plan_steps),
                        completion_keys=tuple(check.key for check in checks),
                    ),
                ),
                *decisions,
                WorkDecision(
                    kind="complete", evidence_commands=tuple(check.key for check in checks)
                ),
            ]
        )
        if not issued
        else Script([])
    )
    clock = FrozenClock(NOW)
    host = CompanyWorkInstallation(
        connection_factory,
        tenant_id=tenant,
        model=model,
        workspaces={},
        authority=lambda p, c: None,
        references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
        reference_authorized=lambda p, r: False,
        authorize_binding=lambda p, b: False,
        can_manage=lambda p, t: p == owner and t == tenant,
        clock=clock,
        staff_questions=mailbox,
    )
    compose_runtime(connection_factory, NoModel(), clock=clock, company_work_installation=host)
    host.work.authorize = lambda p, r: p == owner and r == req
    host.work.runner.issued_decision = lambda p, f: (
        staff_workflow_decision(f) if issued and p == owner and f.request == req else None
    )
    host.authority.put_connection(
        owner,
        ToolConnection(
            connection_id=host.connection_id,
            tenant_id=tenant,
            provider="local_workspace",
            actor_id=str(owner.principal_id),
            generation=1,
        ),
    )
    for ref in (SEND, READ):
        host.authority.put_grant(
            owner,
            ToolGrant(
                grant_id=ref.tool_id,
                issuer_id=str(owner.principal_id),
                tenant_id=tenant,
                principal_id=owner.principal_id,
                tool=ref,
                connection_id=host.connection_id,
                connection_generation=1,
                effect="read" if ref == READ else "write",
                resource_ids=req.resource_ids,
                valid_until=req.deadline,
            ),
            expected=None,
        )

    host.work.submit(owner, req, inputs=())
    assert len(host.work.tick(owner, work_id).plan_history) == 1
    question_ids = set()
    for i, (role, question, answer) in enumerate(threads):
        waiting = host.work.tick(owner, work_id)
        assert waiting.status == "waiting" and waiting.wait is not None
        assert waiting.active_step_key == f"read-{i}"
        assert waiting.wait.originating_action_id == waiting.results[-1].command_id
        if not issued:
            assert waiting.wait.originating_action_id == operation_id(work_id, f"send-{i}")
        assert waiting.model_calls == (0 if issued else 2 + 2 * i)
        qid = json.loads(waiting.results[-1].data_json)["native_id"]
        assert qid not in question_ids
        question_ids.add(qid)
        other = next(name for name in staff if name != role)
        assert qid in {q.question_id for q in mailbox.inbox(staff[role])}
        assert qid not in {q.question_id for q in mailbox.inbox(staff[other])}
        wrong = host.dispatcher.invoke(
            owner,
            ToolInvocation(
                tool=READ,
                command_id=f"wrong-role-{i}",
                arguments_json=canonical_json({"recipient": other, "question_id": qid}),
            ),
        )
        assert wrong.status == "rejected" and wrong.feedback.code == "staff_question_unavailable"
        with pytest.raises(PermissionError):
            mailbox.reply(staff[other], qid, f"wrong-{i}", "This must never resume Work")
        assert host.staff_question_intake.poll(owner, work_id)
        assert host.work.tick(owner, work_id).wait == waiting.wait
        mailbox.reply(staff[role], qid, f"original-{i}", question)
        corrected = mailbox.reply(staff[role], qid, f"correction-{i}", answer)
        assert mailbox.reply(staff[role], qid, f"correction-{i}", answer) == corrected
        assert host.staff_question_intake.poll(owner, work_id)
        resumed = host.work.read(owner, work_id)
        assert resumed.status == "queued" and not resumed.plan_needs_revision
        assert len(resumed.inputs) == i + 1 and resumed.model_calls == waiting.model_calls
        received = json.loads(resumed.inputs[-1].content_json)
        assert (received["question_id"], received["recipient"], received["text"]) == (
            qid,
            role,
            answer,
        )
        assert not host.staff_question_intake.poll(owner, work_id)
        read = host.work.tick(owner, work_id).results[-1]
        row = json.loads(read.data_json)
        assert (row["question_id"], row["recipient"]) == (qid, role)
        assert [reply["text"] for reply in row["replies"]] == [question, answer]
    complete = host.work.tick(owner, work_id)
    assert complete.status == "completed"
    assert len(complete.plan_history) == 1 and complete.model_calls == req.max_model_calls
    assert complete.tool_calls == 3 * len(threads)  # Send, signed reply event, and read.
    assert len(complete.completion_commands) == (2 if issued else 1) * len(threads)
    assert len(model.contexts) == complete.model_calls


def test_early_corrected_staff_reply_survives_restart_and_resumes_its_work(connection_factory):
    tenant = TenantId("staff-work")
    manager = principal(tenant)
    employee = manager.model_copy(update={"principal_id": PrincipalId("sales")})
    resource, work_id = "staff-sim:sales", "collections-staff-question"
    mailbox = StaffQuestions(
        connection_factory, str(tenant), frozenset({str(manager.principal_id), "sales"})
    )
    clock = FrozenClock(NOW)
    origin = operation_id(work_id, "ask-employee")
    req = frame(
        command_id=work_id,
        tools=(SEND, READ),
        resource_ids=frozenset({resource}),
        checks=(
            CompletionCheck(
                key="reply",
                description="Read the confirmed correction",
                tool=READ,
                pointer="/replies/2/text",
                equals_json='"Thursday"',
            ),
        ),
    ).request

    def install(decisions):
        host = CompanyWorkInstallation(
            connection_factory,
            tenant_id=tenant,
            model=Script(decisions),
            workspaces={},
            authority=lambda p, c: None,
            references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
            reference_authorized=lambda p, r: False,
            authorize_binding=lambda p, b: False,
            can_manage=lambda p, t: p == manager and t == tenant,
            clock=clock,
            staff_questions=mailbox,
        )
        compose_runtime(connection_factory, NoModel(), clock=clock, company_work_installation=host)
        # This fixture issues one exact WorkRequest. Signed Ask admission is exercised separately.
        host.work.authorize = lambda p, r: p == manager and r == req
        return host

    def invoke(tool, command_id, **args):
        return WorkDecision(
            kind="invoke",
            invocation=ToolInvocation(
                tool=tool, command_id=command_id, arguments_json=canonical_json(args)
            ),
        )

    host = install(
        [
            invoke(SEND, "ask-employee", case_id="invoice-31", recipient="sales", question="When?"),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="unmatched",
                    reason="external_event",
                    originating_action_id="wrong-command",
                    question="When?",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="reply",
                    reason="external_event",
                    originating_action_id=origin,
                    question="When?",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
        ]
    )
    host.authority.put_connection(
        manager,
        ToolConnection(
            connection_id=host.connection_id,
            tenant_id=tenant,
            provider="local_workspace",
            actor_id=str(manager.principal_id),
            generation=1,
        ),
    )
    for ref in (READ, SEND):
        host.authority.put_grant(
            manager,
            ToolGrant(
                grant_id=ref.tool_id,
                issuer_id=str(manager.principal_id),
                tenant_id=tenant,
                principal_id=manager.principal_id,
                tool=ref,
                connection_id=host.connection_id,
                connection_generation=1,
                effect="read" if ref == READ else "write",
                resource_ids=frozenset({resource}),
                valid_until=req.deadline,
            ),
            expected=None,
        )
    host.work.submit(manager, req, inputs=())
    sent = host.work.tick(manager, work_id)
    assert sent.results[-1].status == "completed", sent
    qid = json.loads(sent.results[-1].data_json)["native_id"]
    with pytest.raises(PermissionError):
        mailbox.reply(manager, qid, "impersonated", "Sunday")
    mailbox.reply(employee, qid, "m-1", "Monday")
    correction = mailbox.reply(employee, qid, "m-2", "Friday")
    assert mailbox.reply(employee, qid, "m-2", "Friday") == correction
    assert host.work.tick(manager, work_id).status == "waiting"
    assert host.staff_question_intake.poll(manager, work_id)
    repair = host.work.read(manager, work_id)
    assert repair.status == "queued" and not repair.inputs and len(repair.results) == 1
    assert host.work.tick(manager, work_id).status == "waiting"

    restarted = install(
        [
            invoke(READ, "read-replies", recipient="sales", question_id=qid),
            invoke(READ, "read-correction", recipient="sales", question_id=qid),
            WorkDecision(kind="complete", evidence_commands=("read-correction",)),
        ]
    )
    worker = restarted.worker(
        principal=lambda t, a: manager if (t, a) == (tenant, manager.principal_id) else None
    )
    grant = restarted.authority.grant(manager, READ)
    withheld = grant.model_copy(update={"revoked": True})
    restarted.authority.put_grant(manager, withheld, expected=grant)
    worker.run_once()
    assert restarted.work.store.read(manager, work_id).status == "waiting"
    restarted.authority.put_grant(manager, grant, expected=withheld)
    worker.run_once()
    first_read = restarted.work.read(manager, work_id)
    assert first_read.results[-1].tool == READ
    assert json.loads(first_read.results[-1].data_json)["replies"][-1]["text"] == "Friday"
    mailbox.reply(employee, qid, "m-3", "Thursday")
    for _ in range(3):
        worker.run_once()
    completed = restarted.work.read(manager, work_id)
    assert completed.status == "completed", completed
    assert first_read.results[-1].command_id in completed.invalidated_commands
    assert json.loads(completed.results[-1].data_json)["replies"][-1]["text"] == "Thursday"
    assert (
        len(completed.inputs) == 1
        and json.loads(completed.inputs[0].content_json)["text"] == "Friday"
    )
    assert json.loads(completed.inputs[0].content_json)["question_id"] == qid
    evidence = restarted.evidence.get(tenant, completed.inputs[0].reference, manager)
    assert "Friday" not in evidence.candidate.content
    assert restarted.staff_question_intake.poll(manager, work_id) is False
    grant = restarted.authority.grant(manager, READ)
    restarted.authority.put_grant(
        manager, grant.model_copy(update={"revoked": True}), expected=grant
    )
    with pytest.raises(PermissionError):
        restarted.work.read(manager, work_id)
