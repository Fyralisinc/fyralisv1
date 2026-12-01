"""Native model choices bind host identities through durable Work and action boundaries."""

import json
import subprocess
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.execution import (
    PostgresWorkStore,
    WorkConflict,
    WorkContext,
    WorkRunner,
    WorkService,
)
from fyralis.execution.context import build_work_context
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.work import _decode, _work_schema
from fyralis.tools import PostgresActionExecutor, ToolRejected, confirmed_readback
from tests.execution.test_runner import frame
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, Output, P, setup


def invoke(*, count=2, correction=None):
    return {
        "kind": "invoke",
        "step_key": None,
        "invocation": {
            "tool": f"{REF.tool_id}@{REF.version}",
            "arguments": {"resource_id": "F-1", "count": count},
        },
        "correction": correction,
        "handoff_sources": {},
    }


def complete(context):
    return {"kind": "complete"}


def native_model(actor):
    def transport(command, prompt, workspace, timeout):
        context = WorkContext.model_validate_json(prompt.split("WORK_CONTEXT_JSON\n", 1)[1])
        schema = json.loads((workspace / "company-work-response.schema.json").read_text())
        decision = actor(context, schema)
        (workspace / "company-work-response.json").write_text(json.dumps({"decision": decision}))
        return subprocess.CompletedProcess(command, 0, "", "")

    return CodexWorkModel(CodexCliConfig(), runner=transport)


def service(connect, state, binding, model):
    return WorkService(
        PostgresWorkStore(connect),
        WorkRunner(
            dispatcher(state, binding, PostgresActionExecutor(connect)),
            model,
            clock=FrozenClock(NOW),
        ),
        authorize=lambda p, r: True,
    )


def test_reserved_context_replay_keeps_identity_and_next_reservation_changes_it():
    d, _, _ = setup()
    context = build_work_context(
        frame=frame().model_copy(update={"model_calls": 1}), tools=d.discover(P)
    )
    assert "correctable_commands" not in context.model_dump(mode="json")
    assert WorkContext.model_validate_json(context.model_dump_json()) == context
    raw = json.dumps({"decision": invoke()}).encode()
    first = _decode(context, _work_schema(context), raw)
    assert _decode(context, _work_schema(context), raw) == first
    next_context = context.model_copy(
        update={"frame": context.frame.model_copy(update={"model_calls": 2})}
    )
    assert (
        _decode(next_context, _work_schema(next_context), raw).invocation.command_id
        != first.invocation.command_id
    )
    other = context.model_copy(
        update={"frame": frame(command_id="other").model_copy(update={"model_calls": 1})}
    )
    assert (
        _decode(other, _work_schema(other), raw).invocation.command_id
        != first.invocation.command_id
    )
    raw_wait = json.dumps(
        {
            "decision": {
                "kind": "wait",
                "step_key": None,
                "wait": {
                    "reason": "external_event",
                    "originating_action_id": None,
                    "question": "Await the provider reply",
                    "expires_at": (NOW + timedelta(minutes=5)).isoformat(),
                },
            }
        }
    ).encode()
    waiting = _decode(context, _work_schema(context), raw_wait)
    assert _decode(context, _work_schema(context), raw_wait) == waiting
    assert _decode(next_context, _work_schema(next_context), raw_wait).wait.key != waiting.wait.key


def test_native_validation_retry_and_explicit_failed_action_correction_survive_restart(
    work_database,
):
    _, state, binding = setup("write")

    def effect(ctx, args):
        state["calls"].append(ctx.command_id)
        if args.count == 1:
            raise ToolRejected(
                "invalid_provider_request", "Use count=2 for this provider operation"
            )
        return Output(text=f"{args.resource_id}:{args.count}")

    binding = replace(binding, invoke=effect)
    seen = []

    def actor(context, schema):
        seen.append(context)
        call = context.frame.model_calls
        variants = schema["properties"]["decision"]["anyOf"]
        action = next((v for v in variants if v["properties"]["kind"]["const"] == "invoke"), None)
        if call == 1:
            return invoke(count=0)
        if call == 2:
            assert context.frame.results[-1].feedback.code == "invalid_arguments"
            assert not context.correctable_commands
            assert action["properties"]["correction"]["anyOf"] == [{"type": "null"}]
            return invoke(count=1)
        if call == 3:
            assert (
                context.frame.results[-1].feedback.message
                == "Use count=2 for this provider operation"
            )
            assert context.correctable_commands == (context.frame.results[-1].command_id,)
            choices = action["properties"]["correction"]["anyOf"]
            assert len(choices) == 2 and "Use count=2" in choices[1]["description"]
            assert context.frame.invocations[-1].arguments_json in choices[1]["description"]
            return invoke(correction=choices[1]["const"])
        return complete(context)

    model = native_model(actor)
    svc = service(work_database, state, binding, model)
    req = frame(command_id="native-correction", max_model_calls=4, max_tool_calls=3).request
    svc.submit(P, req)
    invalid = svc.tick(P, req.command_id)
    assert invalid.results[-1].feedback.code == "invalid_arguments" and not state["calls"]
    failed = svc.tick(P, req.command_id)
    assert failed.results[-1].status == "rejected" and len(state["calls"]) == 1
    executor = PostgresActionExecutor(work_database)
    commands = tuple(i.command_id for i in failed.invocations)
    assert executor.correctable_commands(P, commands) == (failed.invocations[-1].command_id,)
    assert not executor.correctable_commands(
        P.model_copy(update={"principal_id": PrincipalId("other")}), commands
    )
    withdrawn = dispatcher(state, binding, executor)
    withdrawn.withdraw(REF)
    assert not withdrawn.correctable_commands(P, failed.invocations)
    # The choice is reconstructed from persisted Work and action state by a new host.
    svc = service(work_database, state, binding, model)
    corrected = svc.tick(P, req.command_id)
    assert corrected.results[-1].status == "completed" and len(state["calls"]) == 2
    saved = svc.tick(P, req.command_id)
    assert saved.status == "completed" and saved.model_calls == 4 and saved.tool_calls == 3
    assert saved.request == req and len(set(i.command_id for i in saved.invocations)) == 3
    assert saved.invocations[-1].corrects_command_id == saved.invocations[-2].command_id
    with work_database() as conn:
        rows = conn.execute(
            "SELECT command_id,status,corrects_command_id FROM tool_execution.actions "
            "WHERE command_id=ANY(%s) ORDER BY command_id",
            ([i.command_id for i in saved.invocations],),
        ).fetchall()
    assert set(rows) == {
        (saved.invocations[-2].command_id, "failed", None),
        (saved.invocations[-1].command_id, "confirmed", saved.invocations[-2].command_id),
    }
    assert service(work_database, state, binding, model).read(P, req.command_id) == saved
    assert len(seen) == 4


def test_native_uncertain_write_reconciles_original_identity_after_cold_restart(work_database):
    _, state, binding = setup("write")
    remote = {}

    def lost(ctx, args):
        state["calls"].append(ctx.command_id)
        remote[ctx.command_id] = Output(text="F-1:2")
        raise TimeoutError("lost acknowledgement")

    binding = replace(
        binding, invoke=lost, reconcile=confirmed_readback(lambda c, a: remote.get(c.command_id))
    )
    contacts = []

    def actor(context, schema):
        contacts.append(context)
        assert not context.correctable_commands
        return invoke() if context.frame.model_calls == 1 else complete(context)

    model = native_model(actor)
    svc = service(work_database, state, binding, model)
    req = frame(command_id="native-uncertain", max_model_calls=2).request
    svc.submit(P, req)
    unknown = svc.tick(P, req.command_id)
    assert unknown.status == "needs_attention" and unknown.pending is not None
    command = unknown.pending.command_id
    assert unknown.pending.corrects_command_id is None
    assert not PostgresActionExecutor(work_database).correctable_commands(P, (command,))
    svc = service(work_database, state, binding, model)
    svc.control(
        P,
        req.command_id,
        command_id="resume-native",
        expected_version=unknown.version,
        kind="resume",
    )
    recovered = svc.tick(P, req.command_id)
    assert (
        recovered.results[-1].command_id == command and recovered.results[-1].status == "completed"
    )
    assert len(contacts) == 1 and state["calls"] == [command]
    done = svc.tick(P, req.command_id)
    assert done.status == "completed" and done.tool_calls == 1 and done.model_calls == 2
    assert state["calls"] == [command]


def test_native_wait_episode_keys_replay_and_stale_reply_controls(work_database):
    _, state, binding = setup()

    def actor(context, schema):
        if context.frame.model_calls == 1:
            return invoke()
        if context.frame.model_calls in {2, 3}:
            return {
                "kind": "wait",
                "step_key": None,
                "wait": {
                    "reason": "human_decision",
                    "question": "Confirm the reviewer",
                    "originating_action_id": None,
                    "expires_at": (NOW + timedelta(minutes=5)).isoformat(),
                },
            }
        return complete(context)

    model = native_model(actor)
    svc = service(work_database, state, binding, model)
    req = frame(command_id="native-wait-episodes", max_model_calls=4).request
    svc.submit(P, req)
    svc.tick(P, req.command_id)
    first = svc.tick(P, req.command_id)
    assert first.status == "waiting"
    control = dict(
        command_id="reply-first",
        expected_version=first.version,
        kind="reply",
        wait_key=first.wait.key,
        message="Reviewer confirmed",
    )
    resumed = svc.control(P, req.command_id, **control)
    assert svc.control(P, req.command_id, **control) == resumed
    svc = service(work_database, state, binding, model)
    second = svc.tick(P, req.command_id)
    assert second.wait.question == first.wait.question and second.wait.key != first.wait.key
    with pytest.raises(WorkConflict):
        svc.control(
            P,
            req.command_id,
            command_id="stale-first",
            expected_version=second.version,
            kind="reply",
            wait_key=first.wait.key,
            message="Old reply",
        )
    svc.control(
        P,
        req.command_id,
        command_id="reply-second",
        expected_version=second.version,
        kind="reply",
        wait_key=second.wait.key,
        message="Reviewer confirmed again",
    )
    done = svc.tick(P, req.command_id)
    assert done.status == "completed" and done.model_calls == 4 and len(state["calls"]) == 1
