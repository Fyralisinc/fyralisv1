"""Explicit current-state proof is feasible before the Goal launches a write."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_declarations import ReviseGoalRequest
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from tests.product import test_goal_work_recovery_journey as journey
from tests.product.test_goal_work_recovery_journey import (
    ALP_644_ISSUE_PROFILE,
    ANSWER,
    COMMENT,
    ISSUE,
    JIRA_ISSUE,
    POST,
    PROFILES,
    QUESTION,
    READBACK,
    RECIPIENT,
    SOURCE,
    WORK_PROOF_COMMENT_PROFILE,
    BrowserRoutes,
    ControlledModel,
    setup,
)
from tests.retrieval.conftest import principal, register_object
from tests.support.slack_jira_simulator import adf, company


@pytest.mark.parametrize("case", ["historical-verifier", "omitted-target", "supported-verifier"])
def test_native_goal_requires_authoritative_exact_current_verifier(
    connection_factory, tmp_path, tenant, instant, monkeypatch, case
):
    monkeypatch.setenv("FYRALIS_JOURNEY_TEST_SIM", "loopback-only")
    clock = FrozenClock(instant)
    model = ControlledModel()
    model.exact_verification = model.native_work_proof = True
    model.alp_644 = case != "supported-verifier"
    model.needs_partner_confirmation = case == "omitted-target"
    model.issue_key = "ALP-644" if model.alp_644 else "OPS-100"
    model.source = SOURCE.replace("OPS-100", model.issue_key)
    seed = compose_runtime(connection_factory, model, clock=clock)
    p = principal(tenant)
    owner = register_object(
        seed.objects, tenant, "Company", "company", kind=ObjectKind.ORGANIZATION
    )
    operator = register_object(seed.objects, tenant, "Operator", "operator", kind=ObjectKind.PERSON)
    reviewer = register_object(seed.objects, tenant, "Reviewer", "reviewer", kind=ObjectKind.PERSON)
    owners = frozenset({owner.object_id})
    policies = tuple(
        GoalHostPolicy(
            principal=p,
            actor_object_id=actor.object_id,
            company_name="Company",
            product_goal_owner_object_ids=owners,
            declaration_owner_object_ids=owners,
            refresh_owner_object_ids=owners,
            next_owner_object_ids=owners,
            outcome_owner_object_ids=owners,
            decision_owner_object_ids=owners,
        )
        for actor in (operator, reviewer)
    )
    with company(tmp_path, timestamp_seconds=int(instant.timestamp())) as (simulator, url):
        if model.needs_partner_confirmation:
            deliberate = model.deliberate

            def omit_current_goal_condition(turn):
                result = deliberate(turn)
                if turn.goal_next_context is None:
                    return result
                other = turn.goal_next_context.gap_conditions[-1].condition_id
                (call,) = result.calls
                answer = call.goal_next
                return result.model_copy(
                    update={
                        "calls": (
                            call.model_copy(
                                update={
                                    "goal_next": answer.model_copy(
                                        update={
                                            "recommendation": answer.recommendation.model_copy(
                                                update={
                                                    "target_condition_ids": (other,),
                                                }
                                            ),
                                        }
                                    ),
                                }
                            ),
                        )
                    }
                )

            model.deliberate = omit_current_goal_condition

        native_bindings = journey.operational_bindings

        def supported_bindings(*args, **kwargs):
            def comment_is_current(_, invocation, result):
                observed = {"id": invocation.comment_id, "body": adf(result.text)}
                return observed in simulator["comments"].get(invocation.resource_id, [])

            callbacks = (
                {READBACK: comment_is_current}
                if case == "supported-verifier"
                else {
                    JIRA_ISSUE: lambda *_: True
                }  # Current issue identity cannot verify a comment.
            )
            return tuple(
                replace(
                    binding,
                    output_is_current=callbacks[binding.ref],
                    authoritative_output_currentness=True,
                )
                if binding.ref in callbacks
                else binding
                for binding in native_bindings(*args, **kwargs)
            )

        monkeypatch.setattr(journey, "operational_bindings", supported_bindings)
        simulator["issues"][ISSUE]["key"] = model.issue_key
        runtime, host, goal, source = setup(
            connection_factory,
            tmp_path,
            tenant,
            clock,
            *policies,
            url,
            model,
            verification_profiles=(PROFILES[0], WORK_PROOF_COMMENT_PROFILE),
        )
        goal = runtime.goal_declarations.revise(
            p,
            ReviseGoalRequest(
                command_id="request-current-state",
                goal_id=goal.goal_id,
                expected_version_id=goal.version_id,
                desired_state=goal.desired_state,
                success_criteria=tuple(
                    criterion.model_copy(update={"requires_current_state": True})
                    if criterion.key == "jira-notice"
                    else criterion
                    for criterion in goal.success_criteria
                ),
            ),
        ).goal
        employee = BrowserRoutes(runtime, policies[0], tmp_path)
        response = employee.ask(goal)
        pursuit = response["message_receipt"]["goal_pursuit"]["pursuit_id"]
        service = host.goal_completion
        service.supply_pursuit_sources(
            p, pursuit, command_id="handover-original", evidence_ids=(source.evidence_id,)
        )
        worker = host.worker(principal=lambda *_: p)

        def advance_until(ready):
            for _ in range(30):
                state = service.read_pursuit(p, pursuit)
                frame = host.work.read_saved(p, state.work_id) if state.work_id else None
                if ready(state, frame):
                    return state, frame
                assert state.status != "needs_attention", state.message
                worker.run_once(limit=1)
            raise AssertionError("The installed worker did not reach the expected boundary")

        if case == "historical-verifier":
            state, _ = advance_until(lambda *_: bool(model.proposals))
            offered = model.proposals[0]
            assert ALP_644_ISSUE_PROFILE.profile_id in offered.verification_profiles_json
            assert state.work_id is None
            assert state.proposal_revision == 1
            assert "current-state" in state.correction_feedback
            assert not simulator["writes"]
            return

        _, frame = advance_until(
            lambda state, work: (
                state.status == "waiting"
                and work
                and work.wait
                and work.wait.reason == "external_event"
            )
        )
        outgoing = next(result for result in frame.results if result.tool == QUESTION)
        thread = json.loads(outgoing.data_json)
        timestamp = f"{int(instant.timestamp()) + 1}.000001"
        simulator["messages"][timestamp] = {
            "ts": timestamp,
            "user": RECIPIENT,
            "channel": thread["conversation_id"],
            "thread_ts": thread["native_id"],
            "text": ANSWER,
        }
        clock._instant = instant + timedelta(seconds=40)
        _, frame = advance_until(
            lambda _, work: work and work.wait and work.wait.native_decision_id
        )
        assert frame.request.goal_step.criterion_keys == (
            ("jira-notice",) if case == "supported-verifier" else ()
        )
        assert json.loads(frame.pending.arguments_json) == {"resource_id": ISSUE, "text": COMMENT}
        approver = BrowserRoutes(runtime, policies[1], tmp_path)
        decision_path = f"/api/decisions/{frame.wait.native_decision_id}"
        decision = approver.request("GET", decision_path)
        approver.request(
            "POST",
            decision_path + "/commit",
            {
                "command_id": "approve-exact-handover",
                "expected_version": decision["version"],
                "chosen_option_id": "approve",
            },
        )
        if case == "omitted-target":
            _, rejected = advance_until(
                lambda _, work: (
                    any(
                        result.tool == POST and result.status == "rejected"
                        for result in work.results
                    )
                    if work
                    else False
                )
            )
            result = next(result for result in rejected.results if result.tool == POST)
            assert result.feedback.code == "current_state_verifier_required"
            assert not simulator["comments"]
            return

        state, completed = advance_until(lambda state, _: state.status == "achieved")
        detail = employee.request("GET", f"/api/work/assignments/{pursuit}")
        assert detail["assignment"]["assignment_id"] == pursuit
        assert detail["assignment"]["status"] == "achieved"
        assert state.work_id == frame.request.command_id == completed.request.command_id
        assert any(
            result.tool == READBACK and result.status == "completed" for result in completed.results
        )
        assert simulator["comments"] == {ISSUE: [{"id": "800", "body": adf(COMMENT)}]}
