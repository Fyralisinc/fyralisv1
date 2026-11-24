"""Search repair must not prescribe the exact operation the host just rejected."""

import json

from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import (
    SearchCall,
    SemanticIssue,
    SemanticRepairScope,
    SemanticToolName,
)
from tests.providers.test_product_ask_cli import turn


def test_one_exact_original_overflow_has_actionable_rendered_correction():
    request = turn("Compare the recorded launch requirements.").model_copy(
        update={
            "repair_scope": SemanticRepairScope(
                original_ordinals=(1,),
                invalid_calls=(SearchCall(questions=("evidence:h_123456789012345678901234",)),),
                issues=(
                    SemanticIssue(
                        code=(
                            "search_result_budget_exceeded[max_results=40,max_characters=40000,"
                            "single_original=true]"
                        )
                    ),
                ),
                allowed_replacement_tools=(SemanticToolName.SEARCH_MEMORY, SemanticToolName.ANSWER),
            ),
        }
    )
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(request)
    payload = json.JSONDecoder().raw_decode(prompt.partition("QUESTION_RECORDS_JSON\n")[2])[0]
    feedback = payload["repair_instructions"]
    assert "Do not request this original again" in feedback
    assert "different issued original" in feedback
    assert "partial answer" in feedback
    assert "no Search round was consumed" in feedback
    assert "exactly ONE" not in feedback
