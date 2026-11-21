"""Selected qualified knowledge is emitted intact, rather than rewritten."""

import json

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.product_ask_cli import parse_product_response
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    SemanticModelProtocolError,
    SemanticTurnRequest,
)
from tests.providers.test_answer_findings import finding_turn

STATEMENT = (
    "Recovery was reported complete. Bulk reset requires the concurrency fix; "
    "small batches are the alternative. Release deployment remains unverified."
)


def assembly_turn():
    value = json.loads(finding_turn().model_dump_json())
    value["question_state_answers"] = True
    turn = SemanticTurnRequest.model_validate_json(json.dumps(value))
    state = ObjectLocalStateContext(
        object_handle=RunHandle(kind=HandleKind.OBJECT, token="object-1"),
        entries=(
            ObjectLocalStateEntryContext(
                entry=ObjectLocalStateEntryHandle(token="recovery"),
                dimension="What conditions apply to reported recovery?",
                statement=STATEMENT,
                entry_version_id="recovery-v1",
                supporting_evidence_handles=turn.model_evidence_handles,
            ),
        ),
    )
    return turn.model_copy(update={"object_local_states": (state,)})


def answer(turn, segment):
    return (
        parse_product_response(
            turn,
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [segment],
                            "coverage_statement": "Recorded scope.",
                        }
                    ]
                }
            ),
        )
        .calls[0]
        .segments[0]
    )


def test_state_answer_preserves_complete_meaning_and_full_support():
    turn = assembly_turn()
    result = answer(turn, {"state_answer": "recovery-v1"})
    assert result.text == STATEMENT
    assert result.factual
    assert result.state_entry_version_ids == ("recovery-v1",)
    assert result.citation_handles == turn.model_evidence_handles
    assert "state_answer" in json.dumps(_strict_output_schema(turn))


@pytest.mark.parametrize(
    "segment",
    [
        {"state_answer": "unknown-version"},
        {"state_answer": "recovery-v1", "claim": "Recovery completed."},
        {
            "claim": "Recovery completed.",
            "conditions": [],
            "uncertainty": [],
            "factual": True,
            "basis": ["recovery-v1"],
        },
    ],
)
def test_selected_state_cannot_be_replaced_or_rewritten(segment):
    with pytest.raises(SemanticModelProtocolError):
        answer(assembly_turn(), segment)


def test_new_evidence_and_nonfactual_framing_keep_the_existing_finding_contract():
    turn = assembly_turn()
    assert (
        answer(
            turn,
            {
                "claim": "Atlas is approved.",
                "conditions": [],
                "uncertainty": [],
                "factual": True,
                "basis": ["e1"],
            },
        ).text
        == "Atlas is approved."
    )
    assert not answer(
        turn,
        {
            "claim": "Consider checking the pending release.",
            "conditions": [],
            "uncertainty": [],
            "factual": False,
            "basis": [],
        },
    ).factual


def test_verbatim_state_cannot_expand_embedded_quote_syntax():
    from fyralis.providers.question_quotes import passages

    turn = assembly_turn()
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={
                            "question": "Quote the original passage.",
                        }
                    ),
                }
            )
        }
    )
    assert passages(turn), "Exercise the quote expander, not its no-quotes shortcut"
    text = "Reported wording includes [[quote:unissued]] literally."
    owner = turn.object_local_states[0]
    entry = owner.entries[0].model_copy(update={"statement": text})
    turn = turn.model_copy(
        update={"object_local_states": (owner.model_copy(update={"entries": (entry,)}),)}
    )
    assert answer(turn, {"state_answer": "recovery-v1"}).text == text


def test_state_selection_is_available_to_the_inherited_api_adapter_without_network():
    from types import SimpleNamespace

    from fyralis.providers.ask_responses import AskResponsesProvider
    from fyralis.providers.codex_transport import CodexCliConfig

    def invoke(body, send):
        assert "state_answer" in json.dumps(body["text"]["format"]["schema"])
        assert "complete State answers" in body["instructions"]
        return {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps(
                                {
                                    "calls": [
                                        {
                                            "tool": "answer",
                                            "segments": [{"state_answer": "recovery-v1"}],
                                            "coverage_statement": "Existing qualified answer.",
                                        }
                                    ]
                                }
                            ),
                        }
                    ],
                }
            ],
            "usage": {"input_tokens": 10},
        }

    provider = AskResponsesProvider(
        CodexCliConfig(), invoke=invoke, client=SimpleNamespace(close=lambda: None)
    )
    assert provider.deliberate(assembly_turn()).calls[0].segments[0].text == STATEMENT


def test_current_and_native_learning_prompts_share_focused_answer_policy():
    from fyralis.providers.native_joint_policy import SEMANTIC_POLICY
    from fyralis.semantic_loop import RunMode
    from fyralis.semantic_loop.prompts import (
        STATE_ANSWER_GRANULARITY_GUIDANCE,
        trusted_instructions,
    )

    assert STATE_ANSWER_GRANULARITY_GUIDANCE in SEMANTIC_POLICY
    for mode in (RunMode.ASSIMILATE, RunMode.RECONCILE):
        for state_only in (False, True):
            assert STATE_ANSWER_GRANULARITY_GUIDANCE in trusted_instructions(
                mode, state_only=state_only
            )


def test_assembly_marker_is_excluded_from_old_json_and_requires_bounded_findings():
    turn = finding_turn()
    assert "question_state_answers" not in turn.model_dump_json()
    value = json.loads(turn.model_dump_json())
    value.update(question_state_answers=True, question_findings=False)
    with pytest.raises(ValueError, match="bounded finding contract"):
        SemanticTurnRequest.model_validate_json(json.dumps(value))
