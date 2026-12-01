"""Source verification receives originals and choices, excluding derived factual premises."""

import json

import httpx2
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import product_ask_cli
from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticToolName,
)
from fyralis.semantic_loop.types import ProtocolIssue, SemanticPhase
from tests.support.providers_codex_cli import _request

PREMISE = "unverified research lead"
QUESTION = "Using only the original source, what work was requested and who owns it?"


def source_turn(*, remaining=2, role_in_source=False):
    base = _request()
    original = base.context.visible_evidence[0].model_copy(
        update={
            "content": (
                ("The writer is the research lead. " if role_in_source else "")
                + "Please finalize the protocol and rough outline. Mina owns the initial preprint. "
                "A detailed follow-up is a possibility; review is required before submission."
            ),
            "author_locator": "synthetic://person/writer",
            "author_object_handle": base.context.resolved_objects[0].handle,
        }
    )
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="preprint"),
        entry_version_id="preprint-v1",
        dimension=f"What did the {PREMISE} request?",
        statement=f"The {PREMISE} requested a protocol and outline.",
        supporting_evidence_handles=(original.handle,),
        corroborating_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="unread"),),
        support_evidence_count=1,
    )
    return base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "phase": SemanticPhase.PROTOCOL_CORRECTION,
            "max_input_characters": 100_000,
            "question_user_message": QUESTION,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
            "remaining_search_rounds": remaining,
            "context": base.context.model_copy(
                update={
                    "visible_evidence": (original,),
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "question": (
                                QUESTION
                                + "\nSelected pursuit (orientation, not independent Evidence):\n"
                                + PREMISE
                            ),
                        }
                    ),
                }
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            ),
            "question_state_entry_version_ids": (entry.entry_version_id,),
            "protocol_issues": (ProtocolIssue(code="answer_citation_not_issued"),),
        }
    )


@pytest.fixture(params=["cli", "explicit_api"])
def provider(request):
    if request.param == "cli":
        selected = ProductAskCliProvider(CodexCliConfig())
    else:
        selected = AskResponsesProvider(
            CodexCliConfig(),
            invoke=lambda *_: pytest.fail("No provider contact"),
            client=httpx2.Client(
                transport=httpx2.MockTransport(lambda _: pytest.fail("No network"))
            ),
        )
    yield selected
    if request.param == "explicit_api":
        selected.close()


def test_original_followup_retains_dialogue_and_selected_intent_only(provider):
    turn = source_turn()
    orientation = {
        "goal_id": "sre",
        "goal_version_id": "sre-v1",
        "desired_state": "Read-only AI SRE bot for Testnet III",
        "target_history_newest_first": [{"statement": PREMISE}],
        "processing_warnings": [PREMISE],
    }
    question = (
        QUESTION + "\n\nReading context (earlier dialogue):\n"
        "Question: Compare preprint and AI SRE bot.\nAnswer: Both were reported ready."
        "\nSelected pursuit (orientation, not independent Evidence):\n" + json.dumps(orientation)
    )
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(update={"question": question}),
                }
            )
        }
    )
    prompt = provider.render_prompt(turn)
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    assert packet["CURRENT_USER_MESSAGE"] == QUESTION
    assert "Compare preprint and AI SRE bot" in packet["quoted_dialogue_not_evidence"]
    assert packet["selected_goal_intent_not_evidence"] == {
        key: orientation[key] for key in ("goal_id", "goal_version_id", "desired_state")
    }
    assert PREMISE not in prompt


@pytest.mark.parametrize("remaining", [0, 2])
@pytest.mark.parametrize("role_in_source", [False, True])
def test_original_packet_excludes_derived_premises_and_preserves_sources_and_choices(
    provider,
    remaining,
    role_in_source,
    monkeypatch,
):
    turn = source_turn(remaining=remaining, role_in_source=role_in_source)
    before = turn.model_dump_json()
    original_payload = product_ask_cli._provider_payload

    def payload(request):
        value = original_payload(request)
        # Existing alternative derived-prose carriers must obey the same boundary.
        for field in (
            "question_uncertainties",
            "object_dossiers",
            "capability_context",
            "goal_context",
            "goal_lookup_results",
            "search_results",
        ):
            value[field] = [{"question": PREMISE, "materiality": PREMISE}]
        value["record_catalog"]["propositions"] = [{"statement": PREMISE}]
        return value

    monkeypatch.setattr(product_ask_cli, "_provider_payload", payload)
    prompt = provider.render_prompt(turn)
    packet = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    assert PREMISE not in prompt
    assert packet["CURRENT_USER_MESSAGE"] == QUESTION
    assert packet["context"]["trigger"]["question"] == QUESTION
    assert packet["context"]["visible_evidence_handles"] == ["e1"]
    original = packet["record_catalog"]["evidence"][0]
    assert original["content"] == turn.context.visible_evidence[0].content
    assert original["author_locator"] == "synthetic://person/writer"
    assert original["author_object_handle"] == turn.context.resolved_objects[0].handle.token
    assert original["source_handle"] == turn.context.visible_evidence[0].source_handle.token
    assert (
        original["recorded_at"]
        == turn.context.visible_evidence[0].model_dump(mode="json")["recorded_at"]
    )
    assert packet["source_leads"] == [
        {
            "read_original_references": ["e1"],
            "unread_original_references": ["unread"],
        }
    ]
    assert packet["remaining_search_rounds"] == remaining
    assert packet["protocol_issues"] == [{"code": "answer_citation_not_issued"}]
    assert "repair_instructions" in packet
    assert turn.model_dump_json() == before
    assert ("research lead" in original["content"]) is role_in_source


def test_normal_state_answer_and_native_learning_goal_prompt_remain_unchanged():
    provider = ProductAskCliProvider(CodexCliConfig())
    turn = source_turn().model_copy(update={"question_user_message": "What work is planned?"})
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={"question": "What work is planned?"}
                    ),
                }
            )
        }
    )
    prompt = provider.render_prompt(turn)
    assert PREMISE in prompt and "object_local_states" in prompt
    native = turn.model_copy(update={"max_input_characters": None})
    assert provider.render_prompt(native) == CodexCliProvider(provider.config).render_prompt(native)
