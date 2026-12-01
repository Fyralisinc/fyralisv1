"""Actual Work continuation after definitive failure or denied readback."""

from dataclasses import replace

import pytest

from fyralis.execution import PostgresWorkStore, WorkDecision, WorkRunner, WorkService
from fyralis.foundation import FrozenClock
from fyralis.tools import NoEffectEvidence, NotPerformedReadback, PostgresActionExecutor
from tests.execution.test_runner import Script, frame
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, Output, P, request, setup


@pytest.mark.parametrize("operator", [False, True])
def test_negative_readback_restart_correction_and_checked_completion(work_database, operator):
    _, state, binding = setup("write")
    calls = []

    def invoke(ctx, args):
        calls.append(ctx.command_id)
        if not ctx.corrects_command_id:
            raise TimeoutError("No effect; response lost")
        return Output(text=f"{args.resource_id}:{args.count}")

    def reconcile(ctx, args):
        return NotPerformedReadback(
            NoEffectEvidence(
                intent_digest=ctx.intent_digest,
                source_reference="provider:terminal:1",
                terminal_status="not_submitted",
                completion_impossible=True,
                observed_at=NOW,
            )
        )

    binding = replace(binding, invoke=invoke, reconcile=reconcile)

    def service(model):
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(
                dispatcher(state, binding, PostgresActionExecutor(work_database)),
                model,
                clock=FrozenClock(NOW),
            ),
            authorize=lambda p, r: True,
        )

    current = service(Script([WorkDecision(kind="invoke", invocation=request(command="original"))]))
    req = frame(command_id=f"negative-work-{operator}").request
    current.submit(P, req)
    stopped = current.tick(P, req.command_id)
    assert stopped.status == "needs_attention" and stopped.pending
    correction = request('{"resource_id":"F-1","count":2}', command="corrected").model_copy(
        update={"corrects_command_id": "original"}
    )
    current = service(
        Script(
            [
                WorkDecision(kind="invoke", invocation=correction),
                WorkDecision(kind="complete", evidence_commands=("corrected",)),
            ]
        )
    )
    if operator:
        original_grant = state["grant"]
        state["grant"] = original_grant.model_copy(update={"revoked": True})
        denied = current.control(
            P,
            req.command_id,
            command_id="denied-readback",
            expected_version=stopped.version,
            kind="reconcile",
        )
        assert denied.pending == stopped.pending and denied.results[-1].status == "uncertain"
        state["grant"] = original_grant
        stopped = current.control(
            P,
            req.command_id,
            command_id="settle",
            expected_version=denied.version,
            kind="reconcile",
        )
        assert (
            stopped.pending is None and stopped.results[-1].feedback.code == "effect_not_performed"
        )
    current.control(
        P, req.command_id, command_id="resume", expected_version=stopped.version, kind="resume"
    )
    if not operator:
        settled = current.tick(P, req.command_id)
        assert (
            settled.pending is None and settled.results[-1].feedback.code == "effect_not_performed"
        )
    corrected = current.tick(P, req.command_id)
    assert corrected.results[-1].status == "completed"
    finished = current.tick(P, req.command_id)
    assert finished.status == "completed"
    assert len(calls) == 2 and calls[0] != calls[1]
    with work_database() as conn:
        row = conn.execute(
            "SELECT intent_json,reconciliation_json FROM tool_execution.actions WHERE command_id=%s",
            (calls[0],),
        ).fetchone()
        event = conn.execute(
            "SELECT reconciliation_json FROM tool_execution.action_events WHERE command_id=%s ORDER BY version DESC LIMIT 1",
            (calls[0],),
        ).fetchone()
    assert row[1] == event[0] and "provider:terminal:1" in row[1]
