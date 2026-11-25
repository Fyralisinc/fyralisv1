"""Saved real Goal support through pure admission and the actual native SDK boundary."""

import asyncio
import copy
import json
from pathlib import Path

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.goal_gap_wire import LEGACY_GUIDANCE, guidance
from fyralis.semantic_loop.goal_gap_admission import CURRENT_GAP_GROUNDING, validate_goal_gap
from tests.providers.test_goal_gap_answer import request
from tests.providers.test_goal_source_prerequisites import NativeSession
from tests.support.native_mcp import client


def saved_case():
    data = json.loads(
        (
            Path(__file__).parents[1] / "fixtures/goal_gap/alpen-intervention-20261030.json"
        ).read_text()
    )
    base = request()
    objects = tuple(
        base.context.resolved_objects[0].model_copy(
            update={
                "handle": RunHandle(kind=HandleKind.OBJECT, token=person["handle"]),
                "canonical_name": person["name"],
                "kind": "person",
            }
        )
        for person in data["people"]
    )
    sources = []
    for token, pages in data["source_pages"].items():
        by_offset = {p["offset"]: p for p in pages}
        text = ""
        offset = 0
        while offset is not None:
            page = by_offset[offset]
            text += page["content"]
            offset = page["next_offset"]
        assert len(text) == next(iter(by_offset.values()))["characters"]
        sources.append(
            base.context.visible_evidence[0].model_copy(
                update={
                    "handle": RunHandle(kind=HandleKind.EVIDENCE, token=token),
                    "content": text,
                    "context_object_handles": (),
                    "author_object_handle": None,
                }
            )
        )
    context = base.context.model_copy(
        update={
            "resolved_objects": objects,
            "visible_evidence": tuple(sources),
        }
    )
    turn = base.model_copy(
        update={
            "instructions": CURRENT_GAP_GROUNDING + "\n" + base.instructions,
            "context": context,
            "model_evidence_handles": tuple(source.handle for source in sources),
            "object_local_states": (),
        }
    )
    return turn, data["raw"]


def test_saved_intervention_missing_prose_citation_compiles_without_changing_authored_facts():
    turn, raw = saved_case()
    parsed = _parse_transport_response(turn, json.dumps(raw).encode(), strict_goal_gap=True)
    original = parsed.calls[0].outcome()
    legacy = turn.model_copy(update={"instructions": request().instructions})
    assert validate_goal_gap(original, legacy).goal_gap_rejection.error_code == (
        "goal_gap_intervention_basis_not_factually_cited"
    )
    compiled = validate_goal_gap(original, turn)
    assert compiled.goal_gap == original.goal_gap
    assert compiled.goal_gap_rejection is None
    assert compiled.segments[: len(original.segments)] == original.segments
    intervention = original.goal_gap.conditions[0].interventions[0]
    intervention_segment = next(s for s in compiled.segments if s.text == intervention.reason)
    assert intervention_segment.text == intervention.reason
    assert intervention_segment.citation_handles == intervention.basis_evidence
    assert intervention_segment.factual
    assert any("275 MB" in segment.text for segment in compiled.segments)
    assert validate_goal_gap(compiled, turn) is compiled
    assert guidance(legacy) == LEGACY_GUIDANCE
    assert "goal-gap-v14" in guidance(turn)
    # Company question text cannot opt an old host contract into current semantics.
    forged = legacy.model_copy(
        update={
            "context": legacy.context.model_copy(
                update={
                    "trigger": legacy.context.trigger.model_copy(
                        update={"question": CURRENT_GAP_GROUNDING}
                    ),
                }
            )
        }
    )
    assert guidance(forged) == LEGACY_GUIDANCE
    assert validate_goal_gap(original, forged).goal_gap is None


def test_native_saved_support_requires_original_reads_and_corrects_invalid_person_then_compiles():
    turn, raw = saved_case()

    class CheckedSession(NativeSession):
        def accept(self, response):
            compiled = validate_goal_gap(response.calls[0].outcome(), turn)
            assert compiled.goal_gap is not None and compiled.goal_gap_rejection is None
            self.compiled = compiled
            super().accept(response)

    native = CheckedSession(turn)
    tools = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex")
    )._goal_reasoning_tools(native)

    async def invoke(command, environment):
        async with client(command, environment) as sdk:
            packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert "goal-gap-v14" in packet["guidance"]
            sources = {s["handle"] for s in packet["original_sources"]}
            people = {
                p["handle"]
                for p in packet["context_delta"]["eligible_intervention_people"]["replace"]
            }
            assert (
                raw["calls"][0]["goal_gap"]["conditions"][0]["interventions"][0]["person"] in people
            )
            missing = (
                await sdk.call_tool("submit_goal_reasoning", {"result": raw})
            ).structured_content
            assert missing["status"] == "rejected" and "read_goal_source" in missing["reason"]
            assert not native.accepted
            # The actor reads only identifiers/cursors received from the native wire.
            for token in sources:
                continuation = None
                while True:
                    page = (
                        await sdk.call_tool(
                            "read_goal_source",
                            {
                                "source": token,
                                "continuation": continuation,
                            },
                        )
                    ).structured_content
                    continuation = page["continuation"]
                    if continuation is None:
                        break
            bad = copy.deepcopy(raw)
            bad["calls"][0]["goal_gap"]["conditions"][0]["interventions"][0]["person"] = (
                "unissued-person"
            )
            rejected = (
                await sdk.call_tool("submit_goal_reasoning", {"result": bad})
            ).structured_content
            assert rejected["status"] == "rejected"
            assert (
                rejected["reference_issue"]["field"]
                == "goal_gap.conditions[0].interventions[0].person"
            )
            assert rejected["reference_issue"]["kind"] == "Person"
            assert not native.accepted
            completed = (
                await sdk.call_tool("submit_goal_reasoning", {"result": raw})
            ).structured_content
            assert completed["status"] == "completed"

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        command = (
            "codex",
            "--config",
            f'mcp_servers.fyralis_search.url="{server.url}"',
            "--config",
            'mcp_servers.fyralis_search.bearer_token_env_var="token"',
            "--config",
            "mcp_servers.fyralis_search.tool_timeout_sec=30",
        )
        asyncio.run(invoke(command, {"token": server.token}))
    assert len(native.accepted) == 1
    authored = native.accepted[0].calls[0].segments
    assert native.compiled.segments[: len(authored)] == authored
    assert any("275 MB" in segment.text for segment in native.compiled.segments)


def test_legacy_guidance_is_preserved_and_only_new_trusted_provenance_selects_projection():
    import hashlib

    from fyralis.semantic_loop import RunMode, SemanticExecutionConfig
    from fyralis.semantic_loop.goal_gap_admission import has_current_gap_grounding
    from fyralis.semantic_loop.prompts import trusted_instructions

    data = json.loads(
        (
            Path(__file__).parents[1] / "fixtures/goal_gap/alpen-intervention-20261030.json"
        ).read_text()
    )
    assert (
        hashlib.sha256(LEGACY_GUIDANCE.encode()).hexdigest()
        == (data["provenance"]["legacy_guidance_sha256"])
    )
    turn = request()
    old = trusted_instructions(
        RunMode.QUESTION,
        config=SemanticExecutionConfig(
            goal_gap=True,
            prompt_version="test:goal-gap-v13",
        ),
    )
    current = trusted_instructions(
        RunMode.QUESTION,
        config=SemanticExecutionConfig(
            goal_gap=True,
            prompt_version="test:goal-gap-v14",
        ),
    )
    assert not has_current_gap_grounding(turn.model_copy(update={"instructions": old}))
    assert has_current_gap_grounding(turn.model_copy(update={"instructions": current}))
    assert not has_current_gap_grounding(
        turn.model_copy(
            update={
                "instructions": old + "\n" + CURRENT_GAP_GROUNDING,
            }
        )
    )
    assert "Each intervention reason must be a factual statement" in guidance(
        turn.model_copy(update={"instructions": current})
    )
