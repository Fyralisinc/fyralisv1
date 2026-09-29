"""Real local MCP with a scripted provider; no paid model calls or semantic quality claim."""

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

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.semantic_loop import ObjectLocalStateContext, ObjectLocalStateEntryContext
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_shared_identity_core import final


class RetainedJointProvider(CodexCliProvider):
    # Exercise the retained staged joint adapter. Atomic selector mode has its own gate.
    supports_identity_selectors = False
    supports_atomic_joint_submission = False


@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("stage", [False, True])
def test_native_revision_direct_and_staged_paths_compile_same_decision(shared, stage):
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    turn = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="olste_milestone"),
                            dimension="What is the checkpoint milestone?",
                            statement=(
                                "The checkpoint milestone is August 1; single-region scope only."
                            ),
                        ),
                    ),
                ),
            )
        }
    )
    terminal = final(owner.token)
    terminal["response"].pop("investigation_assessment")
    terminal["response"].pop("no_change_evidence_handles")
    candidate = terminal["response"]["objects"][0]["beliefs"][0]
    candidate.update(
        belief="olste_milestone",
        stable_question=None,
        current_answer="The checkpoint milestone is August 7; single-region scope only.",
        admission_path="existing_consequence",
        inherit_prior_support=True,
    )
    if shared:
        terminal["identity_batch"] = None
    receipt = {}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "The checkpoint milestone is August 1; single-region scope only." in prompt
        assert "STATE" in prompt
        url_prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(
            next(value[len(url_prefix) :] for value in command if value.startswith(url_prefix))
        )

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as http,
                streamable_http_client(url, http_client=http) as streams,
                ClientSession(*streams) as client,
            ):
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                assert {"stage_state_changes", "amend_state_changes"} <= names
                staged = await client.call_tool("stage_state_changes", {"submission": terminal})
                assert not staged.is_error
                packet = staged.structured_content
                assert packet["settled"]
                assert "review_items" not in packet
                malformed = await client.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {"digest": packet["draft_digest"]},
                        "bypass": True,
                    },
                )
                assert malformed.is_error
                result = await client.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "digest": packet["draft_digest"],
                            "replacements": [],
                        }
                    },
                )
                assert result.structured_content["settled"]
                receipt["reviewed_draft"] = result.structured_content["draft_digest"]

        if stage:
            asyncio.run(invoke())
        output = {"result": receipt if stage else terminal}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = RetainedJointProvider(CodexCliConfig(), tool_runner=runner)

    def run():
        if shared:
            return provider.reconcile_identity_batch(
                turn,
                [],
                lambda _: None,
                lambda _: {"state_ready": True},
                lambda _: {},
                lambda: turn,
            )
        return provider.reconcile_beliefs_with_search(turn, lambda _: None, lambda: turn)

    result = run()
    answer = result.objects[0].beliefs[0]
    assert answer.statement == candidate["current_answer"]
    assert answer.retains_existing_meaning


def test_native_review_refresh_invalidates_pre_search_digest():
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from fyralis.providers.state_review_session import StateReviewSession
    from tests.support.providers_state_change_review import case

    request, payload = case("ANC-46 is open.", "ANC-46 is accepted.")
    current = request
    session = StateReviewSession(lambda: current)

    def search(_):
        nonlocal current
        owner = current.objects[-1]
        current = current.model_copy(
            update={
                "objects": (
                    current.objects[0],
                    owner.model_copy(
                        update={
                            "beliefs": (
                                owner.beliefs[0].model_copy(
                                    update={
                                        "statement": (
                                            "ANC-46 is accepted only for single-region recovery."
                                        )
                                    }
                                ),
                            )
                        }
                    ),
                )
            }
        )
        return SimpleNamespace(model_dump=lambda **_: {"remaining_search_rounds": 0})

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            staged = (
                await client.call_tool("stage_state_changes", {"submission": payload})
            ).structured_content
            await client.call_tool("search_memory", {"questions": ["ANC-46 latest scope?"]})
            stale = (
                await client.call_tool(
                    "amend_state_changes",
                    {"amendment": {"digest": staged["draft_digest"]}},
                )
            ).structured_content
            assert stale["settled"]
            assert stale["draft_digest"] != staged["draft_digest"]
            refreshed = (
                await client.call_tool("stage_state_changes", {"submission": payload})
            ).structured_content
            assert refreshed["draft_digest"] != staged["draft_digest"]
            assert "single-region" in current.objects[-1].beliefs[0].statement

    with CodexSearchMcpServer(search, state_review_tools=session.tools) as server:
        asyncio.run(exercise(server))


def test_terminal_schema_has_provider_compatible_object_root():
    from fyralis.providers.state_review_session import terminal_schema

    base = {
        "type": "object",
        "properties": {"response": {"type": "string"}},
        "required": ["response"],
        "additionalProperties": False,
    }
    schema = terminal_schema(base)
    assert schema["type"] == "object" and "anyOf" not in schema
    assert schema["required"] == ["result"]
    jsonschema.validate({"result": {"reviewed_draft": "digest"}}, schema)
    jsonschema.validate({"result": {"response": "safe direct"}}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"reviewed_draft": "digest"}, schema)


def test_legacy_identity_noop_cannot_finalize_against_unread_state():
    from tests.providers.shared_identity_fixture import SharedFixture

    initial = native_turn()
    latest = initial

    def apply(_):
        nonlocal latest
        latest = initial.model_copy(
            update={
                "object_local_states": (
                    ObjectLocalStateContext(
                        object_handle=initial.object_state_target_handles[0],
                        entries=(
                            ObjectLocalStateEntryContext(
                                entry=ObjectLocalStateEntryHandle(token="olste_unread"),
                                dimension="Approval status",
                                statement="Approval is pending.",
                            ),
                        ),
                    ),
                )
            }
        )
        return {"status": "accepted"}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        payload = {
            "result": {
                "response": {
                    "kind": "finalize",
                    "objects": [],
                    "open_investigations": [],
                    "investigation_decisions": [],
                    "no_change_evidence_handles": ["h_trigger"],
                }
            }
        }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(payload))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = RetainedJointProvider(CodexCliConfig(), tool_runner=runner)
    with pytest.raises(CodexCliProtocolError, match="existing State arrived only after"):
        provider.reconcile_with_identity(
            initial, SharedFixture().context, lambda _: None, apply, lambda: latest
        )


@pytest.mark.parametrize("shared", [False, True])
@pytest.mark.parametrize("acknowledge", [False, True])
@pytest.mark.parametrize(
    "before,source,reason",
    [
        (
            "As of July 1, LNS-22 was in progress.",
            "On July 8, LNS-22 is Done.",
            "The July 8 completion does not invalidate the explicitly dated July 1 history.",
        ),
        (
            "Mina reports LNS-22 complete; Hana reports LNS-22 still awaiting review. "
            "No governing correction is established.",
            "Mina repeats that LNS-22 is complete; this message does not settle Hana's review.",
            "The repeated Mina account does not supersede Hana's independently attributed "
            "review account. Preserve both perspectives and their unresolved difference.",
        ),
    ],
)
def test_native_no_change_preserves_perspectives_with_or_without_staging(
    shared, acknowledge, before, source, reason
):
    """Ordinary/shared finalization preserves the model decision without synthetic review."""
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    evidence = turn.context.visible_evidence[0].model_copy(update={"content": source})
    turn = turn.model_copy(
        update={
            "context": turn.context.model_copy(update={"visible_evidence": (evidence,)}),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="olste_perspective"),
                            dimension="What is the recorded LNS-22 account?",
                            statement=before,
                        ),
                    ),
                ),
            ),
        }
    )
    terminal = final(owner.token)
    terminal["response"].pop("investigation_assessment")
    terminal["response"].pop("no_change_evidence_handles")
    terminal["response"]["objects"] = []
    if shared:
        terminal["identity_batch"] = None

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        result = terminal
        if acknowledge:
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

            async def review():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as http,
                    streamable_http_client(url, http_client=http) as streams,
                    ClientSession(*streams) as client,
                ):
                    await client.initialize()
                    staged = await client.call_tool("stage_state_changes", {"submission": terminal})
                    assert not staged.is_error
                    packet = staged.structured_content
                    assert packet["settled"]
                    assert before in prompt and source in prompt
                    return {"reviewed_draft": packet["draft_digest"]}

            result = asyncio.run(review())
        output = {"result": result}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = RetainedJointProvider(CodexCliConfig(), tool_runner=runner)

    def run():
        if shared:
            return provider.reconcile_identity_batch(
                turn,
                [],
                lambda _: None,
                lambda _: {"state_ready": True},
                lambda _: {},
                lambda: turn,
            )
        return provider.reconcile_beliefs_with_search(turn, lambda _: None, lambda: turn)

    result = run()
    assert result.objects == ()
    assert result.no_change_evidence_handles == ()  # Host accounts for omitted trigger IDs.
    assert turn.object_local_states[0].entries[0].statement == before
