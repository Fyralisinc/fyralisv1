import asyncio
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.codex_cli import _safe_progress_event
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticToolName,
)
from fyralis.semantic_loop.belief_reconciliation import (
    ReconciliationSemanticModel,
    reconciliation_request,
)
from tests.providers.test_codex_cli import _request


def native_turn():
    base = _request()
    # Native tool schemas use production h_* Object handles, unlike the older text fixture.
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="h_object_1")
    evidence = base.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_trigger"),
            "bound_object_handles": (object_handle,),
            "signal_type": "issue_tracker.issue.fields.description",
            "content": "Atlas approval is unclear; the governing record is missing here.",
        }
    )
    return base.model_copy(
        update={
            "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
            ),
            "object_state_target_handles": (object_handle,),
            "context": base.context.model_copy(
                update={
                    "visible_evidence": (evidence,),
                    "resolved_objects": (
                        base.context.resolved_objects[0].model_copy(
                            update={"handle": object_handle}
                        ),
                    ),
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "evidence_handle": evidence.handle,
                            "evidence_handles": (evidence.handle,),
                        }
                    ),
                }
            ),
            "model_evidence_handles": (evidence.handle,),
            "remaining_search_rounds": 1,
        }
    )


@pytest.mark.parametrize("fabricated", [False, True])
def test_native_belief_search_uses_fresh_issued_evidence_and_rejects_fabrication(fabricated):
    turn = native_turn()
    latest = turn
    new_handle = RunHandle(kind=HandleKind.EVIDENCE, token="h_new_evidence")
    calls = []

    def execute(questions):
        nonlocal latest
        calls.append(questions)
        found = turn.context.visible_evidence[0].model_copy(
            update={
                "handle": new_handle,
                "content": "Atlas launch approval is granted.",
            }
        )
        latest = turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={
                        "visible_evidence": (*turn.context.visible_evidence, found),
                    }
                ),
                "model_evidence_handles": (*turn.model_evidence_handles, new_handle),
                "remaining_search_rounds": 0,
                "allowed_tools": (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
            }
        )
        return SimpleNamespace(
            model_dump=lambda **_: {
                "remaining_search_rounds": 0,
                "new_evidence": {"handle": new_handle.token, "content": found.content},
            }
        )

    def runner(command, prompt, workspace, timeout, environment):
        assert "Use only the private search_memory tool" in prompt
        assert "Use no tools or outside knowledge." not in prompt
        assert "PARTIAL AMBIGUITY" in prompt
        assert "Atlas launch approval is granted." not in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "search_memory", {"questions": ["What governs Atlas approval?"]}
                )
                assert not result.is_error

        asyncio.run(invoke())
        result = {
            "response": {
                "kind": "finalize",
                "objects": [
                    {
                        "object": turn.object_state_target_handles[0].token,
                        "beliefs": [
                            {
                                "belief": None,
                                "decision": "current",
                                "stable_question": "What is Atlas launch approval?",
                                "current_answer": "Atlas launch approval is granted.",
                                "inherit_prior_support": False,
                                "admission_path": "direct_durable",
                                "consequence": "The approval governs Atlas launch.",
                                "basis_evidence_handles": [
                                    "h_fabricated" if fabricated else new_handle.token,
                                    turn.model_evidence_handles[0].token,
                                ],
                            }
                        ],
                        "remove": [],
                    }
                ],
                "open_investigations": [],
                "investigation_decisions": [],
                "no_change_evidence_handles": [],
            }
        }
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert '"search_questions"' not in json.dumps(schema)
        result = {"result": result}
        jsonschema.validate(result, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    model = ReconciliationSemanticModel(provider, provider)
    assert model.supports_inline_search(turn)
    if fabricated:
        with pytest.raises(CodexCliProtocolError):
            model.deliberate_with_search(turn, execute, lambda: latest)
    else:
        result = model.deliberate_with_search(turn, execute, lambda: latest)
        assert set(result.calls[0].add[0].basis_evidence_handles) == {
            new_handle,
            turn.model_evidence_handles[0],
        }
    assert len(calls) == 1
    assert new_handle not in turn.model_evidence_handles


def test_native_prompt_with_no_search_budget_is_not_expanded_per_character():
    turn = native_turn().model_copy(
        update={
            "remaining_search_rounds": 0,
            "allowed_tools": (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
        }
    )
    prompt = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_prompt(
        reconciliation_request(turn)
    )
    assert len(prompt) < 40000
    assert "PARTIAL AMBIGUITY" in prompt


def test_client_mcp_error_metadata_is_retained_without_arguments_or_credentials():
    event = _safe_progress_event(
        json.dumps(
            {
                "type": "item.completed",
                "item": {
                    "type": "mcp_tool_call",
                    "server": "fyralis_search",
                    "tool": "search_memory",
                    "status": "failed",
                    "error": {"message": "RPC failed Authorization: Bearer private-token"},
                    "arguments": {"questions": ["sensitive query"]},
                    "result": "sensitive result",
                },
            }
        ).encode()
    )
    assert event["mcp_server"] == "fyralis_search"
    assert event["mcp_tool"] == "search_memory"
    assert "RPC failed" in event["error_message"]
    assert "private-token" not in json.dumps(event)
    assert "sensitive" not in json.dumps(event)
