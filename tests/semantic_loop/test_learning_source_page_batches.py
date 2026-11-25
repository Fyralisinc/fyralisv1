"""Exact source page checks share one source membership across recursive provenance."""

from dataclasses import replace
from unittest.mock import patch

import pytest

import fyralis.retrieval.postgres as retrieval_postgres
from fyralis.evidence import EvidenceLedger
from fyralis.semantic_loop import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    NativeLearningQuestion,
    PostgresScientificLearningLoop,
)
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_authorization_batching import (
    published_graph as published_graph,
)
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.support.semantic_loop_scientific_learning import ScientificModel


class NoProvider(ScientificModel):
    def run_learning_pass_with_tools(self, *args, **kwargs):
        raise AssertionError("Cold replay cannot call a provider")


def test_many_source_pages_use_one_fresh_snapshot_and_membership_check(published_graph):
    loop, _, request, _, originals = published_graph
    pages = tuple(
        loop._retrieval.read_source_page(
            request.tenant_id,
            request.principal,
            request.snapshot,
            f"jira://offline/BATCH-{index}",
        )
        for index, _ in enumerate(originals, 1)
    )
    with (
        patch.object(
            retrieval_postgres, "_validate_snapshot", wraps=retrieval_postgres._validate_snapshot
        ) as snapshots,
        patch.object(
            EvidenceLedger, "visible_ids", autospec=True, side_effect=EvidenceLedger.visible_ids
        ) as membership,
    ):
        current = tuple(
            loop._retrieval.reauthorize_source_pages(
                request.tenant_id,
                request.principal,
                request.snapshot,
                pages,
                historical=True,
            )
        )
    assert current == pages
    assert snapshots.call_count == 1
    assert membership.call_count == 1


@pytest.fixture
def native_graph_with_partial_source_pages(evidence_ledger, tenant, request, monkeypatch):
    root = "jira://scope/RECURSIVE-88"
    sources = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            source="recursive-page-batch",
            item=str(index),
            locator=root if index == 0 else f"{root}/comment/{index:03}",
            content=f"Source record {index}: reported preparation is not verified execution.",
        )
        for index in range(25)
    )
    prepare = PostgresScientificLearningLoop._prepare_native_question
    ordinal = 0

    def with_pages(self, *args, **kwargs):
        nonlocal ordinal
        question = prepare(self, *args, **kwargs)
        if not isinstance(question, NativeLearningQuestion):
            return question
        index = ordinal
        ordinal += 1

        def search(*search_args, **search_kwargs):
            result = question.search(*search_args, **search_kwargs)
            first = question.read_source(root)
            assert first["next_offset"] is not None
            if index:
                question.read_source(root, offset=first["next_offset"])
            return result

        def publish(payload):
            return question.publish_capabilities(
                {
                    **payload,
                    "read_coverage": {
                        "mode": "bounded",
                        "limits": ["Only the explicitly read source prefix is reviewed."],
                    },
                }
            )

        return replace(question, search=search, publish_capabilities=publish)

    monkeypatch.setattr(PostgresScientificLearningLoop, "_prepare_native_question", with_pages)
    graph = request.getfixturevalue("published_graph")
    assert len(graph[3].contexts[0].source_read_pages) == 1
    assert len(graph[3].contexts[1].source_read_pages) == 2
    return graph, sources


def test_recursive_source_pages_resolve_one_fresh_membership_then_cold_replay(
    native_graph_with_partial_source_pages,
):
    (loop, frontier, request, model, _originals), _sources = native_graph_with_partial_source_pages
    context = model.contexts[-1]
    before = context.model_dump_json()
    expected = loop.capabilities.get_many(request.principal, context.capability_writes)
    with (
        patch.object(
            loop._retrieval, "_resolve_source_read", wraps=loop._retrieval._resolve_source_read
        ) as resolve,
        patch.object(
            loop._retrieval,
            "hydrate_evidence",
            side_effect=AssertionError("Native restore rehydrated an unchanged source page"),
        ),
    ):
        loop._authorize_resumed_learning_context(request, context, completed=True)
    assert resolve.call_count == 1
    assert context.model_dump_json() == before
    assert loop._input_batch.get() is None

    _assert_cold_replay(loop, frontier, request, context, expected)


def _assert_cold_replay(loop, frontier, request, context, expected):
    cold = restart(loop, NoProvider())
    replay = cold.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.status == "completed"
    assert cold.capabilities.get_many(request.principal, context.capability_writes) == expected


def test_source_page_flush_fault_discards_tentative_authority_then_native_retry_succeeds(
    native_graph_with_partial_source_pages,
):
    (loop, frontier, request, model, _), _sources = native_graph_with_partial_source_pages
    context = model.contexts[-1]
    expected = loop.capabilities.get_many(request.principal, context.capability_writes)
    with loop.capabilities.authorization_boundary() as checked:
        checked.add("before-page-flush")
        with (
            patch.object(
                loop._retrieval,
                "reauthorize_source_pages",
                side_effect=RuntimeError("page membership check failed"),
            ),
            pytest.raises(RuntimeError, match="page membership check failed"),
        ):
            loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked == set() and loop.capabilities._records.get() == {}
        assert loop._input_batch.get() is None
        loop._authorize_resumed_learning_context(request, context, completed=True)
        assert checked
    _assert_cold_replay(loop, frontier, request, context, expected)


def test_batched_pages_reject_first_changed_page_before_later_offset_then_recover(
    native_graph_with_partial_source_pages,
):
    (loop, _frontier, request, model, _), _sources = native_graph_with_partial_source_pages
    context = model.contexts[-1]
    first, second = context.source_read_pages
    changed = first.model_copy(update={"total_records": first.total_records + 1})
    bad_context = context.model_copy(
        update={
            "source_read_pages": (changed, second),
            "search_rounds": (),
        }
    )
    with (
        loop.capabilities.authorization_boundary() as checked,
        patch.object(
            loop._retrieval,
            "_read_resolved_source_page",
            wraps=loop._retrieval._read_resolved_source_page,
        ) as read,
    ):
        with (
            pytest.raises(SemanticRunConflict, match="changed snapshot or visibility"),
            loop._batch_learning_inputs(),
        ):
            loop._authorize_source_searches_many(request, (bad_context,), historical=True)
        assert read.call_count == 1
        assert checked == set() and loop.capabilities._records.get() == {}
        assert loop._input_batch.get() is None
        loop._authorize_source_searches_many(request, (context,), historical=True)
        assert checked


def test_uncited_unread_source_member_withdrawal_blocks_native_and_cold_replay_then_restores(
    native_graph_with_partial_source_pages,
    connection_factory,
):
    (loop, frontier, request, model, _), sources = native_graph_with_partial_source_pages
    context = model.contexts[-1]
    expected = loop.capabilities.get_many(request.principal, context.capability_writes)
    source = sources[-1]
    assert all(source.evidence_id not in p.evidence_ids for p in context.source_read_pages)
    assert all(str(source.evidence_id) not in v.record.model_dump_json() for v in expected)
    with connection_factory() as connection:
        previous = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(source.evidence_id)),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['page-member-withdrawn']::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(source.evidence_id)),
        )
    try:
        with pytest.raises((PermissionError, SemanticRunConflict)):
            loop._authorize_resumed_learning_context(request, context, completed=True)
        with pytest.raises((PermissionError, SemanticRunConflict)):
            loop.capabilities.get_many(request.principal, context.capability_writes)
        cold = restart(loop, NoProvider())
        with pytest.raises((PermissionError, SemanticRunConflict)):
            cold.run_pass_with_tools(frontier, request)
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (previous, str(request.tenant_id), str(source.evidence_id)),
            )
    loop._authorize_resumed_learning_context(request, context, completed=True)
    _assert_cold_replay(loop, frontier, request, context, expected)
