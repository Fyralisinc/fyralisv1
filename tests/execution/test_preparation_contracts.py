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

    legacy = BoundStep(capability_id="cap", capability_version=1, local_step_key="read",
                       key="canonical", tools=(REF,))
    raw = legacy.model_dump_json()
    assert TypeAdapter(WorkStepBinding).validate_json(raw).model_dump_json() == raw
    draft = DraftBoundStep(local_step_key="read", draft_evidence_id="proposal",
                           draft_digest="a" * 64, key="draft-step", tools=(REF,))
    assert isinstance(TypeAdapter(WorkStepBinding).validate_json(draft.model_dump_json()), DraftBoundStep)
    with pytest.raises(ValidationError):
        BoundStep.model_validate_json(draft.model_dump_json())
    with pytest.raises(ValidationError):
        DraftBoundStep.model_validate_json(raw)
