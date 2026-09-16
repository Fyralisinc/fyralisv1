import pytest

from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationConflict,
    GoalDeclarationGrant,
    GoalDeclarationService,
)
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind
from tests.goals.test_goal_runtime import GoalProvider, prepare
from tests.retrieval.conftest import register_object


@pytest.fixture
def declarations(connection_factory, instant):
    provider = GoalProvider()
    app, tenant, principal, owner, project = prepare(connection_factory, provider)
    actor = register_object(
        app.objects, tenant, "Mara", "declaration-human", kind=ObjectKind.PERSON
    )
    service = GoalDeclarationService(
        connection_factory,
        authorizer=lambda principal, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
        clock=FrozenClock(instant),
    )
    request = CreateGoalRequest(
        command_id="explicit-goal",
        owner_object_id=owner.object_id,
        desired_state="  Launch Atlas by September 30.\nPreserve this exact wording.  ",
        grounded_object_ids=(project.object_id,),
    )
    return service, request, app, tenant, principal, owner, project, actor, provider


def test_explicit_goal_creation_evidence_journal_route_and_exact_replay(
    declarations, connection_factory
):
    service, request, app, tenant, principal, owner, project, actor, provider = declarations
    first = service.create(principal, request)
    assert not first.replayed
    assert first.goal.desired_state == request.desired_state
    assert first.goal.standing == "declared" and first.goal.status == "active"
    assert first.goal.supporting_evidence_ids == (first.evidence_id,)
    assert first.goal.owner_object_id == owner.object_id
    assert set(first.goal.grounded_object_ids) == {owner.object_id, project.object_id}
    evidence = app.evidence.get(tenant, first.evidence_id, principal)
    assert evidence.candidate.content.startswith(request.desired_state)
    assert dict(evidence.candidate.attributes)["declarer_object_id"] == actor.object_id
    assert (
        dict(evidence.candidate.attributes)["authenticated_principal_id"] == principal.principal_id
    )
    assert not provider.requests
    replay = service.create(principal, request)
    assert replay.replayed and replay.goal == first.goal and replay.evidence_id == first.evidence_id
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0] == 1
        assert (
            conn.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_effects"
            ).fetchone()[0]
            == 0
        )
        assert conn.execute(
            "SELECT status, identity_ready FROM evidence.route_outbox"
        ).fetchone() == ("published", False)
        row = conn.execute(
            "SELECT terminal_outcome FROM semantic_runs.runs WHERE semantic_run_id=%s",
            (first.semantic_run_id,),
        ).fetchone()[0]
        assert (
            row["semantic_calls"] == 0
            and row["goal_receipt"]["versions"][0]["version_id"] == first.goal.version_id
        )
    with pytest.raises(GoalDeclarationConflict):
        service.create(
            principal, request.model_copy(update={"desired_state": "A different declaration"})
        )


@pytest.mark.parametrize("failure_point", ("binding", "publication", "route_ack"))
def test_declaration_failure_rolls_back_all_then_retry_succeeds(
    declarations, connection_factory, monkeypatch, failure_point
):
    from fyralis.evidence import EvidenceLedger
    from fyralis.objects import ObjectRegistry
    from fyralis.semantic_loop import PostgresGoalStore

    service, request, _, _, principal, *_ = declarations
    cls, method = {
        "binding": (ObjectRegistry, "bind"),
        "publication": (PostgresGoalStore, "apply"),
        "route_ack": (EvidenceLedger, "acknowledge_outbox"),
    }[failure_point]
    original = getattr(cls, method)

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("injected failure after " + failure_point)

    monkeypatch.setattr(cls, method, fail)
    with pytest.raises(RuntimeError, match="injected failure"):
        service.create(principal, request)
    with connection_factory() as conn:
        for table in (
            "evidence.items",
            "semantic_runs.goal_versions",
            "semantic_runs.runs",
            "evidence.route_outbox",
        ):
            assert conn.execute("SELECT count(*) FROM " + table).fetchone()[0] == 0
    monkeypatch.setattr(cls, method, original)
    assert service.create(principal, request).goal.version == 1


def test_explicit_same_wording_is_a_new_pursuit_beyond_catalog_limit(
    declarations, connection_factory
):
    service, request, _, _, principal, *_ = declarations
    ids = {
        service.create(
            principal, request.model_copy(update={"command_id": f"pursuit-{i}"})
        ).goal.goal_id
        for i in range(34)
    }
    assert len(ids) == 34


def test_declaration_replay_survives_identity_catalog_and_clock_changes(
    declarations, connection_factory, instant
):
    from datetime import timedelta

    from fyralis.foundation import FrozenClock, RunId
    from fyralis.objects import AddAliasRequest
    from fyralis.retrieval import BootstrapMode, BootstrapRequest

    service, request, app, tenant, principal, owner, _, actor, _ = declarations
    first = service.create(principal, request)
    app.objects.add_alias(
        AddAliasRequest(
            tenant_id=tenant, object_id=owner.object_id, alias="New owner display alias"
        ),
        "rename-after-declaration",
    )
    later = GoalDeclarationService(
        connection_factory,
        authorizer=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id),
        clock=FrozenClock(instant + timedelta(days=10)),
    )
    replay = later.create(principal, request)
    assert replay.replayed and replay.goal == first.goal and replay.evidence_id == first.evidence_id
    context = app.retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("inspect-human-author"),
            trigger_evidence_id=first.evidence_id,
        ),
    )
    source = next(
        e for e in context.visible_evidence if e.handle in context.trigger.evidence_handles
    )
    author = next(o for o in context.resolved_objects if o.handle == source.author_object_handle)
    assert author.canonical_name == actor.canonical_name


def test_explicit_revision_pins_version_and_replays_after_later_revision(declarations):
    from fyralis.app.goal_declarations import ReviseGoalRequest

    service, request, _app, _tenant, principal, *_ = declarations
    first = service.create(principal, request)
    revision = ReviseGoalRequest(
        command_id="revise-1",
        goal_id=first.goal.goal_id,
        expected_version_id=first.goal.version_id,
        desired_state="Launch Atlas by October 15.",
    )
    second = service.revise(principal, revision)
    assert second.goal.version == 2 and second.goal.operation == "revise"
    assert second.goal.goal_id == first.goal.goal_id
    assert second.goal.desired_state == revision.desired_state
    assert second.evidence_id != first.evidence_id
    third = service.revise(
        principal,
        revision.model_copy(
            update={
                "command_id": "revise-2",
                "expected_version_id": second.goal.version_id,
                "desired_state": "Launch Atlas by October 31.",
            }
        ),
    )
    assert third.goal.version == 3
    assert service.revise(principal, revision).replayed
    assert service.revise(principal, revision).goal == second.goal
    with pytest.raises(GoalDeclarationConflict):
        service.revise(principal, revision.model_copy(update={"command_id": "stale"}))
    with pytest.raises(GoalDeclarationConflict):
        service.revise(principal, revision.model_copy(update={"desired_state": "Different intent"}))
