import json

import pytest

from fyralis.foundation import ObjectId
from fyralis.providers.learning_material import material_context, material_entries, read_material
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    LearningOwnerCandidate,
)


def request_with_entries(*, lineage_size=0):
    entries = tuple(
        LearningStateEntryVersion(
            object_id=ObjectId("project"),
            state_version=i + 1,
            state_effect_digest="0" * 64,
            entry_version_id=f"entry-{i}",
            dimension="ownership",
            statement="é" * 1980,
            source_lineage_ids=(("source-" + "x" * lineage_size),),
        )
        for i in range(6)
    )
    history = LearningTrajectory(
        trajectory_id="history",
        episode_id="object:project",
        access_scope_digest="1" * 64,
        entries=entries,
    )
    return LearningHypothesisRequest(
        seed_id="seed",
        hypothesis="Compare ownership.",
        why_useful="Check evolution.",
        trajectories=(history,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("company"), object_name="Company", object_kind="organization"
            ),
        ),
        target_entry_version_id="learned",
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("company"),
                entry_version_id="learned",
                dimension="ownership pattern",
                statement="Temporary pairing does not establish delivery ownership.",
            ),
        ),
    )


def test_every_kind_is_indexed_and_exactly_readable():
    request = request_with_entries()
    context = material_context(request)
    assert len(context.index) == 7
    assert context.target.kind == "synthesized"
    assert context.target == read_material(request, ("learned",)).entries[0]
    observed = read_material(request, tuple(f"entry-{i}" for i in range(6)))
    assert not observed.remaining_entry_version_ids
    assert all(e.kind == "observed" and e.statement == "é" * 1980 for e in observed.entries)
    assert all(e.source_lineage_ids == ("source-",) for e in observed.entries)
    assert context == material_context(request)
    assert observed == read_material(request, tuple(f"entry-{i}" for i in range(6)))


@pytest.mark.parametrize(
    "ids", [(), ("missing",), ("entry-0", "entry-0"), tuple(f"entry-{i}" for i in range(7))]
)
def test_scope_and_batch_limits(ids):
    with pytest.raises(ValueError):
        read_material(request_with_entries(), ids)


def test_complete_record_batch_bound_reports_remaining_and_makes_progress():
    request = request_with_entries(lineage_size=7000)
    pending = tuple(f"entry-{i}" for i in range(6))
    read = []
    while pending:
        result = read_material(request, pending)
        assert result.entries
        assert len(json.dumps(result.model_dump(mode="json"), ensure_ascii=False)) <= 24000
        read.extend(result.entries)
        pending = result.remaining_entry_version_ids
    assert tuple(e.entry_version_id for e in read) == tuple(f"entry-{i}" for i in range(6))
    assert all(len(e.source_lineage_ids[0]) == 7007 for e in read)


def test_oversized_single_record_is_explicit_not_silently_truncated():
    with pytest.raises(ValueError, match="One issued record exceeds"):
        read_material(request_with_entries(lineage_size=24000), ("entry-0",))


def test_index_delta_preserves_membership_and_all_previously_issued_versions():
    request = request_with_entries()
    history = request.trajectories[0]
    expanded = request.model_copy(
        update={
            "trajectories": (
                history,
                history.model_copy(update={"trajectory_id": "second", "context_truncated": True}),
            )
        }
    )
    before = {e.entry_version_id: e for e in material_context(request).index}
    delta = material_context(expanded, request)
    before.update({e.entry_version_id: e for e in delta.index})
    assert before == {e.entry_version_id: e for e in material_context(expanded).index}
    assert delta.index_update == "merge"
    assert delta.truncated_history_ids == ("second",)
    assert material_entries(expanded)["entry-0"].history_ids == ("history", "second")
    assert not material_context(expanded, expanded).index


def test_session_catalog_preserves_changed_metadata_and_resets_between_conversations():
    from fyralis.providers.learning_material import LearningMaterialDelivery

    request = request_with_entries()
    delivery = LearningMaterialDelivery()
    first = delivery.context(request)
    assert len(first.index) == 7
    assert len(first.eligible_entry_version_ids) == 7
    assert not delivery.context(request).index
    history = request.trajectories[0]
    changed = request.model_copy(
        update={
            "seed_id": "second",
            "trajectories": (history, history.model_copy(update={"trajectory_id": "additional"})),
        }
    )
    delta = delivery.context(changed)
    assert len(delta.index) == 6
    assert all("additional" in e.history_ids for e in delta.index)
    catalog = {e.entry_version_id: e for e in first.index}
    catalog.update((e.entry_version_id, e) for e in delta.index)
    assert [catalog[key] for key in delta.eligible_entry_version_ids] == list(
        material_context(changed).index
    )
    assert len(LearningMaterialDelivery().context(request).index) == 7
