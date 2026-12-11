import json
import subprocess
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticModelProtocolError,
    SemanticToolName,
)
from scripts.serve_company_preview import AskCalls
from tests.support.providers_codex_cli import _request


def turn(message=None):
    return _request().model_copy(
        update={
            "mode": RunMode.QUESTION,
            "max_input_characters": 100_000,
            "question_user_message": message,
            "capabilities": frozenset({RunCapability.ANSWER, RunCapability.SEARCH}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.SEARCH_MEMORY),
        }
    )


def test_current_cli_product_producer_is_classified_with_its_executable_proof():
    from tests.providers.test_interaction_path_coverage import (
        FAMILIES,
        PRODUCER_FAMILY,
        model_producers,
    )

    name = "ProductAskCliProvider.deliberate"
    assert name in model_producers()
    assert PRODUCER_FAMILY[name] == "product_ask_cli"
    assert "tests/providers/test_product_ask_cli.py" in FAMILIES["product_ask_cli"]["proof"]


@pytest.mark.parametrize("state_composition", [False, True])
def test_work_capable_ask_explains_the_work_handoff(state_composition):
    request = turn("Can you complete a task I give you?").model_copy(
        update={
            "question_work_available": True,
            "question_state_composition": state_composition,
        }
    )
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(request)
    assert "Ask can start Work in this conversation" in prompt
    assert "records, read-only." not in prompt and "You operate read-only." not in prompt


def test_state_composition_separates_definitions_from_company_facts():
    request = turn("What does ERP stand for?").model_copy(
        update={
            "question_state_composition": True,
            "question_findings": True,
        }
    )
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(request)
    assert (
        "general explanations and standard definitions use factual=false with an empty basis"
        in prompt
    )
    assert "Company claims belong in separate cited findings" in prompt


def output(command, wire, callbacks):
    Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(wire))
    callbacks["diagnostic_sink"](
        {
            "event": "cli_progress",
            "cli_event": "turn.completed",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }
    )
    return subprocess.CompletedProcess(
        command,
        0,
        stdout=json.dumps(
            {
                "type": "turn.completed",
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }
        )
        + "\n",
        stderr="",
    )


def test_cli_product_message_uses_one_accounted_contact_without_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    seen = []
    message = "Correction: the test was staging, not production."

    def runner(command, prompt, workspace, timeout, **kwargs):
        seen.append(command)
        assert "--ephemeral" in command and command[command.index("--sandbox") + 1] == "read-only"
        assert 'model_reasoning_effort="high"' in command
        assert "CURRENT_USER_MESSAGE" in prompt and message in prompt
        assert "briefly acknowledge the specific update without auditing it" in prompt
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert "message_interpretation" in json.dumps(schema)
        return output(
            command,
            {
                "calls": [
                    {
                        "tool": "answer",
                        "message_interpretation": {
                            "report_kind": "correction",
                            "report_passages": [message],
                            "action": None,
                        },
                        "segments": [
                            {
                                "text": "Recorded as your correction.",
                                "factual": False,
                                "basis": [],
                            }
                        ],
                        "coverage_statement": "Attributed report pending native processing.",
                    }
                ]
            },
            kwargs,
        )

    ledger = AskCalls(tmp_path / "calls", calls=1, runner=runner)
    provider = ProductAskCliProvider(
        CodexCliConfig(model="gpt-6-sol", reasoning_effort="high"), runner=ledger.invoke
    )
    try:
        provider.preflight(turn(message))
        response = provider.deliberate(turn(message))
        assert response.calls[0].message_interpretation.report_passages == (message,)
        assert provider.consume_reported_usage()["input_tokens"] == 10
        assert provider.consume_reported_usage() is None
        assert len(seen) == 1
        assert json.loads((tmp_path / "calls/usage.json").read_text())["physical_calls"] == 1
        with pytest.raises(ConversationAllowanceExceeded):
            provider.deliberate(turn(message))
        assert len(seen) == 1
    finally:
        ledger.close()


def test_cli_retains_state_citations_and_explicit_bad_reference_correction(tmp_path):
    base = turn()
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="lineage"),
        entry_version_id="version-1",
        dimension="What remains unknown?",
        statement="Ari proposed a test; approval is unknown.",
        supporting_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="support"),),
        support_evidence_count=1,
    )
    request = base.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(entry,),
                ),
            )
        }
    )
    seen = []

    def runner(command, prompt, *args, **kwargs):
        seen.append(prompt)
        assert entry.statement in prompt
        return output(
            command,
            {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": entry.statement,
                                "factual": True,
                                "basis": [
                                    *([entry.entry_version_id]),
                                    *(["unissued"] if len(seen) == 1 else []),
                                ],
                            }
                        ],
                        "coverage_statement": "Proposal; approval remains unknown.",
                    }
                ]
            },
            kwargs,
        )

    ledger = AskCalls(tmp_path / "calls", calls=2, runner=runner)
    provider = ProductAskCliProvider(CodexCliConfig(), runner=ledger.invoke)
    try:
        with pytest.raises(SemanticModelProtocolError):
            provider.deliberate(request)
        response = provider.deliberate(request)
        segment = response.calls[0].segments[0]
        assert segment.text == entry.statement
        assert segment.state_entry_version_ids == (entry.entry_version_id,)
        assert segment.citation_handles == entry.supporting_evidence_handles
        assert len(seen) == 2
    finally:
        ledger.close()
