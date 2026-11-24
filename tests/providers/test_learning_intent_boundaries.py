"""Native interaction oracles from workflow requirements, without model or retained DB calls."""

import asyncio
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.semantic_loop.errors import SemanticHostDefect
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryRequest,
    LearningFrontierEntry,
)
from tests.providers.test_goal_source_prerequisites import NativeSession, _case
from tests.providers.test_learning_native_host_fault_contract import _assert_abort_before_feedback
from tests.providers.test_learning_selection_preparation import _question
from tests.support.native_mcp import client
from tests.support.semantic_loop_learning_maintenance_review import fixture


@pytest.mark.parametrize("path", ["shared", "goal_only"])
@pytest.mark.parametrize(
    "terminal",
    [
        b"not json",
        b'{"status":"wrong"}',
        b'{"status":"completed","extra":true}',
        b'{"status":"completed"}',
    ],
)
def test_native_terminal_bytes_are_checked_after_acknowledgement(path, terminal):
    acknowledged = []
    original = _question()
    context = original.initial.model_copy(
        update={
            "target_entry_version_id": None,
            "working_explanation": "The bounded account is saved.",
        }
    )

    def submit(value):
        acknowledged.append(value)
        return {"status": "accepted", "outcome": {"disposition": "no_candidate"}}

    question = replace(
        original,
        initial=context,
        current=lambda: context,
        submit=submit,
        outcome=lambda: object() if acknowledged else None,
    )
    turn, answer = _case()
    goal = NativeSession(turn)

    def forbidden(*args, **kwargs):
        raise AssertionError("No real model or company contact")

    def driver(command, prompt, workspace, timeout, environment, abort):
        async def actor():
            async with client(command, environment) as sdk:
                if path == "shared":
                    chosen = await sdk.call_tool(
                        "select_learning_questions",
                        {
                            "result": {"seeds": []},
                        },
                    )
                    assert not chosen.is_error
                    accepted = await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "seed_id": "seed",
                            "result": {
                                "decision": "no_candidate",
                                "reason": "Keep the qualified account.",
                            },
                        },
                    )
                    assert accepted.structured_content["status"] == "accepted"
                else:
                    await sdk.call_tool("read_goal_reasoning", {})
                    missing = (
                        await sdk.call_tool(
                            "submit_goal_reasoning",
                            {
                                "result": answer,
                            },
                        )
                    ).structured_content
                    assert missing["status"] == "rejected"
                    for source in ("e1", "e_human", "e_condition"):
                        page = await sdk.call_tool("read_goal_source", {"source": source})
                        assert not page.is_error and page.structured_content["next_offset"] is None
                    accepted = await sdk.call_tool("submit_goal_reasoning", {"result": answer})
                    assert accepted.structured_content["status"] == "completed"

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_bytes(terminal)
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=driver)

    def invoke():
        if path == "shared":
            request = LearningDiscoveryRequest(
                learning_run_id="intent-terminal",
                frontier_entries=(
                    LearningFrontierEntry(
                        learning_sequence=1,
                        entry_id="entry",
                        entry_version_id="entry-0",
                        object_id="project",
                        object_name="Project",
                        dimension="status",
                        statement="The observation is qualified.",
                    ),
                ),
            )
            provider.run_learning_pass_with_tools(request, lambda _: ("seed",), lambda _: question)
        else:
            provider.run_goal_reasoning_with_tools(goal)

    if terminal == b'{"status":"completed"}':
        invoke()
    else:
        with pytest.raises(CodexCliProtocolError, match="final status"):
            invoke()
    # Execution failure cannot undo a previously acknowledged semantic effect.
    assert len(acknowledged if path == "shared" else goal.accepted) == 1


def test_inquiry_lookup_host_defect_aborts_before_model_feedback(tmp_path):
    def broken(query):
        raise SemanticHostDefect("The trusted inquiry lookup failed")

    _assert_abort_before_feedback(
        tmp_path,
        "lookup_investigations",
        {
            "query": {
                "seed_id": "seed",
                "question": "What is missing?",
                "resolution_need": "Confirmation",
            }
        },
        lookup_investigations=broken,
        learning_pass_tools={"select_learning_questions": lambda _: {"seed_ids": []}},
    )


def test_standalone_targeted_mistake_receives_actionable_correction_then_accepts():
    request, correct = fixture()
    accepted = []

    def driver(command, prompt, workspace, timeout, environment, abort):
        async def actor():
            async with client(command, environment) as sdk:
                wrong = (
                    await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "result": {
                                "decision": "no_candidate",
                                "reason": "A targeted belief needs a disposition.",
                                "search_questions": [],
                                "assessment": None,
                                "proposal": None,
                            }
                        },
                    )
                ).structured_content
                assert wrong["status"] == "rejected"
                assert wrong["code"] == "submission_format_invalid"
                assert wrong["issues"][0]["path"] == "/result/decision"
                assert "explicit disposition" in wrong["issues"][0]["message"]
                assert wrong["remaining_corrections"] == 2
                assert not accepted
                fixed = (
                    await sdk.call_tool(
                        "submit_learning_result",
                        {
                            "result": correct.model_dump(
                                mode="json",
                                exclude={
                                    "capability_review",
                                    "request_assessment",
                                    "human_question",
                                    "read_coverage",
                                    "grounding_trajectory_ids",
                                    "falsification_trajectory_ids",
                                    "counterexample_trajectory_ids",
                                },
                            ),
                        },
                    )
                ).structured_content
                assert fixed["status"] == "accepted", fixed

        asyncio.run(actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_bytes(
            b'{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    def submit(value):
        accepted.append(value)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=driver)
    output = provider.test_learning_hypothesis_with_tools(
        request,
        lambda *_: {},
        submit,
        lambda: request,
    )
    assert output == correct and accepted == [correct]


def test_inquiry_lookup_model_mistake_can_correct_in_same_native_contact():
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from tests.providers.test_goal_context_pagination import connection

    calls = []

    def lookup(query):
        calls.append(dict(query))
        if "question" not in query:
            raise ValueError("Provide the question whose resolution need is being compared")
        return {"items": [{"investigation_id": "known-inquiry"}], "next_offset": None}

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            wrong = await sdk.call_tool("lookup_investigations", {"query": {"seed_id": "seed"}})
            assert wrong.structured_content["status"] == "rejected"
            assert "question" in wrong.structured_content["reason"]
            corrected = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {
                        "seed_id": "seed",
                        "question": "Who confirms capacity?",
                        "resolution_need": "Current allocation confirmation",
                    }
                },
            )
            assert corrected.structured_content["items"] == [{"investigation_id": "known-inquiry"}]

    with CodexSearchMcpServer(
        None,
        lookup_investigations=lookup,
        learning_pass_tools={"select_learning_questions": lambda _: {}},
    ) as server:
        command, environment = connection(server)
        asyncio.run(actor(command, environment))
        server.raise_if_host_defect()
    assert len(calls) == 2


def test_staged_wire_fixture_omits_absent_optional_coverage_but_keeps_required_nulls():
    from jsonschema import Draft202012Validator

    from fyralis.providers.learning_wire import learning_hypothesis_schema
    from fyralis.semantic_loop import LearningReadCoverage
    from tests.providers.test_learning_effect_wire import _context
    from tests.providers.test_learning_exploration_stage import _output, _wire

    output = _output(_context(), "no_candidate")
    schema = learning_hypothesis_schema()
    absent = _wire(output)
    assert "read_coverage" not in absent
    assert absent["assessment"] is None and absent["proposal"] is None
    Draft202012Validator(schema).validate(absent)
    bounded = _wire(
        output.model_copy(
            update={
                "read_coverage": LearningReadCoverage(
                    mode="bounded",
                    limits=("Only the selected complete record was inspected.",),
                )
            }
        )
    )
    assert bounded["read_coverage"]["mode"] == "bounded"
    Draft202012Validator(schema).validate(bounded)
    assert not Draft202012Validator(schema).is_valid({**absent, "read_coverage": None})
