"""Issue exactly legal retained choices; semantic selection remains explicit."""

from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from tests.providers.test_learning_effect_phase_contract import _context


@pytest.mark.parametrize("needs_review", [False, True])
def test_current_review_schema_excludes_ineligible_choices_then_accepts_explicit_judgment(
    needs_review,
):
    context = _context(published=False)
    first = context.capability_context[0]
    second = first.model_copy(
        update={
            "record": first.record.model_copy(
                update={
                    "capability_id": "other-issued-capability",
                }
            ),
            "needs_review": True,
        }
    )
    context = context.model_copy(
        update={
            "capability_context": (
                first.model_copy(update={"needs_review": needs_review}),
                second,
            )
        }
    )
    handles = LearningHandles()
    issued = handles.issue(
        {
            "capabilities": [v.model_dump(mode="json") for v in context.capability_context],
            "entry_version_id": "entry-0",
        }
    )
    validator = Draft202012Validator(
        handles.schema(
            learning_effect_schema(
                context=context,
                capability_choice=handles.capability_choice,
            )
        )
    )
    effect = {
        "decision": "no_candidate",
        "reason": "Preserve the bounded account.",
        "capability_review": {
            "disposition": "retained",
            "reason": "Scoped operating judgment.",
            "observations": [{"entry_version_id": issued["entry_version_id"]}],
            "capabilities": ["C999"],
        },
    }
    assert list(validator.iter_errors(effect)), "Unknown C choices must not be offered as legal"
    # An actually issued but stale candidate is also ineligible, unlike a semantic
    # decision to retain the exact current active record.
    effect["capability_review"]["capabilities"] = ["C2"]
    assert list(validator.iter_errors(effect))
    effect["capability_review"]["capabilities"] = ["C1"]
    assert bool(list(validator.iter_errors(effect))) is needs_review
    if needs_review:
        effect["capability_review"].update(disposition="not_supported", capabilities=[])
    validator.validate(effect)
    saved = deepcopy(effect)
    output, issues = decode_learning_effect({"result": handles.decode(effect)}, context)
    assert not issues and output is not None and effect == saved
    assert output.capability_review.reason == "Scoped operating judgment."
    # not_supported may never smuggle a retained choice even when that record is fresh.
    effect["capability_review"].update(disposition="not_supported", capabilities=["C1"])
    assert list(validator.iter_errors(effect))
