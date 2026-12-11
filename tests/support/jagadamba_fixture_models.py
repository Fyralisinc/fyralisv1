"""Controlled model responses for the installed Jagadamba rehearsal."""

from __future__ import annotations

import re
from types import SimpleNamespace

from fyralis.execution.workflow_authoring import (
    WorkflowApplicabilityReason,
    WorkflowSelection,
)
from fyralis.providers.ask_turn import AskTurnIntent
from fyralis.providers.codex_transport import CodexCliProviderError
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
    def __init__(self, author):
        self.author = author
        self.routed_messages = []

    def interpret_ask_turn(self, *, message, context):
        self.routed_messages.append(message)
        if "selected_data" in context:
            if "ERP stand for" in message:
                return AskTurnIntent(route="answer", search_question=message)
            aliases = {
                "Which inventory transfers are overdue?": "TR-OVERDUE-1 is overdue by 7 t of unreceived stock.",
                "Why are these inventory transfers overdue?": "The expected date passed and the export records zero received.",
                "What does this mean for what we should do next?": "Check whether the receiving dock posted the receipt.",
            }
            if "send payment" in message:
                return AskTurnIntent(
                    route="clarify", reply="Which authorized action should be reviewed?"
                )
            assert context["selected_data"]["domain"] == "inventory"
            assert any(
                row["transfer_id"] == "TR-OVERDUE-1"
                for row in context["selected_data"]["facts"]["transfers"]
            )
            return AskTurnIntent(route="data", reply=aliases[message], evidence_rows=(11,))
        if "work" in context:
            assert context["work"]["status"] == "completed"
            assert "invoice.verify" in context["work"]["completed_operations"]
            return AskTurnIntent(
                route="data",
                reply="This work is complete. The saved report passed verification.",
            )
        if "goal" in context:
            return AskTurnIntent(route="saved_view", saved_view="goal")
        if message in {"What does ERP stand for?", "What are the approved invoice workspaces?"}:
            return AskTurnIntent(route="answer", search_question=message)
        if "invoice_workflow" in context:
            decision = self.author.interpret_invoice_conversation(
                message=message,
                context=context["invoice_workflow"],
            )
            return AskTurnIntent(route="invoice_workflow", invoice_workflow=decision)
        return AskTurnIntent(route="answer", search_question=message)

    def deliberate(self, request):
        message = request.question_user_message or ""
        allowed = tuple(str(tool) for tool in request.allowed_tools)
        if "answer" not in allowed and "search_memory" in allowed:
            return SemanticTurnResponse(
                calls=(SearchCall(questions=((message or request.instructions)[:1000],)),)
            )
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
        if request.question_work_id is not None:
            answer = "The selected invoice work completed and its report was verified."
        else:
            answer = (
                "Review the requested invoice work."
                if message
                else "ERP stands for enterprise resource planning."
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=answer,
                            factual=False,
                        ),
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
            "description": (
                "Create a reusable receiving exception workflow that shows only positive gaps "
                "whose grace deadlines have already passed."
                if rule == "after"
                else METHOD_OUTCOME
            ),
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
                _argument("inspect", "/invoice", _slot(INVOICE_SLOT)),
                *[
                    _argument(step, "/" + CUTOFF_SLOT, _slot(CUTOFF_SLOT))
                    for step in ("inspect", "report")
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
                    "source_step": "inspect",
                    "source_tool": _tool("inspect"),
                    "output_pointer": "/revision/artifact_id",
                    "target_step": "report",
                    "target_tool": _tool("report"),
                    "argument_pointer": "/invoice",
                },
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
    def __init__(self):
        self.routed_messages = []

    def interpret_invoice_conversation(self, *, message, context):
        # This fixture only supplies model decisions. The server still owns all authority.
        self.routed_messages.append(message)
        text = message.casefold().strip().rstrip(".")
        commands = {
            "run this plan": "run",
            "run the plan": "run",
            "go ahead and run the revised version": "run",
            "could you run the revised plan?": "run",
            "include positive-gap lines at or after the grace deadline": "revise",
            (
                "next time, leave out lines that are still at the deadline. "
                "show only lines already overdue"
            ): "revise",
            "yes, please": "confirm",
            "please run the independent check again": "rerun",
            "save this method for future invoices": "save",
            "save this for next time": "save",
        }
        if text in commands:
            return InvoiceConversationIntent(action=commands[text], invoice=None)
        if text.startswith("create a reusable receiving exception workflow"):
            return InvoiceConversationIntent(action="teach", invoice="A")
        if "saved" in text and text.endswith("invoice c"):
            # Replay the two decisions observed from the live model on the C requests.
            return InvoiceConversationIntent(
                action="run" if text.startswith("run ") else "reuse", invoice="invoice C"
            )
        if text in {"validate on invoice b", "can we try it on b?", "b"}:
            return InvoiceConversationIntent(action="validate", invoice="B")
        if text.startswith("validate on invoice a"):
            assert "A-overdue" not in message and "RECEIPT-A" not in message
            return InvoiceConversationIntent(action="validate", invoice="A")
        if text == "validate on invoice":
            return InvoiceConversationIntent(action="validate", invoice=None)
        if text == "what does erp stand for?":
            return InvoiceConversationIntent(action="company", invoice=None)
        if text == "could you explain why those lines appeared?":
            assert context["awaiting"] == "expectation"
            raise CodexCliProviderError("Simulated interpreter outage")
        if text == "what did you do so far?":
            assert context["awaiting"] == "expectation"
            return InvoiceConversationIntent(
                action="read",
                invoice=None,
                reply="I read the ERP export for the second invoice. The test is waiting for you.",
            )
        if text == "can we check that against the same invoice again?" or any(
            phrase in text for phrase in ("what should", "what we should", "should we")
        ):
            available = context["available"]
            assert available, context
            return InvoiceConversationIntent(
                action="advice",
                # A real-model reply mentioned the current invoice during advice.
                invoice="ERP-INVOICE-A",
                reply="This keeps the decision tied to the reviewed workflow.",
                next_action=available[0],
            )
        report = context.get("report")
        if report:
            findings = " and ".join(
                f"{row['line_id']} is short {row['gap']} {row['unit']}" for row in report["rows"]
            )
            rule = (
                "I counted shortages even within the grace period."
                if report["grace_rule"] == "all_positive"
                else "I applied the reviewed deadline rule."
            )
            return InvoiceConversationIntent(
                action="read",
                invoice=None,
                reply=f"I compared the billed quantities with posted receipts. {findings}. {rule}",
            )
        return InvoiceConversationIntent(
            action="clarify",
            invoice=None,
            reply="What would you like to do with the plan?",
        )

    def propose(self, request):
        message = request.employee_message or request.instruction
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
        assert candidate.outputs == (
            "A verified local exception report with exact source receipt references.",
        )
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
        self.author = Author()
        self.ask = Ask(self.author)
        self.work = GenericWorkModel(SimpleNamespace(procedures={}))

    @staticmethod
    def usage():
        return {"physical_model_calls": 0}
