"""The native Work model wire and worker join the same read receipts in either order."""

import json
import subprocess
from dataclasses import replace
from datetime import timedelta
from threading import Barrier, Event

import pytest

from fyralis.execution import (
    ArgumentHandoff,
    BoundStep,
    ParallelRead,
    PostgresWorkStore,
    WorkContext,
    WorkDecision,
    WorkPlanStep,
    WorkRunner,
    WorkService,
    WorkWorker,
)
from fyralis.execution.preparation_contracts import StepRequirement
from fyralis.execution.runner import operation_id
from fyralis.foundation import Contract, FrozenClock
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.tools import ToolDispatcher, ToolRef
from tests.execution.test_planning import plan
from tests.execution.test_runner import frame
from tests.execution.test_work_parallel_reads import _read_work
from tests.support.work_decision_wire import work_wire
from tests.tools.test_dispatch import NOW, REF, Output, P, request, setup


class JoinInput(Contract):
    resource_id: str
    north: str
    south: str


@pytest.mark.parametrize("first", ["north", "south"])
def test_worker_reopens_both_committed_reads_and_joins_original_receipts_once(
    connection_factory,
    monkeypatch,
    first,
):
    class LostWorker(BaseException):
        pass

    sources = {"north": "F-1", "south": "public"}
    join_tool = ToolRef(tool_id="test.issue.join", version=1)
    steps = (*sources, "join")
    work_id = f"parallel-join-{first}"
    original_url = f"/work/{work_id}"
    expected = "F-1:2 + public:3"
    check = (
        frame()
        .request.checks[0]
        .model_copy(
            update={
                "tool": join_tool,
                "equals_json": json.dumps(expected),
            }
        )
    )
    req = frame(
        command_id=work_id,
        tools=(REF, join_tool),
        planning_required=True,
        checks=(check,),
        max_model_calls=4,
        max_tool_calls=3,
        resource_ids=frozenset(sources.values()),
        step_bindings=tuple(
            BoundStep(
                key=key,
                local_step_key=key,
                capability_id="compare",
                capability_version=1,
                tools=(join_tool if key == "join" else REF,),
            )
            for key in steps
        ),
        handoffs=tuple(
            ArgumentHandoff(
                source_step=key,
                source_tool=REF,
                output_pointer="/text",
                target_step="join",
                target_tool=join_tool,
                argument_pointer=f"/{key}",
            )
            for key in sources
        ),
        step_requirements=(StepRequirement(step_key="join", depends_on=tuple(sources)),),
    ).request

    def transport(command, prompt, workspace, timeout):
        issued = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        turn = issued.frame.model_calls
        if turn == 1:
            ready = plan().model_copy(
                update={
                    "steps": tuple(
                        WorkPlanStep(
                            key=key,
                            action=f"Complete {key}",
                            depends_on=tuple(sources) if key == "join" else (),
                        )
                        for key in steps
                    )
                }
            )
            reply = work_wire(WorkDecision(kind="plan", plan=ready))
        elif turn == 2:
            reply = work_wire(
                WorkDecision(
                    kind="invoke_parallel",
                    parallel_reads=tuple(
                        ParallelRead(
                            step_key=key,
                            invocation=request(
                                json.dumps(
                                    {
                                        "resource_id": resource,
                                        "count": count,
                                    }
                                )
                            ),
                        )
                        for count, (key, resource) in enumerate(sources.items(), start=2)
                    ),
                )
            )
        elif turn == 3:
            schema = json.loads((workspace / "company-work-response.schema.json").read_text())
            choices = [item["properties"] for item in schema["properties"]["decision"]["anyOf"]]
            (join,) = [
                item
                for item in choices
                if item.get("step_key", {}).get("const") == "join"
                and item["kind"]["const"] == "invoke"
            ]
            offered = join["handoff_sources"]["properties"]
            assert set(offered) == {"/north", "/south"}
            assert all(len(choice["enum"]) == 1 for choice in offered.values())
            reply = {
                "decision": {
                    "kind": "invoke",
                    "step_key": "join",
                    "correction": None,
                    "invocation": {
                        "tool": "test.issue.join@1",
                        "arguments": {"resource_id": "F-1"},
                    },
                    "handoff_sources": {key: choice["enum"][0] for key, choice in offered.items()},
                }
            }
        else:
            assert turn == 4
            reply = work_wire(WorkDecision(kind="complete"))
        (workspace / "company-work-response.json").write_text(json.dumps(reply))
        return subprocess.CompletedProcess(command, 0, "", "")

    both_started = Barrier(2, timeout=10)
    first_committed = Event()
    _, remote, source = setup()
    joins = []

    def observe(ctx, args):
        both_started.wait()
        if args.resource_id != sources[first]:
            assert first_committed.wait(10)
        return source.invoke(ctx, args)

    def join(ctx, args):
        joins.append((ctx.command_id, args))
        return Output(text=f"{args.north} + {args.south}")

    def reopen(at):
        clock = FrozenClock(at)
        dispatcher = ToolDispatcher(
            connections=lambda _: remote["connection"],
            grants=lambda _, tool: remote["grant"].model_copy(update={"tool": tool}),
            clock=clock,
        )
        dispatcher.register(replace(source, invoke=observe))
        dispatcher.register(replace(source, ref=join_tool, input_type=JoinInput, invoke=join))
        runner = WorkRunner(
            dispatcher, CodexWorkModel(CodexCliConfig(), runner=transport), clock=clock
        )
        svc = WorkService(PostgresWorkStore(connection_factory), runner, authorize=lambda *_: True)
        return svc, WorkWorker(svc, principal=lambda *_: P)

    svc, worker = reopen(NOW)
    svc.submit(P, req)
    worker.run_once(limit=1)
    save = svc.store.save

    def interrupt_after_both(*args, **kwargs):
        saved = save(*args, **kwargs)
        if len(saved.frame.results) == 1:
            assert saved.frame.invocation_steps[saved.frame.results[0].command_id] == first
            first_committed.set()
        elif len(saved.frame.results) == 2:
            assert not saved.frame.pending_reads
            raise LostWorker
        return saved

    with monkeypatch.context() as cut:
        cut.setattr(svc.store, "save", interrupt_after_both)
        with pytest.raises(LostWorker):
            worker.run_once(limit=1)
    durable = _read_work(svc, original_url)
    ids = {key: operation_id(work_id, f"model:2:read:{i}") for i, key in enumerate(sources)}
    other = next(key for key in sources if key != first)
    assert [r["command_id"] for r in durable["results"]] == [ids[first], ids[other]]
    assert all(r["status"] == "completed" for r in durable["results"]) and not joins

    after_lease = NOW + svc.lease_duration + timedelta(seconds=1)
    resumed, worker = reopen(after_lease)
    assert _read_work(resumed, original_url) == durable
    worker.run_once(limit=1)
    worker.run_once(limit=1)
    done = _read_work(resumed, original_url)
    join_id = operation_id(work_id, "model:3")
    assert done["status"] == "completed" and done["completion_commands"] == [
        ids[first],
        ids[other],
        join_id,
    ]
    assert done["results"][:-1] == durable["results"]
    assert json.loads(done["results"][-1]["data_json"]) == {"text": expected}
    assert [
        (r["target_pointer"], r["source_command_id"], r["output_pointer"])
        for r in done["invocation_sources"][join_id]
    ] == [(f"/{key}", ids[key], "/text") for key in sources]
    cold, worker = reopen(after_lease)
    assert not worker.run_once(limit=1) and _read_work(cold, original_url) == done
    assert remote["calls"] == [ids[first], ids[other]]
    assert joins == [(join_id, JoinInput(resource_id="F-1", north="F-1:2", south="public:3"))]
