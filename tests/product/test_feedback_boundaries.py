"""Successful native feedback, rollback/retry, and non-Goal update delivery."""

from datetime import UTC, datetime, timedelta

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.decisions import DecisionCommitRequest, DecisionService, DecisionWriteRequest
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectKind
from fyralis.product.changes import ProductChangeReader
from fyralis.semantic_loop import (
    PostgresAuthorityBindingStore,
    PostgresDecisionStore,
    PostgresDelegationStore,
)
from tests.goals.test_decisions import binding, decision
from tests.retrieval.conftest import register_object

pytest_plugins = ("tests.goals.test_goal_store", "tests.goals.test_goal_next_core")


def decision_context(scenario, connection_factory):
    tenant, viewer, sources, context, goals, run, op, retrieval, registry, ledger = scenario
    person = register_object(registry, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    run("decision-goal")
    goals.apply(
        tenant,
        RunId("decision-goal"),
        viewer,
        (op(goal_id="atlas"),),
        expected_publication_sequence=0,
    )
    authorities = PostgresAuthorityBindingStore(connection_factory)
    authorities.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="authorize-maya",
        binding=binding(
            subject_object_id=person.object_id, basis_evidence_ids=(sources[0].evidence_id,)
        ),
        expected_version=0,
    )
    service = DecisionService(
        retrieval=retrieval,
        goals=goals,
        authorities=authorities,
        decisions=PostgresDecisionStore(connection_factory),
        delegations=PostgresDelegationStore(connection_factory),
        authorizer=lambda p, g: True,
        clock=FrozenClock(datetime(2026, 10, 17, tzinfo=UTC)),
    )
    requested = decision(basis_evidence_ids=(sources[0].evidence_id,))
    service.create(
        viewer, DecisionWriteRequest(command_id="request", expected_version=0, decision=requested)
    )
    return service, viewer, person, ledger


def test_commit_feedback_rolls_back_and_retries_atomically(
    scenario, connection_factory, monkeypatch
):
    from fyralis.semantic_loop import decision_store

    service, viewer, person, ledger = decision_context(scenario, connection_factory)
    changes = ProductChangeReader(connection_factory)
    before = changes.sequence(viewer)
    publish = decision_store.append_decision_feedback

    def interrupted(*args, **kwargs):
        publish(*args, **kwargs)
        raise RuntimeError("interrupted after feedback publication")

    command = DecisionCommitRequest(
        command_id="choose", expected_version=1, chosen_option_id="approve"
    )
    monkeypatch.setattr(decision_store, "append_decision_feedback", interrupted)
    with pytest.raises(RuntimeError, match="interrupted"):
        service.commit(viewer, "atlas-approval", command, actor_object_id=person.object_id)
    assert changes.sequence(viewer) == before
    assert service.get(viewer, "atlas-approval").status == "open"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE "
            "source_instance_id='fyralis:human-goal-decisions:v1'"
        ).fetchone() == (0,)
    monkeypatch.setattr(decision_store, "append_decision_feedback", publish)
    committed = service.commit(viewer, "atlas-approval", command, actor_object_id=person.object_id)
    after = changes.sequence(viewer)
    assert after != before
    assert (
        service.commit(viewer, "atlas-approval", command, actor_object_id=person.object_id)
        == committed
    )
    assert changes.sequence(viewer) == after
    updates = service.committed_updates_for_goal(viewer, "atlas")
    assert len(updates) == 1 and updates[0]["choice"] == "Approve the release exception."
    original = ledger.get(viewer.tenant_id, updates[0]["evidence_id"], viewer)
    assert original.candidate.author_locator == "person-object:" + str(person.object_id)
    assert "not established" in original.candidate.content
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE "
            "source_instance_id='fyralis:human-goal-decisions:v1'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
            (str(original.evidence_id),),
        ).fetchone() == (True,)
        assert connection.execute(
            "SELECT watch_keys FROM semantic_runs.goal_gap_changes "
            "WHERE event_kind='decision_committed'"
        ).fetchone()[0] == [{"kind": "goal", "key": "atlas"}]


def test_update_token_observes_late_commit_and_existing_row_update(scenario, connection_factory):
    tenant, viewer, *_ = scenario
    reader = ProductChangeReader(connection_factory)
    before = reader.sequence(viewer)
    first, second = connection_factory(), connection_factory()
    try:
        for connection, key in ((first, "late-lower"), (second, "early-higher")):
            connection.execute(
                "INSERT INTO semantic_runs.goal_gap_changes (tenant_id,producer_key,watch_keys) "
                "VALUES (%s,%s,%s)",
                (str(tenant), key, Jsonb([])),
            )
        second.commit()
        intermediate = reader.sequence(viewer)
        assert intermediate != before
        first.commit()
        assert reader.sequence(viewer) != intermediate
    finally:
        first.close()
        second.close()
    # A native preference updates in place and does not advance a Goal publication sequence.
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO semantic_runs.product_goal_pins "
            "(tenant_id,principal_id,goal_id) VALUES (%s,%s,'a')",
            (str(tenant), str(viewer.principal_id)),
        )
    saved = reader.sequence(viewer)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.product_goal_pins SET pinned_at=clock_timestamp() "
            "WHERE tenant_id=%s",
            (str(tenant),),
        )
    assert reader.sequence(viewer) != saved


def test_update_token_changes_only_when_recorded_time_boundaries_are_reached(
    scenario, connection_factory
):
    from fyralis.answering import PostgresGoalGapStore
    from fyralis.semantic_loop import Delegation

    _service, viewer, person, _ledger = decision_context(scenario, connection_factory)
    tenant, _viewer, sources, context, goals, _run, _op, _retrieval, registry, _ = scenario
    start = datetime(2026, 10, 17, tzinfo=UTC)
    clock = FrozenClock(start)
    authorities = PostgresAuthorityBindingStore(connection_factory)
    parent = authorities.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="delegable-parent",
        expected_version=1,
        binding=binding(
            subject_object_id=person.object_id,
            delegable=True,
            basis_evidence_ids=(sources[0].evidence_id,),
        ),
    )
    authorities.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="timed-authority",
        expected_version=0,
        binding=binding(
            binding_id="timed",
            subject_object_id=person.object_id,
            basis_evidence_ids=(sources[0].evidence_id,),
            valid_from=start + timedelta(seconds=5),
            valid_to=start + timedelta(seconds=15),
        ),
    )
    delegate = register_object(registry, tenant, "Priya", "priya", kind=ObjectKind.PERSON)
    PostgresDelegationStore(connection_factory).propose(
        tenant,
        viewer,
        context.snapshot,
        command_id="timed-delegation",
        parent=parent,
        at=start,
        expected_version=0,
        delegation=Delegation(
            delegation_id="timed",
            parent_binding_id=parent.binding_id,
            delegator_object_id=person.object_id,
            delegate_object_id=delegate.object_id,
            scope="approval",
            target_goal_ids=("atlas",),
            rationale="Cover this approval.",
            valid_from=start + timedelta(seconds=10),
            valid_to=start + timedelta(seconds=20),
        ),
    )
    goal = goals.load(tenant, viewer, context.snapshot, goal_ids=("atlas",)).goals[0]
    view = PostgresGoalGapStore(connection_factory, clock=clock).ensure_view(viewer, goal)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s "
            "WHERE tenant_id=%s AND view_id=%s",
            (start + timedelta(seconds=7), str(tenant), view.view_id),
        )

    def revisions():
        with connection_factory() as connection:
            return tuple(
                connection.execute(
                    "SELECT 'authority',binding_id,xmin::text "
                    "FROM semantic_runs.authority_binding_versions "
                    "UNION ALL SELECT 'delegation',delegation_id,xmin::text "
                    "FROM semantic_runs.delegation_versions "
                    "UNION ALL SELECT 'gap',view_id,xmin::text FROM semantic_runs.goal_gap_views "
                    "ORDER BY 1,2,3"
                ).fetchall()
            )

    initial_revisions = revisions()
    reader = ProductChangeReader(connection_factory, clock=clock)
    previous = reader.sequence(viewer)
    for seconds, changed in (
        (4, False),
        (5, True),
        (6, False),
        (7, True),
        (10, True),
        (11, False),
        (15, True),
        (20, True),
        (21, False),
    ):
        clock._instant = start + timedelta(seconds=seconds)
        current = reader.sequence(viewer)
        assert (current != previous) is changed, seconds
        previous = current
    assert revisions() == initial_revisions


def test_session_metadata_is_server_owned_and_survives_reread():
    from pydantic import SecretStr

    from fyralis.product import ProductBrowserSessionApp
    from tests.product.test_browser_session import ORIGIN, SECRET, Downstream, invoke

    tokens = iter(("session", "csrf"))
    app = ProductBrowserSessionApp(
        Downstream(),
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        token_factory=lambda: next(tokens),
        actor_object_id="person-a",
        operation_availability={"company_write": False, "ask": True},
        goal_owner_options=({"object_id": "company", "name": "Rook"},),
    )
    status, headers, body = invoke(
        app,
        "POST",
        "/session",
        ((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    assert body["actor_object_id"] == "person-a"
    assert body["operations"] == {"company_write": False, "ask": True}
    assert body["goal_owner_options"] == [{"object_id": "company", "name": "Rook"}]
    cookie = headers["set-cookie"].split(";", 1)[0]
    reread = invoke(app, "GET", "/session", ((b"cookie", cookie.encode()),))
    assert reread[2] == body


def test_closed_goal_preserves_choice_receipt_but_cannot_receive_new_choice(
    scenario, connection_factory
):
    from fyralis.app.decisions import DecisionDenied

    service, viewer, person, _ledger = decision_context(scenario, connection_factory)
    tenant, _viewer, sources, _context, goals, run, op, *_ = scenario
    committed = service.commit(
        viewer,
        "atlas-approval",
        DecisionCommitRequest(command_id="choose", expected_version=1, chosen_option_id="approve"),
        actor_object_id=person.object_id,
    )
    previous = service.committed_updates_for_goal(viewer, "atlas")
    open_request = decision(decision_id="still-open", basis_evidence_ids=(sources[0].evidence_id,))
    service.create(
        viewer,
        DecisionWriteRequest(
            command_id="another-request", expected_version=0, decision=open_request
        ),
    )
    run("close-atlas", 2)
    goals.apply(
        tenant,
        RunId("close-atlas"),
        viewer,
        (
            op(
                goal_id="atlas",
                operation="close",
                expected_version=1,
                status="closed",
                close_reason="achieved",
                operation_evidence_ids=(sources[2].evidence_id,),
                supporting_evidence_ids=(sources[0].evidence_id, sources[2].evidence_id),
                inherit_prior_support=True,
            ),
        ),
        expected_publication_sequence=0,
    )
    assert service.get(viewer, "atlas-approval") == committed
    assert service.get(viewer, "still-open").status == "open"
    assert service.committed_updates_for_goal(viewer, "atlas") == previous
    assert service.waiting_on_you(viewer, actor_object_id=person.object_id).items == ()
    with pytest.raises(DecisionDenied):
        service.commit(
            viewer,
            "still-open",
            DecisionCommitRequest(
                command_id="late-choice", expected_version=1, chosen_option_id="approve"
            ),
            actor_object_id=person.object_id,
        )
    with pytest.raises(DecisionDenied):
        service.create(
            viewer,
            DecisionWriteRequest(
                command_id="new-closed-request",
                expected_version=0,
                decision=open_request.model_copy(update={"decision_id": "new"}),
            ),
        )
    service._authorizer = lambda p, g: False
    with pytest.raises(DecisionDenied):
        service.get(viewer, "atlas-approval")
    assert service.committed_updates_for_goal(viewer, "atlas") == ()


@pytest.mark.parametrize("bounded_authority", [False, True])
def test_owner_choice_corrects_native_authority_and_records_actual_choice(
    next_core, connection_factory, bounded_authority
):
    from fyralis.app.goal_gap_worker import GoalGapChangeRouter
    from fyralis.semantic_loop.decisions import DecisionOption
    from fyralis.semantic_loop.goal_next import GoalNextDecisionRequest
    from tests.goals.test_goal_next_core import accept_request, resolve_next

    app, model, reader, goal, gaps, service = next_core
    person = register_object(app.objects, reader.tenant_id, "Alex", "alex", kind=ObjectKind.PERSON)
    authorities = PostgresAuthorityBindingStore(connection_factory)
    snapshot = app.retrieval.freeze_snapshot(reader.tenant_id, reader, RunId("authority"))
    authorities.write(
        reader.tenant_id,
        reader,
        snapshot,
        command_id="grant-choice",
        binding=binding(
            binding_id="launch-choice",
            subject_object_id=person.object_id,
            target_goal_ids=(goal.goal_id,),
            basis_evidence_ids=goal.supporting_evidence_ids,
            **(
                {
                    "valid_from": datetime.now(UTC) - timedelta(hours=1),
                    "valid_to": datetime.now(UTC) + timedelta(hours=2),
                }
                if bounded_authority
                else {}
            ),
        ),
        expected_version=0,
    )
    decisions = DecisionService(
        retrieval=app.retrieval,
        goals=app.goals,
        authorities=authorities,
        decisions=app.decisions,
        delegations=PostgresDelegationStore(connection_factory),
        authorizer=lambda p, g: True,
    )
    service._decisions = decisions
    service._config = service._config.model_copy(update={"max_semantic_repairs": 1})
    invalid = [True]

    def recommend(request, source, proposal):
        return proposal.model_copy(
            update={
                "recommendation": proposal.recommendation.model_copy(
                    update={
                        "purpose": "owner_choice",
                        "decision_request": GoalNextDecisionRequest(
                            authority_binding_id="invented" if invalid[0] else "launch-choice",
                            required_scope="approval",
                            options=(
                                DecisionOption(
                                    option_id="wait", description="Wait for the certificate."
                                ),
                                DecisionOption(
                                    option_id="revise", description="Revise the launch plan."
                                ),
                            ),
                        ),
                    }
                )
            }
        )

    model.recommendation = recommend
    original = model.deliberate
    corrected = []

    def repair(request):
        if request.phase == "semantic_repair":
            assert any(
                i.code == "goal_next_decision_authority_not_issued"
                for i in request.repair_scope.issues
            )
            invalid[0] = False
            corrected.append(True)
        return original(request)

    model.deliberate = repair
    resolved, command = resolve_next(next_core)
    assert corrected == [True] and resolved.status == "completed"
    assert resolved.owner_choice.status == "ready" and resolved.owner_choice.decision_id is None
    used = len(model.requests)
    accepted = service.accept(
        reader, goal.goal_id, resolved.run_id, accept_request(resolved, command)
    )
    assert accepted.acceptance.status == "owner_choice"
    decision_id = accepted.acceptance.destination_id
    assert decision_id and accepted.owner_choice.status == "ready"
    assert (
        decisions.waiting_on_you(reader, actor_object_id=person.object_id).items[0].item_id
        == decision_id
    )
    replay = service.accept(
        reader, goal.goal_id, resolved.run_id, accept_request(resolved, command)
    )
    assert replay.acceptance == accepted.acceptance
    decision = decisions.get(reader, decision_id)
    committed = decisions.commit(
        reader,
        decision_id,
        DecisionCommitRequest(
            command_id="actual-choice", expected_version=decision.version, chosen_option_id="wait"
        ),
        actor_object_id=person.object_id,
    )
    assert committed.status == "committed"
    reread = service.read(reader, goal.goal_id, resolved.run_id)
    assert reread.owner_choice.status == "recorded"
    assert len(model.requests) == used
    router = GoalGapChangeRouter(connection_factory)
    router.dispatch(reader.tenant_id, limit=1024)
    _, invalidated = router.deliver(reader, limit=1024)
    assert invalidated >= 1
    assert gaps.get(reader, goal.goal_id).current_gap.freshness != "current"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.decision_versions WHERE decision_status='committed'"
        ).fetchone() == (1,)
