import json

import httpx2
import pytest

from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.message_wire import parse
from fyralis.semantic_loop import RunCapability, RunMode, SemanticToolName
from fyralis.semantic_loop.errors import SemanticModelProtocolError
from fyralis.semantic_loop.types import AnswerCall, AnswerSegment, MessageInterpretation
from tests.support.providers_codex_cli import _request


def turn(message=None):
    base = _request()
    return base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "question_user_message": message,
            "capabilities": frozenset({RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.ANSWER,),
        }
    )


@pytest.mark.parametrize(
    "kind,message",
    [
        ("update", "We tested failover yesterday; it did not pass."),
        ("correction", "Correction: that was staging, not production. What remains?"),
        ("suggestion", "I suggest a staging failover test before rollout."),
    ],
)
def test_current_message_interpretation_survives_answer_outcome(kind, message):
    interpretation = parse(
        turn(message),
        {
            "report_kind": kind,
            "report_passages": [message],
            "action": None,
        },
    )
    answer = AnswerCall(
        message_interpretation=interpretation,
        segments=(AnswerSegment(text="Understood.", factual=False),),
        coverage_statement="Current user report, not verified State.",
    )
    assert answer.outcome().message_interpretation == interpretation
    assert message in answer.model_dump_json()


def test_context_or_paraphrase_cannot_supply_a_report():
    with pytest.raises(SemanticModelProtocolError, match="not_verbatim"):
        parse(
            turn("What if failover passes?"),
            {
                "report_kind": "update",
                "report_passages": ["Failover passed."],
                "action": None,
            },
        )
    with pytest.raises(ValueError):
        parse(turn("Explain simply."), None)
    with pytest.raises(ValueError):
        MessageInterpretation(report_kind="none", report_passages=("A fact",))


def test_old_read_only_schema_and_serialization_are_unchanged():
    assert "message_interpretation" not in json.dumps(_strict_output_schema(turn()))
    assert parse(turn(), None) is None
    with pytest.raises(ValueError, match="not_requested"):
        parse(turn(), {"report_kind": "none", "report_passages": [], "action": None})
    answer = AnswerCall(
        segments=(AnswerSegment(text="Explain.", factual=False),),
        coverage_statement="No factual claim.",
    )
    assert "message_interpretation" not in answer.model_dump_json()


def test_existing_model_turn_interprets_and_answers_without_extra_dispatch():
    calls = []
    message = "Correction: this was staging. What remains?"

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        assert "Mixed messages" in body["instructions"]
        assert "CURRENT_USER_MESSAGE" in body["input"] and message in body["input"]
        assert "message_interpretation" in json.dumps(body["text"]["format"]["schema"])
        return httpx2.Response(
            200,
            json={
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
                                                "message_interpretation": {
                                                    "report_kind": "correction",
                                                    "report_passages": [
                                                        "Correction: this was staging."
                                                    ],
                                                    "action": None,
                                                },
                                                "segments": [
                                                    {
                                                        "text": "Given your correction, production needs checking.",
                                                        "factual": False,
                                                        "basis": [],
                                                    }
                                                ],
                                                "coverage_statement": "Conditional implication of your report.",
                                            }
                                        ],
                                    }
                                ),
                            }
                        ],
                    }
                ],
            },
        )

    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    )
    response = provider.deliberate(turn(message))
    assert response.calls[0].message_interpretation.report_kind == "correction"
    assert len(calls) == 1
    provider.close()


def test_quoted_conversation_cannot_change_source_or_personal_intent():
    from fyralis.semantic_loop.question_intent import (
        first_person_question,
        quotation_requested,
        requires_originals,
        source_references,
    )

    message = "Explain that more simply."
    context = "\n\nReading context (Conversation; a quoted passage, not independent evidence):\nI asked for a verbatim quote of STR-4366 and original sources."
    assert not requires_originals(message + context)
    assert not first_person_question(message + context)
    assert not quotation_requested(message + context)
    assert source_references(message + context) == ()
    assert requires_originals("Quote STR-4366 verbatim." + context)
