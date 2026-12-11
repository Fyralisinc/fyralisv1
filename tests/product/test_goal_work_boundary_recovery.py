"""Exercise invalid handoffs and recovery on the same native Work assignment."""

import asyncio
import json
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.answering import goal_gap_store
from fyralis.app import GoalHostPolicy, goal_gaps
from fyralis.app.decisions import DecisionCommitRequest
from fyralis.app.goal_pursuit import GoalPursuitCoordinator
from fyralis.execution.goal_pursuit import GoalPursuitRestartAuthorization, PursuitAllowance
from fyralis.execution.store import WorkConflict
from fyralis.foundation import EvidenceId, PursuitDispatchDenied, RunId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.product.conversation import ProductConversation
from fyralis.product.work import ProductWorkHttpApp
from fyralis.product.work_assignments import AssignmentDetail
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.pursuit_dispatch import PursuitGatewayAllowance, current_dispatch
from fyralis.semantic_loop import AnswerCall, AnswerSegment, AuthorityBinding, GoalNextAnswer
from fyralis.semantic_loop.types import MessageInterpretation, SemanticToolName
from fyralis.tools import ToolRef
from tests.execution.test_conversation_controls import Feedback, values
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import commit_evidence, register_object
from tests.support.goal_work_loop import APPLY, advance_until, install_world


def test_later_work_does_not_drop_an_uncited_native_check():
    tool = {"tool_id": "jira.comments.read", "version": 1}
    records = {}
    for key, work, role in (
        ("first-check", "first", "native_verification"),
        ("old-lookup", "first", "execution_record"),
        ("second-check", "second", "native_verification"),
    ):
        records[key] = SimpleNamespace(
            candidate=SimpleNamespace(
                source_instance_id=f"goal-work-results:{work}",
                author_locator="fyralis:native-work-result:v1",
                content=json.dumps(
                    {
                        "work_id": work,
                        "goal_step": {"assessment_id": "starting-" + work},
                        "record_role": role,
                        "result": {"tool": tool},
                    }
                ),
            )
        )
    empty_citations = SimpleNamespace(
        released=SimpleNamespace(
            answer=SimpleNamespace(segments=()),
        )
    )
    service = SimpleNamespace(
        runtime=SimpleNamespace(
            evidence=SimpleNamespace(get=lambda tenant, key, principal: records[key]),
            goal_gaps=SimpleNamespace(
                _store=SimpleNamespace(get_assessment=lambda *args: empty_citations)
            ),
        ),
        host=SimpleNamespace(
            bindings=(SimpleNamespace(ref=ToolRef.model_validate(tool), effect="read"),)
        ),
    )
    assert GoalPursuitCoordinator._observation_context_ids(
        service,
        SimpleNamespace(tenant_id="tenant"),
        SimpleNamespace(observation_ids=tuple(records)),
    ) == ("first-check", "second-check")


def read_assignment(service, p, original_id):
    async def request():
        messages = []
        app = ProductWorkHttpApp(
            service.host.work, authenticate=lambda headers: p if headers.get("x-operator") else None
        )

        async def send(message):
            messages.append(message)

        await app(
            {
                "method": "GET",
                "path": f"/work/assignments/{original_id}",
                "headers": [(b"x-operator", b"test-operator")],
            },
            None,
            send,
        )
        assert messages[0]["status"] == 200, messages
        detail = AssignmentDetail.model_validate_json(messages[-1]["body"])
        assert detail.assignment.assignment_id == original_id
        return detail

    return asyncio.run(request())


def restart_for_assessment(host, service, p, old, *, model_limit=3, seconds=720):
    authorization = GoalPursuitRestartAuthorization(
        authorization_id="saved-evidence-only",
        predecessor_id=old.pursuit_id,
        goal_id=old.goal_id,
        goal_version=old.goal_version,
        principal=p,
        allowance=PursuitAllowance(
            model_limit=model_limit,
            tool_limit=0,
            deadline=host.clock.now() + timedelta(seconds=seconds),
        ),
        retained_unsettled_requests=old.allowance.unsettled,
        assessment_only=True,
    )
    host.pursuit_restart_authorizer = lambda who, previous, reference: (
        authorization
        if (who, previous, reference) == (p, old, authorization.authorization_id)
        else None
    )
    return service.restart_pursuit(
        p,
        old.pursuit_id,
        command_id="restart-for-saved-outcome",
        expected_version=old.version,
        authorization_id=authorization.authorization_id,
    )


def completed_approved_intervention(
    goal_company,
    tmp_path,
    *,
    reuse_plan=False,
    monkeypatch=None,
    check_attention=False,
):
    runtime, host, p, _, _, seed, _ = goal_company
    reviewer = register_object(
        runtime.objects,
        p.tenant_id,
        "Approval reviewer",
        "closure-basis-reviewer",
        kind=ObjectKind.PERSON,
    )

    def before_start(runtime, host, p, goal, service):
        runtime.decision_service._authorizer = lambda *_: True
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("closure-basis-binding")),
            command_id="closure-basis-binding",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="closure-basis-binding",
                subject_object_id=reviewer.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Synthetic reviewer approves exact intervention only.",
                basis_evidence_ids=(seed.sources[0],),
            ),
        )
        host.goal_completion_approvals = {APPLY.tool_id: "closure-basis-binding"}

    runtime, host, p, goal, service, state, model, effects = install_world(
        goal_company,
        tmp_path,
        before_start=before_start,
    )
    if reuse_plan:
        ready = advance_until(service, p, state.pursuit_id, "execute")
        assert ready.phase == "execute", ready.message
        service.advance_pursuit(p, state.pursuit_id)
        saved = host.work.read_saved(p, ready.work_id)
        assert saved.plan_history and not saved.invocations
        original_reserve = host.work.runner.reserve_model

        def no_contact(*_):
            raise PursuitDispatchDenied("Contact window ended", reason="deadline")

        monkeypatch.setattr(host.work.runner, "reserve_model", no_contact)
        stopped = service.advance_pursuit(p, state.pursuit_id)
        assert stopped.status == "needs_attention" and stopped.failure.kind == "capacity"
        monkeypatch.setattr(host.work.runner, "reserve_model", original_reserve)
        calls = len(model.requests), len(model.decisions)
        permit = GoalPursuitRestartAuthorization.model_validate(
            {
                "authorization_id": "resume-saved-plan",
                "predecessor_id": stopped.pursuit_id,
                "goal_id": stopped.goal_id,
                "goal_version": stopped.goal_version,
                "principal": p,
                "allowance": PursuitAllowance(
                    model_limit=10,
                    tool_limit=6,
                    deadline=host.clock.now() + timedelta(minutes=10),
                ),
                "reuse_saved_plan": True,
            }
        )
        host.pursuit_restart_authorizer = lambda who, previous, key: (
            permit
            if (who, previous.pursuit_id, key) == (p, stopped.pursuit_id, permit.authorization_id)
            else None
        )
        restart = dict(
            command_id="resume-approved-scope",
            expected_version=stopped.version,
            authorization_id=permit.authorization_id,
        )
        resumed = service.restart_pursuit(p, stopped.pursuit_id, **restart)
        assert service.restart_pursuit(p, stopped.pursuit_id, **restart) == resumed
        launched = service.advance_pursuit(p, resumed.pursuit_id)
        assert launched.phase == "execute" and launched.status == "active", launched.message
        assert (len(model.requests), len(model.decisions)) == calls
        assert host.work.read_saved(p, launched.work_id).plan_history == saved.plan_history
        assert service.read_pursuit(p, state.pursuit_id).allowance == stopped.allowance
        assert (
            read_assignment(service, p, state.pursuit_id).assignment.pursuit_id
            == resumed.pursuit_id
        )
        state = resumed
    awaiting = advance_until(service, p, state.pursuit_id, "observe")
    assert awaiting.status == "waiting", (awaiting.status, awaiting.message)
    frame = host.work.store.read(p, awaiting.work_id)
    decision = runtime.decision_service.get(p, frame.wait.native_decision_id)
    command = DecisionCommitRequest(
        command_id="commit-actual-approval",
        expected_version=decision.version,
        chosen_option_id="approve",
    )
    if check_attention:
        attention_path = "/workspace/attention"

        def signed(actor):
            return ProductGoalApiHttpApp(
                runtime,
                bearer_secret=SecretStr(TOKEN),
                shaurya_workspace=True,
                policy=GoalHostPolicy(principal=p, actor_object_id=actor),
            )

        product = signed(reviewer.object_id)
        denied = signed(seed.actor.object_id)
        status, inbox = invoke(product, path=attention_path)
        assert status == 200
        (item,) = inbox["items"]
        assert item["target"] == {"kind": "decision", "decision_id": decision.decision_id}
        assert item["unread"] and item["state"] == "unresolved"
        assert invoke(denied, path=attention_path) == (200, {"items": []})
        receipt_path = attention_path + "/" + item["item_id"] + "/read"
        assert invoke(denied, path=receipt_path, method="POST")[0] == 404
        assert invoke(product, path=receipt_path, method="POST")[0] == 200
        decision_path = f"/decisions/{decision.decision_id}"
        assert invoke(product, path=decision_path)[1]["status"] == "open"
        assert (
            invoke(
                product,
                path=decision_path + "/commit",
                method="POST",
                body=command.model_dump(),
            )[0]
            == 200
        )
        assert host.work.read_saved(p, awaiting.work_id).status == "waiting"
        # A newly composed product reader sees the recorded choice and the same unresolved Work.
        product = signed(reviewer.object_id)
        (pending,) = invoke(product, path=attention_path)[1]["items"]
        assert pending["item_id"] == item["item_id"]
        assert not pending["unread"] and pending["state"] == "decision_recorded"
    else:
        runtime.decision_service.commit(
            p,
            decision.decision_id,
            command,
            actor_object_id=reviewer.object_id,
        )
    for _ in range(3):
        service.maintain_pursuits(lambda *_: p, limit=1)
    current = advance_until(service, p, state.pursuit_id, "observe")
    assert current.status == "active", (current.status, current.message)
    if check_attention:
        status, inbox = invoke(product, path=attention_path)
        assert status == 200 and all(row["item_id"] != item["item_id"] for row in inbox["items"])
    return runtime, host, p, goal, service, current, model, effects, decision


def test_attention_keeps_exact_company_decision_until_work_advances(goal_company, tmp_path):
    completed_approved_intervention(goal_company, tmp_path, check_attention=True)


def test_saved_plan_recovery_keeps_original_assignment_and_obtains_exact_approval(
    goal_company,
    tmp_path,
    monkeypatch,
):
    runtime, _host, p, goal, service, state, _, effects, _ = completed_approved_intervention(
        goal_company,
        tmp_path,
        reuse_plan=True,
        monkeypatch=monkeypatch,
    )
    measurement = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="post-recovery-measurement",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="measurement",
        evidence_ids=(measurement.evidence_id,),
    )
    ready = advance_until(service, p, state.pursuit_id, "close")
    assert ready.phase == "close", ready.message
    assert service.advance_pursuit(p, state.pursuit_id).status == "achieved"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert len(json.loads(effects.read_text())) == 1
    assert read_assignment(service, p, state.predecessor_id).assignment.status == "achieved"


def test_approval_cannot_close_goal_and_original_assignment_recovers_on_observation(
    goal_company, tmp_path
):
    runtime, host, p, goal, service, state, model, effects, decision = (
        completed_approved_intervention(goal_company, tmp_path)
    )
    with host.connect() as connection:
        (choice_id,) = connection.execute(
            "SELECT current_head_evidence_id FROM evidence.source_items WHERE tenant_id=%s "
            "AND source_instance_id='fyralis:human-goal-decisions:v1'",
            (str(p.tenant_id),),
        ).fetchone()
    draft = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="fyralis:workflow-proposals:v1",
        item="proposed-workflow",
        content='{"generated_proposal":"Propose reaching 25%."}',
    )
    state = service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="offer-choice-and-draft",
        evidence_ids=(*state.required_source_ids, EvidenceId(choice_id), draft.evidence_id),
    )
    deliberate = model.deliberate
    checked = []

    def faulty_assessment(request):
        response = deliberate(request)
        if not request.allow_goal_gap:
            return response
        non_results = tuple(
            e.handle
            for e in request.context.visible_evidence
            if any(
                text in e.content
                for text in (
                    '"kind":"native_goal_action_approval"',
                    "chose: Approve this exact action",
                    '"generated_proposal":"Propose reaching 25%."',
                )
            )
        )
        assert any(
            source.role == "authorization" for source in request.goal_assessment_context.sources
        )
        observed = next(
            e
            for e in request.context.visible_evidence
            if e.content.startswith("Synthetic CRM original:")
        )
        assert "conversion=18%" in observed.content
        assert len(non_results) == 3
        checked.extend(non_results)
        gap = response.calls[0].goal_gap
        return response.model_copy(
            update={
                "calls": (
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=(
                                    "The intervention was exactly approved "
                                    "and a method was drafted."
                                ),
                                factual=True,
                                citation_handles=non_results,
                            ),
                        ),
                        coverage_statement=(
                            "This injected decision cites only approval and a draft."
                        ),
                        goal_gap=gap.model_copy(
                            update={
                                "brief": gap.brief.model_copy(
                                    update={
                                        "position": "Model says the Goal was achieved.",
                                        "basis_evidence": non_results,
                                    }
                                ),
                                "achievement": gap.achievement.model_copy(
                                    update={
                                        "status": "achieved",
                                        "rationale": "The intervention was exactly approved.",
                                        "basis_evidence": non_results,
                                    }
                                ),
                            }
                        ),
                    ),
                )
            }
        )

    model.deliberate = faulty_assessment
    current = advance_until(service, p, state.pursuit_id, "close")
    assert current.phase == "close" and current.status == "active", (
        current.status,
        current.message,
    )
    assert checked
    ended = service.advance_pursuit(p, state.pursuit_id)
    assert ended.status == "needs_attention", ended
    assert ended.wait_reason == "goal_achievement_evidence_missing"
    assert ended.failure.recovery == "replan"
    context = service.assessment_context(p, goal.goal_id, goal.version_id)
    roles = {source.evidence_id: source.role for source in context.sources}
    assert roles[EvidenceId(choice_id)] == "authorization"
    assert roles[draft.evidence_id] == "execution_record"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    original_link = read_assignment(service, p, state.pursuit_id)
    assert original_link.assignment.status == "needs_attention"
    assert original_link.observation is None
    assert original_link.jobs[-1].status == "completed"
    previous_effects = effects.read_bytes()

    model.deliberate = deliberate
    measured = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="verified-later",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    available = service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="add-independent-outcome",
        evidence_ids=(measured.evidence_id,),
    )
    assert (available.status, available.phase) == ("active", "reassess")
    ready = advance_until(service, p, state.pursuit_id, "close")
    assert ready.status == "active", ready.message
    closed = service.advance_pursuit(p, state.pursuit_id)
    assert closed.status == "achieved", closed.message
    reopened = read_assignment(service, p, original_link.assignment.assignment_id)
    assert reopened.assignment.status == "achieved"
    assert reopened.observation.evidence_ids == (measured.evidence_id,)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).operation_evidence_ids == (
        measured.evidence_id,
    )
    assert runtime.decision_service.get(p, decision.decision_id).chosen_option_id == "approve"
    assert effects.read_bytes() == previous_effects


def test_changed_ask_instruction_needs_explicit_steering_on_original_link(goal_company):
    from concurrent.futures import ThreadPoolExecutor

    _, host, p, goal, service, *_ = goal_company
    conversation = ProductConversation(
        Feedback(), owners=frozenset(), goal_reader=lambda *_: None, work=host.work
    )

    def ask(message, run_id):
        request, answer = values(
            message,
            MessageInterpretation(
                work_outcome="Finish the selected Goal",
                work_passage=message,
                work_kind="execute",
                complete_goal=True,
            ),
            principal=p,
        )
        return conversation.apply(
            request.model_copy(
                update={
                    "question_run_id": RunId(run_id),
                    "goal_id": goal.goal_id,
                    "message_goal_version_id": goal.version_id,
                }
            ),
            answer,
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        first, parallel = tuple(
            workers.map(
                lambda command: ask("Complete this goal.", command),
                ("first-delegation", "simultaneous-expanded-goal-delegation"),
            )
        )
    link = first["goal_pursuit"]["pursuit_id"]
    assert parallel["goal_pursuit"]["pursuit_id"] == link
    assert len(service.pursuits.read_lineage(p, link)) == 1
    changed = ask("Complete this goal, and only draft changes for my review.", "new-terms")
    assert changed["work_proposal"]["status"] == "needs_clarification"
    assert "goal_pursuit" not in changed
    current = read_assignment(service, p, link).assignment
    assert current.instruction == "Complete this goal."
    assert not read_assignment(service, p, link).jobs
    paused = service.control_pursuit(
        p, link, command_id="pause-old-terms", expected_version=current.version, kind="pause"
    )
    assert read_assignment(service, p, link).assignment.status == "paused"
    service.control_pursuit(
        p, link, command_id="resume-unchanged", expected_version=paused.version, kind="resume"
    )
    retry = ask("Complete this goal.", "repeat-original-terms")
    assert retry["goal_pursuit"]["pursuit_id"] == link
    assert read_assignment(service, p, link).assignment.status == "active"


def test_pause_winning_race_preserves_wait_then_source_closes_original_link(
    goal_company, tmp_path, monkeypatch
):
    runtime, _, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    model.recommendation = lambda *_: GoalNextAnswer(status="no_next")
    selected = service.advance_pursuit(p, initial.pursuit_id)
    assert selected.phase == "select" and selected.status == "active"
    waiting = service.advance_pursuit(p, initial.pursuit_id)
    assert waiting.status == "needs_attention" and waiting.wait_reason == "no_supported_next"
    source = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="fresh-measurement",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    claim = service.pursuits.claim
    pauses = []

    @contextmanager
    def race(*args, **kwargs):
        pauses.append(
            service.control_pursuit(
                p,
                waiting.pursuit_id,
                command_id="pause-wins",
                expected_version=waiting.version,
                kind="pause",
            )
        )
        with claim(*args, **kwargs) as token:
            yield token

    with monkeypatch.context() as patch:
        patch.setattr(service.pursuits, "claim", race)
        with pytest.raises(WorkConflict, match="changed"):
            service.supply_pursuit_sources(
                p,
                waiting.pursuit_id,
                command_id="late-source",
                evidence_ids=(source.evidence_id,),
            )
    paused = service.read_pursuit(p, waiting.pursuit_id)
    assert paused == pauses[0]
    assert read_assignment(service, p, waiting.pursuit_id).assignment.status == "paused"
    resumed = service.control_pursuit(
        p,
        waiting.pursuit_id,
        command_id="resume-wait",
        expected_version=paused.version,
        kind="resume",
    )
    assert resumed.status == waiting.status and resumed.wait_reason == waiting.wait_reason
    assert resumed.allowance == waiting.allowance
    service.supply_pursuit_sources(
        p,
        waiting.pursuit_id,
        command_id="late-source",
        evidence_ids=(source.evidence_id,),
    )
    ready = advance_until(service, p, waiting.pursuit_id, "close")
    assert ready.status == "active", ready.message
    assert service.advance_pursuit(p, ready.pursuit_id).status == "achieved"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    original = read_assignment(service, p, waiting.pursuit_id)
    assert original.assignment.status == "achieved"
    assert original.observation.evidence_ids == (source.evidence_id,)
    assert effects.read_text() == "{}"


def test_zero_tool_allowance_can_close_goal_from_originals_on_original_link(goal_company, tmp_path):
    def cap(_runtime, host, _p, _goal, _service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda *args: replace(authority(*args), max_tool_calls=0)

    runtime, _, p, _goal, service, initial, model, effects = install_world(
        goal_company, tmp_path, before_start=cap
    )
    runtime.goal_gaps._config = runtime.goal_gaps._config.model_copy(
        update={"max_search_rounds": 2}
    )
    measurement = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="already-achieved",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="measurement",
        evidence_ids=(measurement.evidence_id,),
    )
    deliberate = model.deliberate
    menus = []

    def observe_offer(request):
        menus.append(request.allowed_tools)
        assert request.pursuit_allowance.tool_calls_remaining == 0
        assert request.remaining_search_rounds == 0
        assert SemanticToolName.SEARCH_MEMORY not in request.allowed_tools
        schema = _strict_output_schema(request)
        assert "search_memory" not in str(schema)
        return deliberate(request)

    model.deliberate = observe_offer
    closed = advance_until(service, p, initial.pursuit_id, "close")
    assert closed.phase == "close" and closed.status == "active", closed.message
    assert len(menus) == 1 and closed.allowance.tool_calls == 0
    assert service.advance_pursuit(p, closed.pursuit_id).status == "achieved"
    reopened = read_assignment(service, p, initial.pursuit_id)
    assert reopened.assignment.status == "achieved" and reopened.observation
    assert reopened.observation.evidence_ids == (measurement.evidence_id,)
    assert not reopened.jobs and effects.read_text() == "{}"


def test_short_contact_window_then_evidence_only_recovery_on_original_link(goal_company, tmp_path):
    def short_admission(_runtime, host, _p, _goal, _service):
        authority = host.preparation.host_authority
        host.preparation.host_authority = lambda *args: replace(
            authority(*args),
            deadline=host.clock.now() + timedelta(seconds=13),
        )

    runtime, host, p, goal, service, initial, model, effects = install_world(
        goal_company,
        tmp_path,
        before_start=short_admission,
    )
    original = initial.pursuit_id
    deliberate = model.deliberate
    contacts = []

    def through_gateway(request):
        scope = current_dispatch()
        assert scope is not None and not scope.provider_free
        gateway = PursuitGatewayAllowance(
            scope,
            model="controlled",
            now=host.clock.now,
            call_timeout=120,
            record_response=lambda *_: None,
            host_reserve=lambda raw: contacts.append(raw) or str(len(contacts)),
        )
        assert request.goal_assessment_context.assessment_only
        assert SemanticToolName.SEARCH_MEMORY not in request.allowed_tools
        assert request.remaining_search_rounds == 0
        key = gateway.reserve("ask", True, b"{}")
        response = deliberate(request)
        gateway.finish(key, True, b'{"usage":{"input_tokens":3,"output_tokens":4}}', 200, None)
        return response

    service.provider_free = False
    service.require_live_gate = lambda: None
    model.deliberate = through_gateway
    stopped = service.advance_pursuit(p, original)
    assert stopped.status == "needs_attention" and stopped.failure.kind == "capacity", (
        stopped.wait_reason,
        stopped.message,
    )
    blocked = read_assignment(service, p, original)
    assert blocked.assignment.wait_reason == "pursuit_deadline"
    assert not stopped.allowance.model_calls and not contacts

    authority = host.preparation.host_authority
    host.preparation.host_authority = lambda *args: replace(
        authority(*args), deadline=host.clock.now() + timedelta(minutes=15)
    )
    recovery = restart_for_assessment(host, service, p, stopped)
    assert recovery.assessment_only and not recovery.grant.tools
    assert read_assignment(service, p, original).earlier_runs[0].pursuit_id == original
    waiting = service.advance_pursuit(p, recovery.pursuit_id)
    assert (waiting.status, waiting.phase, waiting.wait_reason) == (
        "waiting",
        "reassess",
        "observation",
    ), waiting.message
    paused = service.control_pursuit(
        p,
        recovery.pursuit_id,
        command_id="pause-evidence-only",
        expected_version=waiting.version,
        kind="pause",
    )
    resumed = service.control_pursuit(
        p,
        recovery.pursuit_id,
        command_id="resume-evidence-only",
        expected_version=paused.version,
        kind="resume",
    )
    assert resumed.status == "waiting" and resumed.wait_reason == "observation"
    measurement = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="verified-after-window",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        recovery.pursuit_id,
        command_id="arrived-measurement",
        evidence_ids=(measurement.evidence_id,),
    )
    ready = advance_until(service, p, recovery.pursuit_id, "close")
    assert ready.status == "active", ready.message
    assert service.advance_pursuit(p, recovery.pursuit_id).status == "achieved"
    notice = read_assignment(service, p, original)
    assert notice.assignment.pursuit_id == recovery.pursuit_id
    assert notice.assignment.status == "achieved"
    assert notice.observation.evidence_ids == (measurement.evidence_id,)
    assert notice.earlier_runs[0].status == "cancelled"
    retired = service.read_pursuit(p, original)
    assert retired.wait_reason == "pursuit_deadline"
    assert retired.allowance == stopped.allowance
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert len(contacts) == 2 and not notice.jobs and effects.read_text() == "{}"


@pytest.mark.parametrize("legacy", [False, True], ids=["expired-lease", "legacy-live-lease"])
def test_fresh_assessment_after_lost_contact_uses_its_own_run(
    goal_company, tmp_path, monkeypatch, legacy
):
    class LostWorker(BaseException):
        pass

    runtime, host, p, goal, service, state, model, effects, decision = (
        completed_approved_intervention(goal_company, tmp_path)
    )
    measurement = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="verified-after-approval",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="save-independent-result",
        evidence_ids=(measurement.evidence_id,),
    )
    original = advance_until(service, p, state.pursuit_id, "reassess")
    assert original.phase == "reassess" and original.status == "active"
    original_effects = effects.read_bytes()
    deliberate = model.deliberate
    contacts = []

    def through_gateway(request):
        scope = current_dispatch()
        assert scope is not None and not scope.provider_free
        context = request.goal_assessment_context
        assert context is not None and context.pursuit_id == scope.pursuit_id
        assert measurement.evidence_id in context.required_evidence_ids
        gateway = PursuitGatewayAllowance(
            scope,
            model="controlled",
            now=host.clock.now,
            call_timeout=120,
            record_response=lambda *_: None,
        )
        key = gateway.reserve("ask", True, b"{}")
        contacts.append((scope.pursuit_id, key))
        if scope.pursuit_id == original.pursuit_id:
            gateway.finish(key, True, b'{"truncated":true}', 200, "TimeoutError")
            raise LostWorker
        assert (
            context.assessment_only and SemanticToolName.SEARCH_MEMORY not in request.allowed_tools
        )
        result = deliberate(request)
        gateway.finish(key, True, b'{"usage":{"input_tokens":3,"output_tokens":4}}', 200, None)
        return result

    service.provider_free = False
    service.require_live_gate = lambda: None
    model.deliberate = through_gateway
    with monkeypatch.context() as prior_runtime, pytest.raises(LostWorker):
        if legacy:
            prior_runtime.setattr(
                goal_gaps, "_pursuit_refresh_command", lambda _, key: "external:" + key
            )
            prior_runtime.setattr(
                runtime.goal_gaps, "_authorize_refresh_execution", lambda *_: None
            )
        service.advance_pursuit(p, original.pursuit_id)
    stopped = service.read_pursuit(p, original.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.allowance.unsettled == (contacts[0][1],)
    assert read_assignment(service, p, original.pursuit_id).assignment.status == "needs_attention"
    with host.connect() as connection:
        (orphan,) = connection.execute(
            "SELECT active_refresh_id FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND goal_id=%s",
            (str(p.tenant_id), goal.goal_id),
        ).fetchone()
    store = runtime.goal_gaps._store
    frozen = store.get_refresh(p, orphan)
    assert frozen.status == "running" and frozen.frozen_request is not None

    successor = restart_for_assessment(host, service, p, stopped, model_limit=1)
    waiting = advance_until(service, p, successor.pursuit_id, "reassess")
    assert waiting.status == "active" and waiting.phase == "reassess"
    key = f"{waiting.pursuit_id}:{waiting.cycle}:reassess:{waiting.attempt}"
    if legacy:
        with monkeypatch.context() as prior_runtime:
            prior_runtime.setattr(goal_gap_store, "_ADVISORY_REFRESH", "TRUE")
            prior_alias = store.enqueue(p, goal, "external:" + key)
        assert prior_alias.canonical_refresh_id == orphan
        # A genuine live lease can delay the new command. It cannot attach it to the old run.
        assert service.advance_pursuit(p, successor.pursuit_id) == waiting
        assert len(contacts) == 1
    with host.connect() as connection:
        connection.execute(
            "UPDATE semantic_runs.goal_gap_views SET lease_until=clock_timestamp()-interval '1 second' "
            "WHERE tenant_id=%s AND active_refresh_id=%s",
            (str(p.tenant_id), orphan),
        )
    assert store.pending(p, goal_ids=(goal.goal_id,)) == ()
    with (
        service.dispatch_scope(p, successor.pursuit_id),
        pytest.raises(goal_gaps.GoalGapDenied, match="different"),
    ):
        runtime.goal_gaps.run_refresh(p, orphan)
    if legacy:
        for _ in range(3):
            service.maintain_pursuits(lambda *_: p, limit=1)
            ready = service.read_pursuit(p, successor.pursuit_id)
            if ready.phase == "close" or ready.status != "active":
                break
    else:
        ready = advance_until(service, p, successor.pursuit_id, "close")
    assert (ready.status, ready.phase) == ("active", "close"), ready.message
    check = runtime.goal_gaps.pursuit_refresh_for_command(p, successor.pursuit_id, key)
    assert check.status == "completed" and check.refresh_id == check.canonical_refresh_id != orphan
    assert (
        check.frozen_request.question_request.question_run_id
        != frozen.frozen_request.question_request.question_run_id
    )
    with service.dispatch_scope(p, successor.pursuit_id):
        assert runtime.goal_gaps.refresh(p, goal.goal_id, key).assessment_id == ready.assessment_id
    assert service.advance_pursuit(p, successor.pursuit_id).status == "achieved"
    assert [owner for owner, _ in contacts] == [original.pursuit_id, successor.pursuit_id]
    observation = read_assignment(service, p, original.pursuit_id)
    assert observation.assignment.status == "achieved"
    assert observation.assignment.pursuit_id == successor.pursuit_id
    assert observation.earlier_runs[0].pursuit_id == original.pursuit_id
    assert observation.observation.evidence_ids == (measurement.evidence_id,)
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    assert service.read_pursuit(p, original.pursuit_id).allowance == stopped.allowance
    assert runtime.decision_service.get(p, decision.decision_id).chosen_option_id == "approve"
    assert store.get_refresh(p, orphan) == frozen
    assert effects.read_bytes() == original_effects
