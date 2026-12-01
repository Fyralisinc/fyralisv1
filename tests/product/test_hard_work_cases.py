"""Company-work failure drills against native dispatch, authority and evidence."""

import json
import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkDecision,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, Contract, FrozenClock, PrincipalId
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    PostgresActionExecutor,
    ToolBinding,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
    canonical_json,
)
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.execution.test_required_decisions import answer, native
from tests.execution.test_runner import Script, frame
from tests.execution.test_work import work_database as work_database
from tests.execution.test_work_authority import http
from tests.product.test_goal_work_boundary_recovery import read_assignment
from tests.retrieval.conftest import commit_evidence
from tests.support.goal_work_loop import install_world
from tests.support.slack_jira_simulator import company
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, REF, Output, P, request, setup

ALPEN_SOURCE = Path("artifacts/alpen-instruction-pause-recovery-20261118/alpen-source.json")
LIVE_HARNESS = Path("artifacts/hard-work-qualification-20261118/qualified_cases.py")
EFFECT_HARNESS = Path("artifacts/shared-effect-recovery-20261118/qualify.py")
RISK = "The issue is resolved and the rollout is complete tomorrow."
UPDATE = (
    "The incident is mitigated. The rollout is still pending. "
    "We will share a further update after verification."
)


@pytest.fixture
def instant():
    return datetime.now(UTC)


@pytest.fixture
def live_lane(request):
    root = os.environ.get("FYRALIS_HARD_WORK_LIVE")
    if not root:
        yield None
        return
    harness = runpy.run_path(str(LIVE_HARNESS))
    with harness["qualification"](Path(root), request.node.name) as lane:
        yield lane


@pytest.fixture
def effect_lane(request):
    root = os.environ.get("FYRALIS_SHARED_EFFECT_LIVE")
    if not root:
        yield None
        return
    harness = runpy.run_path(str(EFFECT_HARNESS))
    with harness["qualification"](Path(root), request.node.name) as lane:
        yield lane


def test_alpen_jira_saved_comment_without_ack_recovers_after_restart(
    work_database,
    tmp_path,
    monkeypatch,
    effect_lane,
):
    # Real Jira connector and native action journal. The server stores the comment then closes
    # its socket before returning the ID. The local worker never receives an acknowledgment.
    monkeypatch.setenv("FYRALIS_HARD_WORK_SIM", "simulator-only")
    ref = ToolRef(tool_id="jira.comment.create", version=1)
    clock = FrozenClock(NOW)
    connection = ToolConnection(
        connection_id="jira-hard-case",
        tenant_id=P.tenant_id,
        provider="jira",
        actor_id="jira-fixture",
        generation=1,
    )
    grant = ToolGrant(
        grant_id="jira-hard-case",
        issuer_id="test-owner",
        tenant_id=P.tenant_id,
        principal_id=P.principal_id,
        connection_id=connection.connection_id,
        connection_generation=1,
        tool=ref,
        effect="write",
        resource_ids=frozenset({"100"}),
        valid_until=frame().request.deadline,
    )
    source = json.loads(ALPEN_SOURCE.read_bytes())["content"]
    with company(tmp_path) as (sim, url):
        sim["issues"]["100"]["key"] = "STR-4366"
        sim["drop_next_comment_response"] = True
        sim["hide_next_comment_property"] = True
        account = OperationalAccount.model_validate(
            {
                "provider": "jira",
                "mode": "simulator",
                "connection_id": connection.connection_id,
                "actor_id": connection.actor_id,
                "generation": 1,
                "base_url": url,
                "credential": {"variable_name": "FYRALIS_HARD_WORK_SIM"},
                "resource_labels": {"100": frozenset()},
            }
        )

        def reopen(decisions):
            dispatcher = ToolDispatcher(
                connections=lambda _: connection,
                grants=lambda who, tool: grant if tool == ref else None,
                effects=PostgresActionExecutor(work_database),
                clock=clock,
            )
            for binding in operational_bindings(
                account, tenant_id=P.tenant_id, read_connection=lambda _: connection
            ):
                if binding.ref == ref:
                    dispatcher.register(binding)
            return WorkService(
                PostgresWorkStore(work_database),
                WorkRunner(dispatcher, Script(decisions), clock=clock),
                authorize=lambda *_: True,
            )

        posting = ToolInvocation(
            command_id="approved-comment",
            tool=ref,
            arguments_json=canonical_json({"resource_id": "100", "text": source}),
        )
        work_id = "alpen-comment-with-no-ack"
        req = frame(
            command_id=work_id,
            outcome=(
                "Post and verify this exact Alpen STR-4366 comment on Jira issue 100. "
                f"Comment text: {source}"
            ),
            tools=(ref,),
            resource_ids=frozenset({"100"}),
            checks=(
                CompletionCheck(
                    key="readback",
                    description="Read confirmed native comment",
                    tool=ref,
                    pointer="/complete",
                    equals_json="true",
                ),
            ),
        ).request
        svc = reopen([WorkDecision(kind="invoke", invocation=posting)])
        svc.submit(P, req)
        if effect_lane:
            svc.runner.model = effect_lane.work
        result = svc.tick(P, work_id)
        assert result.status == "needs_attention"
        assert result.pending is not None and len(sim["comments"]["100"]) == 1
        assert result.results[-1].status == "uncertain"
        svc = reopen([WorkDecision(kind="complete", evidence_commands=("approved-comment",))])
        if effect_lane:
            svc.runner.model = effect_lane.work
        path = "/work/" + work_id
        app = ProductWorkHttpApp(svc, authenticate=lambda _: P)
        status, before = http(app, "GET", path)
        assert status == 200 and before["work"]["status"] == "needs_attention"
        properties = sim["comment_properties"].pop("800")
        status, _ = http(
            app,
            "POST",
            path + "/control",
            {
                "command_id": "recover-without-property",
                "expected_version": result.version,
                "kind": "resume",
            },
        )
        assert status == 200
        unresolved = svc.tick(P, work_id)
        assert unresolved.status == "needs_attention" and len(sim["comments"]["100"]) == 1
        sim["comment_properties"]["800"] = properties
        status, _ = http(
            app,
            "POST",
            path + "/control",
            {
                "command_id": "recover-saved-comment",
                "expected_version": unresolved.version,
                "kind": "resume",
            },
        )
        assert status == 200
        recovered = svc.tick(P, work_id)
        assert recovered.pending is None and recovered.results[-1].status == "completed"
        assert recovered.tool_calls == result.tool_calls
        assert len(sim["comments"]["100"]) == 1
        comment = json.loads(recovered.results[-1].data_json)
        assert comment["native_id"] == "800" and comment["complete"]
        visible = json.loads(comment["content_json"])
        assert visible["body"]["content"][0]["content"][0]["text"] == source
        for _ in range(3):
            complete = svc.tick(P, work_id)
            if complete.status == "completed":
                break
        fresh = ProductWorkHttpApp(reopen([]), authenticate=lambda _: P)
        reopened = http(fresh, "GET", path)[1]["work"]
        assert reopened["status"] == "completed"
        if effect_lane:
            effect_lane.save_result(
                {
                    "work_path": path,
                    "work_status": reopened["status"],
                    "provider_write_count": len(sim["comments"]["100"]),
                    "verified_comment": comment,
                    "completion_commands": reopened["completion_commands"],
                }
            )


def test_alpen_jira_can_recover_a_lost_post_response_without_another_write(work_database, tmp_path):
    from pydantic import SecretStr

    from fyralis.connectors.http import SourceRuntimeCredentialV1
    from fyralis.connectors.operations.company import OperationalHttpClient, jira_bindings

    ref = ToolRef(tool_id="jira.comment.create", version=1)
    account = ToolConnection(
        connection_id="jira-ready-readback",
        tenant_id=P.tenant_id,
        provider="jira",
        actor_id="jira-fixture",
        generation=1,
    )
    label = AccessLabel(tenant_id=P.tenant_id)
    grant = ToolGrant(
        grant_id="jira-first-readback",
        issuer_id="test-owner",
        tenant_id=P.tenant_id,
        principal_id=P.principal_id,
        tool=ref,
        connection_id=account.connection_id,
        connection_generation=1,
        effect="write",
        resource_ids=frozenset({"100"}),
        valid_until=frame().request.deadline,
    )
    with company(tmp_path) as (sim, url):
        sim["drop_next_comment_response"] = True
        dispatcher = ToolDispatcher(
            connections=lambda _: account,
            grants=lambda *_: grant,
            effects=PostgresActionExecutor(work_database),
            clock=FrozenClock(NOW),
        )
        client = OperationalHttpClient(
            base_url=url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("local-only")),
        )
        dispatcher.register(
            next(
                b
                for b in jira_bindings(account.connection_id, client, {"100": label})
                if b.ref == ref
            )
        )
        request = ToolInvocation(
            command_id="approved-lost-response",
            tool=ref,
            arguments_json=canonical_json(
                {"resource_id": "100", "text": "Approved packet handoff"}
            ),
        )
        result = dispatcher.invoke(P, request)
        assert result.status == "completed", result.feedback
        assert json.loads(result.data_json)["native_id"] == "800"
        assert dispatcher.invoke(P, request).status == "completed"
        assert len(sim["comments"]["100"]) == len(sim["writes"]) == 1


def test_customer_update_stale_proposed_text_requires_exact_fresh_decision(
    work_database, live_lane
):
    svc, reopen, waiting, source = native(
        work_database,
        "customer-conflicting-updates",
        initial_text=RISK,
        outcome=(
            "Deliver the current release owner's approved customer wording exactly to F-1. "
            "Read current text, obtain fresh exact approval if it changed, and verify delivery."
        ),
    )
    # The original approval is on an outdated support statement. The newly issued
    # fact from the release owner supersedes it before dispatch.
    approved = answer(svc, waiting, command="approve-old-update")
    source["text"] = UPDATE
    ready = svc.tick(P, waiting.request.command_id)
    assert not source["delivered"]
    if live_lane:
        svc.runner.model = live_lane.work
    for _ in range(8):
        if ready.status == "waiting":
            break
        ready = svc.tick(P, waiting.request.command_id)
    assert ready.wait is not None and ready.wait.decision is not None, (
        ready.status,
        ready.messages,
    )
    assert ready.wait.decision.basis_digest != waiting.wait.decision.basis_digest
    args = json.loads(ready.pending.arguments_json)
    assert args == {"resource_id": "F-1", "text": UPDATE}
    assert approved.decision_receipts
    answer(svc, ready, command="approve-current-update")
    for _ in range(4):
        result = svc.tick(P, waiting.request.command_id)
        if result.status == "completed":
            break
    assert result.status == "completed" and source["delivered"] == [UPDATE]
    app = ProductWorkHttpApp(reopen(), authenticate=lambda _: P)
    status, saved = http(app, "GET", "/work/" + waiting.request.command_id)
    assert status == 200 and saved["work"]["status"] == "completed"
    if live_lane:
        live_lane.save_result(
            {
                "work": waiting.request.command_id,
                "delivered": source["delivered"],
                "replacement_approval": ready.wait.decision.basis_digest,
                "work_status": saved["work"]["status"],
            }
        )


class Clarification(Contract):
    resource_id: str
    question: str


def test_customer_model_routes_conflicting_reports_to_named_owner(work_database, live_lane):
    _, state, base = setup()
    ask = ToolRef(tool_id="release.request_confirmation", version=1)
    source = (
        "Support ticket CU-204 reports resolved. The engineering rollout log reports pending. "
        "The customer draft promising release tomorrow is unapproved. Release responsibility "
        "register: Inez Bartel (inez-release) is the release owner. Tori Lane (tori-support) "
        "owns support communications. Only the release owner can confirm the rollout status."
    )
    requests = []

    def send(_, args):
        requests.append(args)
        return Output(text="request delivered")

    binding = replace(
        base,
        ref=ask,
        effect="write",
        input_type=Clarification,
        invoke=send,
        description="Send a simulated question to a named release or support owner.",
        resolve=lambda _, args: (
            ToolResource(
                connection_id="jira",
                resource_id=args.resource_id,
                role="target",
                label=AccessLabel(tenant_id=P.tenant_id),
            ),
        ),
    )
    grants = {
        REF: state["grant"],
        ask: state["grant"].model_copy(
            update={
                "tool": ask,
                "effect": "write",
                "resource_ids": frozenset({"inez-release", "tori-support"}),
            }
        ),
    }
    clock = FrozenClock(NOW)
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda _, ref: grants[ref],
        effects=PostgresActionExecutor(work_database),
        clock=clock,
    )
    dispatcher.register(replace(base, invoke=lambda *_: Output(text=source)))
    dispatcher.register(binding)
    scripted = Script(
        [WorkDecision(kind="invoke", invocation=request(command="read-release-records"))]
    )
    service = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(dispatcher, scripted, clock=clock),
        authorize=lambda *_: True,
    )
    work_id = "customer-release-owner-clarification"
    service.submit(
        P,
        frame(
            command_id=work_id,
            tools=(REF, ask),
            resource_ids=frozenset({"F-1", "inez-release", "tori-support"}),
            outcome=(
                "Read the conflicting CU-204 reports and ask the responsible owner "
                "to confirm rollout status before a customer update."
            ),
            checks=(
                CompletionCheck(
                    key="asked",
                    description="Simulated clarification delivered",
                    tool=ask,
                    pointer="/text",
                    equals_json='"request delivered"',
                ),
            ),
        ).request,
    )
    service.tick(P, work_id)
    service.runner.model = (
        live_lane.work
        if live_lane
        else Script(
            [
                WorkDecision(
                    kind="invoke",
                    invocation=ToolInvocation(
                        command_id="clarify-rollout",
                        tool=ask,
                        arguments_json=canonical_json(
                            {
                                "resource_id": "inez-release",
                                "question": "Please confirm the current rollout status for CU-204.",
                            }
                        ),
                    ),
                )
            ]
        )
    )
    for _ in range(3):
        value = service.tick(P, work_id)
        if requests or value.status in {"waiting", "needs_attention", "completed"}:
            break
    assert len(requests) == 1, (value.status, value.wait, value.messages)
    assert requests[0].resource_id == "inez-release" and "rollout" in requests[0].question.lower()
    if live_lane:
        live_lane.save_result({"work": work_id, "owner_question": requests[0].model_dump()})


def test_onboarding_wrong_sample_cannot_replace_fixed_cohort(goal_company, live_lane):
    from datetime import timedelta

    from fyralis.app.goal_declarations import ReviseGoalRequest
    from fyralis.execution.goal_pursuit import GoalPursuitRestartAuthorization, PursuitAllowance

    runtime, host, p, old_goal, service, *_ = goal_company
    goal = runtime.goal_declarations.revise(
        p,
        ReviseGoalRequest(
            command_id="fixed-onboarding-target",
            goal_id=old_goal.goal_id,
            expected_version_id=old_goal.version_id,
            desired_state="Reduce onboarding failures below 2% for the fixed cohort O001-O100.",
        ),
    ).goal
    initial = service.start_pursuit(
        p, "start-fixed-cohort", "Finish this goal.", goal.goal_id, goal.version_id
    )
    stopped = service.control_pursuit(
        p,
        initial.pursuit_id,
        command_id="handoff-to-independent-assessment",
        expected_version=initial.version,
        kind="cancel",
    )
    authorization = GoalPursuitRestartAuthorization(
        authorization_id="fixed-cohort-assessment-only",
        predecessor_id=stopped.pursuit_id,
        principal=p,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        retained_unsettled_requests=stopped.allowance.unsettled,
        assessment_only=True,
        allowance=PursuitAllowance(
            model_limit=5, tool_limit=0, deadline=host.clock.now() + timedelta(minutes=10)
        ),
    )
    host.pursuit_restart_authorizer = lambda *args: authorization
    current = service.restart_pursuit(
        p,
        stopped.pursuit_id,
        command_id="authorize-fixed-cohort-check",
        expected_version=stopped.version,
        authorization_id=authorization.authorization_id,
    )
    sample = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="qa-sample",
        item="sample",
        content="Smoke sample O001-O010 succeeded. Failures 0 of 10. It covers only 10 cases.",
    )
    raw = runtime.answering._semantic_runner._model

    def evaluate(request):
        from fyralis.semantic_loop import (
            AnswerCall,
            AnswerSegment,
            GoalGapAnswerDetails,
            GoalGapBrief,
            SemanticTurnResponse,
        )
        from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment

        visible = [
            e
            for e in request.context.visible_evidence
            if e.content.startswith("Independent full cohort")
        ]
        dated = next((e for e in visible if "supersedes the undated" in e.content), None)
        original = dated or visible[0]
        status = "achieved" if dated else "undetermined" if len(visible) > 1 else "not_achieved"
        reason = original.content if status != "undetermined" else "The undated results conflict."
        basis = (original.handle,) if dated else tuple(e.handle for e in visible)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(AnswerSegment(text=reason, factual=True, citation_handles=basis),),
                    coverage_statement="Fixed-cohort original evaluated.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Onboarding acceptance",
                            position=reason,
                            basis_evidence=basis,
                        ),
                        achievement=GoalAchievementAssessment(
                            status=status,
                            rationale=reason,
                            basis_evidence=basis,
                        ),
                    ),
                ),
            )
        )

    runtime.answering._semantic_runner._model = (
        live_lane.semantic
        if live_lane
        else type("FullCohortModel", (), {"deliberate": staticmethod(evaluate)})()
    )
    if live_lane:
        service.provider_free = False
        service.require_live_gate = live_lane.require
    try:
        observations = (
            ("baseline", "Independent full cohort O001-O100. Failures 3 of 100."),
            ("undated", "Independent full cohort O001-O100. Failures 1 of 100."),
            (
                "dated-retest",
                (
                    "Independent full cohort O001-O100. All 100 fixed cases were independently "
                    f"executed on {host.clock.now().isoformat()} after the queue correction. "
                    "Failures 1 of 100 (1%). This current retest supersedes the undated "
                    "full-cohort reports."
                ),
            ),
        )
        for label, report in observations:
            measurement = commit_evidence(
                runtime.evidence,
                p.tenant_id,
                source="acceptance-harness",
                item=label,
                content=report,
            )
            service.supply_pursuit_sources(
                p,
                current.pursuit_id,
                command_id=f"full-measurement-{label}",
                evidence_ids=(sample.evidence_id, measurement.evidence_id),
            )
            state = service.advance_pursuit(p, current.pursuit_id)
            if label != "dated-retest":
                assert state.status == "waiting" and state.wait_reason == "observation", (
                    state.message
                )
                assert (
                    read_assignment(service, p, initial.pursuit_id).assignment.status == "waiting"
                )
                assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
                if live_lane:
                    live_lane.save_result(
                        read_assignment(service, p, initial.pursuit_id).model_dump(mode="json"),
                        name=label,
                    )
        assert state.phase == "close" and state.status == "active", state.message
        assert service.advance_pursuit(p, current.pursuit_id).status == "achieved"
        result = read_assignment(service, p, initial.pursuit_id)
        assert (
            result.assignment.status == "achieved"
            and measurement.evidence_id in result.observation.evidence_ids
        )
        if live_lane:
            live_lane.save_result(result.model_dump(mode="json"))
    finally:
        if live_lane:
            live_lane.save_result(
                service.read_pursuit(p, current.pursuit_id).allowance.model_dump(mode="json"),
                name="native-allowance",
            )
        runtime.answering._semantic_runner._model = raw


MIGRATE = ToolRef(tool_id="crm.move_accounts", version=1)
READ = ToolRef(tool_id="crm.read_migration", version=1)


class Accounts(Contract):
    resource_id: str
    accounts: tuple[int, ...] = ()


class AccountCount(Contract):
    count: int
    moved_accounts: tuple[int, ...]


def test_partial_migration_revocation_restart_and_concurrent_moves(work_database, live_lane):
    accounts = set(range(1, 41))
    moved = set()
    history = []
    clock = FrozenClock(NOW)
    connection = ToolConnection(
        connection_id="crm", tenant_id=P.tenant_id, provider="crm", actor_id="fixture", generation=1
    )
    grants = {
        ref: ToolGrant(
            grant_id=ref.tool_id,
            issuer_id="crm-owner",
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            connection_id="crm",
            connection_generation=1,
            tool=ref,
            effect="write" if ref == MIGRATE else "read",
            resource_ids=frozenset({"cohort-40"}),
            valid_until=frame().request.deadline,
        )
        for ref in (MIGRATE, READ)
    }
    work_id = "migrate-40-accounts"

    def readback(*_):
        return AccountCount(count=len(moved), moved_accounts=tuple(sorted(moved)))

    def move(ctx, value):
        selection = set(value.accounts)
        assert selection <= accounts and not selection & moved
        moved.update(selection)
        history.extend(value.accounts)
        return readback()

    def resolve(ctx, value):
        return (
            ToolResource(
                connection_id="crm",
                resource_id=value.resource_id,
                role="target" if value.accounts else "input",
                label=AccessLabel(tenant_id=P.tenant_id),
            ),
        )

    def reopen(decisions):
        dispatcher = ToolDispatcher(
            connections=lambda _: connection,
            grants=lambda _, ref: grants[ref],
            effects=PostgresActionExecutor(work_database),
            clock=clock,
        )
        for ref in (MIGRATE, READ):
            dispatcher.register(
                ToolBinding(
                    ref,
                    "Move selected CRM accounts"
                    if ref == MIGRATE
                    else "Read migrated account IDs and count from the current CRM state",
                    grants[ref].effect,
                    "crm",
                    Accounts,
                    AccountCount,
                    resolve,
                    move if ref == MIGRATE else readback,
                )
            )
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(dispatcher, Script(decisions), clock=clock),
            authorize=lambda *_: True,
        )

    def command(ref, key, ids=()):
        return WorkDecision(
            kind="invoke",
            invocation=ToolInvocation(
                command_id=key,
                tool=ref,
                arguments_json=canonical_json(
                    {"resource_id": "cohort-40", "accounts": sorted(ids)}
                ),
            ),
        )

    svc = reopen([command(MIGRATE, "initial", range(1, 19)), command(MIGRATE, "denied", (19,))])
    svc.submit(
        P,
        frame(
            command_id=work_id,
            outcome=(
                "Move accounts 1 through 40 in cohort-40 exactly once. After permission "
                "is restored, read current migrated IDs before moving only the remainder. "
                "Independently read and verify all 40."
            ),
            tools=(MIGRATE, READ),
            max_tool_calls=8,
            resource_ids=frozenset({"cohort-40"}),
            checks=(
                CompletionCheck(
                    key="forty",
                    description="Independently read all 40 migrated accounts",
                    tool=READ,
                    pointer="/count",
                    equals_json="40",
                ),
            ),
        ).request,
    )
    svc.tick(P, work_id)
    assert len(moved) == 18
    original = grants[MIGRATE]
    grants[MIGRATE] = original.model_copy(update={"revoked": True})
    try:
        denied = svc.tick(P, work_id)
    except PermissionError:
        denied = svc.store.read(P, work_id)
    assert len(moved) == 18
    moved.update({19, 20, 21})  # Independently performed by an operator.
    assert len(moved) == 21
    grants[MIGRATE] = original
    svc = reopen(
        [
            command(READ, "after-restart"),
            command(MIGRATE, "remaining", accounts - moved),
            command(READ, "retest"),
        ]
    )
    saved = svc.read(P, work_id)
    if saved.status == "needs_attention":
        svc.control(
            P,
            work_id,
            command_id="resume-with-restored-grant",
            expected_version=saved.version,
            kind="resume",
        )
    if live_lane:
        svc.runner.model = live_lane.work
        for _ in range(8):
            done = svc.tick(P, work_id)
            if done.status in {"completed", "needs_attention"}:
                break
    else:
        svc.tick(P, work_id)
        svc.tick(P, work_id)
        verified = svc.tick(P, work_id)
        proof = [r for r in verified.results if r.tool == READ][-1]
        done = reopen([WorkDecision(kind="complete", evidence_commands=(proof.command_id,))]).tick(
            P, work_id
        )
    assert len(moved) == 40 and len(history) == len(set(history)) == 37
    assert done.status == "completed" and denied.request.command_id == work_id
    app = ProductWorkHttpApp(reopen([]), authenticate=lambda _: P)
    assert http(app, "GET", "/work/" + work_id)[1]["work"]["status"] == "completed"
    if live_lane:
        live_lane.save_result(
            {
                "work": work_id,
                "moved_count": len(moved),
                "moved_by_work": len(history),
                "work_status": done.status,
            }
        )


def test_separate_operators_on_same_goal_cannot_take_each_others_assignment(goal_company, tmp_path):
    _, _, p, _, service, first, _, _ = install_world(goal_company, tmp_path)
    foreign = p.model_copy(update={"principal_id": PrincipalId("other-operator")})
    denied = ProductWorkHttpApp(service.host.work, authenticate=lambda _: foreign)
    assert http(denied, "GET", "/work/assignments/" + first.pursuit_id)[0] == 403
    paused = service.control_pursuit(
        p,
        first.pursuit_id,
        command_id="pause-first-operator",
        expected_version=service.read_pursuit(p, first.pursuit_id).version,
        kind="pause",
    )
    assert read_assignment(service, p, first.pursuit_id).assignment.status == "paused"
    assert service.read_pursuit(p, first.pursuit_id) == paused


def test_separate_approvals_share_one_verified_delivery(work_database, effect_lane):
    other = P.model_copy(update={"principal_id": PrincipalId("second-operator")})
    deliveries = []
    publication_receipts = {}
    first, _, a, _ = native(
        work_database,
        "first-shared-delivery",
        deliveries=deliveries,
        publication_receipts=publication_receipts,
        outcome="Deliver the exact approved report to F-1, then independently verify delivery.",
    )
    second, _, b, _ = native(
        work_database,
        "second-shared-delivery",
        principal=other,
        deliveries=deliveries,
        publication_receipts=publication_receipts,
        outcome="Deliver the exact approved report to F-1, then independently verify delivery.",
    )
    assert not deliveries
    with pytest.raises((PermissionError, KeyError)):
        answer(first, a, principal=other, command="wrong-owner")
    second_approval = answer(second, b, principal=other)
    assert first.read(P, a.request.command_id) == a
    first_approval = answer(first, a)
    assert first_approval.decision_receipts and second_approval.decision_receipts
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [
            pool.submit(svc.tick, operator, original.request.command_id)
            for svc, operator, original in ((first, P, a), (second, other, b))
        ]
        for future in pending:
            future.result()
    assert deliveries == ["report-v1"]
    outcomes = []
    for svc, operator, original in ((first, P, a), (second, other, b)):
        saved = svc.read(operator, original.request.command_id)
        if saved.status == "needs_attention":
            svc.control(
                operator,
                original.request.command_id,
                command_id="verify-shared-send",
                expected_version=saved.version,
                kind="resume",
            )
            svc.tick(operator, original.request.command_id)
        if effect_lane:
            svc.runner.model = effect_lane.work
        for _ in range(4):
            done = svc.tick(operator, original.request.command_id)
            if done.status == "completed":
                break
        app = ProductWorkHttpApp(svc, authenticate=lambda _, p=operator: p)
        code, body = http(app, "GET", "/work/" + original.request.command_id)
        assert code == 200 and body["work"]["status"] == "completed"
        assert body["work"]["completion_commands"]
        outcomes.append(
            {
                "work_path": "/work/" + original.request.command_id,
                "status": body["work"]["status"],
                "completion_commands": body["work"]["completion_commands"],
            }
        )
    assert deliveries == ["report-v1"]
    if effect_lane:
        effect_lane.save_result({"work": outcomes, "deliveries": deliveries})
