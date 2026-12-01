"""Native read feedback and terminal allowance preserve the original interaction."""

import asyncio

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.semantic_loop.errors import ToolAllowanceExhausted
from tests.support.draft_edit_choices import assess_fixture_support


def test_native_eof_bounds_exhaustion_and_corrected_completion():
    import httpx2
    import pytest
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    text = "first paragraph\n\nsecond paragraph"
    payload = {"evidence": [{"handle": "E1", "content": text, "document_key": "D"}]}
    nav = EvidenceNavigation({"evidence": []}, lambda: payload)
    # Canonical receipts keep bounded range/EOF decoding; native authors select passages.
    with pytest.raises(ValueError) as invalid:
        nav.read([{"evidence": "E1", "start": -1, "end": 1}])
    assert invalid.value.feedback["code"] == "evidence_range_out_of_bounds"
    assert invalid.value.feedback["path"] == "/reads/0"

    def search(_):
        raise ToolAllowanceExhausted("search_budget_exhausted", "Finish with issued context")

    async def interact(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            spent = await sdk.call_tool("search_memory", {"questions": ["anything"]})
            assert not spent.is_error and spent.structured_content["status"] == "exhausted"
            bad = await sdk.call_tool(
                "read_evidence", {"reads": [{"evidence": "E1", "part": "unissued"}]}
            )
            assert bad.structured_content["error"] == "evidence_read_rejected"
            assert "passage choice" in bad.structured_content["message"]
            assert nav.receipts == []
            mixed = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [
                        {"evidence": "E1", "part": "full"},
                        {"evidence": "E1", "part": "full"},
                    ]
                },
            )
            assert not mixed.is_error
            first, repeated = mixed.structured_content["reads"]
            assert first["continuation"]["after"] is None
            assert first["passages"] == repeated["passages"]
            eof = nav.read(
                [
                    {
                        "evidence": "E1",
                        "start": len(text),
                        "end": len(text) + 1,
                    }
                ]
            )
            assert eof["reads"][0]["end_of_record"]
            assert len(nav.receipts) == 1
            good = await sdk.call_tool("lookup_goals", {"query": {"owner": "O1"}})
            assert good.structured_content["complete"]
            assert good.structured_content["tool_budget"]["remaining"] == 28
            # All tools share the same unchanged 32-call ceiling.
            for _ in range(28):
                assert not (
                    await sdk.call_tool("lookup_goals", {"query": {"owner": "O1"}})
                ).is_error
            denied = await sdk.call_tool("lookup_goals", {"query": {"owner": "O1"}})
            assert denied.is_error

    with CodexSearchMcpServer(
        search, evidence_navigation=nav, lookup_goals=lambda _: {"complete": True}
    ) as server:
        asyncio.run(interact(server))


def test_goal_basis_originals_require_current_authority_and_actual_delivery():
    payload = {
        "evidence": [],
        "goal_lookup_results": [
            {"results": [{"history": [{"basis_evidence": [{"kind": "evidence", "token": "E1"}]}]}]}
        ],
    }
    active = {"E1": "Current authorized original."}

    def read(handles):
        if any(h not in active for h in handles):
            raise ValueError("source no longer authorized")
        return {h: active[h] for h in handles}

    nav = EvidenceNavigation(payload, lambda: payload, read_contents=read)
    assert nav.delivered_originals() == set()
    actual = nav.read([{"evidence": "E1", "start": 0, "end": 5}])
    assert actual["reads"][0]["passages"][0]["text"] == active["E1"]
    assert nav.delivered_originals() == {"E1"}
    active.clear()
    import pytest

    with pytest.raises(ValueError, match="authorized"):
        nav.delivered_originals()
    active["E1"] = "Replaced revision."
    assert nav.delivered_originals() == set()


def test_author_registers_document_and_goal_original_reads_before_native_staging():
    import json
    import subprocess
    from pathlib import Path

    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop.goals import GoalContext, GoalHandle
    from tests.providers.shared_identity_fixture import SharedFixture
    from tests.support.native_mcp import client

    shared = SharedFixture()
    turn = shared.turn
    seed = turn.model_evidence_handles[0]
    neighbor = RunHandle(kind=HandleKind.EVIDENCE, token="h_neighbor")
    basis = RunHandle(kind=HandleKind.EVIDENCE, token="h_goal_basis")
    original = "Authorized Goal original."
    goal = GoalContext(
        handle=GoalHandle(token="G1"),
        owner=shared.object,
        desired_state="Deliver the milestone",
        version=1,
        basis_evidence=(basis,),
    )
    current = [turn.model_copy(update={"goals": (goal,)})]
    long_text = "Surrounding section material. " * 150

    def document(handles):
        assert handles == (seed.token,)
        item = turn.context.visible_evidence[0].model_copy(
            update={
                "handle": neighbor,
                "content": long_text,
                "document_key": "D",
                "section_ordinal": 2,
                "section_count": 2,
            }
        )
        current[0] = current[0].model_copy(
            update={
                "context": turn.context.model_copy(
                    update={"visible_evidence": (*turn.context.visible_evidence, item)}
                ),
                "model_evidence_handles": (*turn.model_evidence_handles, neighbor),
            }
        )
        return {
            "sections": [{"evidence": seed.token, "adjacent_evidence": [neighbor.token]}]
        }, current[0]

    reads = []

    def source(handles):
        reads.extend(handles)
        assert handles == (basis.token,)
        return {basis.token: original}

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        delivered_request = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END",
                1,
            )[0]
        )
        source_ref = delivered_request["evidence"][0]["handle"]
        basis_ref = delivered_request["goals"][0]["basis_evidence"][0]

        async def interact():
            async with client(command, environment) as sdk:
                assert "read_document_sections" in {t.name for t in (await sdk.list_tools()).tools}
                sections = await sdk.call_tool("read_document_sections", {"evidence": [source_ref]})
                assert "context_delta" in sections.structured_content, sections
                delta = sections.structured_content["context_delta"]
                delivered = next(
                    e for e in delta["evidence"]["upsert"] if e["content"] == long_text
                )
                assert delivered["content"] == long_text
                assert not delivered.get("partial_view")
                answer = await sdk.call_tool(
                    "read_evidence", {"reads": [{"evidence": basis_ref, "part": "full"}]}
                )
                assert answer.structured_content["reads"][0]["passages"][0]["text"] == original
                staged = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "stage_state_changes",
                        {
                            "submission": {
                                "identity_batch": None,
                                "response": {
                                    "kind": "finalize",
                                    "objects": [],
                                    "open_investigations": [],
                                    "investigation_decisions": [],
                                },
                            }
                        },
                    ),
                )
                assert staged.structured_content.get("settled"), staged.structured_content.get(
                    "issues", staged.structured_content
                )
                return {"result": {"done": True}}

        result = asyncio.run(interact())
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, b"", b"")

    model = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    result = model.propose_atomic_joint_batch(
        current[0],
        [],
        lambda _: None,
        lambda _: {},
        lambda: current[0],
        read_document_sections=document,
        read_evidence_contents=source,
        validate_atomic_joint=lambda _: None,
    )
    assert result["response"]["objects"] == []
    assert reads == [basis.token]
