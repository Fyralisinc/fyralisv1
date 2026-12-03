"""Controlled model responses for the installed Jagadamba rehearsal."""

from __future__ import annotations

import re
from types import SimpleNamespace

from fyralis.execution.workflow_authoring import (
    WorkflowApplicabilityReason,
    WorkflowSelection,
)
from fyralis.providers.workflow_authoring import (
    InvoiceConversationIntent,
    WorkflowAuthoringProposal,
)
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import (
    MessageInterpretation,
    RecordCreationProposal,
    WorkflowControlProposal,
)
from tests.support.jagadamba_fixtures import CASE_TIME, METHOD_NAME, METHOD_OUTCOME, METHOD_SCOPE
from tests.support.workflow_teaching_scenarios import GenericWorkModel, _source_identity

INVOICE_SLOT = "invoice"
OUTPUT_SLOT = "output_id"
CUTOFF_SLOT = "as_of"
MODEL_CUTOFF = CASE_TIME
TOOL_PROFILE = "jagadamba-invoice-report-v1"


class Ask:
    def deliberate(self, request):
        message = request.question_user_message or ""
        allowed = tuple(str(tool) for tool in request.allowed_tools)
        if "answer" not in allowed and "search_memory" in allowed:
            return SemanticTurnResponse(calls=(SearchCall(questions=(message[:1000],)),))
        intent = None
        if message.startswith("Create a new workflow"):
            intent = MessageInterpretation(
                create_record=RecordCreationProposal(kind="workflow", passage=message)
            )
        elif message.startswith("Change the reusable workflow"):
            binding = next(
                b for b in request.question_workflow_controls if b.authoring_id in message
            )
            intent = MessageInterpretation(
                workflow_control=WorkflowControlProposal(
                    operation="revise_method",
                    passage=message,
                    authoring_id=binding.authoring_id,
                    expected_revision=binding.expected_revision,
                    target_digest=binding.target_digest,
                )
            )
        elif message.startswith("Run my saved"):
            intent = MessageInterpretation(
                work_outcome=METHOD_OUTCOME,
                work_passage=message,
                work_kind="execute",
                work_values=_case_values(message),
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(text="Review the requested invoice work.", factual=False),
                    ),
                    coverage_statement="Controlled response over the installed Ask boundary.",
                    message_interpretation=intent,
                ),
            )
        )


def _case_values(text):
    matches = {
        key: value.rstrip(".") for key, value in re.findall(r"(invoice|output_id)=([\w.:-]+)", text)
    }
    matches.setdefault(CUTOFF_SLOT, MODEL_CUTOFF)
    matches["erp_workspace"] = "erp-invoices"
    matches["report_workspace"] = "invoice-reports"
    return matches


def _tool(action):
    return {"tool_id": "invoice." + action, "version": 1}


def _slot(name):
    return {"kind": "slot", "slot": name}


def _literal(value):
    return {"kind": "literal", "value": value}


def _argument(step, pointer, source):
    return {
        "target_step": step,
        "target_tool": _tool(step),
        "argument_pointer": pointer,
        "source": source,
    }


def _method(rule):
    description = {
        "all_positive": "Include each invoice line with a positive gap.",
        "at_or_after": "Include positive-gap lines at or after the grace deadline.",
        "after": "Include positive-gap lines strictly after the grace deadline.",
    }[rule]
    return {
        "name": METHOD_NAME,
        "outcome": {
            "description": METHOD_OUTCOME,
            "outputs": ["A verified local exception report with exact source receipt references."],
        },
        "context": {
            "applicability": [
                "One authorized Jagadamba ERP invoice with a signed business cutoff."
            ],
            "exclusions": ["External messaging, vendor actions, or ERP writes."],
            "sources": [],
        },
        "method": {
            "steps": [
                {
                    "key": "inspect",
                    "tools": [_tool("inspect")],
                    "action": "Read the invoice and its posted receipts at the reviewed cutoff.",
                },
                {
                    "key": "report",
                    "tools": [_tool("report")],
                    "depends_on": ["inspect"],
                    "action": description + " Save the local exception report.",
                },
                {
                    "key": "verify",
                    "tools": [_tool("verify")],
                    "depends_on": ["report"],
                    "action": "Verify the exact saved report against its ERP sources.",
                },
            ],
            "rules": [
                {
                    "key": "cutoff-rule",
                    "description": description,
                    "enforcement": "check",
                    "target": "independent-report",
                    "explanation": "Check the report with the reviewed cutoff and inclusion rule.",
                }
            ],
        },
        "checks": {
            "coverage": [
                {
                    "rule_key": "cutoff-rule",
                    "check_key": "independent-report",
                    "profile_id": TOOL_PROFILE,
                }
            ]
        },
        "limits": {
            "scope": METHOD_SCOPE,
            "effects": ["read", "write"],
            "stop_conditions": [
                "Stop if the invoice is unavailable or the independent report check fails."
            ],
        },
        "preparation": {
            "slots": [
                {"key": "erp_workspace", "type": "reference", "reference_kind": "workspace"},
                {"key": "report_workspace", "type": "reference", "reference_kind": "workspace"},
                {
                    "key": INVOICE_SLOT,
                    "type": "string",
                    "description": "Accepted ERP invoice artifact ID",
                },
                {"key": CUTOFF_SLOT, "type": "datetime", "description": "Reviewed invoice cutoff"},
                {
                    "key": OUTPUT_SLOT,
                    "type": "string",
                    "description": "Local exception report name",
                },
            ],
            "resources": [
                {"slot": "erp_workspace", "role": "input"},
                {"slot": "report_workspace", "role": "destination"},
            ],
            "slot_arguments": [
                *[
                    _argument(step, "/" + key, _slot(key))
                    for step in ("inspect", "report")
                    for key in (INVOICE_SLOT, CUTOFF_SLOT)
                ],
                _argument("report", "/output_id", _slot(OUTPUT_SLOT)),
                _argument("report", "/grace_rule", _literal(rule)),
                *[
                    _argument("verify", "/request/" + key, _slot(key))
                    for key in (INVOICE_SLOT, CUTOFF_SLOT, OUTPUT_SLOT)
                ],
                _argument("verify", "/request/grace_rule", _literal(rule)),
            ],
            "checks": [
                {
                    "key": "independent-report",
                    "description": "The saved report matches the selected invoice and rule.",
                    "tool": _tool("verify"),
                    "pointer": "/valid",
                    "expected": _literal(True),
                    "resources": [{"slot": "report_workspace"}],
                    "dependencies": [{"slot": "erp_workspace"}],
                },
            ],
            "handoffs": [
                {
                    "source_step": "report",
                    "source_tool": _tool("report"),
                    "output_pointer": "/artifacts/0",
                    "target_step": "verify",
                    "target_tool": _tool("verify"),
                    "argument_pointer": "/report",
                },
            ],
        },
    }


class Author:
    def interpret_invoice_conversation(self, *, message, phase, awaiting, has_expectation):
        scripted = {
            "Can we try it on B?": ("validate", "B"),
            "Next time, leave out lines that are still at the deadline. Show only lines already overdue.": (
                "revise",
                None,
            ),
            "Can we check that against the same invoice again?": ("rerun", None),
            "Use what we saved on invoice C.": ("reuse", "C"),
        }
        action, invoice = scripted.get(message, ("read", None))
        return InvoiceConversationIntent(action=action, invoice=invoice)

    def propose(self, request):
        message = request.employee_message or ""
        rule = "all_positive"
        if "strictly after" in message or "already overdue" in message:
            rule = "after"
        elif "at or after" in message:
            rule = "at_or_after"
        values = {**request.values, **_case_values(request.instruction)}
        values.update(_case_values(message))
        if INVOICE_SLOT not in values:
            return WorkflowAuthoringProposal(
                kind="needs_input",
                question="Which accepted ERP invoice ID should this trial read?",
                explanation="The exact accepted invoice ID is needed for the signed trial.",
                values=values,
            )
        values.setdefault(OUTPUT_SLOT, f"abc-{rule}.json")
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=_source_identity(_method(rule), request),
            explanation="Review the local invoice inputs, grace rule, and independent verifier.",
            values=values,
        )

    def select(self, request):
        if request.instruction.startswith(("Use what we saved", "Run the saved method on invoice")):
            assert (
                request.requested_outcome and "verified invoice report" in request.requested_outcome
            )
        matches = [candidate for candidate in request.candidates if candidate.name == METHOD_NAME]
        if len(matches) != 1:
            return WorkflowSelection(status="no_applicable_method")
        candidate = matches[0]
        return WorkflowSelection(
            status="applicable",
            selection=candidate.method,
            reasons=(
                WorkflowApplicabilityReason(
                    method=candidate.method,
                    reason="The request names this exact saved invoice method.",
                    source_refs=candidate.source_refs,
                ),
            ),
        )


class DeterministicModels:
    def __init__(self):
        self.ask = Ask()
        self.author = Author()
        self.work = GenericWorkModel(SimpleNamespace(procedures={}))

    @staticmethod
    def usage():
        return {"physical_model_calls": 0}
