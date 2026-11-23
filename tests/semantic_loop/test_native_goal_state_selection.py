"""Native Goal working views rank candidates without changing their authorized pool."""

import pytest

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.objects import ObjectKind
from fyralis.retrieval import BootstrapMode, CanonicalExposure
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
)
from fyralis.semantic_loop.goal_next import GoalNextContext
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.runtime import _ExecutionState, _object_local_state_contexts
from tests.support.providers_codex_cli import _request
from tests.support.semantic_loop_runtime_state_entry_routing import _target


def request_and_state(stage, noise=163):
    base = _request().context
    question = (
        "Which senior SRE staffing decisions and observability costs remain unknown?"
        if stage == "gap"
        else "What is the next useful commitment for this Goal?"
    )
    context = base.model_copy(
        update={
            "mode": BootstrapMode.ANSWER,
            "trigger": base.trigger.model_copy(
                update={
                    "mode": BootstrapMode.ANSWER,
                    "evidence_handles": (),
                    "question": question,
                }
            ),
            "visible_evidence": (),
            "resolved_objects": (),
            "source_context": (),
        }
    )
    request = SemanticRunRequest(
        tenant_id=context.tenant_id,
        semantic_run_id=context.snapshot.scope_id,
        principal=PrincipalContext(
            tenant_id=context.tenant_id,
            principal_id="native-goal-view",
            compartments=frozenset(),
            policy_version=1,
        ),
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        config=SemanticExecutionConfig(
            goal_gap=stage == "gap",
            prompt_version="state-first:goal-gap-v14"
            if stage == "gap"
            else "state-first:goal-next-v13",
        ),
        goal_next_context=(
            GoalNextContext(
                goal_version_id="goal-version-1",
                gap_assessment_id="gap-1",
                gap_text=(
                    "Senior SRE staffing ownership and observability evaluation costs are unknown."
                ),
            )
            if stage == "next"
            else None
        ),
    )
    targets = tuple(
        _target(
            object_id=ObjectId(f"native-goal-owner-{i}"),
            canonical_name=f"Project {i}",
            evidence_id=EvidenceId("evidence-1"),
            ordinal=i,
            instant=context.snapshot.frozen_at,
            write_scope="visible_support_only",
            synthesized=False,
        )
        for i in range(noise + 2)
    )
    statements = (
        "Senior SRE staffing ownership remains unknown after the initial screen.",
        (
            "Observability evaluation costs are 275 MB per evaluation; "
            "production approval is withdrawn."
        ),
    )
    targets = tuple(
        target.model_copy(
            update={
                "object_kind": ObjectKind.PROJECT,
                "current": target.current.model_copy(
                    update={
                        "active_entries": tuple(
                            entry.model_copy(
                                update={
                                    "dimension": "staffing and observability"
                                    if i < 2
                                    else "office location",
                                    "statement": statements[i]
                                    if i < 2
                                    else f"Office floor {i} uses blue chairs.",
                                }
                            )
                            for entry in target.current.active_entries
                        ),
                    }
                ),
            }
        )
        for i, target in enumerate(targets)
    )
    snapshot = ObjectLocalStateSnapshot(
        access_scope_digest=context.snapshot.access_scope_digest, targets=targets
    )
    return request, _ExecutionState(
        context=context,
        exposure=CanonicalExposure(
            snapshot=context.snapshot,
            objects=(),
            evidence=(),
            propositions=(),
            current_binding_ids=(),
        ),
        object_state_snapshot=snapshot,
    )


@pytest.mark.parametrize("stage", ["gap", "next"])
def test_goal_defaults_select_relevant_state_without_product_flag_or_nominations(stage):
    request, state = request_and_state(stage)
    snapshot = state.object_state_snapshot
    assert not request.config.product_question and not request.question_state_entry_version_ids
    result = _object_local_state_contexts(request, state)
    selected = [entry for owner in result for entry in owner.entries]
    assert 0 < len(selected) <= 32
    assert {entry.entry_version_id for entry in selected} == {
        "state-entry-version-00",
        "state-entry-version-01",
    }
    assert "275 MB" in selected[1].statement
    assert "withdrawn" in selected[1].statement
    assert state.object_state_snapshot is snapshot
    assert len(snapshot.targets) == 165
    assert len(snapshot.targets[0].current.active_entry_version_ids) == 1


@pytest.mark.parametrize("stage", ["gap", "next"])
def test_unrelated_goal_candidates_reuse_selection_and_new_relevant_state_can_join(stage):
    request, state = request_and_state(stage, noise=3)
    first = _object_local_state_contexts(request, state)
    cached = state.state_routing
    assert _object_local_state_contexts(request, state) == first
    assert state.state_routing.index is cached.index
    expanded_request, expanded = request_and_state(stage, noise=163)
    state.object_state_snapshot = expanded.object_state_snapshot
    assert _object_local_state_contexts(expanded_request, state) == first
    target = state.object_state_snapshot.targets[-1]
    entry = target.current.active_entries[0]
    relevant = target.model_copy(
        update={
            "current": target.current.model_copy(
                update={
                    "active_entries": (
                        entry.model_copy(
                            update={
                                "dimension": "senior SRE staffing",
                                "statement": (
                                    "Senior SRE staffing approval is explicitly withdrawn; "
                                    "ask the recorded owner."
                                ),
                            }
                        ),
                    ),
                }
            )
        }
    )
    state.object_state_snapshot = state.object_state_snapshot.model_copy(
        update={
            "targets": (*state.object_state_snapshot.targets[:-1], relevant),
        }
    )
    changed = _object_local_state_contexts(request, state)
    assert any(
        e.entry_version_id == entry.entry_version_id for owner in changed for e in owner.entries
    )
    assert len(state.object_state_snapshot.targets) == 165


@pytest.mark.parametrize("stage", ["gap", "next"])
def test_current_goal_turn_exposes_actual_selection_and_shared_budget(stage):
    from fyralis.semantic_loop.runtime import SemanticLoop

    request, state = request_and_state(stage)
    # No collaborator is invoked by the pure turn projection of this empty exposure.
    loop = SemanticLoop(None, None, None, None, None, None)
    turn = loop._turn_request(request, state)
    ids = tuple(
        entry.entry_version_id for owner in turn.object_local_states for entry in owner.entries
    )
    assert turn.question_state_entry_version_ids == ids
    assert set(ids) == {"state-entry-version-00", "state-entry-version-01"}
    assert turn.max_input_characters == 100_000
    assert turn.question_state_selection_truncated
    assert not request.question_state_entry_version_ids
    assert len(state.object_state_snapshot.targets) == 165


@pytest.mark.parametrize("stage", ["gap", "next"])
def test_retained_goal_turn_reconstruction_keeps_its_prior_contract(stage):
    from fyralis.semantic_loop.runtime import SemanticLoop

    request, state = request_and_state(stage, noise=3)
    request = request.model_copy(
        update={
            "config": request.config.model_copy(
                update={
                    "prompt_version": "state-first:goal-gap-v13"
                    if stage == "gap"
                    else "state-first:goal-next-v12",
                }
            )
        }
    )
    turn = SemanticLoop(None, None, None, None, None, None)._turn_request(request, state)
    assert len([entry for owner in turn.object_local_states for entry in owner.entries]) == 5
    assert turn.question_state_entry_version_ids == ()
    assert turn.max_input_characters is None
