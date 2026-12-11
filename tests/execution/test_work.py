from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from fyralis.execution import PostgresWorkStore, WorkConflict, WorkRunner, WorkService
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresActionExecutor
from fyralis.tools.reconciliation import confirmed_readback
from tests.execution.test_runner import Script, frame
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, P, request, setup


@pytest.fixture(scope="module")
def work_database(action_database):
    from pathlib import Path

    with action_database() as conn:
        conn.execute(Path("migrations/tool_execution/002_work.sql").read_text())
    return action_database


def service(connect, decisions, *, effect="read", clock=None, admission=lambda p, r: True):
    _, state, binding = setup(effect)
    model = Script(decisions)
    d = dispatcher(state, binding, PostgresActionExecutor(connect))
    runner = WorkRunner(d, model, clock=clock or FrozenClock(NOW))
    return WorkService(PostgresWorkStore(connect), runner, authorize=admission), state, model


def test_submit_concurrently_replay_conflict_and_requester_isolation(work_database):
    svc, _, _ = service(work_database, [])
    req = frame(command_id="concurrent-work").request
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: svc.submit(P, req), range(4)))
    assert {r.version for r in receipts} == {1}
    with pytest.raises(WorkConflict):
        svc.submit(P, req.model_copy(update={"outcome": "a different outcome"}))
    from fyralis.foundation import PrincipalId

    with pytest.raises(KeyError):
        svc.read(P.model_copy(update={"principal_id": PrincipalId("other")}), req.command_id)


def test_native_wait_reply_restart_and_completion(work_database):
    from fyralis.execution import WorkDecision, WorkWait

    svc, state, _ = service(
        work_database,
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Name the reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
        ],
    )
    req = frame(command_id="waiting-work").request
    svc.submit(P, req)
    first = svc.tick(P, req.command_id)
    assert first.tool_calls == 1 and first.results[0].status == "completed"
    waiting = svc.tick(P, req.command_id)
    assert waiting.status == "waiting"
    with pytest.raises(WorkConflict):
        svc.control(
            P,
            req.command_id,
            command_id="wrong",
            expected_version=waiting.version,
            kind="reply",
            wait_key="wrong",
            message="Auditor",
        )
    resumed = svc.control(
        P,
        req.command_id,
        command_id="reply",
        expected_version=waiting.version,
        kind="reply",
        wait_key="review",
        message="Named reviewer from requester",
    )
    # Same control request after a lost response cannot append a duplicate event.
    assert (
        svc.control(
            P,
            req.command_id,
            command_id="reply",
            expected_version=waiting.version,
            kind="reply",
            wait_key="review",
            message="Named reviewer from requester",
        )
        == resumed
    )
    restarted, _, _ = service(
        work_database, [WorkDecision(kind="complete", evidence_commands=("read",))]
    )
    result = restarted.tick(P, req.command_id)
    assert result.status == "completed" and result.model_calls == 3 and len(state["calls"]) == 1


def test_invalid_live_decision_shape_corrects_through_native_work_without_reset(work_database):
    from fyralis.execution import WorkDecision

    svc, state, _ = service(work_database, [])

    class Model:
        calls = 0

        def next(self, context):
            self.calls += 1
            if self.calls == 1:
                return WorkDecision(kind="invoke", invocation=request(), evidence_commands=("bad",))
            if self.calls == 2:
                assert "Invalid work decision" in context.frame.messages[-1]
                assert context.frame.model_calls == 2 and not context.frame.results
                return WorkDecision(
                    kind="invoke",
                    invocation=request('{"resource_id":"F-1","count":2}', command="corrected"),
                )
            return WorkDecision(kind="complete", evidence_commands=("corrected",))

    model = Model()
    svc.runner.model = model
    req = frame(command_id="decision-correction", max_model_calls=3).request
    svc.submit(P, req)
    rejected = svc.tick(P, req.command_id)
    assert rejected.model_calls == 1 and rejected.tool_calls == 0 and not state["calls"]
    assert rejected.phase == "idle" and rejected.status == "running"
    svc.tick(P, req.command_id)
    completed = svc.tick(P, req.command_id)
    assert completed.status == "completed" and completed.model_calls == 3
    assert completed.tool_calls == 1 and len(state["calls"]) == 1


def test_repeated_command_stops_and_same_work_resumes_from_saved_result(work_database):
    from fyralis.execution import WorkDecision

    invoke = WorkDecision(
        kind="invoke",
        invocation=request('{"resource_id":"F-1","count":2}', command="read-once"),
    )
    svc, tool_state, model = service(
        work_database,
        [invoke, invoke, invoke, WorkDecision(kind="complete", evidence_commands=("read-once",))],
    )
    req = frame(command_id="repeated-command-recovery").request
    svc.submit(P, req)
    first = svc.tick(P, req.command_id)
    assert first.tool_calls == 1 and len(first.results) == 1
    feedback = svc.tick(P, req.command_id)
    assert feedback.status == "running" and first.results[0].command_id in feedback.messages[-1]
    stopped = svc.tick(P, req.command_id)
    assert stopped.status == "needs_attention" and stopped.phase == "idle"
    assert stopped.tool_calls == 1 and stopped.results == first.results
    assert svc.tick(P, req.command_id) == stopped and len(model.contexts) == 3
    svc.control_response(
        P,
        req.command_id,
        kind="resume",
        command_id="resume-after-repeated-command",
        expected_version=stopped.version,
    )
    complete = svc.tick(P, req.command_id)
    assert complete.status == "completed" and complete.completion_commands == (
        first.results[0].command_id,
    )
    assert len(tool_state["calls"]) == 1 and complete.model_calls == 4


def test_work_scope_filters_discovery_and_corrects_out_of_scope_write(work_database):
    from fyralis.execution import WorkDecision

    svc, state, model = service(
        work_database,
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"public","count":2}', command="outside"),
            ),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="inside"),
            ),
            WorkDecision(kind="complete", evidence_commands=("inside",)),
        ],
        effect="write",
    )
    req = frame(command_id="per-work-scope", resource_ids=frozenset({"F-1"})).request
    svc.submit(P, req)
    rejected = svc.tick(P, req.command_id)
    assert rejected.results[0].feedback.code == "work_scope_denied" and not state["calls"]
    assert model.contexts[0].tools[0].resource_ids == ("F-1",)
    svc.tick(P, req.command_id)
    completed = svc.tick(P, req.command_id)
    assert completed.status == "completed" and len(state["calls"]) == 1


def test_lost_worker_reservation_preserves_charge_and_requires_resume(work_database):
    svc, _, model = service(work_database, [])
    req = frame(command_id="lost-model").request
    svc.submit(P, req)
    lease = svc.store.claim(P, req.command_id, NOW, timedelta(seconds=2))
    reserved = svc.runner.reserve_model(P, lease.frame)
    lease = svc.store.save(P, lease, reserved, "model_reserved", NOW)
    assert (
        svc.store.claim(P, req.command_id, NOW + timedelta(seconds=1), timedelta(seconds=2)) is None
    )
    assert (
        svc.store.claim(P, req.command_id, NOW + timedelta(seconds=3), timedelta(seconds=2)) is None
    )
    saved = svc.read(P, req.command_id)
    assert saved.status == "needs_attention" and saved.model_calls == 1 and not model.contexts
    resumed = svc.control(
        P,
        req.command_id,
        command_id="resume",
        expected_version=saved.version,
        kind="resume",
        message="Continue with the remaining allowance",
    )
    assert resumed.model_calls == 1 and resumed.phase == "idle"
    with pytest.raises(WorkConflict):
        svc.store.save(P, lease, reserved, "late", NOW + timedelta(seconds=3))


def test_cancel_fences_worker_and_prevents_next_contact(work_database):
    from fyralis.execution import WorkDecision

    svc, state, _ = service(
        work_database, [WorkDecision(kind="invoke", invocation=request())], effect="write"
    )
    req = frame(command_id="cancel-work").request
    svc.submit(P, req)
    lease = svc.store.claim(P, req.command_id, NOW, timedelta(minutes=1))
    reserved = svc.runner.reserve_model(P, lease.frame)
    lease = svc.store.save(P, lease, reserved, "model_reserved", NOW)
    decided = svc.runner.decide(P, lease.frame)
    lease = svc.store.save(P, lease, decided, "decided", NOW)
    cancelled = svc.control(
        P, req.command_id, command_id="cancel", expected_version=lease.frame.version, kind="cancel"
    )
    assert cancelled.status == "cancelled" and cancelled.pending is not None
    assert svc.tick(P, req.command_id).status == "cancelled" and not state["calls"]
    with pytest.raises(WorkConflict):
        svc.store.assert_lease(P, req.command_id, lease.fence, NOW)


def test_uncertain_write_restart_reconciles_same_command_without_repost(work_database):
    from dataclasses import replace

    from fyralis.execution import WorkDecision
    from tests.tools.test_dispatch import Output

    _, state, binding = setup("write")
    remote = {}

    def lost(ctx, args):
        remote[ctx.command_id] = Output(text="F-1:2")
        state["calls"].append(ctx.command_id)
        raise TimeoutError("lost")

    binding = replace(
        binding, invoke=lost, reconcile=confirmed_readback(lambda c, a: remote.get(c.command_id))
    )
    d = dispatcher(state, binding, PostgresActionExecutor(work_database))
    model = Script(
        [
            WorkDecision(kind="invoke", invocation=request(command="post")),
            WorkDecision(kind="complete", evidence_commands=("post",)),
        ]
    )
    svc = WorkService(
        PostgresWorkStore(work_database),
        WorkRunner(d, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: True,
    )
    req = frame(command_id="lost-action").request
    svc.submit(P, req)
    uncertain = svc.tick(P, req.command_id)
    assert uncertain.status == "needs_attention" and uncertain.pending is not None
    svc.control(
        P, req.command_id, command_id="resume", expected_version=uncertain.version, kind="resume"
    )
    recovered = svc.tick(P, req.command_id)
    assert recovered.results[0].status == "completed" and recovered.tool_calls == 1
    assert svc.tick(P, req.command_id).status == "completed" and len(state["calls"]) == 1


def test_write_response_after_lease_expiry_keeps_one_effect_and_current_work_receipt(work_database):
    from dataclasses import replace
    from threading import Event

    from fyralis.execution import WorkDecision
    from fyralis.execution.runner import operation_id
    from fyralis.product.work import ProductWorkHttpApp
    from tests.execution.test_work_authority import http
    from tests.tools.test_dispatch import Output

    _, remote, binding = setup("write")
    accepted, release_response = Event(), Event()
    effects = {}
    clock = FrozenClock(NOW)

    def invoke(context, _):
        context.check_dispatch()
        remote["calls"].append(context.command_id)
        effects[context.command_id] = Output(text="F-1:2")
        accepted.set()
        assert release_response.wait(10), "The replacement worker did not reach reconciliation"
        return effects[context.command_id]

    binding = replace(
        binding,
        invoke=invoke,
        reconcile=confirmed_readback(lambda context, _: effects.get(context.command_id)),
    )
    executor = PostgresActionExecutor(work_database)
    req = frame(command_id="late-write-callback", max_model_calls=2, max_tool_calls=1).request
    action = request('{"resource_id":"F-1","count":2}', command="write-once")
    intent = operation_id(req.command_id, action.command_id)

    def worker(decisions):
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(dispatcher(remote, binding, executor), Script(decisions), clock=clock),
            authorize=lambda *_: True,
        )

    older = worker([WorkDecision(kind="invoke", invocation=action)])
    newer = worker([WorkDecision(kind="complete", evidence_commands=(action.command_id,))])
    original = "/work/" + req.command_id
    app = ProductWorkHttpApp(newer, authenticate=lambda _: P)
    assert http(app, "POST", "/work", req.model_dump(mode="json"))[0] == 202
    with ThreadPoolExecutor(max_workers=1) as pool:
        late = pool.submit(older.tick, P, req.command_id)
        try:
            assert accepted.wait(5), "The first worker never reached the provider"
            assert executor.dispatch_state(P, intent) == "submitted"
            clock._instant += older.lease_duration + timedelta(seconds=1)
            uncertain = newer.tick(P, req.command_id)
            assert uncertain.status == "needs_attention" and uncertain.pending.command_id == intent
            newer.control(
                P,
                req.command_id,
                command_id="resume-original",
                expected_version=uncertain.version,
                kind="resume",
            )
            reconciled = newer.tick(P, req.command_id)
            assert reconciled.results[-1].command_id == intent
            assert executor.dispatch_state(P, intent) == "confirmed"
            finished = newer.tick(P, req.command_id)
            assert finished.status == "completed"
        finally:
            release_response.set()
        assert late.result(timeout=5) == finished
    status, response = http(app, "GET", original)
    assert status == 200 and response["work"]["completion_commands"] == [intent]
    assert response["work"]["model_calls"] == 2 and response["work"]["tool_calls"] == 1
    assert remote["calls"] == [intent]


def test_same_local_command_in_two_works_has_distinct_action_identity(work_database):
    from fyralis.execution import WorkDecision

    svc, state, _ = service(
        work_database,
        [
            WorkDecision(kind="invoke", invocation=request(command="same")),
            WorkDecision(kind="invoke", invocation=request(command="same")),
        ],
        effect="write",
    )
    for name in ("work-one", "work-two"):
        svc.submit(P, frame(command_id=name).request)
        assert svc.tick(P, name).results[0].status == "completed"
    assert len(set(state["calls"])) == 2


def test_saved_results_recheck_current_tool_and_native_resource_visibility(work_database):
    from fyralis.execution import WorkDecision
    from fyralis.foundation import AccessLabel
    from fyralis.tools import ToolResource

    svc, state, _ = service(work_database, [WorkDecision(kind="invoke", invocation=request())])
    svc.submit(P, frame(command_id="visibility-work").request)
    completed_step = svc.tick(P, "visibility-work")
    assert completed_step.invocations and completed_step.results[0].status == "completed"
    state["grant"] = state["grant"].model_copy(update={"revoked": True})
    with pytest.raises(PermissionError):
        svc.read(P, "visibility-work")
    state["grant"] = state["grant"].model_copy(update={"revoked": False})
    state["resources"] = (
        ToolResource(
            connection_id="jira",
            resource_id="F-1",
            role="input",
            label=AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"finance"})),
        ),
    )
    with pytest.raises(PermissionError):
        svc.read(P, "visibility-work")


@pytest.mark.parametrize("new_revision_already_ready", [False, True])
def test_maintained_work_persists_selective_invalidation_and_deduplicated_wakeup(
    work_database, new_revision_already_ready
):
    from fyralis.execution import WorkDecision
    from fyralis.execution.outcomes import MaintainedOutcome, ReviewObservation

    req = frame(command_id="maintained-work-" + str(new_revision_already_ready)).request
    req = req.model_copy(
        update={
            "checks": tuple(
                check.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
                for check in req.checks
            ),
            "maintenance": MaintainedOutcome(
                release="bridge",
                finding_ids=("F-1",),
                desired="review_accepted",
                fresh_for_seconds=3600,
                ends_at=req.deadline,
                max_repairs=2,
            ),
        }
    )
    svc, state, _ = service(
        work_database,
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ],
    )
    current = svc.submit(P, req)
    initial = ReviewObservation(
        finding_id="F-1",
        cursor=1,
        observed_at=NOW,
        complete=True,
        repository="bridge",
        fix_revision="R2",
        executed_revision="R2",
        test_artifact_id="R2-tests",
        accepted_revision="R2",
        acceptance_source_id="auditor-R2",
    )
    kwargs = dict(
        command_id="initial-observation",
        expected_version=current.version,
        observations=(initial,),
        authorize_observation=lambda p, r: True,
    )
    current = svc.observe(P, req.command_id, **kwargs)
    svc.tick(P, req.command_id)
    current = svc.tick(P, req.command_id)
    assert current.status == "waiting" and current.outcome.condition == "ready"
    changed = initial.model_copy(update={"cursor": 2, "fix_revision": "R3"})
    if new_revision_already_ready:
        changed = changed.model_copy(
            update={
                "executed_revision": "R3",
                "test_artifact_id": "R3-tests",
                "accepted_revision": "R3",
                "acceptance_source_id": "auditor-R3",
            }
        )
    kwargs = dict(
        command_id="changed-observation",
        expected_version=current.version,
        observations=(changed,),
        authorize_observation=lambda p, r: True,
    )
    changed_frame = svc.observe(P, req.command_id, **kwargs)
    assert changed_frame.status == "queued"
    assert changed_frame.outcome.repair_findings == (() if new_revision_already_ready else ("F-1",))
    assert changed_frame.invalidated_commands == (changed_frame.results[0].command_id,)
    assert svc.observe(P, req.command_id, **kwargs) == changed_frame
    unchanged = svc.tick(P, req.command_id)
    assert (
        unchanged.status != "completed"
        and unchanged.completion_commands == current.completion_commands
    )
    assert unchanged.repairs == 1 and len(state["calls"]) == 1


def test_repeated_invalid_typed_input_stops_and_accepts_correction_on_same_work(work_database):
    from fyralis.execution import WorkDecision
    from fyralis.execution.preparation_contracts import BoundStep

    invalid = request('{"resource_id":"F-1","count":"invalid"}', command="bad")
    corrected = request('{"resource_id":"F-1","count":2}', command="corrected")
    svc, tool_state, model = service(
        work_database,
        [
            WorkDecision(kind="invoke", step_key="read", invocation=invalid),
            WorkDecision(
                kind="invoke",
                step_key="read",
                invocation=invalid.model_copy(update={"command_id": "repeated"}),
            ),
            WorkDecision(kind="invoke", step_key="read", invocation=corrected),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ],
    )
    req = frame(command_id="same-work-typed-correction", max_model_calls=6).request
    req = req.model_copy(
        update={
            "step_bindings": (
                BoundStep(
                    key="read",
                    local_step_key="read",
                    capability_id="case",
                    capability_version=1,
                    tools=(invalid.tool,),
                ),
            )
        }
    )
    svc.submit(P, req)
    rejected = svc.tick(P, req.command_id)
    assert rejected.status == "running" and "Correct the typed step input" in rejected.messages[-1]
    stopped = svc.tick(P, req.command_id)
    assert stopped.status == "needs_attention" and stopped.tool_calls == 0
    assert svc.tick(P, req.command_id) == stopped and len(model.contexts) == 2
    svc.control(
        P,
        req.command_id,
        kind="resume",
        command_id="allow-typed-correction",
        expected_version=stopped.version,
    )
    svc.tick(P, req.command_id)
    complete = svc.tick(P, req.command_id)
    assert complete.status == "completed" and complete.request.command_id == req.command_id
    assert complete.model_calls == 4 and len(tool_state["calls"]) == 1
