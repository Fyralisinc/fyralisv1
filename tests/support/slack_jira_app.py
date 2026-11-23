"""Normal product installation for isolated Slack/Jira app qualification."""

import json
from dataclasses import replace
from types import SimpleNamespace

from fyralis.app import GoalHostPolicy
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.workflow_authoring import (
    WorkflowAuthoringPolicy,
    WorkflowAuthoringService,
    WorkflowOperator,
)
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowApplicabilityReason,
    WorkflowSelection,
)
from fyralis.foundation import ObjectId
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolRef
from tests.support.slack_jira_scenario import INSTRUCTIONS, RESEARCH, install


def values(letter):
    return {
        "resources": ["case-" + letter, "UMINAR", "UMINAS"]
        + (["project:55", "100"] if letter != "A" else [])
    }


def message(letter):
    method = (
        "Coordinate a scoped Slack exchange"
        if letter == "A"
        else "Research a problem and coordinate its tracking"
    )
    return (
        INSTRUCTIONS[letter]
        + "\nUse the recorded method '"
        + method
        + "'.\nCase inputs: "
        + json.dumps(values(letter))
    )


class AskControl:
    def deliberate(self, request):
        text = request.question_user_message
        if "answer" not in {str(t) for t in request.allowed_tools}:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("Recorded company methods",)),)
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="I will check the recorded method for this request.", factual=False
                        ),
                    ),
                    coverage_statement="Explicit provider-free app interpretation control.",
                    message_interpretation=MessageInterpretation(
                        work_outcome="Complete the requested scoped work",
                        work_kind="execute",
                        work_passage=text,
                        work_values=json.loads(text.split("Case inputs: ", 1)[1]),
                    ),
                ),
            )
        )


class SelectionControl:
    def select(self, request):
        name = (
            "Coordinate a scoped Slack exchange"
            if "retry queue v4" in request.instruction
            else "Research a problem and coordinate its tracking"
        )
        chosen = next(c for c in request.candidates if c.name == name)
        return WorkflowSelection(
            status="applicable",
            selection=chosen.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=chosen.method,
                    reason="Provider-free app control: the recorded method covers the request.",
                    source_refs=chosen.source_refs,
                ),
            ),
        )

    def propose(self, request):
        raise AssertionError("These app cases must use an existing method; no authored fallback")


def installed(
    connect,
    directory,
    simulator,
    work_model,
    ask_model,
    selection_model,
    *,
    checkpoint=None,
    guard=lambda: None,
    documents=None,
):
    scenario = install(
        connect,
        directory,
        simulator,
        work_model,
        checkpoint=checkpoint,
        guard=guard,
        ask_model=ask_model,
        documents=documents,
    )
    p, host, runtime = scenario.principal, scenario.host, scenario.runtime
    company = runtime.objects.get(p.tenant_id, ObjectId(scenario.checkpoint["company"]), p)
    actor = runtime.objects.get(p.tenant_id, ObjectId(scenario.checkpoint["actor"]), p)
    assert company is not None and actor is not None
    scenario.seed = SimpleNamespace(company=company, actor=actor)
    runtime.demonstrations.authorize = lambda principal, owner: (
        GoalDeclarationGrant(actor_object_id=actor.object_id)
        if principal == p and owner == company.object_id
        else None
    )
    policy = WorkflowAuthoringPolicy(
        policy_id="cedar-app-method-use",
        version=1,
        provider_object_id=str(company.object_id),
        operators=(
            WorkflowOperator(
                principal_id=str(p.principal_id),
                actor_object_id=str(actor.object_id),
                rights=("use",),
            ),
        ),
        tools=tuple(b.ref for b in host.bindings if b.ref.tool_id in RESEARCH),
        resource_ids=frozenset(
            {"case-A", "case-B", "case-C", "UMINAR", "UMINAS", "project:55", "100"}
        ),
        profiles=(
            TrustedVerificationProfile(
                profile_id="native-completeness-v1",
                tool=ToolRef(tool_id="fixture.coordination.verify", version=1),
                pointer="/satisfied",
                semantics="Confirmed requested effects/current source custody; "
                "semantic review remains separate.",
            ),
        ),
        max_model_calls=14,
        max_repairs=2,
        expires_at=scenario.deadline,
    )
    service = WorkflowAuthoringService(host, runtime, policy=policy, model=selection_model)
    scenario.runtime = replace(runtime, workflow_authoring=service)
    scenario.service = service
    host.runtime = scenario.runtime
    host.context = lambda principal: {
        "workflow_authoring_available": True,
        "company": "Cedar",
        "actor_object_id": str(actor.object_id),
        "provider_object_id": str(company.object_id),
        "workspace_ids": ["case-A", "case-B", "case-C"],
    }
    scenario.policy = GoalHostPolicy(
        principal=p,
        actor_object_id=actor.object_id,
        capability_provider_object_id=company.object_id,
        company_name="Cedar · isolated app test",
    )
    return scenario
