"""Complete delivery and pagination preserve evidence while avoiding repeated work."""

import asyncio
from functools import partial
from unittest.mock import patch

import httpx2
import psycopg
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    LearningSeedProposal,
    batch_learning_hypothesis_requests,
    incomplete_learning_reads,
)
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_complete_reads import SparseSelectionModel
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_history_pages_preserve_all_records_with_bounded_visibility_checks(
    connection_factory, instant, evidence_ledger, object_registry, tenant, monkeypatch
):
    import fyralis.semantic_loop.scientific_learning as learning

    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=59),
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
    context = loop.prepare_question(
        request, seed_id, LearningSeedProposal.model_validate(seed_json)
    )
    history = max(context.trajectories, key=lambda h: len(h.entries))
    selected = history.entries[0]
    with connection_factory() as connection:
        expected = connection.execute(
            "SELECT entry_version_id,statement,learning_sequence "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND object_id=%s AND formation_mode='observed' "
            "ORDER BY learning_sequence,entry_version_id",
            (str(tenant), str(selected.object_id)),
        ).fetchall()
    assert len(expected) == 59
    records = []
    after = 0
    page_sizes = []
    acquired_page_sizes = []

    class HistoryCursor(psycopg.Cursor):
        def execute(self, query, params=None, **kwargs):
            self.is_history_page = (
                "ORDER BY entry.learning_sequence, entry.entry_version_id" in str(query)
            )
            return super().execute(query, params, **kwargs)

        def fetchall(self):
            rows = super().fetchall()
            if self.is_history_page:
                acquired_page_sizes.append(len(rows))
            return rows

    def connect():
        connection = connection_factory()
        connection.cursor_factory = HistoryCursor
        return connection

    monkeypatch.setattr(loop, "_connect", connect)
    with patch.object(
        learning, "_current_evidence_visible", wraps=learning._current_evidence_visible
    ) as visibility:
        while True:
            receipt, histories = loop._read_history_page(
                request, context, selected.entry_version_id, after_sequence=after
            )
            entries = {e.entry_version_id: e for h in histories for e in h.entries}
            records.extend((key, entries[key].statement) for key in receipt.entry_version_ids)
            page_sizes.append(len(receipt.entry_version_ids))
            end = len(records)
            assert receipt.next_after_sequence == (
                expected[end - 1][2] if end < len(expected) else None
            )
            if receipt.next_after_sequence is None:
                break
            after = receipt.next_after_sequence
    assert records == [(key, statement) for key, statement, _ in expected]
    assert page_sizes == [6] * 9 + [5]
    assert acquired_page_sizes and max(acquired_page_sizes) <= 7
    assert sum(acquired_page_sizes) <= len(expected) + len(page_sizes)
    # Includes anchor authorization and per-record trajectory hydration, not just paging.
    # The old tail scan alone evaluated 320 records, before either of those checks.
    assert visibility.call_count < 160


@pytest.mark.parametrize("record_count,pause_once", [(3, False), (3, True), (25, False)])
def test_native_search_delivery_or_explicit_continuation_completes_publication_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant, record_count, pause_once
):
    root = "jira://offline/REUSE-1"
    for index in range(record_count):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="source-reuse",
            item=str(index),
            locator=root if index == 0 else f"{root}/comment/{index:03}",
            content=f"Complete rollback ownership source record {index}; qualification remains.",
        )

    class Model(ScientificModel):
        def __init__(self):
            super().__init__(write=True)
            self.saved = None
            self.source_calls = []
            self.completed_drivers = 0

        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            seed_id = (resume_seed_ids or select(self.discover_learning(discovery)))[0]
            question = prepare(seed_id)
            handles = LearningHandles()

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
                            if resume_seed_ids:
                                found = prepared
                                assert question.current().source_read_pages
                            else:
                                missing = await session.call_tool(
                                    "search_state_history",
                                    {
                                        "seed_id": seed_id,
                                        "questions": ["rollback ownership"],
                                        "source_reads": ["jira://offline/MISSING-1"],
                                    },
                                )
                                assert missing.is_error
                                assert "source_unavailable_in_snapshot" in str(missing)
                                found = await session.call_tool(
                                    "search_state_history",
                                    {
                                        "seed_id": seed_id,
                                        "questions": ["rollback ownership"],
                                        "source_reads": [root],
                                    },
                                )
                            assert not found.is_error, found
                            assert len(question.current().search_rounds) == 1
                            if record_count == 3:
                                progress = found.structured_content["source_read_progress"]
                                assert progress[0]["next_offset"] is None
                                assert progress[0]["total_records"] == 3
                                assert not incomplete_learning_reads(question.current())
                            else:
                                assert incomplete_learning_reads(question.current())
                            output = self.test_learning_hypothesis(question.current())
                            wire = handles.issue(native_effect(output, question.current()))
                            await session.call_tool(
                                "finish_learning_explanation",
                                {"seed_id": seed_id, "explanation": output.reason},
                            )
                            if pause_once and not resume_seed_ids:
                                question.checkpoint_budget(
                                    {
                                        "tool": "submit_learning_result",
                                        "arguments": {"seed_id": seed_id, "result": wire},
                                    }
                                )
                                self.saved = question.current()
                                return
                            for _ in range(12):
                                result = await session.call_tool(
                                    "submit_learning_result", {"seed_id": seed_id, "result": wire}
                                )
                                receipt = result.structured_content
                                if receipt["status"] == "accepted":
                                    break
                                assert receipt["status"] == "needs_material", result
                                if receipt.get("code") == "context_reads_incomplete":
                                    for pending in receipt["pending_reads"]:
                                        assert pending["kind"] == "source"
                                        payload = {
                                            "seed_id": seed_id,
                                            "source_locator": pending["source_locator"],
                                            "continuation": pending["continuation"],
                                        }
                                        self.source_calls.append(payload)
                                        page = await session.call_tool(
                                            "read_learning_source", payload
                                        )
                                        assert not page.is_error, page
                                    await session.call_tool(
                                        "finish_learning_explanation",
                                        {"seed_id": seed_id, "explanation": output.reason},
                                    )
                                else:
                                    for start in range(0, len(receipt["entry_version_ids"]), 6):
                                        read = await session.call_tool(
                                            "read_learning_material",
                                            {
                                                "seed_id": seed_id,
                                                "entry_version_ids": receipt["entry_version_ids"][
                                                    start : start + 6
                                                ],
                                            },
                                        )
                                        assert not read.is_error, read
                            else:
                                pytest.fail("Correction/continuation did not complete publication")
                            self.saved = question.current()

                    asyncio.run(drive())
                    self.completed_drivers += 1

            with patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles):
                _drive(invoke, None, lambda _: question, resume_seed_ids=(seed_id,))

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    result = loop.run_pass_with_tools(frontier, request)
    if pause_once:
        assert result.status == "budget_paused"
        loop = restart(loop)
        result = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert result.status == "completed" and result.outcomes[0].disposition == "learned_belief"
    assert model.completed_drivers == (2 if pause_once else 1)
    assert bool(model.source_calls) == (record_count > 6)
    saved = model.saved
    assert sum(len(page.context.evidence) for page in saved.source_read_pages) == record_count
    assert not incomplete_learning_reads(saved)
    assert LearningHypothesisRequest.model_validate_json(saved.model_dump_json()) == saved
    restored = batch_learning_hypothesis_requests((saved,)).individual_requests()[0]
    assert restored.source_read_pages == saved.source_read_pages
    assert restored.complete_reads_enabled == saved.complete_reads_enabled
    assert restored.search_rounds == saved.search_rounds
    if record_count == 3:
        last = saved.search_rounds[-1]
        source = last.source_search
        changed = source.results.visible_evidence[0].model_copy(update={"content": "Changed body"})
        altered = saved.model_copy(
            update={
                "source_read_pages": (),
                "search_rounds": (
                    last.model_copy(
                        update={
                            "source_search": source.model_copy(
                                update={
                                    "results": source.results.model_copy(
                                        update={
                                            "visible_evidence": (
                                                changed,
                                                *source.results.visible_evidence[1:],
                                            ),
                                        }
                                    ),
                                }
                            ),
                        }
                    ),
                ),
            }
        )
        mismatched = loop._reuse_delivered_source_pages(altered, saved.source_read_pages)
        assert not mismatched.source_read_pages and incomplete_learning_reads(mismatched)
    assert restart(loop).run_pass_with_tools(frontier, request).replayed


def test_history_continuation_looks_past_invisible_records_without_delivering_them(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    import fyralis.semantic_loop.scientific_learning as learning

    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=11),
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
        seed = connection.execute(
            "SELECT seed_json FROM semantic_runs.learning_seeds WHERE seed_id=%s", (seed_id,)
        ).fetchone()[0]
    context = loop.prepare_question(request, seed_id, LearningSeedProposal.model_validate(seed))
    history = max(context.trajectories, key=lambda h: len(h.entries))
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT entry_version_id,basis_evidence_ids FROM "
            "semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s "
            "AND object_id=%s ORDER BY learning_sequence,entry_version_id",
            (str(tenant), str(history.entries[0].object_id)),
        ).fetchall()
    hidden_ids = {rows[i][0] for i in (1, 3, 5, 8)}
    hidden_evidence = {e for key, ids in rows if key in hidden_ids for e in ids}
    selected = next(e for e in history.entries if e.entry_version_id not in hidden_ids)
    original = learning._current_evidence_visible

    def visible(cursor, tenant_id, principal, evidence_ids):
        return not hidden_evidence.intersection(evidence_ids) and original(
            cursor, tenant_id, principal, evidence_ids
        )

    with patch.object(learning, "_current_evidence_visible", side_effect=visible):
        first, histories = loop._read_history_page(request, context, selected.entry_version_id)
        assert len(first.entry_version_ids) == 6 and first.next_after_sequence is not None
        second, tail = loop._read_history_page(
            request, context, selected.entry_version_id, after_sequence=first.next_after_sequence
        )
    assert len(second.entry_version_ids) == 1 and second.next_after_sequence is None
    delivered = {*first.entry_version_ids, *second.entry_version_ids}
    assert delivered == {key for key, _ in rows} - hidden_ids
    assert {e.entry_version_id for h in (*histories, *tail) for e in h.entries} == delivered
