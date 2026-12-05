"""Abstract Goal pursuit through real native services; company providers disabled."""

import pytest

from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world, seed_published_inquiry


def test_legacy_exempt_next_gets_bounded_correction_before_work(
    goal_company, tmp_path, monkeypatch
):
    _, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    operations = service.runtime.goal_next.pursuit_operations
    monkeypatch.setattr(service.runtime.goal_next, "pursuit_operations", lambda *_: None)

    def exemption(turn, source, default):
        return default.model_copy(
            update={
                "recommendation": default.recommendation.model_copy(
                    update={
                        "expectation": None,
                        "no_expectation_reason": "No material falsifiable parent benefit applies.",
                    }
                )
            }
        )

    model.recommendation = exemption
    issued = advance_until(service, p, initial.pursuit_id, "handoff")
    assert issued.status == "active"
    old_run, old_calls = issued.next_run_id, issued.allowance.model_calls
    corrected = service.advance_pursuit(p, initial.pursuit_id)
    assert corrected.status == "active" and corrected.phase == "select", corrected.message
    assert corrected.attempt == 1 and corrected.allowance.model_calls == old_calls
    assert effects.read_text() == "{}" and corrected.work_id is None
    assert "observable expectation" in corrected.correction_feedback
    monkeypatch.setattr(service.runtime.goal_next, "pursuit_operations", operations)
    model.recommendation = lambda turn, source, default: default
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert completed.status == "active", completed.message
    assert host.work.read(p, completed.work_id).status == "completed"
    assert completed.next_run_id != old_run and completed.allowance.model_calls > old_calls
    retained = service.runtime.goal_next.read(p, goal.goal_id, old_run)
    assert retained.answer.goal_next.recommendation.expectation is None


def test_next_rule_correction_reaches_native_read_only_work(
    connection_factory, tmp_path, tenant, instant
):
    import json
    import subprocess
    from pathlib import Path

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import SemanticModelProtocolError
    from tests.support.goal_work_causal import READ, VERIFY, CausalModel, install_causal_world

    class CorrectingModel(CausalModel):
        def __init__(self):
            super().__init__()
            self.next_turns = []
            self.rejections = []
            self.provider = CodexCliProvider(CodexCliConfig(), runner=self.reply)

        def deliberate(self, turn):
            if turn.goal_next_context is None:
                return super().deliberate(turn)
            self.next_turns.append(turn)
            try:
                return self.provider.deliberate(turn)
            except SemanticModelProtocolError as error:
                self.rejections.append(error.issues)
                raise

        def reply(self, command, prompt, workspace, timeout):
            turn = self.next_turns[-1]
            payload = json.loads(
                prompt.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1].split(
                    "\nSEMANTIC_TURN_REQUEST_JSON_END", 1
                )[0]
            )
            source = next(
                e for e in payload["record_catalog"]["evidence"] if "measurement:" in e["content"]
            )
            basis = [source["handle"]]
            required_outputs = [
                {
                    "tool_id": READ.tool_id,
                    "version": READ.version,
                    "pointer": "/policy_text",
                    "query": None,
                }
            ]
            if len(self.next_turns) == 1:
                item = {
                    "type": "action",
                    **({"execution": None} if turn.goal_next_context.execution_bindings else {}),
                    "expectation": {
                        "parent_effect": "The approved route is identified.",
                        "observation_basis": "Read the authoritative local policy.",
                        "evaluation_horizon": None,
                    },
                    "no_expectation_reason": None,
                    "statement": "Reuse the inquiry to establish current routing.",
                    "intended_effect": "Learn the approved route and current state.",
                    "rationale": "Missing facts determine the intervention.",
                    "constraints": "Read-only inquiry; no writes.",
                    "subject_handles": [],
                    "state_support": [],
                    "existing_work_state_version_id": None,
                    "existing_work_status": None,
                    "basis_evidence": basis,
                    "required_tool_outputs": required_outputs,
                    "target_condition_ids": [
                        c.condition_id for c in turn.goal_next_context.gap_conditions
                    ],
                }
            else:
                assert tuple(i.code for i in turn.protocol_issues) == (
                    "goal_next_action_is_read_only_inquiry",
                )
                assert "goal_next_action_is_read_only_inquiry" in prompt
                item = {
                    "type": "question",
                    "purpose": "factual",
                    **(
                        {"decision_request": None}
                        if turn.goal_next_context.decision_authorities
                        else {}
                    ),
                    "question": "Which onboarding queue and instruction token are approved?",
                    "rationale": "Current failures require original routing instructions.",
                    "materiality": "The route determines the next intervention.",
                    "resolution_need": "Read the original approved local onboarding policy.",
                    "focus_objects": [payload["record_catalog"]["objects"][0]["handle"]],
                    "basis_evidence": basis,
                    "required_tool_outputs": required_outputs,
                    "reuse_investigation_id": None,
                    "novelty_reason": "The original policy must be read before writing.",
                }
            output = {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [{"text": source["content"], "factual": True, "basis": basis}],
                        "coverage_statement": "Synthetic native correction.",
                        "goal_next": {"status": "ready", "recommendation": item},
                    }
                ]
            }
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = CorrectingModel()
    runtime, host, p, goal, service, initial, world, _, _ = install_causal_world(
        connection_factory, tmp_path, tenant, instant, semantic_model=model
    )
    seed_published_inquiry(runtime, p, goal, model, coordinator=service)
    observed = advance_until(service, p, initial.pursuit_id, "observe")
    assert observed.status == "active", (observed.message, model.rejections)
    assert len(model.next_turns) == 2
    next_run = runtime.goal_next.read(p, goal.goal_id, observed.next_run_id)
    assert next_run.answer.goal_next.recommendation.type == "question"
    frame = host.work.read(p, observed.work_id)
    assert frame.status == "completed" and {r.tool for r in frame.results} == {READ, VERIFY}
    assert world.config()["commands"] == {} and world.measure()[0] == 18
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    before = observed.allowance
    assert service.read_pursuit(p, initial.pursuit_id).allowance == before


def test_known_invalid_proposal_is_corrected_once_without_refund(
    goal_company, tmp_path, monkeypatch
):
    _, host, p, _, service, state, model, _ = install_world(goal_company, tmp_path)
    propose = model.propose
    contacts = []

    def invalid_once(request):
        contacts.append(request)
        if len(contacts) == 1:
            raise ValueError("Invalid typed proposal; use the exact schema")
        assert request.compiler_feedback
        return propose(request)

    monkeypatch.setattr(model, "propose", invalid_once)
    completed = advance_until(service, p, state.pursuit_id, "observe")
    assert (
        completed.status == "active" and host.work.read(p, completed.work_id).status == "completed"
    ), completed.message
    assert len(contacts) == 2 and contacts[0].draft_id != contacts[1].draft_id
    assert service.pursuits.receipt(p, state.pursuit_id, contacts[0].draft_id, "proposal_rejected")[
        "known_usage"
    ]


@pytest.mark.parametrize(
    ("change_outcome", "correct_source"), [(False, True), (True, True), (False, False)]
)
def test_oneoff_source_reference_feedback_corrects_through_native_work(
    goal_company, tmp_path, change_outcome, correct_source
):
    import json
    import subprocess
    from pathlib import Path

    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.workflow_authoring import (
        CodexWorkflowAuthoringModel,
        WorkflowAuthoringRequest,
    )

    from tests.support.workflow_authoring_wire import model_draft

    requests = []

    def reply(command, prompt, workspace, timeout):
        request = WorkflowAuthoringRequest.model_validate_json(
            prompt.split("\nWORKFLOW_AUTHORING_REQUEST_JSON\n", 1)[1]
        )
        requests.append(request)
        draft = model.propose(request).draft.model_dump(mode="json")
        if len(requests) == 1:
            if change_outcome:
                draft["outcome"]["description"] = "A paraphrased intervention outcome."
        else:
            feedback = "\n".join(request.compiler_feedback)
            assert "instruction" in feedback and "Allowed source references:" in feedback
            assert requests[0].draft_id in feedback
            assert request.examples[0].reference in feedback
            if change_outcome:
                assert "copy the exact requested instruction" in feedback
        # Reproduce the actual model's field-name alias, retaining a valid original too.
        draft["context"]["sources"] = [
            {
                "reference": request.draft_id
                if len(requests) > 1 and correct_source
                else "instruction",
                "kind": "instruction",
                "passage": request.instruction,
            },
            {"reference": request.examples[0].reference, "kind": "example"},
        ]
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "kind": "draft",
                    "draft_json": json.dumps(model_draft(draft)),
                    "question": None,
                    "explanation": "Synthetic source-reference correction.",
                    "values_json": json.dumps(request.values),
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    proposer = CodexWorkflowAuthoringModel(CodexCliConfig(), runner=reply)

    def configure(runtime, host, p, goal, service):
        service.proposer = proposer

    _, host, p, _, service, initial, model, effects = install_world(
        goal_company, tmp_path, before_start=configure
    )
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert len(requests) == 2 and state.proposal_revision == 1
    retained = service.pursuits.receipt(
        p, state.pursuit_id, requests[0].draft_id, "proposal_result"
    )
    assert retained["draft"]["context"]["sources"][0]["reference"] == "instruction"
    if correct_source:
        assert state.status == "active", state.message
        assert host.work.read(p, state.work_id).status == "completed"
        assert len(json.loads(effects.read_text())) == 1
        saved = service.pursuits.receipt(p, state.pursuit_id, requests[0].draft_id, "draft")
        assert saved["draft"]["context"]["sources"][0]["reference"] == requests[1].draft_id
    else:
        assert state.status == "needs_attention" and state.work_id is None
        assert "unissued source" in state.message and effects.read_text() == "{}"
    before = state.allowance
    assert service.read_pursuit(p, state.pursuit_id).allowance == before


@pytest.mark.parametrize("expire_optional_tool", [False, True], ids=["current", "expired"])
def test_causal_goal_inquiry_approval_two_interventions_and_reassessment(
    connection_factory, tmp_path, tenant, instant, expire_optional_tool
):
    from datetime import timedelta

    from fyralis.app.decisions import DecisionCommitRequest
    from fyralis.foundation import PrincipalId
    from fyralis.product.work_assignments import list_assignments, read_assignment
    from fyralis.semantic_loop import GoalNextQuestion
    from fyralis.tools import ToolRef
    from tests.support.goal_work_causal import READ, UPDATE, CausalModel, install_causal_world

    class ApprovalAwareModel(CausalModel):
        def propose(self, request):
            expected = (
                {}
                if isinstance(request.next_context, GoalNextQuestion)
                else {UPDATE.tool_id: "causal-bob"}
            )
            assert request.approval_bindings == expected
            return super().propose(request)

    runtime, host, p, goal, service, state, world, bob, _ = install_causal_world(
        connection_factory, tmp_path, tenant, instant, semantic_model=ApprovalAwareModel()
    )
    if expire_optional_tool:
        optional = ToolRef(tool_id="artifact.head", version=1)
        grant = host.authority.grant(p, optional)
        assert grant is not None and grant.valid_until > instant
        expired_components = tuple(
            component.method
            for component in host.execution.authoring_components(
                p, tools=host.dispatcher.discover(p)
            )
            if any(optional in step.tools for step in component.steps)
        )
        assert expired_components
        host.authority.put_grant(
            p,
            grant.model_copy(update={"valid_until": instant - timedelta(seconds=1)}),
            expected=grant,
        )
        assert not host.dispatcher.discover(p, refs=frozenset({optional}))
    initial = read_assignment(service, p, state.pursuit_id)
    assert initial.assignment.goal_id == goal.goal_id
    assert initial.assignment.goal_version == goal.version_id
    assert initial.jobs == () and initial.active_work_id is None
    assert list_assignments(service, p, goal.goal_id, None).items == (initial.assignment,)
    foreign = p.model_copy(update={"principal_id": PrincipalId("other-work-operator")})
    assert list_assignments(service, foreign, goal.goal_id, None).items == ()
    with pytest.raises(PermissionError):
        read_assignment(service, foreign, state.pursuit_id)
    operations = service.operation_context(p, goal)
    assert operations.approval_bindings == {UPDATE.tool_id: "causal-bob"}
    assert all(
        t.effect == "write" for t in operations.tools if t.tool_id in operations.approval_bindings
    )
    worker = host.worker(principal=lambda *args: p)
    reviewed = set()
    metrics = [world.measure()[0]]
    approved = set()
    for _ in range(120):
        state = service.read_pursuit(p, state.pursuit_id)
        assert state.status != "needs_attention", state.message
        if state.status == "achieved":
            break
        if state.status == "waiting" and state.wait_reason == "work":
            frame = host.work.store.read(p, state.work_id)
            if frame.wait and frame.wait.native_decision_id:
                decision = runtime.decision_service.get(p, frame.wait.native_decision_id)
                if decision.status != "committed":
                    runtime.decision_service.commit(
                        p,
                        decision.decision_id,
                        DecisionCommitRequest(
                            command_id="approve:" + decision.decision_id,
                            expected_version=decision.version,
                            chosen_option_id="approve",
                        ),
                        actor_object_id=bob.object_id,
                    )
                    approved.add(decision.decision_id)
        if state.phase == "observe" and state.work_id and state.work_id not in reviewed:
            frame = host.work.read(p, state.work_id)
            reviewed.add(state.work_id)
            if any(r.tool == UPDATE for r in frame.results):
                metric = world.publish(host.clock)
                metrics.append(world.measure()[0])
                service.supply_pursuit_sources(
                    p,
                    state.pursuit_id,
                    command_id="measured:" + state.work_id,
                    evidence_ids=(metric.evidence_id,),
                )
        worker.run_once(limit=8)
    assert state.status == "achieved", (state.status, state.phase, state.message)
    assert metrics == [18, 18, 0] and len(approved) == 2
    assert len(world.config()["commands"]) == 2
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    detail = read_assignment(service, p, state.pursuit_id)
    assert detail.assignment.status == "achieved"
    assert detail.baseline and detail.baseline.finding == "18 of 100 fixed onboarding cases fail."
    assert (
        detail.observation and detail.observation.finding == "0 of 100 fixed onboarding cases fail."
    )
    assert detail.observation.evidence_ids
    assert len(detail.jobs) == 3 and all(job.status == "completed" for job in detail.jobs)
    assert read_assignment(service, p, state.pursuit_id) == detail
    if expire_optional_tool:
        tools = host.dispatcher.discover(p)
        assert not set(expired_components).intersection(
            component.method for component in host.execution.authoring_components(p, tools=tools)
        )
        with pytest.raises(PermissionError, match="current access to its exact tools"):
            host.execution.authoring_components(p, tools=tools, refs=expired_components)
    with host.connect() as connection:
        work_ids = [
            r[0] for r in connection.execute("SELECT work_id FROM tool_execution.work").fetchall()
        ]
    assert any(
        any(r.tool == READ for r in host.work.read(p, work_id).results) for work_id in work_ids
    )
    before = world.path.read_bytes()
    for _ in range(3):
        worker.run_once(limit=8)
    assert world.path.read_bytes() == before


def test_normal_installation_meters_every_pursuit_stage(
    connection_factory, tmp_path, tenant, instant
):
    from datetime import timedelta

    from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
    from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
    from fyralis.execution.workflow_authoring import TrustedVerificationProfile
    from fyralis.providers.pursuit_dispatch import physical_model_request
    from tests.execution.test_modular_company_preparation import installed_company
    from tests.support.goal_work_loop import CHECK, WorldModel

    class MeteredWorld(WorldModel):
        def install(self, *args):
            pass  # Existing fixture hook; native tools are installed below.

        def deliberate(self, request):
            with physical_model_request():
                return super().deliberate(request)

        def propose(self, request):
            with physical_model_request():
                return super().propose(request)

        def next(self, context):
            with physical_model_request():
                return super().next(context)

    checks = []
    model = MeteredWorld()
    policy = WorkflowAuthoringPolicy(
        policy_id="synthetic-only",
        version=1,
        provider_object_id="fixture",
        operators=(
            WorkflowOperator(
                principal_id="retrieval-test", actor_object_id="fixture", rights=("author",)
            ),
        ),
        tools=(CHECK,),
        resource_ids=frozenset({"company-files"}),
        profiles=(
            TrustedVerificationProfile(
                profile_id="synthetic-completion",
                tool=CHECK,
                pointer="/done",
                semantics="Read actual persisted synthetic intervention identity.",
            ),
        ),
        expires_at=instant + timedelta(hours=2),
    )
    runtime, host, p, _, seed, upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        ask_model=model,
        wrap_model=lambda _: model,
        workflow_authoring_model=model,
        workflow_authoring_policy=policy,
        goal_completion_scope="company-files",
        pursuit_gate=lambda: checks.append("current-native-proof"),
    )
    runtime.goal_declarations._authorizer = lambda principal, owner: (
        GoalDeclarationGrant(actor_object_id=seed.actor.object_id) if principal == p else None
    )
    runtime.goal_gaps._authorizer = runtime.goal_gaps._reader_authorizer = lambda principal, goal: (
        principal == p
    )
    runtime.goal_next._authorizer = runtime.goal_outcomes._authorizer = lambda principal, goal: (
        principal == p
    )
    goal = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="normal-goal",
            owner_object_id=seed.company.object_id,
            desired_state="Improve enterprise conversion.",
        ),
    ).goal
    service = host.goal_completion
    assert (
        service is not None and not service.provider_free and service.require_live_gate is not None
    )
    case = (runtime, host, p, goal, service, seed, upload)
    env = install_world(case, tmp_path, configured_model=model)
    state = advance_until(service, p, env[5].pursuit_id, "observe")
    assert state.status == "active", state.message
    assert host.work.read(p, state.work_id).status == "completed"
    assert state.allowance.model_calls == len(model.requests) + len(model.decisions) + 1
    assert checks and not state.allowance.unsettled


def test_committed_pursuit_close_recovers_lost_response(goal_company, tmp_path, monkeypatch):
    from tests.retrieval.conftest import commit_evidence

    runtime, _, p, goal, service, state, _, _ = install_world(goal_company, tmp_path)
    source = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="complete",
        content="Synthetic CRM original: conversion=26%; population=100; target exceeded.",
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="measurement", evidence_ids=(source.evidence_id,)
    )
    assert service.advance_pursuit(p, state.pursuit_id).phase == "close"
    close = service._close_pursuit

    def lose_response(*args):
        assert close(*args).status == "achieved"
        raise RuntimeError("Lost response after committed canonical closure")

    monkeypatch.setattr(service, "_close_pursuit", lose_response)
    result = service.advance_pursuit(p, state.pursuit_id)
    canonical = runtime.goal_gaps.read_goal(p, goal.goal_id)
    assert canonical.status == "closed" and canonical.close_reason == "achieved"
    assert result.status == "achieved" and result.closure_version == canonical.version_id
    assert service.advance_pursuit(p, state.pursuit_id) == result


def test_revoked_pursuit_does_not_abort_other_work(goal_company, tmp_path):
    from fyralis.app.goal_declarations import CreateGoalRequest

    runtime, host, p, goal, service, first, _, _ = install_world(goal_company, tmp_path)
    second = runtime.goal_declarations.create(
        p,
        CreateGoalRequest(
            command_id="another-goal",
            owner_object_id=goal.owner_object_id,
            desired_state="Improve conversion through an independently verified intervention.",
        ),
    ).goal
    admitted = service.start_pursuit(
        p, "second-pursuit", "Complete this goal.", second.goal_id, second.version_id
    )
    service.supply_pursuit_sources(
        p,
        admitted.pursuit_id,
        command_id="second-source",
        evidence_ids=service.read_pursuit(p, first.pursuit_id).required_source_ids,
    )
    queued = advance_until(service, p, admitted.pursuit_id, "execute")
    assert queued.work_id and queued.status == "active", queued.message
    before = host.work.read(p, queued.work_id)
    runtime.goal_gaps._reader_authorizer = lambda principal, g: (
        principal == p and g.goal_id != goal.goal_id
    )
    host.worker(principal=lambda *args: p).run_once(limit=100)
    after = host.work.read(p, queued.work_id)
    assert after.version > before.version and after.model_calls > before.model_calls


def test_settled_proposal_correction_preserves_history_and_completes(
    goal_company, tmp_path, monkeypatch
):
    runtime, host, p, goal, service, state, model, _ = install_world(goal_company, tmp_path)
    propose = model.propose

    def mistaken(request):
        result = propose(request)
        draft = result.draft.model_copy(
            update={
                "digest": "",
                "outcome": result.draft.outcome.model_copy(
                    update={"description": "Paraphrased intervention."}
                ),
            }
        )
        return result.model_copy(
            update={"draft": type(draft).model_validate_json(draft.model_dump_json())}
        )

    monkeypatch.setattr(model, "propose", mistaken)
    stopped = advance_until(service, p, state.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.work_id is None
    charged = stopped.allowance.model_calls
    monkeypatch.setattr(model, "propose", propose)
    corrected = service.correct_pursuit(
        p,
        stopped.pursuit_id,
        command_id="correct-proposal",
        expected_version=stopped.version,
        clarification="Use the exact released outcome.",
    )
    assert corrected.status == "active"
    complete = advance_until(service, p, state.pursuit_id, "observe")
    assert (
        complete.status == "active" and host.work.read(p, complete.work_id).status == "completed"
    ), complete.message
    assert complete.allowance.model_calls > charged
    assert service.pursuits.receipt(
        p, state.pursuit_id, "draft:" + stopped.next_run_id, "proposal_result"
    )
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


def test_oneoff_verifier_scope_corrects_before_adoption_and_verifies_same_work(
    goal_company, tmp_path, monkeypatch
):
    import json
    from dataclasses import replace

    from fyralis.execution import NativeSlotResolver
    from fyralis.execution.preparation_contracts import (
        PreparationSlot,
        ResourceSelector,
        SlotArgument,
        SlotValue,
    )
    from fyralis.product.work_assignments import read_assignment
    from fyralis.tools import canonical_json
    from tests.support.goal_work_loop import APPLY, CHECK

    case_resource = "case-100"

    def install_case(runtime, host, p, goal, service):
        authority = host.preparation.host_authority
        monkeypatch.setattr(
            host.preparation,
            "host_authority",
            lambda p, c: (
                replace(a, resource_ids=a.resource_ids | {case_resource})
                if (a := authority(p, c)) is not None
                else None
            ),
        )
        resolver = host.preparation.builder.resolve_reference
        assert isinstance(resolver, NativeSlotResolver)
        candidates = resolver.candidates

        def case_candidates(principal):
            existing = candidates(principal)
            workspace = next(c for c in existing if c.reference.native_kind == "workspace")
            return (
                *existing,
                workspace.model_copy(
                    update={
                        "reference": workspace.reference.model_copy(
                            update={
                                "key": "case",
                                "native_kind": "issue",
                                "native_id": case_resource,
                            }
                        ),
                        "aliases": ("Current incident",),
                    }
                ),
            )

        monkeypatch.setattr(resolver, "candidates", case_candidates)
        for tool in (APPLY, CHECK):
            grant = host.authority.grant(p, tool)
            host.authority.put_grant(
                p,
                grant.model_copy(update={"resource_ids": frozenset({case_resource, "other-case"})}),
                expected=grant,
            )

    _, host, p, _, service, initial, model, effects = install_world(
        goal_company, tmp_path, before_start=install_case
    )
    propose, decide = model.propose, model.next
    contacts = []

    def draft(request):
        contacts.append(request)
        assert any(
            ref.reference_kind == "issue" and ref.native_id == case_resource
            for ref in request.resource_references
        )
        assert {
            description.resource_ids
            for description in request.tools
            if description.tool in {APPLY, CHECK}
        } == {(case_resource,)}
        result = propose(request)
        original = result.draft.preparation
        if len(contacts) > 1:
            feedback = " ".join(request.compiler_feedback)
            assert "preparation.checks.done.resources" in feedback
            assert "company-files" in feedback and case_resource in feedback
        slot = "workspace" if len(contacts) == 1 else "case"
        selector = ResourceSelector(slot=slot)
        preparation = original.model_copy(
            update={
                "slots": (
                    *original.slots,
                    PreparationSlot(key="case", type="reference", reference_kind="issue"),
                ),
                "resources": (selector,),
                "checks": (original.checks[0].model_copy(update={"resources": (selector,)}),),
                "slot_arguments": tuple(
                    SlotArgument(
                        target_step=step,
                        target_tool=tool,
                        argument_pointer="/resource_id",
                        source=SlotValue(kind="slot", slot="case", field="native_id"),
                    )
                    for step, tool in (("apply", APPLY), ("verify", CHECK))
                ),
            }
        )
        draft = result.draft.model_copy(update={"digest": "", "preparation": preparation})
        return result.model_copy(
            update={
                "draft": type(draft).model_validate_json(draft.model_dump_json()),
                "values": {"workspace": "company-files", "case": case_resource},
            }
        )

    def next_decision(context):
        result = decide(context)
        if result.invocation is None:
            return result
        invocation = result.invocation.model_copy(
            update={
                "arguments_json": canonical_json(
                    {"resource_id": case_resource, "work_id": context.frame.request.command_id}
                )
            }
        )
        return result.model_copy(update={"invocation": invocation})

    monkeypatch.setattr(model, "propose", draft)
    monkeypatch.setattr(model, "next", next_decision)
    issued = advance_until(service, p, initial.pursuit_id, "handoff")
    rejected = service.advance_pursuit(p, initial.pursuit_id)
    assert rejected.status == "active" and rejected.proposal_revision == 1, rejected.message
    assert rejected.next_run_id == issued.next_run_id and rejected.work_id is None
    assert rejected.expectation_id is None and effects.read_text() == "{}"
    assert rejected.allowance.model_calls == issued.allowance.model_calls + 1
    assert rejected.allowance.tool_calls == issued.allowance.tool_calls
    assert (
        service.pursuits.receipt(p, initial.pursuit_id, "draft:" + issued.next_run_id, "draft")
        is None
    )
    assignment = read_assignment(service, p, initial.pursuit_id)
    assert assignment.active_work_id is assignment.decision_id is None and assignment.jobs == ()

    verified = advance_until(service, p, initial.pursuit_id, "observe")
    assert verified.status == "active" and verified.next_run_id == issued.next_run_id, (
        verified.message
    )
    assert len(contacts) == 2 and verified.allowance.unsettled == ()
    frame = host.work.read(p, verified.work_id)
    assert frame.status == "completed" and frame.request.resource_ids == {case_resource}
    assert frame.request.checks[0].resource_ids == {case_resource}
    assert [(result.tool, result.status) for result in frame.results] == [
        (APPLY, "completed"),
        (CHECK, "completed"),
    ]
    assert len(json.loads(effects.read_text())) == 1
    assignment = read_assignment(service, p, initial.pursuit_id)
    assert assignment.assignment.assignment_id == initial.pursuit_id
    assert tuple(job.request.command_id for job in assignment.jobs) == (verified.work_id,)


def test_stale_intervention_replans_without_repeating_effects(goal_company, tmp_path):
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, _, service, state, _, effects = install_world(goal_company, tmp_path)
    queued = advance_until(service, p, state.pursuit_id, "execute")
    source = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="baseline",
        revision="r2",
        content="Synthetic CRM original: conversion=19%; current population=100; changed premise.",
    )
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention"
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="new-source", evidence_ids=(source.evidence_id,)
    )
    current = service.read_pursuit(p, state.pursuit_id)
    replanned = service.replan_pursuit(
        p, state.pursuit_id, command_id="replan", expected_version=current.version
    )
    assert replanned.phase == "reassess" and replanned.status == "active"
    assert host.work.store.read(p, queued.work_id).status == "cancelled"
    assert effects.read_text() == "{}"
    complete = advance_until(service, p, state.pursuit_id, "observe")
    assert complete.status == "active" and complete.work_id != queued.work_id, complete.message
    assert host.work.read(p, complete.work_id).status == "completed"


def test_authorized_source_head_revision_automatically_replans_same_assignment(
    goal_company, tmp_path
):
    from fyralis.evidence import RevisionCapability
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, _, service, state, _, effects = install_world(goal_company, tmp_path)
    lane = dict(
        source="versioned-crm",
        item="enterprise-conversion",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    first = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        **lane,
        order=1,
        content="Synthetic CRM original: conversion=18%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        p,
        state.pursuit_id,
        command_id="versioned-baseline",
        evidence_ids=(first.evidence_id,),
    )
    queued = advance_until(service, p, state.pursuit_id, "execute")
    second = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        **lane,
        order=2,
        revision="r2",
        content="Synthetic CRM original: conversion=19%; qualified population=100.",
    )
    assert (
        runtime.evidence.head(
            p.tenant_id, first.candidate.source_instance_id, first.candidate.source_item_key
        ).evidence_id
        == second.evidence_id
    )
    next_phase = service.advance_pursuit(p, state.pursuit_id)
    assert (next_phase.status, next_phase.phase) == ("active", "reassess"), next_phase.message
    assert next_phase.allowance == queued.allowance
    assert host.work.store.read(p, queued.work_id).status == "cancelled"
    assert effects.read_text() == "{}"
    complete = advance_until(service, p, state.pursuit_id, "observe")
    assert complete.status == "active" and complete.work_id != queued.work_id, complete.message
    assert second.evidence_id in complete.required_source_ids
    assert host.work.read(p, complete.work_id).status == "completed"


@pytest.mark.parametrize("wake", ["source", "source-before-wait", "expiry"])
def test_no_next_wait_wakes_or_expires_without_idle_spend(
    goal_company, tmp_path, monkeypatch, wake
):
    from datetime import timedelta

    from fyralis.evidence import RevisionCapability
    from fyralis.semantic_loop import GoalNextAnswer
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, _, service, state, model, _ = install_world(goal_company, tmp_path)
    watched = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="mutable-crm",
        item="measurement",
        content="Synthetic CRM original: conversion=18%; current dated measurement.",
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        order=1,
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="watched", evidence_ids=(watched.evidence_id,)
    )
    seed_published_inquiry(
        runtime, p, runtime.goal_gaps.read_goal(p, state.goal_id), model, coordinator=service
    )
    model.recommendation = lambda *args: GoalNextAnswer(status="insufficient_context")
    service.advance_pursuit(p, state.pursuit_id)

    def publish_replacement():
        newer = commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="mutable-crm",
            item="measurement",
            revision="r2",
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            order=2,
            content="Synthetic CRM original: conversion=20%; new current information.",
        )
        model.recommendation = lambda turn, source, default: default
        return newer

    arrived = []
    if wake == "source-before-wait":
        resolve = runtime.goal_next.resolve

        def publish_after_selection(*args, **kwargs):
            selected = resolve(*args, **kwargs)
            arrived.append(publish_replacement())
            return selected

        with monkeypatch.context() as patch:
            patch.setattr(runtime.goal_next, "resolve", publish_after_selection)
            waiting = service.advance_pursuit(p, state.pursuit_id)
    else:
        waiting = service.advance_pursuit(p, state.pursuit_id)
    assert waiting.status == "needs_attention" and waiting.wait_reason == "no_supported_next"
    before = waiting.allowance.model_calls
    worker = host.worker(principal=lambda *args: p)
    if not arrived:
        for _ in range(3):
            worker.run_once(limit=8)
        assert service.read_pursuit(p, state.pursuit_id).allowance.model_calls == before
    if wake == "expiry":
        host.clock._instant = waiting.allowance.deadline + timedelta(seconds=1)
    elif wake == "source":
        arrived.append(publish_replacement())
    for _ in range(3):
        worker.run_once(limit=8)
    result = service.read_pursuit(p, state.pursuit_id)
    if wake == "expiry":
        assert result.status == "needs_attention" and result.failure.kind == "capacity"
        assert result.allowance.model_calls == before
    else:
        assert result.status == "active" and result.allowance.model_calls > before, result.message
        assert arrived[0].evidence_id in result.required_source_ids


def test_pursuit_originals_reach_authoring_work_and_current_authorization(
    goal_company, tmp_path, monkeypatch
):
    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, _, service, state, model, _ = install_world(goal_company, tmp_path)
    token = "APPROVED-LOCAL-INSTRUCTION-9ea42"
    original = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="approved-instructions",
        content="Synthetic CRM original: conversion=18%; population=100; " + token,
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="current-original", evidence_ids=(original.evidence_id,)
    )
    requests = []
    propose = model.propose

    def capture(request):
        requests.append(request)
        return propose(request)

    monkeypatch.setattr(model, "propose", capture)
    queued = advance_until(service, p, state.pursuit_id, "execute")
    assert queued.status == "active", queued.message
    assert requests and any(token in e.content for e in requests[0].examples), [
        (e.reference, e.content) for e in requests[0].examples
    ]
    next_turn = next(r for r in model.requests if r.goal_next_context is not None)
    assert next_turn.goal_next_context.operations.oneoff_available
    assert next_turn.goal_next_context.operations.tools
    frame = host.work.read(p, queued.work_id)
    source_input = next(i for i in frame.inputs if token in i.content_json)
    assert source_input.reference == str(original.evidence_id)
    assert host.work.authorize_input(p, source_input) and host.work.input_is_current(
        p, source_input
    )
    assert host.work.read(p, queued.work_id) == frame
    with host.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(original.evidence_id),),
        )
    with pytest.raises(PermissionError):
        host.work.read(p, queued.work_id)


def test_goal_admission_is_a_durable_pursuit_not_a_whole_goal_work_job(goal_company):
    _, host, p, goal, service, *_ = goal_company
    pursuit = service.start_pursuit(
        p, "complete-outcome", "Complete this goal.", goal.goal_id, goal.version_id
    )
    assert pursuit.goal_id == goal.goal_id
    assert pursuit.goal_version == goal.version_id
    assert pursuit.phase == "assess" and pursuit.status == "active"
    assert pursuit.work_id is None
    assert pursuit.allowance.model_calls == pursuit.allowance.tool_calls == 0
    assert (
        service.start_pursuit(
            p, "second-message", "Complete this goal.", goal.goal_id, goal.version_id
        ).pursuit_id
        == pursuit.pursuit_id
    )
    with host.connect() as connection:
        assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)


def test_oneoff_next_adoption_expectation_and_native_work_effect(goal_company, tmp_path):
    import json

    runtime, host, p, goal, service, state, model, effects = install_world(goal_company, tmp_path)
    seed_published_inquiry(runtime, p, goal, model, coordinator=service)
    state = advance_until(service, p, state.pursuit_id, "execute")
    assert state.status == "active", (state.message, getattr(model, "error", None))
    assert state.step and state.expectation_id and state.work_id
    next_run = runtime.goal_next.read(p, goal.goal_id, state.next_run_id)
    assert next_run.acceptance.expectation_id == state.expectation_id
    frame = host.work.read(p, state.work_id)
    assert frame.request.goal_completion is None and frame.request.capability_id is None
    assert frame.request.goal_step == state.step
    worker = host.worker(principal=lambda *args: p)
    for _ in range(24):
        worker.run_once(limit=1)
        state = service.read_pursuit(p, state.pursuit_id)
        if state.phase == "observe" or state.status != "active":
            break
    assert state.phase == "observe", state.message
    assert state.status == "active", (state.message, getattr(model, "error", None))
    assert len(json.loads(effects.read_text())) == 1
    assert host.work.read(p, state.work_id).status == "completed"
    assert service.runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


def test_abstract_goal_two_interventions_outcome_feedback_and_canonical_closure(
    goal_company, tmp_path, monkeypatch, postgres_database_url
):
    import json

    from tests.retrieval.conftest import commit_evidence

    runtime, host, p, goal, service, state, model, effects = install_world(goal_company, tmp_path)
    state = advance_until(service, p, state.pursuit_id, "observe")
    assert state.status == "active", (state.message, getattr(model, "error", None))
    first_work, first_next, first_expectation = (
        state.work_id,
        state.next_run_id,
        state.expectation_id,
    )
    assert len(json.loads(effects.read_text())) == 1
    observation = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="review-one",
        content=(
            "Synthetic CRM original: conversion=18%; qualified population=100; "
            "deployment=6 days; operational rollout complete; no conversion "
            "improvement."
        ),
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="review-one", evidence_ids=(observation.evidence_id,)
    )
    publish = service.observe

    def lose_publication_response(*args):
        publish(*args)
        raise RuntimeError("Synthetic lost response after durable observation publication")

    monkeypatch.setattr(service, "observe", lose_publication_response)
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.phase == "observe"
    assert len(json.loads(effects.read_text())) == 1
    monkeypatch.setattr(service, "observe", publish)
    service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-publication",
        expected_version=stopped.version,
        kind="resume",
    )
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.phase == "reassess" and state.status == "active", state.message
    evaluate = runtime.goal_outcomes.evaluate

    def lose_outcome_response(*args):
        evaluate(*args)
        raise RuntimeError("Synthetic lost response after durable Outcome evaluation")

    monkeypatch.setattr(runtime.goal_outcomes, "evaluate", lose_outcome_response)
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.phase == "reassess"
    assert runtime.goal_gaps.get(p, goal.goal_id).current_gap.freshness == "stale"
    model_calls = len(model.requests)
    monkeypatch.setattr(runtime.goal_outcomes, "evaluate", evaluate)
    # Committed-phase replay still requires today's access to every original.
    with host.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(p.tenant_id), str(observation.evidence_id)),
        )
    service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-outcome-denied-source",
        expected_version=stopped.version,
        kind="resume",
    )
    denied = service.advance_pursuit(p, state.pursuit_id)
    assert denied.status == "needs_attention"
    assert len(model.requests) == model_calls and len(json.loads(effects.read_text())) == 1
    with host.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(p.tenant_id), str(observation.evidence_id)),
        )
    service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-outcome",
        expected_version=denied.version,
        kind="resume",
    )
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.phase == "reassess" and state.status == "active", state.message
    assert len(model.requests) == model_calls  # Both settled semantic receipts replay.
    evaluation = runtime.goal_outcomes.read(p, goal.goal_id, first_expectation).latest_assessment
    assert evaluation.answer.goal_outcome.execution_outcome == "completed"
    assert evaluation.answer.goal_outcome.immediate_effect.status == "supported"
    assert evaluation.answer.goal_outcome.parent_effect.status == "not_supported"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"
    state = advance_until(service, p, state.pursuit_id, "execute")
    assert state.status == "active", (state.message, getattr(model, "error", None))
    assert state.work_id != first_work and state.next_run_id != first_next
    assert "qualification" in host.work.read(p, state.work_id).request.outcome
    state = advance_until(service, p, state.pursuit_id, "observe")
    assert state.status == "active", (state.message, getattr(model, "error", None))
    assert len(json.loads(effects.read_text())) == 2
    second_work = state.work_id
    observation = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="review-two",
        content=(
            "Synthetic CRM original: conversion=26%; qualified population=100; "
            "qualification change complete; independently measured target exceeded."
        ),
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="review-two", evidence_ids=(observation.evidence_id,)
    )
    state = advance_until(service, p, state.pursuit_id, "close")
    assert state.status == "active", (state.message, getattr(model, "error", None))
    state = service.advance_pursuit(p, state.pursuit_id)
    assert state.status == "achieved", state.message
    closed = runtime.goal_gaps.read_goal(p, goal.goal_id)
    assert closed.status == "closed" and closed.close_reason == "achieved"
    assert closed.version_id == state.closure_version
    before = (len(model.requests), len(model.decisions), effects.read_bytes(), state.allowance)
    assert service.advance_pursuit(p, state.pursuit_id) == state
    assert before == (
        len(model.requests),
        len(model.decisions),
        effects.read_bytes(),
        state.allowance,
    )
    assert host.work.store.read(p, first_work).request.goal_step.next_run_id == first_next
    assert host.work.store.read(p, second_work).status == "completed"
    # A new interpreter reads only durable native stores, without installing a model.
    import os
    import subprocess
    import sys

    payload = tmp_path / "reopen.json"
    payload.write_text(
        json.dumps(
            {
                "dsn": postgres_database_url,
                "principal": p.model_dump(mode="json"),
                "pursuit_id": state.pursuit_id,
                "work_ids": [first_work, second_work],
            }
        )
    )
    payload.chmod(0o600)
    code = """
import json, sys, psycopg
from fyralis.execution.goal_pursuit_store import GoalPursuitStore
from fyralis.execution.store import PostgresWorkStore
from fyralis.foundation import PrincipalContext, FrozenClock
from datetime import datetime, UTC
d = json.load(open(sys.argv[1]))
p = PrincipalContext.model_validate_json(json.dumps(d["principal"]))
connect = lambda: psycopg.connect(d["dsn"])
s = GoalPursuitStore(connect, FrozenClock(datetime.now(UTC))).read(p, d["pursuit_id"])
w = PostgresWorkStore(connect)
assert all(w.read(p, i).status == "completed" for i in d["work_ids"])
print(s.model_dump_json())
"""
    reopened = subprocess.run(
        [sys.executable, "-c", code, str(payload)],
        env={**os.environ, "PYTHONPATH": "src:."},
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    from fyralis.execution.goal_pursuit import GoalPursuit

    assert GoalPursuit.model_validate_json(reopened.stdout) == state
    assert effects.read_bytes() == before[2]


def test_current_business_observation_closes_goal_through_native_journal(goal_company, tmp_path):
    from tests.retrieval.conftest import commit_evidence

    runtime, _, p, goal, service, state, _, _ = install_world(goal_company, tmp_path)
    source = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="already-achieved",
        content=(
            "Synthetic CRM original: conversion=26%; qualified population=100; "
            "independently measured target exceeded."
        ),
    )
    service.supply_pursuit_sources(
        p, state.pursuit_id, command_id="measurement", evidence_ids=(source.evidence_id,)
    )
    assessed = service.advance_pursuit(p, state.pursuit_id)
    assert assessed.phase == "close" and assessed.status == "active", assessed.message
    closed = service.advance_pursuit(p, state.pursuit_id)
    assert closed.status == "achieved", closed.message
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"


def test_atomic_handoff_lost_launch_response_reuses_same_work(goal_company, tmp_path, monkeypatch):
    _runtime, host, p, _goal, service, state, _model, _effects = install_world(
        goal_company, tmp_path
    )
    state = advance_until(service, p, state.pursuit_id, "handoff")
    original = host.work.prepare_command
    saved = []

    def lose_response(*args):
        work = original(*args)
        saved.append(work)
        raise RuntimeError("Synthetic response lost after native Work admission")

    monkeypatch.setattr(host.work, "prepare_command", lose_response)
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention" and len(saved) == 1
    first = saved[0]
    before = stopped.allowance.model_calls
    monkeypatch.setattr(host.work, "prepare_command", original)
    resumed = service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="explicit-resume",
        expected_version=stopped.version,
        kind="resume",
    )
    assert resumed.status == "active"
    recovered = service.advance_pursuit(p, state.pursuit_id)
    assert recovered.phase == "execute" and recovered.status == "active", recovered.message
    assert recovered.work_id == first.request.command_id
    assert recovered.allowance.model_calls == before
    with host.connect() as connection:
        assert connection.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_expectations"
        ).fetchone() == (1,)


@pytest.mark.parametrize(("abort_count", "sqlstate"), [(1, "40001"), (1, "40P01"), (3, "40001")])
def test_serialization_abort_replays_complete_handoff_on_original_assignment(
    goal_company,
    tmp_path,
    monkeypatch,
    abort_count,
    sqlstate,
):
    import json

    from fyralis.product.work_assignments import read_assignment
    from fyralis.tools import canonical_json

    _, host, p, _, service, initial, _, effects = install_world(goal_company, tmp_path)
    issued = advance_until(service, p, initial.pursuit_id, "handoff")
    native = service.pursuits._write
    attempts = []

    def abort_adoption(connection, old, new, command_id, kind, payload=None):
        saved = native(connection, old, new, command_id, kind, payload)
        if kind == "handoff":
            issued = json.loads(canonical_json(payload))
            xid = issued["command"]["context"]["goal_step"].pop("adoption_xid")
            assert connection.execute("SELECT txid_current()").fetchone() == (xid,)
            attempts.append(
                (
                    command_id,
                    saved.work_id,
                    saved.next_run_id,
                    saved.allowance.model_calls,
                    canonical_json(issued),
                    xid,
                )
            )
            if len(attempts) <= abort_count:
                connection.execute(
                    "DO $$ BEGIN RAISE EXCEPTION 'synthetic serialization conflict' "
                    f"USING ERRCODE = '{sqlstate}'; END $$"
                )
        return saved

    monkeypatch.setattr(service.pursuits, "_write", abort_adoption)
    changed = service.advance_pursuit(p, initial.pursuit_id)
    if abort_count == 3:
        assert (changed.status, changed.phase) == ("needs_attention", "handoff")
        assert changed.failure is not None and changed.failure.recovery is None
        assert changed.next_run_id == issued.next_run_id
        assert len(attempts) == 3 and effects.read_text() == "{}"
        with host.connect() as conn:
            assert conn.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)
            assert conn.execute(
                "SELECT count(*) FROM semantic_runs.goal_expectations"
            ).fetchone() == (0,)
        service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id="resume-handoff",
            expected_version=changed.version,
            kind="resume",
        )
        changed = service.advance_pursuit(p, initial.pursuit_id)
    assert changed.status == "active" and changed.phase == "execute", changed.message
    assert len(attempts) == abort_count + 1
    assert len({attempt[:-1] for attempt in attempts}) == 1
    assert len({attempt[-1] for attempt in attempts}) == len(attempts)
    committed = service.pursuits.receipt(p, initial.pursuit_id, attempts[-1][0], "handoff")
    assert committed["command"]["context"]["goal_step"]["adoption_xid"] == attempts[-1][-1]
    assert changed.next_run_id == issued.next_run_id
    assert changed.work_id == attempts[0][1]
    assert effects.read_text() == "{}"
    with host.connect() as conn:
        assert conn.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (1,)
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_expectations").fetchone() == (
            1,
        )

    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert completed.phase == "observe" and completed.status == "active"
    detail = read_assignment(service, p, initial.pursuit_id)
    assert detail.assignment.assignment_id == initial.pursuit_id
    assert len(detail.jobs) == 1 and detail.jobs[0].status == "completed"
    with host.connect() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_expectations").fetchone() == (
            1,
        )


def test_fresh_capacity_restart_after_adoption_before_work_issuance(
    goal_company, tmp_path, monkeypatch
):
    from datetime import timedelta

    from fyralis.execution import WorkNotFound
    from fyralis.execution.goal_pursuit import PursuitAllowance

    _, host, p, goal, service, state, _, effects = install_world(goal_company, tmp_path)
    state = advance_until(service, p, state.pursuit_id, "handoff")
    prepare = host.work.prepare_command

    def interrupted_before_issuance(*args):
        raise RuntimeError("Synthetic interruption after adoption, before Work issuance")

    monkeypatch.setattr(host.work, "prepare_command", interrupted_before_issuance)
    old = service.advance_pursuit(p, state.pursuit_id)
    assert old.status == "needs_attention" and old.phase == "handoff" and old.work_id
    with pytest.raises(WorkNotFound):
        host.work.store.read(p, old.work_id)
    assert effects.read_text() == "{}" and not old.allowance.unsettled
    host.pursuit_restart_authorizer = lambda principal, previous, reference: dict(
        authorization_id=reference,
        predecessor_id=old.pursuit_id,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        principal=p,
        allowance=PursuitAllowance(
            model_limit=20, tool_limit=16, deadline=host.clock.now() + timedelta(minutes=10)
        ),
    )
    command = dict(
        command_id="restart-unissued",
        expected_version=old.version,
        authorization_id="fresh-unissued-capacity",
    )
    receipt = service.pursuits.receipt
    monkeypatch.setattr(
        service.pursuits,
        "receipt",
        lambda *args: None if args[-1] == "handoff" else receipt(*args),
    )
    with pytest.raises(WorkNotFound):
        service.restart_pursuit(p, old.pursuit_id, **command)
    monkeypatch.setattr(service.pursuits, "receipt", receipt)
    new = service.restart_pursuit(p, old.pursuit_id, **command)
    assert new.predecessor_id == old.pursuit_id and new.admission_number == 2
    assert (new.goal_id, new.goal_version) == (old.goal_id, old.goal_version)
    assert new.phase == "assess" and new.work_id is None
    assert service.read_pursuit(p, old.pursuit_id).allowance == old.allowance
    assert service.restart_pursuit(p, old.pursuit_id, **command) == new
    monkeypatch.setattr(host.work, "prepare_command", prepare)
    completed = advance_until(service, p, new.pursuit_id, "observe")
    assert completed.status == "active", completed.message
    assert host.work.read(p, completed.work_id).status == "completed"
    import json

    assert len(json.loads(effects.read_text())) == 1
    assert service.read_pursuit(p, old.pursuit_id).allowance == old.allowance


def test_explicit_preparation_correction_completes_same_accepted_intervention(
    goal_company, tmp_path, monkeypatch
):
    from fyralis.semantic_loop.runtime import SemanticConversation

    errors = []
    fail = SemanticConversation.fail

    def capture_error(self, error):
        errors.append(repr(error))
        return fail(self, error)

    monkeypatch.setattr(SemanticConversation, "fail", capture_error)
    _, host, p, _, service, state, model, effects = install_world(goal_company, tmp_path)
    propose = model.propose

    def mistaken_binding(request):
        return propose(request).model_copy(update={"values": {"workspace": "missing-workspace"}})

    monkeypatch.setattr(model, "propose", mistaken_binding)
    stopped = advance_until(service, p, state.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.phase == "handoff", (
        stopped.message,
        errors,
    )
    assert stopped.work_id is not None and effects.read_text() == "{}"
    before = stopped.allowance.model_calls
    corrected = service.correct_pursuit_preparation(
        p,
        state.pursuit_id,
        command_id="correct-workspace",
        expected_version=stopped.version,
        values={"workspace": "company-files"},
    )
    assert corrected.status == "active", corrected.message
    launched = service.advance_pursuit(p, state.pursuit_id)
    assert launched.phase == "execute" and launched.work_id == stopped.work_id, launched.message
    assert launched.allowance.model_calls == before
    from tests.support.goal_work_loop import APPLY

    grant = host.authority.grant(p, APPLY)
    revoked = grant.model_copy(update={"revoked": True})
    host.authority.put_grant(p, revoked, expected=grant)
    blocked = service.advance_pursuit(p, state.pursuit_id)
    assert blocked.status == "needs_attention" and effects.read_text() == "{}"
    assert blocked.allowance.model_calls == before
    host.authority.put_grant(p, grant, expected=revoked)
    service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="resume-restored-tool",
        expected_version=blocked.version,
        kind="resume",
    )
    completed = advance_until(service, p, state.pursuit_id, "observe")
    assert completed.phase == "observe" and completed.status == "active", completed.message
    assert host.work.read(p, completed.work_id).status == "completed"


def test_pursuit_pause_blocks_direct_work_tick_and_native_control_api(goal_company, tmp_path):
    from fyralis.product.goal_work import ProductGoalWorkHttpApp
    from tests.app.test_goal_gap_http import invoke

    runtime, host, p, goal, service, state, model, _ = install_world(goal_company, tmp_path)
    state = advance_until(service, p, state.pursuit_id, "execute")
    assert state.status == "active", state.message
    api = ProductGoalWorkHttpApp(runtime.goal_next, host.execution, authenticate=lambda _: p)
    path = f"/goals/{goal.goal_id}/pursuits/{state.pursuit_id}"
    status, _, payload = invoke(api, path=path)
    assert status == 200 and payload["goal_pursuit"]["pursuit_id"] == state.pursuit_id
    command = {"command_id": "pause-native", "expected_version": state.version, "kind": "pause"}
    status, _, payload = invoke(api, path=path + "/commands", method="POST", payload=command)
    assert status == 200 and payload["goal_pursuit"]["status"] == "paused"
    before = host.work.store.read(p, state.work_id)
    assert host.work.tick(p, state.work_id) == before
    assert not model.decisions
    assert invoke(api, path=path.replace(goal.goal_id, "foreign-goal"))[0] == 403


def test_goal_step_keeps_exact_native_approval_guard(goal_company, tmp_path):
    import json

    from pydantic import SecretStr

    from fyralis.app import GoalHostPolicy
    from fyralis.foundation import PrincipalId, RunId
    from fyralis.objects import ObjectKind
    from fyralis.product import ProductGoalBrowserHttpApp
    from fyralis.product.session import ProductOperatorRouter
    from fyralis.providers.codex_cli import _prompt
    from fyralis.semantic_loop import AuthorityBinding
    from scripts.serve_company_preview import preview_host
    from tests.product.test_browser_product_e2e import invoke
    from tests.retrieval.conftest import register_object
    from tests.support.goal_work_loop import APPLY, CHECK

    runtime, host, p, _old_goal, service, seed, _ = goal_company
    bob = register_object(
        runtime.objects, p.tenant_id, "Bob", "bob-pursuit", kind=ObjectKind.PERSON
    )

    def authority(runtime, host, p, goal, service):
        runtime.decision_service._authorizer = lambda p, g: True
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("pursuit-authority")),
            command_id="bob-pursuit",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="bob-pursuit",
                subject_object_id=bob.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Bob approves the exact synthetic action.",
                basis_evidence_ids=(seed.sources[0],),
            ),
        )
        host.goal_completion_approvals = {APPLY.tool_id: "bob-pursuit"}

    instruction = (
        "Complete this goal. Publish the new qualification record only after Bob approves "
        "the exact change. Then independently verify the saved record."
    )
    runtime, host, p, goal, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=authority, instruction=instruction
    )
    selected = advance_until(service, p, state.pursuit_id, "handoff")
    assert selected.status == "active", selected.message
    turn = next(r for r in model.requests if r.goal_next_context is not None)
    assert instruction in _prompt(turn)  # Inspect the actual shared Codex rendering path.
    row = runtime.goal_next._store.get(p, run_id=selected.next_run_id)
    frozen = runtime.goal_next._store.frozen(row)
    assert frozen.question.goal_next_context.operations.requester_instruction == instruction
    state = advance_until(service, p, state.pursuit_id, "observe")
    assert state.status == "waiting" and state.wait_reason == "work", state.message
    frame = host.work.store.read(p, state.work_id)
    assert frame.wait.native_decision_id and effects.read_text() == "{}"
    assert not frame.results
    decision = runtime.decision_service.get(p, frame.wait.native_decision_id)
    reviewer = p.model_copy(update={"principal_id": PrincipalId("bob-pursuit")})
    origin = "http://127.0.0.1:5279"
    policies = tuple(
        GoalHostPolicy(
            principal=principal,
            company_name="Approval team",
            actor_object_id=actor,
            product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
            decision_owner_object_ids=frozenset({goal.owner_object_id}),
        )
        for principal, actor in ((p, seed.actor.object_id), (reviewer, bob.object_id))
    )
    profiles = []
    for i, policy in enumerate(policies):
        secret = SecretStr("approval-team-test-credential-0000000000-" + str(i))
        profiles.append(
            (
                secret,
                ProductGoalBrowserHttpApp(
                    runtime,
                    bearer_secret=secret,
                    policy=policy,
                    origin=origin,
                    secure_cookie=False,
                    require_session_context=True,
                ),
            )
        )
    app = preview_host(ProductOperatorRouter(tuple(profiles)), tmp_path, work_writes=True)
    sessions = []
    for secret, _ in profiles:
        code, headers, body = invoke(
            app,
            method="POST",
            path="/api/session",
            headers=(
                (b"origin", origin.encode()),
                (b"authorization", ("Bearer " + secret.get_secret_value()).encode()),
            ),
        )
        session = json.loads(body)
        assert code == 201 and session["operations"]["decision_commit"], body
        sessions.append(
            (
                (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
                (b"origin", origin.encode()),
                (b"x-fyralis-csrf", session["csrf_token"].encode()),
                (b"x-fyralis-session-context", session["session_context"].encode()),
                (b"content-type", b"application/json"),
            )
        )
    path = f"/api/decisions/{decision.decision_id}/commit"
    request = {
        "command_id": "approve",
        "expected_version": decision.version,
        "chosen_option_id": "approve",
    }
    code, _, body = invoke(app, method="POST", path=path, headers=sessions[0], body=request)
    assert code == 403 and json.loads(body)["error"] == "decision_denied", (code, body)
    code, _, body = invoke(app, method="POST", path=path, headers=sessions[1], body=request)
    assert code == 200 and json.loads(body)["committed_by"] == bob.object_id, (code, body)
    service.maintain_pursuits(lambda *a: p, limit=1)
    service.maintain_pursuits(lambda *a: p, limit=1)
    state = advance_until(service, p, state.pursuit_id, "observe")
    assert state.status == "active" and state.phase == "observe", state.message
    assert host.work.store.read(p, state.work_id).status == "completed"
    from fyralis.app.goal_work import observation_source

    frame = host.work.store.read(p, state.work_id)
    assert [(r.tool, r.status) for r in frame.results] == [
        (APPLY, "completed"),
        (CHECK, "completed"),
    ]
    service.observe(p, frame)
    service.observe(p, frame)
    action = next(r for r in frame.results if r.tool == APPLY)
    assert runtime.evidence.head(
        p.tenant_id, observation_source(state.work_id), "approval:" + action.command_id
    )
    from tests.retrieval.conftest import commit_evidence

    context = next(i for i in frame.inputs if i.key.startswith("goal-next-context:"))
    assert host.work.input_is_current(p, context)
    commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="baseline",
        revision="r2",
        content="Synthetic CRM original: conversion=17%; a foreign premise revision.",
    )
    assert not host.work.input_is_current(p, context)


@pytest.mark.parametrize("kind", ["factual", "owner_choice", "child"])
def test_next_question_decision_and_child_use_native_handoffs(goal_company, tmp_path, kind):
    from fyralis.app.decisions import DecisionCommitRequest
    from fyralis.foundation import HandleKind, RunId
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import (
        AuthorityBinding,
        DecisionOption,
        GoalNextAnswer,
        GoalNextGoal,
        GoalNextQuestion,
    )
    from fyralis.semantic_loop.goal_next import GoalNextDecisionRequest
    from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

    seed = goal_company[5]
    managed_children = {}

    def authority(runtime, host, p, goal, service):
        if kind == "child":
            from fyralis.app.goal_declarations import CreateGoalRequest

            child = runtime.goal_declarations.create(
                p,
                CreateGoalRequest(
                    command_id="managed-child",
                    owner_object_id=goal.owner_object_id,
                    desired_state="Reduce deployment to at most 6 days.",
                ),
            ).goal
            managed_children["goal"] = child
            service.start_pursuit(
                p,
                "separate-child-authority",
                "Complete child goal.",
                child.goal_id,
                child.version_id,
            )
        runtime.goal_next._inquiry_authorizer = lambda p, g: True
        runtime.decision_service._authorizer = lambda p, g: True
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("next-choice-authority")),
            command_id="next-choice",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="next-choice",
                subject_object_id=seed.actor.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Synthetic route choice.",
                basis_evidence_ids=(seed.sources[0],),
            ),
        )

    runtime, host, p, goal, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=authority
    )
    seed_published_inquiry(runtime, p, goal, model, coordinator=service)
    if kind == "factual":
        from fyralis.execution.preparation_contracts import LiteralValue
        from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
        from fyralis.tools import canonical_json
        from tests.support.goal_work_loop import CHECK

        service.oneoff_profiles = (
            TrustedVerificationProfile(
                profile_id="synthetic-current-observation",
                tool=CHECK,
                pointer="/done",
                expected=LiteralValue(value=False),
                semantics="Observe absence of an unperformed synthetic intervention.",
            ),
        )
        propose = model.propose

        def read_proposal(request):
            proposal = propose(request)
            raw = proposal.draft.model_dump(mode="json")
            raw["digest"] = ""
            raw["method"]["steps"] = [
                {
                    **raw["method"]["steps"][1],
                    "action": "Read the current synthetic intervention state.",
                    "depends_on": [],
                }
            ]
            raw["preparation"]["checks"][0]["expected"]["value"] = False
            raw["checks"]["coverage"][0]["profile_id"] = "synthetic-current-observation"
            raw["limits"]["effects"] = ["read"]
            return proposal.model_copy(
                update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
            )

        model.propose = read_proposal

    def recommendation(turn, source, default):
        owner = make_run_handle(
            p.tenant_id, turn.context.snapshot, HandleKind.OBJECT, str(goal.owner_object_id)
        )
        if kind == "child":
            item = GoalNextGoal(
                desired_state="Reduce deployment to at most 6 days.",
                existing_goal_id=managed_children["goal"].goal_id,
                owner_handle=owner,
                rationale=(
                    "Test the proposed source of friction as an independently tracked outcome."
                ),
                basis_evidence=(source.handle,),
                expectation=GoalExpectationDraft(
                    parent_effect="Conversion improves if friction is causal.",
                    observation_basis=(
                        "Compare qualified opportunities after deployment improvement."
                    ),
                ),
            )
        else:
            item = GoalNextQuestion(
                purpose=kind,
                question="Which approved route should we use?"
                if kind == "owner_choice"
                else "What do buyers say prevents conversion?",
                rationale="The answer determines the next intervention.",
                materiality="Different answers change the next action.",
                resolution_need="Original buyer evidence or the authorized route choice.",
                focus_objects=(owner,),
                basis_evidence=(source.handle,),
                novelty_reason="This specific question is not yet adopted.",
                decision_request=GoalNextDecisionRequest(
                    authority_binding_id="next-choice",
                    required_scope="approval",
                    options=(
                        DecisionOption(option_id="a", description="Approved route A"),
                        DecisionOption(option_id="b", description="Approved route B"),
                    ),
                )
                if kind == "owner_choice"
                else None,
            )
        return GoalNextAnswer(status="ready", recommendation=item)

    model.recommendation = recommendation
    state = advance_until(service, p, state.pursuit_id, "execute")
    if kind == "factual":
        assert state.status == "active" and state.work_id and state.expectation_id is None, (
            state.message
        )
        assert host.work.read(p, state.work_id).request.tools == (CHECK,)
        assert effects.read_text() == "{}"
        with host.connect() as connection:
            assert connection.execute(
                "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
                (state.destination_id,),
            ).fetchone() == ("open",)
        observed = advance_until(service, p, state.pursuit_id, "observe")
        assert observed.status == "active" and observed.phase == "observe", observed.message
        assert host.work.read(p, observed.work_id).status == "completed"
        assert effects.read_text() == "{}"
        return
    assert state.status == "waiting" and state.work_id is None, state.message
    from fyralis.execution.goal_pursuit_store import GoalPursuitStore

    handoff_key = state.pursuit_id + ":handoff:" + str(state.cycle)
    intent = service.pursuits.receipt(p, state.pursuit_id, handoff_key, "handoff")
    assert intent is not None and "command" not in intent
    before_restore = (
        state.allowance,
        len(model.requests),
        len(model.decisions),
        effects.read_bytes(),
    )
    with service.pursuits.claim(p, state.pursuit_id) as token:
        service.pursuits.change(
            p,
            state.pursuit_id,
            token,
            "historical-destructive-resume",
            "fixture",
            {"status": "active", "wait_reason": None},
        )
    service.pursuits = GoalPursuitStore(host.connect, host.clock)
    restored_wait = service.advance_pursuit(p, state.pursuit_id)
    assert restored_wait.status == "waiting" and restored_wait.wait_reason == state.wait_reason
    assert restored_wait.destination_id == state.destination_id
    assert restored_wait.expectation_id == state.expectation_id
    assert service.pursuits.receipt(p, state.pursuit_id, handoff_key, "handoff") == intent
    assert (
        restored_wait.allowance,
        len(model.requests),
        len(model.decisions),
        effects.read_bytes(),
    ) == before_restore
    state = restored_wait
    if kind == "child":
        child = managed_children["goal"]
        child_run = service.pursuits.find(p, child.goal_id, child.version_id)
        service.control_pursuit(
            p,
            child_run.pursuit_id,
            command_id="external-owner-pause",
            expected_version=child_run.version,
            kind="pause",
        )
    before = len(model.requests)
    service._pursuit_after = None
    service.maintain_pursuits(lambda *a: p, limit=8)
    assert len(model.requests) == before
    state = service.read_pursuit(p, state.pursuit_id)
    if kind == "child":
        assert state.message.startswith("Child Goal is paused:"), state.message
        service._pursuit_after = None
        service.maintain_pursuits(lambda *a: p, limit=8)
        assert service.read_pursuit(p, state.pursuit_id) == state
        assert len(model.requests) == before
    paused = service.control_pursuit(
        p,
        state.pursuit_id,
        command_id="pause-waiting-parent",
        expected_version=state.version,
        kind="pause",
    )
    service.pursuits = GoalPursuitStore(host.connect, host.clock)
    assert service.read_pursuit(p, state.pursuit_id) == paused
    assert paused.paused_from_status == "waiting" and paused.wait_reason == state.wait_reason
    service._pursuit_after = None
    service.maintain_pursuits(lambda *a: p, limit=8)
    assert service.read_pursuit(p, state.pursuit_id) == paused
    assert len(model.requests) == before

    def resume_parent_after_native_event():
        service._pursuit_after = None
        service.maintain_pursuits(lambda *a: p, limit=8)
        assert service.read_pursuit(p, state.pursuit_id) == paused
        assert effects.read_text() == "{}"
        resumed = service.control_pursuit(
            p,
            state.pursuit_id,
            command_id="resume-waiting-parent",
            expected_version=paused.version,
            kind="resume",
        )
        assert resumed.status == "waiting" and resumed.wait_reason == state.wait_reason
        assert (
            resumed.destination_id == state.destination_id and resumed.allowance == paused.allowance
        )
        assert service.advance_pursuit(p, state.pursuit_id) == resumed
        return resumed

    if kind == "owner_choice":
        decision = runtime.decision_service.get(p, state.destination_id)
        runtime.decision_service.commit(
            p,
            decision.decision_id,
            DecisionCommitRequest(
                command_id="choose-a", expected_version=decision.version, chosen_option_id="a"
            ),
            actor_object_id=seed.actor.object_id,
        )
        resume_parent_after_native_event()
        assert len(model.requests) == before
        service._pursuit_after = None
        service.maintain_pursuits(lambda *a: p, limit=8)
        restored = service.read_pursuit(p, state.pursuit_id)
        assert restored.status == "active" and restored.phase == "select", restored.message
        context = model.requests[-1].goal_assessment_context
        assert any(s.role == "authorization" for s in context.sources)
        assert len(model.requests) == before + 1
    else:
        child = runtime.goal_gaps.read_goal(p, state.destination_id)
        assert child.goal_id != goal.goal_id and child.status == "active"
        assert runtime.goal_outcomes.read(p, goal.goal_id, state.expectation_id).status == "open"
        from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
        from tests.retrieval.conftest import commit_evidence

        source = commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="synthetic-crm",
            item="child-review",
            content=(
                "Synthetic CRM original: conversion=18%; deployment=6 days; independently"
                " measured child target met, parent conversion unchanged."
            ),
        )
        original_achievement = model.achievement_for if hasattr(model, "achievement_for") else None

        def child_achievement(request, source, gap):
            if request.goal_assessment_context.goal_id == child.goal_id:
                return gap.model_copy(
                    update={
                        "achievement": GoalAchievementAssessment(
                            status="achieved",
                            rationale="Original measurement confirms deployment at 6 days.",
                            basis_evidence=(source.handle,),
                        )
                    }
                )
            return original_achievement(request, source, gap) if original_achievement else gap

        model.achievement_for = child_achievement
        child_pursuit = service.start_pursuit(
            p, "separate-child-authority", "Complete child goal.", child.goal_id, child.version_id
        )
        child_pursuit = service.control_pursuit(
            p,
            child_pursuit.pursuit_id,
            command_id="external-owner-resume",
            expected_version=child_pursuit.version,
            kind="resume",
        )
        service.supply_pursuit_sources(
            p,
            child_pursuit.pursuit_id,
            command_id="child-measurement",
            evidence_ids=(source.evidence_id,),
        )
        assessed = service.advance_pursuit(p, child_pursuit.pursuit_id)
        assert assessed.phase == "close", assessed.message
        assert service.advance_pursuit(p, child_pursuit.pursuit_id).status == "achieved"
        resume_parent_after_native_event()
        # Parent only observes the externally completed child. It never dispatches it recursively.
        service._pursuit_after = None
        service.maintain_pursuits(lambda *a: p, limit=8)
        parent = service.read_pursuit(p, state.pursuit_id)
        assert parent.phase == "reassess" and parent.status == "active", parent.message
        parent = service.advance_pursuit(p, state.pursuit_id)
        assert parent.phase == "reassess" and parent.status == "active", parent.message
        outcome = runtime.goal_outcomes.read(p, goal.goal_id, state.expectation_id)
        assert outcome.latest_assessment.answer.goal_outcome.parent_effect.status == "not_supported"
        assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


def test_partial_intervention_is_observed_before_replanning(goal_company, tmp_path):
    import json

    from tests.support.goal_work_loop import APPLY

    runtime, host, p, _, service, state, _, effects = install_world(goal_company, tmp_path)
    queued = advance_until(service, p, state.pursuit_id, "execute")
    for _ in range(8):
        service.advance_pursuit(p, state.pursuit_id)
        frame = host.work.store.read(p, queued.work_id)
        if any(r.tool == APPLY and r.status == "completed" for r in frame.results):
            break
    before = effects.read_bytes()
    host.work.control_response(
        p, queued.work_id, command_id="stop-partial", expected_version=frame.version, kind="cancel"
    )
    stopped = service.advance_pursuit(p, state.pursuit_id)
    assert stopped.status == "needs_attention"
    observed = service.replan_pursuit(
        p, state.pursuit_id, command_id="observe-partial", expected_version=stopped.version
    )
    assert observed.phase == "observe"
    reassess = service.advance_pursuit(p, state.pursuit_id)
    assert reassess.phase == "reassess" and reassess.status == "active", reassess.message
    assert effects.read_bytes() == before
    originals = runtime.evidence.get_many(p.tenant_id, reassess.observation_ids, p)
    assert any(
        json.loads(e.candidate.content).get("kind") == "native_work_retirement" for e in originals
    )


def test_resume_after_declined_next_reassesses_without_replaying_consumed_attempt(
    goal_company,
    tmp_path,
):
    from fyralis.semantic_loop import GoalNextAnswer

    _, _, principal, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    assessed = service.advance_pursuit(principal, initial.pursuit_id)
    assert (assessed.status, assessed.phase) == ("active", "select")
    # Seed the reassessment entry point after the earlier intervention was cleared.
    with service.pursuits.claim(principal, assessed.pursuit_id) as token:
        service.pursuits.change(
            principal,
            assessed.pursuit_id,
            token,
            "ready-to-reassess",
            "fixture",
            {"phase": "reassess"},
        )
    assessed = service.advance_pursuit(principal, assessed.pursuit_id)
    assert (assessed.status, assessed.phase) == ("active", "select")
    model.recommendation = lambda *args: GoalNextAnswer(status="insufficient_context")
    stopped = service.advance_pursuit(principal, initial.pursuit_id)
    assert (stopped.status, stopped.phase, stopped.wait_reason) == (
        "needs_attention",
        "reassess",
        "no_supported_next",
    )
    consumed = f"{stopped.pursuit_id}:{stopped.cycle}:reassess:{stopped.attempt}"
    prior_receipt = service.pursuits.receipt(principal, stopped.pursuit_id, consumed, "assessed")
    assert prior_receipt is not None
    saved_effects = effects.read_bytes()
    resumed = service.control_pursuit(
        principal,
        stopped.pursuit_id,
        command_id="resume-after-declined-next",
        expected_version=stopped.version,
        kind="resume",
    )
    assert resumed.attempt == stopped.attempt + 1 and resumed.allowance == stopped.allowance
    completed = service.advance_pursuit(principal, resumed.pursuit_id)
    assert (completed.status, completed.phase) == ("active", "select"), completed.message
    fresh = f"{completed.pursuit_id}:{completed.cycle}:reassess:{resumed.attempt}"
    assert fresh != consumed
    assert service.pursuits.receipt(principal, completed.pursuit_id, fresh, "assessed") is not None
    assert (
        service.pursuits.receipt(principal, stopped.pursuit_id, consumed, "assessed")
        == prior_receipt
    )
    assert effects.read_bytes() == saved_effects
