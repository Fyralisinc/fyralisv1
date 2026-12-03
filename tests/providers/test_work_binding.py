import json

from fyralis.execution.preparation_contracts import (
    BindingRequest,
    PreparationCommand,
    PreparationFeedback,
    PreparationInputs,
    PreparationSlot,
)
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel


def test_real_binding_adapter_discloses_selected_schema_and_decodes_literal_values():
    inputs = PreparationInputs(
        slots=(PreparationSlot(key="batch_limit", type="integer"),), values={}
    )
    request = BindingRequest(
        command=PreparationCommand(
            command_id="bind",
            instruction="Check three batches",
            outcome="Check batches",
            context={"kind": "ask", "question_run_id": "bind"},
        ),
        inputs=inputs,
        feedback=PreparationFeedback(
            status="needs_clarification", message="Specify batch_limit", inputs=inputs
        ),
    )

    class Captured:
        def _run_structured_stage(self, **kwargs):
            prompt = kwargs["prompt"]
            assert "Check three batches" in prompt and '"batch_limit"' in prompt
            assert kwargs["stage_slug"] == "workflow-binding"
            assert "permissions" in prompt
            return json.dumps(
                {
                    "status": "ready",
                    "values_json": '{"batch_limit":3}',
                    "replaced_keys": [],
                    "explanation": "Three was explicit.",
                    "question": None,
                }
            )

    model = CodexWorkflowAuthoringModel.__new__(CodexWorkflowAuthoringModel)
    model.provider = Captured()
    result = model.bind(request)
    assert result.values == {"batch_limit": 3} and result.status == "ready"
