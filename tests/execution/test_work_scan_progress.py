"""Bounded native scan progress with blocked candidates and unchanged authority."""

from contextlib import suppress
from datetime import timedelta
from types import SimpleNamespace

import psycopg
import pytest

from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.execution import MaintainedCondition, WorkDecision, WorkInput, WorkWait
from fyralis.execution.runner import operation_id
from fyralis.foundation import AccessLabel
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, request


def _scan_host(connect, observe):
    work, adapter, _ = service(connect, [])
    model_calls = []

    def decide(context):
        saved = context.frame
        model_calls.append(saved.request.command_id)
        if saved.request.maintenance is not None:
            return WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Approve this report?",
                    expires_at=NOW + timedelta(minutes=30),
                ),
            )
        if saved.results:
            return WorkDecision(kind="complete", evidence_commands=("read",))
        return WorkDecision(
            kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
        )

    work.runner.model = SimpleNamespace(next=decide)
    host = SimpleNamespace(
        connect=connect,
        work=work,
        reply_intake=None,
        deferred_intake=None,
        goal_completion=None,
        observe=observe,
    )
    worker = CompanyWorkInstallation.worker(host, principal=lambda *_: P)
    return work, worker, adapter, model_calls


def _poll_during_lock(worker, limit):
    # Match the finite host's retry of a poll that surfaces a database lock timeout.
    with suppress(psycopg.errors.LockNotAvailable):
        worker.run_once(limit=limit)


def test_cold_dispatch_rechecks_own_condition_when_condition_page_points_elsewhere(
    postgres_database_url,
):
    def connect():
        return psycopg.connect(postgres_database_url, options="-c lock_timeout=100ms")

    parked, blocked, healthy = "older-parked", "blocked-maintenance", "independent-work"
    observed = []

    def observe(principal, work_id):
        observed.append(work_id)
        if work_id == blocked:
            with connect() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(764931)")

    def maintained(work_id):
        mandate = MaintainedCondition(
            subject_ids=("report",),
            fresh_for_seconds=300,
            ends_at=NOW + timedelta(hours=1),
            max_repairs=2,
        )
        checks = tuple(
            c.model_copy(update={"depends_on_resource_ids": frozenset({"report"})})
            for c in frame().request.checks
        )
        return frame(command_id=work_id, maintenance=mandate, checks=checks).request

    setup_work, _, _, _ = _scan_host(connect, observe)
    setup_work.submit(P, maintained(parked))
    waiting = setup_work.tick(P, parked)
    assert waiting.status == "waiting"
    initial = setup_work.submit(P, maintained(blocked))
    setup_work.submit(P, frame(command_id=healthy).request)

    with psycopg.connect(postgres_database_url) as blocker:
        blocker.execute("SELECT pg_advisory_xact_lock(764931)")
        # Cold cursors start at the oldest update. The older human wait is observable
        # but not dispatchable. The first dispatch candidate is the blocked assignment.
        cold, worker, adapter, model_calls = _scan_host(connect, observe)
        _poll_during_lock(worker, 1)
        after_first_poll = cold.store.read(P, blocked)
        assert after_first_poll.status == initial.status, (observed, model_calls)
        assert after_first_poll == initial
        for _ in range(8):
            _poll_during_lock(worker, 1)
        assert parked in observed and blocked in observed
        assert cold.store.read(P, healthy).status == "completed"
        assert cold.store.read(P, blocked) == initial
        assert cold.store.read(P, parked) == waiting
        assert blocked not in model_calls
        assert adapter["calls"] == [operation_id(healthy, "read")]

    for _ in range(5):
        worker.run_once(limit=1)
    recovered = cold.store.read(P, blocked)
    assert recovered.status == "waiting" and recovered.wait.reason == "human_decision"
    assert model_calls.count(blocked) == 1
    assert cold.store.read(P, parked) == waiting
    assert adapter["calls"] == [operation_id(healthy, "read")]


def test_fault_in_first_dispatch_keeps_same_page_tail_eligible(postgres_database_url):
    def connect():
        return psycopg.connect(postgres_database_url, options="-c lock_timeout=100ms")

    work, worker, adapter, _ = _scan_host(connect, lambda *_: None)
    blocked, healthy = "locked-first", "healthy-page-tail"
    initial = work.submit(P, frame(command_id=blocked).request)
    work.submit(P, frame(command_id=healthy).request)
    with psycopg.connect(postgres_database_url) as blocker:
        assert blocker.execute(
            "SELECT work_id FROM tool_execution.work WHERE work_id=%s FOR UPDATE", (blocked,)
        ).fetchone() == (blocked,)
        for _ in range(8):
            _poll_during_lock(worker, 2)
        assert work.store.read(P, healthy).status == "completed"
        assert work.store.read(P, blocked) == initial
        assert adapter["calls"] == [operation_id(healthy, "read")]
    for _ in range(5):
        worker.run_once(limit=2)
    assert work.store.read(P, blocked).status == "completed"
    assert adapter["calls"] == [operation_id(healthy, "read"), operation_id(blocked, "read")]


def test_hidden_prefix_has_continuation_to_later_readable_work(work_database):
    svc, _, _ = service(work_database, [])
    svc.authorize_input = lambda p, item: True
    hidden = WorkInput(
        key="later-revoked",
        kind="evidence",
        reference="e2",
        version="1",
        content_json="{}",
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    for i in range(201):
        svc.submit(P, frame(command_id=f"000-audit-hidden-{i:03d}").request, inputs=(hidden,))
    visible = svc.submit(P, frame(command_id="001-audit-visible").request)
    svc.authorize_input = lambda p, item: False
    assert svc.read(P, visible.request.command_id).request == visible.request
    page = svc.list(P)
    assert page["items"] == [] and page["next_cursor"] is not None
    following = svc.list(P, cursor=page["next_cursor"])
    assert following["items"] == [] and following["next_cursor"] is not None
    following = svc.list(P, cursor=following["next_cursor"])
    assert [item["request"]["command_id"] for item in following["items"]] == [
        visible.request.command_id
    ]


def test_unresolved_principal_does_not_starve_later_worker_item(work_database):
    from fyralis.execution import WorkWorker
    from fyralis.foundation import PrincipalId

    svc, state, model = service(work_database, [WorkDecision(kind="invoke", invocation=request())])
    removed = P.model_copy(update={"principal_id": PrincipalId("000-removed-worker-actor")})
    # Close earlier owned synthetic cases through native controls, retaining their receipts.
    with work_database() as conn:
        active = conn.execute(
            "SELECT principal_id,work_id,version FROM tool_execution.work WHERE frame_json::jsonb->>'status' IN ('queued','running')"
        ).fetchall()
    for actor, work_id, version in active:
        svc.control_response(
            P.model_copy(update={"principal_id": PrincipalId(actor)}),
            work_id,
            command_id="audit-fixture-stop",
            expected_version=version,
            kind="cancel",
        )
    svc.submit(removed, frame(command_id="audit-unresolvable-worker").request)
    ready = svc.submit(P, frame(command_id="audit-later-worker").request)
    worker = WorkWorker(svc, principal=lambda tenant, actor: P if actor == P.principal_id else None)
    worker.run_once(limit=1)
    worker.run_once(limit=1)
    assert svc.read(P, ready.request.command_id).status == "running"
    assert len(model.contexts) == 1 and len(state["calls"]) == 1


def test_installed_maintenance_scan_advances_past_unresolved_owner(work_database):
    from datetime import timedelta
    from types import SimpleNamespace

    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.execution import MaintainedCondition, WorkWait
    from fyralis.foundation import PrincipalId
    from tests.tools.test_dispatch import NOW

    svc, _, _ = service(
        work_database,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="current-report",
                    reason="external_event",
                    question="Wait for current evidence",
                    expires_at=NOW + timedelta(hours=1),
                ),
            )
        ],
    )
    removed = P.model_copy(update={"principal_id": PrincipalId("000-maintenance-removed")})
    mandate = MaintainedCondition(
        subject_ids=("supplier",),
        fresh_for_seconds=3600,
        ends_at=NOW + timedelta(hours=1),
        max_repairs=2,
    )
    for actor, identity in ((removed, "000-maintenance-hidden"), (P, "001-maintenance-visible")):
        original = frame(command_id=identity).request
        svc.submit(
            actor,
            frame(
                command_id=identity,
                maintenance=mandate,
                checks=tuple(
                    c.model_copy(update={"depends_on_resource_ids": frozenset({"supplier"})})
                    for c in original.checks
                ),
            ).request,
        )
    observed = []
    host = SimpleNamespace(
        connect=work_database,
        work=svc,
        reply_intake=None,
        deferred_intake=None,
        goal_completion=None,
        observe=lambda p, key: observed.append(key),
    )
    worker = CompanyWorkInstallation.worker(
        host, principal=lambda t, a: P if a == P.principal_id else None
    )
    worker.before_poll(1)
    assert observed == []
    worker.before_poll(1)
    assert observed == ["001-maintenance-visible"]


def test_unmatched_old_event_does_not_starve_later_matchable_reply(work_database):
    from pathlib import Path

    from tests.execution.test_events import event_service, expected, response, wait

    with work_database() as conn:
        conn.execute(Path("migrations/tool_execution/005_external_events.sql").read_text())
        conn.execute(Path("migrations/tool_execution/007_external_followups.sql").read_text())
        conn.execute(Path("migrations/tool_execution/015_provider_inbox_scan.sql").read_text())
    work, events, _ = event_service(
        work_database, [WorkDecision(kind="invoke", invocation=request(command="request")), wait()]
    )
    work.submit(P, frame(command_id="audit-inbox-starvation").request)
    work.tick(P, "audit-inbox-starvation")
    current = work.tick(P, "audit-inbox-starvation")
    expectation = expected(current)
    unmatched = response("000-unmatched", expectation, in_reply_to_id="different-action")
    matched = response("001-matched", expectation)
    assert events.ingest(P, unmatched).status == "pending"
    assert events.ingest(P, matched).status == "pending"
    # Temporarily deny the matching source so registration leaves both receipts for replay.
    events.authorize_event = lambda _, event: event.native_event_id != matched.native_event_id
    events.register(P, current.request.command_id, expectation, expected_version=current.version)
    assert work.read(P, current.request.command_id) == current
    events.authorize_event = lambda *_: True
    (older,) = events.retry_pending(P, limit=1)
    (later,) = events.retry_pending(P, limit=1)
    assert (older.native_event_id, older.status) == (unmatched.native_event_id, "pending")
    assert (later.native_event_id, later.status) == (matched.native_event_id, "delivered")
    assert work.read(P, current.request.command_id).status == "queued"
    assert events.replay(P, matched.connection_id, matched.native_event_id).status == "delivered"


def test_list_cursor_is_opaque_scoped_and_explicitly_expires_on_restart(work_database):
    svc, _, _ = service(work_database, [])
    for i in range(2):
        svc.submit(
            P,
            frame(command_id=f"cursor-scope-{i}", goal_id="cursor-goal", goal_version="1").request,
        )
    first = svc.list(P, goal_id="cursor-goal", limit=1)
    cursor = first["next_cursor"]
    assert cursor and "cursor-scope" not in cursor
    other = P.model_copy(update={"principal_id": "another-actor"})
    for principal, args in [
        (other, dict(goal_id="cursor-goal")),
        (P, dict(goal_id="another-goal")),
        (P, dict(goal_id="cursor-goal", status="queued")),
    ]:
        with pytest.raises(ValueError, match="cursor"):
            svc.list(principal, cursor=cursor, **args)
    restarted, _, _ = service(work_database, [])
    with pytest.raises(ValueError, match="expired"):
        restarted.list(P, cursor=cursor, goal_id="cursor-goal")
    assert len(restarted.list(P, goal_id="cursor-goal")["items"]) == 2
