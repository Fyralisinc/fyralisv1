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
from fyralis.providers.codex_transport import _safe_progress_event
from fyralis.semantic_loop import (
    SemanticToolName,
)
from fyralis.semantic_loop.belief_reconciliation import (
    ReconciliationSemanticModel,
    reconciliation_request,
)
from tests.support.providers_native_belief_search import native_turn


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

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "Use only the private search_memory tool" in prompt
        assert "Use no tools." not in prompt
        assert "use no outside knowledge" not in prompt.lower()
        assert "PARTIAL AMBIGUITY" in prompt
        assert "Atlas launch approval is granted." not in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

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
            }
        }

        async def invoke():
            from fyralis.semantic_loop import question_review

            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                searched = await session.call_tool(
                    "search_memory", {"questions": ["What governs Atlas approval?"]}
                )
                assert not searched.is_error
                if not fabricated:
                    proposal = question_review.normalize(
                        {"identity_batch": None, **result}, reconciliation_request(latest)
                    )
                    proposal.pop("identity_batch")
                    staged = await session.call_tool(
                        "stage_state_changes", {"submission": proposal}
                    )
                    assert not staged.is_error
                    packet = staged.structured_content
                    assert packet["source_support_required"] and not packet["settled"]
                    checked = await session.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "support_checks": [
                                    {
                                        "target": row["target"],
                                        "assessment": "supported",
                                        "evidence": row["basis_evidence_handles"],
                                        "reason": "The newly issued source explicitly reports launch approval.",
                                    }
                                    for row in packet["source_support_checks"]
                                ],
                            }
                        },
                    )
                    assert not checked.is_error and checked.structured_content["settled"]

        asyncio.run(invoke())
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert '"search_questions"' not in json.dumps(schema)
        result = {"result": {"done": True} if not fabricated else result}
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


@pytest.mark.parametrize("native", [False, True])
def test_interpretation_permission_does_not_change_reconciliation_tool_scope(native):
    from fyralis.semantic_loop import (
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        STATE_ONLY_PROTOCOL_VERSION,
    )

    request = reconciliation_request(native_turn()).model_copy(
        update={
            "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
            if native
            else STATE_ONLY_PROTOCOL_VERSION,
        }
    )
    prompt = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_prompt(request)
    assert "Use general knowledge to interpret language" in prompt
    assert "Use company evidence to establish company-specific facts" in prompt
    assert "outside knowledge" not in prompt.lower()
    if native:
        assert "Use only the private search_memory tool." in prompt
        assert "Use no tools." not in prompt
    else:
        assert "Use no tools." in prompt
        assert "Use only the private search_memory tool." not in prompt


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
