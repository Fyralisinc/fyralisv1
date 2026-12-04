"""Authored app scenarios around the production workflow coordinator and actual tools.

Fixtures provide model proposals, never mutate company meaning or approve a method.
Independent labels and a second native trial gate the explicitly installed local
qualification policy. This is provider-free mechanics, not fresh semantic inference.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import re
from pathlib import Path

from pydantic import JsonValue

from fyralis.app.workflow_authoring import WorkflowCommand
from fyralis.app.workflow_qualification import (
    WorkflowQualificationReader,
    WorkflowQualificationSource,
    workflow_method_digest,
)
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.contracts import InvocationInputReference, ParallelRead
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    PreparationCommand,
    SlotValue,
)
from fyralis.execution.runner import require_step_ready
from fyralis.execution.workflow_authoring import (
    WorkflowApplicabilityReason,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.product.artifacts import ArtifactUpload
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import ArtifactRef, ToolInvocation, ToolRef, ToolRejected, canonical_json

FIXTURES = Path(__file__).parents[1] / "fixtures/workflow_teaching"

PRIMARY_ORDERS = b"""order_id,line_id,ordered_quantity,unit,due_at
PA,1,10,kg,2026-10-28T12:00:00+00:00
PB,1,8,kg,2026-10-30T12:00:00+00:00
PC,1,5,kg,
PD,1,4,kg,2026-10-28T12:00:00+00:00
PE,1,7,kg,2026-10-28T12:00:00+00:00
"""
PRIMARY_RECEIPTS = b"""receipt_id,order_id,line_id,received_quantity,accepted_quantity,unit
RA,PA,1,10,4,kg
RB,PB,1,8,3,kg
RC,PC,1,5,1,kg
RD,PD,1,4,4,kg
RE,PE,1,7,0,kg
"""
SECONDARY_ORDERS = b"""order_id,line_id,ordered_quantity,unit,due_at
QA,1,12,kg,2026-10-28T12:00:00+00:00
QB,1,9,kg,2026-10-30T12:00:00+00:00
QC,1,6,kg,
QD,1,5,kg,2026-10-28T12:00:00+00:00
QE,1,8,kg,2026-10-29T19:00:00+00:00
QF,1,7,kg,2026-10-29T21:00:00+02:00
QG,1,4,kg,2026-10-28T12:00:00+00:00
"""
SECONDARY_RECEIPTS = b"""receipt_id,order_id,line_id,received_quantity,accepted_quantity,unit
SA1,QA,1,8,3,kg
SA2,QA,1,4,2,kg
SB,QB,1,9,4,kg
SC,QC,1,6,2,kg
SD,QD,1,5,5,kg
SE,QE,1,8,3,kg
SF,QF,1,7,3,kg
SG,QG,1,4,0,kg
"""
REUSE_ORDERS = b"""order_id,line_id,ordered_quantity,unit,due_at
UA,1,11,kg,2026-10-28T12:00:00+00:00
UB,1,6,kg,
UC,1,9,kg,2026-10-29T19:00:00+00:00
"""
REUSE_RECEIPTS = b"""receipt_id,order_id,line_id,received_quantity,accepted_quantity,unit
TA1,UA,1,6,2,kg
TA2,UA,1,5,3,kg
TB,UB,1,6,1,kg
TC,UC,1,9,4,kg
"""
LABELS = {
    "purchase-orders.csv": {
        "PA": ("4", "6", "overdue", "true"),
        "PB": ("3", "5", "pending", "false"),
        "PC": ("1", "4", "unknown", "false"),
        "PD": ("4", "0", "complete", "false"),
        "PE": ("0", "7", "overdue", "true"),
    },
    "qualification-orders.csv": {
        "QA": ("5", "7", "overdue", "true"),
        "QB": ("4", "5", "pending", "false"),
        "QC": ("2", "4", "unknown", "false"),
        "QD": ("5", "0", "complete", "false"),
        "QE": ("3", "5", "pending", "false"),
        "QF": ("3", "4", "pending", "false"),
        "QG": ("0", "4", "overdue", "true"),
    },
    "reuse-orders.csv": {
        "UA": ("5", "6", "overdue", "true"),
        "UB": ("1", "5", "unknown", "false"),
        "UC": ("4", "5", "pending", "false"),
    },
}


def _source_identity(draft, request):
    data = draft.model_dump(mode="json") if isinstance(draft, WorkflowDraft) else dict(draft)
    data.update(draft_id=request.draft_id, provider_object_id=request.provider_object_id, digest="")
    if request.current_draft is not None:
        data["base_method"] = (
            request.current_draft.base_method.model_dump(mode="json")
            if request.current_draft.base_method
            else None
        )
    data["context"]["sources"] = [
        {
            "reference": example.reference,
            "kind": "instruction" if index == 0 else "example",
            "revision": example.revision,
            "passage": example.content[:1000] or example.description,
        }
        for index, example in enumerate(request.examples)
    ]
    return WorkflowDraft.model_validate_json(canonical_json(data))


def _owner(request):
    owner = request.values.get("owner")
    if isinstance(owner, str) and owner:
        return owner
    match = re.search(r"Owner:\s*([^.;\n]+)", request.employee_message or "")
    return match.group(1).strip() if match else None


def onboarding_proposal(request):
    examples = [example for example in request.examples if example.description.endswith(".docx")]
    owner = _owner(request)
    if not examples or owner is None:
        return WorkflowAuthoringProposal(
            kind="needs_input",
            question=(
                "Attach the current onboarding source as an example and ident"
                "ify its owner using Owner: Name."
            ),
            explanation=(
                "The handoff needs an exact source and an attributable owner;"
                " neither will be invented."
            ),
            values=request.values,
        )
    original = "\n".join(page["text"] for page in json.loads(examples[-1].content))

    def ref(name):
        return {"tool_id": name, "version": 1}

    steps = [
        ("source", "Read the exact current onboarding source", "artifact.head"),
        ("extract", "Read the complete source document", "document.extract"),
        ("word", "Save a source-linked Word handoff", "document.render"),
        ("pdf", "Save a source-linked PDF handoff", "document.render"),
        ("markdown", "Save a source-linked Markdown handoff", "document.render"),
        (
            "verify",
            "Verify all original guidance, formats and the confirmed owner",
            "document.verify_handoff",
        ),
    ]
    scope = {"slot": "workspace"}

    def literal(value):
        return {"kind": "literal", "value": value}

    def slot(key, field="value"):
        return {"kind": "slot", "slot": key, "field": field}

    arguments = [
        {
            "target_step": "source",
            "target_tool": ref("artifact.head"),
            "argument_pointer": "/resource_id",
            "source": slot("workspace", "native_id"),
        },
        {
            "target_step": "source",
            "target_tool": ref("artifact.head"),
            "argument_pointer": "/artifact_id",
            "source": slot("source_file"),
        },
    ]
    handoffs = [
        {
            "source_step": "source",
            "target_step": "extract",
            "source_tool": ref("artifact.head"),
            "target_tool": ref("document.extract"),
            "output_pointer": "/artifacts/0",
            "argument_pointer": "/source",
        },
        {
            "source_step": "source",
            "target_step": "verify",
            "source_tool": ref("artifact.head"),
            "target_tool": ref("document.verify_handoff"),
            "output_pointer": "/artifacts/0",
            "argument_pointer": "/source",
        },
    ]
    document = {
        "title": "Alpen onboarding handoff",
        "sections": [
            {
                "heading": "Source guidance",
                "paragraphs": [original, "Confirmed owner: " + owner + "."],
            }
        ],
    }
    for key, fmt in (("word", "docx"), ("pdf", "pdf"), ("markdown", "markdown")):
        arguments.extend(
            {
                "target_step": key,
                "target_tool": ref("document.render"),
                "argument_pointer": pointer,
                "source": value,
            }
            for pointer, value in (
                ("/resource_id", slot("workspace", "native_id")),
                ("/output_id", slot("output_" + key)),
                ("/output_format", literal(fmt)),
                ("/data", literal(document)),
            )
        )
        handoffs.append(
            {
                "source_step": "source",
                "target_step": key,
                "source_tool": ref("artifact.head"),
                "target_tool": ref("document.render"),
                "output_pointer": "/artifacts",
                "argument_pointer": "/sources",
            }
        )
        handoffs.append(
            {
                "source_step": key,
                "target_step": "verify",
                "source_tool": ref("document.render"),
                "target_tool": ref("document.verify_handoff"),
                "output_pointer": "/artifacts/0",
                "argument_pointer": "/outputs/"
                + str(
                    len(
                        [
                            h
                            for h in handoffs
                            if h["target_step"] == "verify"
                            and h["argument_pointer"].startswith("/outputs/")
                        ]
                    )
                ),
            }
        )
    arguments.append(
        {
            "target_step": "verify",
            "target_tool": ref("document.verify_handoff"),
            "argument_pointer": "/required_formats",
            "source": literal(["docx", "pdf", "markdown"]),
        }
    )
    data = {
        "draft_id": request.draft_id,
        "provider_object_id": request.provider_object_id,
        "name": "Prepare reviewed onboarding handoff",
        "outcome": {
            "description": (
                "Produce Word, PDF and Markdown handoffs preserving every ori"
                "ginal onboarding clause and the explicitly confirmed owner."
            ),
            "outputs": ["Three source-linked handoff files"],
        },
        "context": {
            "applicability": ["A bounded local onboarding handoff from the reviewed example"],
            "exclusions": ["No cloud delivery or recurring work"],
            "sources": [{"reference": request.examples[0].reference, "kind": "instruction"}],
        },
        "method": {
            "steps": [
                {
                    "key": key,
                    "action": action,
                    "tools": [ref(tool)],
                    "depends_on": [steps[index - 1][0]] if index else [],
                }
                for index, (key, action, tool) in enumerate(steps)
            ],
            "rules": [
                {
                    "key": key,
                    "description": text,
                    "enforcement": "check",
                    "target": "handoff",
                    "explanation": text,
                }
                for key, text in (
                    ("all_guidance", "Preserve the full source without preview truncation."),
                    ("owner", "Use the explicitly confirmed human owner."),
                    ("formats", "Save and read back all three requested formats."),
                )
            ],
        },
        "checks": {
            "coverage": [
                {"rule_key": key, "check_key": "handoff", "profile_id": "document-handoff-v1"}
                for key in ("all_guidance", "owner", "formats")
            ]
        },
        "limits": {
            "scope": (
                "This reviewed local onboarding source and named owner; no de"
                "livery or future runs are approved."
            ),
            "effects": ["read", "write"],
            "stop_conditions": ["Missing owner, source changes, or any failed independent check"],
        },
        "preparation": {
            "slots": [
                {"key": "workspace", "type": "reference", "reference_kind": "workspace"},
                *[
                    {"key": key, "type": "string"}
                    for key in (
                        "source_file",
                        "output_word",
                        "output_pdf",
                        "output_markdown",
                        "owner",
                    )
                ],
            ],
            "resources": [scope],
            "checks": [
                {
                    "key": "handoff",
                    "description": (
                        "All original guidance, formats and confirmed owner survive readback"
                    ),
                    "tool": ref("document.verify_handoff"),
                    "pointer": "/valid",
                    "expected": literal(True),
                    "resources": [scope],
                    "dependencies": [scope],
                }
            ],
            "handoffs": handoffs,
            "slot_arguments": arguments,
        },
    }
    draft = _source_identity(data, request)
    values = {
        "workspace": "company-files",
        "source_file": examples[-1].description,
        "output_word": "onboarding-handoff.docx",
        "output_pdf": "onboarding-handoff.pdf",
        "output_markdown": "onboarding-handoff.md",
        "owner": owner,
        **request.values,
    }
    return WorkflowAuthoringProposal(
        kind="draft",
        draft=draft,
        explanation=(
            "Review the source-preserving handoff and its confirmed owner"
            " before running this local trial."
        ),
        values=values,
    )


class FixtureProposer:
    def __init__(self):
        self.calls = []
        self.selection_calls = []
        self.qualification_drafts = {}

    def propose(self, request):
        self.calls.append(request.model_dump(mode="json"))
        if request.draft_id in self.qualification_drafts:
            draft = _source_identity(self.qualification_drafts[request.draft_id], request)
            return WorkflowAuthoringProposal(
                kind="draft",
                draft=draft,
                explanation=(
                    "Run the same reviewed method on the independently labelled l"
                    "ocal qualification case."
                ),
                values=request.values,
            )
        if "onboarding" in request.instruction.casefold():
            return onboarding_proposal(request)
        corrected = (
            "accepted" in ((request.employee_message or "") + request.instruction).casefold()
        )
        name = "supplier_corrected_v1.json" if corrected else "supplier_initial_v1.json"
        value = json.loads((FIXTURES / name).read_text())
        draft = _source_identity(value["draft"], request)
        values = {
            "workspace": "company-files",
            "orders_file": "purchase-orders.csv",
            "receipts_file": "goods-receipts.csv",
            "output": "supplier-audit.csv",
            "as_of": "2026-10-29T19:00:00+00:00",
            **request.values,
        }
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=draft,
            explanation=(
                "Proposed from versioned authored qualification responses; re"
                "view the quantity rule, due-date treatment and local report "
                "before running."
            ),
            values=values,
        )

    def select(self, request):
        self.selection_calls.append(request.model_dump(mode="json"))
        text = request.instruction.casefold()
        domain = (
            "supplier"
            if any(word in text for word in ("supplier", "purchase", "accepted", "reconcil"))
            else "onboarding"
            if "onboarding" in text
            else "release"
            if "release" in text
            else None
        )
        matches = [
            candidate
            for candidate in request.candidates
            if domain and domain in (candidate.name + " " + candidate.outcome).casefold()
        ]
        reasons = tuple(
            WorkflowApplicabilityReason(
                method=c.method,
                reason="The requested outcome matches this issued method's explicit scope.",
                source_refs=c.source_refs,
            )
            for c in matches
        )
        return (
            WorkflowSelection(status="applicable", selection=matches[0].method, reasons=reasons)
            if len(matches) == 1
            else WorkflowSelection(
                status="ambiguous", alternatives=tuple(c.method for c in matches), reasons=reasons
            )
            if len(matches) > 1
            else WorkflowSelection(status="no_applicable_method")
        )


def _set(arguments, pointer, value):
    parts = [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]
    parent = arguments
    for index, part in enumerate(parts[:-1]):
        if isinstance(parent, list):
            while len(parent) <= int(part):
                parent.append({})
            parent = parent[int(part)]
        else:
            parent = parent.setdefault(part, [] if parts[index + 1].isdigit() else {})
    if isinstance(parent, list):
        while len(parent) <= int(parts[-1]):
            parent.append(None)
        parent[int(parts[-1])] = value
    else:
        parent[parts[-1]] = value


class GenericWorkModel:
    def __init__(self, fallback, *, parallel_reads=False):
        self.fallback, self.calls = fallback, []
        self.parallel_reads = parallel_reads

    def next(self, context):
        frame = context.frame
        self.calls.append([frame.request.command_id, frame.model_calls])
        if frame.request.capability_id in self.fallback.procedures:
            return self.fallback.next(context)
        if not frame.plan_history or frame.plan_needs_revision:
            actions = {}
            for item in frame.inputs:
                data = json.loads(item.content_json)
                if "generated_proposal" in data:
                    actions = {
                        step["key"]: step["action"]
                        for step in data["generated_proposal"]["method"]["steps"]
                    }
                elif "capability" in data:
                    actions = {
                        step["key"]: step["action"]
                        for step in data["capability"]["definition"]["steps"]
                    }
            prior = None
            steps = []
            requirements = {}
            if self.parallel_reads:
                requirements = {
                    req.step_key: req.depends_on for req in frame.request.step_requirements
                }
                for handoff in frame.request.handoffs:
                    dependencies = requirements.get(handoff.target_step, ())
                    requirements[handoff.target_step] = tuple(
                        dict.fromkeys((*dependencies, handoff.source_step))
                    )
            for step in frame.request.step_bindings:
                depends_on = (
                    requirements.get(step.key, ())
                    if self.parallel_reads
                    else ((prior,) if prior else ())
                )
                steps.append(
                    WorkPlanStep(
                        key=step.key,
                        action=actions.get(step.local_step_key, "Use " + step.tools[0].tool_id),
                        depends_on=depends_on,
                    )
                )
                prior = step.key
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(frame.plan_history[-1].version + 1 if frame.plan_history else 1),
                    reason=(
                        "Follow the exact reviewed method and independently verify it"
                        "s saved outputs."
                    ),
                    steps=tuple(steps),
                    completion_keys=tuple(c.key for c in frame.request.checks),
                ),
            )
        valid = {
            frame.invocation_steps[r.command_id]: r
            for r in frame.results
            if r.status == "completed" and r.command_id not in frame.invalidated_commands
        }
        pending = [step for step in frame.request.step_bindings if step.key not in valid]
        if not pending:
            return WorkDecision(
                kind="complete", evidence_commands=tuple(r.command_id for r in valid.values())
            )
        step = pending[0]
        if self.parallel_reads:
            reads = self._independent_reads(context, pending)
            if len(reads) > 1:
                return WorkDecision(
                    kind="invoke_parallel",
                    parallel_reads=tuple(self._invoke(context, read, valid) for read in reads),
                )
        read = self._invoke(context, step, valid)
        return WorkDecision(
            kind="invoke",
            step_key=step.key,
            invocation=read.invocation,
            input_references=read.input_references,
        )

    @staticmethod
    def _independent_reads(context, pending):
        frame = context.frame
        guarded = {
            step for rule in frame.request.decision_requirements for step in rule.guarded_steps
        }
        tools = {tool.tool for tool in context.tools if tool.effect == "read"}

        def can_batch(step):
            tool = step.tools[0]
            return (
                tool in tools and step.key not in guarded and tool.tool_id != "staff.question.read"
            )

        if not can_batch(pending[0]):
            return ()
        limit = min(4, frame.request.max_tool_calls - frame.tool_calls)
        if limit < 2:
            return ()
        reads = []
        for step in pending:
            if can_batch(step):
                try:
                    require_step_ready(frame, step.key)
                except ToolRejected:
                    continue
                reads.append(step)
                if len(reads) == limit:
                    break
        return reads

    @staticmethod
    def _invoke(context, step, valid):
        frame = context.frame
        tool = step.tools[0]
        arguments = {}
        refs = []
        for c in frame.request.argument_constraints:
            if c.step_key == step.key and c.tool == tool:
                _set(arguments, c.pointer, json.loads(c.equals_json))
        description = next(t for t in context.tools if t.tool == tool)
        if "work_id" in json.loads(description.input_schema_json).get("properties", {}):
            arguments.setdefault("work_id", frame.request.command_id)
        for handoff in frame.request.handoffs:
            if handoff.target_step == step.key and handoff.target_tool == tool:
                _set(arguments, handoff.argument_pointer, None)
                refs.append(
                    InvocationInputReference(
                        target_pointer=handoff.argument_pointer,
                        source_command_id=valid[handoff.source_step].command_id,
                        output_pointer=handoff.output_pointer,
                    )
                )
        return ParallelRead(
            step_key=step.key,
            invocation=ToolInvocation(
                command_id=frame.request.command_id
                + ":"
                + step.local_step_key
                + ":"
                + str(frame.model_calls),
                tool=tool,
                arguments_json=canonical_json(arguments),
            ),
            input_references=tuple(refs),
        )


def supplier_case_values(
    draft: WorkflowDraft,
    reviewed: dict[str, JsonValue],
    *,
    orders: str,
    receipts: str,
    output: str,
) -> dict[str, JsonValue]:
    """Replace the three case files through the reviewed reconciliation bindings."""
    reconcile = ToolRef(tool_id="table.reconcile", version=1)
    (step,) = (step.key for step in draft.method.steps if reconcile in step.tools)

    def slot(step_key: str, tool: ToolRef, pointer: str) -> str:
        (argument,) = (
            argument
            for argument in draft.preparation.slot_arguments
            if (argument.target_step, argument.target_tool, argument.argument_pointer)
            == (step_key, tool, pointer)
        )
        assert isinstance(argument.source, SlotValue), f"{pointer} must be a reviewed input"
        return argument.source.slot

    def source_slot(pointer: str) -> str:
        (handoff,) = (
            handoff
            for handoff in draft.preparation.handoffs
            if (handoff.target_step, handoff.target_tool, handoff.argument_pointer)
            == (step, reconcile, pointer)
        )
        return slot(handoff.source_step, handoff.source_tool, "/artifact_id")

    values = {
        slot.key: reviewed[slot.key] for slot in draft.preparation.slots if slot.key in reviewed
    }
    return {
        **values,
        source_slot("/orders"): orders,
        source_slot("/receipts"): receipts,
        slot(step, reconcile, "/output_id"): output,
    }


def independent_supplier_review(host, principal, frame):
    invocation = next(item for item in frame.invocations if item.tool.tool_id == "table.reconcile")
    args = json.loads(invocation.arguments_json)
    source = args["orders"]["artifact_id"]
    if source not in LABELS:
        raise ValueError("This fixture policy has no independent labels for those original inputs")
    result = next(
        r
        for r in frame.results
        if r.tool.tool_id == "table.reconcile" and r.command_id not in frame.invalidated_commands
    )
    ref = ArtifactRef.model_validate_json(
        canonical_json(json.loads(result.data_json)["artifacts"][0])
    )
    rows = list(csv.DictReader(io.StringIO(host.artifacts.read(principal, ref).decode())))
    observed = {
        row["order_id"]: (
            row["received"],
            row["outstanding"],
            row["status"],
            row["exception"].lower(),
        )
        for row in rows
    }
    if len(rows) != len(observed) or observed != LABELS[source]:
        raise ValueError(
            "The report does not satisfy the independently labelled accep"
            "ted-quantity and past-due cases"
        )
    return {
        "work_id": frame.request.command_id,
        "source": source,
        "expected": LABELS[source],
        "observed": observed,
        "output": ref.model_dump(mode="json"),
        "passed": True,
    }


class FixtureQualifier:
    def __init__(self, host, proposer, principal, directory):
        self.host, self.proposer, self.principal, self.directory = (
            host,
            proposer,
            principal,
            directory,
        )
        self.service = None
        self.receipts = []

    def __call__(self, principal, frame):
        if principal != self.principal:
            raise PermissionError("Fixture qualification is scoped to its native operator")
        first = independent_supplier_review(
            self.host, principal, self.host.work.read_saved(principal, frame.trial_work_id)
        )
        key = "qualification:" + frame.authoring_id + ":" + frame.draft.digest[:16]
        command = PreparationCommand(
            command_id=key,
            instruction=(
                "Independently qualify this exact reviewed local method on a second labelled case."
            ),
            outcome=frame.draft.outcome.description,
            context=AskPreparationContext(question_run_id=key),
            values=supplier_case_values(
                frame.draft,
                frame.command.values,
                orders="qualification-orders.csv",
                receipts="qualification-receipts.csv",
                output=key + ":audit.csv",
            ),
        )
        case = self.service.begin(principal, command)
        self.proposer.qualification_drafts[case["authoring_id"]] = frame.draft
        if case["phase"] == "drafting":
            case = self.service.command(
                principal,
                case["authoring_id"],
                WorkflowCommand(
                    command_id=key + ":propose",
                    expected_revision=case["revision"],
                    operation="advance",
                ),
            )
        if case["phase"] == "review":
            original = frame.draft.model_dump(mode="json")
            if any(
                case["draft"][part] != original[part]
                for part in ("outcome", "method", "checks", "limits", "preparation", "base_method")
            ):
                raise ValueError("Independent qualification must retain the exact reviewed program")
            case = self.service.command(
                principal,
                case["authoring_id"],
                WorkflowCommand(
                    command_id=key + ":approve",
                    expected_revision=case["revision"],
                    target_digest=case["review_digest"],
                    operation="approve_trial",
                ),
            )
        if not case.get("trial_work_id"):
            raise ValueError("The independent native qualification trial is unavailable")
        for _ in range(16):
            work = self.host.work.read_saved(principal, case["trial_work_id"])
            if work.status == "completed":
                break
            work = self.host.work.tick(principal, case["trial_work_id"])
            if work.status in {"failed", "waiting", "needs_attention", "cancelled"}:
                raise ValueError("The independent qualification trial needs correction")
        second = independent_supplier_review(self.host, principal, work)
        expected_cases = []
        for review in (first, second):
            original_bytes = (
                PRIMARY_ORDERS if review["source"] == "purchase-orders.csv" else SECONDARY_ORDERS
            )
            expectations = []
            for row in csv.DictReader(io.StringIO(original_bytes.decode())):
                received, outstanding, status, exception = LABELS[review["source"]][row["order_id"]]
                expectations.append(
                    {
                        "order_id": row["order_id"],
                        "line_id": row["line_id"],
                        "ordered": row["ordered_quantity"],
                        "received": received,
                        "outstanding": outstanding,
                        "unit": row["unit"],
                        "status": status,
                        "exception": exception.title(),
                    }
                )
            expected_cases.append(
                {
                    "work_id": review["work_id"],
                    "expected_artifacts": [
                        {
                            "resource_id": review["output"]["resource_id"],
                            "artifact_id": review["output"]["artifact_id"],
                            "format": "csv",
                            "expected_json": canonical_json(expectations),
                        }
                    ],
                }
            )
        labels = {
            "kind": "workflow_qualification",
            "method_digest": workflow_method_digest(frame.draft),
            "cases": expected_cases,
        }
        raw = canonical_json(labels).encode()
        native_labels = self.host.upload(
            principal,
            ArtifactUpload(
                command_id=key + ":labels",
                resource_id="company-files",
                artifact_id=key + ":independent-labels.json",
                media_type="application/json",
                data_base64=base64.b64encode(raw).decode(),
            ),
            raw,
        )
        native_qualification = WorkflowQualificationReader(
            self.host,
            (
                WorkflowQualificationSource(
                    evidence_id=native_labels.evidence_id,
                    payload_digest=native_labels.payload_digest,
                ),
            ),
        )(principal, frame)
        receipt = {
            **native_qualification,
            "policy": "explicit-local-labelled-supplier-v1",
            "reviews": [first, second],
            "meaning": (
                "Authored provider responses through production authoring/Wor"
                "k; no new model inference or company delivery."
            ),
        }
        self.receipts.append(receipt)
        self.directory.mkdir(exist_ok=True)
        (self.directory / (frame.draft.digest + ".json")).write_text(json.dumps(receipt, indent=2))
        return receipt
