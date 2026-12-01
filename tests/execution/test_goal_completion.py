"""Goal completion uses the existing native Work lifecycle; providers stay disconnected."""

import pytest

from fyralis.semantic_loop.types import MessageInterpretation


@pytest.fixture
def goal_company(connection_factory, tmp_path, tenant, instant):
    from datetime import timedelta

    from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
    from fyralis.app.goal_work import GoalWorkService
    from tests.execution.test_modular_company_preparation import installed_company

    runtime, host, p, _model, seed, upload = installed_company(
        connection_factory, tmp_path, tenant, instant
    )
    runtime.goal_declarations._authorizer = lambda principal, owner: (
        GoalDeclarationGrant(actor_object_id=seed.actor.object_id) if principal == p else None
    )
    runtime.goal_gaps._authorizer = lambda principal, goal: principal == p
    runtime.goal_gaps._reader_authorizer = runtime.goal_gaps._authorizer
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="declare-handover",
            owner_object_id=seed.company.object_id,
            desired_state="Finalize the handover with current instructions and owner acceptance.",
        ),
    ).goal
    host.pursuit_provider_free = True  # This native fixture has no external model transport.
    service = GoalWorkService(host, runtime, "company-files")
    host.goal_completion = service
    service.install()
    host.grant_local_tools(p, (p,), valid_until=instant + timedelta(days=1))
    return runtime, host, p, goal, service, seed, upload


def test_goal_chat_admits_one_native_pursuit_and_reuses_it(goal_company):
    from fyralis.product.conversation import ProductConversation
    from tests.execution.test_conversation_controls import Feedback, values

    _runtime, host, p, goal, _service, *_ = goal_company
    request, answer = values(
        "Complete this goal.",
        MessageInterpretation(
            work_outcome="Finish the selected Goal",
            work_passage="Complete this goal.",
            work_kind="execute",
            complete_goal=True,
        ),
        principal=p,
    )
    request = request.model_copy(
        update={"goal_id": goal.goal_id, "message_goal_version_id": goal.version_id}
    )
    chat = ProductConversation(
        Feedback(), owners=frozenset(), goal_reader=lambda *a: None, work=host.work
    )
    first = chat.apply(request, answer)
    assert "goal_pursuit" in first and "work" not in first, first
    frame = _service.read_pursuit(p, first["goal_pursuit"]["pursuit_id"])
    assert frame.goal_id == goal.goal_id
    assert frame.goal_version == goal.version_id
    assert frame.phase == "assess" and frame.work_id is None
    second = chat.apply(
        request.model_copy(update={"question_run_id": "another-instruction"}), answer
    )
    assert second["goal_pursuit"] == first["goal_pursuit"]
    assert frame.allowance.model_calls == frame.allowance.tool_calls == 0


def test_goal_completion_intent_is_explicit_and_requires_a_work_instruction():
    value = MessageInterpretation(
        work_outcome="Complete the selected Goal",
        work_passage="Complete this goal.",
        work_kind="execute",
        complete_goal=True,
    )
    assert value.complete_goal is True
    with pytest.raises(ValueError):
        MessageInterpretation(complete_goal=True)


def test_concurrent_goal_starts_share_one_admission_and_preserve_a_pause(goal_company):
    from concurrent.futures import ThreadPoolExecutor

    from fyralis.foundation import PrincipalId

    _, host, p, goal, service, *_ = goal_company
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = tuple(
            pool.map(
                lambda i: service.start(
                    p, str(i), "Complete this goal.", goal.goal_id, goal.version_id
                ),
                range(2),
            )
        )
    assert jobs[0].request == jobs[1].request
    saved = jobs[0]
    foreign = p.model_copy(update={"principal_id": PrincipalId("another-operator")})
    from fyralis.execution import WorkConflict

    with pytest.raises(WorkConflict, match="operator scope"):
        host.work.store.submit(foreign, saved.request, saved.labels, saved.inputs)
    cancelled = host.work.control(
        p,
        saved.request.command_id,
        command_id="stop-goal",
        expected_version=saved.version,
        kind="cancel",
    )
    reopened = service.start(p, "new-prompt", "Complete this goal.", goal.goal_id, goal.version_id)
    assert reopened == cancelled
    assert reopened.model_calls == reopened.tool_calls == 0


def test_external_wait_can_name_its_exact_outgoing_request():
    from datetime import UTC, datetime

    from fyralis.execution import WorkWait

    wait = WorkWait(
        key="alice-detail",
        reason="external_event",
        question="Await Alice's answer",
        expires_at=datetime(2027, 1, 1, tzinfo=UTC),
        originating_action_id="work:question-alice",
    )
    assert wait.originating_action_id == "work:question-alice"
    with pytest.raises(ValueError):
        WorkWait(**(wait.model_dump() | {"reason": "human_decision"}))


def test_missing_goal_tool_restoration_and_changed_acceptance_are_native(goal_company):
    from fyralis.app.goal_work import VERIFY
    from fyralis.execution import PreparationFeedback
    from fyralis.execution.preparation_contracts import (
        GoalCompletionPreparationContext,
        PreparationCommand,
    )

    _, host, p, goal, service, *_ = goal_company
    grant = host.authority.grant(p, VERIFY)
    revoked = grant.model_copy(update={"revoked": True})
    host.authority.put_grant(p, revoked, expected=grant)
    blocked = service.start(p, "missing-tool", "Complete this goal.", goal.goal_id, goal.version_id)
    assert isinstance(blocked, PreparationFeedback)
    host.authority.put_grant(p, grant, expected=revoked)
    frame = service.start(p, "restored-tool", "Complete this goal.", goal.goal_id, goal.version_id)
    assert frame.model_calls == frame.tool_calls == 0
    host.goal_completion_approvals = {"artifact.write_text": "new-native-approval"}
    assert not host.work.authorize(p, frame.request)
    host.goal_completion_approvals = {}
    assert host.work.authorize(p, frame.request)
    basis = frame.request.goal_completion
    changed = basis.model_copy(
        update={
            "criteria": (
                basis.criteria[0].model_copy(update={"statement": "Just create any file."}),
            )
        }
    )
    with pytest.raises(PermissionError, match="acceptance changed"):
        host.work.prepare_command(
            p,
            PreparationCommand(
                command_id="attempt-lower-target",
                instruction="Complete this goal.",
                outcome=goal.desired_state,
                context=GoalCompletionPreparationContext(
                    question_run_id="changed-target",
                    basis=changed,
                ),
                values={"workspace": "company-files", "work_id": "attempt-lower-target"},
            ),
        )


def test_goal_assessment_permission_precedes_readback_publication(goal_company, monkeypatch):
    from fyralis.app.goal_work import ASSESS
    from fyralis.tools import ToolInvocation, canonical_json

    runtime, host, p, goal, service, *_ = goal_company
    frame = service.start(p, "start", "Complete this goal.", goal.goal_id, goal.version_id)
    publications = []
    monkeypatch.setattr(service, "observe", lambda *args: publications.append(args))
    runtime.goal_gaps._authorizer = lambda principal, goal: False
    result = host.dispatcher.invoke(
        p,
        ToolInvocation(
            command_id="denied-assessment",
            tool=ASSESS,
            arguments_json=canonical_json(
                {"resource_id": "company-files", "work_id": frame.request.command_id}
            ),
        ),
    )
    assert result.status == "rejected"
    assert publications == []


def test_goal_authorization_is_fresh_without_loading_assessments(goal_company, monkeypatch):
    from fyralis.app.goal_declarations import ReviseGoalRequest

    runtime, host, p, goal, service, *_ = goal_company
    frame = service.start(p, "start", "Complete this goal.", goal.goal_id, goal.version_id)
    item = next(i for i in frame.inputs if i.kind == "goal")
    loads = []
    original = runtime.goal_gaps.get

    def assessed(*args, **kwargs):
        loads.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime.goal_gaps, "get", assessed)
    assert service.authorize_input(p, item)
    assert service.input_is_current(p, item)
    assert host.work.authorize(p, frame.request)
    assert loads == []
    runtime.goal_declarations.revise(
        p,
        ReviseGoalRequest(
            command_id="change-target",
            goal_id=goal.goal_id,
            expected_version_id=goal.version_id,
            desired_state="Finalize a newly scoped handover.",
        ),
    )
    assert service.authorize_input(p, item)  # Original custody remains readable.
    assert not service.input_is_current(p, item)
    runtime.goal_gaps._reader_authorizer = lambda principal, goal: False
    assert not service.authorize_input(p, item)


def test_goal_context_preserves_named_document_scope_and_revoked_saved_output(
    goal_company, connection_factory
):
    from datetime import UTC, datetime

    from fyralis.app.goal_work import READ
    from fyralis.connectors import normalize_document
    from fyralis.foundation import RunId, SourceInstanceId
    from fyralis.semantic_loop import AuthorityBinding
    from fyralis.tools import ToolInvocation, canonical_json
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    runtime, host, p, goal, service, seed, _ = goal_company
    runtime.decision_service._authorizer = lambda principal, item: principal == p
    frame = service.start(p, "start", "Complete this goal.", goal.goal_id, goal.version_id)
    ledger = _ledger(connection_factory, p.tenant_id)
    source = ledger.append_document_revision(
        normalize_document(_occurrence(p.tenant_id, _entitlement(str(p.principal_id)))),
        "private-approval-policy",
    ).inserted_evidence[0]
    runtime.authority_bindings.write(
        p.tenant_id,
        p,
        runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("private-authority")),
        command_id="private-authority",
        binding=AuthorityBinding(
            binding_id="handover-approver",
            subject_object_id=seed.actor.object_id,
            scope="approval",
            target_goal_ids=(goal.goal_id,),
            rationale="The document names the handover approver.",
            basis_evidence_ids=(source.evidence_id,),
        ),
        expected_version=0,
    )
    assert runtime.decision_service.available_authorities(p, goal.goal_id)

    def invoke(command):
        request = ToolInvocation(
            command_id=command,
            tool=READ,
            arguments_json=canonical_json(
                {"resource_id": "company-files", "work_id": frame.request.command_id}
            ),
        )
        return request, host.dispatcher.invoke(p, request)

    _, blocked = invoke("private-context")
    assert blocked.status == "rejected", "Named-only permission cannot become portable Work data"
    shared = _entitlement(observed_at=datetime(2026, 9, 16, tzinfo=UTC)).model_copy(
        update={"tenant_visible": True}
    )
    ledger.append_document_entitlement(
        p.tenant_id, SourceInstanceId("knowledge-docs"), "annual-plan", shared, "share-policy"
    )
    request, completed = invoke("shared-context")
    assert completed.status == "completed", completed
    host.dispatcher.reauthorize(p, request, result=completed)
    ledger.append_document_entitlement(
        p.tenant_id,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 9, 17, tzinfo=UTC)),
        "revoke-policy",
    )
    with pytest.raises(PermissionError):
        host.dispatcher.reauthorize(p, request, result=completed)


def test_pre_scope_goal_projection_is_historical_not_current(goal_company):
    import json

    from fyralis.app.goal_work import READ
    from fyralis.tools import ToolInvocation, canonical_json

    _, host, p, goal, service, *_ = goal_company
    frame = service.start(p, "start", "Complete this goal.", goal.goal_id, goal.version_id)
    request = ToolInvocation(
        command_id="read-goal",
        tool=READ,
        arguments_json=canonical_json(
            {"resource_id": "company-files", "work_id": frame.request.command_id}
        ),
    )
    current = host.dispatcher.invoke(p, request)
    assert current.status == "completed"
    assert host.dispatcher.result_is_current(p, request, current)
    payload = json.loads(current.data_json)
    payload.pop("projection_version", None)
    context = json.loads(payload["context_json"])
    context.pop("action_approvals", None)
    payload["context_json"] = canonical_json(context)
    historical = current.model_copy(update={"data_json": canonical_json(payload)})
    host.dispatcher.reauthorize(p, request, result=historical)
    assert not host.dispatcher.result_is_current(p, request, historical)
