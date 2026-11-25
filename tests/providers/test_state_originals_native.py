"""The registered native reader exposes original text through issued State choices."""

import asyncio

from fyralis.providers.assimilation_handles import AssimilationHandles
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.evidence_navigation import EvidenceNavigation
from tests.providers.test_native_staging_consistency import sdk_client


def test_native_belief_read_issues_originals_and_rechecks_access_without_search():
    refs = AssimilationHandles()
    initial = {
        "objects": [
            {
                "object": "h_owner",
                "current_beliefs": [
                    {
                        "belief": "olste_peer",
                        "stable_question": "Who confirmed the recovery?",
                        "current_answer": "Another participant confirmed recovery.",
                    }
                ],
            }
        ],
        "evidence": [],
    }
    shown = refs.issue(initial)
    choice = shown["objects"][0]["current_beliefs"][0]["belief"]
    current = {**initial}
    allowed, calls, searches = [True], [], []
    sources = [
        {
            "handle": "h_original_a",
            "content": "Slack actor: user:A\nRestart recovered setup.",
            "author_object_handle": "h_author",
            "source_item_key": "message-a",
        },
        {
            "handle": "h_original_b",
            "content": "Slack actor: user:A\nI confirmed recovery.",
            "author_object_handle": "h_author",
            "source_item_key": "message-b",
        },
    ]

    def acquire(belief, continuation):
        assert belief == "olste_peer" and continuation is None
        calls.append(belief)
        if not allowed[0]:
            raise ValueError("Complete State support is no longer authorized")
        current["evidence"] = sources
        return {
            "belief": belief,
            "current_answer": initial["objects"][0]["current_beliefs"][0]["current_answer"],
            "evidence": [s["handle"] for s in sources],
            "support_evidence_count": 2,
            "continuation": None,
            "complete": True,
        }

    def read(handles):
        assert allowed[0]
        return {s["handle"]: s["content"] for s in sources if s["handle"] in handles}

    nav = EvidenceNavigation(
        initial,
        lambda: current,
        read_contents=read,
        read_state_originals=acquire,
        context_delta=lambda: {"evidence": {"upsert": current["evidence"]}},
    )

    def forbid_search(query):
        searches.append(query)
        raise AssertionError("State source reading must not spend Search")

    server = CodexSearchMcpServer(
        forbid_search,
        evidence_navigation=nav,
        references=refs,
        state_review_tools={"stage": lambda _: {}, "amend": lambda _: {}, "read": lambda _: {}},
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            tools = {t.name: t for t in (await sdk.list_tools()).tools}
            contract = tools["read_evidence"].input_schema["properties"]["reads"]
            assert contract["items"]["anyOf"][1]["required"] == ["belief"]
            for foreign in ("olste_peer", "R9999"):
                rejected = await sdk.call_tool("read_evidence", {"reads": [{"belief": foreign}]})
                assert rejected.is_error and calls == []
            result = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [{"belief": choice, "part": "full"}],
                },
            )
            assert not result.is_error, result
            packet = result.structured_content
            assert packet["state_sources"]["belief"] == choice
            assert (
                packet["state_sources"]["current_answer"]
                == (initial["objects"][0]["current_beliefs"][0]["current_answer"])
            )
            assert packet["state_sources"]["complete"]
            assert len(packet["reads"]) == 2 and len(calls) == 1
            delivered = packet["context_delta"]["evidence"]["upsert"]
            for item, original, body in zip(packet["reads"], sources, delivered, strict=True):
                assert item["evidence"] == body["handle"]
                assert item["evidence"].startswith("R")
                assert item["passages"][0]["text"] == original["content"]
            assert (
                packet["reads"][0]["source"]["author_object_handle"]
                == (packet["reads"][1]["source"]["author_object_handle"])
            )
            assert packet["reads"][0]["source"]["author_object_handle"].startswith("R")
            mixed = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [
                        {"belief": choice},
                        {"evidence": packet["reads"][0]["evidence"]},
                    ]
                },
            )
            assert mixed.structured_content["error"] == "evidence_read_rejected"
            assert len(calls) == 1
            allowed[0] = False
            denied = await sdk.call_tool("read_evidence", {"reads": [{"belief": choice}]})
            assert denied.structured_content["error"] == "evidence_read_rejected"
            assert "reads" not in denied.structured_content
            allowed[0] = True
            again = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [{"belief": choice, "part": "full"}],
                },
            )
            assert not again.is_error
            assert [r["passages"] for r in again.structured_content["reads"]] == [
                r["passages"] for r in packet["reads"]
            ]
            assert searches == []

    with server:
        asyncio.run(exercise())


def test_unconfigured_reader_preserves_its_evidence_only_contract():
    nav = EvidenceNavigation({"evidence": []}, lambda: {"evidence": []})
    assert nav.selection_schema()["items"]["required"] == ["evidence"]
    assert "anyOf" not in nav.selection_schema()["items"]
