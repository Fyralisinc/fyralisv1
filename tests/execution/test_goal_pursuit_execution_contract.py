"""Native pursuit recovery histories; synthetic adapters only, never company/model egress."""

from datetime import timedelta

import pytest

from fyralis.execution.goal_pursuit import GoalPursuit, GoalPursuitFailure, GoalStepBasis
from fyralis.execution.goal_pursuit_store import GoalPursuitStore, PursuitStopped
from fyralis.execution.store import WorkConflict
from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import canonical_json
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import advance_until, install_world


def change(service, p, identifier, command, changes):
    with service.pursuits.claim(p, identifier) as token:
        return service.pursuits.change(p, identifier, token, command, "fixture", changes)


def test_next_repairs_are_independent_across_completed_assessments(goal_company, tmp_path):
    _, host, p, goal, service, initial, model, effects = install_world(goal_company, tmp_path)
    original = model.propose
    requests = []

    def propose(request):
        requests.append(request)
        if len(requests) in {1, 4}:
            return WorkflowAuthoringProposal(kind="unsupported", explanation="Choose another Next.")
        proposal = original(request)
        if len(requests) == 2:
            raw = proposal.draft.model_dump(mode="json")
            raw["digest"] = ""
            raw["context"]["sources"].append({"reference": "unissued", "kind": "instruction"})
            return proposal.model_copy(
                update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
            )
        return proposal

    model.propose = propose
    first = advance_until(service, p, initial.pursuit_id, "observe")
    assert first.status == "active", first.message
    assert host.work.read(p, first.work_id).status == "completed" and len(requests) == 3
    later = advance_until(service, p, initial.pursuit_id, "select")
    assert later.assessment_id != first.assessment_id and later.attempt == first.attempt == 1
    selected = service.advance_pursuit(p, initial.pursuit_id)
    repaired = service.advance_pursuit(p, initial.pursuit_id)
    assert repaired.status == "active" and repaired.phase == "select", repaired.message
    assert first.next_revision == 1 and first.proposal_revision == 1
    assert later.next_revision == 0 and repaired.next_revision == 1
    assert repaired.attempt == 2 and repaired.allowance.model_calls > selected.allowance.model_calls
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert completed.status == "active", completed.message
    assert completed.work_id != first.work_id
    assert host.work.read(p, completed.work_id).status == "completed"
    assert len(requests) == 5 and effects.read_text() != "{}"
    assert service.runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"


def test_ordinary_resume_does_not_consume_next_repair_and_same_assessment_is_bounded(
    goal_company, tmp_path, monkeypatch
):
    _, _, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    refresh = service.runtime.goal_gaps.refresh

    def failed_refresh(*args, **kwargs):
        raise RuntimeError("Known native assessment failure before dispatch")

    monkeypatch.setattr(service.runtime.goal_gaps, "refresh", failed_refresh)
    stopped = service.advance_pursuit(p, initial.pursuit_id)
    resumed = service.control_pursuit(
        p,
        initial.pursuit_id,
        command_id="owner-resume",
        expected_version=stopped.version,
        kind="resume",
    )
    assert resumed.attempt == 1
    monkeypatch.setattr(service.runtime.goal_gaps, "refresh", refresh)
    model.propose = lambda request: WorkflowAuthoringProposal(
        kind="unsupported", explanation="Use an executable alternative."
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    corrected = service.advance_pursuit(p, initial.pursuit_id)
    assert corrected.status == "active" and corrected.phase == "select", corrected.message
    assert corrected.next_revision == 1 and corrected.attempt == 2
    assert corrected.assessment_id == selected.assessment_id
    again = advance_until(service, p, initial.pursuit_id, "handoff")
    rejected = service.advance_pursuit(p, initial.pursuit_id)
    assert rejected.status == "needs_attention" and rejected.failure.recovery == "correct"
    assert rejected.next_revision == 1 and rejected.assessment_id == again.assessment_id
    before = rejected.allowance, len(model.requests), effects.read_bytes()
    assert service.advance_pursuit(p, initial.pursuit_id) == rejected
    assert (
        service.read_pursuit(p, initial.pursuit_id).allowance,
        len(model.requests),
        effects.read_bytes(),
    ) == before


def test_pause_restores_every_declared_wait_and_attention_without_spending(goal_company):
    _, host, p, goal, service, *_ = goal_company
    initial = service.start_pursuit(
        p, "overlay", "Complete this goal.", goal.goal_id, goal.version_id
    )
    basis = GoalStepBasis(
        pursuit_id=initial.pursuit_id,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        assessment_id="gap",
        next_run_id="next",
        proposal_digest="digest",
    )
    cases = (
        ("work", "execute", "work", None),
        ("owner_choice", "handoff", None, "decision"),
        ("goal", "handoff", None, "child"),
        ("reused_goal", "handoff", None, "child"),
        ("observation", "observe", "work", None),
        ("no_supported_next", "reassess", None, None),
        ("attention", "handoff", None, None),
    )
    for index, (reason, phase, work_id, destination) in enumerate(cases):
        attention = reason == "attention"
        waiting = change(
            service,
            p,
            initial.pursuit_id,
            f"wait:{index}",
            {
                "status": "needs_attention" if attention else "waiting",
                "phase": phase,
                "assessment_id": "gap",
                "next_run_id": "next",
                "work_id": work_id,
                "step": basis if work_id else None,
                "destination_id": destination,
                "wait_reason": "PursuitCorrection" if attention else reason,
                "message": "Preserve the pending native event.",
                "wake_digest": "same-input",
                "failure": GoalPursuitFailure(kind="next", recovery="correct")
                if attention
                else None,
            },
        )
        paused = service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id=f"pause:{index}",
            expected_version=waiting.version,
            kind="pause",
        )
        assert paused.wait_reason == waiting.wait_reason and paused.message == waiting.message
        assert paused.paused_from_status == waiting.status
        repeated = service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id=f"pause-again:{index}",
            expected_version=paused.version,
            kind="pause",
        )
        reopened = GoalPursuitStore(host.connect, host.clock).read(p, initial.pursuit_id)
        assert reopened == repeated and reopened.paused_from_status == waiting.status
        restored = service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id=f"resume:{index}",
            expected_version=reopened.version,
            kind="resume",
        )
        assert restored.status == waiting.status and restored.paused_from_status is None
        assert restored.wait_reason == waiting.wait_reason and restored.message == waiting.message
        assert restored.failure == waiting.failure and restored.wake_digest == waiting.wake_digest
        assert restored.allowance == waiting.allowance and restored.attempt == waiting.attempt
        assert restored.destination_id == destination and restored.work_id == work_id


def test_legacy_counters_keep_former_assessment_and_manual_replan_policy(goal_company, tmp_path):
    _, host, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    change(
        service,
        p,
        initial.pursuit_id,
        "historical-counter",
        {
            "next_revision": None,
            "attempt": 1,
        },
    )
    model.propose = lambda request: WorkflowAuthoringProposal(
        kind="unsupported", explanation="Legacy stopped Next retains its feedback."
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    stopped = service.advance_pursuit(p, initial.pursuit_id)
    assert stopped.status == "needs_attention" and stopped.attempt == 1
    assert selected.next_revision is None and stopped.next_revision is None
    assert "next_revision" not in stopped.model_dump(mode="json")
    service.pursuits = GoalPursuitStore(host.connect, host.clock)
    assert service.read_pursuit(p, initial.pursuit_id) == stopped
    replanned = service.replan_pursuit(
        p,
        initial.pursuit_id,
        command_id="legacy-explicit-replan",
        expected_version=stopped.version,
    )
    assert replanned.next_revision is None and replanned.attempt == 0
    assert replanned.allowance == stopped.allowance
    fresh = advance_until(service, p, initial.pursuit_id, "handoff")
    corrected = service.advance_pursuit(p, initial.pursuit_id)
    assert corrected.status == "active" and corrected.phase == "select", corrected.message
    assert corrected.attempt == 1 and corrected.next_revision is None
    assert corrected.allowance.model_calls > fresh.allowance.model_calls
    assert effects.read_text() == "{}"


def test_legacy_pause_and_wait_validation_fail_closed_without_changing_history(goal_company):
    _, _, p, goal, service, *_ = goal_company
    initial = service.start_pursuit(
        p, "legacy", "Complete this goal.", goal.goal_id, goal.version_id
    )
    raw = initial.model_dump(mode="json")
    raw.pop("next_revision", None)
    raw.pop("paused_from_status", None)
    raw.update(status="paused", attempt=1)
    legacy = GoalPursuit.model_validate_json(canonical_json(raw))
    assert legacy.model_dump(mode="json") == raw
    # Historical invalid waits remain readable; only a new emission is rejected.
    historical = GoalPursuit.model_validate_json(
        canonical_json(raw | {"status": "waiting", "wait_reason": "foreign"})
    )
    assert historical.wait_reason == "foreign"
    for reason in (
        "foreign",
        "work",
        "owner_choice",
        "goal",
        "reused_goal",
        "observation",
        "no_supported_next",
    ):
        with pytest.raises(ValueError, match="wait"):
            change(
                service,
                p,
                initial.pursuit_id,
                "invalid:" + reason,
                {
                    "status": "waiting",
                    "wait_reason": reason,
                    "phase": "assess",
                },
            )
    assert service.read_pursuit(p, initial.pursuit_id) == initial
    paused = change(
        service,
        p,
        initial.pursuit_id,
        "legacy-pause",
        {
            "status": "paused",
            "attempt": 1,
            "next_revision": None,
            "paused_from_status": None,
        },
    )
    with pytest.raises(WorkConflict, match=r"[Ll]egacy pause"):
        service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id="ambiguous-resume",
            expected_version=paused.version,
            kind="resume",
        )
    assert service.read_pursuit(p, initial.pursuit_id) == paused


@pytest.mark.parametrize("bound", ["model", "tool", "deadline", "unknown"])
def test_pause_resume_never_replenishes_capacity(goal_company, bound):
    _, host, p, goal, service, *_ = goal_company
    initial = service.start_pursuit(
        p, "bounds", "Complete this goal.", goal.goal_id, goal.version_id
    )
    assert service.pursuits.require_resume_capacity(initial) is None
    assert service.read_pursuit(p, initial.pursuit_id) == initial
    allowance = initial.allowance.model_copy(
        update={
            **({"model_calls": initial.allowance.model_limit} if bound == "model" else {}),
            **({"tool_calls": initial.allowance.tool_limit} if bound == "tool" else {}),
            **(
                {"deadline": host.clock.now() - timedelta(seconds=1)} if bound == "deadline" else {}
            ),
            **({"model_calls": 1, "unsettled": ("unknown",)} if bound == "unknown" else {}),
        }
    )
    current = change(service, p, initial.pursuit_id, "spent", {"allowance": allowance})
    paused = service.control_pursuit(
        p,
        initial.pursuit_id,
        command_id="pause-bound",
        expected_version=current.version,
        kind="pause",
    )
    with pytest.raises(PursuitStopped):
        service.pursuits.require_resume_capacity(paused)
    assert service.read_pursuit(p, initial.pursuit_id) == paused
    with pytest.raises(PursuitStopped):
        service.control_pursuit(
            p,
            initial.pursuit_id,
            command_id="resume-bound",
            expected_version=paused.version,
            kind="resume",
        )
    assert service.read_pursuit(p, initial.pursuit_id) == paused
