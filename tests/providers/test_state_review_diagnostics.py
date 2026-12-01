"""Opt-in decision receipts do not change the real MCP review conversation."""

import asyncio
import copy
import json

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.state_review_session import StateReviewSession
from tests.support.draft_edit_choices import assess_fixture_support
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

            await call("stage_state_changes", {"submission": payload})
            rejected = await call(
                "amend_state_changes",
                {"amendment": {"updates": [{"target": "wrong-draft", "fields": {}}]}},
            )
            assert not rejected["settled"]
            assert rejected["error"]["code"] == "draft_selection_invalid"
            settled = await call(
                "amend_state_changes",
                {"amendment": {"updates": []}},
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
    assert not receipts[1]["result"]["settled"]
    assert receipts[1]["result"]["error"]["code"] == "draft_selection_invalid"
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
            await assess_fixture_support(
                client,
                await client.call_tool(
                    "stage_state_changes",
                    {"submission": {"nested": {"reason": "submitted explanation"}}},
                ),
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
                await assess_fixture_support(
                    client, await client.call_tool("stage_state_changes", {"submission": malformed})
                )
            ).structured_content
            assert not rejected["settled"]
            assert "unissued Object handle" in str(rejected["admission_errors"])
            owner = next(
                target["target"]
                for target in rejected["edit_targets"]
                if target["kind"] == "fields"
                and target.get("owner") == "other-mistyped"
                and "beliefs" in target["fields"]
            )
            owners = next(
                target["target"]
                for target in rejected["edit_targets"]
                if target["kind"] == "collection" and target["label"] == "objects"
            )
            corrected = (
                await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "removals": [owner],
                                "additions": [
                                    {
                                        "target": owners,
                                        "value": payload["response"]["objects"][0],
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert "draft_digest" in corrected
            settled = (
                await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {"amendment": {"updates": []}},
                    ),
                )
            ).structured_content
            assert settled["settled"]
            final = {"result": {"done": True}}
            assert session.finalize(final) == payload

    with CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools) as server:
        asyncio.run(exercise(server))


def test_unsupported_assessment_is_rejected_in_turn_then_corrected_draft_succeeds():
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
    rejected = session.stage(malformed)
    assert not rejected["settled"]
    assert "investigation_assessment" in str(rejected["admission_errors"])
    staged = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [{"path": ["response", "investigation_assessment"], "remove": True}],
        }
    )
    settled = session.amend(
        {
            "digest": staged["draft_digest"],
        }
    )
    assert settled["settled"]
    assert session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}}) == payload


def test_path_amendments_keep_original_indices_when_removing_an_earlier_row():
    from fyralis.semantic_loop.state_change_review import apply_path_replacements

    proposal = {"response": {"objects": [{"beliefs": [i]} for i in range(11)]}}
    amended = apply_path_replacements(
        proposal,
        [
            {"path": ["response", "objects", 2, "beliefs", 1], "value": "new"},
            {"path": ["response", "objects", 5], "remove": True},
            {"path": ["response", "objects", 10, "beliefs", 0], "value": "revised"},
        ],
    )
    assert amended["response"]["objects"][2]["beliefs"] == [2, "new"]
    assert amended["response"]["objects"][9]["beliefs"] == ["revised"]
    assert len(amended["response"]["objects"]) == 10
    assert proposal["response"]["objects"][10]["beliefs"] == [10]


def test_required_response_fields_are_validated_before_draft_is_staged():
    from fyralis.semantic_loop import SemanticToolName

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    enabled = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    for name in ("kind", "objects", "open_investigations", "investigation_decisions"):
        malformed = copy.deepcopy(payload)
        del malformed["response"][name]
        rejected = StateReviewSession(lambda: request).stage(malformed)
        assert not rejected["settled"] and "missing=" in str(rejected["admission_errors"])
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
    direct = StateReviewSession(lambda: current)
    direct_staged = direct.stage(copy.deepcopy(payload))
    session = StateReviewSession(lambda: current)
    staged = session.stage(payload)
    current = request
    with pytest.raises(ValueError, match=r"unexpected=.*investigation_assessment"):
        direct.finalize({"result": {"reviewed_draft": direct_staged["draft_digest"]}})
    rejected = session.amend({"digest": staged["draft_digest"]})
    assert not rejected["settled"]
    assert "unexpected=['investigation_assessment']" in str(rejected["admission_errors"])
    with pytest.raises(ValueError, match="rejected State proposal is pending"):
        session.finalize({"result": {"reviewed_draft": staged["draft_digest"]}})
    corrected = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [{"path": ["response", "investigation_assessment"], "remove": True}],
        }
    )
    assert corrected["settled"]
    completed = session.finalize({"result": {"reviewed_draft": corrected["draft_digest"]}})
    assert "investigation_assessment" not in completed["response"]
    expected = copy.deepcopy(payload)
    del expected["response"]["investigation_assessment"]
    assert completed == expected


def test_lookup_only_investigation_reference_is_correctable_before_freeze():
    from fyralis.semantic_loop import SemanticToolName

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    request = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    payload["response"].update(
        open_investigations=[],
        investigation_assessment={
            "disposition": "covered_existing",
            "reason": "A lookup found a similar inquiry.",
            "covered_investigation": "ih_invented_from_lookup_id",
        },
    )
    original = copy.deepcopy(payload)
    session = StateReviewSession(lambda: request)
    rejected = session.stage(payload)
    assert not rejected["settled"] and "draft_digest" not in rejected
    assert rejected["investigation_errors"][0]["issued_activated_handles"] == []
    assert "reuse-only" in rejected["instructions"]
    assert payload == original
    payload["response"]["investigation_assessment"] = {
        "disposition": "none",
        "reason": "This source records a completed status correction.",
        "covered_investigation": None,
    }
    staged = session.amend(
        {
            "repair_digest": rejected["repair_digest"],
            "replacements": [
                {
                    "path": ["response", "investigation_assessment"],
                    "value": payload["response"]["investigation_assessment"],
                }
            ],
        }
    )
    settled = session.amend(
        {
            "digest": staged["draft_digest"],
        }
    )
    assert settled["settled"]
    assert session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}}) == payload
