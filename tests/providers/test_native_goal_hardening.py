"""Model-visible native Question transitions; no inference or company transport."""

import asyncio
import copy
import json
import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import SemanticTurnRequest, requires_originals
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.answer_basis import authored_answer
from tests.support.goal_context_pages import respects_page_target
from tests.support.providers_learning_material import request_with_entries

FIXTURE = Path(__file__).parents[1] / "fixtures/native_goal/alpen-next-search-20261030.json"


def saved_next():
    raw = json.loads(FIXTURE.read_text())
    return raw, *(
        SemanticTurnRequest.model_validate_json(json.dumps(raw[name]))
        for name in ("before", "after")
    )


class VisibleView:
    """Client-side merge of only the issued native contract, independent of delivery caches."""

    def __init__(self):
        self.context = {}
        self.catalog = {}
        self.schema = None
        self.guidance = None

    def merge(self, response):
        for name, change in response.get("context_delta", {}).items():
            assert set(change) == {"replace"}, (name, change)
            if change["replace"] is None:
                self.context.pop(name, None)
            else:
                self.context[name] = copy.deepcopy(change["replace"])
        for name, change in response.get("record_catalog_delta", {}).items():
            rows = self.catalog.setdefault(name, {})
            for handle in change.get("remove", ()):
                rows.pop(handle, None)
            for row in change.get("upsert", ()):
                rows[row["handle"]] = copy.deepcopy(row)
        if "response_schema" in response:
            self.schema = copy.deepcopy(response["response_schema"])
        if "guidance" in response:
            self.guidance = response["guidance"]

    def snapshot(self):
        return self.context, self.catalog, self.schema, self.guidance


class TransitionPort:
    """Controlled boundary input; the SDK actor never reads this observer's turn."""

    def __init__(self, before, after=None):
        self.value = before
        self.after = after
        self.completed = False
        self.dispatched = False
        self.searches = []
        self.turn = SimpleNamespace(current_turn=lambda: self.value, execute_search=self.search)

    def start(self):
        pass

    def search(self, query):
        self.searches.append(query)
        assert self.after is not None
        self.value = self.after

    def authorize_original(self, item):
        return EvidenceId("saved:" + item.handle.token)


def merge_direct_pages(tools, first, view):
    pages = []
    packet = first
    while True:
        assert respects_page_target(packet, 100_000)
        if packet.get("context_page", {}).get("reset"):
            view.context.clear()
            view.catalog.clear()
            view.schema = view.guidance = None
        view.merge(packet)
        pages.append(packet)
        page = packet.get("context_page", {})
        if page.get("next_offset") is None:
            return pages
        packet = tools["read_goal_reasoning"](
            {
                "page_scope": page["scope"],
                "page_offset": page["next_offset"],
            }
        )


def test_actual_next_defaults_are_the_saved_non_product_producer():
    raw, before, after = saved_next()
    question = raw["question"]
    assert not question["config"].get("product_question", False)
    assert question["config"]["max_search_rounds"] == 1
    assert not requires_originals(question["question"])
    assert before.goal_next_context is not None and after.goal_next_context is not None
    assert not before.question_state_entry_version_ids
    assert not after.question_state_entry_version_ids
    assert sum(len(s.entries) for s in before.object_local_states) == 6
    assert sum(len(s.entries) for s in after.object_local_states) == 163
    assert len(after.object_local_states) == 29


def test_open_learning_search_depth_is_explicitly_scoped_in_the_shared_prompt():
    from fyralis.providers.learning_material import material_context

    learning = request_with_entries().model_copy(update={"search_round_limit": None})
    assert material_context(learning).remaining_search_rounds is None

    def inspect(prompt):
        assert re.search(r"Learning[^.!?]{0,80}null remaining_search_rounds", prompt)
        assert "Goal" in prompt

    _drive(
        lambda tools: None,
        Mock(),
        Mock(),
        inspect_prompt=inspect,
        goal_reasoning=SimpleNamespace(started=False, completed=False),
    )


def test_sdk_default_next_search_is_bounded_and_delta_view_matches_fresh_restore():
    from tests.support.goal_context_pages import collect_context

    _, before, after = saved_next()
    port = TransitionPort(before, after)
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    observed = []
    view = VisibleView()

    async def actor(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            tools = (await sdk.list_tools()).tools
            read = next(tool for tool in tools if tool.name == "read_goal_reasoning")
            properties = read.input_schema["properties"]
            assert properties["view"]["default"] == "changes"
            assert properties["view"]["enum"] == ["changes", "restore", "full"]
            assert "refresh" not in properties
            assert 'view="restore" only if earlier context/catalogs were lost' in read.description
            assert 'use view="full" only when a missing whole' in read.description
            invalid = await sdk.call_tool("read_goal_reasoning", {"view": "refresh"})
            assert invalid.is_error
            first = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert first["status"] == "pending"
            assert respects_page_target(first, 100_000)
            await collect_context(sdk, first, view)
            assert view.context["remaining_search_rounds"] == 1
            assert "search_memory" in view.context["allowed_tools"]
            observed.append(first)

            # This is an authored Question, not a server-private request or handle.
            searched = await sdk.call_tool(
                "search_goal_reasoning",
                {"questions": ["Which supported facts change the next useful commitment?"]},
            )
            assert not searched.is_error, searched
            packet = searched.structured_content
            assert packet["status"] == "pending", packet
            assert respects_page_target(packet, 100_000)
            await collect_context(sdk, packet, view)
            assert view.context["remaining_search_rounds"] == 0
            assert "search_memory" not in view.context["allowed_tools"]
            observed.append(packet)

            repeated = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert repeated["context_delta"] == {} and repeated["record_catalog_delta"] == {}
            assert "response_schema" not in repeated and "guidance" not in repeated
            explicit_changes = (
                await sdk.call_tool("read_goal_reasoning", {"view": "changes"})
            ).structured_content
            assert explicit_changes["context_delta"] == {}
            assert explicit_changes["record_catalog_delta"] == {}
            assert "response_schema" not in explicit_changes and "guidance" not in explicit_changes
            extra = (
                await sdk.call_tool("search_goal_reasoning", {"questions": ["Another search"]})
            ).structured_content
            assert extra["status"] == "rejected"
            assert "Search allowance exhausted" in extra["reason"]

            restored = (
                await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            ).structured_content
            assert respects_page_target(restored, 100_000)
            fresh_client = VisibleView()
            await collect_context(sdk, restored, fresh_client)
            assert fresh_client.snapshot() == view.snapshot()

    with CodexSearchMcpServer(
        None, goal_reasoning_tools=provider._goal_reasoning_tools(port)
    ) as server:
        asyncio.run(actor(server))

    # Independent observer: the peer has exactly one real Search transition.
    assert len(port.searches) == 1
    independent = VisibleView()
    independent_tools = provider._goal_reasoning_tools(TransitionPort(after))
    merge_direct_pages(independent_tools, independent_tools["read_goal_reasoning"]({}), independent)
    assert independent.snapshot() == view.snapshot()
    serialized = json.dumps(view.context, ensure_ascii=False)
    assert "goal_next_context" in view.context
    assert "gap_assessment_id" in serialized
    assert view.catalog["objects"] and view.catalog["evidence"]
    assert all(respects_page_target(p, 100_000) for p in observed)


def test_failed_local_packet_build_does_not_commit_context_catalog_or_schema():
    _, before, _ = saved_next()
    port = TransitionPort(before.model_copy(update={"max_input_characters": 128}))
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    tools = provider._goal_reasoning_tools(port)
    with pytest.raises(SemanticHostDefect, match=r"budget|fit|limit"):
        tools["read_goal_reasoning"]({})
    # Restoring the issued budget must restore the entire unsent view, not empty deltas.
    port.value = before
    delivered = tools["read_goal_reasoning"]({})
    assert delivered["status"] == "pending"
    assert delivered["context_delta"] and delivered["record_catalog_delta"]
    assert delivered["response_schema"] and delivered["guidance"]
    retry_view = VisibleView()
    retry_view.merge(delivered)
    fresh_view = VisibleView()
    fresh_view.merge(
        provider._goal_reasoning_tools(TransitionPort(before))["read_goal_reasoning"]({})
    )
    assert retry_view.snapshot() == fresh_view.snapshot()
    assert respects_page_target(delivered, 100_000)


@pytest.mark.parametrize("suffix", ["", " Verify the original sources."])
def test_native_next_whole_envelope_is_bounded_without_a_wording_switch(suffix):
    _, _, after = saved_next()
    question = after.context.trigger.question
    after = after.model_copy(
        update={
            "context": after.context.model_copy(
                update={
                    "trigger": after.context.trigger.model_copy(
                        update={"question": question + suffix}
                    )
                }
            )
        }
    )
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    tools = provider._goal_reasoning_tools(TransitionPort(after))
    packet = tools["read_goal_reasoning"]({})
    assert respects_page_target(packet, 100_000)
    assert packet["response_schema"] and packet["guidance"]
    visible = VisibleView()
    pages = merge_direct_pages(tools, packet, visible)
    assert any(p.get("initial_originals_to_check_before_answer") for p in pages)
    assert any(p.get("original_sources") for p in pages)
    assert visible.context["remaining_search_rounds"] == 0
    assert visible.context["goal_next_context"]["gap_assessment_id"] == (
        after.goal_next_context.gap_assessment_id
    )
    assert visible.context.get("source_leads") or visible.context.get("object_local_states")


@pytest.mark.parametrize("next_delivery_failure", [False, True])
def test_blackbox_goal_correction_publishes_gap_next_and_cold_replays(
    maintained,
    tmp_path,
    record_property,
    next_delivery_failure,
    page_limit=None,
    known_reference_reads=False,
):
    """The actor sees only SDK data; the observer independently checks durable publication."""
    from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps

    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    person = register_object(
        app.objects, reader.tenant_id, "Maya Chen", "native-actor-maya", kind=ObjectKind.PERSON
    )
    role = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="native-actor-role",
        item="1",
        content="For Rook, Maya Chen is the Atlas certificate coordinator and described "
        "the issuer confirmation route. Current delivery timing remains unknown.",
    )
    cost = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="native-actor-cost",
        item="1",
        content="Rook reports the Atlas back-test cost was 275 MB per evaluation.",
    )
    bind_objects(app.objects, role, (owner, person), reader)
    bind_objects(app.objects, cost, (owner,), reader)
    if known_reference_reads:
        for index in range(5):
            extra = commit_evidence(
                app.evidence,
                reader.tenant_id,
                source="native-known-reference",
                item=str(index),
                content=(
                    f"{owner.canonical_name} Atlas certificate readiness, "
                    "coordinator and back-test cost supporting "
                    f"note {index}: this note establishes no additional completion."
                ),
            )
            bind_objects(app.objects, extra, (owner,), reader)
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "blackbox-native-hardening")
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    actor_trace = []
    reference_trace = []
    page_observations = []

    async def collect(sdk, packet, view):
        from tests.support.goal_context_pages import collect_context

        return await collect_context(
            sdk,
            packet,
            view,
            limit=page_limit or 100_000,
            observed=page_observations,
        )

    async def actor(server):
        view = VisibleView()
        known_originals = {}
        async with (
            httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            for stage in ("gap", "next"):
                packet = await collect(sdk, packet, view)
                assert packet["status"] == "pending", packet
                view.merge(packet)
                assert bool(view.context.get("goal_next_context")) == (stage == "next")
                assert "search_memory" in view.context["allowed_tools"]
                # Both initial Gap and the real submit -> Next transition deliver
                # their schema once. Status/time reads do not replay either phase.
                assert packet["response_schema"]
                for arguments in ({}, {"view": "changes"}):
                    repeated = (
                        await sdk.call_tool("read_goal_reasoning", arguments)
                    ).structured_content
                    assert repeated["context_delta"] == {}
                    assert repeated["record_catalog_delta"] == {}
                    assert "response_schema" not in repeated and "guidance" not in repeated
                packet = (
                    await sdk.call_tool(
                        "search_goal_reasoning",
                        {
                            "questions": [
                                "Atlas certificate readiness, coordinator and back-test cost?"
                            ]
                        },
                    )
                ).structured_content
                packet = await collect(sdk, packet, view)
                assert packet["status"] == "pending", packet
                assert respects_page_target(packet, 100_000)
                view.merge(packet)
                assert view.context["remaining_search_rounds"] == 0
                assert "search_memory" not in view.context["allowed_tools"]
                if known_reference_reads:
                    # Actual canonical executor, exhausted discovery, five journaled reads:
                    # reference receipt ordinal is not the exploratory Search allowance.
                    references = list(
                        dict.fromkeys(
                            [
                                *(
                                    ref
                                    for lead in view.context.get("source_leads", ())
                                    for ref in lead["original_references"]
                                ),
                                *(card["handle"] for card in packet["original_sources"]),
                            ]
                        )
                    )[:5]
                    assert len(references) == 5
                    state_search = Mock(wraps=app.object_states.search)
                    state_search_many = Mock(wraps=app.object_states.search_many)
                    with (
                        patch.object(app.object_states, "search", state_search),
                        patch.object(app.object_states, "search_many", state_search_many),
                    ):
                        for reference in references:
                            acquired = await sdk.call_tool(
                                "search_goal_reasoning",
                                {
                                    "questions": ["evidence:" + reference],
                                },
                            )
                            assert not acquired.is_error, acquired
                            packet = await collect(sdk, acquired.structured_content, view)
                            assert view.context["remaining_search_rounds"] == 0
                            assert "search_memory" not in view.context["allowed_tools"]
                    state_search.assert_not_called()  # Exact reads do not rediscover State.
                    state_search_many.assert_not_called()
                    exhausted = await sdk.call_tool(
                        "search_goal_reasoning",
                        {
                            "questions": ["Find another previously unknown Atlas readiness update"],
                        },
                    )
                    assert (
                        exhausted.is_error
                        or exhausted.structured_content.get("status") == "rejected"
                    )
                    reference_trace.append({"stage": stage, "known_reads": references})
                for old, current in packet.get("evidence_reference_aliases", {}).items():
                    if old in known_originals:
                        known_originals[current] = known_originals[old]
                sources = {}
                for issued in packet["original_sources"]:
                    continuation = issued["continuation"]
                    text = known_originals.get(issued["handle"], "")
                    # Reuse delivered immutable text under the host's fresh binding.
                    while continuation is not None:
                        page = (
                            await sdk.call_tool(
                                "read_goal_source",
                                {
                                    "source": issued["handle"],
                                    "continuation": continuation,
                                },
                            )
                        ).structured_content
                        assert page.get("status") != "rejected", page
                        text += page["content"]
                        continuation = page["continuation"]
                    sources[issued["handle"]] = text
                    known_originals[issued["handle"]] = text
                after_reads = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                assert after_reads["context_delta"] == {}
                assert after_reads["record_catalog_delta"] == {}
                assert "response_schema" not in after_reads and "guidance" not in after_reads
                assert all(card["complete"] for card in after_reads["original_sources"])
                retained = copy.deepcopy(view.snapshot())
                # Erase the receiver's structured view; the explicit restore must
                # reconstruct it even though the host remembers prior delivery.
                view = VisibleView()
                restored = (
                    await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
                ).structured_content
                restored = await collect(sdk, restored, view)
                view.merge(restored)
                assert "full current snapshot" in restored["instruction"]
                assert restored["original_sources"] == after_reads["original_sources"]
                assert view.snapshot() == retained
                basis = next(
                    h
                    for h, text in sources.items()
                    if "cobalt export certificate" in text and "has not been issued" in text
                )
                role_basis = next(
                    h for h, text in sources.items() if "certificate coordinator" in text
                )
                cost_basis = next(h for h, text in sources.items() if "275 MB" in text)
                focus = next(iter(view.catalog["objects"]))
                call = {
                    "tool": "answer",
                    "segments": [
                        {
                            "text": "Software tests and Legal approval are complete. The cobalt "
                            "export certificate remains unissued, its delivery date is unknown, "
                            "and no actual Atlas launch is recorded. The reported back-test cost "
                            "was 275 MB per evaluation.",
                            "factual": True,
                            "citation_handles": [basis, cost_basis],
                            "state_entry_version_ids": [],
                        }
                    ],
                    "coverage_statement": "The supplied readiness review only; current "
                    "certificate timing and actual launch remain unconfirmed.",
                }
                if stage == "gap":
                    # The source and Person come only from the issued public data. This
                    # grounded reason is intentionally not duplicated in the prose above.
                    maya = next(
                        p["handle"]
                        for p in view.context["eligible_intervention_people"]
                        if p["name"] == "Maya Chen"
                    )
                    call["goal_gap"] = {
                        "brief": {
                            "title": "Launch Atlas",
                            "position": "Tests and Legal "
                            "approval are complete; the certificate is unissued and timing "
                            "remains unknown.",
                            "basis_evidence": [basis],
                        },
                        "conditions": [
                            {
                                "label": "Certificate issuance",
                                "status": "unknown",
                                "summary": "The required certificate has not been issued; "
                                "its delivery date is unknown.",
                                "basis_evidence": [basis],
                                "interventions": [
                                    {
                                        "person": maya,
                                        "kind": "confirm",
                                        "reason": sources[role_basis],
                                        "action": "Confirm current issuer timing and handoff.",
                                        "intended_effect": ("Clarify the next launch commitment."),
                                        "priority": "uncertain",
                                        "priority_reason": (
                                            "No confirmed delivery date is supplied."
                                        ),
                                        "basis_evidence": [role_basis],
                                    }
                                ],
                            }
                        ],
                        "supporting_inquiries": [],
                        "next_review_at": None,
                        "review_reason": None,
                        "review_basis_evidence": [],
                    }
                    mistaken = copy.deepcopy(call)
                    mistaken["segments"][0]["citation_handles"] = ["unissued-source"]
                    denied = (
                        await sdk.call_tool(
                            "submit_goal_reasoning",
                            {"result": authored_answer({"calls": [mistaken]}, view.schema)},
                        )
                    ).structured_content
                    denied = await collect(sdk, denied, view)
                    assert denied["status"] == "rejected", denied
                    assert denied["reference_issue"]["kind"] == "Evidence"
                    assert "basis" in denied["reference_issue"]["field"]
                    unchanged = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                    assert unchanged["context_delta"] == {}
                    assert unchanged["record_catalog_delta"] == {}
                    assert "response_schema" not in unchanged and "guidance" not in unchanged
                    actor_trace.append((stage, "corrected-issued-reference"))
                else:
                    call["goal_next"] = {
                        "status": "ready",
                        "recommendation": {
                            "type": "question",
                            "purpose": "factual",
                            "question": "When will the certificate be issued?",
                            "rationale": "Issuance changes the next launch commitment.",
                            "materiality": "The certificate is a recorded launch prerequisite.",
                            "resolution_need": "An original issuer confirmation of timing.",
                            "focus_objects": [focus],
                            "basis_evidence": [basis],
                            "reuse_investigation_id": None,
                            "novelty_reason": "No equivalent inquiry was supplied.",
                            "decision_request": None,
                        },
                    }
                packet = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {"result": authored_answer({"calls": [call]}, view.schema)},
                    )
                ).structured_content
                assert packet["status"] != "rejected", packet.get("reason", packet)
                actor_trace.append((stage, packet["status"]))
            assert packet["status"] == "completed", packet

    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
        )
    ) as native:
        if page_limit is None:
            tools = provider._goal_reasoning_tools(native)
        else:

            class BoundedDelivery:
                # Stricter synthetic delivery limit; native canonical budgets stay exact.
                def __getattr__(self, name):
                    return getattr(native, name)

                @property
                def dispatched(self):
                    return native.dispatched

                @dispatched.setter
                def dispatched(self, value):
                    native.dispatched = value

                @property
                def turn(self):
                    actual = native.turn
                    return (
                        None
                        if actual is None
                        else SimpleNamespace(
                            current_turn=lambda: actual.current_turn().model_copy(
                                update={"max_input_characters": page_limit}
                            ),
                            execute_search=actual.execute_search,
                            read_evidence=actual.read_evidence,
                        )
                    )

            tools = provider._goal_reasoning_tools(BoundedDelivery())
        original_search = tools["search_goal_reasoning"]
        search_count = 0

        def observed_search(payload):
            nonlocal search_count
            search_count += 1
            response = original_search(payload)
            if next_delivery_failure and search_count == 2:
                # Observer-only fault after the real Next Search; the actor receives
                # no private state or alternate usable packet on this failed delivery.
                raise SemanticHostDefect("Controlled Next packet delivery failure")
            return response

        tools["search_goal_reasoning"] = observed_search
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            if next_delivery_failure:
                with pytest.raises(BaseExceptionGroup):
                    asyncio.run(actor(server))
                with pytest.raises(SemanticHostDefect, match="Controlled Next") as failure:
                    server.raise_if_host_defect()
                native.fail(failure.value)
            else:
                asyncio.run(actor(server))
        if next_delivery_failure:
            assert not native.completed
        else:
            assert native.completed
            assert native.result[0]["gap"]["status"] == "completed"
            assert native.result[0]["next"]["status"] == "completed"
    expected_trace = [("gap", "corrected-issued-reference"), ("gap", "pending")]
    if not next_delivery_failure:
        expected_trace.append(("next", "completed"))
    assert actor_trace == expected_trace
    if known_reference_reads:
        assert len(reference_trace) == 2
    assert model.requests == []  # No actor bypass or hidden inference fallback.
    assert app.goal_gaps.get(reader, goal.goal_id).goal == goal
    assessed = app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id)
    assert assessed.status == "completed" and assessed.assessment_id
    stored = app.goal_gaps._store.get_assessment(reader, assessed.assessment_id).released.answer
    frozen_gap = app.goal_gaps._store.get_refresh(reader, queued.refresh_id).frozen_request
    assert frozen_gap.question_request.config.prompt_version.endswith(":goal-gap-v14")
    assert "275 MB per evaluation" in stored.segments[0].text
    assert role.evidence_id not in {c.evidence_id for c in stored.segments[0].citations}
    assert cost.evidence_id in {c.evidence_id for c in stored.segments[0].citations}
    assert any(
        segment.text == role.candidate.content
        and {c.evidence_id for c in segment.citations} == {role.evidence_id}
        for segment in stored.segments
    )
    with app.connect() as connection:
        database = connection.info.dbname
        row = connection.execute(
            "SELECT run_id,status,released FROM semantic_runs.goal_next_runs"
        ).fetchone()
    assert row is not None
    next_id, status, released = row
    assert status == ("failed" if next_delivery_failure else "completed")
    assert (released is None) == next_delivery_failure
    instructions = tmp_path / "cold-input.json"
    instructions.write_text(
        json.dumps(
            {
                "database": database,
                "principal": reader.model_dump(mode="json"),
                "goal_id": goal.goal_id,
                "refresh_id": queued.refresh_id,
                "next_id": next_id,
                "next_delivery_failure": next_delivery_failure,
                "gap_assessment_id": assessed.assessment_id,
                "gap_answer": stored.model_dump(mode="json"),
            }
        )
    )
    cold_script = tmp_path / "cold-replay.py"
    cold_script.write_text("""import json,sys
import psycopg
from fyralis.app import compose_runtime
from fyralis.app.goal_reasoning import GoalReasoningSession,goal_update_steps
from fyralis.foundation import PrincipalContext
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
from fyralis_evaluation.goals.gap_cases import gap_config
data=json.load(open(sys.argv[1]))
connect=lambda:psycopg.connect(dbname=data['database'],cursor_factory=ReplayCursor)
class NoModel:
    def __getattr__(self,name):
        def forbidden(*a,**kw):raise AssertionError('No cold provider: '+name)
        return forbidden
before=fingerprints(connect)
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
    goal_gap_authorizer=lambda p,g:True,goal_graph_reader_authorizer=lambda p,g:True,
    goal_next_authorizer=lambda p,g:True,goal_gap_worker_authorizer=lambda p:True)
reader=PrincipalContext.model_validate_json(json.dumps(data['principal']))
if data['next_delivery_failure']:
    assert app.goal_gaps.run_refresh(reader,data['refresh_id']).status=='completed'
    assert app.goal_next.read(reader,data['goal_id'],data['next_id']).status=='failed'
else:
    session=GoalReasoningSession(app.answering,app.semantic_loop,
        goal_update_steps(app.goal_gaps,app.goal_next,reader,(data['refresh_id'],)))
    assert session.completed and session.turn is None
    session.close()
    assert app.goal_next.read(reader,data['goal_id'],data['next_id']).status=='completed'
saved_gap=app.goal_gaps._store.get_assessment(reader,data['gap_assessment_id'])
assert saved_gap.released.answer.model_dump(mode='json')==data['gap_answer']
assert fingerprints(connect)==before
assert SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
""")
    completed = subprocess.run(
        [sys.executable, str(cold_script), str(instructions)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    cold = json.loads(completed.stdout.splitlines()[-1])
    assert cold["passed"] and cold["providers"] == 0 and cold["unchanged_scopes"] >= 140
    assert cold["sql"].get("write_attempts", 0) == 0
    record_property("blackbox_cold_replay", json.dumps(cold))
    if page_limit is not None or known_reference_reads:
        return {
            "page_count": sum("context_page" in p for p in page_observations),
            "max_page_size": max(len(json.dumps(p, ensure_ascii=False)) for p in page_observations),
            "pages_respect_target": all(
                respects_page_target(p, page_limit or 100_000) for p in page_observations
            ),
            "cold": cold,
            "trace": actor_trace,
            "reference_trace": reference_trace,
        }
