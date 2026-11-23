"""Known retirement is an assessable fact, not permission to use older active knowledge."""

import pytest

from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop.capabilities import CapabilityReference, CapabilityView
from fyralis.semantic_loop.capability_inquiries import (
    CapabilityNeed,
    CapabilityRequestAssessment,
    validate_capability_need_result,
)
from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput
from tests.capabilities.test_core import STATEMENTS, apply, create, observation
from tests.support.providers_learning_material import request_with_entries


def context():
    (record,) = apply((create(),))
    retired = record.model_copy(update={"version": 2, "status": "retired"})
    first = CapabilityReference(capability_id=record.capability_id, version=1)
    last = CapabilityReference(capability_id=record.capability_id, version=2)
    ctx = request_with_entries()
    entry = (
        ctx.trajectories[0]
        .entries[0]
        .model_copy(update={"entry_version_id": "s1", "statement": STATEMENTS["s1"]})
    )
    return (
        ctx.model_copy(
            update={
                "target_entry_version_id": None,
                "active_synthesized_entries": (),
                "working_explanation": "The latest issued capability is retired; work is blocked.",
                "capability_need": CapabilityNeed(
                    capability=first,
                    requested_outcome="Provide the requested deployment",
                    materiality="A commitment needs a current bounded provider capability.",
                ),
                "capability_context": (
                    CapabilityView(record=record),
                    CapabilityView(record=retired),
                ),
                "trajectories": (ctx.trajectories[0].model_copy(update={"entries": (entry,)}),),
            }
        ),
        first,
        last,
    )


def result(reference, status):
    return LearningHypothesisOutput(
        decision="no_candidate",
        reason="Retain a request assessment, not a scientific rule.",
        request_assessment=CapabilityRequestAssessment(
            capability=reference,
            status=status,
            summary="The issued latest capability is retired.",
            observations=(observation(),),
        ),
    )


def test_latest_issued_retirement_cannot_fall_back_to_an_older_active_version():
    ctx, first, last = context()
    assert ctx.capability_need.assessment_target(ctx.capability_context) == last
    for status in ("supported", "conditional", "blocked", "unknown"):
        with pytest.raises(ValueError, match="latest issued capability version"):
            validate_capability_need_result(ctx, result(first, status))
    for status in ("supported", "conditional"):
        with pytest.raises(ValueError, match="retired capability"):
            validate_capability_need_result(ctx, result(last, status))
    validate_capability_need_result(ctx, result(last, "blocked"))
    validate_capability_need_result(ctx, result(last, "unknown"))


def test_native_host_binding_corrects_to_latest_retired_target_without_changing_saved_context():
    ctx, _, last = context()
    before = ctx.model_dump_json()
    effect = {
        "decision": "no_candidate",
        "reason": "The latest issued capability was retired.",
        "request_assessment": {
            "status": "supported",
            "summary": "Prospective work is supported.",
            "observations": [observation().model_dump(mode="json")],
        },
    }
    assert "request_assessment" in learning_effect_schema(context=ctx)["anyOf"][0]["properties"]
    output, issues = decode_learning_effect({"result": effect}, ctx)
    assert output is None and "retired capability" in issues[0]["message"]
    effect["request_assessment"].update(
        status="blocked", summary="The latest issued capability is retired; no commitment follows."
    )
    output, issues = decode_learning_effect({"result": effect}, ctx)
    assert not issues and output.request_assessment.capability == last
    validate_capability_need_result(ctx, output)
    assert ctx.model_dump_json() == before


def test_retirement_assessment_keeps_ordinary_exact_support_controls():
    ctx, _, last = context()
    good = result(last, "blocked")
    bad = good.model_copy(
        update={
            "request_assessment": good.request_assessment.model_copy(
                update={
                    "observations": (observation().model_copy(update={"quote": "not in State"}),)
                }
            )
        }
    )
    with pytest.raises(ValueError, match="exact issued State quotes"):
        validate_capability_need_result(ctx, bad)
    validate_capability_need_result(ctx, good)


def test_need_pinned_to_retired_version_cannot_assess_an_older_only_issued_view():
    ctx, _, last = context()
    pinned = ctx.capability_need.model_copy(update={"capability": last})
    with pytest.raises(ValueError, match="Read the requested capability"):
        pinned.assessment_target(ctx.capability_context[:1])
