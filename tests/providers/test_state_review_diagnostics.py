"""Opt-in decision receipts do not change the real MCP review conversation."""

import asyncio
import copy
import json

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.state_review_session import StateReviewSession
from tests.support.providers_state_change_review import case


def test_review_receipts_retain_decisions_without_changing_responses_or_metadata():
    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    transcripts = []
    schemas = []
    receipts = []
    metadata = []
    submitted = []

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            schemas.append((await client.list_tools()).model_dump(mode="json"))
            exchanges = []

            async def call(name, arguments):
                result = await client.call_tool(name, arguments)
                assert not result.is_error
                exchanges.append(result.model_dump(mode="json"))
                submitted.append(copy.deepcopy(arguments))
                return result.structured_content

            staged = await call("stage_state_changes", {"submission": payload})
            rejected = await call(
                "amend_state_changes",
                {"amendment": {"digest": "wrong-draft", "acknowledgements": []}},
            )
            assert rejected["status"] == "rejected"
            settled = await call(
                "amend_state_changes",
                {
                    "amendment": {
                        "digest": staged["draft_digest"],
                        "replacements": [],
                        "acknowledgements": [
                            {
                                "review_id": item["review_id"],
                                "reason": "Diagnostic marker: original scope is retained.",
                            }
                            for item in staged["review_items"]
                        ],
                    }
                },
            )
            assert settled["settled"]
            transcripts.append(exchanges)

    def unavailable_sink(_):
        raise OSError("diagnostic storage unavailable")

    for sink in (None, receipts.append, unavailable_sink):
        session = StateReviewSession(lambda: request)
        with CodexSearchMcpServer(
            lambda _: None,
            state_review_tools=session.tools,
            event_sink=metadata.append,
            tool_result_sink=sink,
        ) as server:
            asyncio.run(exercise(server))

    assert transcripts[0] == transcripts[1] == transcripts[2]
    assert schemas[0] == schemas[1] == schemas[2]
    assert len(receipts) == 3
    assert [row["arguments"] for row in receipts] == submitted[3:6]
    assert receipts[1]["result"]["status"] == "rejected"
    assert receipts[2]["result"]["settled"]
    assert "Diagnostic marker" not in json.dumps(metadata)


def test_review_receipt_preserves_arguments_before_callback_mutation():
    receipts = []

    def stage(value):
        value["nested"]["reason"] = "changed by callback"
        return {"settled": True}

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            await client.call_tool(
                "stage_state_changes",
                {"submission": {"nested": {"reason": "submitted explanation"}}},
            )

    with CodexSearchMcpServer(
        lambda _: None,
        state_review_tools={"stage": stage},
        tool_result_sink=receipts.append,
    ) as server:
        asyncio.run(exercise(server))
    assert receipts[0]["arguments"]["submission"]["nested"]["reason"] == "submitted explanation"


def test_unissued_unchanged_owner_is_rejected_before_it_can_lock_the_draft():
    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    payload["response"]["objects"] = [
        {
            "object": "other",
            "beliefs": [
                {
                    "belief": "stale-entry",
                    "decision": "unaffected",
                    "stable_question": None,
                    "current_answer": None,
                    "inherit_prior_support": False,
                    "admission_path": None,
                    "consequence": None,
                    "basis_evidence_handles": [],
                }
            ],
            "remove": [],
        }
    ]
    malformed = copy.deepcopy(payload)
    malformed["response"]["objects"][0]["object"] = "other-mistyped"
    session = StateReviewSession(lambda: request)

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            rejected = (
                await client.call_tool("stage_state_changes", {"submission": malformed})
            ).structured_content
            assert rejected["status"] == "rejected"
            assert "unissued Object handle" in rejected["reason"]
            corrected = (
                await client.call_tool("stage_state_changes", {"submission": payload})
            ).structured_content
            assert "draft_digest" in corrected
            settled = (
                await client.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "digest": corrected["draft_digest"],
                            "acknowledgements": [
                                {
                                    "review_id": item["review_id"],
                                    "reason": "Retain this separately scoped answer.",
                                }
                                for item in corrected["review_items"]
                            ],
                        }
                    },
                )
            ).structured_content
            assert settled["settled"]
            final = {"result": {"reviewed_draft": settled["draft_digest"]}}
            assert session.finalize(final) == payload

    with CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools) as server:
        asyncio.run(exercise(server))


def test_unsupported_assessment_is_rejected_in_turn_then_corrected_draft_succeeds():
    import pytest

    from fyralis.semantic_loop import SemanticToolName

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    assert SemanticToolName.OPEN_INVESTIGATION not in request.allowed_tools
    malformed = copy.deepcopy(payload)
    # Same response-field defect as integrated attempt02; the issued inquiry handle
    # is not the error and must not be silently removed or normalized.
    malformed["response"]["investigation_assessment"] = {
        "disposition": "covered_existing",
        "reason": "An issued inquiry already covers the uncertainty.",
        "covered_investigation": "ih_existing",
    }
    session = StateReviewSession(lambda: request)
    with pytest.raises(ValueError, match=r"unexpected=.*investigation_assessment"):
        session.stage(malformed)
    staged = session.stage(payload)
    settled = session.amend(
        {
            "digest": staged["draft_digest"],
            "acknowledgements": [
                {"review_id": item["review_id"], "reason": "Retain the separate grounded scope."}
                for item in staged["review_items"]
            ],
        }
    )
    assert settled["settled"]
    assert session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}}) == payload


def test_required_response_fields_are_validated_before_draft_is_staged():
    import pytest

    from fyralis.semantic_loop import SemanticToolName

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    enabled = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    for name in payload["response"]:
        malformed = copy.deepcopy(payload)
        del malformed["response"][name]
        with pytest.raises(ValueError, match="missing="):
            StateReviewSession(lambda: request).stage(malformed)
    with pytest.raises(ValueError, match=r"missing=.*investigation_assessment"):
        StateReviewSession(lambda: enabled).stage(payload)


def test_response_capabilities_rechecked_before_amendment_and_settlement():
    import pytest

    from fyralis.semantic_loop import SemanticToolName

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    current = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    payload["response"]["investigation_assessment"] = {
        "disposition": "none",
        "reason": "No new uncertainty.",
        "covered_investigation": None,
    }
    session = StateReviewSession(lambda: current)
    staged = session.stage(payload)
    current = request
    with pytest.raises(ValueError, match=r"unexpected=.*investigation_assessment"):
        session.amend({"digest": staged["draft_digest"], "acknowledgements": []})
    with pytest.raises(ValueError, match=r"unexpected=.*investigation_assessment"):
        session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}})
