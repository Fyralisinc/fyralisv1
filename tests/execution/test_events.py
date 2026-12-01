"""Real PostgreSQL inbox/custody/restart boundaries; no company accounts or model calls."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.connectors.operations.company import ProviderRecord
from fyralis.connectors.operations.slack_work import SlackDmRecord
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkConflict,
    WorkDecision,
    WorkInput,
    WorkRunner,
    WorkService,
    WorkWait,
    WorkWorker,
)
from fyralis.execution.contracts import WorkPlan, WorkPlanStep
from fyralis.execution.events import ExternalEvent, ExternalExpectation, WorkEventService
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalId
from fyralis.tools import PostgresActionExecutor, ToolRef, ToolResource, canonical_json
from tests.execution.test_runner import Script, frame
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, Input, P, request, setup


class ThreadedInput(Input):
    thread_ts: str | None = None


@pytest.fixture(scope="module")
def event_database(action_database):
    with action_database() as conn:
        conn.execute(Path("migrations/tool_execution/002_work.sql").read_text())
        conn.execute(Path("migrations/tool_execution/005_external_events.sql").read_text())
        conn.execute(Path("migrations/tool_execution/007_external_followups.sql").read_text())
        conn.execute(Path("migrations/tool_execution/015_provider_inbox_scan.sql").read_text())
    return action_database


def event_service(connect, decisions=()):
    _, state, binding = setup("write")
    state.update(source_allowed=True, admission=True, event_allowed=True, artifact=None)

    def invoke(context, args):
        state["calls"].append(context.command_id)
        if args.count == 3:
            assert state["artifact"] == "R3", "Verifier requires actual current revision"
        return ProviderRecord(
            resource_id=args.resource_id,
            native_id=f"{context.command_id}:message-{args.count}",
            content_json=canonical_json({"revision": state["artifact"]}),
            complete=True,
        )

    binding = replace(binding, input_type=ThreadedInput, output_type=ProviderRecord, invoke=invoke)
    runner = WorkRunner(
        dispatcher(state, binding, PostgresActionExecutor(connect)),
        Script(decisions),
        clock=FrozenClock(NOW),
    )
    work = WorkService(
        PostgresWorkStore(connect),
        runner,
        authorize=lambda p, r: state["admission"],
        authorize_input=lambda p, i: state["source_allowed"],
    )
    events = WorkEventService(
        work,
        authorize_event=lambda p, e: state["event_allowed"],
        authorize_expectation=lambda p, f, e: state["admission"],
    )
    return work, events, state


def wait(key="report"):
    return WorkDecision(
        kind="wait",
        wait=WorkWait(
            key=key,
            reason="external_event",
            question="Provide the current R3 report",
            expires_at=NOW + timedelta(minutes=10),
        ),
    )


def waiting(connect, work_id, *, principal=P, follow_up_at=(), request_changes=None):
    work, events, state = event_service(
        connect,
        [WorkDecision(kind="invoke", invocation=request(command="request")), wait()],
    )
    state["grant"] = state["grant"].model_copy(update={"principal_id": principal.principal_id})
    work.submit(
        principal,
        frame(command_id=work_id, planning_required=False, **(request_changes or {})).request,
    )
    work.tick(principal, work_id)
    current = work.tick(principal, work_id)
    assert current.status == "waiting"
    expectation = expected(current, follow_up_at=follow_up_at)
    events.register(principal, work_id, expectation, expected_version=current.version)
    return work, events, state, expectation


def expected(current, **changes):
    values = dict(
        expectation_id=current.request.command_id + "-report",
        wait_key=current.wait.key,
        originating_action_id=current.results[-1].command_id,
        connection_id="jira",
        conversation_id="F-1",
        native_request_id=json.loads(current.results[-1].data_json)["native_id"],
        thread_id=json.loads(current.results[-1].data_json)["native_id"],
        expected_actor_ids=frozenset({"rohan"}),
        artifact_requirements=("F-77/R3 test execution",),
        expires_at=current.wait.expires_at,
    )
    values.update(changes)
    return ExternalExpectation(**values)


def response(identity, expectation, revision="R3", **changes):
    values = dict(
        connection_id=expectation.connection_id,
        native_event_id=identity,
        actor_id="rohan",
        conversation_id=expectation.conversation_id,
        thread_id=expectation.thread_id,
        in_reply_to_id=expectation.native_request_id,
        occurred_at=NOW,
        received_at=NOW,
        inputs=(
            WorkInput(
                key="event:" + identity,
                kind="evidence",
                reference="original:" + identity,
                version=revision,
                content_json=canonical_json({"finding": "F-77", "revision": revision}),
                access=AccessLabel(tenant_id=P.tenant_id),
            ),
        ),
    )
    values.update(changes)
    return ExternalEvent(**values)


def test_wrong_report_corrected_report_restart_and_native_worker(event_database):
    work, events, state = event_service(
        event_database,
        [WorkDecision(kind="invoke", invocation=request(command="request")), wait()],
    )
    work_id = "complete-external-report"
    req = frame(
        command_id=work_id,
        planning_required=False,
        checks=(
            CompletionCheck(
                key="current-report",
                description="Verify actual current-revision artifact",
                tool=REF,
                pointer="/content_json",
                equals_json=json.dumps(canonical_json({"revision": "R3"})),
            ),
        ),
    ).request
    work.submit(P, req)
    worker = WorkWorker(work, principal=lambda tenant, actor: P)
    assert worker.run_once()[0].tool_calls == 1
    current = worker.run_once()[0]
    expectation = expected(current)
    events.register(P, work_id, expectation, expected_version=current.version)
    wrong = events.ingest(P, response("wrong-report", expectation, "R2"))
    assert wrong.status == "delivered" and wrong.frame.status == "queued"
    assert wrong.frame.inputs[-1].version == "R2" and not wrong.frame.completion_commands

    class CorrectAndVerify:
        def next(self, context):
            latest = context.frame.inputs[-1]
            if latest.version == "R2":
                if not json.loads(context.frame.results[-1].data_json)["native_id"].endswith(
                    ":message-2"
                ):
                    assert json.loads(latest.content_json)["revision"] == "R2"
                    return WorkDecision(
                        kind="invoke",
                        invocation=request('{"resource_id":"F-1","count":2}', "correction"),
                    )
                return wait("corrected-report")
            assert latest.version == "R3"
            state["artifact"] = json.loads(latest.content_json)["revision"]
            if not json.loads(context.frame.results[-1].data_json)["native_id"].endswith(
                ":message-3"
            ):
                return WorkDecision(
                    kind="invoke",
                    invocation=request('{"resource_id":"F-1","count":3}', "verify"),
                )
            return WorkDecision(kind="complete", evidence_commands=("verify",))

    # Restart uses the same durable work, dispatcher/action journal and original allowance.
    restarted = WorkService(
        PostgresWorkStore(event_database),
        WorkRunner(work.runner.dispatcher, CorrectAndVerify(), clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
        authorize_input=lambda p, i: state["source_allowed"],
    )
    events = WorkEventService(
        restarted,
        authorize_event=lambda p, e: True,
        authorize_expectation=lambda p, f, e: True,
    )
    worker = WorkWorker(restarted, principal=lambda tenant, actor: P)
    worker.run_once()
    current = worker.run_once()[0]
    correction = expected(current, expectation_id="corrected-expectation")
    events.register(P, work_id, correction, expected_version=current.version)
    actual = response("current-report", correction)
    delivered = events.ingest(P, actual)
    assert delivered.frame.model_calls == 4 and delivered.frame.tool_calls == 2
    worker.run_once()
    completed = worker.run_once()[0]
    assert completed.status == "completed" and completed.model_calls == 6
    assert len(completed.inputs) == 2 and len(state["calls"]) == 3
    assert events.ingest(P, actual).frame == completed
    state["source_allowed"] = False
    with pytest.raises(PermissionError):
        events.ingest(P, actual)
    with pytest.raises(PermissionError):
        restarted.read(P, work_id)


def test_duplicate_concurrent_delivery_and_conflicting_source(event_database):
    work, events, _, expectation = waiting(event_database, "duplicate-events")
    source = response("same-provider-event", expectation)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: events.ingest(P, source), range(4)))
    assert {r.status for r in results} == {"delivered"}
    current = work.read(P, "duplicate-events")
    assert len(current.inputs) == 1
    with event_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_events "
            "WHERE work_id='duplicate-events' AND event='external_response'"
        ).fetchone() == (1,)
    assert (
        events.ingest(
            P, source.model_copy(update={"received_at": NOW + timedelta(seconds=5)})
        ).frame
        == current
    )
    with pytest.raises(WorkConflict, match="different source content"):
        events.ingest(P, source.model_copy(update={"actor_id": "other"}))


def test_atomic_inbox_work_rollback_and_recovery(event_database, monkeypatch):
    work, events, _, expectation = waiting(event_database, "atomic-event")
    original = work.store._write

    def crash(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("crash after work mutation before event settlement")

    monkeypatch.setattr(work.store, "_write", crash)
    event = response("crashed-event", expectation)
    with pytest.raises(RuntimeError, match="crash after"):
        events.ingest(P, event)
    with event_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.provider_event_inbox "
            "WHERE native_event_id='crashed-event'"
        ).fetchone() == (0,)
    assert work.read(P, "atomic-event").status == "waiting"
    monkeypatch.setattr(work.store, "_write", original)
    assert events.ingest(P, event).frame.status == "queued"


@pytest.mark.parametrize("field", ["actor_id", "conversation_id", "thread_id", "in_reply_to_id"])
def test_exact_origin_identity_matching(event_database, field):
    work, events, _, expectation = waiting(event_database, "match-" + field)
    event = response("unmatched-" + field, expectation, **{field: "unrelated"})
    assert events.ingest(P, event).status == "pending"
    assert work.read(P, "match-" + field).status == "waiting"
    assert events.ingest(P, response("matched-" + field, expectation)).status == "delivered"


def test_late_cancelled_expired_and_revoked_sources_cannot_wake(event_database):
    work, events, state, expectation = waiting(event_database, "cancelled-event")
    current = work.read(P, "cancelled-event")
    work.control(
        P, "cancelled-event", command_id="cancel", expected_version=current.version, kind="cancel"
    )
    assert events.ingest(P, response("late-cancelled", expectation)).status == "ignored"
    assert work.read(P, "cancelled-event").status == "cancelled"
    state["event_allowed"] = False
    with pytest.raises(PermissionError):
        events.ingest(P, response("unverified-provider", expectation))

    work, events, state, expectation = waiting(event_database, "expired-event")
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=11))
    assert events.ingest(P, response("late-expired", expectation)).status == "ignored"
    assert work.read(P, "expired-event").status == "needs_attention"

    work, events, state, expectation = waiting(event_database, "revoked-event")
    state["admission"] = False
    with pytest.raises(PermissionError):
        events.ingest(P, response("revoked-admission", expectation))
    assert work.store.read(P, "revoked-event").status == "waiting"


def test_register_origin_expiry_conflict_and_early_event_recovery(event_database):
    work, events, _ = event_service(
        event_database,
        [WorkDecision(kind="invoke", invocation=request(command="request")), wait()],
    )
    work.submit(P, frame(command_id="early-event", planning_required=False).request)
    work.tick(P, "early-event")
    current = work.tick(P, "early-event")
    expectation = expected(current)
    early = response("early-provider-event", expectation)
    assert events.ingest(P, early).status == "pending"
    for changes in (
        {"native_request_id": "fabricated"},
        {"conversation_id": "public"},
        {"originating_action_id": "not-confirmed"},
        {"thread_id": "wrong-thread"},
        {"expires_at": NOW + timedelta(hours=2)},
    ):
        with pytest.raises(WorkConflict):
            events.register(
                P,
                "early-event",
                expectation.model_copy(update=changes),
                expected_version=current.version,
            )
    events.register(P, "early-event", expectation, expected_version=current.version)
    assert work.read(P, "early-event").status == "queued"
    events.register(P, "early-event", expectation, expected_version=current.version)
    with pytest.raises(WorkConflict, match="different response work"):
        events.register(
            P,
            "early-event",
            expectation.model_copy(update={"expected_actor_ids": frozenset({"other"})}),
            expected_version=current.version,
        )
    # Only durable inbox identity is needed after restart; no provider redelivery is necessary.
    restarted = WorkEventService(
        work, authorize_event=lambda p, e: True, authorize_expectation=lambda p, f, e: True
    )
    assert restarted.replay(P, early.connection_id, early.native_event_id).status == "delivered"


@pytest.mark.parametrize("first", ["register", "ingest"])
def test_first_reply_and_registration_race_consumes_one_event(event_database, monkeypatch, first):
    from threading import Event

    from fyralis.product.work import ProductWorkHttpApp
    from tests.execution.test_work_authority import http

    work_id = "reply-registration-race-" + first
    work, events, _ = event_service(
        event_database,
        [WorkDecision(kind="invoke", invocation=request(command="request")), wait()],
    )
    work.submit(P, frame(command_id=work_id, planning_required=False).request)
    work.tick(P, work_id)
    current = work.tick(P, work_id)
    expectation = expected(current)
    incoming = response("racing-first-reply-" + first, expectation)
    got_lock, contender_ready = Event(), Event()
    acquire = events._lock_thread

    def coordinate(conn, principal, event_or_expectation):
        command = "register" if isinstance(event_or_expectation, ExternalExpectation) else "ingest"
        if command == first:
            acquire(conn, principal, event_or_expectation)
            got_lock.set()
            assert contender_ready.wait(5)
        else:
            assert got_lock.wait(5)
            contender_ready.set()
            acquire(conn, principal, event_or_expectation)

    monkeypatch.setattr(events, "_lock_thread", coordinate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        registration = pool.submit(
            events.register, P, work_id, expectation, expected_version=current.version
        )
        ingestion = pool.submit(events.ingest, P, incoming)
        assert registration.result(timeout=10) == expectation
        assert ingestion.result(timeout=10).status == (
            "pending" if first == "ingest" else "delivered"
        )
    app = ProductWorkHttpApp(work, authenticate=lambda _: P)
    status, data = http(app, "GET", "/work/" + work_id)
    assert status == 200 and data["work"]["status"] == "queued"
    assert (
        len(data["work"]["inputs"]) == 1
        and data["work"]["inputs"][0]["key"] == incoming.inputs[0].key
    )
    assert data["work"]["model_calls"] == 2 and data["work"]["tool_calls"] == 1
    with event_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_events WHERE work_id=%s AND event='external_response'",
            (work_id,),
        ).fetchone() == (1,)


@pytest.mark.parametrize("recovery", ["registration", "inbox-replay"])
def test_reply_backlog_can_reach_valid_event_behind_revoked_originals(
    event_database,
    recovery,
    record_testsuite_property,
):
    from fyralis.product.work import ProductWorkHttpApp
    from tests.execution.test_work_authority import http

    work_id = "reply-behind-revoked-items-" + recovery
    principal = P.model_copy(update={"principal_id": PrincipalId(work_id)})
    work, events, provider = event_service(
        event_database,
        [WorkDecision(kind="invoke", invocation=request(command="request")), wait()],
    )
    provider["grant"] = provider["grant"].model_copy(
        update={"principal_id": principal.principal_id}
    )
    check = CompletionCheck(
        key="current-report",
        description="Read back the current report",
        tool=REF,
        pointer="/content_json",
        equals_json=json.dumps(canonical_json({"revision": "R3"})),
    )
    work.submit(
        principal, frame(command_id=work_id, planning_required=False, checks=(check,)).request
    )
    work.tick(principal, work_id)
    current = work.tick(principal, work_id)
    api = ProductWorkHttpApp(work, authenticate=lambda _: principal)
    link = "/work/" + work_id
    status, waiting_view = http(api, "GET", link)
    assert status == 200 and waiting_view["work"]["status"] == "waiting"
    expectation = expected(current)
    backlog = tuple(
        response(f"{work_id}-{i}", expectation, received_at=NOW + timedelta(seconds=i))
        for i in range(17)
    )
    for event in backlog:
        assert events.ingest(principal, event).status == "pending"
    valid = backlog[-1]

    def authorize(_, event):
        return event.native_event_id == valid.native_event_id

    events.authorize_event = authorize
    events.register(principal, work_id, expectation, expected_version=current.version)
    assert work.read(principal, work_id) == current

    for index in range(2):
        # Cold workers must continue behind the last page examined by their predecessor.
        events = WorkEventService(
            work, authorize_event=authorize, authorize_expectation=lambda *_: True
        )
        if recovery == "registration":
            events.register(principal, work_id, expectation, expected_version=current.version)
        else:
            page = events.retry_pending(principal, limit=8)
            assert tuple(delivery.native_event_id for delivery in page) == (
                (valid.native_event_id,) if index == 1 else ()
            )
        if index == 0:
            assert work.read(principal, work_id) == current
    opened = work.read(principal, work_id)
    assert opened.status == "queued"
    assert opened.inputs == valid.inputs
    assert (opened.model_calls, opened.tool_calls) == (2, 1)
    with pytest.raises(PermissionError):
        events.replay(principal, backlog[0].connection_id, backlog[0].native_event_id)
    assert events.replay(principal, valid.connection_id, valid.native_event_id).frame == opened

    provider["artifact"] = json.loads(opened.inputs[0].content_json)["revision"]
    work.runner.model = Script(
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":3}', "verify-report"),
            ),
            WorkDecision(kind="complete", evidence_commands=("verify-report",)),
        ]
    )
    worker = WorkWorker(
        work, principal=lambda _, actor: principal if actor == principal.principal_id else None
    )
    worker.run_once(limit=100)
    worker.run_once(limit=100)
    status, final = http(api, "GET", link)
    assert status == 200 and final["work"]["status"] == "completed"
    assert final["work"]["request"]["command_id"] == work_id
    assert len(final["work"]["inputs"]) == 1 and len(provider["calls"]) == 2
    with event_database() as conn:
        assert conn.execute(
            "SELECT status,count(*) FROM tool_execution.provider_event_inbox "
            "WHERE native_event_id LIKE %s GROUP BY status ORDER BY status",
            (work_id + "-%",),
        ).fetchall() == [("delivered", 1), ("pending", 16)]
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_events WHERE work_id=%s AND event='external_response'",
            (work_id,),
        ).fetchone() == (1,)
    record_testsuite_property(
        "verified_reply_" + recovery,
        f"{link} waiting -> queued -> completed; recovery used 0 tool calls",
    )


def test_ambiguous_response_does_not_choose_work_or_grant_authority(event_database):
    work, events, _, expectation = waiting(event_database, "ambiguous-event")
    current = work.read(P, "ambiguous-event")
    events.register(
        P,
        "ambiguous-event",
        expectation.model_copy(update={"expectation_id": "second-plausible-expectation"}),
        expected_version=current.version,
    )
    assert (
        events.ingest(P, response("ambiguous-response", expectation, in_reply_to_id=None)).status
        == "ambiguous"
    )
    assert work.read(P, "ambiguous-event").status == "waiting"
    assert not work.read(P, "ambiguous-event").inputs


def test_unique_slack_thread_response_needs_no_invented_child_reply_identity(event_database):
    work, events, _, expectation = waiting(event_database, "unique-thread-response")
    actual = response("thread-only-response", expectation, in_reply_to_id=None)
    assert events.ingest(P, actual).status == "delivered"
    assert work.read(P, "unique-thread-response").status == "queued"


def test_external_response_requires_replanning_without_resetting_budget(event_database):
    def plan(version):
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason="Request current report" if version == 1 else "Inspect received report",
                steps=(WorkPlanStep(key="report", action="Obtain and inspect exact report"),),
                completion_keys=("finding",),
            ),
        )

    work, events, state = event_service(
        event_database,
        [
            plan(1),
            WorkDecision(kind="invoke", step_key="report", invocation=request(command="request")),
            wait().model_copy(update={"step_key": "report"}),
            WorkDecision(kind="invoke", step_key="report", invocation=request(command="too-early")),
            plan(2),
            WorkDecision(kind="invoke", step_key="report", invocation=request(command="planned")),
        ],
    )
    work_id = "event-requires-replanning"
    work.submit(P, frame(command_id=work_id, planning_required=True).request)
    for _ in range(3):
        current = work.tick(P, work_id)
    expectation = expected(current)
    events.register(P, work_id, expectation, expected_version=current.version)
    delivered = events.ingest(P, response("plan-response", expectation)).frame
    assert delivered.plan_needs_revision and len(delivered.plan_history) == 1
    assert delivered.model_calls == 3 and delivered.tool_calls == 1
    rejected = work.tick(P, work_id)
    assert rejected.model_calls == 4 and rejected.tool_calls == 1 and len(state["calls"]) == 1
    assert "Persist a current small plan" in rejected.messages[-1]
    revised = work.tick(P, work_id)
    assert not revised.plan_needs_revision and len(revised.plan_history) == 2
    performed = work.tick(P, work_id)
    assert performed.model_calls == 6 and performed.tool_calls == 2
    assert len(state["calls"]) == 2 and performed.request == delivered.request


def test_recipient_scoped_dm_requires_confirmed_conversation_and_membership(event_database):
    _, state, binding = setup("write")
    ref = ToolRef(tool_id="slack.dm.post", version=1)
    state["connection"] = state["connection"].model_copy(update={"connection_id": "slack"})
    state["grant"] = state["grant"].model_copy(
        update={"tool": ref, "connection_id": "slack", "resource_ids": frozenset({"UROHAN"})}
    )
    state["resources"] = (
        ToolResource(
            connection_id="slack",
            resource_id="UROHAN",
            role="target",
            label=AccessLabel(tenant_id=P.tenant_id),
        ),
    )
    record = SlackDmRecord(
        resource_id="UROHAN",
        conversation_id="D123",
        actor_id="UACTOR",
        member_ids=("UACTOR", "UROHAN"),
        native_id="100.1",
        content_json=canonical_json({"channel": "D123", "ts": "100.1"}),
        complete=True,
    )
    binding = replace(
        binding,
        ref=ref,
        connection_id="slack",
        output_type=SlackDmRecord,
        invoke=lambda c, a: record,
    )
    work = WorkService(
        PostgresWorkStore(event_database),
        WorkRunner(
            dispatcher(state, binding, PostgresActionExecutor(event_database)),
            Script(
                [
                    WorkDecision(
                        kind="invoke",
                        invocation=request('{"resource_id":"UROHAN","count":1}').model_copy(
                            update={"tool": ref}
                        ),
                    ),
                    wait(),
                ]
            ),
            clock=FrozenClock(NOW),
        ),
        authorize=lambda p, r: True,
        authorize_input=lambda p, i: True,
    )
    req = frame(
        command_id="dm-expectation",
        planning_required=False,
        tools=(ref,),
        checks=(frame().request.checks[0].model_copy(update={"tool": ref}),),
    ).request
    work.submit(P, req)
    work.tick(P, req.command_id)
    current = work.tick(P, req.command_id)
    events = WorkEventService(
        work,
        authorize_event=lambda p, e: True,
        authorize_expectation=lambda p, f, e: True,
    )
    expectation = expected(
        current,
        connection_id="slack",
        conversation_id="D123",
        expected_actor_ids=frozenset({"UROHAN"}),
    )
    for change in ({"conversation_id": "DOTHER"}, {"expected_actor_ids": frozenset({"UOTHER"})}):
        with pytest.raises(WorkConflict, match="confirmed provider output"):
            events.register(
                P,
                req.command_id,
                expectation.model_copy(update=change),
                expected_version=current.version,
            )
    events.register(P, req.command_id, expectation, expected_version=current.version)
    assert (
        events.ingest(P, response("actual-slack-dm-event", expectation, actor_id="UROHAN")).status
        == "delivered"
    )


def test_finite_followup_native_worker_late_report_new_request_and_completion(event_database):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-worker")})

    def plan(version):
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason="Inspect current progress and respond within the mandate",
                steps=(WorkPlanStep(key="report", action="Obtain and verify the current report"),),
                completion_keys=("current-report",),
            ),
        )

    work, events, state = event_service(
        event_database,
        [
            plan(1),
            WorkDecision(kind="invoke", step_key="report", invocation=request(command="request")),
            wait().model_copy(update={"step_key": "report"}),
        ],
    )
    state["grant"] = state["grant"].model_copy(update={"principal_id": principal.principal_id})
    req = frame(
        command_id="followup-complete",
        planning_required=True,
        max_model_calls=12,
        checks=(
            CompletionCheck(
                key="current-report",
                description="Verify current report",
                tool=REF,
                pointer="/content_json",
                equals_json=json.dumps(canonical_json({"revision": "R3"})),
            ),
        ),
    ).request
    work.submit(principal, req)
    polls = []

    def before_poll(limit):
        polls.append(limit)
        events.wake_due(principal, limit=limit)

    worker = WorkWorker(
        work,
        principal=lambda t, a: principal if a == principal.principal_id else None,
        before_poll=before_poll,
    )
    assert polls == []  # Construction does not schedule or execute anything.
    # This module intentionally retains other principals' fixtures; this worker cannot run them.
    worker.run_once(limit=100)
    worker.run_once(limit=100)
    current = worker.run_once(limit=100)[0]
    original = expected(current, follow_up_at=(NOW + timedelta(minutes=1),))
    events.register(principal, req.command_id, original, expected_version=current.version)
    assert events.wake_due(principal) == () and len(state["calls"]) == 1
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=1, seconds=1))
    due = events.wake_due(principal)[0]
    assert due.status == "queued" and due.model_calls == 3 and due.tool_calls == 1
    assert due.plan_needs_revision and len(due.plan_history) == 1
    assert due.inputs == () and due.request == req and "follow-up due" in due.messages[-2]
    with event_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.external_expectations WHERE expectation_id=%s",
            (original.expectation_id,),
        ).fetchone() == ("open",)
    late = response("report-during-followup", original, in_reply_to_id=None)
    assert events.ingest(principal, late).status == "pending"
    work.runner.model = Script(
        [
            plan(2),
            WorkDecision(
                kind="invoke",
                step_key="report",
                invocation=request(
                    canonical_json(
                        {
                            "resource_id": "F-1",
                            "count": 2,
                            "thread_ts": original.thread_id,
                        }
                    ),
                    "followup",
                ),
            ),
            wait("followup-response").model_copy(update={"step_key": "report"}),
            plan(3),
            WorkDecision(
                kind="invoke",
                step_key="report",
                invocation=request('{"resource_id":"F-1","count":3}', "verify-current"),
            ),
            WorkDecision(kind="complete", evidence_commands=("verify-current",)),
        ]
    )
    worker.run_once(limit=100)
    worker.run_once(limit=100)
    current = worker.run_once(limit=100)[0]
    next_expectation = expected(
        current,
        expectation_id="followup-confirmed-request",
        thread_id=original.thread_id,
    )
    events.register(principal, req.command_id, next_expectation, expected_version=current.version)
    replayed = events.retry_pending(principal)
    assert len(replayed) == 1 and replayed[0].status == "delivered"
    state["artifact"] = json.loads(replayed[0].frame.inputs[-1].content_json)["revision"]
    worker.run_once(limit=100)
    worker.run_once(limit=100)
    completed = worker.run_once(limit=100)[0]
    assert completed.status == "completed" and completed.model_calls == 9
    assert len(completed.plan_history) == 3
    assert completed.tool_calls == 3 and completed.request == req
    assert len(state["calls"]) == 3 and len(completed.inputs) == 1
    assert events.wake_due(principal) == ()
    assert events.replay(principal, late.connection_id, late.native_event_id).frame == completed


def test_followup_duplicate_concurrent_restart_and_atomic_failure(event_database, monkeypatch):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-once")})
    work, events, state, expectation = waiting(
        event_database,
        "followup-once",
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=1),),
    )
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=2))
    original_write = work.store._write

    def crash(*args, **kwargs):
        original_write(*args, **kwargs)
        raise RuntimeError("followup crash before settlement")

    monkeypatch.setattr(work.store, "_write", crash)
    with pytest.raises(RuntimeError, match="followup crash"):
        events.wake_due(principal)
    assert work.store.read(principal, "followup-once").status == "waiting"
    with event_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.external_followups WHERE expectation_id=%s",
            (expectation.expectation_id,),
        ).fetchone() == ("pending",)
    monkeypatch.setattr(work.store, "_write", original_write)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: events.wake_due(principal), range(4)))
    assert sum(len(result) for result in results) == 1
    restarted = WorkEventService(
        work,
        authorize_event=lambda p, e: True,
        authorize_expectation=lambda p, f, e: True,
    )
    assert restarted.wake_due(principal) == ()
    with event_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_events WHERE work_id='followup-once' "
            "AND event='followup_due'"
        ).fetchone() == (1,)
    assert len(state["calls"]) == 1


def test_internal_read_fault_preserves_due_followup_and_worker_recovers_after_resolver_correction(
    event_database,
):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-read-fault")})
    work_id = "followup-read-fault"
    work, events, state, expectation = waiting(
        event_database,
        work_id,
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=1),),
        request_changes={
            "checks": (
                CompletionCheck(
                    key="finding",
                    description="Read the exact controlled resource",
                    tool=REF,
                    pointer="/resource_id",
                    equals_json='"F-1"',
                ),
            ),
        },
    )
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=2))
    saved = work.store.read(principal, work_id)
    original_model = work.runner.model

    def broken_resolver():
        raise KeyError("native resolver fault")

    state["resolve_hook"] = broken_resolver
    with pytest.raises(KeyError, match="native resolver fault"):
        events.wake_due(principal)
    assert work.store.read(principal, work_id) == saved
    with event_database() as conn:
        assert conn.execute(
            "SELECT status,reason FROM tool_execution.external_followups WHERE expectation_id=%s",
            (expectation.expectation_id,),
        ).fetchone() == ("pending", None)
    assert len(original_model.contexts) == 2 and len(state["calls"]) == 1
    state["resolve_hook"] = None
    (queued,) = events.wake_due(principal)
    assert queued.status == "queued" and queued.request == saved.request
    assert queued.model_calls == saved.model_calls and queued.tool_calls == saved.tool_calls
    worker = WorkWorker(
        work,
        principal=lambda tenant, actor: principal if actor == principal.principal_id else None,
    )
    state["resolve_hook"] = broken_resolver
    with pytest.raises(KeyError, match="native resolver fault"):
        worker.run_once(limit=100)
    assert work.store.read(principal, work_id) == queued
    assert len(original_model.contexts) == 2 and len(state["calls"]) == 1
    state["resolve_hook"] = None
    corrected_model = Script([WorkDecision(kind="complete", evidence_commands=("request",))])
    work.runner.model = corrected_model
    (completed,) = worker.run_once(limit=100)
    assert completed.status == "completed" and completed.request == saved.request
    assert completed.model_calls == saved.model_calls + 1 and completed.tool_calls == 1
    assert len(corrected_model.contexts) == 1 and len(state["calls"]) == 1
    assert events.wake_due(principal) == ()
    with event_database() as conn:
        assert conn.execute(
            "SELECT status,reason FROM tool_execution.external_followups WHERE expectation_id=%s",
            (expectation.expectation_id,),
        ).fetchone() == ("woken", "due")


@pytest.mark.parametrize("condition", ["cancelled", "expired", "revoked", "pending"])
def test_followup_never_resumes_stopped_or_unresolved_work(event_database, condition):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-" + condition)})
    work_id = "stopped-followup-" + condition
    work, events, state, _ = waiting(
        event_database,
        work_id,
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=1),),
    )
    current = work.read(principal, work_id)
    if condition == "cancelled":
        work.control(
            principal, work_id, command_id="cancel", expected_version=current.version, kind="cancel"
        )
    elif condition == "revoked":
        state["admission"] = False
    elif condition == "pending":
        work.control(
            principal,
            work_id,
            command_id="steer",
            expected_version=current.version,
            kind="steer",
            message="Use the current thread",
        )
        lease = work.store.claim(principal, work_id, NOW, timedelta(minutes=5))
        lease = work.store.save(
            principal, lease, work.runner.reserve_model(principal, lease.frame), "reserved", NOW
        )
        work.runner.model = Script(
            [WorkDecision(kind="invoke", invocation=request(command="not-yet-dispatched"))]
        )
        work.store.save(
            principal, lease, work.runner.decide(principal, lease.frame), "decided", NOW
        )
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=11 if condition == "expired" else 2))
    before = work.store.read(principal, work_id)
    assert events.wake_due(principal) == ()
    after = work.store.read(principal, work_id)
    assert after.model_calls == before.model_calls and after.tool_calls == before.tool_calls
    assert len(state["calls"]) == 1
    if condition != "expired":
        assert after.status == before.status and after.pending == before.pending


@pytest.mark.parametrize("limits", [{"max_model_calls": 2}, {"max_tool_calls": 1}])
def test_followup_exhaustion_stops_before_any_new_contact(event_database, limits):
    label = next(iter(limits))
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-" + label)})
    work_id = "exhausted-followup-" + label
    work, events, state, _ = waiting(
        event_database,
        work_id,
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=1),),
        request_changes=limits,
    )
    original = work.read(principal, work_id)
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=2))
    due = events.wake_due(principal)[0]
    assert due.status == "needs_attention" and due.request == original.request
    assert due.model_calls == original.model_calls and due.tool_calls == original.tool_calls
    assert work.tick(principal, work_id).status == "needs_attention" and len(state["calls"]) == 1


def test_followup_requires_explicit_finite_host_schedule(event_database):
    from pydantic import ValidationError

    work, events, state, expectation = waiting(event_database, "no-implied-followup")
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=2))
    assert events.wake_due(P) == ()
    assert work.read(P, "no-implied-followup").status == "waiting" and len(state["calls"]) == 1
    for schedule in (
        (NOW.replace(tzinfo=None),),
        (expectation.expires_at,),
        (NOW + timedelta(minutes=2), NOW + timedelta(minutes=1)),
        (NOW + timedelta(minutes=1),) * 2,
        tuple(NOW + timedelta(seconds=i) for i in range(7)),
    ):
        with pytest.raises(ValidationError):
            ExternalExpectation.model_validate(
                {**expectation.model_dump(), "follow_up_at": schedule}
            )


def test_followup_policy_and_zero_allowance_cannot_be_bypassed(event_database):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-policy")})
    work, _, _, expectation = waiting(event_database, "ping-only", principal=principal)
    events = WorkEventService(
        work,
        authorize_event=lambda p, e: True,
        authorize_expectation=lambda p, f, e: not e.follow_up_at,
    )
    current = work.read(principal, "ping-only")
    with pytest.raises(PermissionError, match="host admission"):
        events.register(
            principal,
            "ping-only",
            expectation.model_copy(
                update={
                    "expectation_id": "unauthorized-chasing",
                    "follow_up_at": (NOW + timedelta(minutes=1),),
                }
            ),
            expected_version=current.version,
        )
    with event_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.external_followups WHERE principal_id=%s",
            (str(principal.principal_id),),
        ).fetchone() == (0,)

    zero = P.model_copy(update={"principal_id": PrincipalId("followup-zero")})
    work, events, state = event_service(event_database)
    state["grant"] = state["grant"].model_copy(update={"principal_id": zero.principal_id})
    req = frame(command_id="zero-contact-work", max_model_calls=0, max_tool_calls=0).request
    work.submit(zero, req)

    def before_poll(limit):
        assert events.wake_due(zero, limit=limit) == ()

    worker = WorkWorker(
        work,
        principal=lambda t, a: zero if a == zero.principal_id else None,
        before_poll=before_poll,
    )
    stopped = worker.run_once(limit=100)[0]
    assert stopped.status == "needs_attention" and stopped.model_calls == stopped.tool_calls == 0
    assert stopped.request == req and not state["calls"] and not work.runner.model.contexts


def test_deferred_followup_does_not_starve_later_eligible_work_at_poll_limit(event_database):
    principal = P.model_copy(update={"principal_id": PrincipalId("followup-fair-poll")})
    work, events, state, _ = waiting(
        event_database,
        "deferred-first",
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=1),),
    )
    first = work.read(principal, "deferred-first")
    first = work.control(
        principal,
        "deferred-first",
        command_id="steer",
        expected_version=first.version,
        kind="steer",
        message="Inspect the pending work before another follow-up",
    )
    other_work, _, other_state, _ = waiting(
        event_database,
        "eligible-second",
        principal=principal,
        follow_up_at=(NOW + timedelta(minutes=2),),
    )
    work.runner.clock = FrozenClock(NOW + timedelta(minutes=3))
    due = events.wake_due(principal, limit=1)
    assert len(due) == 1 and due[0].request.command_id == "eligible-second"
    assert other_work.read(principal, "eligible-second").status == "queued"
    assert work.read(principal, "deferred-first") == first
    assert len(state["calls"]) == len(other_state["calls"]) == 1


def test_wrong_human_wait_corrects_to_provider_wait_and_completes_with_original_limits(
    event_database,
):
    """A misclassified Slack response wait receives native correction, never relaxed admission."""
    work_id = "provider-wait-reason-correction"

    def plan(version):
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason="Obtain and verify the current provider response",
                steps=(WorkPlanStep(key="review", action="Request and inspect provider evidence"),),
                completion_keys=("current-response",),
            ),
        )

    mistaken_wait = WorkWait(
        key="reviewer-response",
        reason="human_decision",
        question="Await the Slack reviewer's current R3 response",
        expires_at=NOW + timedelta(minutes=10),
    )
    work, events, state = event_service(
        event_database,
        [
            plan(1),
            WorkDecision(kind="invoke", step_key="review", invocation=request(command="request")),
            WorkDecision(kind="wait", step_key="review", wait=mistaken_wait),
        ],
    )
    original = frame(
        command_id=work_id,
        planning_required=True,
        max_model_calls=8,
        checks=(
            CompletionCheck(
                key="current-response",
                description="Verify the response's actual current revision",
                tool=REF,
                pointer="/content_json",
                equals_json=json.dumps(canonical_json({"revision": "R3"})),
            ),
        ),
    ).request
    work.submit(P, original)
    for _ in range(3):
        mistaken = work.tick(P, work_id)
    assert mistaken.status == "waiting" and mistaken.wait.reason == "human_decision"
    expectation = expected(mistaken)
    with pytest.raises(WorkConflict, match="exact current unexpired external wait"):
        events.register(P, work_id, expectation, expected_version=mistaken.version)
    assert work.read(P, work_id) == mistaken
    assert mistaken.model_calls == 3 and mistaken.tool_calls == 1

    feedback = (
        "The Slack reviewer's response must arrive through verified provider capture. "
        "Revise the plan and wait with reason=external_event; human_decision is only for "
        "a decision from the authenticated requester. Preserve the current outcome and limits."
    )
    corrected = work.control_intent(
        P, work_id, command_id="correct-provider-wait", kind="steer", message=feedback
    )
    assert corrected.status == "queued" and corrected.plan_needs_revision
    assert corrected.request == original and corrected.model_calls == 3
    assert (
        work.control_intent(
            P, work_id, command_id="correct-provider-wait", kind="steer", message=feedback
        )
        == corrected
    )
    work.runner.model = Script(
        [
            plan(2),
            WorkDecision(
                kind="wait",
                step_key="review",
                wait=mistaken_wait.model_copy(update={"reason": "external_event"}),
            ),
            plan(3),
            WorkDecision(
                kind="invoke",
                step_key="review",
                invocation=request('{"resource_id":"F-1","count":3}', "verify-response"),
            ),
            WorkDecision(kind="complete", evidence_commands=("verify-response",)),
        ]
    )
    work.tick(P, work_id)
    waiting_for_provider = work.tick(P, work_id)
    assert waiting_for_provider.wait.reason == "external_event"
    assert len(waiting_for_provider.plan_history) == 2 and waiting_for_provider.model_calls == 5
    # Requester prose cannot impersonate the provider response even after explicit correction.
    with pytest.raises(WorkConflict, match="active human decision"):
        work.control_intent(
            P, work_id, command_id="not-a-provider-response", kind="reply", message="R3 is ready"
        )
    with pytest.raises(WorkConflict, match="unexpired human decision wait"):
        work.control(
            P,
            work_id,
            command_id="direct-requester-is-not-provider",
            expected_version=waiting_for_provider.version,
            kind="reply",
            message="R3 is ready",
            wait_key=waiting_for_provider.wait.key,
        )
    assert work.read(P, work_id) == waiting_for_provider
    expectation = expected(waiting_for_provider)
    events.register(P, work_id, expectation, expected_version=waiting_for_provider.version)
    received = events.ingest(P, response("corrected-provider-wait-response", expectation)).frame
    assert received.status == "queued" and received.plan_needs_revision
    assert received.model_calls == 5 and received.tool_calls == 1
    state["artifact"] = json.loads(received.inputs[-1].content_json)["revision"]
    work.tick(P, work_id)
    work.tick(P, work_id)
    completed = work.tick(P, work_id)
    assert completed.status == "completed" and completed.request == original
    assert completed.model_calls == 8 and completed.tool_calls == 2
    assert len(completed.plan_history) == 3 and len(state["calls"]) == 2


@pytest.mark.parametrize("settled_status", ["consumed", "closed"])
def test_settled_expectation_replay_cannot_register_reused_current_wait_and_corrects(
    event_database, settled_status
):
    work_id = "settled-expectation-" + settled_status
    version = 0

    def next_plan():
        nonlocal version
        version += 1
        return WorkDecision(
            kind="plan",
            plan=WorkPlan(
                version=version,
                reason="Obtain current provider evidence with distinct wait identity",
                steps=(WorkPlanStep(key="report", action="Request and verify the current report"),),
                completion_keys=("current-report",),
            ),
        )

    def external_wait(key):
        return wait(key).model_copy(update={"step_key": "report"})

    work, events, state = event_service(
        event_database,
        [
            next_plan(),
            WorkDecision(kind="invoke", step_key="report", invocation=request(command="request")),
            external_wait("maintain"),
        ],
    )
    original = frame(
        command_id=work_id,
        planning_required=True,
        max_model_calls=11 if settled_status == "consumed" else 13,
        checks=(
            CompletionCheck(
                key="current-report",
                description="Verify current report",
                tool=REF,
                pointer="/content_json",
                equals_json=json.dumps(canonical_json({"revision": "R3"})),
            ),
        ),
    ).request
    work.submit(P, original)

    def advance(decisions):
        work.runner.model = Script(decisions)
        for _ in decisions:
            result = work.tick(P, work_id)
            assert result.status != "needs_attention", result.messages
        return result

    for _ in range(3):
        initial_wait = work.tick(P, work_id)
    old = expected(initial_wait)
    events.register(P, work_id, old, expected_version=initial_wait.version)
    if settled_status == "closed":
        work.control_intent(
            P,
            work_id,
            command_id="different-wait",
            kind="steer",
            message="Wait for the replacement provider response using its own identity.",
        )
        advance([next_plan(), external_wait("different-response")])
    first_response = response("old-event-" + settled_status, old, "R2")
    delivered = events.ingest(P, first_response)
    assert delivered.status == ("delivered" if settled_status == "consumed" else "ignored")
    with event_database() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.external_expectations WHERE expectation_id=%s",
            (old.expectation_id,),
        ).fetchone() == (settled_status,)
    if settled_status == "closed":
        work.control_intent(
            P,
            work_id,
            command_id="reuse-old-wait",
            kind="steer",
            message="Inspect the latest response and continue the original bounded request.",
        )
    reused_wait = advance([next_plan(), external_wait("maintain")])
    # A lost registration response still recovers the original receipt under current access.
    assert events.register(P, work_id, old, expected_version=initial_wait.version) == old
    with pytest.raises(WorkConflict, match="Use a fresh wait/expectation identity"):
        events.register(P, work_id, old, expected_version=reused_wait.version)
    assert work.read(P, work_id) == reused_wait

    work.control_intent(
        P,
        work_id,
        command_id="fresh-response-identity",
        kind="steer",
        message="The old expectation is settled. Replan, use a fresh wait and expectation "
        "identity, and obtain the current report within the original allowance.",
    )
    fresh_wait = advance(
        [
            next_plan(),
            WorkDecision(
                kind="invoke",
                step_key="report",
                invocation=request(
                    canonical_json(
                        {
                            "resource_id": "F-1",
                            "count": 2,
                            "thread_ts": old.thread_id,
                        }
                    ),
                    "corrected-request",
                ),
            ),
            external_wait("fresh-report-response"),
        ]
    )
    fresh = expected(
        fresh_wait,
        expectation_id=work_id + "-fresh",
        thread_id=old.thread_id,
    )
    events.register(P, work_id, fresh, expected_version=fresh_wait.version)
    current_event = response("fresh-event-" + settled_status, fresh)
    received = events.ingest(P, current_event).frame
    state["artifact"] = json.loads(received.inputs[-1].content_json)["revision"]
    completed = advance(
        [
            next_plan(),
            WorkDecision(
                kind="invoke",
                step_key="report",
                invocation=request('{"resource_id":"F-1","count":3}', "verify-current"),
            ),
            WorkDecision(kind="complete", evidence_commands=("verify-current",)),
        ]
    )
    assert completed.status == "completed" and completed.request == original
    assert completed.model_calls == original.max_model_calls and completed.tool_calls == 3
    assert len(state["calls"]) == 3
    assert events.ingest(P, current_event).frame == completed
    assert events.register(P, work_id, old, expected_version=initial_wait.version) == old
