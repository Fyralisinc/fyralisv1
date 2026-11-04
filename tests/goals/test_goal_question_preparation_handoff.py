"""Single-use internal preparation is closed before native journal/model entry."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.foundation import PrincipalContext, RunId
from fyralis.semantic_loop.capability_store import PostgresCapabilityStore


def question(run="next-read-handoff", principal_id="reader"):
    principal = PrincipalContext(
        tenant_id="tenant-handoff",
        principal_id=principal_id,
        compartments=frozenset(),
        policy_version=1,
    )
    return QuestionRequest(
        tenant_id=principal.tenant_id,
        principal=principal,
        question_run_id=RunId(run),
        question="What is the next useful commitment?",
    )


class PreparationHost:
    def __init__(self):
        self.capabilities = PostgresCapabilityStore(lambda: None, lambda *args: None)
        self.prepared, self.closed, self.entered = [], [], []
        self.session = None

    def answer_steps(self, request):
        self.prepared.append(request)
        try:
            yield request
        finally:
            self.closed.append(request)

    @contextmanager
    def conversation(self, request):
        assert self.capabilities._authorized.get() is None
        assert self.capabilities._records.get() is None
        assert self.capabilities._stamps.get() is None
        assert self.capabilities._reviews.get() is None
        assert self.session._prepared_question is None
        assert self.session._prepared_request is None
        self.entered.append(request)
        yield SimpleNamespace(turn=object(), outcome=None)


@pytest.mark.parametrize("factory", [False, True])
def test_ordinary_and_prepared_drivers_open_model_once_with_no_grant(factory):
    host, selected = PreparationHost(), question()

    def ordinary():
        yield selected

    def preparing(prepare):
        with host.capabilities.authorization_boundary() as checked:
            checked.add("already-authorized-current-input")
            prepare(selected)
            assert len(host.prepared) == 1
        yield selected

    session = GoalReasoningSession(
        host,
        host,
        preparing if factory else ordinary(),
        deferred=True,
        principal=selected.principal,
    )
    host.session = session
    session.start()
    assert host.prepared == host.entered == [selected]
    session.close()
    assert host.closed == [selected]
    assert session._prepared_question is session._prepared_request is None


@pytest.mark.parametrize("mistake", ["different_phase", "duplicate", "never_yielded", "failure"])
def test_preparation_failure_closes_slot_without_opening_a_model(mistake):
    host, selected = PreparationHost(), question()
    primary = RuntimeError("Controlled preparation handoff failure")

    def preparing(prepare):
        prepare(selected)
        if mistake == "duplicate":
            prepare(selected)
        if mistake == "failure":
            raise primary
        if mistake != "never_yielded":
            yield selected.model_copy(update={"question_run_id": RunId("different-phase")})

    session = GoalReasoningSession(
        host, host, preparing, deferred=True, principal=selected.principal
    )
    host.session = session
    with pytest.raises(RuntimeError) as failure:
        session.start()
    if mistake == "failure":
        assert failure.value is primary
    assert not host.entered
    assert host.closed == [selected]
    assert session._prepared_question is session._prepared_request is None
    assert host.capabilities._authorized.get() is None
    assert host.capabilities._records.get() is None
    assert host.capabilities._stamps.get() is None
    assert host.capabilities._reviews.get() is None
    session.close()


def test_factory_rejects_another_principal_before_preparing():
    host, selected = PreparationHost(), question()

    def preparing(prepare):
        prepare(question(principal_id="another-reader"))
        yield selected

    session = GoalReasoningSession(
        host, host, preparing, deferred=True, principal=selected.principal
    )
    host.session = session
    with pytest.raises(PermissionError, match="cannot cross principal"):
        session.start()
    assert not host.prepared and not host.entered
    assert session._prepared_question is session._prepared_request is None
    session.close()
