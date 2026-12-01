import json
from datetime import UTC, datetime

import pytest

from fyralis.providers.learning_material import material_context, material_entries, read_material
from fyralis.semantic_loop.learning import LearningSourceMetadata
from tests.support.providers_learning_material import request_with_entries


def test_source_record_chronology_survives_native_material_read():
    request = request_with_entries()
    history = request.trajectories[0]
    metadata = LearningSourceMetadata(
        evidence_id="source-",
        source_created_at=datetime(2026, 8, 6, tzinfo=UTC),
        source_locator="jira://offline/requirement",
    )
    entry = history.entries[0].model_copy(update={"source_metadata": (metadata,)})
    request = request.model_copy(
        update={"trajectories": (history.model_copy(update={"entries": (entry,)}),)}
    )
    delivered = read_material(request, ("entry-0",)).entries[0]
    assert delivered.source_metadata == (metadata.model_dump(mode="json"),)
    assert delivered.source_metadata[0]["source_updated_at"] is None
    assert "source_metadata" not in material_context(request).index[0].model_dump()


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


def test_unchanged_delivery_does_not_reproject_complete_material():
    from unittest.mock import patch

    import fyralis.providers.learning_material as material

    request = request_with_entries()
    delivery = material.LearningMaterialDelivery()
    with patch.object(material, "MaterialEntry", wraps=material.MaterialEntry) as build:
        first = delivery.context(request)
        initial = build.call_count
        repeated = delivery.context(request)
        assert repeated.index == ()
        assert repeated.eligible_entry_version_ids == first.eligible_entry_version_ids
        assert build.call_count == initial


def test_added_material_projects_only_new_record_without_sharing_question_eligibility():
    from unittest.mock import patch

    import fyralis.providers.learning_material as material

    request = request_with_entries()
    history = request.trajectories[0]
    added = history.entries[0].model_copy(update={"entry_version_id": "entry-new"})
    changed = request.model_copy(
        update={
            "trajectories": (history.model_copy(update={"entries": (*history.entries, added)}),),
        }
    )
    delivery = material.LearningMaterialDelivery()
    with patch.object(material, "MaterialEntry", wraps=material.MaterialEntry) as build:
        delivery.context(request)
        initial = build.call_count
        delta = delivery.context(changed)
        assert tuple(row.entry_version_id for row in delta.index) == ("entry-new",)
        assert build.call_count == initial + 1
        other_question = changed.model_copy(
            update={
                "seed_id": "other-question",
                "trajectories": (history.model_copy(update={"entries": (added,)}),),
            }
        )
        narrowed = delivery.context(other_question)
        assert set(narrowed.eligible_entry_version_ids) == {"entry-new", "learned"}
        assert build.call_count == initial + 1
    assert {row.entry_version_id for row in material.material_context(changed).index} == set(
        delta.eligible_entry_version_ids
    )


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


def test_oversized_single_record_remains_exactly_readable():
    request = request_with_entries(lineage_size=24000)
    first = read_material(request, ("entry-0", "entry-1"))
    assert first.entries == (material_entries(request)["entry-0"],)
    assert first.remaining_entry_version_ids == ("entry-1",)
    assert read_material(request, first.remaining_entry_version_ids).entries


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


def test_goal_delivery_survives_typed_roundtrip_change_removal_and_fresh_session():
    from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
    from fyralis.providers.learning_material import LearningMaterialDelivery, MaterialContext
    from fyralis.semantic_loop.learning_goals import LearningGoalContext, LearningGoalLead

    goal = LearningGoalContext(
        principal=PrincipalContext(
            tenant_id=TenantId("company"), principal_id=PrincipalId("reader"), policy_version=1
        ),
        goals=(
            LearningGoalLead(
                goal_id="goal",
                goal_version_id="v1",
                owner_object_id=ObjectId("company"),
                desired_state="Customers can recover deposits.",
            ),
        ),
        authorization_inputs=({"private_receipt": "host-only"},),
    )
    request = request_with_entries().model_copy(update={"goal_context": goal})
    full = material_context(request)
    delivery = LearningMaterialDelivery(goal_context=goal.orientation())

    def roundtrip(view):
        return MaterialContext.model_validate_json(view.model_dump_json()).model_dump(mode="json")

    reused = roundtrip(delivery.context(request))
    assert reused["goal_context_update"] == "reuse" and "goal_context" not in reused
    resumed = roundtrip(LearningMaterialDelivery().context(request))
    assert resumed["goal_context_update"] == "replace"
    assert resumed["goal_context"] == full.goal_context
    assert "private_receipt" not in str(resumed)
    changed_goal = goal.model_copy(update={"complete": True})
    changed = request.model_copy(update={"seed_id": "other", "goal_context": changed_goal})
    update = roundtrip(delivery.context(changed))
    assert update["goal_context_update"] == "replace"
    assert update["goal_context"] == changed_goal.orientation()
    cleared = roundtrip(delivery.context(changed.model_copy(update={"goal_context": None})))
    assert cleared["goal_context_update"] == "replace" and "goal_context" not in cleared
    assert material_context(request) == full


def test_known_capability_catalog_reuses_delivery_but_exact_reads_and_restore_stay_complete():
    from fyralis.providers.learning_material import LearningMaterialDelivery
    from fyralis.semantic_loop.capabilities import CapabilityView
    from tests.capabilities.test_core import apply, create

    (record,) = apply((create(),))
    view = CapabilityView(record=record)
    request = request_with_entries().model_copy(update={"capability_context": (view,)})
    delivery = LearningMaterialDelivery()
    page = {"capabilities": [view.model_dump(mode="json")], "complete": True, "next_offset": None}
    assert delivery.capability_page(page) == page  # Not previously delivered.
    first = delivery.context(request)
    assert first.capability_context == () and first.capability_context_update == "reuse"
    reuse = delivery.capability_page(page)
    assert reuse["capabilities"] == [] and reuse["capability_context_update"] == "reuse"
    assert reuse["capability_references"] == [{"capability_id": record.capability_id, "version": 1}]
    assert reuse["complete"] is True and reuse["next_offset"] is None
    assert delivery.capability_page(page, exact=True) == page
    changed = view.model_copy(update={"needs_review": True, "review_reasons": ("changed",)})
    assert delivery.capability_page({"capabilities": [changed.model_dump(mode="json")]})[
        "capabilities"
    ] == [changed.model_dump(mode="json")]
    assert delivery.context(request, restore=True).capability_context == (view,)
