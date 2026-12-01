"""Whole observed-record selection is native bookkeeping; narrower clauses stay explicit."""

import copy

import pytest
from jsonschema import Draft202012Validator, ValidationError

from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop.scientific_learning import (
    LearningInvestigationContext,
    validate_learning_assessment_references,
)
from tests.providers.test_learning_effect_wire import _context


@pytest.mark.parametrize(
    "decision",
    [
        "investigation",
        "resolve_investigation",
        "reject_investigation",
        "reviewed_without_change",
    ],
)
def test_local_effect_whole_record_and_explicit_clause_have_identical_canonical_meaning(decision):
    context = _context(target=decision == "reviewed_without_change")
    if decision in {"resolve_investigation", "reject_investigation"}:
        context = context.model_copy(
            update={
                "investigation": LearningInvestigationContext(
                    investigation_id="inquiry",
                    question="Did the release wait?",
                    resolution_need="Read the observed result.",
                    focus_object_ids=("project",),
                )
            }
        )
    selected = {
        "decision": decision,
        "reason": "Retain the bounded observed record.",
        "observations": [{"entry_version_id": "entry-0"}],
    }
    if decision == "investigation":
        selected.update(
            next_needed="Read another actual release result.",
            novelty_reason="This declared remaining evidence is distinct.",
        )
    original = copy.deepcopy(selected)
    Draft202012Validator(learning_effect_schema(context=context)).validate(selected)
    compiled, issues = decode_learning_effect({"result": selected}, context)
    explicit = copy.deepcopy(selected)
    explicit["observations"][0]["quote"] = context.trajectories[0].entries[0].statement
    quoted, old_issues = decode_learning_effect({"result": explicit}, context)
    assert not issues and not old_issues and compiled == quoted
    assert selected == original
    validate_learning_assessment_references(context, compiled)


def test_missing_quote_does_not_bind_synthesized_or_unissued_records_and_corrects():
    context = _context()
    value = {
        "decision": "investigation",
        "reason": "An observed result needs follow-up.",
        "next_needed": "Read the next actual release.",
        "novelty_reason": "Distinct need.",
        "observations": [{"entry_version_id": "learned"}],
    }
    for identifier in ("learned", "not-issued"):
        value["observations"][0]["entry_version_id"] = identifier
        output, issues = decode_learning_effect({"result": value}, context)
        assert output is None and issues[0]["code"] == "unissued_observation_state"
        assert issues[0]["path"] == "/result/observations/0/entry_version_id"
    value["observations"][0]["entry_version_id"] = "entry-0"
    output, issues = decode_learning_effect({"result": value}, context)
    assert not issues and output is not None
    validate_learning_assessment_references(context, output)


def test_long_record_requires_explicit_clause_and_never_truncates():
    context = _context()
    history = context.trajectories[0]
    statement = "First release waited two days. " + "Other qualification. " * 150
    context = context.model_copy(
        update={
            "trajectories": (
                history.model_copy(
                    update={
                        "entries": (
                            history.entries[0].model_copy(update={"statement": statement}),
                        ),
                    }
                ),
            )
        }
    )
    value = {
        "decision": "investigation",
        "reason": "Retain the observed wait.",
        "observations": [{"entry_version_id": "entry-0"}],
        "next_needed": "Read a later outcome.",
        "novelty_reason": "Distinct need.",
    }
    output, issues = decode_learning_effect({"result": value}, context)
    assert output is None and issues[0]["code"] == "quote_required_for_long_observation"
    value["observations"][0]["quote"] = "First release waited two days."
    output, issues = decode_learning_effect({"result": value}, context)
    assert (
        not issues
        and output.assessment.cases[0].observations[0].quote == value["observations"][0]["quote"]
    )
    validate_learning_assessment_references(context, output)


def test_positive_scientific_cases_keep_their_explicit_quotation_contract():
    schema = learning_effect_schema(context=_context())
    scientific = next(
        b for b in schema["anyOf"] if b["properties"]["decision"]["enum"] == ["learned_belief"]
    )
    # This contract is distinct from local evidence selection; no default cases are invented.
    from tests.providers.test_learning_effect_wire import _learned_effect

    effect = _learned_effect()
    Draft202012Validator(scientific).validate(effect)
    effect["assessment"]["cases"][0]["observations"][0].pop("quote")
    with pytest.raises(ValidationError, match="quote") as rejected:
        Draft202012Validator(scientific).validate(effect)
    assert rejected.value.validator == "required"
