"""Native local-browser Goal Next and committed Request seeds; no work or delivery claim."""

import json
from datetime import timedelta

from fyralis.answering import GoalNextResolveRequest
from fyralis.app import CapabilityOperationGrant
from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.capability_operations import (
    CapabilityOperationCommand,
    CreateCapabilityRequest,
)
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from tests.execution.test_modular_origins import AuthoredRequestReview

GOAL_TITLE = "Produce the current supplier exception report"


class AuthoredOriginModel:
    """A finite native Gap/Next proposal using actual issued originals and binding IDs."""

    def __init__(self, execution, outcome):
        self.execution, self.outcome = execution, outcome
        self.calls = 0

    def deliberate(self, request):
        self.calls += 1
        sources = tuple(
            source
            for context in (request.context, *(r.results for r in request.search_results))
            for source in context.visible_evidence
        )
        if not sources:
            raise ValueError(
                "The authored origin needs its actually issued original company source"
            )
        basis = (sources[0].handle,)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="The supplier procedure supports a local exception report.",
                            factual=True,
                            citation_handles=basis,
                        ),
                    ),
                    coverage_statement="Authored local execution proposal; no delivery claim.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title=GOAL_TITLE,
                            position="A current verified report is the next bounded local task.",
                            basis_evidence=basis,
                        )
                    )
                    if request.allow_goal_gap
                    else None,
                    goal_next=GoalNextAnswer(
                        status="ready",
                        recommendation=GoalNextAction(
                            execution=self.execution,
                            no_expectation_reason="Local artifact only; acceptance stays explicit.",
                            statement=self.outcome,
                            intended_effect="Produce the current verified supplier report.",
                            rationale="Use the installed company procedure and source checks.",
                            constraints="Local qualification without external delivery.",
                            subject_handles=(),
                            state_entry_version_ids=(),
                            capability_entry_version_ids=(),
                            basis_evidence=basis,
                        ),
                    )
                    if request.goal_next_context is not None
                    else None,
                ),
            ),
        )


def install_browser_origins(runtime, host, p, *, seeded, reopen=None):
    """Create two actionable native origins, or read their saved IDs on readonly reopen.

    The caller's browser GoalHostPolicy must expose this actor's Goal and Next controls.
    No execution is launched and no report or acceptance is submitted here. Exercise these
    current supplier-v1 origins before teaching publishes v2; stale issuance stays stale.
    """
    owner = seeded.actor.object_id

    def allowed(principal, goal):
        return principal == p and goal.tenant_id == p.tenant_id and goal.owner_object_id == owner

    runtime.goal_declarations._authorizer = lambda principal, selected: (
        GoalDeclarationGrant(actor_object_id=owner)
        if principal == p and selected == owner
        else None
    )
    runtime.goal_gaps._authorizer = allowed
    runtime.goal_gaps._reader_authorizer = allowed
    runtime.goal_graphs._reader_authorizer = allowed
    runtime.goal_next._authorizer = allowed
    grant = CapabilityOperationGrant(
        actor_object_id=owner,
        roles=frozenset({"request", "plan", "execute", "accept"}),
        resource_object_ids=frozenset({owner}),
    )

    def authorizer(principal, provider):
        return grant if principal == p and provider == seeded.company.object_id else None

    runtime.capability_requests._authorizer = authorizer
    runtime.capability_inquiries._authorizer = authorizer
    host.preparation.install_origins(runtime.goal_next, runtime.capability_request_work)
    if reopen is not None:
        goal = runtime.goal_gaps.get(p, reopen["goal_id"]).goal
        next_run = runtime.goal_next.read(p, reopen["goal_id"], reopen["next_run_id"])
        request = runtime.capability_requests.get(p, reopen["request_id"])
        if goal.goal_id != reopen["goal_id"] or next_run is None or request is None:
            raise ValueError("The original browser origins are unavailable")
        return dict(reopen)

    record, binding = seeded.records[0], seeded.bindings[0]
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="browser-origin:goal",
            owner_object_id=owner,
            desired_state=GOAL_TITLE,
            grounded_object_ids=(seeded.company.object_id,),
        ),
    ).goal
    created = runtime.capability_requests.create(
        p,
        CreateCapabilityRequest.model_validate_json(
            json.dumps(
                {
                    "command_id": "browser-origin:request",
                    "terms": {
                        "capability": binding.capability.model_dump(mode="json"),
                        "provider_object_id": str(seeded.company.object_id),
                        "outcome": record.definition.outcome,
                        "quantity": "1",
                        "unit": "report",
                        "destination": "Company files",
                        "specification": "Exact supplier exceptions; disclose missing due dates",
                        "deliver_by": (host.clock.now() + timedelta(hours=2)).isoformat(),
                        "acceptance_criteria": [
                            "input_coverage",
                            "quantity_arithmetic",
                            "status_classification",
                            "source_currentness",
                            "unknowns_disclosed",
                            "artifact_readback",
                        ],
                    },
                }
            )
        ),
    )
    request = created.request
    loop = runtime.capability_inquiries._loop
    original_review_model = loop._model
    loop._model = AuthoredRequestReview()
    try:
        request = runtime.capability_requests.assess(
            p,
            request.request_id,
            CapabilityReviewCommand(
                command_id="browser-origin:assess",
                expected_version=request.version,
            ),
        ).request
    finally:
        loop._model = original_review_model
    commitment = {
        "assessment_run_id": request.assessment.learning_run_id,
        "capability": request.assessment.assessment.capability.model_dump(mode="json"),
        "promised_by": (host.clock.now() + timedelta(hours=1)).isoformat(),
        "reservation_reference": "Authored local report slot; no physical or employee reservation",
        "inventory_evidence_ids": [str(seeded.sources[0])],
        "resources": [
            {
                "resource_object_id": str(owner),
                "starts_at": host.clock.now().isoformat(),
                "ends_at": (host.clock.now() + timedelta(hours=1)).isoformat(),
            }
        ],
    }
    for action in ("commit", "start"):
        request = runtime.capability_requests.operate(
            p,
            request.request_id,
            CapabilityOperationCommand.model_validate_json(
                json.dumps(
                    {
                        "command_id": "browser-origin:" + action,
                        "expected_version": request.version,
                        "action": action,
                        **({"commitment": commitment} if action == "commit" else {}),
                    }
                )
            ),
        ).request
    if request.status != "in_progress":
        raise ValueError("The native browser Request must be explicitly committed and started")
    execution = GoalNextExecutionRef(capability=binding.capability, binding_version=binding.version)
    original_model = runtime.semantic_loop._model
    authored = AuthoredOriginModel(execution, record.definition.outcome)
    runtime.semantic_loop._model = authored
    try:
        assessed = runtime.goal_gaps.refresh(p, goal.goal_id, "browser-origin:gap")
        issued = runtime.goal_next.resolve(
            p,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="browser-origin:next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=assessed.assessment_id,
            ),
        )
    finally:
        runtime.semantic_loop._model = original_model
    if (
        issued.answer is None
        or issued.answer.goal_next is None
        or issued.answer.goal_next.status != "ready"
    ):
        raise ValueError("The native browser Goal Next must expose the bounded execution action")

    return {
        "goal_id": goal.goal_id,
        "next_run_id": issued.run_id,
        "request_id": request.request_id,
        "goal_title": GOAL_TITLE,
        "request_title": record.definition.outcome,
    }
