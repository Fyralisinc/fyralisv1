"""Native deadline handoff closes cleanly; reported usage remains transport-owned."""

from dataclasses import replace

from fyralis.providers import CodexCliConfig
from tests.providers.test_learning_phase_deadlines import _native, _question


def test_late_submission_checkpoints_before_hard_deadline_without_aborting_terminal_handoff():
    clock, submitted, checkpoints = [0.0], [], []
    first = _question()
    context = first.initial.model_copy(update={"working_explanation": "Bounded saved account."})

    def submit(output):
        submitted.append(output)
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    def checkpoint(payload):
        checkpoints.append(payload)
        return {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "time_budget",
                "paused_seed_ids": ["seed"],
                "issued_context_digests": {"seed": "original-issued-context"},
            },
        }

    question = replace(
        first,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: submitted[0] if submitted else None,
        checkpoint_budget=checkpoint,
    )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        # Exact request start from retained grant030/call0002; hard limit remains240.
        clock[0] = 222.77
        reply = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "seed",
                "result": {"decision": "no_candidate", "reason": "Bounded."},
            },
        )
        assert not reply.is_error, reply
        control = reply.structured_content
        assert control["status"] == "budget_paused"
        assert control["checkpoint"]["paused_seed_ids"] == ["seed"]
        assert control["session_time_budget"]["remaining_seconds"] == 17.2
        assert "empty object" in control["instruction"]
        assert not submitted
        # Closing the contact cannot execute another read/write or consume a correction.
        repeated = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "seed",
                "result": {"decision": "no_candidate", "reason": "Too late."},
            },
        )
        assert repeated.structured_content["checkpoint"] == control["checkpoint"]
        assert not submitted
        clock[0] = 230.0  # Normal final response/usage may finish inside the original240s.

    _native(clock, question, actor, config=CodexCliConfig(timeout_seconds=240))
    assert len(checkpoints) == 1
    assert checkpoints[0]["tool"] == "provider_deadline"
    assert checkpoints[0]["arguments"]["pending_tool"]["tool"] == "submit_learning_result"


def test_atomic_accepted_question_saves_remainder_before_returning_receipt():
    clock, outcomes, checkpoints, preparations = [0.0], {}, [], []
    base = _question()
    seeds = ("first", "second")

    def checkpoint(payload):
        checkpoints.append(payload)
        return {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "question_yield",
                "paused_seed_ids": ["second"],
                "issued_context_digests": {},
            },
        }

    def prepare(seed):
        preparations.append(seed)
        context = base.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "A bounded supported account.",
            }
        )

        def submit(output):
            # Work admitted before216s may commit atomically after that boundary.
            clock[0] = 227.2
            outcomes[seed] = output
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            base,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: outcomes.get(seed),
            checkpoint_budget=checkpoint,
        )

    async def actor(sdk):
        await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        clock[0] = 214.0
        done = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "first",
                "result": {"decision": "no_candidate", "reason": "Bounded."},
            },
        )
        assert done.structured_content["status"] == "accepted"
        assert "empty object" in done.structured_content["instruction"]
        assert done.structured_content["learning_checkpoint"]["checkpoint"]["paused_seed_ids"] == [
            "second"
        ]
        assert len(checkpoints) == 1  # Already durable before the model terminal response.
        assert checkpoints[0]["arguments"]["pending_tool"]["tool"] == "submit_learning_result"
        held = await sdk.call_tool("prepare_learning_question", {"seed_id": "second"})
        assert held.structured_content["status"] == "budget_paused"
        assert preparations == ["first"] and tuple(outcomes) == ("first",)
        clock[0] = 234.0

    _native(
        clock,
        base,
        actor,
        config=CodexCliConfig(timeout_seconds=240),
        select=lambda _: seeds,
        prepare=prepare,
    )
    assert len(checkpoints) == 1


def test_checkpoint_and_accepted_handoffs_settle_actual_process_usage_and_cold_allowance(tmp_path):
    import os
    import sys
    from pathlib import Path
    from unittest.mock import patch

    from fyralis.providers import CodexCliProvider
    from fyralis.providers.codex_transport import _run_process
    from fyralis.semantic_loop.scientific_learning import (
        LearningDiscoveryRequest,
        LearningFrontierEntry,
    )
    from scripts.serve_company_preview import AskCalls

    clock, outcomes, checkpoints, prepared = [0.0], {}, [], []
    seeds = ("first", "second")
    base = _question()
    mode = ["late"]

    def checkpoint(payload):
        value = {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "question_yield"
                if payload["tool"] == "question_completed"
                else "time_budget",
                "paused_seed_ids": [seed for seed in seeds if seed not in outcomes],
                "issued_context_digests": {},
            },
        }
        checkpoints.append(value)
        return value

    def prepare(seed):
        prepared.append(seed)
        context = base.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "Bounded supported account.",
            }
        )
        clock[0] = 222.77 if mode[0] == "late" else 214.0

        def submit(output):
            assert seed not in outcomes
            outcomes[seed] = output
            clock[0] = 227.2
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            base,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: outcomes.get(seed),
            checkpoint_budget=checkpoint,
        )

    def forbidden(*args, **kwargs):
        raise AssertionError("No paid model or retained database execution")

    def runner(command, prompt, workspace, timeout, **kwargs):
        assert 0 < timeout <= 240
        child = """
import asyncio,json
from pathlib import Path
from tests.support.native_mcp import client
async def main():
    async with client(COMMAND, ENVIRONMENT) as sdk:
        selected=await sdk.call_tool('select_learning_questions', {'result':{'seeds':[]}})
        assert not selected.is_error,selected
        reply=await sdk.call_tool('submit_learning_result',{
            'seed_id':'first','result':{'decision':'no_candidate','reason':'Bounded.'}})
        view=reply.structured_content
        assert not reply.is_error and 'empty object' in view['instruction'],reply
        if MODE=='late':
            assert view['status']=='budget_paused',view
        else:
            assert view['status']=='accepted',view
            assert view['learning_checkpoint']['checkpoint']['paused_seed_ids']==['second']
        Path(RESPONSE).write_text('{}')
asyncio.run(main())
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':37,'output_tokens':2}}),flush=True)
"""
        bindings = {
            "COMMAND": list(command),
            "ENVIRONMENT": kwargs["child_environment"],
            "MODE": mode[0],
            "RESPONSE": command[command.index("--output-last-message") + 1],
        }
        setup = "\n".join(f"{key}={value!r}" for key, value in bindings.items())
        root = Path(__file__).resolve().parents[2]
        return _run_process(
            (
                sys.executable,
                "-c",
                setup + "\n" + child,
                "--output-schema",
                command[command.index("--output-schema") + 1],
                "--output-last-message",
                bindings["RESPONSE"],
            ),
            prompt,
            workspace,
            5,
            child_environment={
                **kwargs["child_environment"],
                "PYTHONPATH": os.pathsep.join((str(root / "src"), str(root))),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            abort=kwargs["abort"],
            diagnostic_sink=kwargs["diagnostic_sink"],
            interaction_sink=kwargs["interaction_sink"],
        )

    directory = tmp_path / "isolated-scripted-allowance"
    calls = AskCalls(directory, calls=2, runner=runner)
    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=240),
        runner=forbidden,
        tool_runner=calls.invoke,
        stage_preflight=calls.stage_preflight,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )
    discovery = LearningDiscoveryRequest(
        learning_run_id="actual-terminal-handoff",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="entry-0",
                object_id="project",
                object_name="Project",
                dimension="ownership",
                statement="Ownership remains qualified.",
            ),
        ),
    )
    try:
        with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
            provider.run_learning_pass_with_tools(discovery, lambda _: seeds, prepare)
        assert not outcomes and prepared == ["first"]
        assert calls.budget.snapshot()["reported_input_calls"] == 1
        assert calls.budget.snapshot()["unknown_input_calls"] == 0
        assert calls.budget.snapshot()["in_flight_calls"] == 0
        assert calls.budget.snapshot()["input_tokens"] == 37
        assert calls.budget.admission_status()["dispatch"] == "available"
        saved = calls.budget.snapshot()
    finally:
        calls.close()

    # A cold allowance open retains the charge; it neither resets nor fabricates usage.
    calls = AskCalls(directory, calls=2, runner=runner, resume=True)
    try:
        assert calls.budget.snapshot() == saved
        calls.stage_preflight("learning-pass")
        mode[0], clock[0] = "accepted", 0.0
        provider = CodexCliProvider(
            CodexCliConfig(timeout_seconds=240),
            runner=forbidden,
            tool_runner=calls.invoke,
            stage_preflight=calls.stage_preflight,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
        )
        with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
            provider.run_learning_pass_with_tools(discovery, lambda _: seeds, prepare)
        assert tuple(outcomes) == ("first",) and prepared == ["first", "first"]
        final = calls.budget.snapshot()
        assert final["physical_calls"] == final["reported_input_calls"] == 2
        assert final["input_tokens"] == 74
        assert final["unknown_input_calls"] == final["in_flight_calls"] == 0
        assert checkpoints[0]["checkpoint"]["paused_seed_ids"] == list(seeds)
        assert checkpoints[1]["checkpoint"]["paused_seed_ids"] == ["second"]
        assert calls.budget.admission_status()["reason"] == "conversation_call_allowance_exhausted"
    finally:
        calls.close()


def test_qualified_learning_closes_at_native_checkpoint_and_resumes_without_model_ack(
    tmp_path,
    monkeypatch,
):
    import asyncio
    import http.client
    import json
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    from urllib.parse import urlsplit

    from fyralis.providers import CodexCliProvider
    from fyralis.providers.pursuit_dispatch import PursuitDispatch, pursuit_dispatch
    from fyralis.semantic_loop.scientific_learning import (
        LearningDiscoveryRequest,
        LearningFrontierEntry,
    )
    from scripts.serve_company_preview import AskCalls
    from tests.support.native_mcp import client

    clock = [0.0]
    checkpoints, outcomes, upstream, reservations, settlements = [], [], [], [], []
    base = _question()
    context = base.initial.model_copy(update={"working_explanation": "Saved supported account."})

    def checkpoint(payload):
        checkpoints.append(payload)
        return {
            "status": "budget_paused",
            "checkpoint": {
                "reason": "time_budget",
                "paused_seed_ids": ["seed"],
                "issued_context_digests": {"seed": "same-issued-context"},
            },
        }

    def submit(output):
        outcomes.append(output)
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        base,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: outcomes[-1] if outcomes else None,
        checkpoint_budget=checkpoint,
    )

    class Upstream:
        def __init__(self, host, timeout):
            assert host == "chatgpt.com"

        def request(self, method, path, **kwargs):
            upstream.append((method, path))

        def getresponse(self):
            body = iter(
                (
                    b'data: {"type":"response.completed","response":{"id":"r",'
                    b'"status":"completed","usage":{"input_tokens":3,"output_tokens":1}}}\n\n',
                    b"",
                )
            )
            return SimpleNamespace(status=200, getheaders=lambda: [], read1=lambda _: next(body))

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Upstream)
    monkeypatch.setattr("fyralis.providers.codex_cli.monotonic", lambda: clock[0])
    config = CodexCliConfig(model="fixture", timeout_seconds=120)
    calls = AskCalls(tmp_path / "receipts", calls=3)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    calls.configure_pursuits(config, lambda: None, auth_source=auth)

    def process(command, prompt, workspace, timeout, *, abort, **kwargs):
        environment = {}
        for argument in command[command.index("-i") + 1 :]:
            key, separator, value = argument.partition("=")
            if not separator:
                break
            environment[key] = value
        gateway = urlsplit(environment["HTTP_PROXY"])

        def request():
            connection = http.client.HTTPConnection(gateway.hostname, gateway.port, timeout=5)
            try:
                connection.request("POST", "/ask/v1/responses", '{"model":"fixture","stream":true}')
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()

        async def act():
            async with client(command, environment) as sdk:
                if not checkpoints:
                    reply = await sdk.call_tool(
                        "select_learning_questions", {"result": {"seeds": []}}
                    )
                    clock[0] = 118.3
                    expected = "budget_paused"
                else:
                    reply = await sdk.call_tool("prepare_learning_question", {"seed_id": "seed"})
                    expected = "accepted"
                assert not reply.is_error, reply
                reply = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": "seed",
                        "result": {"decision": "no_candidate", "reason": "Bounded."},
                    },
                )
                assert not reply.is_error and reply.structured_content["status"] == expected, reply

        assert request() == 200  # The model call that issued the tool action is settled.
        asyncio.run(act())
        assert request() == 409, (
            "A known native terminal must not start a paid empty acknowledgment"
        )
        abort()
        raise AssertionError("The qualified transport must finish without requiring a model reply")

    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", process)
    scope = PursuitDispatch(
        "learning-test",
        lambda *args: reservations.append(args),
        lambda *args, **kwargs: settlements.append(kwargs),
        lambda: SimpleNamespace(deadline=datetime.now(UTC) + timedelta(minutes=10)),
        False,
        lambda: None,
    )
    request = LearningDiscoveryRequest(
        learning_run_id="same-learning",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="entry-0",
                object_id="project",
                object_name="Project",
                dimension="ownership",
                statement="Ownership remains qualified.",
            ),
        ),
    )
    provider = CodexCliProvider(config, tool_runner=calls.pursuit_transport.runner("ask"))
    try:
        with pursuit_dispatch(scope):
            provider.run_learning_pass_with_tools(request, lambda _: ("seed",), lambda _: question)
            assert len(checkpoints) == 1 and not outcomes
            clock[0] = 200
            provider.run_learning_pass_with_tools(
                request,
                lambda _: ("seed",),
                lambda _: question,
                resume_seed_ids=("seed",),
            )
        assert len(checkpoints) == len(outcomes) == 1
        assert len(upstream) == len(reservations) == len(settlements) == 2
        assert all(settlement["known"] for settlement in settlements)
        budget = calls.budget.snapshot()
        assert budget["physical_calls"] == budget["reported_input_calls"] == 2
        assert budget["in_flight_calls"] == budget["unknown_input_calls"] == 0
        assert not (calls.directory / "blocked.json").exists()
    finally:
        calls.close()
