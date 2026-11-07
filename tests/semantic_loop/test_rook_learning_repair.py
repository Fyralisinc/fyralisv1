"""Captured Rook failures: preserve sources and make every offered repair executable."""

import json
from pathlib import Path

import pytest

from fyralis.semantic_loop.learning import LearningStateEntryVersion
from fyralis.semantic_loop.learning_reference_repair import (
    LearningReferenceRepairOutput,
    LearningReferenceReplacement,
    apply_reference_repair,
    prepare_reference_repair,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    LearningSearchRound,
    PostgresScientificLearningLoop,
    _bounded_case_entries,
    validate_learning_assessment_references,
)

FIXTURES = Path(__file__).parent / "fixtures/rook_learning_repair"


def captured(number, *, restore_selected=False):
    data = json.loads((FIXTURES / f"question-{number}.json").read_text())
    if restore_selected:
        entry = data["selected_but_dropped"]
        history = next(
            h
            for h in data["request"]["trajectories"]
            if h["entries"][0]["object_id"] == entry["object_id"]
        )
        history["entries"].append(entry)
        history["entries"].sort(
            key=lambda e: (e["object_id"], e["state_version"], e["entry_version_id"])
        )
    return LearningHypothesisRequest.model_validate_json(json.dumps(data["request"])), data


@pytest.mark.parametrize("number", [1, 2])
def test_captured_rook_repair_corrects_every_invalid_observation_without_rewriting_claim(number):
    request, data = captured(number, restore_selected=number == 2)
    raw = json.dumps(data["output"]).encode()
    repair = prepare_reference_repair(request, raw)
    assert repair is not None
    assert len(repair.issues) == (1 if number == 1 else 2)
    output = apply_reference_repair(
        repair,
        LearningReferenceRepairOutput(
            replacements=tuple(
                LearningReferenceReplacement(path=i.path, replacement=i.issued_references[0])
                for i in repair.issues
            ),
        ),
    )
    validate_learning_assessment_references(request.model_copy(update={"repair": repair}), output)
    assert output.model_dump(mode="json")["proposal"] == data["output"]["proposal"]
    assert repair.rejected_response_json.encode() == raw
    assert "..." not in output.assessment.cases[0].observations[0].quote


def test_missing_source_and_unsupported_quote_never_offer_a_partial_impossible_repair():
    request, data = captured(2)
    assert prepare_reference_repair(request, json.dumps(data["output"]).encode()) is None
    request, data = captured(1)
    data["output"]["assessment"]["cases"][0]["observations"][0]["quote"] = "An invented claim."
    # Terminal separators resolve directly; invented source words still cannot repair.
    assert prepare_reference_repair(request, json.dumps(data["output"]).encode()) is None


def test_id_and_ellipsis_quote_are_repaired_together_against_one_actual_source():
    request, data = captured(1)
    data["output"]["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = "mistyped"
    repair = prepare_reference_repair(request, json.dumps(data["output"]).encode())
    assert repair is not None and len(repair.issues) == 2
    output = apply_reference_repair(
        repair,
        LearningReferenceRepairOutput(
            replacements=tuple(
                LearningReferenceReplacement(path=i.path, replacement=i.issued_references[0])
                for i in repair.issues
            ),
        ),
    )
    validate_learning_assessment_references(request.model_copy(update={"repair": repair}), output)


def test_selected_before_after_history_survives_dense_context_and_search():
    request, data = captured(2, restore_selected=True)
    earlier = LearningStateEntryVersion.model_validate_json(
        json.dumps(data["selected_but_dropped"])
    )
    history = next(h for h in request.trajectories if earlier in h.entries)
    later = next(e for e in history.entries if e.dimension == earlier.dimension and e != earlier)
    distractors = [
        later.model_copy(
            update={
                "entry_version_id": f"new-{i}",
                "state_version": 30 + i,
                "dimension": f"Other dimension {i}",
            }
        )
        for i in range(20)
    ]
    selected = _bounded_case_entries(
        [earlier, later, *distractors], (earlier.entry_version_id, later.entry_version_id)
    )
    assert len(selected) == 8 and earlier in selected and later in selected
    initial = request.model_copy(
        update={"trajectories": (history.model_copy(update={"entries": selected}),)}
    )
    found = history.model_copy(update={"entries": tuple(distractors[:8])})
    loop = object.__new__(PostgresScientificLearningLoop)
    merged = loop._merge_search_trajectories(
        initial,
        LearningSearchRound(
            ordinal=1,
            questions=("What confirmed the handback?",),
            trajectories=(found,),
            result_digest="a" * 64,
        ),
    )
    issued = {e.entry_version_id for h in merged.trajectories for e in h.entries}
    assert {e.entry_version_id for e in (*selected, *found.entries)} == issued
    # The expanded packet survives persistence/validation rather than only model_copy.
    LearningHypothesisRequest.model_validate_json(merged.model_dump_json())


def test_publication_conflict_returns_precise_diagnostic_without_a_second_write_attempt():
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop.object_states import ObjectLocalStateConflict

    request, _ = captured(1)
    calls = []

    def publish(output):
        calls.append(output)
        raise ObjectLocalStateConflict("synthesized State basis is incomplete")

    _learning_controls = CodexCliProvider(CodexCliConfig())._learning_question_tools(
        request, lambda questions: {}, publish, lambda: request
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    payload = {"result": {"decision": "no_candidate", "reason": "No additional finding."}}
    result = submit(payload)
    assert result["code"] == "learning_publication_unresolved"
    assert result["reason"] == "synthesized State basis is incomplete"
    assert submit(payload)["code"] == "submission_terminated"
    assert len(calls) == 1 and accepted() is None


def test_invalid_target_without_issued_alternatives_prevents_partial_quote_repair():
    request, data = captured(1)
    request = request.model_copy(update={"active_synthesized_entries": ()})
    data["output"]["proposal"]["target_entry_version_id"] = "nonexistent-belief"
    assert prepare_reference_repair(request, json.dumps(data["output"]).encode()) is None
