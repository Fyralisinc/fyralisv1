"""Settled binder correction keeps native intervention identity and input authority."""

import json

from fyralis.execution.preparation_contracts import BindingProposal
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_loop import WorldModel, advance_until, install_world


class CorrectingBinder(WorldModel):
    def __init__(self):
        super().__init__()
        self.bindings = []

    def propose(self, request):
        return (
            super()
            .propose(request)
            .model_copy(update={"values": {"workspace": "missing-workspace"}})
        )

    def bind(self, request):
        self.bindings.append(request)
        if len(self.bindings) == 1:
            raise ValueError("Malformed binding: provide the installed workspace reference")
        return BindingProposal(
            status="ready",
            values={"workspace": "company-files"},
            replaced_keys=("workspace",),
            explanation="Use the authorized installed workspace.",
        )


def test_known_binder_rejection_corrects_same_adopted_work(goal_company, tmp_path):
    binder = CorrectingBinder()
    _, host, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    launched = advance_until(service, p, initial.pursuit_id, "execute")
    assert launched.status == "active" and launched.phase == "execute", launched.message
    assert len(binder.bindings) == 2 and launched.binding_revision == 1
    assert binder.bindings[0].command.command_id == binder.bindings[1].command.command_id
    assert "Malformed binding" in binder.bindings[1].feedback.message
    key = launched.pursuit_id + ":handoff:" + str(launched.cycle)
    assert service.pursuits.receipt(p, launched.pursuit_id, key, "binding_rejected")
    assert service.pursuits.receipt(p, launched.pursuit_id, key + ":binding:r1", "binding_result")
    assert effects.read_text() == "{}"
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert completed.status == "active" and completed.work_id == launched.work_id, completed.message
    assert host.work.read(p, completed.work_id).status == "completed"
    assert len(json.loads(effects.read_text())) == 1


def test_second_invalid_binding_stops_then_manual_values_complete(goal_company, tmp_path):
    import pytest

    from fyralis.execution import WorkConflict

    class AlwaysInvalid(CorrectingBinder):
        def bind(self, request):
            self.bindings.append(request)
            # A typed result can still fail the native input consumer contract.
            return BindingProposal(
                status="ready",
                values={"workspace": "company-files"},
                replaced_keys=(),
                explanation="Missing replacement accounting.",
            )

    binder = AlwaysInvalid()
    _, host, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.binding_revision == 1
    assert stopped.failure.kind == "binding" and stopped.failure.recovery == "correct"
    assert "Account explicitly" in stopped.message
    assert len(binder.bindings) == 2 and not stopped.allowance.unsettled
    assert effects.read_text() == "{}"
    with pytest.raises(WorkConflict, match="Use correct"):
        service.control_pursuit(
            p,
            stopped.pursuit_id,
            command_id="no-blind-resume",
            expected_version=stopped.version,
            kind="resume",
        )
    assert service.advance_pursuit(p, stopped.pursuit_id) == stopped
    corrected = service.correct_pursuit_preparation(
        p,
        stopped.pursuit_id,
        command_id="manual-settled-binding",
        expected_version=stopped.version,
        values={"workspace": "company-files"},
    )
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert corrected.status == "active" and completed.status == "active", completed.message
    assert completed.work_id == stopped.work_id and len(binder.bindings) == 2
    assert host.work.read(p, completed.work_id).status == "completed"
    assert len(json.loads(effects.read_text())) == 1


def test_binding_question_requires_human_input_without_automatic_guess(goal_company, tmp_path):
    class AskingBinder(CorrectingBinder):
        def bind(self, request):
            self.bindings.append(request)
            if len(self.bindings) == 1:
                return BindingProposal(
                    status="needs_input",
                    explanation="Workspace choice is unavailable.",
                    question="Which authorized workspace should this use?",
                )
            return BindingProposal(
                status="ready",
                values={"workspace": "company-files"},
                replaced_keys=("workspace",),
                explanation="Use the human's authorized choice.",
            )

    binder = AskingBinder()
    _, _, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.binding_revision == 0
    assert stopped.failure.kind == "binding" and len(binder.bindings) == 1
    assert stopped.message == "Which authorized workspace should this use?"
    assert not stopped.allowance.unsettled and effects.read_text() == "{}"
    issued = stopped.model_dump(mode="json")
    assert "binding_revision" not in issued
    from fyralis.execution.goal_pursuit import GoalPursuit

    assert GoalPursuit.model_validate_json(json.dumps(issued)) == stopped
    corrected = service.correct_pursuit(
        p,
        stopped.pursuit_id,
        command_id="human-workspace-answer",
        expected_version=stopped.version,
        clarification="Use company-files.",
    )
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert corrected.binding_revision == 1 and completed.status == "active", completed.message
    assert completed.work_id == stopped.work_id and len(binder.bindings) == 2
    assert "Use company-files." in binder.bindings[1].feedback.message
    assert len(json.loads(effects.read_text())) == 1


def test_missing_binding_result_is_not_reclassified_as_known_rejection(goal_company, tmp_path):
    binder = CorrectingBinder()
    _, _, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    key = selected.pursuit_id + ":handoff:" + str(selected.cycle)
    # Persisted old/incomplete contacts have no settled rejection witness, even if a
    # usage receipt is absent. Native continuation must not guess that they are safe.
    with service.pursuits.claim(p, selected.pursuit_id) as token:
        service.pursuits.change(
            p,
            selected.pursuit_id,
            token,
            key,
            "binding_intent",
            {},
            payload={"interrupted_before_saved_result": True},
        )
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.binding_revision == 0
    assert stopped.failure.kind == "execution" and stopped.failure.recovery is None
    assert "unsettled contact" in stopped.message and binder.bindings == []
    assert service.pursuits.receipt(p, stopped.pursuit_id, key, "binding_rejected") is None
    assert effects.read_text() == "{}"


def test_unknown_binding_usage_blocks_retry_and_manual_replacement(goal_company, tmp_path):
    import pytest

    from fyralis.execution import WorkConflict
    from fyralis.providers.pursuit_dispatch import physical_model_request

    class UnknownBinder(CorrectingBinder):
        def propose(self, request):
            # Synthetic qualified-transport double: each stage marks physical contact.
            with physical_model_request():
                return super().propose(request)

        def bind(self, request):
            self.bindings.append(request)
            with physical_model_request():
                raise ValueError("Synthetic contact ended without a usage receipt")

    binder = UnknownBinder()
    _, _, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    service.provider_free = False
    service.require_live_gate = lambda: None
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.binding_revision == 0
    assert stopped.failure.kind == "capacity" and len(binder.bindings) == 1
    assert stopped.allowance.unsettled and effects.read_text() == "{}"
    assert service.advance_pursuit(p, stopped.pursuit_id) == stopped
    key = stopped.pursuit_id + ":handoff:" + str(stopped.cycle)
    assert service.pursuits.receipt(p, stopped.pursuit_id, key, "binding_rejected") is None
    with pytest.raises(WorkConflict, match="unsettled"):
        service.correct_pursuit_preparation(
            p,
            stopped.pursuit_id,
            command_id="cannot-replace-unknown",
            expected_version=stopped.version,
            values={"workspace": "company-files"},
        )
    assert selected.next_run_id == stopped.next_run_id


def test_saved_invalid_binding_result_corrects_after_response_loss(
    goal_company, tmp_path, monkeypatch
):
    import pytest

    from fyralis.execution.goal_pursuit_store import GoalPursuitStore

    class SavedInvalid(CorrectingBinder):
        def bind(self, request):
            self.bindings.append(request)
            return BindingProposal(
                status="ready",
                values={"workspace": "company-files"},
                replaced_keys=() if len(self.bindings) == 1 else ("workspace",),
                explanation="Correct replacement accounting on the second request.",
            )

    class ResponseLost(BaseException):
        pass

    binder = SavedInvalid()
    _, host, p, _, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    selected = advance_until(service, p, initial.pursuit_id, "handoff")
    change = service.pursuits.change

    def lose_saved_response(*args, **kwargs):
        updated = change(*args, **kwargs)
        if args[4] == "binding_result":
            raise ResponseLost()
        return updated

    with monkeypatch.context() as scoped:
        scoped.setattr(service.pursuits, "change", lose_saved_response)
        with pytest.raises(ResponseLost):
            service.advance_pursuit(p, selected.pursuit_id)
    service.pursuits = GoalPursuitStore(host.connect, host.clock)
    persisted = service.read_pursuit(p, initial.pursuit_id)
    assert persisted.status == "active" and persisted.work_id is not None
    assert not persisted.allowance.unsettled and len(binder.bindings) == 1
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert completed.status == "active" and completed.work_id == persisted.work_id, (
        completed.message
    )
    assert completed.binding_revision == 1 and len(binder.bindings) == 2
    assert host.work.read(p, completed.work_id).status == "completed"
    assert len(json.loads(effects.read_text())) == 1
