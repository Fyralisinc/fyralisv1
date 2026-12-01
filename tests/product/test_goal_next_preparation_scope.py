"""Saved Goal-step preparation retains its frozen grant when host scope expands."""

from dataclasses import replace
from datetime import timedelta

from fyralis.execution import GoalPreparationContext, PreparationCommand
from fyralis.execution.preparation_contracts import BindingProposal
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from fyralis.tools import ToolRef, canonical_json
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world

RENDER = ToolRef(tool_id="document.render", version=1)


def test_saved_step_keeps_frozen_scope_after_same_policy_expansion_and_completes(
    goal_company, tmp_path, monkeypatch
):
    _, host, p, _, _, seed, _ = goal_company
    saved_work_model = host.work.runner.model
    original_authority = host.preparation.host_authority
    expanded = False

    def authority(principal, command):
        allowed = original_authority(principal, command)
        assert allowed is not None
        return replace(
            allowed,
            tools=allowed.tools if expanded else tuple(t for t in allowed.tools if t != RENDER),
            resource_ids=(allowed.resource_ids | {"later-workspace"})
            if expanded
            else allowed.resource_ids,
            deadline=allowed.deadline + timedelta(hours=1) if expanded else allowed.deadline,
        )

    host.preparation.host_authority = authority
    _, host, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    assert RENDER not in initial.grant.tools and "later-workspace" not in initial.grant.resources
    selected = next(
        binding
        for binding, record in zip(seed.bindings, seed.records, strict=True)
        if record.definition.name == "Reconcile supplier exceptions"
    )
    excluded = next(
        binding
        for binding, record in zip(seed.bindings, seed.records, strict=True)
        if record.definition.name == "Prepare onboarding handoff"
    )
    choices = []

    def recommend(request, _source, answer):
        choices.append(request)
        rejected_ref = GoalNextExecutionRef(
            capability=excluded.capability, binding_version=excluded.version
        )
        assert rejected_ref not in request.goal_next_context.execution_bindings
        if len(choices) == 1:
            binding = excluded
        else:
            assert request.phase == "semantic_repair" and request.repair_scope is not None
            assert "goal_next_execution_not_issued" in {
                issue.code for issue in request.repair_scope.issues
            }
            assert effects.read_text() == "{}"
            with host.connect() as connection:
                assert (
                    connection.execute("SELECT count(*) FROM tool_execution.work").fetchone()[0]
                    == 0
                )
            binding = selected
        return answer.model_copy(
            update={
                "recommendation": answer.recommendation.model_copy(
                    update={
                        "execution": GoalNextExecutionRef(
                            capability=binding.capability, binding_version=binding.version
                        ),
                        "statement": "Produce and verify the current supplier exceptions.",
                    }
                )
            }
        )

    monkeypatch.setattr(model, "recommendation", recommend, raising=False)
    monkeypatch.setattr(
        model,
        "bind",
        lambda request: BindingProposal(
            status="ready",
            values={"workspace": "company-files"},
            explanation="Use the exact native current workspace.",
        ),
        raising=False,
    )
    host.work.runner.model = saved_work_model
    expanded = True
    launched = advance_until(service, p, initial.pursuit_id, "execute")
    assert launched.status == "active" and launched.phase == "execute", (
        launched.message,
        len(choices),
        [tuple(issue.code for issue in request.protocol_issues) for request in choices],
        [request.goal_next_context.execution_bindings for request in choices],
    )
    command = PreparationCommand.model_validate_json(
        canonical_json(
            service.pursuits.receipt(
                p,
                launched.pursuit_id,
                launched.pursuit_id + ":handoff:" + str(launched.cycle),
                "handoff",
            )["command"]
        )
    )
    current_host = authority(p, command)
    assert RENDER in current_host.tools and "later-workspace" in current_host.resource_ids
    assert current_host.policy_id == initial.grant.policy_id
    assert current_host.policy_version == initial.grant.policy_version
    for current in (True, False):
        bounded = host.preparation.authority(p, command, current=current)
        assert set(bounded.tools) == set(initial.grant.tools)
        assert bounded.resource_ids == initial.grant.resources
        assert bounded.deadline == initial.allowance.deadline

    # Standalone advisory preparation still follows its independent host authority.
    assert isinstance(command.context, GoalPreparationContext)
    advisory = command.model_copy(
        update={"context": command.context.model_copy(update={"goal_step": None})}
    )
    standalone = host.preparation.authority(p, advisory)
    assert set(standalone.tools) == set(current_host.tools)
    assert standalone.resource_ids == current_host.resource_ids

    observed = advance_until(service, p, initial.pursuit_id, "observe", maximum=24)
    assert observed.status == "active" and observed.phase == "observe", observed.message
    frame = host.work.read(p, observed.work_id)
    assert frame.status == "completed"
    assert frame.request.capability_id == selected.capability.capability_id
    assert len(choices) == 2
    assert all(result.status == "completed" for result in frame.results)
    assert len(frame.results) == 4 and effects.read_text() == "{}"
    assert all(result.tool != RENDER for result in frame.results)
