"""Actual transport stopping and lossless, authorized Learning page retries; no model."""

import asyncio
import copy
import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.providers.test_learning_delivery_budget import _connect, _large_view, merge_page
from tests.providers.test_learning_phase_deadlines import _question


def test_durable_checkpoint_stops_a_nonfinishing_process_and_resumes_only_pending(tmp_path):
    clock, checkpoints, completed, contacts, events, authorized = [0.0], [], {}, [], [], []
    budgets = []
    first = _question()
    seeds = ("seed-1", "seed-2")

    def checkpoint(payload):
        receipt = {
            "status": "budget_paused",
            "checkpoint": {
                "paused_seed_ids": [seed for seed in seeds if seed not in completed],
                "completed_seed_ids": list(completed),
            },
        }
        checkpoints.append((copy.deepcopy(payload), copy.deepcopy(receipt)))
        return receipt

    def prepare(seed):
        authorized.append(seed)
        context = first.initial.model_copy(
            update={
                "seed_id": seed,
                "working_explanation": "A bounded supported account.",
            }
        )

        def submit(output):
            assert seed not in completed, "A committed result must never be repeated"
            completed[seed] = output
            if seed == seeds[0]:
                clock[0] = 240.0
            return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

        return replace(
            first,
            initial=context,
            current=lambda: context,
            submit=submit,
            outcome=lambda: completed.get(seed),
            checkpoint_budget=checkpoint,
        )

    def forbidden(*args, **kwargs):
        raise AssertionError("No provider, model or retained database is authorized")

    def runner(command, prompt, workspace, timeout, environment, abort):
        contacts.append(True)
        # Reproduce the full 240s deadline with a fake session clock. The real child
        # deliberately never finalizes its first turn, with a short fail-fast safety cap.
        assert timeout == 240
        script = """
import asyncio, json, time
from pathlib import Path
from tests.support.native_mcp import client
async def run():
    async with client(COMMAND, ENVIRONMENT) as sdk:
        if FIRST:
            selected = await sdk.call_tool('select_learning_questions', {'result': {'seeds': []}})
            assert not selected.is_error
        else:
            prepared = await sdk.call_tool('prepare_learning_question', {'seed_id': SEED})
            assert not prepared.is_error
        accepted = await sdk.call_tool('submit_learning_result', {
            'seed_id': SEED, 'result': {'decision': 'no_candidate', 'reason': 'Bounded result.'}})
        assert accepted.structured_content['status'] == 'accepted', accepted
        if FIRST:
            paused = await sdk.call_tool('prepare_learning_question', {'seed_id': 'seed-2'})
            assert paused.structured_content['status'] == 'budget_paused', paused
            time.sleep(60)  # No final model acknowledgement, even though the tool succeeded.
        else:
            Path(RESPONSE).write_text('{}')
asyncio.run(run())
"""
        bindings = {
            "COMMAND": list(command),
            "ENVIRONMENT": environment,
            "FIRST": len(contacts) == 1,
            "SEED": seeds[len(contacts) - 1],
            "RESPONSE": command[command.index("--output-last-message") + 1],
        }
        setup = "\n".join(f"{key} = {value!r}" for key, value in bindings.items())
        root = Path(__file__).resolve().parents[2]
        budget = ConversationBudget(calls=1, input_bytes=200_000_000, input_tokens=50_000_000)
        budgets.append(budget)
        ordinal = budget.begin_call(prompt, b"{}", input_token_reservation=100)
        try:
            result = _run_process(
                (sys.executable, "-c", setup + "\n" + script),
                "",
                workspace,
                4,
                child_environment={
                    "PYTHONPATH": os.pathsep.join((str(root / "src"), str(root))),
                    "PYTHONDONTWRITEBYTECODE": "1",
                },
                abort=abort,
                diagnostic_sink=events.append,
            )
        finally:
            budget.finish_call(ordinal)
        assert result.returncode == 0, result.stderr
        return result

    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=240), runner=forbidden, tool_runner=runner
    )
    request = LearningDiscoveryRequest(
        learning_run_id="contact-stop",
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
    started = time.monotonic()
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        provider.run_learning_pass_with_tools(request, lambda _: seeds, prepare)
        assert time.monotonic() - started < 4
        assert list(completed) == [seeds[0]] and authorized == [seeds[0]]
        assert len(checkpoints) == 1
        assert checkpoints[0][1]["checkpoint"] == {
            "paused_seed_ids": [seeds[1]],
            "completed_seed_ids": [seeds[0]],
        }
        assert not any(e["event"] == "process_timeout" for e in events)
        assert any(e.get("error_type") == "LearningBudgetPaused" for e in events)
        held = budgets[0].snapshot()
        assert held["unknown_input_calls"] == 1 and held["in_flight_calls"] == 0
        assert held["reserved_input_tokens"] == 100
        with pytest.raises(ConversationAllowanceExceeded):
            budgets[0].begin_call("retry", b"{}")
        assert budgets[0].snapshot() == held
        pid = next(e["pid"] for e in events if e["event"] == "process_started")
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
        saved_first = completed[seeds[0]]
        clock[0] = 0.0
        provider.run_learning_pass_with_tools(
            request, forbidden, prepare, resume_seed_ids=(seeds[1],)
        )
    assert tuple(completed) == seeds and completed[seeds[0]] is saved_first
    assert authorized == list(seeds) and len(contacts) == 2 and len(checkpoints) == 1
    assert budgets[0].snapshot() == held


def test_repeated_page_is_compact_but_explicit_restore_is_lossless_and_authorized():
    view, calls, checks, allowed = _large_view(), [], [], [True]

    def prepare(arguments):
        calls.append(arguments)
        return copy.deepcopy(view)

    def authorize(arguments):
        checks.append(copy.deepcopy(arguments))
        if not allowed[0]:
            raise ValueError("Saved material support was withdrawn")
        return {"binding": "frozen-question-1"}

    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "prepare_learning_question": prepare,
            "_material_authorize": authorize,
        },
    ) as server:

        async def actor(sdk):
            first = (
                await sdk.call_tool(
                    "prepare_learning_question",
                    {
                        "seed_id": "seed",
                    },
                )
            ).structured_content
            retry = {"seed_id": "seed", "continuation": first["page"]}
            reused = (await sdk.call_tool("prepare_learning_question", retry)).structured_content
            assert reused["fields"] == {} and reused["page"] == first["page"]
            assert reused["continuation"] == first["continuation"]
            assert len(json.dumps(reused)) < 2000
            assert "restore" in reused["instruction"]
            for extra in ({}, {"view": "restore"}):
                allowed[0] = False
                denied = await sdk.call_tool("prepare_learning_question", {**retry, **extra})
                assert denied.is_error and "withdrawn" in denied.content[0].text
            allowed[0] = True
            restored = (
                await sdk.call_tool(
                    "prepare_learning_question",
                    {
                        **retry,
                        "view": "restore",
                    },
                )
            ).structured_content
            assert restored["fields"] == first["fields"]
            assert restored["page"] == first["page"]
            rebuilt = {}
            page = restored
            while True:
                merge_page(rebuilt, page["fields"])
                if page["continuation"] is None:
                    break
                page = (
                    await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": "seed",
                            "continuation": page["continuation"],
                        },
                    )
                ).structured_content
                assert page["fields"]
            assert rebuilt == view and page["complete"]
            assert len(calls) == 1 and len(checks) >= 6
            # Losing the whole receiver context after all pages were delivered must
            # still restore the full view through ordinary forward continuations.
            page = (
                await sdk.call_tool(
                    "prepare_learning_question",
                    {
                        "seed_id": "seed",
                        "view": "restore",
                    },
                )
            ).structured_content
            full = {}
            while True:
                merge_page(full, page["fields"])
                if page["continuation"] is None:
                    break
                page = (
                    await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": "seed",
                            "continuation": page["continuation"],
                        },
                    )
                ).structured_content
                assert page["fields"]
            assert full == view and len(calls) == 2

        asyncio.run(_connect(server, actor))
