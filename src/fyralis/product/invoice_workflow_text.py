"""Translate explicit invoice workflow instructions into signed native commands."""

import re
from typing import Literal

from pydantic import Field, JsonValue

from fyralis.app.workflow_authoring import WorkflowAuthoringService, WorkflowCommand
from fyralis.app.workflow_authoring_store import intent_digest
from fyralis.app.workflow_qualification import invoice_rows
from fyralis.connectors.operations.jagadamba_invoice import (
    ERP_RESOURCE,
    REPORTS_RESOURCE,
    InvoiceChoice,
    list_invoices,
)
from fyralis.execution import PreparationCommand
from fyralis.execution.preparation_contracts import AskPreparationContext
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import canonical_json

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
    r"run (?:this (?:plan|trial)|the trial|it)(?: on invoice (?P<invoice>" + _INVOICE + r"))?", re.I
)
_SAVE = re.compile(
    r"(?:save (?:this |the )?(?:corrected )?(?:method|workflow)"
    r"(?: for (?:future use|future invoices|next time))?|use this method next time)",
    re.I,
)
_RERUN = re.compile(r"(?:rerun|retry) (?:the )?(?:independent (?:case|test)|validation)", re.I)
_SHOW = re.compile(
    r"(?:show (?:me )?(?:the )?(?:result|report|validation|status)|what did (?:it|the trial) find)",
    re.I,
)
_CONTINUE = re.compile(r"continue(?: the (?:recorded instruction|plan))?", re.I)
_ANSWER = re.compile(r"answer:\s*(.+)", re.I | re.S)


class InvoiceWorkflowBasis(Contract):
    authoring_id: str = Field(pattern=r"^workflow:[a-f0-9]{32}$")
    revision: int = Field(ge=1)
    review_digest: str | None = Field(pattern=r"^[a-f0-9]{64}$")


class InvoiceWorkflowTurn(Contract):
    """A server-issued Ask turn. The read path never executes it."""

    workflow_id: str | None = None
    kind: Literal["teach", "reuse", "command", "read"] = "read"
    preparation: PreparationCommand | None = None
    command: WorkflowCommand | None = None
    message: str | None = None


def plan_invoice_workflow(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    text: str,
    request_id: str,
    basis: InvoiceWorkflowBasis | None,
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
    if question and not (validation or _SHOW.fullmatch(text)):
        return None
    start = _TEACH.fullmatch(text) or _REUSE.fullmatch(text)
    if start:
        invoice = _invoice(service, principal, start["invoice"])
        instruction = f"{text}. Read from ERP invoices and save in Invoice reports."
        prep = PreparationCommand(
            command_id=request_id,
            instruction=instruction,
            outcome=text[:2000],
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
            kind="teach" if start.re is _TEACH else "reuse",
            preparation=prep,
        )
    if basis is None:
        return None
    run = _RUN.fullmatch(text)
    revising = _REVISE.match(text) or _RULE.match(text)
    saving, rerunning = _SAVE.fullmatch(text), _RERUN.fullmatch(text)
    showing, continuing = _SHOW.fullmatch(text), _CONTINUE.fullmatch(text)
    answering = _ANSWER.fullmatch(text)
    if not any((validation, run, revising, saving, rerunning, showing, continuing, answering)):
        if has_expected_labels:
            raise ValueError(
                "Type “Validate on invoice” with its ID, then “Expect” and the expected rows."
            )
        return None
    current = service.read(principal, basis.authoring_id)
    if showing:
        return InvoiceWorkflowTurn(workflow_id=basis.authoring_id)
    if (current["revision"], current["review_digest"]) != (basis.revision, basis.review_digest):
        raise ValueError("The workflow changed. Read the current plan before confirming again.")
    if (validation or saving or rerunning) and not current["can_promote"]:
        raise ValueError("Your current role cannot validate or publish invoice workflows.")
    payload: dict[str, JsonValue] = {}
    if validation:
        if validation["invoice"] is None:
            return InvoiceWorkflowTurn(
                workflow_id=basis.authoring_id,
                message=(
                    "Which invoice should I validate? Include its ID in your next message, "
                    "for example “Validate on invoice 1042.”"
                ),
            )
        if validation["rows"] is None:
            return InvoiceWorkflowTurn(
                workflow_id=basis.authoring_id,
                message=(
                    f"Type “Validate on invoice {validation['invoice']}. "
                    "Expect line-id, 2 t, receipt RECEIPT-ID.” "
                    "Include each expected line, with one line per row."
                ),
            )
        invoice = _invoice(service, principal, validation["invoice"])
        binding = current["invoice_qualification"] or {}
        if not {"invoice_slot", "output_slot", "resource_id"} <= binding.keys():
            raise ValueError("Run the reviewed invoice plan before validating another invoice.")
        output = f"independent-report-{intent_digest(request_id)[:16]}.json"
        operation = "qualify_case"
        payload = {
            "invoice_revision": invoice.revision.logical_revision,
            "values": {
                binding["invoice_slot"]: invoice.revision.artifact_id,
                binding["output_slot"]: output,
            },
            "expected_artifacts": [
                {
                    "resource_id": binding["resource_id"],
                    "artifact_id": output,
                    "format": "json",
                    "expected_json": canonical_json(_expected_rows(validation["rows"])),
                }
            ],
        }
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
    elif answering:
        if current["phase"] != "needs_input":
            raise ValueError("This workflow is not waiting for an answer.")
        operation, payload = "answer", {"message": answering[1]}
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
