"""Batch delivery changes transport turns, not native read authority or work allowances."""

import asyncio
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager, closing
from unittest.mock import Mock, patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_goal_source_prerequisites import NativeSession, _case
from tests.providers.test_native_goal_hardening import VisibleView, saved_next
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.answer_basis import authored_answer
from tests.support.goal_context_pages import collect_context


@asynccontextmanager
async def sdk_for(server):
    async with (
        httpx2.AsyncClient(headers={"Authorization": "Bearer " + server.token}) as http,
        streamable_http_client(server.url, http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        yield sdk


def native(turn, **config):
    session = NativeSession(turn)
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex", **config))
    return session, provider._goal_reasoning_tools(session)


def without_continuation(page):
    return {key: value for key, value in page.items() if key != "continuation"}


def test_sdk_batch_four_matches_single_reads_and_long_source_keeps_exact_continuation():
    turn, _ = _case(long_source=True)
    single_session, single_tools = native(turn)
    batch_session, batch_tools = native(turn)

    async def drive():
        with (
            CodexSearchMcpServer(None, goal_reasoning_tools=single_tools) as singular,
            CodexSearchMcpServer(None, goal_reasoning_tools=batch_tools) as batched,
        ):
            async with sdk_for(singular) as one, sdk_for(batched) as many:
                prepared = (await many.call_tool("read_goal_reasoning", {})).structured_content
                await one.call_tool("read_goal_reasoning", {})
                handles = [card["handle"] for card in prepared["original_sources"]]
                assert len(handles) == 4
                expected = []
                for handle in handles:
                    expected.append(
                        (
                            await one.call_tool("read_goal_source", {"source": handle})
                        ).structured_content
                    )
                reply = await many.call_tool("read_goal_sources", {"sources": handles})
                assert not reply.is_error, reply
                pages = reply.structured_content["sources"]
                assert list(map(without_continuation, pages)) == list(
                    map(without_continuation, expected)
                )
                assert "context_update" not in reply.structured_content
                progress = (await many.call_tool("read_goal_reasoning", {})).structured_content
                single_progress = (
                    await one.call_tool("read_goal_reasoning", {})
                ).structured_content
                assert [without_continuation(card) for card in progress["original_sources"]] == [
                    without_continuation(card) for card in single_progress["original_sources"]
                ]
                long_page = next(page for page in pages if not page["complete"])
                short_page = next(page for page in pages if page["complete"])
                count = len(batch_session.authorized)
                foreign = await many.call_tool(
                    "read_goal_source",
                    {"source": short_page["handle"], "continuation": long_page["continuation"]},
                )
                assert foreign.is_error and len(batch_session.authorized) == count
                continuation = long_page["continuation"]
                tail = (
                    await many.call_tool(
                        "read_goal_source",
                        {"source": long_page["handle"], "continuation": continuation},
                    )
                ).structured_content
                retry = (
                    await many.call_tool(
                        "read_goal_source",
                        {"source": long_page["handle"], "continuation": continuation},
                    )
                ).structured_content
                assert tail == retry and tail["complete"]
                source = next(
                    item
                    for item in turn.context.visible_evidence
                    if item.handle.token == long_page["handle"]
                )
                assert long_page["content"] + tail["content"] == source.content
                assert not single_session.accepted and not batch_session.accepted

    asyncio.run(drive())


def test_mixed_denied_and_nonissued_members_do_not_leak_or_credit_then_corrected_batch_publishes():
    turn, output = _case()
    session, tools = native(turn)

    async def drive():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                await sdk.call_tool("read_goal_reasoning", {})
                session.revoked.add("e1")
                result = (
                    await sdk.call_tool(
                        "read_goal_sources",
                        {"sources": ["e_condition", "e1", "e_optional", "unissued-source"]},
                    )
                ).structured_content
                first, denied, third, unissued = result["sources"]
                assert first["handle"] == "e_condition" and first["complete"]
                assert third["handle"] == "e_optional" and third["complete"]
                for rejected in (denied, unissued):
                    assert rejected["status"] == "rejected" and rejected["reason"]
                    assert "content" not in rejected and not rejected.get("complete", False)
                assert "e1" not in session.authorized
                session.revoked.clear()
                current = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                assert not next(
                    card for card in current["original_sources"] if card["handle"] == "e1"
                )["complete"]
                corrected = (
                    await sdk.call_tool("read_goal_sources", {"sources": ["e1", "e_human"]})
                ).structured_content
                assert all(page["complete"] for page in corrected["sources"])
                accepted = (
                    await sdk.call_tool("submit_goal_reasoning", {"result": output})
                ).structured_content
                assert accepted == {"status": "completed"}
                assert len(session.accepted) == 1

    asyncio.run(drive())


def test_batch_members_charge_existing_tool_cap_and_overcapacity_has_no_callbacks():
    calls = []

    def batch(payload):
        calls.append(payload)
        return {
            "sources": [
                {"handle": source, "read_scope": "scope", "content": source, "next_offset": None}
                for source in payload["sources"]
            ]
        }

    async def drive():
        callbacks = {"read_goal_sources": batch}
        with CodexSearchMcpServer(
            None, goal_reasoning_tools=callbacks, tool_call_limit=4
        ) as server:
            async with sdk_for(server) as sdk:
                rejected = await sdk.call_tool("read_goal_sources", {"sources": ["x"] * 5})
                assert rejected.is_error and not calls
                accepted = await sdk.call_tool(
                    "read_goal_sources", {"sources": ["one", "two", "three", "four"]}
                )
                assert not accepted.is_error and len(calls) == 1
                denied = await sdk.call_tool("read_goal_sources", {"sources": ["five"]})
                assert denied.is_error and len(calls) == 1
        calls.clear()
        with CodexSearchMcpServer(
            None, goal_reasoning_tools=callbacks, tool_call_limit=3
        ) as server:
            async with sdk_for(server) as sdk:
                denied = await sdk.call_tool(
                    "read_goal_sources", {"sources": ["one", "two", "three", "four"]}
                )
                assert denied.is_error and not calls

    asyncio.run(drive())


def test_batch_tool_is_only_advertised_when_callback_exists():
    async def drive():
        for available in (False, True):
            callbacks = {"read_goal_source": lambda _: {"content": "original"}}
            if available:
                callbacks["read_goal_sources"] = lambda _: {"sources": []}
            with CodexSearchMcpServer(None, goal_reasoning_tools=callbacks) as server:
                async with sdk_for(server) as sdk:
                    schemas = {
                        tool.name: tool.input_schema for tool in (await sdk.list_tools()).tools
                    }
                    assert ("read_goal_sources" in schemas) == available
                    assert set(schemas["read_goal_source"]["properties"]) == {
                        "source",
                        "continuation",
                    }
                    if available:
                        sources = schemas["read_goal_sources"]["properties"]["sources"]
                        assert sources["minItems"] == 1 and sources["maxItems"] == 4

    asyncio.run(drive())


def test_failed_batch_delivery_does_not_credit_unemitted_pages():
    turn, _ = _case()
    session, tools = native(turn)
    tools["read_goal_reasoning"]({})
    session.turn.current_turn = lambda: turn.model_copy(update={"max_input_characters": 256})
    with pytest.raises(ValueError):
        tools["read_goal_sources"]({"sources": ["e1", "e_condition"]})
    session.turn.current_turn = lambda: turn
    restored = tools["read_goal_reasoning"]({"view": "restore"})
    assert all(
        not card["complete"] and card["read_through"] == 0 for card in restored["original_sources"]
    )
    corrected = tools["read_goal_sources"]({"sources": ["e1", "e_condition"]})
    assert all(page["complete"] for page in corrected["sources"])


def test_batch_size_accounts_for_escaped_pages_and_issued_continuations():
    turn, _ = _case(long_source=True)
    escaped = tuple(
        # This case measures ordinary-source batch pages. Retaining the human
        # signal would also inject its complete 60k report into the preparation
        # and exercise an unrelated indivisible context field before any batch.
        item.model_copy(update={"content": '\\"\n' * 20_000, "signal_type": None})
        for item in turn.context.visible_evidence
    )
    turn = turn.model_copy(
        update={"context": turn.context.model_copy(update={"visible_evidence": escaped})}
    )
    session, tools = native(turn)

    async def drive():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                prepared = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                prepared = await collect_context(sdk, prepared, VisibleView())
                handles = [card["handle"] for card in prepared["original_sources"]]
                complete = (
                    await sdk.call_tool("read_goal_sources", {"sources": handles})
                ).structured_content
                measured = len(json.dumps(complete, ensure_ascii=False))
                assert len(complete["sources"]) == 4
                assert all(
                    page["continuation"] and not page["complete"] for page in complete["sources"]
                )
                # A fresh identical boundary must not acknowledge source pages
                # whose actual wire choices make the aggregate one byte too large.
                _other, tight_tools = native(
                    turn.model_copy(update={"max_input_characters": measured - 1})
                )
                with CodexSearchMcpServer(None, goal_reasoning_tools=tight_tools) as tight:
                    async with sdk_for(tight) as smaller:
                        denied = await smaller.call_tool("read_goal_sources", {"sources": handles})
                        assert denied.is_error or denied.structured_content["status"] == "rejected"
                        restored = (
                            await smaller.call_tool("read_goal_reasoning", {})
                        ).structured_content
                        restored = await collect_context(
                            smaller, restored, VisibleView(), limit=measured - 1
                        )
                        assert all(
                            card["read_through"] == 0 for card in restored["original_sources"]
                        )
                        corrected = (
                            await smaller.call_tool("read_goal_sources", {"sources": handles[:2]})
                        ).structured_content
                        assert len(corrected["sources"]) == 2
                        assert all(page["content"] for page in corrected["sources"])
                assert not session.accepted

    asyncio.run(drive())


def test_multiple_advertised_leads_acquire_exactly_and_coalesce_one_context_update():
    """Scripted native executor port; actual SQL publication is the separate full-flow case."""
    turn, _ = _case()
    _, template, _ = saved_next()
    records = {item.handle.token: item for item in turn.context.visible_evidence}
    handles = tuple(item.handle for item in records.values())
    entry = (
        template.object_local_states[0]
        .entries[0]
        .model_copy(
            update={
                "statement": "Atlas certificate timing needs the listed original qualifications.",
                "supporting_evidence_handles": handles,
                "corroborating_evidence_handles": (),
            }
        )
    )
    state = template.object_local_states[0].model_copy(
        update={
            "object_handle": turn.context.resolved_objects[0].handle,
            "entries": (entry,),
        }
    )
    current = [
        turn.model_copy(
            update={
                "context": turn.context.model_copy(
                    update={"visible_evidence": (records["e_human"],)}
                ),
                "model_evidence_handles": (records["e_human"].handle,),
                "object_local_states": (state,),
                "question_state_entry_version_ids": (entry.entry_version_id,),
            }
        )
    ]
    session, tools = native(current[0])
    session.start = Mock()
    session.turn.current_turn = lambda: current[0]
    acquisitions = []

    def exact(query):
        assert len(query.questions) == 1
        source = query.questions[0].removeprefix("evidence:")
        assert source in records and source != "e_human"
        acquisitions.append(source)
        prior = current[0]
        current[0] = prior.model_copy(
            update={
                "context": prior.context.model_copy(
                    update={
                        "visible_evidence": (*prior.context.visible_evidence, records[source]),
                    }
                ),
                "model_evidence_handles": (*prior.model_evidence_handles, records[source].handle),
            }
        )

    session.turn.read_evidence = exact

    async def drive():
        with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
            async with sdk_for(server) as sdk:
                packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                lead = packet["context_delta"]["source_leads"]["replace"][0]
                loaded = {card["handle"] for card in packet["original_sources"]}
                selected = [
                    source for source in lead["original_references"] if source not in loaded
                ]
                assert len(selected) == 3
                starts = session.start.call_count
                result = (
                    await sdk.call_tool("read_goal_sources", {"sources": selected})
                ).structured_content
                assert acquisitions == selected
                assert session.start.call_count == starts + 1
                assert "context_update" in result
                assert len(result["sources"]) == 3
                assert all("context_update" not in page for page in result["sources"])
                assert [page["content"] for page in result["sources"]] == [
                    records[source].content for source in selected
                ]
                assert all(page["complete"] for page in result["sources"])
                assert len(json.dumps(result, ensure_ascii=False)) <= 100_000
                assert not session.accepted

    asyncio.run(drive())


def test_native_batch_reads_publish_gap_next_with_acl_recovery_and_cold_replay(
    maintained,
    tmp_path,
    record_property,
):
    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    extra = []
    for index in range(4):
        item = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="batch-source-native",
            item=str(index),
            content=f"Rook Atlas batch witness {index}: "
            "the certificate issuance date remains unconfirmed; no launch is recorded.",
        )
        bind_objects(app.objects, item, (owner,), reader)
        extra.append(item)
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "native-batched-originals")
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    observed = []

    async def actor(server):
        view = VisibleView()
        async with sdk_for(server) as sdk:
            packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            for stage in ("gap", "next"):
                packet = await collect_context(sdk, packet, view)
                view.merge(packet)
                packet = (
                    await sdk.call_tool(
                        "search_goal_reasoning",
                        {"questions": ["Rook Atlas batch witness certificate issuance date"]},
                    )
                ).structured_content
                packet = await collect_context(sdk, packet, view)
                view.merge(packet)
                handles = [card["handle"] for card in packet["original_sources"]]
                assert len(handles) >= 4
                read_work = (search.call_count, search_many.call_count)
                texts = {}
                for start in range(0, len(handles), 4):
                    part = handles[start : start + 4]
                    reply = (
                        await sdk.call_tool("read_goal_sources", {"sources": part})
                    ).structured_content
                    assert len(reply["sources"]) == len(part)
                    assert len(json.dumps(reply, ensure_ascii=False)) <= 100_000
                    for page in reply["sources"]:
                        assert page.get("status") != "rejected", page
                        text = page["content"]
                        while page["continuation"] is not None:
                            page = (
                                await sdk.call_tool(
                                    "read_goal_source",
                                    {
                                        "source": page["handle"],
                                        "continuation": page["continuation"],
                                    },
                                )
                            ).structured_content
                            text += page["content"]
                        texts[page["handle"]] = text
                assert (search.call_count, search_many.call_count) == read_work
                basis = next(
                    handle
                    for handle, text in texts.items()
                    if "certificate" in text and "unconfirmed" in text
                )
                call = {
                    "tool": "answer",
                    "segments": [
                        {
                            "text": texts[basis],
                            "factual": True,
                            "basis": [basis],
                        }
                    ],
                    "coverage_statement": (
                        "The dated original reports only; issuance and launch unknown."
                    ),
                }
                if stage == "gap":
                    call["goal_gap"] = {
                        "brief": {
                            "title": "Launch Atlas",
                            "position": (
                                "Certificate issuance timing and actual launch remain unknown."
                            ),
                            "basis_evidence": [basis],
                        },
                        "conditions": [
                            {
                                "label": "Certificate issuance",
                                "status": "unknown",
                                "summary": "Issuance timing remains unconfirmed.",
                                "basis_evidence": [basis],
                                "interventions": [],
                            }
                        ],
                        "supporting_inquiries": [],
                        "next_review_at": None,
                        "review_reason": None,
                        "review_basis_evidence": [],
                    }
                else:
                    call["goal_next"] = {
                        "status": "ready",
                        "recommendation": {
                            "type": "question",
                            "purpose": "factual",
                            "question": "When will the Atlas certificate be issued?",
                            "rationale": "Issuance timing remains unconfirmed.",
                            "materiality": (
                                "Certificate availability changes the launch commitment."
                            ),
                            "resolution_need": "A dated original issuer confirmation.",
                            "focus_objects": [next(iter(view.catalog["objects"]))],
                            "basis_evidence": [basis],
                            "reuse_investigation_id": None,
                            "novelty_reason": "No equivalent inquiry issued.",
                            "decision_request": None,
                        },
                    }
                packet = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {"result": authored_answer({"calls": [call]}, view.schema)},
                    )
                ).structured_content
                assert packet["status"] == ("pending" if stage == "gap" else "completed"), packet
                observed.append((stage, basis))

    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
        )
    ) as session:
        tools = provider._goal_reasoning_tools(session)
        search = Mock(wraps=app.object_states.search)
        search_many = Mock(wraps=app.object_states.search_many)
        with (
            patch.object(app.object_states, "search", search),
            patch.object(app.object_states, "search_many", search_many),
            CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server,
        ):
            asyncio.run(actor(server))
        assert session.completed
    assert [row[0] for row in observed] == ["gap", "next"]
    assert not model.requests
    assessed = app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id)
    assert assessed.status == "completed"
    with app.connect() as connection:
        (next_id,) = connection.execute(
            "SELECT run_id FROM semantic_runs.goal_next_runs WHERE status='completed'"
        ).fetchone()
        database = connection.info.dbname
    before = app.goal_next.read(reader, goal.goal_id, next_id)
    # An uncited input read in the batch remains part of the complete authority closure.
    uncited = next(
        item
        for item in extra
        if item.evidence_id
        not in {
            citation.evidence_id
            for segment in before.answer.segments
            for citation in segment.citations
        }
    )
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (reader.tenant_id, uncited.evidence_id),
        )
    from fyralis.answering import GoalNextDenied

    try:
        with pytest.raises(GoalNextDenied):
            app.goal_next.read(reader, goal.goal_id, next_id)
    finally:
        with app.connect() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (reader.tenant_id, uncited.evidence_id),
            )
    assert app.goal_next.read(reader, goal.goal_id, next_id) == before
    data = tmp_path / "batch-cold-input.json"
    data.write_text(
        json.dumps(
            {
                "database": database,
                "principal": reader.model_dump(mode="json"),
                "goal": goal.goal_id,
                "next": next_id,
                "answer": before.answer.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "batch-cold.py"
    script.write_text("""import json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis_evaluation.goals.gap_cases import gap_config
d=json.load(open(sys.argv[1]));calls=[]
class NoModel:
 def __getattr__(self,name):
  def forbidden(*a,**kw):calls.append(name);raise AssertionError('Provider forbidden')
  return forbidden
connect=lambda:psycopg.connect(dbname=d['database'],options='-c default_transaction_read_only=on')
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
 goal_gap_authorizer=lambda p,g:True,goal_graph_reader_authorizer=lambda p,g:True,
 goal_next_authorizer=lambda p,g:True,goal_gap_worker_authorizer=lambda p:True)
p=PrincipalContext.model_validate_json(json.dumps(d['principal']))
r=app.goal_next.read(p,d['goal'],d['next'])
assert r.status=='completed' and r.answer.model_dump(mode='json')==d['answer']
assert not calls
print(json.dumps({'exact_answer':True,'providers':0,'sql_read_only':True}))
""")
    completed = subprocess.run(
        [sys.executable, str(script), str(data)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    cold = json.loads(completed.stdout.splitlines()[-1])
    assert cold == {"exact_answer": True, "providers": 0, "sql_read_only": True}
    record_property("native_batch_cold_replay", json.dumps(cold))
