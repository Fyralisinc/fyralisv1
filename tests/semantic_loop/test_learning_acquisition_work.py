"""Acquisition keeps per-question meaning while bounding shared native work."""

from unittest.mock import patch

import pytest
from psycopg.rows import dict_row

import fyralis.semantic_loop.scientific_learning as learning
from fyralis.semantic_loop import learning_compat
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _prepared(connection_factory, instant, evidence_ledger, object_registry, tenant):
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    seed_id = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    question = loop._prepare_native_question(request.model_copy(update={"seed_id": seed_id}))
    assert isinstance(question, learning.NativeLearningQuestion)
    return loop, request, seed_id, question.initial


@pytest.mark.parametrize("expand", [False, True])
def test_learning_search_batches_questions_with_unchanged_individual_bounds(
    connection_factory, instant, evidence_ledger, object_registry, tenant, expand
):
    loop, request, seed_id, context = _prepared(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )
    questions = ("Atlas rollback ownership", "Beacon review path", "Comet assigned owner")
    focus = tuple(owner.object_id for owner in context.owner_candidates)
    width = 4 if expand else 1
    expected = tuple(
        loop._object_states.search(
            tenant,
            request.principal,
            request.snapshot,
            question,
            seed_object_ids=focus,
            max_objects=8 * width,
            max_entries=16 * width,
            max_characters=16_000 * width,
        )
        for question in questions
    )
    with (
        patch.object(loop._object_states, "search", wraps=loop._object_states.search) as single,
        patch.object(
            loop._object_states, "search_many", wraps=loop._object_states.search_many
        ) as batch,
        patch.object(loop, "_load_trajectories", wraps=loop._load_trajectories) as histories,
    ):
        actual = loop._execute_search(request, seed_id, 1, 1, questions, focus, expand=expand)
    assert single.call_count == 0
    assert batch.call_count == 1
    assert batch.call_args.kwargs == {
        "seed_object_ids": focus,
        "max_objects": 8 * width,
        "max_entries": 16 * width,
        "max_characters": 16_000 * width,
    }
    assert batch.return_value is not None
    expected_ids = tuple(
        dict.fromkeys(
            entry.entry_version_id
            for state in expected
            for entry in (
                *(hit.entry for hit in state.discovered_entries),
                *(
                    entry
                    for target in state.targets
                    if target.current is not None
                    for entry in target.current.active_entries
                ),
            )
            if entry.formation_mode == "observed"
        )
    )
    assert histories.call_args.args[1] == expected_ids
    assert actual.trajectories == loop._load_trajectories(
        request,
        expected_ids,
        focus,
        question=" ".join(questions),
        max_objects=24 * width,
        versions_per_case=8 * width,
    )


def test_trajectory_hydration_prepares_each_selected_support_once(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    loop, request, _seed_id, context = _prepared(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )
    version_ids = tuple(e.entry_version_id for h in context.trajectories for e in h.entries)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT DISTINCT entry_id FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND entry_version_id=ANY(%s) ORDER BY entry_id",
            (str(tenant), list(version_ids)),
        ).fetchall()
    entry_ids = tuple(row[0] for row in rows)
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        expected = loop._trajectory_rows(cursor, request, entry_ids, version_ids)
    with (
        connection_factory() as c,
        c.cursor(row_factory=dict_row) as cursor,
        patch.object(
            learning, "_support_ancestors", wraps=learning._support_ancestors
        ) as ancestors,
        patch.object(
            learning, "_entry_support_closure", wraps=learning._entry_support_closure
        ) as support,
    ):
        actual = loop._trajectory_rows(cursor, request, entry_ids, version_ids)
    assert actual == expected
    assert ancestors.call_count == 1
    hydrated = [call.args[2]["entry_version_id"] for call in support.call_args_list]
    assert hydrated and len(hydrated) == len(set(hydrated))
    assert set(hydrated) == set(version_ids)
