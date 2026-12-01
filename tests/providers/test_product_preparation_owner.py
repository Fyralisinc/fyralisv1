"""One pure prepared Product contact, shared by admission, accounting and transport."""

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import httpx2
import pytest

from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.model_budget import BudgetedModelAdapter
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import SemanticModelPreflightError, SemanticModelProtocolError
from tests.providers.test_product_ask_cli import turn
from tests.providers.test_product_ask_host_contract import overflow_turn


def answer_wire():
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {
                        "text": "The small independent subject remains pending.",
                        "factual": True,
                        "basis": ["version-small"],
                    }
                ],
                "coverage_statement": "The omitted subject remains an explicit gap.",
            }
        ]
    }


@pytest.mark.parametrize("route", ["cli", "budgeted-cli", "explicit-api"])
def test_one_actual_product_preparation_per_contact_with_exact_fitted_accounting(route):
    contacts = []

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        contacts.append((prompt, schema))
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(answer_wire())
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    if route == "explicit-api":
        from fyralis.providers.ask_responses import AskResponsesProvider

        def invoke(body, send):
            contacts.append(
                (body["instructions"] + "\n" + body["input"], body["text"]["format"]["schema"])
            )
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(answer_wire()),
                            }
                        ],
                    }
                ],
            }

        provider = AskResponsesProvider(
            CodexCliConfig(),
            invoke=invoke,
            client=httpx2.Client(
                transport=httpx2.MockTransport(
                    lambda _: pytest.fail("No HTTP contact in a scripted projection test")
                )
            ),
        )
    else:
        provider = ProductAskCliProvider(CodexCliConfig(), runner=runner)
    builder = Mock(wraps=provider._build_question)
    provider._build_question = builder
    delegate = (
        BudgetedModelAdapter(provider, physical_call_limit=2)
        if route == "budgeted-cli"
        else provider
    )
    request = overflow_turn()
    try:
        for ordinal in (1, 2):
            delegate.preflight(request)
            prompt = provider.render_prompt(request)
            payload = provider.render_payload(request)
            embedded, _ = json.JSONDecoder().raw_decode(
                prompt.partition("QUESTION_RECORDS_JSON\n")[2]
            )
            assert payload == embedded
            assert payload["omitted_state_leads"][0]["entry_version_id"] == "version-overflow"
            payload.clear()
            assert provider.render_payload(request) == embedded
            chars = provider.response_schema_characters(request)
            response = delegate.deliberate(request)
            assert builder.call_count == ordinal
            assert provider._pending_question.get() is None
            assert response.calls[0].segments[0].state_entry_version_ids == ("version-small",)
            actual_prompt, actual_schema = contacts[-1]
            assert actual_prompt == prompt
            assert "version-overflow" not in json.dumps(actual_schema)
            assert "version-small" in json.dumps(actual_schema)
            assert chars == len(
                json.dumps(actual_schema, ensure_ascii=False, separators=(",", ":"))
            )
        assert contacts[0] == contacts[1]
        if route == "budgeted-cli":
            for record in delegate.records:
                assert record.rendered_prompt_characters == len(contacts[0][0])
                assert record.response_schema_characters == chars
    finally:
        if route == "explicit-api":
            provider.close()


def test_full_request_nested_input_and_excluded_protocol_and_config_invalidate_preparation():
    provider = ProductAskCliProvider(CodexCliConfig())
    builder = Mock(wraps=provider._build_question)
    provider._build_question = builder
    request = turn().model_copy(update={"goal_lookup_results": ({"host_context": "before"},)})
    provider.preflight(request)
    provider.render_prompt(request.model_copy(deep=True))
    assert builder.call_count == 1
    # Same DTO identity, changed nested value: comparison must use a value snapshot.
    request.goal_lookup_results[0]["host_context"] = "after"
    provider.render_prompt(request)
    assert builder.call_count == 2
    # protocol_version is excluded from ordinary model_dump JSON but is part of
    # the full contract and its current response schema/decoder applicability.
    request = request.model_copy(update={"protocol_version": "changed-protocol"})
    provider.render_prompt(request)
    assert builder.call_count == 3
    provider.config = CodexCliConfig(reasoning_effort="high")
    provider.render_prompt(request)
    assert builder.call_count == 4
    provider.render_prompt(request.model_copy(update={"max_input_characters": None}))
    assert provider._pending_question.get() is None


@pytest.mark.parametrize("failure", ["transport", "decoder"])
@pytest.mark.parametrize("route", ["cli", "explicit-api"])
def test_failed_contact_clears_preparation_before_explicit_correction(failure, route):
    attempts = []

    def runner(command, prompt, workspace, timeout):
        attempts.append(prompt)
        if len(attempts) == 1 and failure == "transport":
            raise RuntimeError("Controlled transport failure")
        wire = answer_wire() if len(attempts) > 1 else {"calls": []}
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
        return subprocess.CompletedProcess(command, 0, "", "")

    if route == "explicit-api":
        from fyralis.providers.ask_responses import AskResponsesProvider

        def invoke(body, send):
            attempts.append(body["instructions"] + "\n" + body["input"])
            if len(attempts) == 1 and failure == "transport":
                raise RuntimeError("Controlled transport failure")
            wire = answer_wire() if len(attempts) > 1 else {"calls": []}
            return {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(wire),
                            }
                        ],
                    }
                ],
            }

        provider = AskResponsesProvider(
            CodexCliConfig(),
            invoke=invoke,
            client=httpx2.Client(
                transport=httpx2.MockTransport(
                    lambda _: pytest.fail("No HTTP contact in a scripted failure test")
                )
            ),
        )
    else:
        provider = ProductAskCliProvider(CodexCliConfig(), runner=runner)
    builder = Mock(wraps=provider._build_question)
    provider._build_question = builder
    request = overflow_turn()
    try:
        provider.preflight(request)
        with pytest.raises(RuntimeError if failure == "transport" else SemanticModelProtocolError):
            provider.deliberate(request)
        assert provider._pending_question.get() is None
        assert provider.deliberate(request).calls[0].segments[0].state_entry_version_ids == (
            "version-small",
        )
        assert builder.call_count == 2 and attempts[0] == attempts[1]
        assert provider._pending_question.get() is None
    finally:
        if route == "explicit-api":
            provider.close()


def test_failed_preparation_and_failed_preflight_leave_no_pending_artifact():
    provider = ProductAskCliProvider(CodexCliConfig())
    build = provider._build_question
    provider._build_question = Mock(side_effect=RuntimeError("Controlled builder failure"))
    with pytest.raises(RuntimeError, match="Controlled builder failure"):
        provider.render_prompt(turn())
    assert provider._pending_question.get() is None
    provider._build_question = build
    with pytest.raises(SemanticModelPreflightError, match="question_input_budget_exceeded"):
        provider.preflight(turn().model_copy(update={"max_input_characters": 100}))
    assert provider._pending_question.get() is None
    provider.preflight(turn())
    assert provider._pending_question.get() is not None
