import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.semantic_loop import LearningHypothesisOutput
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.unified_learning_fixture import LearningFixture


def grounded_result(f):
    histories = f.context.trajectories
    cases = []
    grounding, falsification, counterexamples = [], [], []
    for history in histories:
        entry = history.entries[0]
        contrary = entry.statement.startswith("Comet")
        (counterexamples if contrary else grounding).append(history.trajectory_id)
        if contrary:
            falsification.append(history.trajectory_id)
        cases.append(
            dict(
                scope=entry.statement.split()[0] + " release",
                observations=[dict(entry_version_id=entry.entry_version_id, quote=entry.statement)],
                grounding=not contrary,
                falsification_test=contrary,
                counterexample=contrary,
            )
        )
    return LearningHypothesisOutput.model_validate_json(
        json.dumps(
            dict(
                decision="learned_belief",
                reason="Two releases show a bounded comparison; Comet limits it.",
                proposal=dict(
                    text="Atlas and Beacon approvals followed assignment of rollback receivers. "
                    "Comet remained blocked by checksum verification despite having a receiver; "
                    "ownership alone is not sufficient for approval in these reviewed releases.",
                    dimension="What does rollback ownership establish about release readiness?",
                ),
                assessment=dict(
                    claim_change="new",
                    comparison_unit="Individual reviewed release",
                    cases=cases,
                    case_separation="Distinct named releases on different dates.",
                    contribution="additional_understanding",
                    contribution_explanation="A bounded comparison.",
                    related_entry_version_ids=sorted(
                        entry.entry_version_id for history in histories for entry in history.entries
                    ),
                    owner_object_id=str(f.objects[0].object_id),
                    owner_reason="Qualifies Atlas readiness using compared releases.",
                ),
            )
        )
    )


@pytest.mark.parametrize("rewrite_during_repair", [False, True])
def test_real_state_search_and_grounded_submission_in_one_session(
    connection_factory, instant, rewrite_during_repair
):
    f = LearningFixture(connection_factory, instant)
    initial = f.context
    assert len(initial.trajectories) == 1
    assert any(owner.is_company_fallback for owner in initial.owner_candidates)
    calls = 0

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal calls
        calls += 1
        assert "UNIFIED LEARNING CONVERSATION" in prompt
        assert "call search_state_history with one to three concrete questions" in prompt
        assert "request one to three concrete Search questions" not in prompt
        assert "compare materially different mechanisms" in prompt
        assert "strongest unexamined alternative" in prompt
        assert "Comet release C9" not in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                listed = await session.list_tools()
                assert {t.name for t in listed.tools} == {
                    "search_state_history",
                    "submit_learning_result",
                }
                bad = await session.call_tool(
                    "search_state_history",
                    {"questions": ["rollback release readiness"], "tenant": "other"},
                )
                assert bad.is_error
                assert not f.search_receipts
                found = await session.call_tool(
                    "search_state_history",
                    {
                        "questions": ["rollback release readiness"],
                        "rationale": "Compare ownership with checksum readiness.",
                    },
                )
                assert f.context.search_rounds[0].rationale == (
                    "Compare ownership with checksum readiness."
                )
                assert not found.is_error, found
                assert len(f.context.trajectories) == 3
                repeated = await session.call_tool(
                    "search_state_history", {"questions": ["rollback release readiness"]}
                )
                assert repeated.structured_content["status"] == "rejected"
                valid = grounded_result(f).model_dump(
                    mode="json",
                    include={"decision", "reason", "assessment", "proposal", "search_questions"},
                )
                # The registered wire requires explicit nullable proposal fields.
                for field in ("capability", "novelty_reason", "reuse_investigation_id"):
                    valid["proposal"].setdefault(field, None)
                fabricated = json.loads(json.dumps(valid))
                fabricated["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = "fake"
                rejected = await session.call_tool("submit_learning_result", {"result": fabricated})
                assert rejected.structured_content["status"] == "rejected", rejected
                assert not f.submissions
                assert rejected.structured_content["remaining_repairs"] == 1
                assert rejected.structured_content["repair"]["issues"][0]["path"].endswith(
                    "/entry_version_id"
                )
                if rewrite_during_repair:
                    valid["proposal"]["text"] = "A completely different conclusion."
                result = await session.call_tool("submit_learning_result", {"result": valid})
                if rewrite_during_repair:
                    assert result.structured_content["status"] == "rejected", result
                    assert result.structured_content["remaining_repairs"] == 0
                    again = await session.call_tool("submit_learning_result", {"result": valid})
                    assert again.structured_content["status"] == "rejected"
                    assert not f.submissions
                    return
                assert result.structured_content["status"] == "accepted", result
                duplicate = await session.call_tool("submit_learning_result", {"result": valid})
                assert duplicate.structured_content == result.structured_content
                assert len(f.submissions) == 1
                after = await session.call_tool("search_state_history", {"questions": ["more"]})
                assert after.structured_content["status"] == "rejected"

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    if rewrite_during_repair:
        with pytest.raises(CodexCliProtocolError, match="without accepted submission"):
            CodexCliProvider(
                CodexCliConfig(), tool_runner=runner
            ).test_learning_hypothesis_with_tools(initial, f.search, f.submit, lambda: f.context)
        return
    output = CodexCliProvider(
        CodexCliConfig(), tool_runner=runner
    ).test_learning_hypothesis_with_tools(initial, f.search, f.submit, lambda: f.context)
    assert output.decision == "learned_belief"
    assert calls == 1
    assert len(output.assessment.cases) == 3


@pytest.mark.parametrize("ending", ['{"status":"completed"}', "invalid"])
def test_final_status_without_submission_cannot_count_as_learning(
    connection_factory, instant, ending
):
    f = LearningFixture(connection_factory, instant, sparse=True)

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        Path(command[command.index("--output-last-message") + 1]).write_text(ending)
        return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(CodexCliProtocolError, match="without accepted submission"):
        CodexCliProvider(CodexCliConfig(), tool_runner=runner).test_learning_hypothesis_with_tools(
            f.context, f.search, f.submit, lambda: f.context
        )


def test_submission_exception_cannot_repeat_a_possibly_committed_callback(
    connection_factory,
    instant,
):
    f = LearningFixture(connection_factory, instant, sparse=True)
    callback_calls = 0

    def submit(output):
        nonlocal callback_calls
        callback_calls += 1
        raise RuntimeError("Connection lost after a possible write")

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                payload = {
                    "result": {
                        "decision": "no_candidate",
                        "reason": "No new conclusion.",
                        "assessment": None,
                        "proposal": None,
                        "search_questions": [],
                    }
                }
                first = await session.call_tool("submit_learning_result", payload)
                assert first.is_error
                again = await session.call_tool("submit_learning_result", payload)
                assert again.structured_content["status"] == "rejected"
                assert callback_calls == 1

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(CodexCliProtocolError, match="without accepted submission"):
        CodexCliProvider(CodexCliConfig(), tool_runner=runner).test_learning_hypothesis_with_tools(
            f.context, f.search, submit, lambda: f.context
        )
