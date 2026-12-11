"""A fully specified Goal read should become native Work without a separate verifier."""

import json

import pytest

from fyralis.execution.workflow_authoring import TrustedVerificationProfile
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop.goal_next import GoalNextAction, GoalNextQueryTerm, GoalNextToolOutput
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft
from tests.support.goal_work_causal import READ, TOKEN, VERIFY, CausalModel, install_causal_world


@pytest.mark.parametrize(
    ("read_action", "separate_verifier"),
    [(True, True), (False, True), (False, False)],
    ids=["action", "question", "question-without-separate-verifier"],
)
def test_goal_handoff_compiles_an_exact_requested_read(
    connection_factory, tmp_path, tenant, instant, read_action, separate_verifier
):
    class Controller(CausalModel):
        def deliberate(self, request):
            response = super().deliberate(request)
            if request.goal_next_context is None or self.next_count != 1:
                return response
            if not separate_verifier:
                operations = request.goal_next_context.operations
                assert operations is not None and not operations.oneoff_available
            (call,) = response.calls
            answer = call.goal_next
            assert answer is not None and answer.recommendation is not None
            outputs = tuple(
                GoalNextToolOutput(
                    tool_id=READ.tool_id,
                    version=READ.version,
                    pointer=field,
                    query=(
                        GoalNextQueryTerm(pointer="/resource_id", value_json='"company-files"'),
                    ),
                )
                for field in (
                    "/policy_text",
                    "/policy_evidence_id",
                    "/enterprise_queue",
                    "/handover_ready",
                )
            )
            proposal = (
                GoalNextAction(
                    statement="Read the original onboarding policy and current configuration.",
                    intended_effect="Establish current settings before selecting an approved change.",
                    rationale="The prior audit does not establish current settings.",
                    constraints="Read only through the requested policy tool. Do not change configuration.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=answer.recommendation.basis_evidence,
                    required_tool_outputs=outputs,
                    expectation=GoalExpectationDraft(
                        parent_effect="Gather the current facts for the next intervention.",
                        observation_basis="Compare the read policy and settings against the goal.",
                    ),
                )
                if read_action
                else answer.recommendation.model_copy(update={"required_tool_outputs": outputs})
            )
            return response.model_copy(
                update={
                    "calls": (
                        call.model_copy(
                            update={
                                "goal_next": answer.model_copy(update={"recommendation": proposal}),
                            }
                        ),
                    ),
                }
            )

        def propose(self, request):
            return WorkflowAuthoringProposal(
                kind="unsupported",
                explanation="A policy-only read cannot use the separately installed cohort verifier.",
            )

        def next(self, context):
            raise AssertionError("The admitted read already fixes every argument")

    model = Controller()
    _, host, viewer, _, service, initial, world, _, _ = install_causal_world(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        semantic_model=model,
        work_model=model,
        proposer=model,
        verification_profiles=None
        if separate_verifier
        else (
            TrustedVerificationProfile(
                profile_id="unavailable-verifier",
                tool=VERIFY,
                pointer="/done",
                semantics="This verifier requires a separate installed check.",
                required_profiles=("unavailable-companion",),
            ),
        ),
    )
    state = initial
    for _ in range(9):
        if state.phase == "reassess" or state.status == "needs_attention":
            break
        state = service.advance_pursuit(viewer, state.pursuit_id)

    assert state.phase == "reassess", state.message
    assert state.pursuit_id == initial.pursuit_id and not world.config()["commands"]
    assert state.allowance.tool_calls == 1 and state.cycle == 1
    assert state.work_id and state.step and state.observation_ids
    saved = host.work.read(viewer, state.work_id)
    assert saved.status == "completed" and saved.model_calls == 0
    (observed,) = saved.results
    assert observed.tool == READ and saved.completion_commands == (observed.command_id,)
    assert json.loads(observed.data_json)["policy_evidence_id"] == str(world.policy_id)
    assert TOKEN in json.loads(observed.data_json)["policy_text"]
    assert json.loads(saved.invocations[0].arguments_json) == {
        "resource_id": "company-files",
        "work_id": state.work_id,
    }
    assert service.pursuits.read(viewer, state.pursuit_id) == state
    original = service.runtime.evidence.get(viewer.tenant_id, state.observation_ids[0], viewer)
    assert original is not None
    receipt = json.loads(original.candidate.content)
    assert receipt["record_role"] == "execution_record"
    assert receipt["result"]["command_id"] == observed.command_id
    continued = service.advance_pursuit(viewer, state.pursuit_id)
    assert continued.phase == "select" and continued.work_id is None, continued.message
    assert continued.observation_ids == state.observation_ids
    assert host.work.read(viewer, state.work_id) == saved
