"""Actual Work HTTP → typed command → native action journal/replay; no providers."""

import asyncio
import hashlib
import json
from dataclasses import replace

import pytest
from pydantic import ValidationError

from fyralis.execution import PostgresWorkStore, WorkRunner, WorkService
from fyralis.foundation import Contract, FrozenClock
from fyralis.product.work import MAX_WORK_TOOL_COMMAND_BYTES, ProductWorkHttpApp, WorkToolCommand
from fyralis.tools import PostgresActionExecutor
from tests.execution.test_worker_fairness import ForbiddenModel
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, Output, P, setup


class Payload(Contract):
    resource_id: str
    payload: str


def body(payload, command="corrected"):
    return {
        "command_id": command,
        "tool": REF.model_dump(mode="json"),
        "arguments_json": json.dumps(
            {"resource_id": "F-1", "payload": payload}, ensure_ascii=False, separators=(",", ":")
        ),
    }


def invoke(host, raw, path="/work/tools/invoke"):
    sent = []

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    async def send(value):
        sent.append(value)

    asyncio.run(
        host(
            {
                "type": "http",
                "method": "POST",
                "path": path,
                "headers": [(b"content-type", b"application/json")],
            },
            receive,
            send,
        )
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_effective_utf8_envelope_correction_native_confirmation_restart_replay_and_control_cap(
    connection_factory,
):
    _, state, original = setup("write")

    def native(context, args):
        state["calls"].append(context.command_id)
        return Output(text=hashlib.sha256(args.payload.encode()).hexdigest())

    binding = replace(original, input_type=Payload, invoke=native)

    def installed():
        tools = dispatcher(state, binding, PostgresActionExecutor(connection_factory))
        work = WorkService(
            PostgresWorkStore(connection_factory),
            WorkRunner(tools, ForbiddenModel(), clock=FrozenClock(NOW)),
            authorize=lambda p, r: False,
        )
        return ProductWorkHttpApp(work, authenticate=lambda headers: P)

    host = installed()
    # This previously legal20KB command failed at the unrelated Ask16KB envelope.
    first = WorkToolCommand.model_validate(body("x" * 20_000, "above-old-cap"))
    assert invoke(host, first.model_dump_json().encode())[0] == 200
    empty = WorkToolCommand.model_validate(body("", "corrected"))
    remaining = MAX_WORK_TOOL_COMMAND_BYTES - len(empty.model_dump_json().encode())
    payload = "💡" * (remaining // 4) + "a" * (remaining % 4)
    exact = WorkToolCommand.model_validate(body(payload))
    raw = exact.model_dump_json().encode("utf-8")
    assert len(raw) == MAX_WORK_TOOL_COMMAND_BYTES
    with pytest.raises(ValidationError, match="Complete UTF-8"):
        WorkToolCommand.model_validate(body(payload + "x"))
    # Raw byte budget also includes whitespace/ASCII escaping: no action reserved on rejection.
    status, feedback = invoke(host, raw + b" ")
    assert status == 413 and feedback["max_body_bytes"] == MAX_WORK_TOOL_COMMAND_BYTES
    assert "Shorten" in feedback["message"] and state["calls"] == ["above-old-cap"]
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM tool_execution.actions").fetchone() == (1,)
    status, result = invoke(host, raw)
    assert status == 200 and result["result"]["status"] == "completed"
    assert invoke(installed(), raw) == (status, result)
    assert state["calls"] == ["above-old-cap", "corrected"]
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT status FROM tool_execution.actions ORDER BY command_id"
        ).fetchall() == [
            ("confirmed",),
            ("confirmed",),
        ]
    # The other Work/Ask envelopes have not been raised along with the tool route.
    assert invoke(host, b"x" * 20_000, path="/work/example/control")[0] == 413
    state["grant"] = state["grant"].model_copy(update={"revoked": True})
    assert invoke(installed(), raw)[1]["result"]["status"] == "rejected"
    assert state["calls"] == ["above-old-cap", "corrected"]
