"""Native host eligibility and adoption, with no company/model providers."""

import pytest

from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def test_missing_oneoff_route_is_not_offered_as_factual_work(goal_company, tmp_path):
    runtime, _, p, goal, service, _, _, _ = install_world(goal_company, tmp_path)
    runtime.goal_next._inquiry_authorizer = None
    assert "factual" not in service.operation_context(p, goal).handoffs
    runtime.goal_next._inquiry_authorizer = lambda *_: True
    assert "factual" in service.operation_context(p, goal).handoffs
    service.proposer = None
    service.oneoff_profiles = ()
    offer = service.operation_context(p, goal)
    assert offer is not None and not offer.oneoff_available
    assert "factual" not in offer.handoffs


def test_saved_offer_filters_template_leaf_scope_and_current_binding(
    goal_company, tmp_path, monkeypatch
):
    from fyralis.tools import ToolRef

    _, host, p, goal, service, _, _, _ = install_world(goal_company, tmp_path)
    offered = service.execution_options(p, goal)
    assert offered
    selected = offered[0]
    binding = host.execution.read(p, selected.capability, selected.binding_version)
    read = host.execution.read
    discover = host.dispatcher.discover
    bound_steps = host.execution.bound_steps

    with monkeypatch.context() as patch:
        patch.setattr(
            host.execution,
            "read",
            lambda principal, capability, version: (
                binding.model_copy(update={"preparation": None})
                if capability == selected.capability
                else read(principal, capability, version)
            ),
        )
        assert selected not in service.execution_options(p, goal)

    with monkeypatch.context() as patch:

        def revoked(principal, capability, version):
            if capability == selected.capability:
                raise PermissionError("The current saved binding was revoked")
            return read(principal, capability, version)

        patch.setattr(host.execution, "read", revoked)
        assert selected not in service.execution_options(p, goal)

    selected_tool = bound_steps(p, binding)[0].tools[0]
    with monkeypatch.context() as patch:
        patch.setattr(
            host.dispatcher,
            "discover",
            lambda principal, **kwargs: tuple(
                t for t in discover(principal, **kwargs) if t.tool != selected_tool
            ),
        )
        assert selected not in service.execution_options(p, goal)

    with monkeypatch.context() as patch:
        patch.setattr(
            host.dispatcher,
            "discover",
            lambda principal, **kwargs: tuple(
                t.model_copy(update={"resource_ids": ("outside-frozen-grant",)})
                if t.tool == selected_tool
                else t
                for t in discover(principal, **kwargs)
            ),
        )
        assert selected not in service.execution_options(p, goal)

    with monkeypatch.context() as patch:
        steps = bound_steps(p, binding)
        nested_leaf = steps[0].model_copy(
            update={"tools": (ToolRef(tool_id="outside.nested_component", version=1),)}
        )
        patch.setattr(
            host.execution,
            "bound_steps",
            lambda principal, candidate, **kwargs: (
                (*steps, nested_leaf)
                if candidate.capability == selected.capability
                else bound_steps(principal, candidate, **kwargs)
            ),
        )
        assert selected not in service.execution_options(p, goal)
    # The same admitted method becomes usable again when its actual prerequisites return.
    assert selected in service.execution_options(p, goal)


@pytest.mark.parametrize("concurrent", [False, True])
def test_native_child_adoption_cannot_create_a_dependency_cycle(
    goal_company, tmp_path, monkeypatch, concurrent
):
    from fyralis.app.goal_declarations import CreateGoalRequest
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import GoalNextAnswer, GoalNextGoal
    from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

    children = {}

    def admit_child(runtime, host, p, goal, service):
        child = runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="independent-child",
                owner_object_id=goal.owner_object_id,
                desired_state="Reduce deployment to at most six days.",
            ),
        ).goal
        children["goal"] = child
        children["pursuit"] = service.start_pursuit(
            p,
            "independent-child-authority",
            "Complete the child Goal.",
            child.goal_id,
            child.version_id,
        )

    runtime, _, p, goal, service, initial, model, effects = install_world(
        goal_company, tmp_path, before_start=admit_child
    )
    # A frozen advisory/legacy offer cannot substitute for current adoption checks.
    runtime.goal_next.pursuit_operations = lambda *_: None
    service.supply_pursuit_sources(
        p,
        children["pursuit"].pursuit_id,
        command_id="child-business-originals",
        evidence_ids=(runtime.evidence.head(p.tenant_id, "synthetic-crm", "baseline").evidence_id,),
    )

    def choose_child(turn, source, default):
        target = (
            children["goal"] if turn.goal_next_context.goal_version_id == goal.version_id else goal
        )
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextGoal(
                desired_state=target.desired_state,
                existing_goal_id=target.goal_id,
                owner_handle=make_run_handle(
                    p.tenant_id,
                    turn.context.snapshot,
                    HandleKind.OBJECT,
                    str(goal.owner_object_id),
                ),
                rationale="The admitted outcome is needed before the parent can advance.",
                basis_evidence=(source.handle,),
                expectation=GoalExpectationDraft(
                    parent_effect="The independently tracked outcome enables parent progress.",
                    observation_basis="Observe the child's native Goal outcome.",
                ),
            ),
        )

    model.recommendation = choose_child
    a = advance_until(service, p, initial.pursuit_id, "handoff")
    if concurrent:
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        b = advance_until(service, p, children["pursuit"].pursuit_id, "handoff")
        barrier = Barrier(2)
        load = service.pursuits._load

        def overlapping_snapshot(connection, principal, pursuit_id, *, lock=False):
            loaded = load(connection, principal, pursuit_id, lock=lock)
            if lock and connection.execute("SHOW transaction_isolation").fetchone() == (
                "serializable",
            ):
                # Both independent adoptions read their parent before either can commit.
                barrier.wait(timeout=15)
            return loaded

        monkeypatch.setattr(service.pursuits, "_load", overlapping_snapshot)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = tuple(pool.map(lambda s: service.advance_pursuit(p, s.pursuit_id), (a, b)))
        assert sum(s.status == "waiting" for s in results) == 1, results
        held = next(s for s in results if s.status != "waiting")
        assert "dependenc" in str(held.correction_feedback or held.message).lower()
        assert effects.read_text() == "{}"
        return
    a = service.advance_pursuit(p, a.pursuit_id)
    assert a.status == "waiting" and a.destination_id == children["goal"].goal_id, a.message
    b = advance_until(service, p, children["pursuit"].pursuit_id, "handoff")
    b = service.advance_pursuit(p, b.pursuit_id)
    assert not (b.status == "waiting" and b.destination_id == goal.goal_id)
    assert b.failure is not None or b.phase == "select"
    assert "cycle" in str(b.correction_feedback or b.message).lower()
    assert effects.read_text() == "{}"
    assert service.read_pursuit(p, a.pursuit_id).destination_id == children["goal"].goal_id


def test_native_execution_offer_does_not_depend_on_first_discovery_page(
    goal_company, tmp_path, monkeypatch
):
    _, host, p, goal, service, *_ = install_world(goal_company, tmp_path)
    native = service.execution_options(p, goal)
    assert native
    # Discovery may omit the bound method; only the native binding store grants execution.
    monkeypatch.setattr(host.execution.capabilities, "catalog", lambda *a, **kw: ())
    assert service.execution_options(p, goal) == native


def test_approval_and_resources_do_not_inherit_display_limits(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    from tests.support.goal_work_causal import install_causal_world

    runtime, _host, p, goal, service, state, *_ = install_causal_world(
        connection_factory, tmp_path, tenant, instant
    )
    authorities = runtime.decision_service.available_authorities(p, goal.goal_id)
    assert authorities
    selected = authorities[0]
    from fyralis.foundation import RunId
    from fyralis.semantic_loop.authority import AuthorityBinding

    for i in range(16):
        native = AuthorityBinding.model_validate(
            {key: getattr(selected, key) for key in AuthorityBinding.model_fields}
            | {"binding_id": f"aaa-prefix-{i:02}"}
        )
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId(f"prefix-{i}")),
            command_id=native.binding_id,
            expected_version=0,
            binding=native,
        )
    issued = runtime.decision_service.available_authorities(p, goal.goal_id)
    assert len(issued) == 17 and selected.binding_id in {a.binding_id for a in issued}
    ordered = (*tuple(a for a in issued if a.binding_id != selected.binding_id), selected)
    monkeypatch.setattr(runtime.decision_service, "available_authorities", lambda *a: ordered)
    granted = state.model_copy(
        update={
            "grant": state.grant.model_copy(
                update={
                    "approval_bindings": {"synthetic.write": selected.binding_id},
                    "resources": frozenset(
                        {"company-files", *(f"workspace-{i}" for i in range(63))}
                    ),
                }
            )
        }
    )
    assert service._approval_routes(p, granted, {"synthetic.write"}) == {
        "synthetic.write": selected.binding_id
    }
    from fyralis.semantic_loop.goal_next import GoalNextOperations

    offered = GoalNextOperations(
        tools=(),
        resource_ids=tuple(sorted(granted.grant.resources)),
        oneoff_available=False,
        handoffs=(),
    )
    assert set(offered.resource_ids) == granted.grant.resources


@pytest.mark.parametrize("pause_child", [False, True])
def test_native_child_outside_discovery_page_is_issued_and_reauthorized(
    goal_company, tmp_path, monkeypatch, pause_child
):
    from fyralis.app.goal_declarations import CreateGoalRequest
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import GoalNextAnswer, GoalNextGoal
    from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

    children = {}

    def admit(runtime, host, p, goal, service):
        for i in range(16):
            runtime.goal_declarations.create(
                p,
                CreateGoalRequest(
                    command_id=f"discovery-only-{i}",
                    owner_object_id=goal.owner_object_id,
                    desired_state=f"Independent objective {i}",
                ),
            )
        child = runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="off-page-child",
                owner_object_id=goal.owner_object_id,
                desired_state="Resolve the dependent outcome",
            ),
        ).goal
        children["goal"] = child
        children["pursuit"] = service.start_pursuit(
            p, "admit-off-page", "Complete this Goal.", child.goal_id, child.version_id
        )

    runtime, _host, p, _goal, service, state, model, effects = install_world(
        goal_company, tmp_path, before_start=admit
    )
    load = runtime.goals.load

    def first_page(*args, **kwargs):
        page = load(*args, **kwargs)
        if not kwargs.get("goal_ids"):
            return page.model_copy(
                update={
                    "goals": tuple(g for g in page.goals if g.goal_id != children["goal"].goal_id),
                    "complete": False,
                }
            )
        return page

    monkeypatch.setattr(runtime.goals, "load", first_page)

    def select(turn, source, default):
        child = children["goal"]
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextGoal(
                desired_state=child.desired_state,
                rationale="Resolve the native managed dependency",
                owner_handle=make_run_handle(
                    p.tenant_id,
                    turn.context.snapshot,
                    HandleKind.OBJECT,
                    str(child.owner_object_id),
                ),
                existing_goal_id=child.goal_id,
                basis_evidence=(source.handle,),
                expectation=GoalExpectationDraft(
                    parent_effect="The dependent outcome permits progress",
                    observation_basis="Observe the canonical child Goal",
                ),
            ),
        )

    model.recommendation = select
    state = advance_until(service, p, state.pursuit_id, "handoff")
    if pause_child:
        child = service.read_pursuit(p, children["pursuit"].pursuit_id)
        service.control_pursuit(
            p,
            child.pursuit_id,
            command_id="pause-child",
            expected_version=child.version,
            kind="pause",
        )
    after = service.advance_pursuit(p, state.pursuit_id)
    if pause_child:
        assert after.destination_id is None and after.phase == "select"
    else:
        assert after.status == "waiting" and after.destination_id == children["goal"].goal_id, (
            after.message
        )
    assert effects.read_text() == "{}"


def test_missing_tool_result_corrects_before_authoring_and_completes_on_same_assignment(
    goal_company,
    tmp_path,
    monkeypatch,
):
    import json

    from tests.product.test_goal_work_boundary_recovery import read_assignment
    from tests.retrieval.conftest import commit_evidence
    from tests.support.goal_work_loop import CHECK

    runtime, _, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    original = model.deliberate
    propose = model.propose
    next_decision = model.next
    selected = []
    authored = []
    wrong_queries = []

    def deliberate(turn):
        answer = original(turn)
        if turn.goal_next_context is None:
            return answer
        tool = next(
            tool
            for tool in turn.goal_next_context.operations.tools
            if tool.tool_id == CHECK.tool_id
        )
        selected.append(turn)
        assert set(tool.model_dump().get("output_schema", {}).get("properties", {})) == {"done"}
        from fyralis.semantic_loop.goal_next import GoalNextQueryTerm, GoalNextToolOutput

        item = answer.calls[0].goal_next.recommendation
        pointer = "/window_assignments" if len(selected) == 1 else "/done"
        call = answer.calls[0].model_copy(
            update={
                "goal_next": answer.calls[0].goal_next.model_copy(
                    update={
                        "recommendation": item.model_copy(
                            update={
                                "required_tool_outputs": (
                                    GoalNextToolOutput(
                                        tool_id=tool.tool_id,
                                        version=tool.version,
                                        pointer=pointer,
                                        query=(
                                            GoalNextQueryTerm(
                                                pointer="/resource_id", value_json='"company-files"'
                                            ),
                                        ),
                                    ),
                                )
                            }
                        )
                    },
                )
            }
        )
        return answer.model_copy(update={"calls": (call,)})

    def author(request):
        assert len(selected) == 2
        (promised,) = request.next_context.required_tool_outputs
        assert promised.pointer == "/done"
        assert promised.query[0].value_json == '"company-files"'
        assert json.loads(effects.read_text()) == {}
        authored.append(promised)
        return propose(request)

    def work(context):
        decision = next_decision(context)
        if decision.invocation is not None and decision.invocation.tool == CHECK:
            if not wrong_queries:
                wrong_queries.append(decision.invocation.command_id)
                return decision.model_copy(
                    update={
                        "invocation": decision.invocation.model_copy(
                            update={
                                "arguments_json": decision.invocation.arguments_json.replace(
                                    '"company-files"',
                                    '"wrong-period"',
                                )
                            },
                        )
                    }
                )
            assert "exact lookup values" in context.frame.messages[-1]
            assert not any(result.tool == CHECK for result in context.frame.results)
        return decision

    monkeypatch.setattr(model, "deliberate", deliberate)
    monkeypatch.setattr(model, "propose", author)
    monkeypatch.setattr(model, "next", work)
    state = advance_until(service, p, initial.pursuit_id, "observe")
    assert state.status == "active", state.message
    assert len(authored) == len(wrong_queries) == len(json.loads(effects.read_text())) == 1
    readback = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="tool-output-verified-retest",
        content="Synthetic CRM original: conversion=26%; qualified population=100; independent retest.",
    )
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="original-retest",
        evidence_ids=(readback.evidence_id,),
    )
    assert advance_until(service, p, initial.pursuit_id, "close").phase == "close"
    assert service.advance_pursuit(p, initial.pursuit_id).status == "achieved"
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    same = read_assignment(service, p, initial.pursuit_id)
    assert (
        same.assignment.assignment_id == initial.pursuit_id and same.assignment.status == "achieved"
    )
    assert same.observation.evidence_ids == (readback.evidence_id,)
