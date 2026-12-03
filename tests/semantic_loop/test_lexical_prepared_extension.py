"""Retain raw nominations across canonically unchanged native scope additions."""

import copy
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

import fyralis.semantic_loop.object_states as states
from tests.retrieval.conftest import principal
from tests.semantic_loop.test_lexical_batch_preparation import population
from tests.support.semantic_loop_state_discovery import answer_snapshot


def test_raw_rank_slots_survive_later_identity_filtering(monkeypatch):
    monkeypatch.setattr(states, "MAX_QUESTION_STATE_ENTRIES", 1)

    def row(owner, score):
        return {
            "object_id": owner,
            "effect_id": owner,
            "candidate_entry_version_id": owner,
            "candidate_entry_id": owner,
            "source_time": None,
            "seeded": False,
            "named": False,
            "lexical_rank": score,
            "dimension_rank": 0,
            "created_at": datetime(2026, 10, 28, tzinfo=UTC),
            "access_scope_digest": "scope",
            "question_ordinal": 0,
        }

    # The three hidden labels occupy SQL top-N positions before the cutoff-safe
    # projection removes them. Promoting B must displace A, without refilling a hidden slot.
    raw = (row("hidden-1", 10), row("hidden-2", 9), row("hidden-3", 8), row("A", 7))
    previous = SimpleNamespace(questions=("scope",), rows=raw)
    additions = [row("B", 0)]
    result = states._extend_lexical_rows(previous, ("scope",), ("B",), additions)
    assert [x["object_id"] for x in result] == ["B", "hidden-1", "hidden-2", "hidden-3"]
    assert [x["object_id"] for x in result if not x["object_id"].startswith("hidden")] == ["B"]
    filtered = SimpleNamespace(questions=("scope",), rows=(raw[-1],))
    mutation = states._extend_lexical_rows(filtered, ("scope",), ("B",), additions)
    with pytest.raises(AssertionError):
        assert [x["object_id"] for x in mutation] == ["B"]


def test_raw_lexical_extension_reads_only_new_seed_owners_and_new_questions(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    monkeypatch,
):
    owners = population(connection_factory, evidence_ledger, object_registry, tenant)
    viewer = principal(tenant)
    snapshot = answer_snapshot(connection_factory, tenant, viewer)
    store = states.PostgresObjectLocalStateStore(connection_factory)
    questions = ("waiting receiving reviewer", "Atlas")
    original = states._lexical_candidate_rows
    nominations, supports = [], []

    def nominate(*args, **kwargs):
        nominations.append((args[4], kwargs.get("owner_object_ids")))
        return original(*args, **kwargs)

    support = states._visible_entry_records_at_snapshot

    def hydrate(*args, **kwargs):
        supports.append(args[4])
        return support(*args, **kwargs)

    monkeypatch.setattr(states, "_lexical_candidate_rows", nominate)
    monkeypatch.setattr(states, "_visible_entry_records_at_snapshot", hydrate)
    first, previous = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        questions,
        seed_object_ids=(owners[0].object_id,),
        max_objects=1,
        max_entries=1,
    )
    assert first[0].targets[0].object_id == owners[0].object_id
    assert len(previous.rows) > sum(len(x.discovered_entries) for x in first)
    untouched = copy.deepcopy(previous)
    nominations.clear()
    supports.clear()
    selected = (*questions, "Fjord")
    seeds = (owners[0].object_id, owners[1].object_id)
    reused, extended = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        selected,
        seed_object_ids=seeds,
        max_objects=1,
        max_entries=1,
        previous=previous,
    )
    assert nominations == [(questions, (owners[1].object_id,)), (("Fjord",), None)]
    assert supports == []  # The earlier raw nomination already authorized all six entries.
    assert previous == untouched
    fresh, fresh_raw = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        selected,
        seed_object_ids=seeds,
        max_objects=1,
        max_entries=1,
    )
    assert reused == fresh
    assert extended.rows == fresh_raw.rows
    assert reused[0].targets[0].object_id == owners[1].object_id
    nominations.clear()
    unchanged, _ = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        selected,
        seed_object_ids=seeds,
        max_objects=1,
        max_entries=1,
        previous=extended,
    )
    assert unchanged == fresh and nominations == []
    nominations.clear()
    removed, _ = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        selected,
        seed_object_ids=(owners[1].object_id,),
        max_objects=1,
        max_entries=1,
        previous=extended,
    )
    assert nominations == [(selected, None)]
    assert (
        removed
        == store._prepare_lexical_search_many(
            tenant,
            viewer,
            snapshot,
            selected,
            seed_object_ids=(owners[1].object_id,),
            max_objects=1,
            max_entries=1,
        )[0]
    )
