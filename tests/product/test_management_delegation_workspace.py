"""Exercise the Management query through the signed native Work and Ask boundaries."""

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.execution import AskPreparationContext, WorkDecision, WorkWait
from fyralis.execution.goal_pursuit import GoalPursuitRestartAuthorization, PursuitAllowance
from fyralis.foundation import PrincipalId
from fyralis.product import ProductGoalBrowserHttpApp
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_app_assignment_handoffs import BindCase, ExplicitClient, NoChat
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_product_human_feedback import ORIGIN, SECRET
from tests.support.slack_jira_app import installed
from tests.support.slack_jira_control import Control
from tests.support.slack_jira_simulator import company


class ManagementClient(ExplicitClient):
    def __init__(self, scenario, policy, *, enabled=True, operations=None):
        self.scenario = scenario
        self.app = ProductGoalBrowserHttpApp(
            scenario.runtime,
            policy=policy,
            bearer_secret=SecretStr(SECRET),
            origin=ORIGIN,
            secure_cookie=False,
            shaurya_workspace=enabled,
            operation_availability=operations,
        )
        origin = (b"origin", ORIGIN.encode())
        status, headers, raw = invoke(
            self.app,
            method="POST",
            path="/session",
            headers=(origin, (b"authorization", ("Bearer " + SECRET).encode())),
        )
        assert status == 201
        self.headers = (
            origin,
            (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
            (b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),
        )
        self.loop = asyncio.new_event_loop()


class AwaitCaseScope(Control):
    def next(self, context):
        frame = context.frame
        if frame.plan_history and not any("Confirm case B only" in item for item in frame.messages):
            return WorkDecision(
                kind="wait",
                step_key=frame.request.step_bindings[0].key,
                wait=WorkWait(
                    key="confirm-case-scope",
                    reason="human_decision",
                    question="Which case should this audit cover?",
                    expires_at=frame.request.deadline - timedelta(seconds=1),
                ),
            )
        return super().next(context)


def test_management_follows_explicit_native_work_and_excludes_ordinary_admission(
    connection_factory, tmp_path
):
    with company(tmp_path) as (_, url):
        scenario = installed(
            connection_factory, tmp_path / "workspace", url, AwaitCaseScope(), NoChat(), BindCase()
        )
        path = "/work/management-delegations"
        client = ManagementClient(scenario, scenario.policy)
        try:
            text = (
                "Inspect the case-B audit. If there is no matching issue, "
                "create a Bug in project 55."
            )
            first = client.submit(
                {
                    "request_id": "management-explicit-handoff",
                    "thread_id": "management-original-thread",
                    "question": text,
                    "message_text": text,
                    "message_intent": "start_work",
                }
            )
            workflow = first["message_receipt"]["workflow"]
            assert client.call("GET", path)["items"] == []
            selected = client.command(workflow, "advance")
            work_id = selected["trial_work_id"]
            assert work_id == first["conversation_id"]
            listing = client.call("GET", path)
            assert listing["scope"] == "personal"
            assert listing["items"][0]["work_id"] == work_id
            assert listing["items"][0]["instruction"] == text
            assert listing["items"][0]["thread_id"] == "management-original-thread"
            assert listing["counts"]["open"] == 1
            work_path = "/work/" + work_id
            native = client.call("GET", work_path)["work"]
            assert native["status"] == "queued"
            worker = scenario.host.work
            for _ in range(5):
                waiting = worker.tick(scenario.principal, work_id)
                if waiting.status == "waiting":
                    break
            assert waiting.status == "waiting"
            inbox = client.call("GET", path)
            assert inbox["counts"]["needs_my_input"] == inbox["counts"]["waiting"] == 1
            assert inbox["items"][0]["next_action"] == "Which case should this audit cover?"
            reply = {
                "command_id": "answer-management-scope",
                "expected_version": waiting.version,
                "kind": "reply",
                "message": "Confirm case B only.",
                "wait_key": "old-scope",
            }
            assert (
                invoke(
                    client.app,
                    method="POST",
                    path=work_path + "/control",
                    headers=client.headers,
                    body=reply,
                )[0]
                == 409
            )
            client.call("POST", work_path + "/control", {**reply, "wait_key": "confirm-case-scope"})
            assert client.call("GET", path)["counts"]["needs_my_input"] == 0
            for _ in range(25):
                completed = worker.tick(scenario.principal, work_id)
                if completed.status == "completed":
                    break
            assert completed.status == "completed", completed.model_dump_json()
            success = client.call("GET", path)
            assert success["items"][0]["work_id"] == work_id
            assert success["counts"]["verified"] == 1
            assert success["counts"]["open"] == 0

            next_request = client.submit(
                {
                    "request_id": "management-cancelled-handoff",
                    "question": text,
                    "message_text": text,
                    "message_intent": "start_work",
                }
            )
            cancelled_id = client.command(next_request["message_receipt"]["workflow"], "advance")[
                "trial_work_id"
            ]
            client.call(
                "POST",
                f"/work/{cancelled_id}/control",
                {
                    "command_id": "cancel-management-case",
                    "expected_version": 1,
                    "kind": "cancel",
                },
            )
            closed = client.call("GET", path)
            assert {item["work_id"]: item["status"] for item in closed["items"]} == {
                cancelled_id: "cancelled",
                work_id: "completed",
            }
            assert closed["counts"]["open"] == 0

            prepared = scenario.service.store.read(scenario.principal, workflow["authoring_id"])
            ordinary_id = "routine-work-admission"
            ordinary = worker.prepare_command(
                scenario.principal,
                prepared.command.model_copy(
                    update={
                        "command_id": ordinary_id,
                        "context": AskPreparationContext(question_run_id=ordinary_id),
                        "selection": prepared.method,
                    }
                ),
            )
            assert ordinary.status == "queued"
            assert client.call("GET", f"/work/{ordinary_id}")["work"]["status"] == "queued"
            assert {item["work_id"] for item in client.call("GET", path)["items"]} == {
                work_id,
                cancelled_id,
            }

        finally:
            client.close()


def test_management_get_preserves_personal_scope_and_workspace_boundary(
    connection_factory, tmp_path
):
    with company(tmp_path) as (_, url):
        scenario = installed(
            connection_factory, tmp_path / "workspace", url, NoChat(), NoChat(), BindCase()
        )
        path = "/work/management-delegations"
        workspace = "/work/staff-cases/workspace"
        restricted = ManagementClient(
            scenario,
            scenario.policy,
            operations={"ask": False, "work": False},
        )
        try:
            assert restricted.call("GET", workspace)["workflows"] == []
        finally:
            restricted.close()
        client = ManagementClient(scenario, scenario.policy)
        try:
            workflows = client.call("GET", workspace)["workflows"]
            assert [(row["kind"], row["subscriptions"]) for row in workflows] == [
                ("management", []),
            ]
            detail = client.call("GET", workspace + "/management")
            assert detail["kind"] == "management" and detail["subscription_id"] is None
            text = "Inspect the case-B audit."
            admitted = client.submit(
                {
                    "request_id": "management-private-origin",
                    "question": text,
                    "message_text": text,
                    "message_intent": "start_work",
                }
            )
            work_id = client.command(admitted["message_receipt"]["workflow"], "advance")[
                "trial_work_id"
            ]
            assert [item["work_id"] for item in client.call("GET", path)["items"]] == [work_id]
        finally:
            client.close()
        other = scenario.policy.model_copy(
            update={
                "principal": scenario.principal.model_copy(
                    update={
                        "principal_id": PrincipalId("another-operator"),
                    }
                ),
            }
        )
        for policy, enabled in ((other, True), (scenario.policy, False)):
            observer = ManagementClient(scenario, policy, enabled=enabled)
            try:
                status, _, raw = invoke(
                    observer.app, method="GET", path=path, headers=observer.headers
                )
                if enabled:
                    assert status == 200 and json.loads(raw)["items"] == []
                    assert observer.call("GET", workspace)["workflows"] == []
                else:
                    assert status == 404
            finally:
                observer.close()
        historical = ManagementClient(
            scenario,
            scenario.policy,
            operations={"ask": False, "work": False},
        )
        try:
            assert [row["kind"] for row in historical.call("GET", workspace)["workflows"]] == [
                "management",
            ]
            assert [item["work_id"] for item in historical.call("GET", path)["items"]] == [work_id]
        finally:
            historical.close()


def test_management_groups_native_goal_successor_under_the_original_assignment(goal_company):
    runtime, host, principal, goal, coordinator, seed, _ = goal_company
    policy = GoalHostPolicy(
        principal=principal,
        actor_object_id=seed.actor.object_id,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    runtime.goal_graphs._reader_authorizer = policy.product_goal_authorizer
    host.source_guard = lambda: None
    client = ManagementClient(SimpleNamespace(runtime=runtime, host=host), policy)
    try:
        text = "Pursue this goal."
        opening = client.submit(
            {
                "request_id": "management-goal-origin",
                "thread_id": "management-goal-thread",
                "question": text,
                "message_text": text,
                "goal_id": goal.goal_id,
            }
        )
        root = opening["message_receipt"]["goal_pursuit"]
        root_id = root["pursuit_id"]
        stopped = coordinator.control_pursuit(
            principal,
            root_id,
            command_id="retire-original-pursuit",
            expected_version=root["version"],
            kind="cancel",
        )
        restart = GoalPursuitRestartAuthorization(
            authorization_id="management-test-successor",
            predecessor_id=root_id,
            principal=principal,
            goal_id=goal.goal_id,
            goal_version=goal.version_id,
            retained_unsettled_requests=stopped.allowance.unsettled,
            assessment_only=True,
            allowance=PursuitAllowance(
                model_limit=5,
                tool_limit=0,
                deadline=host.clock.now() + timedelta(minutes=10),
            ),
        )
        host.pursuit_restart_authorizer = lambda *_: restart
        successor = coordinator.restart_pursuit(
            principal,
            root_id,
            command_id="restart-management-pursuit",
            expected_version=stopped.version,
            authorization_id=restart.authorization_id,
        )
        assert successor.pursuit_id != root_id
        current = client.call("GET", "/work/management-delegations")
        assert current["counts"]["open"] == 1
        assert len(current["items"]) == 1
        row = current["items"][0]
        assert (row["id"], row["status"], row["kind"]) == (root_id, "active", "goal_assignment")
        assert row["instruction"] == text and row["thread_id"] == "management-goal-thread"
        detail = client.call("GET", "/work/assignments/" + root_id)
        assert detail["assignment"]["pursuit_id"] == successor.pursuit_id
    finally:
        client.close()
