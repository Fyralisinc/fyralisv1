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


def test_work_issues_a_satisfiable_exact_jira_readback_with_host_owned_arguments():
    from jsonschema import Draft202012Validator

    from fyralis.connectors.operations.company import JiraCommentsReadInput
    from fyralis.execution.context import build_work_context
    from fyralis.execution.contracts import CompletionCheck, WorkPlan, WorkPlanStep
    from fyralis.execution.preparation_contracts import ArgumentHandoff, BoundStep
    from fyralis.providers.work import _work_schema
    from fyralis.tools import ToolDescription, ToolRef
    from tests.execution.test_runner import frame

    post = ToolRef(tool_id="jira.comment.publish_once", version=1)
    read = ToolRef(tool_id="jira.comments.read", version=1)
    fixture = frame(
        tools=(post, read),
        checks=(
            CompletionCheck(
                key="verified",
                description="Exact readback",
                tool=read,
                pointer="/verified",
                equals_json="true",
            ),
        ),
        step_bindings=tuple(
            BoundStep(
                key=name,
                local_step_key=name,
                capability_id="material-review",
                capability_version=1,
                tools=(tool,),
            )
            for name, tool in (("publish", post), ("readback", read))
        ),
        handoffs=tuple(
            ArgumentHandoff(
                source_step="publish",
                target_step="readback",
                source_tool=post,
                target_tool=read,
                output_pointer=source,
                argument_pointer=target,
            )
            for source, target in (("/native_id", "/comment_id"), ("/text", "/expected_text"))
        ),
    )
    fixture = fixture.model_copy(
        update={
            "plan_history": (
                WorkPlan(
                    version=1,
                    reason="Use the recorded review and publication.",
                    completion_keys=tuple(c.key for c in fixture.request.checks),
                    steps=(
                        WorkPlanStep(key="publish", action="Publish the note."),
                        WorkPlanStep(
                            key="readback",
                            action="Read the exact comment.",
                            depends_on=("publish",),
                        ),
                    ),
                ),
            )
        }
    )
    context = build_work_context(
        frame=fixture,
        tools=(
            ToolDescription(
                tool=read,
                description="Read the exact Jira comment",
                effect="read",
                connection_id="jira",
                input_schema_json=json.dumps(JiraCommentsReadInput.model_json_schema()),
                output_schema_json="{}",
            ),
        ),
    ).model_copy(update={"qualified_handoffs": ((post, "publish", "confirmed-post"),)})
    schema = _work_schema(context)
    exact = {
        "decision": {
            "kind": "invoke",
            "step_key": "readback",
            "correction": None,
            "invocation": {
                "tool": "jira.comments.read@1",
                "arguments": {
                    "resource_id": "100",
                    "start_at": 0,
                },
            },
            "handoff_sources": {
                "/comment_id": "confirmed-post",
                "/expected_text": "confirmed-post",
            },
        },
    }
    assert Draft202012Validator(schema).is_valid(exact)
    exact["decision"]["invocation"]["arguments"]["comment_id"] = "800"
    assert not Draft202012Validator(schema).is_valid(exact)
