"""Full selected histories stay readable beyond neighborhood hydration limits."""

import json
from functools import partial
from unittest.mock import patch

import pytest

from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    batch_learning_hypothesis_requests,
    incomplete_learning_reads,
)
from tests.retrieval.conftest import commit_evidence
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class SparseSelectionModel(ScientificModel):
    def discover_learning(self, request):
        output = super().discover_learning(request)
        return output.model_copy(
            update={
                "seeds": tuple(
                    seed.model_copy(
                        update={
                            "source_entry_version_ids": seed.source_entry_version_ids[:1],
                        }
                    )
                    for seed in output.seeds
                ),
            }
        )


def _exercise_native_provider_and_mcp(question, seed_id):
    """Scripted client: actual native provider callbacks, MCP schemas and HTTP delivery."""
    import asyncio
    from collections import Counter
    from unittest.mock import Mock

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from tests.providers.test_learning_selection_preparation import _drive

    captured = {}

    def invoke(tools):
        with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:

            async def drive():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {server.token}"}
                    ) as client,
                    streamable_http_client(server.url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    prepared = await session.call_tool(
                        "prepare_learning_question", {"seed_id": seed_id}
                    )
                    assert not prepared.is_error
                    rows = prepared.structured_content["index"]
                    counts = Counter(r["object_id"] for r in rows)
                    object_handle = counts.most_common(1)[0][0]
                    reference = next(
                        r["entry_version_id"] for r in rows if r["object_id"] == object_handle
                    )
                    history = await session.call_tool(
                        "read_learning_history",
                        {
                            "seed_id": seed_id,
                            "entry_version_id": reference,
                        },
                    )
                    assert not history.is_error, history
                    captured["history"] = history.structured_content
                    assert all(e["statement"] for e in history.structured_content["entries"])
                    assert history.structured_content["next_after_sequence"] is not None
                    source = await session.call_tool(
                        "read_learning_source",
                        {
                            "seed_id": seed_id,
                            "source_locator": "jira://offline/DEP-41",
                        },
                    )
                    assert not source.is_error, source
                    captured["source"] = source.structured_content
                    assert source.structured_content["total_records"] == 25
                    assert source.structured_content["next_offset"] == 6
                    assert (
                        source.structured_content["context"]["evidence"][0]["content"]
                        == "Complete source record 0."
                    )
                    rejected = await session.call_tool(
                        "read_learning_source",
                        {
                            "seed_id": seed_id,
                            "source_locator": "jira://offline/DEP-41",
                            "offset": 12,
                        },
                    )
                    assert rejected.is_error

            asyncio.run(drive())

    _drive(invoke, Mock(), lambda _: question, resume_seed_ids=(seed_id,))
    return captured


def test_selected_history_pages_reconstruct_omitted_versions(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=25),
    ):
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            SparseSelectionModel(),
        )
    seed_id = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    with connection_factory() as connection:
        seed_json = connection.execute(
            "SELECT seed_json FROM semantic_runs.learning_seeds WHERE seed_id=%s", (seed_id,)
        ).fetchone()[0]
    from fyralis.semantic_loop.scientific_learning import LearningSeedProposal

    context = loop.prepare_question(
        request, seed_id, LearningSeedProposal.model_validate(seed_json)
    )
    history = max(context.trajectories, key=lambda h: len(h.entries))
    object_id = history.entries[0].object_id
    with connection_factory() as connection:
        expected = dict(
            connection.execute(
                "SELECT entry_version_id,statement "
                "FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND object_id=%s AND formation_mode='observed'",
                (str(tenant), str(object_id)),
            ).fetchall()
        )
    assert len(expected) == 25 and len(history.entries) < len(expected)
    selected_id = history.entries[0].entry_version_id
    after = 0
    delivered = {}
    cursors = []
    while True:
        receipt, histories = loop._read_history_page(
            request, context, selected_id, after_sequence=after
        )
        assert loop._read_history_page(request, context, selected_id, after_sequence=after) == (
            receipt,
            histories,
        )
        entries = [e for h in histories for e in h.entries]
        assert not set(delivered) & {e.entry_version_id for e in entries}
        delivered.update((e.entry_version_id, e.statement) for e in entries)
        cursors.append(after)
        if receipt.next_after_sequence is None:
            break
        assert receipt.next_after_sequence > after
        after = receipt.next_after_sequence
    assert len(cursors) == 5 and delivered == expected
    with pytest.raises(ValueError, match="issued"):
        loop._read_history_page(request, context, "unissued")
    with pytest.raises(ValueError, match="beyond"):
        loop._read_history_page(request, context, selected_id, after_sequence=10**6)
    with pytest.raises(SemanticRunConflict, match="access scope changed"):
        loop._read_history_page(
            request.model_copy(
                update={
                    "principal": request.principal.model_copy(
                        update={"compartments": frozenset({"private"})}
                    ),
                }
            ),
            context,
            selected_id,
        )


class CompleteReadModel(SparseSelectionModel):
    def __init__(self):
        super().__init__()
        self.sessions = 0
        self.saved = None

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        self.sessions += 1
        ids = resume_seed_ids or select(self.discover_learning(request))
        question = prepare(ids[0])
        context = question.current()
        history = max(context.trajectories, key=lambda h: len(h.entries))
        reference = history.entries[0].entry_version_id
        assert question.read_history is not None and question.read_source is not None
        assert context.complete_reads_enabled
        if resume_seed_ids is None:
            delivered = _exercise_native_provider_and_mcp(question, ids[0])
            receipt = question.read_history(reference, after_sequence=0)
            assert question.read_history(reference, after_sequence=0) == receipt
            assert receipt["next_after_sequence"] is not None
            question.read_source("jira://offline/DEP-41", offset=0)
            assert len(question.current().source_read_pages) == 1
            assert len(delivered["history"]["entries"]) == 6
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            with pytest.raises(ValueError, match="Complete selected"):
                question.submit(output)
            with pytest.raises(ValueError, match="exact next"):
                question.read_source("jira://offline/DEP-41", offset=12)
            question.checkpoint_budget(
                {
                    "tool": "read_learning_source",
                    "arguments": {
                        "seed_id": ids[0],
                        "source_locator": "jira://offline/DEP-41",
                        "offset": 6,
                    },
                }
            )
            return
        assert len(context.source_read_pages) == len(context.history_read_receipts) == 1
        assert context.budget_checkpoint["pending_tool"]["tool"] == "read_learning_source"
        while question.current().history_read_receipts[-1].next_after_sequence is not None:
            after = question.current().history_read_receipts[-1].next_after_sequence
            question.read_history(reference, after_sequence=after)
        while question.current().source_read_pages[-1].next_offset is not None:
            offset = question.current().source_read_pages[-1].next_offset
            question.read_source("jira://offline/DEP-41", offset=offset)
        assert not incomplete_learning_reads(question.current())
        output = self.test_learning_hypothesis(question.current())
        # Completing pages does not invalidate the already saved working account.
        # Publication still sees the full acquired context and fresh source rights.
        assert question.current().working_explanation is not None
        self.saved = question.current()
        assert question.submit(output)["status"] == "accepted"


def test_complete_reads_persist_pause_resume_refresh_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    root = "jira://offline/DEP-41"
    for i in range(25):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="read-pages",
            item=str(i),
            locator=root if i == 0 else f"{root}/comment/{i:03}",
            content=f"Complete source record {i}.",
        )
    model = CompleteReadModel()
    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=25),
    ):
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
        )
    paused = loop.run_pass_with_tools(frontier, request)
    assert paused.status == "budget_paused"
    # New capture cannot change the selected scope of the saved frozen read.
    commit_evidence(
        evidence_ledger,
        tenant,
        source="read-pages",
        item="later",
        locator=f"{root}/comment/later",
        content="Outside the selected cutoff.",
    )
    done = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert done.status == "completed" and model.sessions == 2
    saved = model.saved
    assert len(saved.history_read_receipts) == len(saved.source_read_pages) == 5
    assert sum(len(p.context.evidence) for p in saved.source_read_pages) == 25
    assert {p.total_records for p in saved.source_read_pages} == {25}
    assert saved.source_read_pages[-1].next_offset is None
    assert LearningHypothesisRequest.model_validate_json(saved.model_dump_json()) == saved
    restored = batch_learning_hypothesis_requests((saved,)).individual_requests()[0]
    assert restored.source_read_pages == saved.source_read_pages
    assert restored.history_read_receipts == saved.history_read_receipts
    assert restored.complete_reads_enabled
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT issued_context FROM semantic_runs.learning_conversations WHERE seed_id=%s",
            (saved.seed_id,),
        ).fetchone()
    assert LearningHypothesisRequest.model_validate_json(json.dumps(row[0])) == saved
    assert loop.run_pass_with_tools(frontier, request).replayed and model.sessions == 2
