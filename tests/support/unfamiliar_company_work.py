"""Supplied primitive procedures and authored G0 controls, never live-model fallbacks."""

from fyralis.app.capability_execution import StepTool
from fyralis.app.workflow_learning import _definition
from fyralis.execution.workflow_authoring import WorkflowDraft
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.tools import canonical_json
from tests.execution.test_workflow_authoring_native import repository_draft
from tests.support.modular_company_seed import SeedAbility


def repository_ability():
    draft = repository_draft("fixture-provider")
    observation = LearningObservation(entry_version_id="fixture-source:1", quote="Supplied method")
    return SeedAbility(
        key="source-packet",
        definition=_definition(draft, observation),
        preparation=draft.preparation,
        step_tools=tuple(
            StepTool(step_key=s.key, tool=t) for s in draft.method.steps for t in s.tools
        ),
        source_text=(
            "Supplied local source-packet method: create an owned checkout, run the installed "
            "fixed AST/JSON/whitespace checks, save the exact packet and read its identity. "
            "This is not project test execution, deployment permission or company performance."
        ),
    )


def repository_component_draft(request):
    """An explicit provider-free control assembled from the actual issued component."""
    component = next(
        c for c in request.components if c.name == repository_ability().definition.name
    )
    raw = repository_draft(request.provider_object_id).model_dump(mode="json")
    raw.update(draft_id=request.draft_id, digest="")
    raw["method"]["steps"] = [
        {
            "key": "source",
            "action": "Prepare the exact recorded source packet",
            "tools": [],
            "component": component.method.model_dump(mode="json"),
        }
    ]
    raw["preparation"] = component.preparation.model_dump(mode="json")
    for h in raw["preparation"]["handoffs"]:
        h["source_step"] = "source::" + h["source_step"]
        h["target_step"] = "source::" + h["target_step"]
    for a in raw["preparation"]["slot_arguments"]:
        a["target_step"] = "source::" + a["target_step"]
    raw["context"]["sources"] = [
        {"reference": e.reference, "kind": "instruction"} for e in request.examples
    ] + [{"reference": r, "kind": "reported_practice"} for r in component.source_refs]
    return WorkflowDraft.model_validate_json(canonical_json(raw))


def document_ability():
    """Recorded native source-preserving procedure; no company-specific interpreter."""

    def tool(name):
        return {"tool_id": name, "version": 1}

    scope = {"slot": "workspace"}
    steps = [
        ("source", "artifact.head"),
        ("word", "document.render"),
        ("pdf", "document.render"),
        ("markdown", "document.render"),
        ("verify", "document.verify_handoff"),
    ]
    arguments = []

    def arg(step, name, pointer, slot=None, literal=None, field="value"):
        arguments.append(
            {
                "target_step": step,
                "target_tool": tool(name),
                "argument_pointer": pointer,
                "source": {"kind": "slot", "slot": slot, "field": field}
                if slot
                else {"kind": "literal", "value": literal},
            }
        )

    arg("source", "artifact.head", "/resource_id", "workspace", field="native_id")
    arg("source", "artifact.head", "/artifact_id", "source_file")
    handoffs = [
        {
            "source_step": "source",
            "target_step": "verify",
            "source_tool": tool("artifact.head"),
            "target_tool": tool("document.verify_handoff"),
            "output_pointer": "/artifacts/0",
            "argument_pointer": "/source",
        }
    ]
    for index, (key, fmt) in enumerate(
        (("word", "docx"), ("pdf", "pdf"), ("markdown", "markdown"))
    ):
        for pointer, slot, literal, field in (
            ("/resource_id", "workspace", None, "native_id"),
            ("/output_id", "output_" + key, None, "value"),
            ("/output_format", None, fmt, "value"),
            ("/data/title", "title", None, "value"),
            ("/data/sections/0/heading", None, "Approved instructions", "value"),
            ("/data/sections/0/paragraphs/0", "source_text", None, "value"),
            ("/data/sections/0/paragraphs/1", "owner_line", None, "value"),
        ):
            arg(key, "document.render", pointer, slot, literal, field)
        handoffs.extend(
            (
                {
                    "source_step": "source",
                    "target_step": key,
                    "source_tool": tool("artifact.head"),
                    "target_tool": tool("document.render"),
                    "output_pointer": "/artifacts",
                    "argument_pointer": "/sources",
                },
                {
                    "source_step": key,
                    "target_step": "verify",
                    "source_tool": tool("document.render"),
                    "target_tool": tool("document.verify_handoff"),
                    "output_pointer": "/artifacts/0",
                    "argument_pointer": "/outputs/" + str(index),
                },
            )
        )
    arg(
        "verify",
        "document.verify_handoff",
        "/required_formats",
        literal=["docx", "pdf", "markdown"],
    )
    slots = [{"key": "workspace", "type": "reference", "reference_kind": "workspace"}]
    slots += [
        {"key": key, "type": "string"}
        for key in (
            "source_file",
            "source_text",
            "title",
            "owner",
            "owner_line",
            "output_word",
            "output_pdf",
            "output_markdown",
        )
    ]
    draft = WorkflowDraft.model_validate_json(
        canonical_json(
            {
                "draft_id": "supplied-document-method",
                "provider_object_id": "fixture-provider",
                "name": "Prepare a source-preserving document handoff",
                "outcome": {
                    "description": (
                        "Three complete source-preserving local documents with a confirmed owner."
                    ),
                    "outputs": ["Word", "PDF", "Markdown"],
                },
                "context": {
                    "applicability": ["Local document handoff from a supplied source"],
                    "sources": [
                        {"reference": "supplied-document-source", "kind": "reported_practice"}
                    ],
                },
                "method": {
                    "steps": [
                        {
                            "key": key,
                            "action": "Run " + name,
                            "tools": [tool(name)],
                            "depends_on": [steps[i - 1][0]] if i else [],
                        }
                        for i, (key, name) in enumerate(steps)
                    ],
                    "rules": [
                        {
                            "key": "preserve",
                            "description": "Preserve all guidance, formats and confirmed owner.",
                            "enforcement": "check",
                            "target": "handoff",
                            "explanation": "Native source readback.",
                        }
                    ],
                },
                "checks": {
                    "coverage": [
                        {
                            "rule_key": "preserve",
                            "check_key": "handoff",
                            "profile_id": "document-handoff-v1",
                        }
                    ]
                },
                "limits": {
                    "scope": "Local source-preserving handoffs only, no delivery or acceptance.",
                    "effects": ["read", "write"],
                    "stop_conditions": ["Missing authority or invalid source"],
                },
                "preparation": {
                    "slots": slots,
                    "resources": [scope],
                    "slot_arguments": arguments,
                    "handoffs": handoffs,
                    "checks": [
                        {
                            "key": "handoff",
                            "description": "Native full-content readback",
                            "tool": tool("document.verify_handoff"),
                            "pointer": "/valid",
                            "expected": {"kind": "literal", "value": True},
                            "resources": [scope],
                            "dependencies": [scope],
                        }
                    ],
                },
            }
        )
    )
    return SeedAbility(
        key="document-handoff",
        definition=_definition(
            draft,
            LearningObservation(
                entry_version_id="fixture-source:1", quote="Supplied document method"
            ),
        ),
        preparation=draft.preparation,
        step_tools=tuple(
            StepTool(step_key=s.key, tool=t) for s in draft.method.steps for t in s.tools
        ),
        source_text=(
            "Supplied local document method preserving complete original guidance, "
            "explicit owner, native lineage and formats; no delivery authority."
        ),
    )


def combined_control_draft(request):
    """Provider-free G0 control only. Live authoring must derive its own composition."""
    raw = repository_component_draft(request).model_dump(mode="json")
    raw["digest"] = ""
    raw["name"] = "Prepare customer implementation handover bundles"
    raw["outcome"] = {
        "description": (
            "A checked repository packet and complete Word, PDF and Markdown handover guidance."
        ),
        "outputs": ["Repository JSON packet", "Word, PDF and Markdown guidance"],
    }
    raw["limits"]["scope"] = (
        "Prepare local customer handover bundles; no delivery, deployment or customer acceptance."
    )
    doc = next(c for c in request.components if c.name == document_ability().definition.name)
    raw["method"]["steps"].append(
        {
            "key": "guidance",
            "action": "Prepare source-preserving guidance",
            "tools": [],
            "component": doc.method.model_dump(mode="json"),
            "depends_on": ["source"],
        }
    )
    raw["method"]["rules"].append(
        {
            "key": "preserve",
            "description": "Preserve complete guidance and confirmed owner.",
            "enforcement": "check",
            "target": "handoff",
            "explanation": "Native readback.",
        }
    )
    raw["checks"]["coverage"].append(
        {"rule_key": "preserve", "check_key": "handoff", "profile_id": "document-handoff-v1"}
    )
    preparation = doc.preparation.model_dump(mode="json")
    existing = {s["key"] for s in raw["preparation"]["slots"]}
    raw["preparation"]["slots"].extend(s for s in preparation["slots"] if s["key"] not in existing)
    raw["preparation"]["checks"].extend(preparation["checks"])
    # Exercise the observed real proposal: native identity is declared, never employee-supplied.
    raw["preparation"]["slots"].append({"key": "work_id", "type": "string"})
    verifier = next(
        s for s in doc.steps if any(t.tool_id == "document.verify_handoff" for t in s.tools)
    )
    raw["preparation"]["slot_arguments"].append(
        {
            "target_step": "guidance::" + verifier.key,
            "target_tool": {"tool_id": "document.verify_handoff", "version": 1},
            "argument_pointer": "/work_id",
            "source": {"kind": "slot", "slot": "work_id", "field": "value"},
        }
    )
    for h in preparation["handoffs"]:
        h["source_step"] = "guidance::" + h["source_step"]
        h["target_step"] = "guidance::" + h["target_step"]
    for a in preparation["slot_arguments"]:
        a["target_step"] = "guidance::" + a["target_step"]
    raw["preparation"]["handoffs"].extend(preparation["handoffs"])
    raw["preparation"]["slot_arguments"].extend(preparation["slot_arguments"])
    raw["context"]["sources"].extend(
        {"reference": r, "kind": "reported_practice"} for r in doc.source_refs
    )
    return WorkflowDraft.model_validate_json(canonical_json(raw))
