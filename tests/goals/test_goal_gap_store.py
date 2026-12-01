from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from fyralis.answering.goal_gap_store import PostgresGoalGapStore
from fyralis.answering.goal_gap_types import (
    GapFrozenRequest,
    GapWatch,
    GoalGapConflict,
    GoalGapLeaseLost,
)
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedAnswerSegment,
    ReleasedQuestionAnswer,
)
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    CanonicalExposure,
    ReconciliationCoverageInput,
)
from fyralis.semantic_loop.types import QuestionInputClosure
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import register_object


@pytest.fixture
def gap(scenario, connection_factory, instant):
    tenant, principal, _sources, _context, goals, run, op, *_ = scenario
    goal = goals.apply(
        tenant, RunId("first"), principal, (op(),), expected_publication_sequence=0
    ).versions[0]
    store = PostgresGoalGapStore(connection_factory, clock=FrozenClock(instant))

    def freeze(command="refresh", selected=goal, store=store):
        refresh = store.enqueue(principal, selected, command)
        lease = store.claim(principal, refresh.refresh_id)
        assert lease is not None
        change_snapshot = store.capture_change_snapshot()
        run("qa:" + command)
        context = scenario[7].bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("qa:" + command),
                question="What remains?",
            ),
        )
        request = QuestionRequest(
            tenant_id=tenant,
            principal=principal,
            question_run_id=context.snapshot.scope_id,
            question="What remains?",
            goal_id=selected.goal_id,
            goal_publication_sequence=selected.publication_sequence,
            snapshot=context.snapshot,
        )
        frozen = GapFrozenRequest(
            change_snapshot=change_snapshot,
            question_request=request,
            expected_goal_version_id=selected.version_id,
            assessed_at=instant,
            prior_assessment_id=lease.prior_assessment_id,
            captured_generation=lease.requested_generation,
        )
        store.freeze(principal, lease, frozen)
        answer = GroundedAnswer(
            tenant_id=tenant,
            question_run_id=request.question_run_id,
            question=request.question,
            segments=(ReleasedAnswerSegment(text="Acceptance is unknown.", factual=False),),
            coverage_statement="Bounded scope.",
            rendered_text="Acceptance is unknown.",
            snapshot=context.snapshot,
            resolved_object_names=(),
            semantic_calls=1,
            searches=0,
            goal_id=selected.goal_id,
            goal_version_id=selected.version_id,
            goal_publication_sequence=selected.publication_sequence,
        )
        receipt = QuestionReleaseReceipt(
            request=request,
            inputs=QuestionInputClosure(
                exposure=CanonicalExposure(
                    snapshot=context.snapshot, evidence=(), objects=(), propositions=()
                ),
                contexts=(context,),
                evidence_ids=(),
                object_ids=(),
            ),
            bootstrap=BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=request.question_run_id,
                question=request.question,
                snapshot=context.snapshot,
            ),
            coverage=ReconciliationCoverageInput(
                scope_id=str(request.question_run_id), complete=True, note="Complete"
            ),
            answer_digest="a" * 64,
        )
        return refresh, lease, frozen, ReleasedQuestionAnswer(answer=answer, receipt=receipt)

    return store, goal, principal, freeze, scenario


def test_contextual_goal_participant_is_watched_without_becoming_grounding(
    scenario, connection_factory, instant
):
    tenant, principal, _, _, goals, _, op, _, registry, _ = scenario
    partner = register_object(registry, tenant, "OL", "gap-context")
    goal = goals.apply(
        tenant,
        RunId("first"),
        principal,
        (op(contextual_object_ids=(partner.object_id,)),),
        expected_publication_sequence=0,
    ).versions[0]
    store = PostgresGoalGapStore(connection_factory, clock=FrozenClock(instant))
    view = store.ensure_view(principal, goal)
    with connection_factory() as connection:
        rows = connection.execute(
            """SELECT kind, key FROM semantic_runs.goal_gap_watches
            WHERE tenant_id=%s AND view_id=%s""",
            (str(tenant), view.view_id),
        ).fetchall()
    assert ("object", str(partner.object_id)) in rows
    assert partner.object_id not in goal.grounded_object_ids


def test_scope_command_alias_and_changed_target_conflict(gap):
    store, goal, principal, _, _ = gap
    view = store.ensure_view(principal, goal)
    assert store.ensure_view(principal, goal) == view
    other = principal.model_copy(update={"principal_id": PrincipalId("other")})
    other_view = store.ensure_view(other, goal)
    assert other_view.root_id == view.root_id and other_view.view_id != view.view_id
    first = store.enqueue(principal, goal, "first")
    alias = store.enqueue(principal, goal, "second")
    assert alias.refresh_id != first.refresh_id
    assert alias.canonical_refresh_id == first.refresh_id
    assert len(store.pending(principal)) == 1
    assert store.get_refresh(other, first.refresh_id) is None
    with pytest.raises(GoalGapConflict, match="target changed"):
        store.enqueue(principal, goal.model_copy(update={"goal_id": "another"}), "first")
    changed = principal.model_copy(update={"policy_version": principal.policy_version + 1})
    with pytest.raises(GoalGapConflict, match="scope changed"):
        store.get_by_command(changed, "first")
    assert store.get_view(changed, goal.version_id) is None


def test_publish_replay_alias_receipt_and_history(gap):
    store, goal, principal, freeze, _ = gap
    refresh, lease, frozen, released = freeze()
    alias = store.enqueue(principal, goal, "alias-running")
    assert alias.canonical_refresh_id == refresh.refresh_id
    assert store.freeze(principal, lease, frozen).frozen_request == frozen
    with pytest.raises(GoalGapConflict, match="request changed"):
        store.freeze(principal, lease, frozen.model_copy(update={"versions": {"changed": "yes"}}))
    assessment = store.publish(principal, lease, released, watches=())
    assert assessment.outcome == "published"
    assert store.get_refresh(principal, alias.refresh_id).assessment_id == assessment.assessment_id
    assert store.publish(principal, lease, released, watches=()) == assessment
    with pytest.raises(GoalGapConflict, match="replay changed"):
        store.publish(
            principal, lease, released, watches=(GapWatch(kind="source", key="different"),)
        )
    view = store.get_view(principal, goal.version_id)
    assert view.completed_generation == view.requested_generation == 1
    assert store.get_assessment(principal, assessment.assessment_id) == assessment
    assert store.history(principal, goal.goal_id).assessments == (assessment,)
    assert store.pending(principal) == ()


def test_pursuit_refreshes_keep_exact_command_ownership(gap):
    store, goal, principal, _, _ = gap
    first = store.enqueue(principal, goal, "pursuit:admission-one:assessment")
    manual = store.enqueue(principal, goal, "external:refresh-for-operator")
    automatic = store.enqueue(principal, goal, "automatic:refresh-after-evidence")
    second = store.enqueue(principal, goal, "pursuit:admission-two:assessment")
    assert automatic.canonical_refresh_id == manual.refresh_id
    assert len({first.refresh_id, second.refresh_id, manual.refresh_id}) == 3
    assert first.refresh_id == first.canonical_refresh_id
    assert second.refresh_id == second.canonical_refresh_id
    assert store.enqueue(principal, goal, second.command_id) == second
    assert store.pending(principal) == (manual,)
    lease = store.claim(principal, second.refresh_id)
    assert lease is not None and lease.refresh_id == second.refresh_id
    assert store.claim(principal, manual.refresh_id) is None


def test_new_dirty_generation_preserves_pending_and_obsolete_history(gap):
    store, goal, principal, freeze, _ = gap
    refresh, lease, _, released = freeze()
    assert store.invalidate(principal, view_ids=(refresh.view_id,)) == 1
    newer = store.enqueue(principal, goal, "after-change")
    assert newer.canonical_refresh_id != refresh.canonical_refresh_id
    assessment = store.publish(principal, lease, released, watches=())
    assert assessment.outcome == "obsolete"
    view = store.get_view(principal, goal.version_id)
    assert view.latest_assessment_id is None
    assert view.requested_generation == 2 and view.completed_generation == 0
    assert store.pending(principal)[0].refresh_id == newer.refresh_id


def test_lease_expiry_recovery_and_explicit_failed_resume(gap, connection_factory):
    store, _, principal, freeze, _ = gap
    refresh, lease, frozen, released = freeze()
    assert store.claim(principal, refresh.refresh_id) is None
    renewed = store.renew(principal, lease)
    assert renewed.lease_generation == lease.lease_generation
    with connection_factory() as conn:
        conn.execute(
            "UPDATE semantic_runs.goal_gap_views SET "
            "lease_until=clock_timestamp()-interval '1 second'"
        )
    replacement = store.claim(principal, refresh.refresh_id)
    assert replacement.lease_generation > lease.lease_generation
    assert replacement.requested_generation == lease.requested_generation
    with pytest.raises(GoalGapLeaseLost):
        store.publish(principal, lease, released, watches=())
    store.fail(principal, replacement, code="transient")
    assert store.pending(principal) == ()
    retry = store.claim(principal, refresh.refresh_id)
    assert store.get_refresh(principal, refresh.refresh_id).frozen_request == frozen
    store.fail(principal, retry, code="provider_uncertain", indeterminate=True)
    assert store.claim(principal, refresh.refresh_id) is None


@pytest.mark.parametrize("operation", ["revise", "close"])
def test_changed_goal_head_never_receives_old_gap(gap, operation):
    store, goal, principal, freeze, scenario = gap
    refresh, lease, _, released = freeze()
    tenant, _, _, _, goals, run, op, *_ = scenario
    run("change-goal")
    revised = goals.apply(
        tenant,
        RunId("change-goal"),
        principal,
        (
            op(
                operation=operation,
                expected_version=1,
                status="closed" if operation == "close" else "active",
                close_reason="achieved" if operation == "close" else None,
            ),
        ),
        expected_publication_sequence=goal.publication_sequence,
    ).versions[0]
    assessment = store.publish(principal, lease, released, watches=())
    assert assessment.outcome == "obsolete"
    assert store.get_view(principal, goal.version_id).latest_assessment_id is None
    assert store.enqueue(principal, revised, refresh.command_id).goal_version_id == goal.version_id


def test_borrowed_transaction_rollback_and_exact_retry(gap, connection_factory, instant):
    store, goal, principal, freeze, _ = gap
    refresh, lease, _, released = freeze()
    with (
        pytest.raises(RuntimeError, match="fault after publication"),
        connection_factory() as conn,
        conn.transaction(),
    ):

        @contextmanager
        def borrowed():
            yield conn

        nested = PostgresGoalGapStore(borrowed, clock=FrozenClock(instant))
        nested.publish(
            principal, lease, released, watches=(GapWatch(kind="source", key="original"),)
        )
        raise RuntimeError("fault after publication")
    assert store.history(principal, goal.goal_id).assessments == ()
    assert store.get_refresh(principal, refresh.refresh_id).status == "running"
    assert store.get_view(principal, goal.version_id).latest_assessment_id is None
    store.publish(principal, lease, released, watches=())


def test_concurrent_commands_coalesce_and_only_one_lease(gap):
    store, goal, principal, _, _ = gap
    with ThreadPoolExecutor(max_workers=2) as pool:
        commands = tuple(
            pool.map(lambda name: store.enqueue(principal, goal, name), ("one", "two"))
        )
    assert commands[0].canonical_refresh_id == commands[1].canonical_refresh_id
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = tuple(pool.map(lambda cmd: store.claim(principal, cmd.refresh_id), commands))
    assert sum(lease is not None for lease in leases) == 1


def test_unchanged_text_new_provenance_and_paginated_history(gap):
    store, goal, principal, freeze, _ = gap
    _, lease, _, released = freeze("first-assessment")
    first = store.publish(principal, lease, released, watches=())
    _, second_lease, _, second_release = freeze("second-assessment")
    second = store.publish(
        principal, second_lease, second_release, watches=(), text_revision_id=first.text_revision_id
    )
    assert first.text_revision_id == second.text_revision_id
    assert first.question_run_id != second.question_run_id
    page = store.history(principal, goal.goal_id, limit=1)
    assert page.next_assessment_id is not None
    next_page = store.history(
        principal, goal.goal_id, before_assessment_id=page.next_assessment_id, limit=1
    )
    assert {page.assessments[0].assessment_id, next_page.assessments[0].assessment_id} == {
        first.assessment_id,
        second.assessment_id,
    }
    assert next_page.next_assessment_id is None


def test_current_migrations_are_idempotent_without_changing_goal(gap, connection_factory):
    from fyralis.app.migrations import load_migration_bundle
    from scripts.migrate import MIGRATIONS, apply_migrations

    _, goal, _, _, _ = gap
    expected_migration_count = load_migration_bundle(MIGRATIONS).migration_count
    with connection_factory() as conn:
        assert conn.info.dbname.startswith("fyralis_test_")
        original = conn.execute(
            "SELECT record FROM semantic_runs.goal_versions WHERE version_id=%s", (goal.version_id,)
        ).fetchone()[0]
        assert conn.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations"
        ).fetchone() == (expected_migration_count,)
        apply_migrations(conn)
        apply_migrations(conn)
        assert conn.execute(
            "SELECT count(*) FROM fyralis_migrations.applied_migrations"
        ).fetchone() == (expected_migration_count,)
        assert (
            conn.execute(
                "SELECT record FROM semantic_runs.goal_versions WHERE version_id=%s",
                (goal.version_id,),
            ).fetchone()[0]
            == original
        )
