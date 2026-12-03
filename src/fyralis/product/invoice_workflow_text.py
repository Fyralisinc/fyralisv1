"""Guide invoice work in Ask and translate confirmed instructions into native commands."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, JsonValue

from fyralis.app.workflow_authoring import WorkflowAuthoringService, WorkflowCommand
from fyralis.app.workflow_authoring_store import intent_digest
from fyralis.app.workflow_qualification import invoice_rows
from fyralis.connectors.operations.jagadamba_invoice import (
    ERP_RESOURCE,
    REPORT_INVOICE,
    REPORTS_RESOURCE,
    InvoiceChoice,
    InvoiceReport,
    InvoiceReportRow,
    invoice_facts,
    list_invoices,
)
from fyralis.execution import PreparationCommand
from fyralis.execution.preparation_contracts import AskPreparationContext
from fyralis.foundation import Contract, PrincipalContext
from fyralis.providers.workflow_authoring import InvoiceConversationIntent
from fyralis.tools import ArtifactRef, canonical_json

_INVOICE = r"[\w.:/@-]+"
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
_REVISE = re.compile(
    r"(?:change|correct|update|revise)\b.*\b(?:method|workflow|rule|future)\b", re.I
)
_RULE = re.compile(r"(?:only include|include|exclude)\b.*\b(?:deadline|grace period)\b", re.I)
_RUN = re.compile(
    r"(?:go ahead and )?run (?:this (?:plan|trial)|the (?:plan|trial|revised version)|it)"
    r"(?: on invoice (?P<invoice>" + _INVOICE + r"))?",
    re.I,
)
_SAVE = re.compile(
    r"(?:save (?:this |the )?(?:corrected )?(?:method|workflow)"
    r"(?: for (?:future use|future invoices|next time))?"
    r"|(?:save|keep) (?:this|it) for next time|use this method next time)",
    re.I,
)
_RERUN = re.compile(r"(?:rerun|retry) (?:the )?(?:independent (?:case|test)|validation)", re.I)
_SHOW = re.compile(
    r"(?:show (?:me )?(?:the )?(?:result|report|validation|status)|what did (?:it|the trial) find)",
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
    kind: Literal["teach", "reuse", "command", "read", "route", "routing"] = "read"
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
) -> InvoiceWorkflowTurn | None:
    text = re.sub(r"^please\s+", "", text.strip(), flags=re.I)
    question = text.endswith("?")
    text = text.rstrip(".!?").rstrip()
    validation = _VALIDATE.fullmatch(text)
    has_expected_labels = bool(
        re.match(r"(?:validate|test)\b", text, re.I) and re.search(r"\bexpect", text, re.I)
    )
    if has_expected_labels and (basis is None or question):
        raise ValueError(
            "Open the reviewed workflow and state the invoice and expected rows to test."
        )
    action = interpreted.action if interpreted else None
    hint = interpreted.invoice if interpreted else None
    if hint and not re.search(r"(?<![\w-])" + re.escape(hint) + r"(?![\w-])", text, re.I):
        raise ValueError("Which ERP invoice should I use?")
    start = (_TEACH.fullmatch(text) or _REUSE.fullmatch(text)) if not question else None
    if start or action in {"teach", "reuse"}:
        name = start["invoice"] if start else hint
        if name is None:
            return InvoiceWorkflowTurn(message="Which ERP invoice should I use for this workflow?")
        invoice = _invoice(service, principal, name)
        reuse = action == "reuse" or (start is not None and start.re is _REUSE)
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
        if (
            interpreted is None
            and _FRESH_WORKFLOW.search(text)
            and not _NATIVE_INVOICE_INPUT.search(text)
            and re.search(r"\binvoices?\b", text, re.I)
            and callable(getattr(service.model, "interpret_invoice_conversation", None))
        ):
            return InvoiceWorkflowTurn(kind="route")
        if interpreted is not None:
            return InvoiceWorkflowTurn(
                message="Tell me which invoice and what you want the workflow to do."
            )
        return None

    current = service.read(principal, basis.authoring_id)
    if _SHOW.fullmatch(text) or action == "read":
        return _explain_workflow(current, previous)
    if (current["revision"], current["review_digest"]) != (basis.revision, basis.review_digest):
        raise ValueError("The workflow changed. Read the current plan before confirming again.")
    pending = previous.preview if previous else None
    confirm = pending is not None and not question and _CONFIRM.fullmatch(text)
    run = None if question else _RUN.fullmatch(text)
    revising = action == "revise" or (not question and (_REVISE.match(text) or _RULE.match(text)))
    saving = not question and _SAVE.fullmatch(text)
    rerunning = action == "rerun" or (not question and _RERUN.fullmatch(text))
    continuing = not question and _CONTINUE.fullmatch(text)
    answering = _ANSWER.fullmatch(text) if not question else None
    validating = validation is not None or action == "validate"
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
            answering,
            action == "answer",
        )
    ):
        if has_expected_labels:
            raise ValueError("Choose a different ERP invoice so I can suggest the expected result.")
        if interpreted is None and callable(
            getattr(service.model, "interpret_invoice_conversation", None)
        ):
            if current["selection_only"]:
                return None
            return InvoiceWorkflowTurn(workflow_id=basis.authoring_id, kind="route")
        return _explain_workflow(current, previous) if interpreted else None

    if (validating or saving or rerunning or confirm or change_expectation) and not current[
        "can_promote"
    ]:
        raise ValueError("Your current role cannot validate or publish invoice workflows.")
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


def _explain_workflow(current: dict, previous: InvoiceWorkflowTurn | None) -> InvoiceWorkflowTurn:
    workflow_id = current["authoring_id"]
    if previous and previous.preview is not None:
        preview = previous.preview
        if (current["revision"], current["review_digest"]) == (
            preview.basis.revision,
            preview.basis.review_digest,
        ):
            return InvoiceWorkflowTurn(
                workflow_id=workflow_id,
                message=(
                    "I read the ERP export for the second invoice to suggest an expected result. "
                    "I will run the test after you confirm what to expect."
                ),
                preview=preview,
            )
    if previous and previous.awaiting_invoice:
        return InvoiceWorkflowTurn(
            workflow_id=workflow_id,
            message="I am waiting for the invoice you want to use for the second test.",
            awaiting_invoice=True,
        )
    comparison = current.get("invoice_comparison")
    report = comparison["report"] if comparison else current.get("invoice_report")
    if report:
        work = current["qualification_work"] if comparison else current["trial_work"]
        rule = {
            "all_positive": "I counted every shortage, even within the grace period.",
            "at_or_after": "I counted shortages at or past the grace deadline.",
            "after": "I counted only shortages whose grace deadline had already passed.",
        }[_report_request(work).grace_rule]
        rows = report["rows"]
        listed = ", ".join(f"{r['line_id']} is short {r['gap']} {r['unit']}" for r in rows[:3])
        findings = f"The report found that {listed}." if listed else "No lines matched that rule."
        if len(rows) > 3:
            findings += " The report below has the full list."
        verdict = ""
        if comparison:
            verdict = (
                " The report differed from the result you confirmed for the test."
                if comparison["differences"]
                else " The report matched the result you confirmed."
            )
        return InvoiceWorkflowTurn(
            workflow_id=workflow_id,
            message=(
                f"I compared the billed quantities on {report['invoice_id']} with the "
                f"posted receipts in the ERP export. {rule} {findings} "
                f"I saved the report and verified it against the export.{verdict}"
            ),
            readback=InvoiceWorkflowReadback(
                report=ArtifactRef.model_validate(report["report"]),
                source=ArtifactRef.model_validate(report["source"]),
                independent=comparison is not None,
            ),
        )
    if current["phase"] == "review":
        message = "I prepared the plan below for review. It needs your approval before it runs."
    elif current["question"] or current["message"]:
        message = current["question"] or current["message"]
    else:
        message = "This workflow has no verified invoice report yet."
    return InvoiceWorkflowTurn(workflow_id=workflow_id, message=message)


def _report_request(work: dict) -> InvoiceReport:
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


def _report_cutoff(current: dict) -> datetime:
    if current["phase"] != "save_review" or not current["invoice_report"]:
        raise ValueError("Finish the first invoice run before testing a different invoice.")
    return _report_request(current["trial_work"]).as_of


def _check_preview(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    current: dict,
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
    current: dict,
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
    overdue = []
    boundary = []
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
    current: dict,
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
    name = name.casefold().rstrip(".")
    matches = []
    offset = 0
    while True:
        page = list_invoices(service.host.artifacts, principal, ERP_RESOURCE, offset=offset)
        matches.extend(
            row
            for row in page.invoices
            if name
            in {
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
