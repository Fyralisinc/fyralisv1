"""Preserved closed history must not consume active-work context slots."""

from fyralis.app.learning_goals import GoalLearningReader
from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    GoalOperation,
    NoChangeCall,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    SemanticTurnResponse,
)
from tests.goals.test_goal_lookup_runtime import seeded


def add_closed_prefix(app, principal, goal):
    """Use native admission to retain 33 earlier-sorting, invalidated Goal identities."""
    ids = tuple(f"0-retired-{i:02}" for i in range(33))
    for operation in ("add", "close"):
        run = RunId("closed-prefix-" + operation)
        context = app.retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run,
                trigger_evidence_id=goal.supporting_evidence_ids[0],
            ),
        )
        request = SemanticRunRequest(
            tenant_id=principal.tenant_id,
            semantic_run_id=run,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.GOAL, RunCapability.OBJECT_STATE}),
            context=context,
        )
        app.journal.begin_or_load(request)
        with app.connect() as c:
            watermark = c.execute(
                "SELECT coalesce(max(publication_sequence),0) FROM semantic_runs.goal_versions"
            ).fetchone()[0]
        app.goals.apply(
            principal.tenant_id,
            run,
            principal,
            tuple(
                GoalOperation(
                    goal_id=gid,
                    operation=operation,
                    ordinal=i + 1,
                    expected_version=0 if operation == "add" else 1,
                    owner_object_id=goal.owner_object_id,
                    desired_state="Retired extraction fixture.",
                    standing=goal.standing,
                    status="active" if operation == "add" else "closed",
                    close_reason=None if operation == "add" else "invalidated",
                    grounded_object_ids=goal.grounded_object_ids,
                    operation_evidence_ids=goal.supporting_evidence_ids,
                    supporting_evidence_ids=goal.supporting_evidence_ids,
                    reason="Fixture preserves historical extraction correction.",
                    access_scope_digest=context.snapshot.access_scope_digest,
                )
                for i, gid in enumerate(ids)
            ),
            expected_publication_sequence=watermark,
        )
    return ids


def test_active_intake_and_learning_contexts_preserve_exact_closed_history(connection_factory):
    class Observe:
        def __init__(self):
            self.requests = []

        def deliberate(self, request):
            self.requests.append(request)
            assert len(request.goals) == 32
            assert all(g.status == "active" for g in request.goals)
            return SemanticTurnResponse(calls=(NoChangeCall(reason="Context read proof."),))

    model = Observe()
    app, request = seeded(connection_factory, model)
    prototype = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        goal_ids=("lookup-goal-00",),
    ).goals[0]
    retired = add_closed_prefix(app, request.principal, prototype)
    preview = app.semantic_loop.preview_identity_turn(request)
    assert len(preview.goals) == 32 and all(g.status == "active" for g in preview.goals)
    orientation = GoalLearningReader(
        app.connect,
        retrieval=app.retrieval,
        goals=app.goals,
        answering=app.answering,
    ).load(request.principal, (prototype.owner_object_id,))
    assert orientation is not None and len(orientation.goals) == 16
    assert not {g.goal_id for g in orientation.goals} & set(retired)
    outcome = app.semantic_loop.run(request)
    assert app.semantic_loop.run(request).replayed
    assert outcome.goal_receipt is None and len(model.requests) == 1
    exact = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        goal_ids=(retired[0],),
    )
    assert exact.goals[0].status == "closed"
    history = app.goals.history(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        goal_id=retired[0],
        publication_sequence=exact.publication_sequence,
    )
    assert [g.status for g in history] == ["closed", "active"]
