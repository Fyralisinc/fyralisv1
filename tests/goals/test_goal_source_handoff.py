"""Real Session/SDK/journal/publication over broad inherited input and a missing old source."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from contextlib import closing
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import InvestigationOpenEffect, normalize_investigation_question
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.answer_basis import authored_answer
from tests.support.goal_context_pages import collect_context
from tests.support.semantic_loop_object_states import _start_run


def test_internal_original_reissue_preserves_cutoff_and_does_not_issue_wire_guesses(maintained):
    app, model, reader, goal = maintained
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "cutoff-handoff")
    with closing(
        GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,)),
        )
    ) as session:
        tools = CodexCliProvider(CodexCliConfig())._goal_reasoning_tools(session)
        with app.database_scope.publication():
            future = commit_evidence(
                app.evidence,
                reader.tenant_id,
                source="future-qualification",
                item="1",
                content="FUTUREQ932 must not cross the frozen cutoff.",
            )
        handle = session.acquire_original(future.evidence_id)
        turn = session.turn.current_turn()
        assert all(
            e.handle != handle
            for result in turn.search_results
            for e in result.results.visible_evidence
        )
        # The trusted internal spelling was never advertised as a readable original.
        with pytest.raises(ValueError, match="issued original"):
            tools["read_goal_source"]({"source": handle.token})
        assert not model.requests


def test_native_old_source_reacquires_without_discovery_and_preserves_authority_and_replay(
    maintained,
    tmp_path,
    record_property,
):
    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    # Actually inherited authority, not a fake current_turn with an inexpensive getter.
    with app.database_scope.publication():
        people = tuple(
            register_object(
                app.objects,
                reader.tenant_id,
                f"Qualification Person {i:03}",
                f"person:{i}",
                kind=ObjectKind.PERSON,
            )
            for i in range(32)
        )
        archive = commit_evidence(
            app.evidence,
            reader.tenant_id,
            source="original-archive",
            item="1",
            content="ORIGINALQ731 archive observation; no delivery is promised. "
            + "; ".join(p.canonical_name for p in people),
        )
        bind_objects(app.objects, archive, people, reader)
        dependencies = [archive.evidence_id]
        for index in range(1000):
            dependencies.append(
                commit_evidence(
                    app.evidence,
                    reader.tenant_id,
                    source="qualification-dependencies",
                    item=str(index),
                    content=f"Synthetic historical support {index}; no completion.",
                ).evidence_id
            )
    run = RunId("qualification-inherited-inquiry")
    context = _start_run(
        app.retrieval, app.semantic_loop._journal, reader.tenant_id, reader, archive, str(run)
    )
    question = "When will Atlas receive its cobalt export certificate?"
    store = app.semantic_loop._investigation_store
    receipt = store.apply_effects(
        reader.tenant_id,
        run,
        (
            InvestigationOpenEffect(
                effect_ordinal=1,
                question=question,
                normalized_question=normalize_investigation_question(question),
                materiality="The certificate changes launch readiness.",
                resolution_need="Dated issuer confirmation.",
                focus_object_ids=(owner.object_id,),
                seed_evidence_ids=(archive.evidence_id,),
                input_evidence_ids=tuple(sorted(dependencies)),
                input_object_ids=tuple(sorted({owner.object_id, *(p.object_id for p in people)})),
                novelty_reason="No issuer inquiry is present.",
            ),
        ),
        (),
        max_open=1000,
        inactivity_window=5000,
        principal=reader,
        snapshot=context.snapshot,
    )
    assert receipt.opened_investigation_ids
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "source-handoff")
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    trace = []

    def program():
        return goal_update_steps(app.goal_gaps, app.goal_next, reader, (queued.refresh_id,))

    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as session:
        tools = provider._goal_reasoning_tools(session)

        async def actor(server):
            view = VisibleView()
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + server.token},
                    timeout=httpx2.Timeout(5, read=30),
                ) as http,
                streamable_http_client(server.url, http_client=http) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()

                async def call(name, arguments):
                    result = await sdk.call_tool(name, arguments)
                    assert not result.is_error, result
                    return result.structured_content

                async def merge(packet):
                    return await collect_context(sdk, packet, view)

                await merge(await call("read_goal_reasoning", {}))
                packet = await merge(
                    await call(
                        "search_goal_reasoning",
                        {
                            "questions": [
                                "ORIGINALQ731 archive observation and Atlas "
                                "cobalt export certificate readiness",
                            ]
                        },
                    )
                )
                text = {}
                for card in packet["original_sources"]:
                    content = ""
                    continuation = card["continuation"]
                    while continuation is not None:
                        page = await call(
                            "read_goal_source",
                            {
                                "source": card["handle"],
                                "continuation": continuation,
                            },
                        )
                        content += page["content"]
                        continuation = page["continuation"]
                    text[card["handle"]] = content
                old = next(h for h, body in text.items() if "ORIGINALQ731" in body)
                primary = next(h for h, body in text.items() if "cobalt export certificate" in body)
                archive_text = text[old]
                focus = next(
                    o["handle"]
                    for o in view.catalog["objects"].values()
                    if o["canonical_name"] == owner.canonical_name
                )
                old_issued_objects = len(view.catalog["objects"])
                assert old_issued_objects >= 16
                gap = {
                    "brief": {
                        "title": "Launch Atlas",
                        "position": "Certificate is unissued.",
                        "basis_evidence": [primary],
                    },
                    "conditions": [
                        {
                            "label": "Certificate issued",
                            "status": "unsatisfied",
                            "summary": "Delivery date is unknown.",
                            "interventions": [],
                            "basis_evidence": [primary],
                        }
                    ],
                    "supporting_inquiries": [],
                    "next_review_at": None,
                    "review_reason": None,
                    "review_basis_evidence": [],
                }
                answer = {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "The certificate is unissued; "
                                    "its delivery date remains unknown.",
                                    "factual": True,
                                    "citation_handles": [primary],
                                    "state_entry_version_ids": [],
                                }
                            ],
                            "coverage_statement": "Visible sources only.",
                            "goal_gap": gap,
                        }
                    ]
                }
                packet = await merge(
                    await call(
                        "submit_goal_reasoning", {"result": authored_answer(answer, view.schema)}
                    )
                )
                assert packet["status"] == "pending" and view.context["goal_next_context"], packet
                assert old not in {c["handle"] for c in packet["original_sources"]}
                assert all(
                    "ORIGINALQ731" not in e.get("content", "")
                    for e in view.catalog.get("evidence", {}).values()
                )
                # The real runtime guard beneath the port must execute once, regardless
                # of how many Object/Person references are retained from the first phase.
                guard = app.semantic_loop._reauthorize_investigation_context
                with patch.object(
                    app.semantic_loop, "_reauthorize_investigation_context", wraps=guard
                ) as checks:
                    await merge(await call("read_goal_reasoning", {"view": "restore"}))
                    assert checks.call_count == 1
                before = view.context["remaining_search_rounds"]
                with app.connect() as c:
                    c.execute(
                        "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                        "WHERE evidence_id=%s",
                        (archive.evidence_id,),
                    )
                denied = await call("read_goal_source", {"source": old})
                assert denied["status"] == "rejected"
                with app.connect() as c:
                    c.execute(
                        "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                        "WHERE evidence_id=%s",
                        (archive.evidence_id,),
                    )
                source = await call("read_goal_source", {"source": old})
                assert "content" in source, source
                assert source["content"] == archive_text and source["complete"]
                assert source["read_through"] == source["characters"] == len(archive_text)
                assert source["handle"] != old
                original = next(
                    e
                    for s in session.turn.current_turn().search_results
                    for e in s.results.visible_evidence
                    if e.handle.token == source["handle"]
                )
                assert original.content == archive_text
                await merge(source["context_update"])
                assert view.context["remaining_search_rounds"] == before
                assert view.context["source_leads"] or view.catalog["evidence"]
                # The exact original is newly journaled for Next; use its current
                # reference in an ordinary native answer and proposal.
                current = source["handle"]
                next_answer = {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "The archive observation promises no delivery.",
                                    "factual": True,
                                    "citation_handles": [current],
                                    "state_entry_version_ids": [],
                                }
                            ],
                            "coverage_statement": "Visible originals only.",
                            "goal_next": {
                                "status": "ready",
                                "recommendation": {
                                    "type": "question",
                                    "purpose": "factual",
                                    "question": question,
                                    "rationale": "Issuer confirmation remains useful.",
                                    "materiality": "It changes readiness.",
                                    "resolution_need": "Dated issuer confirmation.",
                                    "focus_objects": [focus],
                                    "basis_evidence": [current],
                                    "reuse_investigation_id": receipt.opened_investigation_ids[0],
                                    "novelty_reason": None,
                                },
                            },
                        }
                    ]
                }
                result = await call(
                    "submit_goal_reasoning", {"result": authored_answer(next_answer, view.schema)}
                )
                assert result == {"status": "completed"}
                trace.append(
                    {
                        "old": old,
                        "current": current,
                        "search_rounds_unchanged": before,
                        "restore_full_checks": 1,
                        "prior_issued_objects": old_issued_objects,
                        "canonical_source": archive.evidence_id,
                    }
                )

        with CodexSearchMcpServer(
            execute_search=None,
            goal_reasoning_tools=tools,
        ) as server:
            try:
                asyncio.run(actor(server))
            finally:
                server.raise_if_host_defect()
        assert session.completed and session.result[0]["next"]["status"] == "completed"
        saved = app.goal_next.read(reader, goal.goal_id, session.result[0]["next"]["run_id"])
        assert archive.evidence_id in {c.evidence_id for c in saved.answer.segments[0].citations}
    with closing(GoalReasoningSession(app.answering, app.semantic_loop, program())) as replay:
        assert replay.completed and replay.result[0]["next"]["answer"] == saved.answer.model_dump(
            mode="json"
        )
    assert not model.requests
    with app.connect() as c:
        dsn = c.info.dsn
    script = """
import hashlib,json,sys,psycopg
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from tests.goals.test_goal_next_core import gap_config
class NoModel:
 def deliberate(self,*a,**k):raise AssertionError('Provider forbidden in cold read')
def connect():return psycopg.connect(sys.argv[1],options='-c default_transaction_read_only=on')
p=PrincipalContext.model_validate_json(sys.argv[2])
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
 goal_gap_authorizer=lambda *a:True,goal_next_authorizer=lambda *a:True)
n=app.goal_next.read(p,sys.argv[3],sys.argv[4]);assert n.status=='completed'
print(hashlib.sha256(n.answer.model_dump_json().encode()).hexdigest())
"""
    cold = subprocess.run(
        [sys.executable, "-c", script, dsn, reader.model_dump_json(), goal.goal_id, saved.run_id],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert cold.returncode == 0, cold.stderr
    assert (
        cold.stdout.strip() == hashlib.sha256(saved.answer.model_dump_json().encode()).hexdigest()
    )
    record_property("native_source_handoff", json.dumps(trace))
    record_property("input_dependency_count", len(dependencies))
