"""Generic authored G0 decisions over compiled requests. Forbidden in live lanes."""

import json

from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.contracts import InvocationInputReference
from fyralis.tools import ToolInvocation, canonical_json


def assign(root, pointer, value):
    parts = pointer.split("/")[1:]
    node = root
    for i, part in enumerate(parts):
        part = part.replace("~1", "/").replace("~0", "~")
        last = i == len(parts) - 1
        if isinstance(node, list):
            index = int(part)
            while len(node) <= index:
                node.append(None)
            if last:
                node[index] = value
                return
            if node[index] is None:
                node[index] = [] if parts[i + 1].isdigit() else {}
            node = node[index]
        else:
            if last:
                node[part] = value
                return
            node = node.setdefault(part, [] if parts[i + 1].isdigit() else {})


class CompiledWorkControl:
    def next(self, context):
        frame = context.frame
        steps = frame.request.step_bindings
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Explicit provider-free compiled-step control",
                    steps=tuple(
                        WorkPlanStep(
                            key=s.key,
                            action="Run the admitted exact operation",
                            depends_on=(steps[i - 1].key,) if i else (),
                        )
                        for i, s in enumerate(steps)
                    ),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[r.command_id]: r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        }
        step = next((s for s in steps if s.key not in valid), None)
        if step is None:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        tool = step.tools[0]
        arguments = {}
        for c in frame.request.argument_constraints:
            if c.step_key == step.key and c.tool == tool:
                assign(arguments, c.pointer, json.loads(c.equals_json))
        schema = next(t for t in context.tools if t.tool == tool)
        if "work_id" in json.loads(schema.input_schema_json).get("properties", {}):
            arguments["work_id"] = frame.request.command_id
        references = []
        for h in frame.request.handoffs:
            if h.target_step == step.key and h.target_tool == tool:
                assign(arguments, h.argument_pointer, None)
                references.append(
                    InvocationInputReference(
                        target_pointer=h.argument_pointer,
                        source_command_id=valid[h.source_step].command_id,
                        output_pointer=h.output_pointer,
                    )
                )
        rejected = [
            r
            for r in frame.results
            if r.status == "rejected" and frame.invocation_steps[r.command_id] == step.key
        ]
        return WorkDecision(
            kind="invoke",
            step_key=step.key,
            invocation=ToolInvocation(
                command_id="g0-command-" + str(len(frame.invocations) + 1),
                corrects_command_id=rejected[-1].command_id if rejected else None,
                tool=tool,
                arguments_json=canonical_json(arguments),
            ),
            input_references=tuple(references),
        )
