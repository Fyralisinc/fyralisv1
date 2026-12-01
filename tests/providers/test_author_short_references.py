"""Actual author wire selects choices; canonical callbacks own identifiers and digests."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.assimilation_handles import AssimilationHandles, AssimilationReferenceError
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.state_review_session import StateReviewSession
from tests.providers.shared_identity_fixture import SharedFixture
from tests.providers.test_interaction_contracts import sdk_client
from tests.providers.test_native_staging_consistency import proposal
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client


@pytest.mark.parametrize(
    "path,value",
    [
        (["response", "objects", 0, "object"], "h_owner"),
        (["response", "objects", 0, "beliefs", 0, "basis_evidence_handles"], ["h_source"]),
        (["response", "objects", 0, "beliefs", 0, "basis_evidence_handles", 0], "h_source"),
        ("/response/objects/0/beliefs/0/basis_evidence_handles/0", "h_source"),
    ],
)
def test_reference_valued_amendments_decode_the_target_field(path, value):
    refs = AssimilationHandles()
    refs.issue({"object": "h_owner", "evidence": "h_source", "repair_digest": "a" * 64})
    canonical = {"repair_digest": "a" * 64, "replacements": [{"path": path, "value": value}]}
    shown = refs.display(canonical)
    assert "h_" not in json.dumps(shown) and "a" * 64 not in json.dumps(shown)
    assert refs.decode(shown) == canonical
    prose = {
        "path": ["response", "objects", 0, "beliefs", 0, "current_answer"],
        "value": "Literal h_owner and R1 remain source text.",
    }
    assert refs.decode(refs.issue(prose)) == prose


def test_dynamic_choices_do_not_renumber_or_rewrite_meaning_or_infer_unknown_ids():
    refs = AssimilationHandles()
    packet = {
        "author_object": "h_owner",
        "bound_objects": ["h_owner"],
        "evidence": "h_source",
        "content": "Literal h_source and R1.",
    }
    shown = refs.issue(packet)
    assert shown["author_object"] == shown["bound_objects"][0] == "R1"
    assert shown["content"] == packet["content"]
    assert refs.decode(shown) == packet
    assert refs.issue({"belief": "olste_old"})["belief"] == "R3"
    assert refs.issue(packet) == shown
    assert refs.search_question("evidence:R2") == "evidence:h_source"
    with pytest.raises(AssimilationReferenceError):
        refs.decode({"evidence": "R99"})
    assert refs.display({"evidence": "h_source_typo"})["evidence"] == "h_source_typo"


def test_unknown_mcp_choice_never_reaches_staging_and_host_digest_stays_canonical():
    refs = AssimilationHandles()
    owner = refs.issue({"object": "h_owner"})["object"]
    calls = []
    digest = "c" * 64

    def stage(value):
        calls.append(copy.deepcopy(value))
        return {
            "settled": True,
            "draft_digest": digest,
            "amendment": {"digest": digest, "replacements": []},
        }

    server = CodexSearchMcpServer(
        lambda _: None,
        references=refs,
        state_review_tools={"stage": stage, "amend": stage, "read": stage},
        state_review_schema={
            "type": "object",
            "properties": {"object": {"type": "string", "pattern": "^h_[a-zA-Z0-9_-]+$"}},
            "required": ["object"],
            "additionalProperties": False,
        },
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            tools = {t.name: t for t in (await sdk.list_tools()).tools}
            schema = tools["stage_state_changes"].input_schema
            assert "^R" in json.dumps(schema) and "^h_" not in json.dumps(schema)
            unknown = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": {"object": "R999"}})
            )
            assert unknown.structured_content["code"] == "unissued_reference"
            assert calls == []
            good = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": {"object": owner}})
            )
            receipt = good.structured_content
            assert receipt["draft_digest"].startswith("R")
            assert digest not in json.dumps(receipt)
            assert refs.decode(receipt)["draft_digest"] == digest
            assert calls == [{"object": "h_owner"}]

    with server:
        asyncio.run(exercise())


def test_actual_atomic_author_prompt_schema_tools_and_terminal_use_one_map():
    shared = SharedFixture()
    seen = []
    checkpoints = []

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        packet = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
            )[0]
        )
        evidence = packet["evidence"][0]["handle"]
        assert evidence.startswith("R")
        assert shared.turn.model_evidence_handles[0].token not in prompt

        async def author():
            async with client(command, environment) as sdk:
                good = {
                    "response": {
                        "kind": "finalize",
                        "objects": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    }
                }
                bad = copy.deepcopy(good)
                bad["response"]["objects"] = [{"object": "R999", "beliefs": [], "remove": []}]
                rejected = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": bad})
                )
                assert rejected.structured_content["code"] == "unissued_reference"
                assert seen == [] and checkpoints == []
                accepted = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": good})
                )
                assert accepted.structured_content["settled"]
                assert accepted.structured_content["draft_digest"].startswith("R")
                return {"result": {"done": True}}

        result = asyncio.run(author())
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    def validate(candidate):
        seen.append(candidate)
        return None

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    result = provider.propose_atomic_joint_batch(
        shared.turn,
        [],
        shared.search,
        lambda _: {"sources": []},
        lambda: shared.turn,
        validate_atomic_joint=validate,
        state_checkpoint=checkpoints.append,
    )
    assert result == seen[0]
    assert result["identity_batch"] is None
    assert len(checkpoints) == 1
    assert len(checkpoints[0]["feedback"]["draft_digest"]) == 64


def test_wrong_evidence_reference_corrects_before_any_canonical_rehearsal():
    request, compact = proposal()
    from fyralis.providers.native_joint_wire import expand

    candidate = expand(compact)
    valid = candidate["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"]
    invalid = copy.deepcopy(candidate)
    invalid["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [valid[0][:-1]]
    rehearsals = []
    session = StateReviewSession(
        lambda: request,
        validator=lambda payload, _: rehearsals.append(copy.deepcopy(payload)) or (),
    )
    rejected = session.stage(invalid)
    assert not rejected["settled"] and rehearsals == []
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})
    assert rejected["canonical_feedback"]["targets"] == [
        {"path": "/response/objects/0/beliefs/0", "kind": "state_belief"}
    ]
    accepted = session.amend(
        {
            "replacements": [
                {
                    "path": rejected["canonical_feedback"]["targets"][0]["path"],
                    "value": candidate["response"]["objects"][0]["beliefs"][0],
                }
            ]
        }
    )
    assert accepted["settled"] and rehearsals == [candidate]
    assert session.finalize({"result": {"done": True}}) == candidate
    with pytest.raises(ValueError, match="stale or unknown"):
        session.amend({"digest": "wrong-version", "replacements": []})


def test_dynamic_mcp_context_issues_choices_without_issuing_rejected_proposal_ids():
    refs = AssimilationHandles()
    owner = refs.issue({"object": "h_owner"})["object"]
    staged = []

    def stage(payload):
        staged.append(copy.deepcopy(payload))
        return {
            "settled": False,
            "repair_digest": "d" * 64,
            "available_objects": ["h_forged"],
            "canonical_feedback": {
                "context_delta": {"evidence": [{"handle": "h_discovered", "content": "Read me."}]}
            },
        }

    server = CodexSearchMcpServer(
        lambda _: None,
        references=refs,
        state_review_tools={"stage": stage, "amend": stage, "read": stage},
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            reply = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool("stage_state_changes", {"submission": {"object": owner}}),
                )
            ).structured_content
            source = reply["canonical_feedback"]["context_delta"]["evidence"][0]["handle"]
            assert source.startswith("R")
            assert refs.decode({"evidence": source}) == {"evidence": "h_discovered"}
            assert reply["repair_digest"].startswith("R")
            assert reply["available_objects"] == ["h_forged"]
            assert refs.display({"object": "h_forged"}) == {"object": "h_forged"}
            await assess_fixture_support(
                sdk,
                await sdk.call_tool("stage_state_changes", {"submission": {"evidence": source}}),
            )
            assert staged[-1] == {"evidence": "h_discovered"}

    with server:
        asyncio.run(exercise())


def test_native_inquiry_selection_resolves_catalog_choice_before_host_callback():
    refs = AssimilationHandles()
    choices = refs.issue({"investigation_id": "inv_current", "evidence": "h_source"})
    selected = []

    def select(query):
        selected.append(query)
        return {"activated_investigations": [{"handle": "ih_active"}]}

    server = CodexSearchMcpServer(lambda _: None, references=refs, lookup_investigations=select)

    async def exercise():
        async with sdk_client(server) as sdk:
            reply = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {
                        "select_investigation_id": choices["investigation_id"],
                        "evidence_handles": [choices["evidence"]],
                        "reason": "Advance this inquiry.",
                    }
                },
            )
            assert not reply.is_error
            activated = reply.structured_content["activated_investigations"][0]["handle"]
            assert activated.startswith("R")
            assert refs.decode({"investigation": activated}) == {"investigation": "ih_active"}

    with server:
        asyncio.run(exercise())
    assert selected == [
        {
            "select_investigation_id": "inv_current",
            "evidence_handles": ["h_source"],
            "reason": "Advance this inquiry.",
        }
    ]
