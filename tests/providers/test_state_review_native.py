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
from fyralis.providers.state_review_session import restore_truncated_belief_refs
from fyralis.semantic_loop import ObjectLocalStateContext, ObjectLocalStateEntryContext
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_shared_identity_core import final


def test_native_state_id_suffix_repair_is_unique_and_owner_scoped():
    issued = {
        "h_owner": {"olste_a1234f", "olste_b1234e", "olste_b1234f"},
        "h_other": {"olste_c1234f"},
    }
    source = {
        "response": {
            "objects": [
                {
                    "object": "h_owner",
                    "beliefs": [
                        {"belief": "olste_a1234"},
                        {"belief": "olste_b1234"},
                        {"belief": "olste_c1234"},
                        {"belief": "olste_a123"},
                    ],
                }
            ]
        }
    }
    repaired = restore_truncated_belief_refs(source, issued)
    assert [row["belief"] for row in repaired["response"]["objects"][0]["beliefs"]] == [
        "olste_a1234f",
        "olste_b1234",
        "olste_c1234",
        "olste_a123",
    ]
    assert source["response"]["objects"][0]["beliefs"][0]["belief"] == "olste_a1234"


@pytest.mark.parametrize(
    "shared,stage,truncated",
    [
        (False, False, False),
        (False, True, False),
        (True, False, False),
        (True, True, False),
        (True, True, True),
    ],
)
def test_revision_retains_host_validation_with_direct_native_or_staged_submission(
    shared, stage, truncated
):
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
    if truncated:
        candidate["belief"] = "olste_mileston"
    if shared:
        terminal["identity_batch"] = None
        terminal["response"].pop("no_change_evidence_handles", None)
    model_submission = terminal
    receipt = {}
    validations = []

    def validate(response):
        validations.append(response)
        return ("injected_canonical_rejection",) if len(validations) == 1 else ()

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        resumed = command[1:3] == ("exec", "resume")
        if resumed:
            assert "NATIVE FINAL PROPOSAL REPAIR" in prompt
            assert "rejected_submission" not in prompt
        else:
            if shared and stage:
                assert "JOINT IDENTITY AND STATE:" in prompt
            if shared:
                assert "STAGING FIELD CONTRACT\n" in prompt
                assert "STAGING SUBMISSION SCHEMA\n" not in prompt
            else:
                assert "STAGING SUBMISSION SCHEMA\n" in prompt
            assert '"basis_evidence_handles"' in prompt
            from fyralis.semantic_loop import OBJECT_STATE_MEANING_GUIDANCE

            if shared:
                from fyralis.providers.state_meaning_compact import GUIDANCE

                assert prompt.count(GUIDANCE) == 1
                assert "Source navigation, instructions addressed to an agent" in prompt
            else:
                assert prompt.count(OBJECT_STATE_MEANING_GUIDANCE) == 1
            assert (
                "NATIVE JOINT SUBMISSION" if shared else "MECHANICAL STATE VALIDATION"
            ) in prompt
            assert "host staging validates mechanics only" in prompt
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
                listed = (await client.list_tools()).tools
                names = {t.name for t in listed}
                assert {"stage_state_changes", "amend_state_changes"} <= names
                amendment = next(t for t in listed if t.name == "amend_state_changes")
                wire = amendment.input_schema["properties"]["amendment"]
                assert set(wire["properties"]) == {
                    "updates",
                    "additions",
                    "removals",
                    "candidate",
                    "support_checks",
                }
                assert wire["properties"]["candidate"]["enum"] == ["last_settled"]
                assert "path" not in wire["properties"]
                jsonschema.validate(
                    {"updates": [{"target": "issued", "fields": {"reason": "Corrected"}}]},
                    wire,
                )
                for malformed in (
                    {"repair_digest": "issued", "path": "response.goal_updates", "value": []},
                    {
                        "repair_digest": "issued",
                        "replacements": [{"path": "response.goal_updates", "value": []}],
                    },
                ):
                    with pytest.raises(jsonschema.ValidationError):
                        jsonschema.validate(malformed, wire)
                if not resumed:
                    staged = await assess_fixture_support(
                        client,
                        await client.call_tool(
                            "stage_state_changes", {"submission": model_submission}
                        ),
                    )
                    assert not staged.is_error
                    packet = staged.structured_content
                    assert packet["admission_errors"] == ["injected_canonical_rejection"]
                    assert "draft_digest" not in packet
                else:
                    retained = await client.call_tool("read_state_draft", {"query": {}})
                    assert retained.structured_content["requires_validation"]
                staged = await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {"amendment": {"updates": []}},
                    ),
                )
                packet = staged.structured_content
                assert packet.get("settled"), packet
                assert "review_items" not in packet and "evidence" not in packet
                if resumed:
                    receipt["done"] = True
                    return
                malformed = await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {"updates": []},
                            "bypass": True,
                        },
                    ),
                )
                assert malformed.is_error
                result = await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {"amendment": {"updates": []}},
                    ),
                )
                assert result.structured_content["settled"]
                receipt["done"] = True

        if stage or resumed:
            asyncio.run(invoke())
        output = {"result": receipt if stage or resumed else terminal}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(
            command,
            0,
            json.dumps(
                {"type": "thread.started", "thread_id": "01a0e166-e956-7271-b8b7-10126193b5f2"}
            )
            + "\n",
            "",
        )

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def run():
        if shared:
            return provider.reconcile_identity_batch(
                turn,
                [],
                lambda _: None,
                lambda _: {"state_ready": True, "local_to_object_ids": {}},
                lambda _: {},
                lambda: turn,
                validate_proposal=validate,
            )
        return provider.reconcile_beliefs_with_search(
            turn, lambda _: None, lambda: turn, validate_proposal=validate
        )

    if not stage and not shared:
        with pytest.raises((ValueError, CodexCliProtocolError, jsonschema.ValidationError)):
            run()
    else:
        result = run()
        answer = result.objects[0].beliefs[0]
        assert answer.belief.token == "olste_milestone"
        assert answer.statement == candidate["current_answer"]
        assert answer.retains_existing_meaning
        if shared and not stage:
            assert len(validations) == 2  # One concrete rejection, one corrected final.


def test_native_search_preserves_unchanged_proposal_digest_and_current_context():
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
                await assess_fixture_support(
                    client, await client.call_tool("stage_state_changes", {"submission": payload})
                )
            ).structured_content
            await client.call_tool("search_memory", {"questions": ["ANC-46 latest scope?"]})
            amended = (
                await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {"amendment": {"updates": []}},
                    ),
                )
            ).structured_content
            assert amended["settled"]
            assert amended["draft_digest"] == staged["draft_digest"]
            assert session.finalize({"result": {"done": True}}) == payload
            refreshed = (
                await assess_fixture_support(
                    client, await client.call_tool("stage_state_changes", {"submission": payload})
                )
            ).structured_content
            assert refreshed["draft_digest"] == staged["draft_digest"]
            assert refreshed["settled"]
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
    jsonschema.validate({"result": {"done": True}}, schema)
    with pytest.raises(jsonschema.ValidationError):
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
                }
            }
        }
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(payload))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    with pytest.raises(CodexCliProtocolError, match="existing State arrived only after"):
        provider.reconcile_with_identity(
            initial, SharedFixture().context, lambda _: None, apply, lambda: latest
        )


def test_native_terminal_identity_hands_new_state_to_the_repair_conversation():
    initial = native_turn()
    latest = initial
    owner = initial.object_state_target_handles[0]
    calls = []
    applies = []
    old_answer = "The checkpoint milestone is August 1; single-region scope only."
    new_answer = "The checkpoint milestone is August 7; single-region scope only."

    def apply(batch):
        nonlocal latest
        applies.append(batch)
        latest = initial.model_copy(
            update={
                "object_local_states": (
                    ObjectLocalStateContext(
                        object_handle=owner,
                        entries=(
                            ObjectLocalStateEntryContext(
                                entry=ObjectLocalStateEntryHandle(token="olste_newly_issued"),
                                dimension="What is the checkpoint milestone?",
                                statement=old_answer,
                            ),
                        ),
                    ),
                )
            }
        )
        return {"state_ready": True, "local_to_object_ids": {}}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        terminal = final(owner.token)
        terminal["identity_batch"] = None
        terminal["response"].pop("investigation_assessment")
        terminal["response"].pop("no_change_evidence_handles", None)
        candidate = terminal["response"]["objects"][0]["beliefs"][0]
        candidate["current_answer"] = new_answer
        if len(calls) == 2:
            assert command[1:3] == ("exec", "resume")
            repair = json.loads(prompt.split("NATIVE FINAL PROPOSAL REPAIR\n", 1)[1])
            assert not repair["rejection"]["settled"]
            assert "olste_newly_issued" in json.dumps(repair["context_delta"])
            assert old_answer in json.dumps(repair["context_delta"])
            assert "context_delta" not in repair["rejection"]["identity_result"]
            candidate.update(
                belief="olste_newly_issued",
                stable_question=None,
                admission_path="existing_consequence",
                inherit_prior_support=True,
            )
            targets = repair["rejection"]["edit_targets"]
            old = next(
                row["target"]
                for row in targets
                if row["kind"] == "fields"
                and row.get("stable_question") == "What is the checkpoint milestone?"
            )
            beliefs = next(
                row["target"]
                for row in targets
                if row["kind"] == "collection"
                and row["label"] == "beliefs"
                and row.get("owner") == owner.token
            )
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

            async def correct():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as http,
                    streamable_http_client(url, http_client=http) as streams,
                    ClientSession(*streams) as client,
                ):
                    await client.initialize()
                    amended = await assess_fixture_support(
                        client,
                        await client.call_tool(
                            "amend_state_changes",
                            {
                                "amendment": {
                                    "removals": [old],
                                    "additions": [{"target": beliefs, "value": candidate}],
                                }
                            },
                        ),
                    )
                    assert not amended.is_error and amended.structured_content["settled"], amended

            asyncio.run(correct())
            result = {"done": True}
        else:
            result = terminal
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate({"result": result}, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": result})
        )
        return subprocess.CompletedProcess(
            command,
            0,
            '{"type":"thread.started","thread_id":"01a0e166-e956-7271-b8b7-10126193b5f2"}\n',
            "",
        )

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    output = provider.reconcile_identity_batch(
        initial,
        [],
        lambda _: None,
        apply,
        lambda _: {},
        lambda: latest,
        validate_proposal=lambda _: (),
    )
    assert len(calls) == 2 and len(applies) == 1
    assert output.objects[0].beliefs[0].statement == new_answer
    assert output.objects[0].beliefs[0].retains_existing_meaning


def test_native_terminal_goal_rejection_keeps_repair_digest_for_amendment():
    """A rejected direct proposal must survive into the resumed MCP conversation."""
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    proposal = final(owner.token)
    proposal["identity_batch"] = None
    proposal["response"].pop("investigation_assessment")
    proposal["response"].pop("no_change_evidence_handles", None)
    calls = []
    validations = []

    def validate(response):
        validations.append(response)
        return ("goal_object_not_grounded",) if len(validations) == 1 else ()

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        if len(calls) == 1:
            output = {"result": proposal}
        else:
            assert command[1:3] == ("exec", "resume")
            repair = json.loads(prompt.split("NATIVE FINAL PROPOSAL REPAIR\n", 1)[1])
            assert repair["rejection"]["edit_targets"]
            url_prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(
                next(value[len(url_prefix) :] for value in command if value.startswith(url_prefix))
            )

            async def amend():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as http,
                    streamable_http_client(url, http_client=http) as streams,
                    ClientSession(*streams) as client,
                ):
                    await client.initialize()
                    result = await assess_fixture_support(
                        client,
                        await client.call_tool(
                            "amend_state_changes",
                            {"amendment": {"updates": []}},
                        ),
                    )
                    assert not result.is_error
                    assert result.structured_content["settled"]
                    return {"done": True}

            output = {"result": asyncio.run(amend())}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(
            command,
            0,
            '{"type":"thread.started","thread_id":"01a0e166-e956-7271-b8b7-10126193b5f2"}\n',
            "",
        )

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    output = provider.reconcile_identity_batch(
        turn,
        [],
        lambda _: None,
        lambda _: {"state_ready": True, "local_to_object_ids": {}},
        lambda _: {},
        lambda: turn,
        validate_proposal=validate,
    )
    assert len(calls) == 2
    assert len(validations) == 2
    assert output.objects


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
def test_native_no_change_preserves_perspectives_without_semantic_gate(
    shared, acknowledge, before, source, reason
):
    """Issued context carries meaning; no-change needs no host-generated semantic review."""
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
    terminal["response"]["objects"] = []
    terminal["response"].pop("no_change_evidence_handles")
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
                    staged = await assess_fixture_support(
                        client,
                        await client.call_tool("stage_state_changes", {"submission": terminal}),
                    )
                    assert not staged.is_error
                    packet = staged.structured_content
                    assert packet.get("settled"), packet
                    assert "review_items" not in packet
                    assert before in prompt and source in prompt
                    return {"done": True}

            result = asyncio.run(review())
        output = {"result": result}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(output, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def run():
        if shared:
            return provider.reconcile_identity_batch(
                turn,
                [],
                lambda _: None,
                lambda _: {"state_ready": True, "local_to_object_ids": {}},
                lambda _: {},
                lambda: turn,
            )
        return provider.reconcile_beliefs_with_search(turn, lambda _: None, lambda: turn)

    result = run()
    assert result.objects == ()
    assert result.no_change_evidence_handles == ()


def test_rejected_first_stage_accepts_its_repair_digest_in_digest_field():
    import copy

    from fyralis.providers.state_review_session import StateReviewSession
    from tests.support.providers_state_change_review import case

    request, payload = case("Old", "Bad")
    session = StateReviewSession(
        lambda: request,
        validator=lambda p, _: (
            ("ambiguous",)
            if p["source_reviews"][0]["candidates"][0]["current_answer"] == "Bad"
            else ()
        ),
    )
    rejected = session.stage(payload)
    assert not rejected["settled"] and "draft_digest" not in rejected
    assert "No State draft exists" in rejected["instructions"]
    with pytest.raises(ValueError, match="no State draft is staged"):
        session.amend({"digest": "stale", "replacements": []})
    row = payload["source_reviews"][0]
    fixed = copy.deepcopy(row["candidates"][0])
    fixed["current_answer"] = "Good"
    settled = session.amend(
        {
            "digest": rejected["repair_digest"],
            "replacements": [
                {"evidence": row["evidence"], "candidate_index": 0, "candidate": fixed}
            ],
        }
    )
    assert settled["settled"]
    assert (
        session.finalize({"result": {"reviewed_draft": settled["draft_digest"]}})["source_reviews"][
            0
        ]["candidates"][0]["current_answer"]
        == "Good"
    )


def test_shared_identity_acceptance_precedes_state_validation_in_same_cli_session():
    turn = native_turn()
    terminal = final(turn.object_state_target_handles[0].token)
    terminal["response"].pop("investigation_assessment")
    terminal["response"].pop("no_change_evidence_handles")
    terminal["identity_batch"] = {"sources": [], "finish": True}
    checks = []
    applied = []

    def validate(_response):
        assert applied
        checks.append(1)
        return ()

    def apply_batch(_batch):
        applied.append(1)
        return {"state_ready": True, "local_to_object_ids": {}}

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "STAGING FIELD CONTRACT\n" in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as http,
                streamable_http_client(url, http_client=http) as streams,
                ClientSession(*streams) as client,
            ):
                await client.initialize()
                initial = await client.call_tool("stage_state_changes", {"submission": terminal})
                assert initial.structured_content["identity_result"]["state_ready"]
                staged = await assess_fixture_support(client, initial)
                assert staged.structured_content.get("settled"), staged.structured_content
                return {"done": True}

        completed = asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": completed})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.reconcile_identity_batch(
        turn,
        [],
        lambda _: None,
        apply_batch,
        lambda _: {},
        lambda: turn,
        validate_proposal=validate,
    )
    assert len(applied) == 1  # settled staging already accepted identity
    assert len(checks) == 1


def test_parser_rejected_first_belief_envelope_can_be_restaged():
    from fyralis.providers.codex_cli import reconciliation_request
    from fyralis.providers.state_review_session import StateReviewSession

    turn = native_turn()
    request = reconciliation_request(turn, identity_pending=True)
    valid = final(turn.object_state_target_handles[0].token)
    valid["response"].pop("investigation_assessment", None)
    valid["identity_batch"] = None
    bad = json.loads(json.dumps(valid))
    del bad["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"]
    session = StateReviewSession(
        lambda: request,
        validator=CodexCliProvider._review_validator(
            lambda: turn, lambda _response: (), allow_joint_identity=True
        ),
    )
    rejected = session.stage(bad)
    assert rejected["resubmit_allowed"]
    assert "missing=['basis_evidence_handles']" in rejected["admission_errors"][0]
    assert "repair_digest" not in rejected
    assert session.stage(valid)["settled"]


def test_native_pending_draft_read_and_targeted_repair():
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from fyralis.providers.state_review_session import StateReviewSession
    from tests.support.providers_state_change_review import case

    request, payload = case("Old", "Bad")
    session = StateReviewSession(
        lambda: request,
        validator=lambda p, _: (
            ("ambiguous",)
            if p["source_reviews"][0]["candidates"][0]["current_answer"] == "Bad"
            else ()
        ),
    )

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as client,
        ):
            await client.initialize()
            rejected = (
                await assess_fixture_support(
                    client, await client.call_tool("stage_state_changes", {"submission": payload})
                )
            ).structured_content
            view = (
                await client.call_tool(
                    "read_state_draft",
                    {"query": {"evidence": [payload["source_reviews"][0]["evidence"]]}},
                )
            ).structured_content
            assert view["repair_digest"] == rejected["repair_digest"]
            assert "Choose issued edit_targets" in rejected["instructions"]
            selected = next(
                target["target"]
                for target in view["edit_targets"]
                if target["kind"] == "fields" and "current_answer" in target["fields"]
            )
            accepted = (
                await assess_fixture_support(
                    client,
                    await client.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {"target": selected, "fields": {"current_answer": "Good"}}
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert accepted["settled"]
            assert (
                session.finalize({"result": {"done": True}})["source_reviews"][0]["candidates"][0][
                    "current_answer"
                ]
                == "Good"
            )

    with CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools) as server:
        asyncio.run(exercise(server))


def test_draft_read_is_enabled_in_real_codex_command():
    from fyralis.providers.codex_cli import _mcp_command_config

    command = _mcp_command_config("http://localhost", "TEST_TOKEN", 600, state_review_enabled=True)
    enabled = next(v for v in command if ".enabled_tools=" in v)
    assert "read_state_draft" in json.loads(enabled.split("=", 1)[1])
    assert any("tools.read_state_draft.approval_mode" in v for v in command)
    assert "mcp_servers.fyralis_search.tool_timeout_sec=300.0" in command


def test_digest_only_schema_omits_unused_definitions_but_fallback_keeps_them():
    from fyralis.providers.state_review_session import terminal_schema

    base = {
        "type": "object",
        "$defs": {"Answer": {"type": "string", "minLength": 1}},
        "properties": {"response": {"$ref": "#/$defs/Answer"}},
        "required": ["response"],
        "additionalProperties": False,
    }
    required = terminal_schema(base, require_review=True)
    fallback = terminal_schema(base)
    assert "$defs" not in required
    assert fallback["$defs"] == base["$defs"]
    for schema in (required, fallback):
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate({"result": {"done": True}}, schema)
        for rejected in (
            {"reviewed_draft": "valid-digest"},
            {"reviewed_draft": ""},
            {"done": False},
        ):
            with pytest.raises(jsonschema.ValidationError):
                jsonschema.validate({"result": rejected}, schema)
    jsonschema.validate({"result": {"response": "direct answer"}}, fallback)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"result": {"response": "direct answer"}}, required)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"result": {"response": ""}}, fallback)


@pytest.mark.parametrize("restore", [False, True])
def test_shared_search_preview_requires_read_and_checkpoints_ranges(restore):
    from fyralis.foundation import HandleKind, RunHandle

    turn = native_turn()
    extra = turn.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_found"),
            "content": "Background.\n" * 200 + "Approval pending Security.\n",
        }
    )
    current = turn
    checkpoints = []
    terminal = final(turn.object_state_target_handles[0].token)
    terminal["identity_batch"] = None
    terminal["response"].pop("investigation_assessment")
    terminal["response"].pop("no_change_evidence_handles")
    terminal["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
        "h_trigger",
        "h_found",
    ]

    def search(_):
        nonlocal current
        current = turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={
                        "visible_evidence": (*turn.context.visible_evidence, extra),
                    }
                ),
                "model_evidence_handles": (*turn.model_evidence_handles, extra.handle),
            }
        )
        return SimpleNamespace(model_dump=lambda **_: {"ordinal": 1, "results": []})

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert any("enabled_tools" in v and "read_evidence" in v for v in command)
        assert "SELECTIVE SOURCE READING" in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as http,
                streamable_http_client(url, http_client=http) as streams,
                ClientSession(*streams) as client,
            ):
                await client.initialize()
                assert "read_evidence" in {t.name for t in (await client.list_tools()).tools}
                found = await client.call_tool(
                    "search_memory", {"questions": ["Approval Security?"]}
                )
                assert not found.is_error
                preview = found.structured_content["context_delta"]["evidence"]["upsert"][0]
                assert preview["content"] is None
                delivered = found.structured_content["context_delta"]["source_reads"]
                assert delivered[0]["passages"]
                match = preview["navigation"]["match_locations"][0]
                read = await client.call_tool(
                    "read_evidence",
                    {
                        "reads": [
                            {
                                "evidence": "h_found",
                                "part": match["choice"],
                            }
                        ]
                    },
                )
                assert not read.is_error
                assert read.structured_content["reads"][0]["already_read"]
                staged = await assess_fixture_support(
                    client, await client.call_tool("stage_state_changes", {"submission": terminal})
                )
                assert staged.structured_content.get("settled"), staged.structured_content
                return {"done": True}

        completed = asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": completed})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.reconcile_identity_batch(
        turn,
        [],
        search,
        lambda _: {"state_ready": True, "local_to_object_ids": {}},
        lambda _: {},
        lambda: current,
        validate_proposal=lambda _: (),
        state_checkpoint=checkpoints.append,
        restored_state={
            "payload": terminal,
            "feedback": {},
            "evidence_reads": [{"evidence": "historical", "start": 0, "end": 5}],
        }
        if restore
        else None,
    )
    assert checkpoints[-1]["evidence_reads"][-1]["evidence"] == "h_found"
    if restore:
        assert checkpoints[-1]["evidence_reads"][0]["evidence"] == "historical"
