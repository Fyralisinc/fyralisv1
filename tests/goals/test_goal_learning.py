"""Goal orientation changes Learning context without changing evidence or write authority."""

import json

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationGrant,
    GoalDeclarationService,
    ReviseGoalRequest,
)
from fyralis.app.learning_goals import GoalLearningReader
from fyralis.foundation import FrozenClock, ObjectId, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers.learning_material import material_context
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import render_learning_hypothesis_prompt
from tests.goals.test_goal_outcome_service import outcomes  # noqa: F401
from tests.retrieval.conftest import register_object
from tests.semantic_loop.conftest import evidence_ledger, object_registry  # noqa: F401
from tests.support.app_identity_ingestion import NoModel
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize(
    "failure_type,expected_type",
    [(QuestionNotAnswered, PermissionError), (RuntimeError, RuntimeError)],
)
def test_learning_feedback_authorization_translates_only_known_denial(
    tenant, failure_type, expected_type
):
    from fyralis.semantic_loop import LearningGoalContext
    from tests.retrieval.conftest import principal

    viewer = principal(tenant)
    failure = failure_type("Original feedback input is unavailable")

    class Answering:
        def reauthorize_feedback(self, request):
            assert request.principal == viewer
            raise failure

    def forbidden_database():
        raise AssertionError("This empty-context boundary needs no database")

    reader = GoalLearningReader(forbidden_database, None, None, Answering())
    with pytest.raises(expected_type) as caught:
        reader._authorize_feedback(viewer, LearningGoalContext(principal=viewer), ())
    if expected_type is PermissionError:
        assert caught.value.__cause__ is failure
    else:
        assert caught.value is failure


def test_goal_oriented_learning_claim_uses_its_existing_pool_connection(
    connection_factory,
    postgres_database_url,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from psycopg_pool import ConnectionPool

    model = ScientificModel(write=True)
    _, frontier, _ = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    with connection_factory() as conn:
        owner = ObjectId(
            conn.execute(
                "SELECT object_id FROM objects.objects WHERE canonical_name='Atlas'"
            ).fetchone()[0]
        )
    actor = register_object(
        object_registry, tenant, "Mara", "learning-goal-actor", kind=ObjectKind.PERSON
    )
    declaration = GoalDeclarationService(
        connection_factory,
        clock=FrozenClock(instant),
        authorizer=lambda *_: GoalDeclarationGrant(actor_object_id=actor.object_id),
    ).create(
        frontier.principal,
        CreateGoalRequest(
            command_id="pooled-learning-goal",
            owner_object_id=owner,
            desired_state="Reduce release delays.",
        ),
    )
    with ConnectionPool(postgres_database_url, min_size=1, max_size=1, timeout=0.5) as pool:
        app = compose_runtime(
            pool.connection, NoModel(), scientific_learning_model=model, clock=FrozenClock(instant)
        )
        outcome = learning_compat.run_frontier_once(app.scientific_learning_loop, frontier)
        assert outcome.seed_ids
        context = model.discovery_requests[-1].goal_context
        assert context.goals[0].goal_version_id == declaration.goal.version_id
        assert learning_compat.run_frontier_once(app.scientific_learning_loop, frontier).replayed
        assert len(model.discovery_requests) == 1
        assert pool.get_stats().get("requests_errors", 0) == 0
        assert pool.get_stats()["pool_available"] == 1


@pytest.mark.parametrize("native", [False, True])
def test_composed_learning_freezes_goal_and_publishes_with_unchanged_authority(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    native,
):
    model = ScientificModel(write=True)
    _, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    app = compose_runtime(
        connection_factory, NoModel(), scientific_learning_model=model, clock=FrozenClock(instant)
    )
    loop = app.scientific_learning_loop
    # Obtaining current Goal cutoffs must not acquire/discard a company search packet.
    from unittest.mock import patch

    with patch.object(app.retrieval, "bootstrap", side_effect=AssertionError("unused search")):
        assert loop._goal_reader._snapshot(frontier.principal).scope_id == RunId(
            "learning-goal-orientation"
        )
    with connection_factory() as conn:
        owner = ObjectId(
            conn.execute(
                "SELECT object_id FROM objects.objects WHERE canonical_name='Atlas'"
            ).fetchone()[0]
        )
    actor = register_object(
        app.objects, tenant, "Mara", "learning-goal-actor", kind=ObjectKind.PERSON
    )
    declarer = GoalDeclarationService(
        connection_factory,
        clock=FrozenClock(instant),
        authorizer=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    declaration = declarer.create(
        frontier.principal,
        CreateGoalRequest(
            command_id="learning-goal",
            owner_object_id=owner,
            desired_state="Reduce release delays while preserving rollback readiness.",
        ),
    )
    snapshot = app.retrieval.bootstrap(
        tenant,
        frontier.principal,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER, scope_id=RunId("goal-learning"), question="Learning"
        ),
    ).snapshot
    seed = seed.model_copy(update={"snapshot": snapshot})
    result = (
        loop.run_pass_with_tools(frontier, seed)
        if native
        else learning_compat.run_frontier_once(loop, frontier)
    )
    context = model.discovery_requests[-1].goal_context
    assert context and context.goals[0].goal_version_id == declaration.goal.version_id
    assert context.goals[0].next_proposal is None
    target = seed.model_copy(
        update={"seed_id": result.outcomes[0].seed_id if native else result.seed_ids[0]}
    )
    learned = result.outcomes[0] if native else learning_compat.run_next_seed(loop, target)
    assert learned.disposition == "learned_belief"
    packet = model.hypothesis_requests[-1]
    assert packet.goal_context == context
    assert "authorization_inputs" not in render_learning_hypothesis_prompt(packet)
    assert material_context(packet).goal_context == context.orientation()
    calls = len(model.hypothesis_requests)
    assert (
        loop.run_pass_with_tools(frontier, seed).replayed
        if native
        else learning_compat.run_frontier_once(loop, frontier).replayed
    )
    assert learning_compat.run_next_seed(loop, target).replayed
    assert len(model.hypothesis_requests) == calls
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0] == 1
        persisted = conn.execute(
            "SELECT model_request FROM semantic_runs.learning_batches WHERE learning_run_id=%s",
            (str(frontier.learning_run_id),),
        ).fetchone()[0]
        assert persisted["goal_context"]["principal"] == frontier.principal.model_dump(mode="json")
        # Derived Goal context cannot become establishing Evidence for learned claims.
        basis = conn.execute(
            "SELECT basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone()[0]
        assert str(declaration.evidence_id) not in basis

    revised = declarer.revise(
        frontier.principal,
        ReviseGoalRequest(
            command_id="learning-goal-revision",
            goal_id=declaration.goal.goal_id,
            expected_version_id=declaration.goal.version_id,
            desired_state="Preserve rollback readiness; delays are now acceptable.",
        ),
    )
    assert revised.goal.version == 2
    fresh = compose_runtime(
        connection_factory, NoModel(), scientific_learning_model=model, clock=FrozenClock(instant)
    ).scientific_learning_loop
    with pytest.raises(PermissionError, match="changed or is no longer accessible"):
        fresh._goal_reader.authorize(frontier.principal, context)
    # Exact rows across every application table prove completed reads perform no writes.
    from psycopg import sql

    def roots():
        with connection_factory() as conn:
            tables = conn.execute(
                "SELECT schemaname,tablename FROM pg_tables "
                "WHERE schemaname NOT IN ('pg_catalog','information_schema') "
                "ORDER BY schemaname,tablename"
            ).fetchall()
            return {
                (schema, table): sorted(
                    conn.execute(
                        sql.SQL("SELECT to_jsonb(t)::text FROM {}.{} t").format(
                            sql.Identifier(schema), sql.Identifier(table)
                        )
                    ).fetchall()
                )
                for schema, table in tables
            }

    before = roots()
    replay = (
        fresh.run_pass_with_tools(frontier, seed)
        if native
        else learning_compat.run_frontier_once(fresh, frontier)
    )
    assert replay.replayed
    assert learning_compat.run_next_seed(fresh, target).replayed
    assert learning_compat.run_next_seed_with_tools(fresh, target).replayed
    assert roots() == before
    assert len(model.hypothesis_requests) == calls
    assert len(model.discovery_requests) == 1
    # Historical mode still refuses actual source revocation, with the same principal.
    with connection_factory() as conn:
        conn.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked']::text[] "
            "WHERE evidence_id=%s",
            (str(declaration.evidence_id),),
        )
    with pytest.raises(PermissionError, match="no longer accessible"):
        learning_compat.run_next_seed(fresh, target)
    with pytest.raises(PermissionError, match="no longer accessible"):
        if native:
            fresh.run_pass_with_tools(frontier, seed)
        else:
            learning_compat.run_frontier_once(fresh, frontier)


def reader_for(app, connection_factory, grant=lambda p, g: True):
    return GoalLearningReader(
        connection_factory,
        app.retrieval,
        app.goals,
        app.answering,
        gap_authorizer=grant,
        next_authorizer=grant,
        outcome_authorizer=grant,
    )


def test_existing_gap_next_and_outcome_feed_orientation_with_acceptance_distinction(
    outcomes,  # noqa: F811
    connection_factory,
    instant,
):
    from fyralis.answering.goal_outcome_types import GoalOutcomeEvaluateRequest
    from fyralis_evaluation.goals.outcome_cases import OUTCOMES, source

    app, _model, principal, goal, proposal, accept = outcomes
    reader = reader_for(app, connection_factory)
    before = reader.load(principal, (goal.owner_object_id,))
    assert before.goals[0].gap and before.goals[0].next_proposal["accepted"] is False
    assert before.goals[0].outcomes == ()
    accepted = app.goal_next.accept(principal, goal.goal_id, proposal.run_id, accept)
    after = reader.load(principal, (goal.owner_object_id,))
    assert after.goals[0].next_proposal["accepted"] is True
    assert after.goals[0].outcomes == ()  # Acceptance never fabricates execution.
    source(app, principal, OUTCOMES["main"], "learning-outcome")
    run = app.goal_outcomes.evaluate(
        principal,
        goal.goal_id,
        accepted.acceptance.expectation_id,
        GoalOutcomeEvaluateRequest(command_id="learning-evaluate", expected_assessment_id=None),
    )
    assert run.status == "completed"
    final = reader.load(principal, (goal.owner_object_id,))
    assert final.goals[0].outcomes
    assert "Conversion" in json.dumps(final.goals[0].outcomes)
    assert final.authorization_inputs and final.complete is False
    other = principal.model_copy(update={"principal_id": PrincipalId("different-person")})
    with pytest.raises(PermissionError, match="another principal"):
        reader.authorize(other, final)
    with pytest.raises(PermissionError, match="another principal"):
        reader.authorize_completed(other, final)
    with pytest.raises(PermissionError, match="permission changed"):
        reader_for(app, connection_factory, grant=lambda p, g: False).authorize(principal, final)
    with pytest.raises(PermissionError, match="permission changed"):
        reader_for(app, connection_factory, grant=lambda p, g: False).authorize_completed(
            principal, final
        )
    reader.authorize_completed(principal, final)
    denied = reader_for(app, connection_factory, grant=lambda p, g: False).load(
        principal, (goal.owner_object_id,)
    )
    assert denied.goals[0].gap is None and denied.goals[0].next_proposal is None
    assert denied.goals[0].outcomes == ()

    assert reader.load(principal, ()) is None
    outdated = final.model_copy(
        update={
            "goals": (final.goals[0].model_copy(update={"goal_version_id": "obsolete-version"}),)
        }
    )
    with pytest.raises(PermissionError, match="changed or is no longer accessible"):
        reader.authorize(principal, outdated)
    # A timed-out Gap and its dependent Next must not masquerade as current.
    with connection_factory() as conn:
        conn.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s WHERE tenant_id=%s",
            (instant, str(principal.tenant_id)),
        )
    stale = reader.load(principal, (goal.owner_object_id,))
    assert stale.goals[0].gap is None and stale.goals[0].next_proposal is None
    dependency = next(
        identifier
        for item in final.authorization_inputs
        for identifier in item["evidence_ids"]
        if identifier not in {str(e) for e in goal.supporting_evidence_ids}
    )
    with connection_factory() as conn:
        conn.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked']::text[] "
            "WHERE evidence_id=%s",
            (dependency,),
        )
    from fyralis.foundation import FyralisError

    with pytest.raises((FyralisError, PermissionError)):
        reader.authorize_completed(principal, final)


def test_goal_access_revoked_after_discovery_stops_publication(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    monkeypatch,
):
    model = ScientificModel(write=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    from fyralis.semantic_loop.learning_goals import LearningGoalContext, LearningGoalLead

    context = LearningGoalContext(
        principal=frontier.principal,
        goals=(
            LearningGoalLead(
                goal_id="goal",
                goal_version_id="version",
                owner_object_id=ObjectId("owner"),
                desired_state="Reduce delays",
            ),
        ),
    )

    class Reader:
        allowed = True

        def load(self, principal, object_ids):
            return context

        def authorize(self, principal, value):
            if not self.allowed:
                raise PermissionError("revoked")

        def authorize_completed(self, principal, value):
            raise AssertionError("Ongoing work must not use completed-result authorization")

    reader = Reader()
    loop._goal_reader = reader
    result = learning_compat.run_frontier_once(loop, frontier)
    original = model.test_learning_hypothesis

    def revoke(request):
        response = original(request)
        reader.allowed = False
        return response

    monkeypatch.setattr(model, "test_learning_hypothesis", revoke)
    with pytest.raises(PermissionError, match="revoked"):
        learning_compat.run_next_seed(loop, seed.model_copy(update={"seed_id": result.seed_ids[0]}))
    with connection_factory() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized'"
            ).fetchone()[0]
            == 0
        )


def test_goal_freshness_still_blocks_budget_resumption(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
):
    from fyralis.semantic_loop import LearningGoalContext
    from tests.semantic_loop.test_learning_depth_budget import DeepModel

    model = DeepModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )

    class Reader:
        current = True

        def load(self, principal, object_ids):
            return LearningGoalContext(principal=principal)

        def authorize(self, principal, context):
            if not self.current:
                raise PermissionError("Goal revision invalidates continuing research")

        def authorize_completed(self, principal, context):
            pass  # Completed siblings may be read; the unfinished pass must stay fenced.

    reader = Reader()
    loop._goal_reader = reader
    assert loop.run_pass_with_tools(frontier, seed).status == "budget_paused"
    reader.current = False
    for resume in (False, True):
        with pytest.raises(PermissionError, match="Goal revision"):
            loop.run_pass_with_tools(frontier, seed, resume_budget_paused=resume)
    assert model.sessions == 1
