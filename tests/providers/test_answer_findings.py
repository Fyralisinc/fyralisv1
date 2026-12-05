"""Current product authoring must emit the qualifications it explicitly chooses."""

import json

import pytest

from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.product_ask_cli import parse_product_response
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName, SemanticTurnRequest
from tests.support.providers_codex_cli import _request


def finding_turn():
    value = json.loads(_request().model_dump_json())
    value["context"]["mode"] = "answer"
    value["context"]["trigger"] = {"mode": "answer", "question": "What does the report establish?"}
    value.update(
        mode=RunMode.QUESTION.value,
        question_findings=True,
        max_input_characters=200_000,
        capabilities=[RunCapability.ANSWER.value, RunCapability.SEARCH.value],
        allowed_tools=[SemanticToolName.ANSWER.value, SemanticToolName.SEARCH_MEMORY.value],
    )
    return SemanticTurnRequest.model_validate_json(json.dumps(value))


def test_qualifications_are_the_released_finding_not_discardable_author_notes():
    turn = finding_turn()
    result = parse_product_response(
        turn,
        json.dumps(
            {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "claim": "Recovery was reported complete.",
                                "conditions": [
                                    "Bulk recovery required the concurrency fix.",
                                    "Small batches were the alternative.",
                                ],
                                "uncertainty": ["Deployment of the release is unverified."],
                                "factual": True,
                                "basis": ["e1"],
                            }
                        ],
                        "coverage_statement": "The saved reports only.",
                    }
                ]
            }
        ),
    )
    assert result.calls[0].segments[0].text == (
        "Recovery was reported complete. Bulk recovery required the concurrency fix. "
        "Small batches were the alternative. Deployment of the release is unverified."
    )
    assert result.calls[0].segments[0].citation_handles == turn.model_evidence_handles
    assert "claim" in json.dumps(_strict_output_schema(turn))


@pytest.mark.parametrize(
    "bad",
    [
        {
            "claim": "Complete.",
            "conditions": [""],
            "uncertainty": [],
            "factual": True,
            "basis": ["e1"],
        },
        {"claim": "Complete.", "conditions": [], "factual": True, "basis": ["e1"]},
        {"text": "Complete.", "factual": True, "basis": ["e1"]},
    ],
)
def test_current_finding_contract_rejects_missing_or_untyped_qualification_decisions(bad):
    from fyralis.semantic_loop import SemanticModelProtocolError

    with pytest.raises(SemanticModelProtocolError):
        parse_product_response(
            finding_turn(),
            json.dumps(
                {"calls": [{"tool": "answer", "segments": [bad], "coverage_statement": "visible"}]}
            ),
        )


def test_unconditional_fact_and_historical_wire_remain_valid():
    turn = finding_turn()
    plain = {
        "claim": "The report lists the task complete.",
        "conditions": [],
        "uncertainty": [],
        "factual": True,
        "basis": ["e1"],
    }
    r = parse_product_response(
        turn,
        json.dumps(
            {"calls": [{"tool": "answer", "segments": [plain], "coverage_statement": "report"}]}
        ),
    )
    assert r.calls[0].segments[0].text == plain["claim"]
    old = turn.model_copy(update={"question_findings": False})
    r = parse_product_response(
        old,
        json.dumps(
            {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [{"text": plain["claim"], "factual": True, "basis": ["e1"]}],
                        "coverage_statement": "report",
                    }
                ]
            }
        ),
    )
    assert r.calls[0].segments[0].text == plain["claim"]


def test_explicit_api_adapter_uses_the_same_finding_compiler_without_network():
    from types import SimpleNamespace

    from fyralis.providers.ask_responses import AskResponsesProvider
    from fyralis.providers.codex_transport import CodexCliConfig

    def invoke(body, send):
        assert "claim" in json.dumps(body["text"]["format"]["schema"])
        assert "not internal notes" in body["instructions"]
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
                                            "segments": [
                                                {
                                                    "claim": "A direction was proposed.",
                                                    "conditions": [
                                                        "Acceptance must precede deployment."
                                                    ],
                                                    "uncertainty": ["Adoption is unverified."],
                                                    "factual": True,
                                                    "basis": ["e1"],
                                                }
                                            ],
                                            "coverage_statement": "Recorded proposal.",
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
    result = provider.deliberate(finding_turn())
    assert result.calls[0].segments[0].text == (
        "A direction was proposed. Acceptance must precede deployment. Adoption is unverified."
    )


@pytest.mark.parametrize("field", ["claim", "conditions", "uncertainty"])
def test_quote_markers_in_any_finding_part_keep_their_source(field):
    from fyralis.providers.question_quotes import passages

    turn = finding_turn()
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(
                        update={"question": "Quote the original passage."}
                    )
                }
            )
        }
    )
    marker = next(iter(passages(turn)))
    row = {
        "claim": "The source says:",
        "conditions": [],
        "uncertainty": [],
        "factual": True,
        "basis": [],
    }
    if field == "claim":
        row[field] = "[[quote:" + marker + "]]"
    else:
        row[field] = ["[[quote:" + marker + "]]"]
    result = parse_product_response(
        turn,
        json.dumps(
            {
                "calls": [
                    {"tool": "answer", "segments": [row], "coverage_statement": "The original."}
                ]
            }
        ),
    )
    assert "Atlas is approved." in result.calls[0].segments[0].text
    assert result.calls[0].segments[0].citation_handles == turn.model_evidence_handles


def test_qualified_contract_cannot_fall_back_to_an_unbounded_generic_turn():
    from pydantic import ValidationError

    value = json.loads(finding_turn().model_dump_json())
    value["max_input_characters"] = None
    with pytest.raises(ValidationError, match="bounded question"):
        SemanticTurnRequest.model_validate_json(json.dumps(value))


@pytest.mark.parametrize("mixed_state_basis", (False, True))
def test_nonfactual_basis_has_actionable_feedback_and_explicit_correction(mixed_state_basis):
    from fyralis.semantic_loop import SemanticModelProtocolError, repair_diagnostic_guidance

    turn = finding_turn()
    if mixed_state_basis:
        from tests.providers.test_state_answer_assembly import assembly_turn

        turn = assembly_turn().model_copy(update={"question_state_composition": True})
    segment = {
        "claim": "Prioritize the launch because security sign-off is missing.",
        "conditions": [],
        "uncertainty": [],
        "factual": False,
        "basis": ["recovery-v1", "e1"] if mixed_state_basis else ["e1"],
    }
    payload = {
        "calls": [{"tool": "answer", "segments": [segment], "coverage_statement": "visible"}]
    }
    with pytest.raises(SemanticModelProtocolError) as error:
        parse_product_response(turn, json.dumps(payload))
    assert error.value.issues == ("answer_nonfactual_basis_requires_factual_true_or_empty_basis",)
    assert "set factual=true" in repair_diagnostic_guidance(error.value.issues[0])
    segment["factual"] = True
    corrected = parse_product_response(turn, json.dumps(payload))
    assert corrected.calls[0].segments[0].citation_handles == turn.model_evidence_handles
    segment.update(factual=False, basis=[], claim="Consider a short check-in.")
    advice = parse_product_response(turn, json.dumps(payload))
    assert advice.calls[0].segments[0].citation_handles == ()
