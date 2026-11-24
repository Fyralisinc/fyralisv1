"""Historical ambiguity survives correction composition in both existing Ask modes."""

import re

import pytest

from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from tests.providers.test_answer_findings import finding_turn


@pytest.mark.parametrize("originals", [False, True])
def test_ask_correction_guidance_preserves_earlier_ambiguous_meaning(originals):
    turn = finding_turn()
    context = turn.context.model_copy(
        update={
            "trigger": turn.context.trigger.model_copy(
                update={
                    "question": "Compare the original readings and correction."
                    if originals
                    else "What is currently known after the correction?",
                }
            )
        }
    )
    turn = turn.model_copy(update={"context": context, "question_state_composition": not originals})
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(turn)
    assert "Preserve consequential ambiguous wording from the earlier account literally" in prompt
    assert "Later terminology does not retroactively resolve the earlier meaning" in prompt
    assert "A correction changes the current claim" in prompt
    # Domain-specific examples belong to source records and tests, not shared policy.
    assert re.search(r"\b(?:tons|tonnes)\b", prompt) is None
