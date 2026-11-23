"""Issued inquiry capacity constrains new rows while preserving reuse and answers."""

from copy import deepcopy

import jsonschema
import pytest

from fyralis.providers.codex_cli import _call_schema
from fyralis.providers.goal_gap_wire import inquiry_array_schema
from fyralis.semantic_loop import SemanticToolName
from fyralis.semantic_loop.types import QuestionUncertainty
from tests.providers.test_goal_gap_answer import answer, metadata, parsed, request


@pytest.mark.parametrize(
    "remaining,rows,valid",
    [
        (None, [None, None], True),
        (0, [], True),
        (0, ["inq-1", "inq-1"], True),
        (0, [None], False),
        (1, [None, "inq-1"], True),
        (1, ["inq-1", None], True),
        (1, ["inq-1", "inq-1"], True),
        (1, [None, None], True),
        (2, [None, None], True),
        (2, ["inq-1", "inq-1", "inq-1"], False),
    ],
)
def test_array_uses_supported_shape_bounds_and_exposes_effective_capacity(remaining, rows, valid):
    item = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "reuse_investigation_id": {
                "anyOf": [{"type": "string", "enum": ["inq-1"]}, {"type": "null"}]
            }
        },
        "required": ["reuse_investigation_id"],
    }
    original = deepcopy(item)
    schema = inquiry_array_schema(item, max_items=2, remaining=remaining)
    value = [{"reuse_investigation_id": row} for row in rows]
    if valid:
        jsonschema.validate(value, schema)
    else:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(value, schema)
    assert item == original
    assert not {"contains", "minContains", "maxContains"} & schema.keys()
    if remaining is not None:
        assert f"Remaining tenant capacity for NEW inquiries: {remaining}" in schema["description"]
        assert "Canonical admission enforces" in schema["description"]
    else:
        assert "description" not in schema


def test_goal_gap_at_cap_keeps_factual_answer_unknown_condition_and_existing_inquiry():
    inquiry = QuestionUncertainty(
        investigation_id="inq-1",
        question="When does availability become confirmed?",
        materiality="Determines whether dispatch can be promised.",
        resolution_need="A current signed allocation record.",
    )
    turn = request(inquiries=(inquiry,)).model_copy(update={"remaining_new_investigations": 0})
    value = metadata()
    value["conditions"][0].update(
        label="Current availability",
        summary="Approval is recorded; current availability remains unconfirmed.",
        status="unknown",
    )
    value["supporting_inquiries"] = []
    schema = _call_schema(turn, SemanticToolName.ANSWER)

    def current_answer():
        raw = answer(value)["calls"][0]
        raw["segments"][0]["state_entry_version_ids"] = []
        return raw

    raw = current_answer()
    jsonschema.validate(raw, schema)
    result = parsed({"calls": [raw]}, turn)
    assert result.segments[0].text == "Atlas is approved."
    assert result.goal_gap.conditions[0].status == "unknown"
    assert result.goal_gap.supporting_inquiries == ()
    reused = metadata()["supporting_inquiries"][0]
    reused.update(
        reviewed_investigation_ids=["inq-1"], reuse_investigation_id="inq-1", novelty_reason=None
    )
    value["supporting_inquiries"] = [reused]
    jsonschema.validate(current_answer(), schema)
    assert (
        parsed(answer(value), turn).goal_gap.supporting_inquiries[0].reuse_investigation_id
        == "inq-1"
    )
    value["supporting_inquiries"] = metadata()["supporting_inquiries"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(current_answer(), schema)
