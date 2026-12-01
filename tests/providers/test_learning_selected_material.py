"""Already-selected observations are delivered intact within the existing read envelope."""

from dataclasses import replace
from unittest.mock import Mock

from fyralis.providers.learning_material import LearningMaterialDelivery
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.support.providers_learning_material import request_with_entries


def test_native_preparation_inlines_selected_bodies_and_reuses_unchanged_question():
    question = replace(_question(), trigger_entry_version_ids=("entry-1", "entry-2"))
    prepare = Mock(return_value=question)

    def invoke(tools):
        result = tools["select_learning_questions"]({"result": {"seeds": []}})
        first = result["prepared_question"]
        assert len(first["selected_entries"]) == 2
        assert all(item["statement"] == "é" * 1980 for item in first["selected_entries"])
        ids = {item["entry_version_id"] for item in first["selected_entries"]}
        assert not ids & {item["entry_version_id"] for item in first["index"]}
        assert ids <= set(first["eligible_entry_version_ids"])
        repeated = tools["prepare_learning_question"]({"seed_id": "seed"})
        assert "selected_entries" not in repeated
        assert repeated["index"] == []
        assert repeated["eligible_entry_version_ids"] == first["eligible_entry_version_ids"]
        prepare.assert_called_once()

    _drive(invoke, Mock(return_value=("seed",)), prepare)


def test_large_selected_record_stays_complete_and_remaining_ids_remain_explicit():
    request = request_with_entries()
    history = request.trajectories[0]
    body = "Important limiting qualification. " * 2000
    request = request.model_copy(
        update={
            "trajectories": (
                history.model_copy(
                    update={
                        "entries": (
                            history.entries[0].model_copy(update={"statement": body}),
                            *history.entries[1:],
                        )
                    }
                ),
            )
        }
    )
    view = LearningMaterialDelivery().context(
        request, selected_entry_version_ids=("entry-0", "entry-1")
    )
    assert len(view.selected_entries) == 1
    assert view.selected_entries[0].statement == body
    assert view.remaining_selected_entry_version_ids == ("entry-1",)
    assert len(view.eligible_entry_version_ids) == 7
