"""Native provider pacing survives a cold Work read and preserves other results."""

from datetime import timedelta

from fyralis.execution import (
    CompletionCheck,
    ParallelRead,
    WorkDecision,
    WorkPlanStep,
    WorkRunner,
    WorkService,
)
from fyralis.tools import ToolDispatcher, ToolGrant, ToolInvocation, canonical_json
from tests.execution.test_planning import plan
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.execution.test_work_parallel_reads import _read_work
from tests.support.alpen_tool_simulator import RECORDS, serve
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_alpen_reads import installed
from tests.tools.test_dispatch import NOW, P


def test_provider_backoff_blocks_early_retry_and_reopens_work_after_cold_read(work_database):
    ramp = "ramp.transaction.read"
    notion = "notion.page.read"
    state = {
        ramp: (429, {"Retry-After": "17"}),
        notion: RECORDS[notion].payload,
    }
    attempts = []

    class Clock:
        instant = NOW

        def now(self):
            return self.instant

    clock = Clock()
    with serve(state, on_request=attempts.append) as (url, _):
        connections, grants = {}, {}
        provider = ToolDispatcher(
            connections=connections.get, grants=lambda _, tool: grants[tool], clock=clock
        )
        reads, checks = {}, []
        for key, name in (("finance", ramp), ("notes", notion)):
            connection, binding, resource = installed(name, url, None)
            connections[connection.connection_id] = connection
            grants[binding.ref] = ToolGrant(
                grant_id=binding.ref.tool_id,
                issuer_id=str(P.principal_id),
                tenant_id=P.tenant_id,
                principal_id=P.principal_id,
                tool=binding.ref,
                connection_id=connection.connection_id,
                connection_generation=connection.generation,
                effect="read",
                resource_ids=frozenset({resource}),
                valid_until=NOW + timedelta(minutes=10),
            )
            provider.register(binding)
            reads[key] = ToolInvocation(
                command_id=key,
                tool=binding.ref,
                arguments_json=canonical_json({"resource_id": resource}),
            )
            checks.append(
                CompletionCheck(
                    key=key,
                    description=key,
                    tool=binding.ref,
                    pointer="/complete",
                    equals_json="true",
                    resource_ids=frozenset({resource}),
                )
            )

        workflow = plan().model_copy(
            update={
                "steps": tuple(WorkPlanStep(key=key, action=f"Read {key}") for key in reads),
                "completion_keys": tuple(reads),
            }
        )
        req = frame(
            command_id="provider-retry-after-early",
            planning_required=True,
            tools=tuple(read.tool for read in reads.values()),
            checks=tuple(checks),
        ).request
        svc, _, model = service(
            work_database,
            [
                WorkDecision(kind="plan", plan=workflow),
                WorkDecision(
                    kind="invoke_parallel",
                    parallel_reads=tuple(
                        ParallelRead(step_key=key, invocation=read) for key, read in reads.items()
                    ),
                ),
            ],
            clock=clock,
        )
        svc.runner.dispatcher = provider
        svc.submit(P, req)
        svc.tick(P, req.command_id)
        svc.tick(P, req.command_id)
        work_url = "/work/" + req.command_id
        readback = _read_work(svc, work_url)
        failed = next(r for r in readback["results"] if r["status"] == "rejected")
        assert failed["feedback"]["code"] == "rate_limited"
        assert failed["feedback"]["retry_not_before"] == (
            NOW + timedelta(seconds=17)
        ).isoformat().replace("+00:00", "Z")
        assert sorted(attempts) == sorted([ramp, notion])

        state[ramp] = RECORDS[ramp].payload
        retry = reads["finance"].model_copy(
            update={
                "command_id": "finance-retry",
                "arguments_json": " " + reads["finance"].arguments_json + " ",
            }
        )
        serial = WorkDecision(kind="invoke", step_key="finance", invocation=retry)
        batch = WorkDecision(
            kind="invoke_parallel",
            parallel_reads=(
                ParallelRead(step_key="finance", invocation=retry),
                ParallelRead(
                    step_key="notes",
                    invocation=reads["notes"].model_copy(update={"command_id": "other"}),
                ),
            ),
        )
        _, _, model = service(
            work_database,
            [
                serial,
                batch,
                serial,
                WorkDecision(kind="complete", evidence_commands=("finance-retry", "notes")),
            ],
        )
        restarted = WorkService(
            svc.store,
            WorkRunner(provider, model, clock=clock),
            authorize=lambda *_: True,
        )
        assert _read_work(restarted, work_url) == readback
        clock.instant = NOW + timedelta(seconds=16)
        for _ in range(2):
            early = restarted.tick(P, req.command_id)
            assert early.tool_calls == 2
            assert "after" in early.messages[-1]
        assert sorted(attempts) == sorted([ramp, notion])

        clock.instant = NOW + timedelta(seconds=17)
        restarted.tick(P, req.command_id)
        restarted.tick(P, req.command_id)
        verified = _read_work(restarted, work_url)
        assert verified["status"] == "completed"
        assert verified["tool_calls"] == 3
        assert [r["status"] for r in verified["results"]].count("completed") == 2
        assert attempts.count(ramp) == 2 and attempts.count(notion) == 1
