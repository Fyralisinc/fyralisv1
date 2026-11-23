"""Advertised State support expands through the actual native journaled Search boundary."""

import asyncio
from contextlib import closing

from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.goals.test_goal_connection_flow import publish_state
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_goal_outcome_service import outcomes as outcomes
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url


def test_advertised_original_uses_canonical_acquisition_without_model_cursor(maintained):
    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    source = publish_state(
        app, reader, owner, "Rook navigation-seam certificate evidence remains qualified. " * 80, 1
    )
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "native-source-lead")
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    observed = []

    async def actor(sdk):
        packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        loaded = {v["handle"] for v in packet["original_sources"]}
        leads = packet["context_delta"]["source_leads"]["replace"]
        lead = next(v for v in leads if "navigation-seam" in v.get("excerpt", ""))
        handle = next(h for h in lead["original_references"] if h not in loaded)
        page = (await sdk.call_tool("read_goal_source", {"source": handle})).structured_content
        assert page.get("status") != "rejected", page
        assert "context_update" in page
        assert page["offset"] == 0
        text = page["content"]
        while page["next_offset"] is not None:
            page = (
                await sdk.call_tool(
                    "read_goal_source", {"source": handle, "continuation": page["continuation"]}
                )
            ).structured_content
            text += page["content"]
        observed.append(text)

    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
        )
    ) as session:
        tools = provider._goal_reasoning_tools(session)
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:

            async def drive():
                # The existing helper accepts CLI-shaped settings; this server is local only.
                import httpx2
                from mcp.client.session import ClientSession
                from mcp.client.streamable_http import streamable_http_client

                async with (
                    httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
                    streamable_http_client(server.url, http_client=http) as streams,
                    ClientSession(*streams) as sdk,
                ):
                    await sdk.initialize()
                    await actor(sdk)

            asyncio.run(drive())
        assert len(session.turn.current_turn().search_results) == 1
    assert observed == [source.candidate.content]
    assert not model.requests


def test_structured_outcome_publishes_and_replays_without_duplicate_citations(
    outcomes, monkeypatch
):
    from fyralis.answering.goal_outcome_types import GoalOutcomeEvaluateRequest
    from fyralis.semantic_loop import AnswerCall, AnswerSegment
    from fyralis_evaluation.goals.outcome_cases import OUTCOMES, source

    app, model, reader, goal, proposal, accept = outcomes
    accepted = app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    expectation = accepted.acceptance.expectation_id
    source(app, reader, OUTCOMES["main"], "structured-only-outcome")
    original = model.deliberate
    authored = []

    def semantic_only(turn):
        response = original(turn)
        if turn.goal_outcome_context is not None and isinstance(response.calls[0], AnswerCall):
            call = response.calls[0]
            authored.append(call.goal_outcome)
            response = response.model_copy(
                update={
                    "calls": (
                        call.model_copy(
                            update={
                                "segments": (
                                    AnswerSegment(
                                        text="Outcome assessment.",
                                        factual=False,
                                        citation_handles=(),
                                    ),
                                )
                            }
                        ),
                    )
                }
            )
        return response

    monkeypatch.setattr(model, "deliberate", semantic_only)
    command = GoalOutcomeEvaluateRequest(command_id="structured-only", expected_assessment_id=None)
    result = app.goal_outcomes.evaluate(reader, goal.goal_id, expectation, command)
    assert result.status == "completed"
    detail = authored[-1]
    answer = app.goal_outcomes.read_evaluation(
        reader, goal.goal_id, expectation, result.assessment_id
    ).answer
    assert answer.goal_outcome == detail
    assert answer.segments[0].text == "Outcome assessment."
    assert [s.text for s in answer.segments[1:]] == [
        f"Execution ({detail.execution_outcome}): {detail.execution_summary}",
        f"Immediate effect ({detail.immediate_effect.status}): {detail.immediate_effect.summary}",
        f"Parent effect ({detail.parent_effect.status}): {detail.parent_effect.summary}",
        "Observation limits: " + detail.observation_sufficiency + " " + detail.concurrent_changes,
        "Review: " + detail.disposition + ". " + detail.disposition_reason,
    ]
    assert all(s.citations for s in answer.segments[1:])
    calls = len(model.requests)
    assert app.goal_outcomes.evaluate(reader, goal.goal_id, expectation, command).replayed
    assert len(model.requests) == calls
