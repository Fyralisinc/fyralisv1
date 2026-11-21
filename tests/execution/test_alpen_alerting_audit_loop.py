"""One current native incident loop includes proposal, correction and exact approval."""

import json
from unittest.mock import patch

from fyralis.execution import WorkDecision
from fyralis.execution.workflow_authoring import WorkflowDraft, WorkflowStep
from fyralis.tools import ToolInvocation, canonical_json
from tests.execution.test_alpen_alerting_goal import (
    test_unsuccessful_patch_approval_restart_repair_and_goal_closure as native_journey,
)
from tests.support import alpen_alerting as case


class AuditedController(case.NativeController):
    def __init__(self, world):
        super().__init__(world)
        self.bad_plans = set()

    def propose(self, request):
        value = super().propose(request)
        draft = value.draft
        inspect, apply, verify = draft.method.steps
        method = draft.method.model_copy(
            update={
                "steps": (
                    inspect,
                    WorkflowStep(
                        key="prepare",
                        action="Prepare exact reviewable fragments without a write.",
                        tools=(case.PREPARE,),
                        depends_on=(inspect.key,),
                    ),
                    apply.model_copy(update={"depends_on": ("prepare",)}),
                    verify,
                )
            }
        )
        changed = draft.model_copy(update={"digest": "", "method": method})
        return value.model_copy(
            update={"draft": WorkflowDraft.model_validate_json(changed.model_dump_json())}
        )

    def next(self, context):
        frame = context.frame
        if not frame.plan_history:
            value = super().next(context)
            if frame.request.command_id not in self.bad_plans:
                self.bad_plans.add(frame.request.command_id)
                steps = tuple(
                    s.model_copy(update={"key": "alias-" + str(i), "depends_on": ()})
                    for i, s in enumerate(value.plan.steps)
                )
                return value.model_copy(
                    update={"plan": value.plan.model_copy(update={"steps": steps})}
                )
            assert frame.request.step_bindings[0].key in frame.messages[-1]
            return value
        read = next(
            (r for r in frame.results if r.tool == case.READ and r.status == "completed"), None
        )
        prepared = next(
            (r for r in frame.results if r.tool == case.PREPARE and r.status == "completed"), None
        )
        if read is not None and prepared is None:
            step = next(s for s in frame.request.step_bindings if case.PREPARE in s.tools)
            args = case.Patch(
                resource_id="company-files",
                work_id=frame.request.command_id,
                source_revision=json.loads(read.data_json)["source_revision"],
                edits=case.reference_edits(self.world.assets, second=bool(self.world.effects())),
            )
            return WorkDecision(
                kind="invoke",
                step_key=step.key,
                invocation=ToolInvocation(
                    command_id="prepare-" + step.key,
                    tool=case.PREPARE,
                    arguments_json=args.model_dump_json(),
                ),
            )
        if prepared is not None and not any(
            r.tool == case.PATCH and r.status == "completed" for r in frame.results
        ):
            step = next(s for s in frame.request.step_bindings if case.PATCH in s.tools)
            return WorkDecision(
                kind="invoke",
                step_key=step.key,
                invocation=ToolInvocation(
                    command_id="apply-" + step.key,
                    tool=case.PATCH,
                    arguments_json=canonical_json(json.loads(prepared.data_json)["patch"]),
                ),
            )
        return super().next(context)


def test_current_native_alpen_loop_corrects_alias_prepares_approves_repairs_and_closes(
    connection_factory, tmp_path, tenant
):
    with patch.object(case, "NativeController", AuditedController):
        native_journey(connection_factory, tmp_path, tenant)
