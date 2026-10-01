"""The native provider advertises and delivers provisional identity context."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.providers.shared_identity_fixture import SharedFixture
from tests.support.providers_assimilation_handles import model_reply
from tests.support.providers_shared_identity_core import final


def test_native_resolve_read_is_callable_and_returns_context_delta():
    fixture = SharedFixture()
    calls = []

    def resolve(batch):
        calls.append(batch)
        return {"status": "prepared", "published": False}, fixture.turn

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "resolve_and_read" in prompt
        assert "resolve_and_read" in " ".join(command)
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def exercise():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert "resolve_and_read" in names
                assert "apply_identity_decisions" not in names
                result = await session.call_tool(
                    "resolve_and_read", {"batch": {"sources": [], "finish": True}}
                )
                assert not result.is_error
                assert result.structured_content["published"] is False
                assert "context_delta" in result.structured_content
                invalid = await session.call_tool(
                    "resolve_and_read",
                    {"batch": {"sources": [], "finish": True}, "tenant": "spoof"},
                )
                assert invalid.is_error

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                model_reply(fixture.turn, {"result": {"identity_batch": None, **final("S1/N1")}})
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.propose_atomic_joint_batch(
        fixture.turn,
        [{"source": "S1", "passages": []}],
        fixture.search,
        lambda _: {},
        lambda: fixture.turn,
        resolve_and_read=resolve,
    )
    assert len(calls) == 1


def test_native_document_tool_preserves_metadata_and_delivers_full_adjacent_section():
    from fyralis.foundation import HandleKind, RunHandle

    fixture = SharedFixture()
    context = fixture.turn.context
    seed = context.visible_evidence[0].model_copy(
        update={
            "document_key": "doc",
            "document_title": "Runbook",
            "document_revision_key": "r1",
            "section_key": "first",
            "section_ordinal": 1,
            "section_count": 3,
            "heading_path": ("Setup",),
        }
    )
    fixture.turn = fixture.turn.model_copy(
        update={"context": context.model_copy(update={"visible_evidence": (seed,)})}
    )
    second = seed.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_second"),
            "content": "Test result. " * 400,
            "section_key": "second",
            "section_ordinal": 2,
        }
    )
    calls = []

    def read(handles):
        calls.append(handles)
        fixture.turn = fixture.turn.model_copy(
            update={
                "context": fixture.turn.context.model_copy(
                    update={"visible_evidence": (seed, second)}
                ),
                "model_evidence_handles": (*fixture.turn.model_evidence_handles, second.handle),
            }
        )
        return {
            "sections": [
                {"evidence": seed.handle.token, "adjacent_evidence": [second.handle.token]}
            ]
        }, fixture.turn

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert '"section_count":3' in prompt
        assert '"section_ordinal":1' in prompt
        assert "never parent-document offsets" in prompt
        assert "read_document_sections" in " ".join(command)
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        packet = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
            )[0]
        )

        async def exercise():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "read_document_sections", {"evidence": [packet["evidence"][0]["handle"]]}
                )
                assert not result.is_error
                rows = result.structured_content["context_delta"]["evidence"]["upsert"]
                delivered = next(row for row in rows if row["section_ordinal"] == 2)
                assert delivered["handle"].startswith("R")
                assert delivered["content"] == second.content
                assert delivered["section_count"] == 3 and delivered["offset_scope"] == "section"
                again = await session.call_tool(
                    "read_evidence",
                    {"reads": [{"evidence": delivered["handle"], "start": 0, "end": 999999}]},
                )
                assert again.structured_content["reads"][0]["already_read"] is True

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                model_reply(fixture.turn, {"result": {"identity_batch": None, **final("S1/N1")}})
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    CodexCliProvider(CodexCliConfig(), tool_runner=runner).propose_atomic_joint_batch(
        fixture.turn,
        [{"source": "S1", "passages": []}],
        fixture.search,
        lambda _: {},
        lambda: fixture.turn,
        read_document_sections=read,
    )
    assert calls == [(seed.handle.token,)]
