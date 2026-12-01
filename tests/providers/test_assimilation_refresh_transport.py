"""Native context refresh remains off-loop, serialized and fatal on trusted host faults."""

import asyncio
import threading

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.providers.test_learning_native_host_fault_contract import _client_command
from tests.providers.test_native_staging_consistency import sdk_client

QUERY = {"lookup": {"sources": [{"source": "S1", "names": ["Atlas"]}]}}


def server_options(refresh):
    return {
        "identity_batch_tools": {
            "lookup": lambda _: {
                "sources": [],
                "context_delta": {"required_state_review_entry_handles": {"replace": []}},
            }
        },
        "state_review_tools": {
            "stage": lambda _: {},
            "amend": lambda _: {},
            "read": lambda _: {},
            "refresh": refresh,
        },
    }


def test_native_context_refresh_is_serialized_outside_the_server_event_loop():
    seen = []
    server = None

    def refresh(_):
        seen.append((threading.get_ident(), server._execution_lock.locked()))
        return {}

    server = CodexSearchMcpServer(lambda _: None, **server_options(refresh))

    async def exercise():
        async with sdk_client(server) as sdk:
            result = await sdk.call_tool("lookup_objects", QUERY)
            assert not result.is_error, result
            assert "context_delta" in result.structured_content

    with server:
        asyncio.run(exercise())
        assert len(seen) == 1
        assert seen[0][0] != server._thread.ident
        assert seen[0][1] is True


def test_native_refresh_host_fault_aborts_before_model_receives_feedback(tmp_path):
    def broken(_):
        raise SemanticHostDefect("Trusted current-draft context refresh failed")

    marker = tmp_path / "received-feedback.json"
    with CodexSearchMcpServer(lambda _: None, **server_options(broken)) as server:
        with pytest.raises(SemanticHostDefect, match="context refresh failed"):
            _run_process(
                _client_command(marker, "lookup_objects", QUERY),
                "",
                tmp_path,
                5,
                child_environment={"TEST_TOKEN": server.token, "TEST_URL": server.url},
                abort=server.raise_if_host_defect,
            )
        assert not marker.exists()
        with pytest.raises(SemanticHostDefect):
            server.raise_if_host_defect()
    assert not marker.exists()


def test_native_refreshed_required_choices_match_the_delivered_body_without_another_read():
    from fyralis.providers.assimilation_handles import (
        AssimilationHandles,
        AssimilationReferenceError,
    )

    refs = AssimilationHandles()
    owner, entry = "h_new_owner", "olste_new_required"
    delta = {
        "objects": {
            "upsert": [
                {
                    "object": owner,
                    "current_beliefs": [
                        {
                            "belief": entry,
                            "stable_question": "What governs release?",
                            "current_answer": "Release still requires sign-off.",
                        }
                    ],
                }
            ]
        }
    }
    # The real Session error uses a typed tuple. The refresh callback is appended
    # after the SDK's ordinary JSON serialization and must traverse that array too.
    tools = server_options(
        lambda _: {
            "settled": False,
            "required_state_reviews": (
                {"object": owner, "belief": entry, "question": "What governs release?"},
            ),
            "canonical_feedback": {"object": "h_rejected_not_issued"},
        }
    )
    tools["identity_batch_tools"]["lookup"] = lambda _: {
        "sources": [],
        "context_delta": delta,
        "state_reads": [{"object": owner}],
    }
    server = CodexSearchMcpServer(lambda _: None, references=refs, **tools)

    async def exercise():
        async with sdk_client(server) as sdk:
            result = await sdk.call_tool("lookup_objects", QUERY)
            assert not result.is_error, result
            shown = result.structured_content
            (review,) = shown["draft_status"]["required_state_reviews"]
            (body,) = shown["context_delta"]["objects"]["upsert"]
            assert review["object"] == body["object"] == shown["state_reads"][0]["object"]
            assert review["belief"] == body["current_beliefs"][0]["belief"]
            assert review["object"].startswith("R") and review["belief"].startswith("R")
            assert refs.decode({"object": review["object"], "belief": review["belief"]}) == {
                "object": owner,
                "belief": entry,
            }
            assert body["current_beliefs"][0]["current_answer"] == (
                "Release still requires sign-off."
            )
            assert shown["draft_status"]["canonical_feedback"]["object"] == (
                "h_rejected_not_issued"
            )
            with pytest.raises(AssimilationReferenceError):
                refs.decode({"object": "h_rejected_not_issued"})

    with server:
        asyncio.run(exercise())
