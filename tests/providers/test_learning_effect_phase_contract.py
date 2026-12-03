"""Current phase owns bookkeeping without replacing semantic capability judgment."""

import json
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop.capabilities import CapabilityReference, CapabilityReview, CapabilityView
from tests.capabilities.test_core import apply, create
from tests.support.providers_learning_material import request_with_entries


def _context(*, published=True):
    (record,) = apply((create(),))
    reference = CapabilityReference(capability_id=record.capability_id, version=record.version)
    context = request_with_entries()
    first = (
        context.trajectories[0]
        .entries[0]
        .model_copy(update={"statement": "First deployment completed."})
    )
    return context.model_copy(
        update={
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
            "trajectories": (context.trajectories[0].model_copy(update={"entries": (first,)}),),
            "working_explanation": "One reported deployment does not establish reliability.",
            "capability_review_required": True,
            "capability_context": (CapabilityView(record=record),),
            "capability_writes": (reference,) if published else (),
        }
    )


@pytest.mark.parametrize(
    "review",
    [
        {"status": "retained", "reason": "Old shape."},
        {"disposition": "retained", "reason": "New suitability judgment."},
        None,
    ],
)
def test_postpublication_explicit_review_requires_precise_correction_then_canonical_receipt(review):
    context = _context()
    effect = {
        "decision": "no_candidate",
        "reason": "Keep the bounded account.",
        "capability_review": review,
    }
    original = deepcopy(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert issues == [
        {
            "path": "/result/capability_review",
            "code": "committed_capability_review_is_host_owned",
            "message": "Remove capability_review and resubmit the unchanged research effect. "
            "The host binds the exact committed publication receipt. To change capability "
            "meaning or suitability, use publish_learning_capabilities before finalizing.",
        }
    ]
    assert effect == original
    assert all(
        "capability_review" not in b["properties"]
        for b in learning_effect_schema(context=context)["anyOf"]
    )
    effect.pop("capability_review")
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert not issues and output is not None
    assert output.capability_review == CapabilityReview.from_committed(
        context.capability_writes, context.capability_context
    )
    assert output.capability_review.disposition == "published"
    assert output.reason == original["reason"]
    assert context.working_explanation == "One reported deployment does not establish reliability."


@pytest.mark.parametrize("disposition", ["retained", "not_supported"])
def test_prepublication_review_preserves_authored_operating_judgment(disposition):
    context = _context(published=False)
    handles = LearningHandles()
    issued = handles.issue(
        {
            "capabilities": [v.model_dump(mode="json") for v in context.capability_context],
            "entry_version_id": "entry-0",
        }
    )
    review = {
        "disposition": disposition,
        "reason": "Explicitly selected operating judgment and limits.",
        "observations": [{"entry_version_id": issued["entry_version_id"]}],
    }
    if disposition == "retained":
        review["capabilities"] = list(issued["capability_choices"])
    effect = {
        "decision": "no_candidate",
        "reason": "Keep the bounded account.",
        "capability_review": review,
    }
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": handles.decode(effect)}, context)
    assert not issues and output is not None
    assert output.capability_review.disposition == disposition
    assert output.capability_review.reason == review["reason"]


def test_question_handles_are_stable_typed_and_never_change_source_text():
    handles = LearningHandles()
    source = {
        "seed_ids": ["background:seed:one", "background:seed:two"],
        "seed_id": "background:seed:two",
        "text": "background:seed:two Q1 Q2",
    }
    issued = handles.issue(source)
    assert issued == {"seed_ids": ["Q1", "Q2"], "seed_id": "Q2", "text": source["text"]}
    assert handles.issue(source) == issued
    assert handles.decode(issued) == source
    for bad in ("Q99", "S1", "background:seed:two"):
        with pytest.raises(ValueError, match="Unknown Q reference handle"):
            handles.decode({"seed_id": bad})


def test_new_claim_marker_and_empty_scaffolding_are_host_compiled_without_changing_science():
    from tests.providers.test_learning_effect_wire import _context as scientific_context
    from tests.providers.test_learning_effect_wire import _learned_effect

    context = scientific_context()
    effect = _learned_effect()
    effect["assessment"].pop("related_entry_version_ids")
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert not issues and output is not None
    assert output.assessment.claim_change == "new"
    assert output.assessment.related_entry_version_ids == ()
    assert output.proposal.capability is None
    assert output.assessment.cases[0].model_dump(mode="json") == effect["assessment"]["cases"][0]
    new_branch = next(
        branch
        for branch in learning_effect_schema(context=context)["anyOf"]
        if branch["properties"]["decision"]["enum"] == ["learned_belief"]
    )
    assert "claim_change" not in new_branch["properties"]["assessment"]["properties"]
    for marker in ("new", "retired", "strengthened"):
        effect["assessment"]["claim_change"] = marker
        rejected, issues = decode_learning_effect({"result": effect}, context)
        assert rejected is None
        assert any(issue["path"] == "/result/assessment/claim_change" for issue in issues)


@pytest.mark.parametrize("field", ["request_assessment", "human_question"])
def test_context_inapplicable_capability_request_fields_reject_in_schema_and_decoder(field):
    context = _context(published=False)
    effect = {"decision": "no_candidate", "reason": "No requested ability exists.", field: {}}
    assert not Draft202012Validator(learning_effect_schema(context=context)).is_valid(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert issues == [
        {"path": "/result/" + field, "message": "Field is inapplicable to this effect."}
    ]


def test_capability_reuse_references_only_encode_already_issued_choices():
    handles = LearningHandles()
    reference = {"capability_id": "fixed-capability", "version": 7}
    issued = handles.issue({"capabilities": [{"record": reference}]})
    choice = next(iter(issued["capability_choices"]))
    reuse = {"capability_references": [reference]}
    assert handles.issue(reuse) == {"capability_references": [choice]}
    assert handles.display(reuse) == {"capability_references": [choice]}
    assert handles.display({"capability_references": [choice]}) == {
        "capability_references": [choice]
    }
    assert handles.decode({"capability_references": [choice]}) == reuse
    with pytest.raises(ValueError, match="already-issued"):
        handles.issue({"capability_references": [{"capability_id": "foreign", "version": 7}]})
    with pytest.raises(ValueError, match="issued C reference"):
        handles.decode(reuse)
    with pytest.raises(ValueError, match="Unknown C reference"):
        handles.decode({"capability_references": ["C2"]})


def test_counterexample_implies_falsification_only_when_the_selected_role_requires_it():
    from tests.providers.test_learning_effect_wire import _context as scientific_context
    from tests.providers.test_learning_effect_wire import _learned_effect

    context = scientific_context()
    effect = _learned_effect()
    selected = effect["assessment"]["cases"][0]
    selected["counterexample"] = True
    selected.pop("falsification_test")
    original = deepcopy(effect)
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert not issues and output is not None
    assert output.assessment.cases[0].counterexample
    assert output.assessment.cases[0].falsification_test
    assert effect == original
    selected["falsification_test"] = False
    assert not Draft202012Validator(learning_effect_schema(context=context)).is_valid(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None and "explicit falsification test" in str(issues)
    selected.pop("falsification_test")
    selected["counterexample"] = False
    assert not Draft202012Validator(learning_effect_schema(context=context)).is_valid(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert any(issue["path"].endswith("/falsification_test") for issue in issues)


def test_requested_target_copy_rejects_then_host_binding_completes_without_changing_judgment():
    from fyralis.semantic_loop.capability_inquiries import CapabilityNeed

    context = _context(published=False).model_copy(update={"capability_review_required": False})
    record = context.capability_context[0].record
    reference = CapabilityReference(capability_id=record.capability_id, version=record.version)
    context = context.model_copy(
        update={
            "capability_need": CapabilityNeed(
                capability=reference,
                requested_outcome="Produce the scoped output.",
                materiality="This determines the requested work.",
            )
        }
    )
    assessment = {
        "capability": reference.model_dump(mode="json"),
        "status": "unknown",
        "summary": "The current work still needs confirmation.",
        "observations": [{"entry_version_id": "entry-0", "quote": "First deployment completed."}],
    }
    effect = {
        "decision": "no_candidate",
        "reason": "No additional claim.",
        "request_assessment": assessment,
    }
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert issues[0]["path"] == "/result/request_assessment/capability"
    assert issues[0]["code"] == "requested_capability_target_is_host_owned"
    assessment.pop("capability")
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert not issues and output is not None
    assert output.request_assessment.capability == reference
    assert output.request_assessment.status == "unknown"
    assert output.request_assessment.summary == assessment["summary"]


def test_internal_bound_question_scope_does_not_relax_any_other_handle_authority():
    handles = LearningHandles()
    handles.issue({"seed_id": "one", "entry_version_id": "observed"})
    payload = {"seed_id": "one", "nested": {"seed_ids": ["one", "Q1"]}, "entry_version_id": "S1"}
    decoded = handles.decode(payload, bound_seed_ids=("one",))
    assert decoded == {
        "seed_id": "one",
        "nested": {"seed_ids": ["one", "one"]},
        "entry_version_id": "observed",
    }
    with pytest.raises(ValueError, match="Unknown Q reference"):
        handles.decode(payload)
    with pytest.raises(ValueError, match="Unknown Q reference"):
        handles.decode({"seed_id": "foreign"}, bound_seed_ids=("one",))
    with pytest.raises(ValueError, match="Unknown S reference"):
        handles.decode({"seed_id": "one", "entry_version_id": "observed"}, bound_seed_ids=("one",))


def test_strict_admission_phase_feedback_matches_decoder_without_decoding_raw_handles():
    from fyralis.providers.learning_wire import learning_effect_phase_issues

    context = _context()
    raw = {
        "seed_id": "Q999",
        "explanation": "Preserve this separate account.",
        "result": {
            "decision": "no_candidate",
            "reason": "Keep the account.",
            "capability_review": {
                "status": "retained",
                "observations": [{"entry_version_id": "not-an-issued-handle"}],
            },
        },
    }
    original = deepcopy(raw)
    admission = learning_effect_phase_issues(raw, context)
    output, decoder = decode_learning_effect({"result": raw["result"]}, context)
    assert output is None and decoder == admission
    assert admission[0]["code"] == "committed_capability_review_is_host_owned"
    assert raw == original
    assert learning_effect_phase_issues({"result": {"unknown": True}}, context) == []


def test_component_choices_encode_current_native_strings_without_granting_unknown_versions():
    handles = LearningHandles()
    issued = handles.issue(
        {"capabilities": [{"record": {"capability_id": "bounded-child", "version": 3}}]}
    )
    choice = next(iter(issued["capability_choices"]))
    for payload, expected in (
        ({"component": {"capability_id": "new:child", "version": 1}}, "new:child"),
        ({"component": {"capability_id": "bounded-child", "version": 3}}, choice),
    ):
        encoded = handles.display(payload)
        assert encoded == {"component": expected}
        assert handles.decode(encoded) == payload
    unknown = handles.display({"component": {"capability_id": "bounded-child", "version": 4}})
    with pytest.raises(ValueError, match="Unknown C reference"):
        handles.decode(unknown)


def test_current_native_directions_do_not_request_host_owned_or_inapplicable_fields():
    from fyralis.providers.learning_wire import learning_effect_instructions

    new_context = _context(published=False)
    initial = learning_effect_instructions(exploratory=True)
    assert initial.startswith("NATIVE LEARNING EFFECTS — wire13")
    for instructions in (
        learning_effect_instructions(),
        learning_effect_instructions(context=new_context),
        learning_effect_instructions(context=_context()),
    ):
        assert "Classify the claim change as new" not in instructions
        assert "Use null capability" not in instructions
        assert "Empty arrays and null proposal fields" not in instructions
    for context in (new_context, _context()):
        instructions = learning_effect_instructions(context=context)
        assert "Every targeted result includes request_assessment" not in instructions
        assert "human_question can identify" not in instructions
    postpublication = learning_effect_instructions(context=_context())
    assert "omit capability_review" in postpublication
    assert "Otherwise retain exact issued" not in postpublication


def test_parent_only_record_issues_exact_component_choice_without_rewriting_its_body():
    from fyralis.semantic_loop.capabilities import CapabilityView

    child, parent = apply(
        (create(), create("parent", CapabilityReference(capability_id="new:micro", version=1)))
    )
    handles = LearningHandles()
    trusted = {"capabilities": [CapabilityView(record=parent).model_dump(mode="json")]}
    issued = handles.issue(trusted)
    child_reference = {"capability_id": child.capability_id, "version": child.version}
    child_choice = next(
        choice
        for choice, reference in issued["capability_choices"].items()
        if reference == child_reference
    )
    component = issued["capabilities"][0]["record"]["definition"]["steps"][0]["component"]
    assert component == child_reference
    CapabilityView.model_validate_json(json.dumps(issued["capabilities"][0]))
    assert handles.decode({"references": [child_choice]}) == {"references": [child_reference]}
    before = dict(issued["capability_choices"])
    rejected = handles.display({"component": {"capability_id": "not-issued", "version": 1}})
    with pytest.raises(ValueError, match="Unknown C reference"):
        handles.decode(rejected)
    assert handles.issue(trusted)["capability_choices"] == before
    assert "capability_choices" not in handles.issue(
        {
            "record": {
                "steps": [
                    {
                        "component": {"capability_id": "not-a-trusted-parent", "version": 1},
                    }
                ]
            }
        }
    )
