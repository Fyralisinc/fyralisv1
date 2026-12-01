"""Exercise the real lead producer through both provider consumers, including post-Search."""

import json
from types import SimpleNamespace

import httpx2
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName
from fyralis.semantic_loop.types import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    SemanticInformationNeed,
    SemanticSearchContext,
    SemanticSearchRequest,
    SemanticSearchResult,
)
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize("searched", [False, True])
@pytest.mark.parametrize("transport", ["responses", "native"])
def test_complete_unread_answer_survives_both_actual_renderers(transport, searched):
    base = _request()
    statement = (
        "Recorded planning detail. " * 28
        + "Early recurring costs conflict with partner readiness. "
        + "Approval is not established. " * 8
    )
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="known-answer"),
        entry_version_id="known-v1",
        dimension="What constrains the partner plan?",
        statement=statement,
        supporting_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="unread"),),
    )
    searches = (
        (
            SemanticSearchResult(
                ordinal=1,
                request=SemanticSearchRequest(questions=("partner constraints",)),
                results=SemanticSearchContext(),
                result_count=0,
                new_result_count=0,
                information_needs=(
                    SemanticInformationNeed(
                        ordinal=1,
                        question="partner constraints",
                        programs_attempted=1,
                    ),
                ),
            ),
        )
        if searched
        else ()
    )
    turn = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.SEARCH_MEMORY, SemanticToolName.ANSWER),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            ),
            "search_results": searches,
            "remaining_search_rounds": 0 if searched else 1,
            "context": base.context.model_copy(
                update={
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "question": "Compare the original source records for the partner plan."
                        }
                    )
                }
            ),
        }
    )
    if transport == "responses":
        provider = AskResponsesProvider(
            CodexCliConfig(),
            invoke=lambda *_: pytest.fail("No model"),
            client=httpx2.Client(transport=httpx2.MockTransport(lambda _: pytest.fail("No HTTP"))),
        )
        prompt = provider.render_prompt(turn)
        packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
        provider.preflight(turn)
        provider.close()
    else:
        provider = CodexCliProvider(CodexCliConfig())
        session = SimpleNamespace(
            start=lambda: None,
            dispatched=False,
            completed=False,
            turn=SimpleNamespace(current_turn=lambda: turn),
        )
        packet = provider._goal_reasoning_tools(session)["read_goal_reasoning"]({})[
            "context_delta"
        ]["source_leads"]["replace"]
        packet = {"source_leads": packet}
    lead = packet["source_leads"][0]
    assert lead["excerpt"] == statement
    assert lead["unread_original_references"] == ["unread"]
