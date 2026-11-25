"""Start from the signed Product Ask surface and read the committed native assignment."""

import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace

from fyralis.app import GoalHostPolicy
from fyralis.app.goal_declarations import CreateGoalRequest
from fyralis.evidence import RevisionCapability
from fyralis.execution.preparation_contracts import BindingProposal
from fyralis.semantic_loop.goals import GoalMeasurementBound, GoalSuccessCriterion
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import commit_evidence
from tests.support.slack_jira_app import SelectionControl, installed, values
from tests.support.slack_jira_simulator import company
from tests.support.unfamiliar_work_journey import Api


class ExplicitClient(Api):
    def __init__(self, scenario, policy):
        self.scenario = scenario
        self.app, _, self.headers = browser(scenario.runtime, policy)
        self.loop = asyncio.new_event_loop()

    def submit(self, request):
        reply = self.call("POST", "/ask", request)
        if reply["status"] in {"pending", "running"}:
            reply = self.call("GET", "/ask/" + reply["conversation_id"] + "/events")
        assert reply["status"] == "completed", reply
        return reply


class NoChat:
    def deliberate(self, *_):
        raise AssertionError("An explicit assignment must not require a generated chat answer")

    def next(self, *_):
        raise AssertionError("An assignment is saved before the worker runs")


class BindCase(SelectionControl):
    def bind(self, request):
        assert "Inspect" in request.command.instruction
        return BindingProposal(status="ready", values=values("B"), explanation="Exact scope supplied")


def test_work_entry_commits_exact_instruction_before_chat_model(connection_factory, tmp_path):
    with company(tmp_path) as (simulator, url):
        scenario = installed(connection_factory, tmp_path/"workspace", url, NoChat(), NoChat(), BindCase())
        client = ExplicitClient(scenario, scenario.policy)
        try:
            text = "Inspect the case-B audit. If there is no matching issue, create a Bug in project 55."
            request = {"request_id":"work-from-explicit-app-entry", "question":text, "message_text":text,
                       "message_intent":"start_work"}
            first = client.submit(request)
            assert first["semantic_calls"] == 0
            workflow = first["message_receipt"]["workflow"]
            assert workflow["instruction"] == text
            selected = client.command(workflow, "advance")
            saved = scenario.host.work.read_saved(scenario.principal, selected["trial_work_id"])
            assert saved.request.command_id == first["conversation_id"]
            assert saved.status == "queued" and saved.request.resource_ids == frozenset(values("B")["resources"])
            retry = client.submit(request)
            assert retry["message_receipt"]["workflow"]["trial_work_id"] == saved.request.command_id
            with connection_factory() as db:
                assert db.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (1,)
            assert simulator["writes"] == []
        finally:
            client.close()


def test_goal_app_command_saves_read_only_watch_with_the_current_declared_original(goal_company):
    runtime, host, principal, _, service, seed, _ = goal_company
    source = "campaign:rivet-audit"
    item = "rivet-torque"
    goal = runtime.goal_declarations.create(principal, CreateGoalRequest(
        command_id="rivet-audit-goal", owner_object_id=seed.company.object_id,
        desired_state="At most two rivet exceptions on the complete 72-record cohort.",
        success_criteria=(GoalSuccessCriterion(
            key="rivet-exceptions", statement="At most two exceptions in the 72-record cohort.",
            proof_source=source, proof_item_key=item, proof_fields={"/total":72},
            measurement=GoalMeasurementBound(path="/exceptions", relation="at_most", value=Decimal(2)),
        ),),
    )).goal
    def publish(revision, exceptions, total):
        return commit_evidence(
            runtime.evidence, principal.tenant_id, source=source, item=item,
            revision=str(revision), order=revision, capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps({"exceptions":exceptions, "total":total}),
        )
    prior = publish(1, 1, 72)
    current = publish(2, 0, 18)
    policy = GoalHostPolicy(principal=principal, actor_object_id=seed.actor.object_id,
                            product_goal_owner_object_ids=frozenset({seed.company.object_id}))
    runtime.goal_graphs._reader_authorizer = policy.product_goal_authorizer
    host.source_guard = lambda: None
    client = ExplicitClient(SimpleNamespace(runtime=runtime,host=host), policy)
    try:
        text = ("Complete this Goal from the current independent audit. If it is incomplete, "
                "wait for a fresh audit. This is an assessment-only request: do not create Work.")
        request = {"request_id":"goal-from-app", "question":text, "message_text":text,
                   "goal_id":goal.goal_id, "goal_version_id":goal.version_id}
        first = client.submit(request)
        assert first["semantic_calls"] == 0
        pursuit = service.read_pursuit(principal, first["message_receipt"]["goal_pursuit"]["pursuit_id"])
        assert pursuit.instruction == text and pursuit.assessment_only
        assert not pursuit.grant.tools and pursuit.allowance.tool_limit == 0 and pursuit.work_id is None
        context = service.assessment_context(principal, goal.goal_id, goal.version_id)
        assert current.evidence_id in context.required_evidence_ids
        assert prior.evidence_id not in context.required_evidence_ids
        eligible = publish(3, 1, 72)
        current_context = service.assessment_context(principal, goal.goal_id, goal.version_id)
        assert eligible.evidence_id in current_context.required_evidence_ids
        assert current.evidence_id not in current_context.required_evidence_ids
        assert client.submit(request)["message_receipt"]["goal_pursuit"]["pursuit_id"] == pursuit.pursuit_id
        with host.connect() as db:
            assert db.execute("SELECT count(*) FROM tool_execution.goal_pursuits").fetchone() == (1,)
            assert db.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
    finally:
        client.close()
