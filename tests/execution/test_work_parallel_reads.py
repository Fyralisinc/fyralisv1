"""The native Work worker executes only ready steps and persists branch results."""

import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from threading import Barrier

import pytest

from fyralis.execution import ParallelRead, WorkDecision, WorkPlanStep, WorkRunner, WorkService
from fyralis.execution.preparation_contracts import BoundStep, StepRequirement
from fyralis.execution.runner import operation_id
from fyralis.foundation import FrozenClock
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import PostgresActionExecutor, ToolInvocation, ToolRejected
from tests.execution.test_planning import plan
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, P, request, setup


def test_native_work_rejects_dependent_step_until_predecessor_completes(work_database):
    first = WorkDecision(kind="invoke", step_key="inspect", invocation=request(command="first"))
    second = WorkDecision(kind="invoke", step_key="verify", invocation=request(command="second"))
    svc, provider, _ = service(
        work_database,
        [WorkDecision(kind="plan", plan=plan()), second, first, second],
    )
    req = frame(command_id="enforce-work-dependency", planning_required=True).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    blocked = svc.tick(P, req.command_id)
    assert not blocked.invocations and not provider["calls"]
    assert "inspect" in blocked.messages[-1]
    progressed = svc.tick(P, req.command_id)
    assert [result.status for result in progressed.results] == ["completed"]
    done = svc.tick(P, req.command_id)
    assert [result.status for result in done.results] == ["completed", "completed"]
    assert len(provider["calls"]) == 2


def test_native_readiness_check_requires_complete_output_even_without_model_edge(work_database):
    model_plan = plan()
    inspect, verify = model_plan.steps
    model_plan = model_plan.model_copy(
        update={
            "steps": (inspect, verify.model_copy(update={"depends_on": ()})),
        }
    )
    partial = WorkDecision(
        kind="invoke",
        step_key="inspect",
        invocation=request('{"resource_id":"F-1","count":1}', command="partial"),
    )
    full = WorkDecision(
        kind="invoke",
        step_key="inspect",
        invocation=request('{"resource_id":"F-1","count":2}', command="full"),
    )
    dependent = WorkDecision(kind="invoke", step_key="verify", invocation=request(command="verify"))
    svc, provider, _ = service(
        work_database,
        [
            WorkDecision(kind="plan", plan=model_plan),
            partial,
            dependent,
            full,
            dependent,
        ],
    )
    req = frame(
        command_id="native-readiness-check",
        planning_required=True,
        step_bindings=tuple(
            BoundStep(
                capability_id="inspect-source",
                capability_version=1,
                local_step_key=key,
                key=key,
                tools=(REF,),
            )
            for key in ("inspect", "verify")
        ),
        step_requirements=(
            StepRequirement(step_key="inspect", readiness_checks=("finding",)),
            StepRequirement(step_key="verify", depends_on=("inspect",)),
        ),
    ).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    partial_result = svc.tick(P, req.command_id)
    assert partial_result.results[0].status == "completed"
    blocked = svc.tick(P, req.command_id)
    assert len(blocked.invocations) == len(provider["calls"]) == 1
    assert "inspect" in blocked.messages[-1]
    svc.tick(P, req.command_id)
    progressed = svc.tick(P, req.command_id)
    assert [result.status for result in progressed.results] == ["completed"] * 3
    assert len(provider["calls"]) == 3


def _read_work(svc, original_url):
    messages = []

    async def read():
        app = ProductWorkHttpApp(svc, authenticate=lambda _: P)

        async def send(message):
            messages.append(message)

        await app({"method": "GET", "path": original_url}, None, send)

    asyncio.run(read())
    assert messages[0]["status"] == 200
    return json.loads(messages[1]["body"])["work"]


def test_parallel_read_retains_successful_sibling_after_failure_and_reopen(work_database):
    ready = plan().model_copy(
        update={
            "steps": (
                WorkPlanStep(key="north", action="Read North"),
                WorkPlanStep(key="south", action="Read South"),
            )
        }
    )
    north = request('{"resource_id":"F-1","count":2}', command="north")
    south = request('{"resource_id":"public","count":2}', command="south")
    first_calls = [
        WorkDecision(kind="plan", plan=ready),
        WorkDecision(
            kind="invoke_parallel",
            parallel_reads=(
                ParallelRead(step_key="north", invocation=north),
                ParallelRead(step_key="south", invocation=south),
            ),
        ),
    ]
    svc, _, _ = service(work_database, first_calls)
    _, remote, original_binding = setup()
    overlap = Barrier(2, timeout=3)
    received = []

    def simulated_read(ctx, args):
        received.append(args.resource_id)
        if len(received) <= 2:
            overlap.wait()
            if args.resource_id == "public":
                raise ToolRejected("rate_limited", "The South read can be retried.")
        return original_binding.invoke(ctx, args)

    binding = replace(original_binding, invoke=simulated_read)
    svc.runner.dispatcher = dispatcher(remote, binding, PostgresActionExecutor(work_database))
    checks = frame().request.checks
    req = frame(
        command_id="parallel-read-recovery",
        planning_required=True,
        checks=(
            *checks,
            checks[0].model_copy(update={"key": "south", "equals_json": '"public:2"'}),
        ),
    ).request
    ready = ready.model_copy(update={"completion_keys": ("finding", "south")})
    first_calls[0] = WorkDecision(kind="plan", plan=ready)
    svc.submit(P, req)
    original_url = "/work/" + req.command_id
    svc.tick(P, req.command_id)
    progressed = svc.tick(P, req.command_id)
    readback = _read_work(svc, original_url)
    north_id = operation_id(req.command_id, north.command_id)
    south_id = operation_id(req.command_id, south.command_id)
    results = {result["command_id"]: result for result in readback["results"]}
    assert results[north_id]["status"] == "completed"
    assert results[south_id]["feedback"]["code"] == "rate_limited"
    assert not progressed.pending_reads and progressed.tool_calls == 2
    assert len(received) == 2

    retry = south.model_copy(update={"command_id": "south-retry"})
    _, _, next_model = service(
        work_database,
        [
            WorkDecision(kind="invoke", step_key="south", invocation=retry),
            WorkDecision(kind="complete", evidence_commands=(north.command_id, retry.command_id)),
        ],
    )
    restarted = WorkService(
        svc.store,
        WorkRunner(svc.runner.dispatcher, next_model, clock=FrozenClock(NOW)),
        authorize=lambda *_: True,
    )
    assert _read_work(restarted, original_url) == readback
    restarted.tick(P, req.command_id)
    restarted.tick(P, req.command_id)
    verified = _read_work(restarted, original_url)
    assert verified["status"] == "completed"
    assert verified["tool_calls"] == 3
    assert verified["completion_commands"] == [
        north_id,
        operation_id(req.command_id, retry.command_id),
    ]
    assert received.count("F-1") == 1 and received.count("public") == 2


def test_parallel_read_worker_loss_reuses_first_committed_branch(work_database, monkeypatch):
    class LostWorker(BaseException):
        pass

    ready = plan().model_copy(
        update={
            "steps": (
                WorkPlanStep(key="first", action="Read first independent source"),
                WorkPlanStep(key="second", action="Read second independent source"),
            )
        }
    )
    calls = [
        WorkDecision(kind="plan", plan=ready),
        WorkDecision(
            kind="invoke_parallel",
            parallel_reads=tuple(
                ParallelRead(step_key=step.key, invocation=request(command=step.key))
                for step in ready.steps
            ),
        ),
    ]
    svc, remote, _ = service(work_database, calls)
    req = frame(command_id="parallel-read-durable-crash", planning_required=True).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    save = svc.store.save

    def save_then_die(*a, **kw):
        saved = save(*a, **kw)
        if len(saved.frame.results) == 1 and len(saved.frame.pending_reads) == 1:
            raise LostWorker()
        return saved

    with monkeypatch.context() as patched:
        patched.setattr(svc.store, "save", save_then_die)
        with pytest.raises(LostWorker):
            svc.tick(P, req.command_id)
    original_url = "/work/" + req.command_id
    committed = _read_work(svc, original_url)
    settled_id = committed["results"][0]["command_id"]
    pending_id = committed["pending_reads"][0]["command_id"]
    assert {settled_id, pending_id} == set(remote["calls"])

    interrupted_branch = ToolInvocation.model_validate(committed["pending_reads"][0])
    retry = interrupted_branch.model_copy(update={"command_id": "retry-interrupted-read"})
    _, _, model = service(
        work_database,
        [
            WorkDecision(
                kind="invoke", step_key=committed["invocation_steps"][pending_id], invocation=retry
            )
        ],
    )
    later = FrozenClock(NOW + svc.lease_duration + timedelta(seconds=1))
    replay = WorkService(
        svc.store, WorkRunner(svc.runner.dispatcher, model, clock=later), authorize=lambda *_: True
    )
    progressed = replay.tick(P, req.command_id)
    retry_id = operation_id(req.command_id, retry.command_id)
    assert progressed.model_calls == 3 and progressed.tool_calls == 3
    assert remote["calls"].count(settled_id) == 1 and remote["calls"].count(pending_id) == 1
    assert remote["calls"].count(retry_id) == 1
    assert not progressed.pending_reads
    visible = {result.command_id: result for result in model.contexts[0].frame.results}
    assert visible[pending_id].feedback.code == "read_interrupted"
    assert visible[settled_id].status == "completed"


@pytest.mark.parametrize("effect,allowance", [("write", 2), ("read", 1)])
def test_parallel_read_refuses_unsafe_or_unfunded_batch(work_database, effect, allowance):
    ready = plan().model_copy(
        update={
            "steps": (
                WorkPlanStep(key="first", action="Read first independent source"),
                WorkPlanStep(key="second", action="Read second independent source"),
            )
        }
    )
    decisions = [
        WorkDecision(kind="plan", plan=ready),
        WorkDecision(
            kind="invoke_parallel",
            parallel_reads=tuple(
                ParallelRead(step_key=step.key, invocation=request(command=step.key))
                for step in ready.steps
            ),
        ),
    ]
    svc, remote, _ = service(work_database, decisions, effect=effect)
    req = frame(
        command_id=f"denied-parallel-{effect}", planning_required=True, max_tool_calls=allowance
    ).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    stopped = svc.tick(P, req.command_id)
    assert "Correct the parallel reads" in stopped.messages[-1]
    assert not stopped.invocations and not stopped.pending_reads and stopped.tool_calls == 0
    assert not remote["calls"]


def test_native_provider_issues_independent_ids_and_completes_with_omitted_receipts(
    work_database,
    monkeypatch,
):
    import subprocess

    from fyralis.execution import WorkContext
    from fyralis.execution import context as context_module
    from fyralis.providers import CodexWorkModel
    from fyralis.providers.codex_transport import CodexCliConfig
    from tests.support.work_decision_wire import work_wire

    monkeypatch.setitem(context_module.INLINE_COLLECTION_BYTES, "results", 0)
    work_id = "native-parallel-issue-and-readback"
    steps = (
        WorkPlanStep(key="north", action="Read North"),
        WorkPlanStep(key="south", action="Read South"),
    )
    bound_plan = plan().model_copy(update={"steps": steps, "completion_keys": ("finding", "south")})
    check = frame().request.checks[0]
    req = frame(
        command_id=work_id,
        planning_required=True,
        max_tool_calls=2,
        max_model_calls=3,
        checks=(check, check.model_copy(update={"key": "south", "equals_json": '"public:2"'})),
    ).request
    contacts = []

    def transport(command, prompt, workspace, timeout):
        issued = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        menu = {
            branch["properties"]["kind"]["const"]: branch
            for branch in schema["properties"]["decision"]["anyOf"]
        }
        contacts.append(set(menu))
        if len(contacts) == 1:
            assert "invoke_parallel" not in menu
            choice = WorkDecision(kind="plan", plan=bound_plan)
        elif len(contacts) == 2:
            reads = menu["invoke_parallel"]["properties"]["parallel_reads"]
            assert reads["minItems"] == reads["maxItems"] == 2
            choice = WorkDecision(
                kind="invoke_parallel",
                parallel_reads=(
                    ParallelRead(
                        step_key="north", invocation=request('{"resource_id":"F-1","count":2}')
                    ),
                    ParallelRead(
                        step_key="south", invocation=request('{"resource_id":"public","count":2}')
                    ),
                ),
            )
        else:
            assert "inspect" not in menu and "invoke_parallel" not in menu and "complete" in menu
            assert issued.frame.record_counts["results"] == 2 and issued.frame.results == ()
            choice = WorkDecision(kind="complete")
        (workspace / "company-work-response.json").write_text(json.dumps(work_wire(choice)))
        return subprocess.CompletedProcess(command, 0, "", "")

    svc, state, _ = service(work_database, [])
    svc.runner.model = CodexWorkModel(CodexCliConfig(), runner=transport)
    svc.submit(P, req)
    svc.tick(P, work_id)
    svc.tick(P, work_id)
    reopened, _, _ = service(work_database, [])
    reopened.runner.model = svc.runner.model
    done = reopened.tick(P, work_id)
    expected = {operation_id(work_id, f"model:2:read:{index}") for index in range(2)}
    assert done.status == "completed" and done.request == req
    assert len(contacts) == 3 and done.tool_calls == len(state["calls"]) == 2
    assert set(done.completion_commands) == {r.command_id for r in done.results} == expected
