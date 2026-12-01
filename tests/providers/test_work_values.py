"""Proposed typed inputs cross the strict wire without becoming native authority."""

import json

import httpx2
import pytest
from pydantic import ValidationError

from fyralis.providers.ask_responses import AskResponsesProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.message_wire import parse, schema
from fyralis.semantic_loop.types import MessageInterpretation
from tests.providers.test_message_wire import turn as message_turn


def turn(message):
    return message_turn(message).model_copy(update={"question_work_available": True})


def proposal(message, rows):
    return {
        "work_outcome": "Keep supplier exceptions current",
        "work_passage": message,
        "work_kind": "maintain_outcome",
        "work_values": rows,
    }


def test_native_old_bytes_and_closed_provider_rows_preserve_exact_literal_types():
    old = MessageInterpretation(
        work_outcome="Read case", work_passage="Read case", work_kind="execute"
    )
    assert "work_values" not in old.model_dump_json()
    message = "Keep the report current until 2026-10-30T12:00:00+00:00."
    expected = {
        "ends_at": "2026-10-30T12:00:00+00:00",
        "count": 2,
        "include_pending": False,
        "source_ids": ["PO-1", "PO-2"],
    }
    result = parse(
        turn(message),
        proposal(
            message,
            [{"key": key, "value_json": json.dumps(value)} for key, value in expected.items()],
        ),
    )
    assert result.work_values == expected and type(result.work_values["count"]) is int
    assert "work_values" in schema(turn(message))["required"]
    assert (
        schema(turn(message))["properties"]["work_values"]["items"]["additionalProperties"] is False
    )
    for bad in (
        [{"key": "ends_at", "value_json": "NaN"}],
        [{"key": "a", "value_json": "1"}, {"key": "a", "value_json": "2"}],
        [{"key": "a", "value_json": "true", "authority": "allow"}],
        {"ends_at": "2026-10-30"},
    ):
        with pytest.raises(ValueError):
            parse(turn(message), proposal(message, bad))
    with pytest.raises(ValidationError):
        MessageInterpretation(work_values={"ends_at": "2026-10-30"})
    with pytest.raises(ValidationError):
        MessageInterpretation(
            work_control="cancel", work_id="W1", work_passage="Cancel W1", work_values={"count": 2}
        )
    with pytest.raises(ValidationError):
        MessageInterpretation.model_validate_json(
            json.dumps({**old.model_dump(), "work_values": {"long": "x" * 64001}})
        )


def test_actual_responses_request_schema_and_decoder_forward_values_without_cli():
    message = "Keep supplier exceptions current until 2026-10-30T12:00:00+00:00."
    calls = []

    response_call = {
        "tool": "answer",
        "message_interpretation": proposal(
            message,
            [
                {
                    "key": "ends_at",
                    "value_json": json.dumps("2026-10-30T12:00:00+00:00"),
                }
            ],
        ),
        "segments": [
            {
                "text": "I can prepare that bounded work.",
                "factual": False,
                "basis": [],
            }
        ],
        "coverage_statement": "Proposed inputs remain subject to native admission.",
    }

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        assert "value_json" in json.dumps(body["text"]["format"]["schema"])
        assert "untrusted input" in body["instructions"]
        return httpx2.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": json.dumps({"calls": [response_call]})}
                        ],
                    }
                ],
            },
        )

    provider = AskResponsesProvider(
        CodexCliConfig(model="gpt-6-luna"),
        invoke=lambda body, send: send(body),
        client=httpx2.Client(transport=httpx2.MockTransport(respond)),
        runner=lambda *_: pytest.fail("No CLI or live model"),
    )
    try:
        result = provider.deliberate(turn(message))
        assert result.calls[0].message_interpretation.work_values == {
            "ends_at": "2026-10-30T12:00:00+00:00"
        }
        assert len(calls) == 1
    finally:
        provider.close()
