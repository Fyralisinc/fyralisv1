"""A fourth data-authored procedure using the installed bounded builder and native work."""

import json
from typing import Any

from fyralis.app.capability_execution import StepTool
from fyralis.execution import (
    ArgumentHandoff,
    CompletionCheckTemplate,
    InvocationInputReference,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    SlotArgument,
    SlotValue,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
)
from fyralis.semantic_loop.capabilities import CapabilityDefinition, CapabilityStep
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import (
    ColumnRule,
    ComparisonRule,
    TabularFixture,
    TabularFunction,
    ToolInvocation,
    ToolRef,
    canonical_json,
)
from tests.support.modular_company_seed import SeedAbility

PROFILE = "fixture:exact-tabular-comparison:v1"
LEFT_ID, RIGHT_ID = "comparison-left.csv", "comparison-right.csv"


def tool(name):
    return ToolRef(tool_id=name, version=1)


HEAD, WRITE, QUALIFY, CONTROL, INVOKE, VERIFY = map(
    tool,
    (
        "artifact.head",
        "artifact.write_text",
        "qualified.qualify",
        "qualified.control",
        "qualified.invoke",
        "qualified.verify",
    ),
)


def function(operation="equal"):
    return TabularFunction(
        columns=(
            ColumnRule(slot="left", source="id", target="id"),
            ColumnRule(slot="right", source="id", target="id"),
            ColumnRule(slot="left", source="value", target="value", kind="decimal"),
            ColumnRule(slot="right", source="actual", target="actual", kind="decimal"),
        ),
        join_keys=("id",),
        comparisons=(ComparisonRule(left="value", right="actual", operation=operation),),
    )


def building_profiles():
    return {
        PROFILE: (
            TabularFixture(
                [{"id": "a", "value": "1.10"}], [{"id": "a", "actual": "1.1"}], "consistent"
            ),
            TabularFixture([{"id": "b", "value": "2"}], [{"id": "b", "actual": "1"}], "mismatch"),
            TabularFixture([{"id": "c", "value": ""}], [{"id": "c", "actual": "1"}], "unknown"),
        )
    }


def builder_seed_ability():
    support = LearningObservation(
        entry_version_id="fixture:replaced-by-native-source", quote="fixture"
    )
    actions = (
        ("left", "Read the exact left comparison input", HEAD),
        ("right", "Read the exact right comparison input", HEAD),
        ("candidate", "Write a bounded typed comparison function", WRITE),
        ("qualify", "Qualify it against the independently installed fixture profile", QUALIFY),
        ("activate", "Activate only the exact independently qualified function", CONTROL),
        ("invoke", "Invoke it on current inputs and read its actual comparison result", INVOKE),
        ("verify", "Verify the saved comparison against current qualified inputs", VERIFY),
    )
    definition = CapabilityDefinition(
        name="Build comparison tool",
        outcome="Build, qualify, activate and execute an exact local comparison tool.",
        conditions=("Current input artifacts and explicit host-installed qualification profile.",),
        exclusions=("No arbitrary code, shell, external API, loops, imports or new grants.",),
        steps=tuple(
            CapabilityStep(key=key, action=action, role="Company preparer", support=(support,))
            for key, action, _ in actions
        ),
    )
    scope = ResourceSelector(slot="workspace")

    def handoff(source, target, source_tool, target_tool, out, argument):
        return ArgumentHandoff(
            source_step=source,
            target_step=target,
            source_tool=source_tool,
            target_tool=target_tool,
            output_pointer=out,
            argument_pointer=argument,
        )

    template = PreparationTemplate(
        slots=(PreparationSlot(key="workspace", type="reference", reference_kind="workspace"),),
        resources=(scope,),
        checks=(
            CompletionCheckTemplate(
                key="qualified_comparison",
                description="Current qualified comparison completed on the exact inputs",
                tool=VERIFY,
                pointer="/valid",
                expected=LiteralValue(value=True),
                resources=(scope,),
                dependencies=(scope,),
            ),
        ),
        handoffs=(
            handoff("left", "invoke", HEAD, INVOKE, "/artifacts/0", "/left"),
            handoff("right", "invoke", HEAD, INVOKE, "/artifacts/0", "/right"),
            handoff("candidate", "qualify", WRITE, QUALIFY, "/artifacts/0", "/candidate"),
            handoff(
                "qualify", "activate", QUALIFY, CONTROL, "/qualification_id", "/qualification_id"
            ),
            handoff(
                "qualify", "activate", QUALIFY, CONTROL, "/lifecycle_revision", "/expected_revision"
            ),
            handoff(
                "activate", "invoke", CONTROL, INVOKE, "/qualification_id", "/qualification_id"
            ),
            handoff(
                "activate",
                "verify",
                CONTROL,
                VERIFY,
                "/qualification_id",
                "/request/qualification_id",
            ),
            handoff("left", "verify", HEAD, VERIFY, "/artifacts/0", "/request/left"),
            handoff("right", "verify", HEAD, VERIFY, "/artifacts/0", "/request/right"),
            handoff("invoke", "verify", INVOKE, VERIFY, "/artifacts/0", "/report"),
        ),
        slot_arguments=(
            *tuple(
                SlotArgument(
                    target_step=key,
                    target_tool=ref,
                    argument_pointer="/resource_id",
                    source=SlotValue(slot="workspace", field="native_id"),
                )
                for key, ref in (
                    ("left", HEAD),
                    ("right", HEAD),
                    ("candidate", WRITE),
                    ("activate", CONTROL),
                    ("invoke", INVOKE),
                )
            ),
            SlotArgument(
                target_step="verify",
                target_tool=VERIFY,
                argument_pointer="/request/resource_id",
                source=SlotValue(slot="workspace", field="native_id"),
            ),
            SlotArgument(
                target_step="qualify",
                target_tool=QUALIFY,
                argument_pointer="/profile_id",
                source=LiteralValue(value=PROFILE),
            ),
            SlotArgument(
                target_step="activate",
                target_tool=CONTROL,
                argument_pointer="/action",
                source=LiteralValue(value="activate"),
            ),
        ),
    )
    return SeedAbility(
        key="build_comparison",
        definition=definition,
        preparation=template,
        step_tools=tuple(StepTool(step_key=key, tool=ref) for key, _, ref in actions),
        source_text=(
            "The preparer builds a typed data-only table comparison and qualifies its exact digest "
            "against a separate three-case profile. They explicitly correct a failed "
            "mapping, activate the function and invoke it on two current file artifacts. "
            "Qualification does not issue any additional authority."
        ),
    )


class AuthoredBuildingModel:
    def __init__(self, base):
        self.base, self.now, self.calls = base, base.now, base.calls

    @property
    def procedures(self):
        return self.base.procedures

    def install(self, seeded, abilities):
        self.base.install(seeded, abilities)

    def next(self, context):
        frame = context.frame
        ability = self.base.procedures[frame.request.capability_id]
        if ability.key != "build_comparison":
            return self.base.next(context)
        self.calls.append((frame.request.command_id, frame.model_calls))
        steps = {s.local_step_key: s for s in frame.request.step_bindings}
        plan = frame.plan_history[-1] if frame.plan_history else None
        failed = [
            i
            for i, r in enumerate(frame.results)
            if r.tool == QUALIFY and r.feedback and r.feedback.code == "qualification_failed"
        ]
        correction_planned = any(
            "Correct the failed comparison" in p.reason for p in frame.plan_history
        )
        if plan is None or frame.plan_needs_revision or (failed and not correction_planned):
            previous = None
            selected = []
            for step in frame.request.step_bindings:
                selected.append(
                    WorkPlanStep(
                        key=step.key,
                        action=next(
                            s.action
                            for s in ability.definition.steps
                            if s.key == step.local_step_key
                        ),
                        depends_on=(previous,) if previous else (),
                    )
                )
                previous = step.key
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=plan.version + 1 if plan else 1,
                    reason="Correct the failed comparison mapping and qualify the exact bytes."
                    if failed
                    else "Build, qualify and activate the bounded function, then inspect it.",
                    steps=tuple(selected),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[r.command_id]: r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        }
        corrected = any(
            i > max(failed, default=-1) and r.status == "completed" and r.tool == WRITE
            for i, r in enumerate(frame.results)
        )
        pending = (
            steps["candidate"]
            if failed and not corrected
            else next((s for s in frame.request.step_bindings if s.key not in valid), None)
        )
        if pending is None:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        local, ref = pending.local_step_key, pending.tools[0]
        workspace = next(iter(frame.request.resource_ids))
        args: dict[str, Any]
        if local in {"left", "right"}:
            args = {
                "resource_id": workspace,
                "artifact_id": LEFT_ID if local == "left" else RIGHT_ID,
            }
        elif local == "candidate":
            previous = [
                a["logical_revision"]
                for r in frame.results
                if r.tool == WRITE and r.data_json
                for a in json.loads(r.data_json).get("artifacts", ())
            ]
            args = {
                "resource_id": workspace,
                "artifact_id": frame.request.command_id + ":function",
                "text": function("equal" if failed else "greater_or_equal").model_dump_json(),
                "media_type": "application/json",
                "expected_revision": max(previous) if previous else None,
            }
        elif local == "qualify":
            args = {"candidate": {}, "profile_id": PROFILE}
        elif local == "activate":
            args = {
                "resource_id": workspace,
                "qualification_id": "",
                "expected_revision": 1,
                "action": "activate",
            }
        elif local == "invoke":
            args = {
                "resource_id": workspace,
                "qualification_id": "",
                "left": {},
                "right": {},
                "output_id": frame.request.command_id + ":comparison",
            }
        else:
            args = {
                "request": {
                    "resource_id": workspace,
                    "qualification_id": "",
                    "left": {},
                    "right": {},
                    "output_id": frame.request.command_id + ":comparison",
                },
                "report": {},
            }
        for constraint in frame.request.argument_constraints:
            if constraint.step_key == pending.key and constraint.tool == ref:
                self.base._set(args, constraint.pointer, json.loads(constraint.equals_json))
        references = tuple(
            InvocationInputReference(
                target_pointer=h.argument_pointer,
                source_command_id=valid[h.source_step].command_id,
                output_pointer=h.output_pointer,
            )
            for h in frame.request.handoffs
            if h.target_step == pending.key and h.target_tool == ref
        )
        return WorkDecision(
            kind="invoke",
            step_key=pending.key,
            input_references=references,
            invocation=ToolInvocation(
                command_id=f"{frame.request.command_id}:build:{frame.tool_calls}",
                tool=ref,
                arguments_json=canonical_json(args),
            ),
        )


def wrap_model(base):
    return AuthoredBuildingModel(base)
