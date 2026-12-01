"""Current query composition reuses qualified findings; frozen literal assembly stays strict."""

import json

import pytest

from fyralis.semantic_loop import SemanticModelProtocolError, SemanticTurnRequest
from tests.providers.test_state_answer_assembly import answer, assembly_turn


def test_focused_state_composition_emits_claim_conditions_uncertainty_and_complete_support():
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    result = answer(
        turn,
        {
            "claim": "Recovery was reported complete.",
            "conditions": [
                "Bulk reset requires the limiter fix; small batches are the alternative."
            ],
            "uncertainty": ["Mainnet deployment remains unverified."],
            "factual": True,
            "basis": ["recovery-v1"],
        },
    )
    assert result.text == (
        "Recovery was reported complete. "
        "Bulk reset requires the limiter fix; small batches are the alternative. "
        "Mainnet deployment remains unverified."
    )
    assert result.state_entry_version_ids == ("recovery-v1",)
    assert result.citation_handles == turn.model_evidence_handles


def test_current_composition_also_retains_complete_state_selection():
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    assert answer(turn, {"state_answer": "recovery-v1"}).text == (
        turn.object_local_states[0].entries[0].statement
    )


def test_composition_is_explicit_and_cannot_use_an_unissued_state_version():
    turn = assembly_turn()
    assert "question_state_composition" not in turn.model_dump_json()
    invalid = json.loads(turn.model_dump_json())
    invalid.update(question_state_composition=True, question_state_answers=False)
    with pytest.raises(ValueError, match="requires bounded State answer assembly"):
        SemanticTurnRequest.model_validate_json(json.dumps(invalid))
    with pytest.raises(SemanticModelProtocolError, match="basis"):
        answer(
            turn.model_copy(update={"question_state_composition": True}),
            {
                "claim": "Recovery was reported complete.",
                "conditions": [],
                "uncertainty": [],
                "factual": True,
                "basis": ["unissued-v1"],
            },
        )


def test_composed_state_does_not_bypass_quote_authority_or_rewrite_literal_selection():
    from fyralis.providers.question_quotes import passages

    turn = assembly_turn()
    turn = turn.model_copy(
        update={
            "question_state_composition": True,
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={
                            "question": "Quote the original passage.",
                        }
                    ),
                }
            ),
        }
    )
    assert passages(turn), "Exercise quote authority rather than the no-quotes shortcut"
    owner = turn.object_local_states[0]
    text = "Recorded wording includes [[quote:unissued]] literally."
    turn = turn.model_copy(
        update={
            "object_local_states": (
                owner.model_copy(
                    update={"entries": (owner.entries[0].model_copy(update={"statement": text}),)}
                ),
            )
        }
    )
    assert answer(turn, {"state_answer": "recovery-v1"}).text == text
    with pytest.raises(SemanticModelProtocolError, match="not_issued"):
        answer(
            turn,
            {
                "claim": "A source says [[quote:unissued]].",
                "conditions": [],
                "uncertainty": [],
                "factual": True,
                "basis": ["recovery-v1"],
            },
        )
