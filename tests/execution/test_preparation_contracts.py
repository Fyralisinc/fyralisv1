"""Closed preparation data and retained binding bytes, independent of company fixtures."""

import json

import pytest
from pydantic import ValidationError

from fyralis.app.capability_execution import CapabilityExecutionBinding, CapabilityExecutionService
from fyralis.connectors.operations.local_formats import TableRead
from fyralis.connectors.operations.repository import RepositoryState
from fyralis.execution import (
    LiteralValue,
    PreparationSlot,
    QualifiedStep,
    SlotArgument,
    bound_step_key,
)
from fyralis.tools.artifacts import ArtifactOutput
from tests.tools.test_dispatch import REF


def test_legacy_binding_codec_keeps_exact_stored_bytes_and_requires_new_marker():
    raw = (
        '{"capability":{"capability_id":"legacy","version":1},"version":1,'
        '"step_tools":[{"step_key":"read","tool":{"tool_id":"jira.read","version":1}}],'
        '"demonstrations":["original-demo"]}'
    )
    binding = CapabilityExecutionBinding.model_validate_json(raw)
    assert binding.model_dump_json() == raw
    with pytest.raises(ValidationError, match="format_version"):
        CapabilityExecutionBinding.model_validate_json(
            json.dumps(
                {
                    **json.loads(raw),
                    "demonstration_bases": [
                        {
                            "root_evidence_id": "original-demo",
                            "correction_evidence_ids": [],
                            "correction_digest": "a" * 64,
                        }
                    ],
                }
            )
        )


def test_qualified_steps_do_not_collide_and_literal_policy_is_closed_data():
    first = QualifiedStep(capability_id="orders", capability_version=1, local_step_key="verify")
    second = first.model_copy(update={"capability_id": "receipts"})
    assert bound_step_key(first) != bound_step_key(second)
    assert bound_step_key(first) == bound_step_key(first)
    policy = SlotArgument(
        target_step=bound_step_key(first),
        target_tool=REF,
        argument_pointer="/overdue_only",
        source=LiteralValue(value=True),
    )
    assert policy.model_dump(mode="json")["source"] == {"kind": "literal", "value": True}
    with pytest.raises(ValidationError):
        PreparationSlot(key="number", type="decimal", minimum="NaN")


def test_preparation_guidance_round_trips_without_changing_absent_description_bytes():
    from fyralis.execution.preparation_contracts import PreparationFeedback, PreparationInputs

    legacy = PreparationSlot(key="scope", type="string").model_dump_json()
    assert legacy == (
        '{"key":"scope","type":"string","required":true,"reference_kind":null,'
        '"many":false,"max_items":64,"max_length":4000,"minimum":null,"maximum":null}'
    )
    slot = PreparationSlot(
        key="source_scope",
        description="Original company records to inspect for this case.",
        type="reference",
        reference_kind="resource",
        many=True,
        max_items=2,
    )
    feedback = PreparationFeedback(
        status="needs_clarification",
        message="Choose the current source",
        inputs=PreparationInputs(slots=(slot,)),
    )
    emitted = feedback.model_dump(mode="json")
    decoded = PreparationFeedback.model_validate_json(json.dumps(emitted))
    assert decoded.inputs is not None
    assert decoded.inputs.slots[0] == slot
    assert emitted["inputs"]["slots"][0]["description"] == slot.description
    assert emitted["inputs"]["slots"][0]["reference_kind"] == "resource"
    assert emitted["inputs"]["slots"][0]["max_items"] == 2
    assert PreparationSlot.model_validate_json(legacy).model_dump_json() == legacy


def test_declared_reference_guidance_supports_native_name_correction_and_currentness():
    from types import SimpleNamespace

    from fyralis.execution.grounding import CompanyReferenceCandidate, GroundedReference
    from fyralis.execution.preparation import (
        NativeSlotResolver,
        ParameterizedWorkPreparer,
        PreparationRecipe,
    )
    from fyralis.execution.preparation_contracts import (
        CompletionCheckTemplate,
        PreparationCommand,
        PreparationFeedback,
        PreparationTemplate,
        ResourceSelector,
    )
    from fyralis.foundation import AccessLabel
    from tests.tools.test_dispatch import P

    current = {"allowed": True}
    reference = GroundedReference(
        key="resource",
        connection_id="audit",
        native_kind="resource",
        native_id="original-1",
        source_reference="evidence:original-1",
        source_version="v1",
        access=AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset()),
    )
    resolver = NativeSlotResolver(
        candidates=lambda p: (
            CompanyReferenceCandidate(reference=reference, aliases=("Original orders",)),
        ),
        current=lambda p, r: current["allowed"],
    )
    preparer = ParameterizedWorkPreparer.__new__(ParameterizedWorkPreparer)
    preparer.resolve_reference = resolver
    preparer.reference_authorized = lambda p, r: current["allowed"]
    preparer.reference_current = lambda p, r: current["allowed"]
    template = PreparationTemplate(
        slots=(
            PreparationSlot(
                key="delivery_locations",
                description="Original records to inspect.",
                type="reference",
                reference_kind="resource",
                many=True,
                max_items=2,
            ),
            PreparationSlot(key="sample_limit", type="integer", minimum="1", maximum="5"),
        ),
        resources=(ResourceSelector(slot="delivery_locations"),),
        checks=(
            CompletionCheckTemplate(
                key="read",
                description="Read the selected original",
                tool=REF,
                pointer="/read",
                expected=LiteralValue(value=True),
            ),
        ),
    )
    command = PreparationCommand(
        command_id="guidance",
        instruction="Inspect the named original",
        outcome="Read current source records",
        context={"kind": "ask", "question_run_id": "guidance"},
        values={"delivery_locations": ["unrecognized"], "sample_limit": 3},
    )
    preparer.admission = SimpleNamespace(recover_command=lambda p, c: None)
    preparer.recipe = lambda p, c: PreparationRecipe(template=template)
    preparer.authority = lambda p, c: SimpleNamespace()
    rejected = preparer.prepare_command_request(P, command)
    assert isinstance(rejected, PreparationFeedback)
    assert rejected.alternatives == ("Original orders",)
    assert rejected.inputs.slots[0].description == "Original records to inspect."
    bounded = command.model_copy(
        update={"values": {"delivery_locations": ["Original orders"], "sample_limit": 6}}
    )
    rejected_bound = preparer._values(P, bounded, template, {})
    assert isinstance(rejected_bound, PreparationFeedback) and rejected_bound.slot == "sample_limit"
    corrected = bounded.model_copy(update={"values": {**bounded.values, "sample_limit": 3}})
    values, refs = preparer._values(P, corrected, template, {})
    assert values["sample_limit"] == 3 and refs[0].native_id == "original-1"
    exact = {"native_id": "original-1", "connection_id": "audit", "reference_kind": "resource"}
    named = corrected.model_copy(
        update={"values": {**corrected.values, "delivery_locations": [exact]}},
    )
    assert preparer._values(P, named, template, {})[1][0].connection_id == "audit"
    for wrong in ({"connection_id": "another"}, {"reference_kind": "other"}, {"access": "all"}):
        wrong_reference = named.model_copy(
            update={"values": {**named.values, "delivery_locations": [{**exact, **wrong}]}},
        )
        assert isinstance(preparer._values(P, wrong_reference, template, {}), PreparationFeedback)
    current["allowed"] = False
    for candidate in (corrected, named):
        assert isinstance(preparer._values(P, candidate, template, {}), PreparationFeedback)
    current["allowed"] = True
    assert preparer._values(P, corrected, template, {})[1][0].native_id == "original-1"


def test_handoff_schema_checks_real_artifact_shape_not_only_object_type():
    output, argument = ArtifactOutput.model_json_schema(), TableRead.model_json_schema()
    source = CapabilityExecutionService._schema_at(output, "/artifacts/0")
    target = CapabilityExecutionService._schema_at(argument, "/source")
    assert CapabilityExecutionService._schema_compatible(source, target, output, argument)
    wrong = RepositoryState.model_json_schema()
    assert not CapabilityExecutionService._schema_compatible(wrong, target, wrong, argument)


def test_draft_step_codec_is_distinct_and_legacy_bytes_stay_exact():
    from pydantic import TypeAdapter

    from fyralis.execution.preparation_contracts import BoundStep, DraftBoundStep, WorkStepBinding

    legacy = BoundStep(
        capability_id="cap",
        capability_version=1,
        local_step_key="read",
        key="canonical",
        tools=(REF,),
    )
    raw = legacy.model_dump_json()
    assert TypeAdapter(WorkStepBinding).validate_json(raw).model_dump_json() == raw
    draft = DraftBoundStep(
        local_step_key="read",
        draft_evidence_id="proposal",
        draft_digest="a" * 64,
        key="draft-step",
        tools=(REF,),
    )
    assert isinstance(
        TypeAdapter(WorkStepBinding).validate_json(draft.model_dump_json()), DraftBoundStep
    )
    with pytest.raises(ValidationError):
        BoundStep.model_validate_json(draft.model_dump_json())
    with pytest.raises(ValidationError):
        DraftBoundStep.model_validate_json(raw)
