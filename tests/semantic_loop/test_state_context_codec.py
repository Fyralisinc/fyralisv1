"""Strict saved JSON crosses the same State context reader as current native turns."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.semantic_loop import ObjectLocalStateContext, SemanticTurnRequest
from fyralis.semantic_loop.payload import turn_request_digest
from tests.support.providers_codex_cli import _request


def current_context():
    return {
        "object_handle": {"kind": "object", "token": "object-1"},
        "entries": [
            {
                "entry": {"token": "state:approval"},
                "entry_version_id": "state:approval:v2",
                "dimension": "Approval and delivery",
                "statement": "Atlas is approved; delivery timing is unknown.",
                "supporting_evidence_handles": [{"kind": "evidence", "token": "e1"}],
            }
        ],
        "historical_states": [{"state_version": 1, "summary": "Approval was pending."}],
    }


def test_populated_current_state_strict_json_roundtrips_without_losing_qualifications():
    context = ObjectLocalStateContext.model_validate_json(json.dumps(current_context()))
    restored = ObjectLocalStateContext.model_validate_json(context.model_dump_json())
    assert restored == context
    assert restored.model_dump_json() == context.model_dump_json()
    assert restored.entries[0].statement == "Atlas is approved; delivery timing is unknown."
    assert restored.entries[0].supporting_evidence_handles[0].token == "e1"
    assert restored.historical_states[0].summary == "Approval was pending."
    assert "summary" not in restored.model_dump(mode="json")


@pytest.mark.parametrize("explicit_arrays", [False, True])
def test_legacy_summary_reads_but_writes_current_name_and_preserves_turn_digest(explicit_arrays):
    raw = {
        "object_handle": {"kind": "object", "token": "object-1"},
        "summary": "Atlas remains approved; delivery timing is unknown.",
    }
    if explicit_arrays:
        raw.update(entries=[], historical_states=[])
    context = ObjectLocalStateContext.model_validate_json(json.dumps(raw))
    assert context.legacy_orientation == raw["summary"]
    assert context.model_dump_json() == (
        '{"object_handle":{"kind":"object","token":"object-1"},'
        '"write_scope":"direct","entries":[],"legacy_orientation":'
        '"Atlas remains approved; delivery timing is unknown.","historical_states":[]}'
    )
    turn = _request().model_copy(update={"object_local_states": (context,)})
    restored = SemanticTurnRequest.model_validate_json(turn.model_dump_json())
    assert restored == turn
    assert turn_request_digest(restored) == (
        "4b9604de0a651e9c4405e9c39fe93437ba2544dea691b52ca2664d1ccc248ad6"
    )


@pytest.mark.parametrize("new_value", [None, "The same orientation", "Different orientation"])
def test_old_and_new_orientation_fields_cannot_both_be_supplied(new_value):
    raw = {
        "object_handle": {"kind": "object", "token": "object-1"},
        "summary": "The same orientation",
        "legacy_orientation": new_value,
    }
    with pytest.raises(ValidationError):
        ObjectLocalStateContext.model_validate_json(json.dumps(raw))


@pytest.mark.parametrize(
    "change",
    [
        {"unexpected": "forbidden"},
        {"entries": {"statement": "not an array"}},
        {"historical_states": [{"state_version": "1", "summary": "Not a typed version."}]},
        {"object_handle": {"kind": "evidence", "token": "e1"}},
        {"legacy_orientation": "Cannot coexist with entry State."},
    ],
)
def test_strict_state_context_rejections_survive_legacy_reader_repair(change):
    raw = {**current_context(), **change}
    with pytest.raises(ValidationError):
        ObjectLocalStateContext.model_validate_json(json.dumps(raw))


def test_current_state_json_omission_defaults_remain_exact():
    raw = current_context()
    raw.pop("historical_states")
    context = ObjectLocalStateContext.model_validate_json(json.dumps(raw))
    assert context.historical_states == () and context.legacy_orientation is None
    assert context.state_entry_count is None
    assert context.entries[0].corroborating_evidence_handles == ()
    assert ObjectLocalStateContext.model_validate_json(context.model_dump_json()) == context


def test_current_state_context_nested_in_strict_turn_roundtrips():
    context = ObjectLocalStateContext.model_validate_json(json.dumps(current_context()))
    turn = _request().model_copy(update={"object_local_states": (context,)})
    restored = SemanticTurnRequest.model_validate_json(turn.model_dump_json())
    assert restored == turn
    assert restored.model_dump_json() == turn.model_dump_json()
    assert turn_request_digest(restored) == turn_request_digest(turn)


@pytest.mark.parametrize("field", ["entries", "historical_states"])
def test_json_reader_does_not_relax_strict_python_tuple_inputs(field):
    context = ObjectLocalStateContext.model_validate_json(json.dumps(current_context()))
    python_input = context.model_dump()
    python_input[field] = list(python_input[field])
    with pytest.raises(ValidationError) as failure:
        ObjectLocalStateContext.model_validate(python_input)
    assert any(
        item["loc"] == (field,) and item["type"] == "tuple_type"
        for item in failure.value.errors()
    )


@pytest.mark.parametrize(
    "field,child,wrong,expected_path",
    [
        ("entries", "statement", 3, ("entries", 0, "statement")),
        ("entries", "support_evidence_count", 2, ("entries", 0)),
        (
            "historical_states",
            "state_version",
            "1",
            ("historical_states", 0, "state_version"),
        ),
    ],
)
def test_nested_json_errors_keep_their_actual_state_field_path(field, child, wrong, expected_path):
    raw = current_context()
    raw[field][0][child] = wrong
    with pytest.raises(ValidationError) as failure:
        ObjectLocalStateContext.model_validate_json(json.dumps(raw))
    assert failure.value.errors()[0]["loc"] == expected_path


def test_actual_alpen_next_turns_strict_json_roundtrip():
    fixture = Path(__file__).parents[1] / "fixtures/native_goal/alpen-next-search-20261030.json"
    data = json.loads(fixture.read_text())
    for key, count in (("before", 6), ("after", 163)):
        turn = SemanticTurnRequest.model_validate_json(json.dumps(data[key]))
        assert sum(len(state.entries) for state in turn.object_local_states) == count
        encoded = turn.model_dump_json()
        restored = SemanticTurnRequest.model_validate_json(encoded)
        assert restored == turn
        assert restored.model_dump_json() == encoded
        assert turn_request_digest(restored) == turn_request_digest(turn)
