"""Goal composition retains native exact approval, typed transfers and current authority."""

import json

import pytest

from fyralis.app.capability_execution import StepTool
from fyralis.app.workflow_learning import _definition
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import Contract
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import ToolBinding, ToolRef, canonical_json
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import Input, Output, install_world, seed_published_inquiry
from tests.support.modular_company_seed import SeedAbility, seed_modular_company

FETCH = ToolRef(tool_id="synthetic.component_fetch", version=1)
ISSUE = ToolRef(tool_id="synthetic.component_issue_token", version=1)
VERIFY = ToolRef(tool_id="synthetic.component_verify", version=1)
TOKEN = "native-component-token"


class Fetched(Contract):
    done: bool
    token: str


class Verify(Input):
    token: str


def primitive(tool, name):
    """One recorded, source-backed primitive; the composition supplies the cross-method transfer."""
    draft = WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": "primitive-" + name,
                "provider_object_id": "fixture",
                "name": name,
                "outcome": {"description": "Read the exact " + name, "outputs": [name]},
                "context": {
                    "applicability": ["Synthetic native component"],
                    "sources": [{"reference": "primitive-source", "kind": "reported_practice"}],
                },
                "method": {
                    "steps": [
                        {"key": name, "action": "Read " + name, "tools": [tool.model_dump()]}
                    ],
                    "rules": [
                        {
                            "key": name,
                            "description": "Check " + name,
                            "enforcement": "check",
                            "target": name,
                            "explanation": "Actual native read result",
                        }
                    ],
                },
                "checks": {
                    "coverage": [
                        {"rule_key": name, "check_key": name, "profile_id": "component-" + name}
                    ]
                },
                "limits": {
                    "scope": "Synthetic reads only",
                    "effects": ["read"],
                    "stop_conditions": ["Missing current authority"],
                },
                "preparation": {
                    "slots": [
                        {"key": "workspace", "type": "reference", "reference_kind": "workspace"},
                        {"key": "work_id", "type": "string"},
                    ],
                    "resources": [{"slot": "workspace"}],
                    "slot_arguments": [
                        {
                            "target_step": name,
                            "target_tool": tool.model_dump(),
                            "argument_pointer": pointer,
                            "source": {"kind": "slot", "slot": slot, "field": field},
                        }
                        for pointer, slot, field in (
                            ("/resource_id", "workspace", "native_id"),
                            ("/work_id", "work_id", "value"),
                        )
                    ],
                    "checks": [
                        {
                            "key": name,
                            "description": "Exact native readback",
                            "tool": tool.model_dump(),
                            "pointer": "/done",
                            "expected": {"kind": "literal", "value": True},
                            "resources": [{"slot": "workspace"}],
                        }
                    ],
                },
            }
        )
    )
    if name != "fetch":
        return draft
    raw = draft.model_dump(mode="json")
    raw["digest"] = ""
    raw["method"]["steps"].insert(
        0,
        {
            "key": "issue",
            "action": "Issue the exact synthetic token",
            "tools": [ISSUE.model_dump()],
        },
    )
    raw["method"]["steps"][1]["depends_on"] = ["issue"]
    raw["limits"].update(scope="Approved synthetic token issuance only", effects=["read", "write"])
    raw["preparation"]["slot_arguments"] += [
        {**argument, "target_step": "issue", "target_tool": ISSUE.model_dump()}
        for argument in raw["preparation"]["slot_arguments"]
    ]
    return WorkflowDraft.model_validate_json(canonical_json(raw))


def test_goal_composes_two_current_methods_with_typed_transfer_and_revalidates(
    goal_company, tmp_path, monkeypatch
):
    captures = []
    refs = []
    token_file = tmp_path / "component-token.json"
    token_file.write_text("{}")
    approvals = []
    approved_actions = []
    approvers = {}

    def configure(runtime, host, p, goal, service):
        # Use the same native resource resolver as the ordinary synthetic world.
        from tests.support.goal_work_loop import APPLY

        resource_binding = next(binding for binding in host.bindings if binding.ref == APPLY)

        def resources(context, arguments):
            return tuple(
                resource.model_copy(update={"role": "input"})
                for resource in resource_binding.resolve(context, arguments)
            )

        def read_token():
            values = json.loads(token_file.read_text())
            return Fetched(done=bool(values), token=next(iter(values.values()), ""))

        def issue(context, _arguments):
            values = json.loads(token_file.read_text())
            values.setdefault(context.command_id, TOKEN)
            token_file.write_text(json.dumps(values))
            return read_token()

        from fyralis.tools.reconciliation import ConfirmedReadback

        additions = (
            ToolBinding(
                ISSUE,
                "Issue one local token after exact Bob approval",
                "write",
                host.connection_id,
                Input,
                Fetched,
                resource_binding.resolve,
                issue,
                reconcile=lambda _c, _a: ConfirmedReadback(read_token()),
            ),
            ToolBinding(
                FETCH,
                "Fetch a native token",
                "read",
                host.connection_id,
                Input,
                Fetched,
                resources,
                lambda _c, _a: read_token(),
            ),
            ToolBinding(
                VERIFY,
                "Verify the predecessor token",
                "read",
                host.connection_id,
                Verify,
                Output,
                resources,
                lambda _c, args: Output(done=args.token == TOKEN),
            ),
        )
        for binding in additions:
            host.dispatcher.register(binding)
        host.bindings = (*host.bindings, *additions)
        from datetime import timedelta

        host.grant_local_tools(p, (p,), valid_until=host.clock.now() + timedelta(hours=1))
        abilities = []
        for tool, name in ((FETCH, "fetch"), (VERIFY, "verify")):
            draft = primitive(tool, name)
            abilities.append(
                SeedAbility(
                    key=name,
                    definition=_definition(
                        draft, LearningObservation(entry_version_id="fixture:1", quote="Fixture")
                    ),
                    preparation=draft.preparation,
                    step_tools=tuple(
                        StepTool(step_key=step.key, tool=ref)
                        for step in draft.method.steps
                        for ref in step.tools
                    ),
                    source_text="Supported synthetic "
                    + name
                    + " procedure; exact approval for writes.",
                )
            )
        seeded = seed_modular_company(
            host.connect,
            p,
            abilities=tuple(abilities),
            execution=host.execution,
            clock=host.clock,
            key="goal-components",
            company_name="Synthetic components",
            actor_name="Component Preparer",
        )
        refs.extend(seeded.bindings)
        service.oneoff_profiles = tuple(
            TrustedVerificationProfile(
                profile_id="component-" + name,
                tool=tool,
                pointer="/done",
                semantics="Verify the actual " + name + " result",
            )
            for tool, name in ((FETCH, "fetch"), (VERIFY, "verify"))
        )

        from fyralis.foundation import RunId
        from fyralis.objects import ObjectKind
        from fyralis.semantic_loop import AuthorityBinding
        from tests.retrieval.conftest import register_object

        bob = register_object(
            runtime.objects, p.tenant_id, "Component Bob", "component-bob", kind=ObjectKind.PERSON
        )
        approvers["bob"] = bob
        runtime.decision_service._authorizer = lambda _p, _goal: True
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("component-bob")),
            command_id="component-bob",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="component-bob",
                subject_object_id=bob.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Bob approves each exact synthetic token issuance.",
                basis_evidence_ids=(goal_company[5].sources[0],),
            ),
        )
        host.goal_completion_approvals = {ISSUE.tool_id: "component-bob"}

    runtime, host, p, goal, service, initial, model, _ = install_world(
        goal_company, tmp_path, before_start=configure
    )
    seed_published_inquiry(runtime, p, goal, model, coordinator=service)

    def propose(request):
        captures.append(request)
        assert request.approval_bindings == {ISSUE.tool_id: "component-bob"}
        components = tuple(
            c
            for c in request.components
            if c.method.capability_id in {b.capability.capability_id for b in refs}
        )
        assert len(components) == 2
        by_name = {c.name: c for c in components}
        raw = primitive(FETCH, "fetch").model_dump(mode="json")
        raw.update(
            draft_id=request.draft_id,
            provider_object_id=request.provider_object_id,
            name="Composed native read",
            digest="",
        )
        raw["outcome"]["description"] = request.instruction
        raw["context"]["sources"] = [{"reference": request.draft_id, "kind": "instruction"}]
        raw["context"]["sources"] += [
            {"reference": source, "kind": "reported_practice"}
            for c in components
            for source in c.source_refs
        ]
        raw["method"]["steps"] = [
            {
                "key": name,
                "action": "Use recorded " + name,
                "tools": [],
                "component": by_name[name].method.model_dump(mode="json"),
                "depends_on": ["fetch"] if name == "verify" else [],
            }
            for name in ("fetch", "verify")
        ]
        raw["method"]["rules"] = []
        raw["checks"]["coverage"] = []
        raw["preparation"]["slot_arguments"] = []
        raw["preparation"]["checks"] = []
        for name in ("fetch", "verify"):
            c = by_name[name]
            raw["method"]["rules"] += [
                {
                    "key": name,
                    "description": "Check " + name,
                    "enforcement": "check",
                    "target": name,
                    "explanation": "Native readback",
                }
            ]
            raw["checks"]["coverage"] += [
                {"rule_key": name, "check_key": name, "profile_id": "component-" + name}
            ]
            raw["preparation"]["slot_arguments"] += [
                {**a.model_dump(mode="json"), "target_step": name + "::" + a.target_step}
                for a in c.preparation.slot_arguments
            ]
            raw["preparation"]["checks"] += [
                c.model_dump(mode="json") for c in c.preparation.checks
            ]
        raw["preparation"]["handoffs"] = [
            {
                "source_step": "fetch::" + by_name["fetch"].steps[-1].key,
                "target_step": "verify::" + by_name["verify"].steps[0].key,
                "source_tool": FETCH.model_dump(),
                "target_tool": VERIFY.model_dump(),
                "output_pointer": "/token",
                "argument_pointer": "/token",
            }
        ]
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=WorkflowDraft.model_validate_json(canonical_json(raw)),
            explanation="Compose exact native methods",
            values=request.values,
        )

    from tests.support.unfamiliar_work_control import CompiledWorkControl

    monkeypatch.setattr(model, "propose", propose)
    monkeypatch.setattr(model, "next", CompiledWorkControl().next)
    worker = host.worker(principal=lambda *_: p)
    for _ in range(32):
        state = service.read_pursuit(p, initial.pursuit_id)
        assert state.status != "needs_attention", state.message
        if state.phase == "observe":
            break
        if state.work_id:
            current = host.work.store.read(p, state.work_id)
            assert all(
                message in {f"Native Decision {identity}: approve" for identity in approvals}
                for message in current.messages
            ), current.messages
            assert all(result.status == "completed" for result in current.results), current.results
            if current.wait and current.wait.native_decision_id:
                from fyralis.app.decisions import DecisionCommitRequest, DecisionDenied

                decision = runtime.decision_service.get(p, current.wait.native_decision_id)
                if decision.status != "committed":
                    assert current.pending is not None and current.pending.tool == ISSUE
                    assert token_file.read_text() == "{}"
                    request = DecisionCommitRequest(
                        command_id="component-approve",
                        expected_version=decision.version,
                        chosen_option_id="approve",
                    )
                    with pytest.raises(DecisionDenied):
                        runtime.decision_service.commit(
                            p,
                            decision.decision_id,
                            request,
                            actor_object_id=goal_company[5].actor.object_id,
                        )
                    assert token_file.read_text() == "{}"
                    runtime.decision_service.commit(
                        p,
                        decision.decision_id,
                        request,
                        actor_object_id=approvers["bob"].object_id,
                    )
                    approvals.append(decision.decision_id)
                    approved_actions.append(current.pending)
        worker.run_once(limit=8)
    else:
        raise AssertionError((state, host.work.read(p, state.work_id)))
    assert state.status == "active", state.message
    work = host.work.read(p, state.work_id)
    assert work.status == "completed", work.messages
    assert len(captures) == 1 and len(work.request.step_bindings) == 3
    assert len(work.request.handoffs) == 1
    assert {r.tool for r in work.results} == {ISSUE, FETCH, VERIFY}
    assert len(approvals) == 1 and list(json.loads(token_file.read_text()).values()) == [TOKEN]
    assert [
        invocation for invocation in work.invocations if invocation.tool == ISSUE
    ] == approved_actions
    inputs = tuple(item for item in work.inputs if item.kind == "capability")
    assert len(inputs) == 2
    assert all(host.execution.authorize_input(p, item) for item in inputs)
    assert all(host.execution.input_is_current(p, item) for item in inputs)
    host.execution.retire(p, refs[0])
    assert not all(host.execution.input_is_current(p, item) for item in inputs)
    command = service.pursuits.receipt(
        p, state.pursuit_id, state.pursuit_id + ":handoff:0", "handoff"
    )["command"]
    from fyralis.execution.preparation_contracts import PreparationCommand

    with pytest.raises(PermissionError):
        service.pursuit_recipe(p, PreparationCommand.model_validate_json(canonical_json(command)))
