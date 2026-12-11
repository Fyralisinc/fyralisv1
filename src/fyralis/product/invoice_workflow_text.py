"""Guide invoice work in Ask and translate confirmed instructions into native commands."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, JsonValue

from fyralis.app import WorkflowAuthoringService, WorkflowCommand, intent_digest, invoice_rows
from fyralis.execution import AskPreparationContext, InvoiceConversationIntent, PreparationCommand
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ERP_RESOURCE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    ArtifactRef,
    InvoiceChoice,
    InvoiceReport,
    InvoiceReportRow,
    canonical_json,
    invoice_facts,
    list_invoices,
)

_INVOICE = r"[\w.:/@-]+"
_INVOICE_MENTION = re.compile(r"(?:erp\s+)?invoice\s+(" + _INVOICE + r")", re.I)
_TEACH = re.compile(
    r"create (?:a |an |new )?.*\bworkflow\b.*\bon invoice (?P<invoice>" + _INVOICE + r")", re.I
)
_REUSE = re.compile(
    r"run (?:the |my |our )?saved (?:method|workflow|.+?) on invoice (?P<invoice>"
    + _INVOICE
    + r")",
    re.I,
)
_VALIDATE = re.compile(
    r"(?:validate|test)(?: this(?: workflow| method)?| the (?:workflow|method))?"
    r"(?: on invoice(?: (?P<invoice>" + _INVOICE + r"))?)?"
    r"(?:[. ]+expect (?P<rows>.+))?",
    re.I | re.S,
)
_ROW = re.compile(
    r"(?P<line>[\w.:/-]+)\s*,?\s+(?P<gap>\d+(?:\.\d+)?)\s*(?P<unit>tonnes?|t)"
    r"\s*[, ]\s*(?:from )?receipts?\s+(?P<receipts>[\w.:/-]+(?:\s*,\s*[\w.:/-]+)*)",
    re.I,
)
_POLITE_REQUEST = re.compile(r"^(?:could|would) you\s+", re.I)
_RUN = re.compile(
    r"(?:(?:could|would) you )?(?:go ahead and )?(?:run|start) "
    r"(?:this (?:plan|trial)|the (?:(?:reviewed|revised|corrected) plan|plan|trial|revised version)"
    r"|it)"
    r"(?: on invoice (?P<invoice>" + _INVOICE + r"))?",
    re.I,
)
_SAVE = re.compile(
    r"(?:(?:could|would) you )?(?:save (?:this |the )?(?:corrected )?(?:method|workflow)"
    r"(?: for (?:future use|future invoices|next time))?"
    r"|(?:save|keep) (?:this|it) for next time|use this method next time)",
    re.I,
)
_CONTINUE = re.compile(r"continue(?: the (?:recorded instruction|plan))?", re.I)
_ANSWER = re.compile(r"answer:\s*(.+)", re.I | re.S)
_CONFIRM = re.compile(
    r"(?:yes(?:[, ]+(?:please|that(?: is|'s) right|go ahead|test it))?|"
    r"that(?: is|'s) right|go ahead|looks right|correct)",
    re.I,
)
_NATIVE_INVOICE_INPUT = re.compile(r"\binvoice\s*=", re.I)
_FRESH_WORKFLOW = re.compile(
    r"^(?:(?:can|could|would) (?:you|we) )?(?:help me )?"
    r"(?:create|build|make|set up|run|use|apply)\b.*\b(?:workflow|method|saved)\b",
    re.I | re.S,
)


class InvoiceWorkflowBasis(Contract):
    authoring_id: str = Field(pattern=r"^workflow:[a-f0-9]{32}$")
    revision: int = Field(ge=1)
    review_digest: str | None = Field(pattern=r"^[a-f0-9]{64}$")


class InvoiceValidationPreview(Contract):
    """Private proposed expectation bound to this review and the first report's cutoff."""

    basis: InvoiceWorkflowBasis
    invoice: ArtifactRef
    as_of: datetime
    rows: tuple[InvoiceReportRow, ...]


class InvoiceWorkflowReadback(Contract):
    """Original report and ERP source supporting a saved conversational answer."""

    report: ArtifactRef
    source: ArtifactRef
    independent: bool


class InvoiceWorkflowTurn(Contract):
    """A server-issued Ask turn. The read path never executes it."""

    workflow_id: str | None = None
    kind: Literal["teach", "reuse", "command", "read", "route", "routing", "company"] = "read"
    preparation: PreparationCommand | None = None
    command: WorkflowCommand | None = None
    message: str | None = None
    awaiting_invoice: bool = False
    preview: InvoiceValidationPreview | None = None
    readback: InvoiceWorkflowReadback | None = None


def plan_invoice_workflow(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    text: str,
    request_id: str,
    basis: InvoiceWorkflowBasis | None,
    previous: InvoiceWorkflowTurn | None = None,
    interpreted: InvoiceConversationIntent | None = None,
    *,
    observed: dict[str, Any] | None = None,
) -> InvoiceWorkflowTurn | None:
    text = re.sub(r"^please\s+", "", text.strip(), flags=re.I)
    question = text.endswith("?")
    text = text.rstrip(".!?").rstrip()
    validation = _VALIDATE.fullmatch(text)
    has_expected_labels = bool(
        re.match(r"(?:validate|test)\b", text, re.I) and re.search(r"\bexpect", text, re.I)
    )
    if interpreted is None:
        candidate = (
            basis is not None
            or has_expected_labels
            or (
                _FRESH_WORKFLOW.search(text)
                and not _NATIVE_INVOICE_INPUT.search(text)
                and re.search(r"\binvoices?\b", text, re.I)
            )
        )
        if not candidate:
            return None
        return InvoiceWorkflowTurn(workflow_id=basis.authoring_id if basis else None, kind="route")
    action = interpreted.action
    saved_request = _REUSE.fullmatch(text) if not question else None
    if action == "run" and saved_request is not None:
        action = "reuse"
    hint = interpreted.invoice if action in {"teach", "reuse", "validate"} else None
    if has_expected_labels and (basis is None or question):
        raise ValueError(
            "Open the reviewed workflow and state the invoice and expected rows to test."
        )
    if hint and not re.search(r"(?<![\w-])" + re.escape(hint) + r"(?![\w-])", text, re.I):
        raise ValueError("Which ERP invoice should I use?")
    if action == "company":
        return InvoiceWorkflowTurn(kind="company")
    start = (_TEACH.fullmatch(text) or saved_request) if not question else None
    if action in {"teach", "reuse"}:
        name = start["invoice"] if start else hint
        if name is None:
            return InvoiceWorkflowTurn(message="Which ERP invoice should I use for this workflow?")
        invoice = _invoice(service, principal, name)
        reuse = action == "reuse"
        instruction = f"{text}. Read from ERP invoices and save in Invoice reports."
        outcome = (
            "Apply the saved receiving-exception workflow to the selected ERP invoice "
            "and return its verified invoice report."
            if reuse
            else text[:2000]
        )
        prep = PreparationCommand(
            command_id=request_id,
            instruction=instruction,
            outcome=outcome,
            context=AskPreparationContext(question_run_id=request_id),
            values={
                "invoice": invoice.revision.artifact_id,
                "as_of": service.clock.now().isoformat(),
                "output_id": f"invoice-report-{intent_digest(request_id)[:16]}.json",
                "erp_workspace": ERP_RESOURCE,
                "report_workspace": REPORTS_RESOURCE,
            },
        )
        return InvoiceWorkflowTurn(
            workflow_id=service.authoring_id(principal, request_id),
            kind="reuse" if reuse else "teach",
            preparation=prep,
        )
    if basis is None:
        return _workflow_reply(None, previous, interpreted)
    if action in {"read", "advice", "clarify"}:
        return _workflow_reply(
            observed or service.read(principal, basis.authoring_id), previous, interpreted
        )
    current = service.read(principal, basis.authoring_id)
    if (current["revision"], current["review_digest"]) != (basis.revision, basis.review_digest):
        raise ValueError("The workflow changed. Read the current plan before confirming again.")
    pending = previous.preview if previous else None
    confirm = (
        action == "confirm" and pending is not None and not question and _CONFIRM.fullmatch(text)
    )
    direct_request = not question or _POLITE_REQUEST.match(text) is not None
    run = _RUN.fullmatch(text) if action == "run" and direct_request else None
    revising = action == "revise"
    saving = action == "save" and direct_request and _SAVE.fullmatch(text)
    rerunning = action == "rerun" and (current["qualification_expectation"] is not None)
    continuing = action == "continue" and not question and _CONTINUE.fullmatch(text)
    answering = _ANSWER.fullmatch(text) if action == "answer" and not question else None
    validating = action == "validate"
    change_expectation = pending is not None and action in {"include_deadline", "overdue_only"}
    if not any(
        (
            validating,
            confirm,
            change_expectation,
            run,
            revising,
            saving,
            rerunning,
            continuing,
            action == "answer",
        )
    ):
        guidance = {
            "run": "To approve and run the reviewed plan, say “Run this plan.”",
            "save": "To publish the passing version, say “Save this for next time.”",
            "confirm": "Please confirm the expected result after I show the second invoice.",
            "continue": "To continue the recorded instruction, say “Continue.”",
            "rerun": "Choose a second invoice and confirm the expected result before retrying it.",
        }
        return _workflow_reply(current, previous, interpreted, guidance=guidance.get(action))

    if (validating or saving or rerunning or confirm or change_expectation) and not current[
        "can_promote"
    ]:
        raise ValueError("Your current role cannot validate or publish invoice workflows.")
    operation: Literal[
        "advance",
        "answer",
        "revise_case",
        "revise_method",
        "approve_trial",
        "qualify_case",
        "save_method",
        "cancel",
    ]
    payload: dict[str, JsonValue] = {}
    if confirm:
        assert pending is not None
        _check_preview(service, principal, current, pending)
        operation = "qualify_case"
        payload = _qualification_payload(
            current,
            request_id,
            pending.invoice,
            [row.model_dump(mode="json") for row in pending.rows],
        )
    elif validating or change_expectation:
        if change_expectation:
            assert pending is not None
            _check_preview(service, principal, current, pending)
            return _validation_preview(
                service,
                principal,
                current,
                pending.invoice,
                include_deadline=action == "include_deadline",
            )
        else:
            name = validation["invoice"] if validation else hint
            if name is None:
                return InvoiceWorkflowTurn(
                    workflow_id=basis.authoring_id,
                    awaiting_invoice=True,
                    message=(
                        "Which invoice should I validate? "
                        "You can reply with just its number or name."
                    ),
                )
            invoice = _invoice(service, principal, name)
        if validation and validation["rows"]:
            operation = "qualify_case"
            payload = _qualification_payload(
                current, request_id, invoice.revision, _expected_rows(validation["rows"])
            )
        else:
            return _validation_preview(
                service,
                principal,
                current,
                invoice.revision,
                include_deadline=action == "include_deadline",
            )
    elif run:
        if (
            run["invoice"]
            and _invoice(service, principal, run["invoice"]).revision.artifact_id
            not in current["values"].values()
        ):
            raise ValueError("The reviewed plan is bound to a different invoice.")
        operation, payload = "approve_trial", {"values": current["values"]}
    elif revising:
        operation = "revise_method"
        output = f"invoice-report-{intent_digest(request_id)[:16]}.json"
        payload = {"message": f"{text}. Save this trial as output_id={output}."}
    elif saving:
        operation = "save_method"
        if current["draft"] is None:
            raise ValueError("Review and run the invoice plan before saving its method.")
        payload = {
            "scope": current["draft"]["limits"]["scope"],
            "trial_work_id": current["trial_work_id"],
        }
    elif rerunning:
        operation = "qualify_case"
    elif answering or action == "answer":
        if current["phase"] != "needs_input":
            raise ValueError("This workflow is not waiting for an answer.")
        operation, payload = "answer", {"message": answering[1] if answering else text}
    else:
        operation = "advance"
    return InvoiceWorkflowTurn(
        workflow_id=basis.authoring_id,
        kind="command",
        command=WorkflowCommand(
            command_id=request_id,
            expected_revision=basis.revision,
            target_digest=basis.review_digest,
            operation=operation,
            payload=payload,
        ),
    )


def model_invoice_message(message: str) -> str:
    """Do not send explicitly supplied independent labels to the interpreter."""
    if re.match(r"^\s*(?:please\s+)?(?:validate|test)\b", message, re.I):
        return re.split(r"[.\s]+expect\b", message, maxsplit=1, flags=re.I)[0]
    return message


def _report_context(
    current: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, InvoiceWorkflowReadback | None]:
    comparison = current.get("invoice_comparison")
    report = comparison["report"] if comparison else current.get("invoice_report")
    if not report:
        return None, None, None
    work = current["qualification_work"] if comparison else current["trial_work"]
    request = _report_request(work)
    report_facts = {
        "invoice_id": report["invoice_id"],
        "grace_rule": request.grace_rule,
        "rows": report["rows"][:10],
        "row_count": len(report["rows"]),
        "saved_and_verified": True,
    }
    comparison_facts = (
        {
            "matches_confirmed_result": not comparison["differences"],
            "lines_that_differ": [row["line_id"] for row in comparison["differences"][:10]],
        }
        if comparison
        else None
    )
    return (
        report_facts,
        comparison_facts,
        InvoiceWorkflowReadback(
            report=ArtifactRef.model_validate(report["report"]),
            source=ArtifactRef.model_validate(report["source"]),
            independent=comparison is not None,
        ),
    )


def invoice_conversation_context(
    current: dict[str, Any] | None, previous: InvoiceWorkflowTurn | None
) -> dict[str, Any]:
    if current is None:
        return {
            "phase": "no_active_workflow",
            "available": ["create a workflow on a named ERP invoice", "run a saved workflow"],
        }
    pending = _pending_preview(current, previous)
    report, comparison, _ = _report_context(current)
    phase = current["phase"]
    status = current["qualification_status"]
    saved = current["method"]
    available = []
    if pending is not None and current["can_promote"]:
        available.append("confirm or change the suggested result before running the second test")
    elif previous and previous.awaiting_invoice and current["can_promote"]:
        available.append("name which different invoice to test")
    elif phase == "review" and current["can_continue"]:
        available.append("review, change, or explicitly approve and run the plan")
    elif phase == "needs_input" and current["question"]:
        available.append("answer the open question")
    elif phase == "save_review" and current["can_promote"]:
        if status in {"starting", "queued", "running"}:
            available.append("wait for the independent test to finish before publishing")
        elif comparison and comparison["matches_confirmed_result"]:
            available.append("explicitly save this passing version or change the method")
        elif comparison:
            available.append(
                "correct the rule and retest against the saved expectation before saving"
            )
        elif current["qualification_expectation"]:
            available.append("retry the independent test against the saved expectation")
        else:
            available.append("try the workflow on a different invoice before saving it")
    elif phase == "blocked" and current["can_continue"]:
        available.append("address the recorded blocker before asking to continue")
    elif saved and current["can_continue"]:
        available.append("reuse the saved version on another ERP invoice")
    return {
        "phase": phase,
        "trial_status": (current["trial_work"] or {}).get("status"),
        "qualification_status": status,
        "awaiting": (
            "expectation"
            if pending
            else "invoice"
            if previous and previous.awaiting_invoice
            else None
        ),
        "has_expectation": current["qualification_expectation"] is not None,
        "independent_validation_needed": (
            current.get("requires_qualification_case", True)
            and saved is None
            and (not comparison or not comparison["matches_confirmed_result"])
        ),
        "can_continue": current["can_continue"],
        "can_promote": current["can_promote"],
        "can_author": current["can_author"],
        "open_question": current["question"],
        "blocker": current["message"] if phase == "blocked" else None,
        "saved_version": saved["capability_version"] if saved else None,
        "plan_steps": [step["action"] for step in current["draft"]["method"]["steps"][:10]]
        if current["draft"]
        else [],
        "report": report,
        "comparison": comparison,
        "available": available,
    }


def _pending_preview(
    current: dict[str, Any], previous: InvoiceWorkflowTurn | None
) -> InvoiceValidationPreview | None:
    preview = previous.preview if previous else None
    if preview is None or (
        current["authoring_id"],
        current["revision"],
        current["review_digest"],
    ) != (preview.basis.authoring_id, preview.basis.revision, preview.basis.review_digest):
        return None
    return preview


def _workflow_reply(
    current: dict[str, Any] | None,
    previous: InvoiceWorkflowTurn | None,
    intent: InvoiceConversationIntent,
    *,
    guidance: str | None = None,
) -> InvoiceWorkflowTurn:
    message = guidance or intent.reply
    if not message or not message.strip():
        raise ValueError("Ask did not receive an answer for this question. Send it again to retry.")
    if current is None:
        return InvoiceWorkflowTurn(message=message)
    if intent.action == "advice":
        available = invoice_conversation_context(current, previous)["available"]
        if available:
            if intent.next_action in available:
                message = f"{message} Next, {intent.next_action}."
            else:
                action = available[0]
                message = action[0].upper() + action[1:] + "."
    _, _, readback = _report_context(current)
    return InvoiceWorkflowTurn(
        workflow_id=current["authoring_id"],
        message=message,
        readback=readback,
        awaiting_invoice=bool(previous and previous.awaiting_invoice),
        preview=_pending_preview(current, previous),
    )


def _report_request(work: dict[str, Any]) -> InvoiceReport:
    result = next(
        entry
        for entry in work["results"]
        if entry["tool"] == REPORT_INVOICE.model_dump(mode="json")
        and entry["status"] == "completed"
        and entry["data_json"] is not None
        and entry["command_id"] not in work["invalidated_commands"]
    )
    invocation = next(
        entry for entry in work["invocations"] if entry["command_id"] == result["command_id"]
    )
    return InvoiceReport.model_validate_json(invocation["arguments_json"])


def _report_cutoff(current: dict[str, Any]) -> datetime:
    if current["phase"] != "save_review" or not current["invoice_report"]:
        raise ValueError("Finish the first invoice run before testing a different invoice.")
    return _report_request(current["trial_work"]).as_of


def _check_preview(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    current: dict[str, Any],
    preview: InvoiceValidationPreview,
) -> None:
    if (
        current["qualification_expectation"] is not None
        or (current["authoring_id"], current["revision"], current["review_digest"])
        != (preview.basis.authoring_id, preview.basis.revision, preview.basis.review_digest)
        or preview.as_of != _report_cutoff(current)
        or not service.host.artifacts.is_current(principal, preview.invoice)
    ):
        raise ValueError(
            "The invoice or review changed since that preview. Ask me to show it again."
        )


def _validation_preview(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    current: dict[str, Any],
    invoice: ArtifactRef,
    *,
    include_deadline: bool,
) -> InvoiceWorkflowTurn:
    if current["qualification_expectation"] is not None:
        return InvoiceWorkflowTurn(
            workflow_id=current["authoring_id"],
            message=(
                "This workflow already has a confirmed second invoice. "
                "You can ask me to retry that test."
            ),
        )
    cutoff = _report_cutoff(current)
    facts = invoice_facts(service.host.artifacts, principal, invoice, cutoff)
    if facts.invoice_id == current["invoice_report"]["invoice_id"]:
        raise ValueError("Choose a different ERP invoice for independent validation.")
    overdue: list[InvoiceReportRow] = []
    boundary: list[InvoiceReportRow] = []
    for line in facts.lines:
        if Decimal(line.gap) <= 0 or line.grace_deadline > cutoff:
            continue
        row = InvoiceReportRow(
            line_id=line.line_id, gap=line.gap, receipt_ids=tuple(line.receipt_rows)
        )
        (overdue if line.grace_deadline < cutoff else boundary).append(row)
    if len(overdue) + len(boundary) > 10:
        raise ValueError(
            "This invoice has more lines than I can show in one review. Choose a smaller invoice."
        )

    def describe(rows: list[InvoiceReportRow]) -> str:
        return "; ".join(
            f"{row.line_id} is short {row.gap} t"
            + (f" (receipts {', '.join(row.receipt_ids)})" if row.receipt_ids else "")
            for row in rows
        )

    evidence = f"I checked the ERP export for {facts.invoice_id}. "
    evidence += (
        f"Already overdue: {describe(overdue)}." if overdue else "No lines are already overdue."
    )
    if boundary:
        evidence += f" Still at the grace deadline: {describe(boundary)}."
    expectation = (
        "Should the test expect both overdue lines and lines at the deadline?"
        if include_deadline
        else "Should the test expect only the overdue lines?"
    )
    return InvoiceWorkflowTurn(
        workflow_id=current["authoring_id"],
        message=f"{evidence} {expectation}",
        preview=InvoiceValidationPreview(
            basis=InvoiceWorkflowBasis(
                authoring_id=current["authoring_id"],
                revision=current["revision"],
                review_digest=current["review_digest"],
            ),
            invoice=invoice,
            as_of=cutoff,
            rows=tuple(overdue + boundary if include_deadline else overdue),
        ),
    )


def _qualification_payload(
    current: dict[str, Any],
    request_id: str,
    invoice: ArtifactRef,
    rows: list[dict[str, JsonValue]],
) -> dict[str, JsonValue]:
    binding = current["invoice_qualification"] or {}
    if not {"invoice_slot", "output_slot", "resource_id"} <= binding.keys():
        raise ValueError("Run the reviewed invoice plan before validating another invoice.")
    output = f"independent-report-{intent_digest(request_id)[:16]}.json"
    return {
        "invoice_revision": invoice.logical_revision,
        "values": {
            binding["invoice_slot"]: invoice.artifact_id,
            binding["output_slot"]: output,
        },
        "expected_artifacts": [
            {
                "resource_id": binding["resource_id"],
                "artifact_id": output,
                "format": "json",
                "expected_json": canonical_json(invoice_rows(rows)),
            }
        ],
    }


def _invoice(
    service: WorkflowAuthoringService, principal: PrincipalContext, name: str
) -> InvoiceChoice:
    name = name.casefold().strip().rstrip(".")
    mention = _INVOICE_MENTION.fullmatch(name)
    labels = {name, mention[1]} if mention else {name}
    matches: list[InvoiceChoice] = []
    offset = 0
    while True:
        page = list_invoices(service.host.artifacts, principal, ERP_RESOURCE, offset=offset)
        matches.extend(
            row
            for row in page.invoices
            if labels
            & {
                row.invoice_id.casefold(),
                row.invoice_id.casefold().removeprefix("erp-invoice-"),
            }
        )
        if page.next_offset is None:
            break
        offset = page.next_offset
    if len(matches) != 1:
        raise ValueError(
            "Name one accessible ERP invoice. "
            "If the short name is ambiguous, use its full invoice ID."
        )
    return matches[0]


def _expected_rows(text: str) -> list[dict[str, JsonValue]]:
    rows = []
    for line in re.split(r"[;\n]", text):
        match = _ROW.fullmatch(line.strip())
        if match is None:
            raise ValueError(
                "Use one expected line per row, for example B-overdue, 2 t, receipt RECEIPT-B-103."
            )
        rows.append(
            {
                "line_id": match["line"],
                "gap": match["gap"],
                "unit": "t",
                "receipt_ids": [receipt.strip() for receipt in match["receipts"].split(",")],
            }
        )
    return invoice_rows(rows)
