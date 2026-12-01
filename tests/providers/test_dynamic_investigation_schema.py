"""Frozen native transport must remain expressive after a context tool executes."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.semantic_loop import SemanticToolName
from fyralis.semantic_loop.belief_reconciliation import ReconciliationSemanticModel
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    InvestigationActivationRoute,
    InvestigationHandle,
)
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.providers_native_belief_search import native_turn


@pytest.mark.parametrize("action", ["resolved", "keep_open", "covered_existing", "forged"])
def test_frozen_native_schema_accepts_later_inquiry_and_final_parser_checks_identity(action):
    initial = native_turn()
    tools = (
        *initial.allowed_tools,
        SemanticToolName.OPEN_INVESTIGATION,
        SemanticToolName.CONTINUE_INVESTIGATION,
        SemanticToolName.RESOLVE_INVESTIGATION,
    )
    initial = initial.model_copy(
        update={"allowed_tools": (*initial.allowed_tools, SemanticToolName.OPEN_INVESTIGATION)}
    )
    latest = initial
    inquiry = ActivatedInvestigation(
        handle=InvestigationHandle(token="ih_later_inquiry"),
        focus_object_handles=initial.object_state_target_handles,
        question="Has Atlas approval been granted?",
        materiality="Approval controls launch.",
        resolution_need="An explicit approval decision.",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=initial.model_evidence_handles,
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )

    def execute(questions):
        nonlocal latest
        latest = initial.model_copy(
            update={
                "activated_investigations": (inquiry,),
                "remaining_search_rounds": 0,
                "allowed_tools": tuple(t for t in tools if t != SemanticToolName.SEARCH_MEMORY),
            }
        )
        return SimpleNamespace(
            model_dump=lambda **kw: {"activated_investigations": [inquiry.model_dump(mode="json")]}
        )

    def runner(command, prompt, workspace, timeout, environment, abort=None):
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
                    "search_memory", {"questions": ["Has Atlas approval been granted?"]}
                )
                assert not result.is_error

        asyncio.run(invoke())
        token = "ih_forged" if action == "forged" else inquiry.handle.token
        decision = {
            "investigation": token,
            "disposition": "keep_open" if action == "keep_open" else "resolved",
            "reason": "Approval is granted."
            if action != "keep_open"
            else "Approval is not established.",
            "evidence_handles": [initial.model_evidence_handles[0].token],
            "working_state": "Still unclear." if action == "keep_open" else None,
            "next_needed": "Explicit approval." if action == "keep_open" else None,
            "durability": None if action == "keep_open" else "local_only",
        }
        result = {
            "response": {
                "kind": "finalize",
                "objects": [],
                "open_investigations": [],
                "investigation_decisions": [] if action == "covered_existing" else [decision],
            }
        }
        if action != "forged":

            async def stage():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as http,
                    streamable_http_client(url, http_client=http) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    candidate = await session.call_tool(
                        "stage_state_changes", {"submission": result}
                    )
                    if action != "covered_existing":
                        assert candidate.structured_content["source_support_required"]
                        assert (
                            "reason"
                            in candidate.structured_content["source_support_checks"][0][
                                "question_and_claim"
                            ]
                        )
                    staged = await assess_fixture_support(session, candidate)
                    assert staged.structured_content["settled"], staged
                    return {"done": True}

            result = asyncio.run(stage())
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        if "result" in schema.get("properties", {}):
            result = {"result": result}
        jsonschema.validate(result, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    model = ReconciliationSemanticModel(provider, provider)
    if action == "forged":
        with pytest.raises((CodexCliProtocolError, ValueError), match="unissued"):
            model.deliberate_with_search(initial, execute, lambda: latest)
    else:
        response = model.deliberate_with_search(initial, execute, lambda: latest)
        if action != "covered_existing":
            assert response.calls[0].investigation == inquiry.handle
        assert not any(
            getattr(call, "tool", None) == SemanticToolName.OPEN_INVESTIGATION
            for call in response.calls
        )
