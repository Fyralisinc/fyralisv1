"""Native wire maps references without changing source text or canonical contracts."""

import asyncio
from types import SimpleNamespace

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer


def test_stable_mapping_roundtrip_and_no_prose_replacement():
    refs = AssimilationHandles()
    payload = {
        "object_catalog": [{"handle": "h_owner", "name": "R1"}],
        "objects": [{"object": "h_owner", "current_beliefs": [{"belief": "olste_one"}]}],
        "evidence": [{"handle": "h_evidence", "content": "R1, h_owner and S1 are source text."}],
        "goals": [{"handle": "h_goal", "owner": "h_owner", "basis_evidence": ["h_evidence"]}],
        "identity_sources": [{"source": "S1", "targets": ["S1/C1"], "local_id": "N1"}],
    }
    shown = refs.issue(payload)
    assert shown["object_catalog"][0]["handle"] == "R1"
    assert shown["objects"][0]["object"] == "R1"
    assert shown["evidence"][0]["content"] == payload["evidence"][0]["content"]
    assert refs.decode(shown) == payload
    refs.issue({"evidence": [{"handle": "h_new"}]})
    assert refs.issue(payload) == shown
    assert refs.decode({"no_change_evidence_handles": [shown["evidence"][0]["handle"]]}) == {
        "no_change_evidence_handles": ["h_evidence"]
    }
    with pytest.raises(AssimilationReferenceError) as error:
        refs.decode({"reads": [{"evidence": "R999"}]})
    assert error.value.feedback["path"] == "/reads/0/evidence"
    assert refs.display({"rejected_reference": "h_bad"}) == {"rejected_reference": "h_bad"}
    with pytest.raises(AssimilationReferenceError):
        refs.decode({"evidence": "h_evidence"})
    # A new conversation cannot reuse an old map or invent a reference from feedback.
    with pytest.raises(AssimilationReferenceError):
        AssimilationHandles().decode({"evidence": "R1"})


def test_schema_and_scalar_local_repair_use_same_map():
    refs = AssimilationHandles()
    refs.issue({"object": "h_owner", "belief": "olste_one"})
    assert refs.schema({"properties": {"object": {"enum": ["h_owner", "S1/N1"]}}}) == {
        "properties": {"object": {"enum": ["R1", "S1/N1"]}}
    }
    assert (
        refs.decode({"edits": [{"path": "/response/objects/0/object", "replacement": "R1"}]})[
            "edits"
        ][0]["replacement"]
        == "h_owner"
    )


def test_issued_reference_patterns_match_the_short_wire():
    refs = AssimilationHandles()
    refs.issue({"belief": "olste_one", "investigation": "ih_one"})
    schema = refs.schema(
        {
            "type": "object",
            "properties": {
                "belief": {"type": "string", "pattern": r"^h_[a-zA-Z0-9_-]+$"},
                "investigation": {"type": "string", "pattern": r"^ih_[a-zA-Z0-9_-]+$"},
                "local_id": {"type": "string", "pattern": r"^N[0-9]+$"},
            },
        }
    )
    jsonschema.validate({"belief": "R1", "investigation": "R2", "local_id": "N1"}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"belief": "olste_one"}, schema)
    assert refs.decode({"belief": "R1", "investigation": "R2"}) == {
        "belief": "olste_one",
        "investigation": "ih_one",
    }


def test_real_mcp_document_goal_and_search_boundaries_share_map():
    refs = AssimilationHandles()
    initial = refs.issue({"evidence": ["h_first"], "objects": ["h_owner"]})
    calls = []

    def read(handles):
        calls.append(handles)
        return {"sections": [{"evidence": handles[0], "adjacent_evidence": ["h_second"]}]}

    def goals(query):
        calls.append(query)
        return {"goals": ["h_goal"], "next_cursor": "opaque-cursor"}

    def search(_):
        return SimpleNamespace(model_dump=lambda **kwargs: {"evidence": ["h_search"]})

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            first = await session.call_tool(
                "read_document_sections", {"evidence": initial["evidence"]}
            )
            assert not first.is_error
            second = first.structured_content["sections"][0]["adjacent_evidence"][0]
            assert second.startswith("R")
            await session.call_tool("read_document_sections", {"evidence": [second]})
            page = await session.call_tool(
                "lookup_goals", {"query": {"owner": initial["objects"][0]}}
            )
            assert not page.is_error
            await session.call_tool(
                "lookup_goals",
                {
                    "query": {
                        "owner": initial["objects"][0],
                        "cursor": page.structured_content["next_cursor"],
                    }
                },
            )
            found = await session.call_tool(
                "search_memory", {"questions": ["Find R1 in source text"]}
            )
            assert found.structured_content["evidence"][0].startswith("R")
            before = len(calls)
            bad = await session.call_tool("read_document_sections", {"evidence": ["R999"]})
            assert bad.is_error
            assert bad.structured_content["code"] == "unissued_reference"
            assert bad.structured_content["path"] == "/evidence/0"
            assert len(calls) == before

    with CodexSearchMcpServer(
        search, read_document_sections=read, lookup_goals=goals, references=refs
    ) as server:
        asyncio.run(exercise(server))
    assert calls[:2] == [("h_first",), ("h_second",)]
    assert calls[3] == {"owner": "h_owner", "cursor": "opaque-cursor"}


def test_identity_support_dictionary_and_delta_memberships_roundtrip():
    refs = AssimilationHandles()
    original = {
        "identity_evidence_ids": {"h_search": "ev_canonical"},
        "context_delta": {"evidence": {"remove": ["h_search"], "order": ["h_search"]}},
        "state": {"belief": "olste_row", "basis_evidence_handles": ["h_search"]},
        "investigation_assessment": {"covered_investigation": "ih_one"},
    }
    shown = refs.issue(original)
    assert shown["identity_evidence_ids"] == {"R1": "R2"}
    assert shown["context_delta"]["evidence"]["remove"] == ["R1"]
    assert refs.decode(shown) == original
    assert refs.decode({"support": [{"evidence_id": "R2"}]}) == {
        "support": [{"evidence_id": "ev_canonical"}]
    }


@pytest.mark.parametrize(
    "pattern", [r"^h_[a-zA-Z0-9_-]+$", r"^h_[a-f0-9]{24}$", r"^ih_[a-zA-Z0-9_-]+$"]
)
def test_dynamic_reference_patterns_match_issued_wire_syntax(pattern):
    from jsonschema import Draft202012Validator

    refs = AssimilationHandles()
    schema = refs.schema(
        {
            "type": "object",
            "properties": {
                "basis_evidence_handles": {
                    "type": "array",
                    "items": {"type": "string", "pattern": pattern},
                },
            },
        }
    )
    # The initial schema must accept later tool-issued references without knowing
    # their values. The decoder remains responsible for exact membership.
    shown = refs.issue({"basis_evidence_handles": ["h_later"]})
    Draft202012Validator(schema).validate(shown)
    assert refs.decode(shown) == {"basis_evidence_handles": ["h_later"]}
    for token in ("h_later", "R0", "R-1"):
        assert not Draft202012Validator(schema).is_valid({"basis_evidence_handles": [token]})
    with pytest.raises(AssimilationReferenceError):
        refs.decode({"basis_evidence_handles": ["R999"]})
    assert refs.schema({"pattern": "^source text$"}) == {"pattern": "^source text$"}
