"""Authored Work decisions emitted through the current private provider wire."""

import json
from typing import Any

from fyralis.execution import WorkDecision


def work_wire(decision: WorkDecision) -> dict[str, Any]:
    value = decision.model_dump(mode="json")
    if decision.kind == "plan":
        plan = value["plan"]
        plan.pop("version")
        plan.pop("completion_keys")
        result = {"kind": "plan", "plan": plan}
    elif decision.kind == "invoke":
        invocation = value["invocation"]
        invocation.pop("command_id")
        tool = invocation["tool"]
        invocation["tool"] = f"{tool['tool_id']}@{tool['version']}"
        invocation["arguments"] = json.loads(invocation.pop("arguments_json"))
        for ref in decision.input_references:
            path = [
                part.replace("~1", "/").replace("~0", "~")
                for part in ref.target_pointer.split("/")[1:]
            ]
            node = invocation["arguments"]
            for part in path[:-1]:
                node = node[part]
            if path and isinstance(node, dict):
                node.pop(path[-1], None)
        if invocation.pop("corrects_command_id") is not None:
            raise ValueError("Native actors must select an emitted failed-action choice")
        result = {
            "kind": "invoke",
            "step_key": value["step_key"],
            "invocation": invocation,
            "correction": None,
            "handoff_sources": {
                ref.target_pointer: ref.source_command_id for ref in decision.input_references
            },
        }
    elif decision.kind == "wait":
        value["wait"].pop("key")
        result = {"kind": "wait", "step_key": value["step_key"], "wait": value["wait"]}
    else:
        result = {"kind": "complete"}
    return {"decision": result}
