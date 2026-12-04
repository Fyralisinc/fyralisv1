"""An explicit Finance request for a fixed invoice reconciliation in native Work."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from pydantic import Field

from fyralis.connectors import jagadamba_invoice, jagadamba_review
from fyralis.execution import (
    ArgumentConstraint,
    ArgumentHandoff,
    BoundStep,
    CompletionCheck,
    InvocationInputReference,
    StepRequirement,
    WorkContext,
    WorkDecision,
    WorkFrame,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkService,
    WorkWait,
)
from fyralis.foundation import PrincipalContext
from fyralis.tools import ArtifactStore, ToolInvocation, ToolRef, ToolRejected, canonical_json

_PREFIX = "invoice-reconciliation:"
_METHOD = "jagadamba-invoice-reconciliation"
ERP_RESOURCE = jagadamba_invoice.ERP_RESOURCE
REPORTS_RESOURCE = jagadamba_invoice.REPORTS_RESOURCE
REPORT_INVOICE = jagadamba_invoice.REPORT_INVOICE
VERIFY_INVOICE = jagadamba_invoice.VERIFY_INVOICE
REVIEW_INVOICE_MEDIA = jagadamba_review.REVIEW_INVOICE_MEDIA
_SCOPE = frozenset({ERP_RESOURCE, REPORTS_RESOURCE})
_TOOLS = (REVIEW_INVOICE_MEDIA, REPORT_INVOICE, VERIFY_INVOICE)
_STEPS = ("review-media", "save-report", "verify-report")


class ReconciliationQuery(jagadamba_invoice.InvoiceQuery):
    invoice_revision: Annotated[int, Field(ge=1)]


class InvoiceReconciliation:
    """Install the fixed procedure only for an existing signed Finance profile."""

    def __init__(
        self,
        work: WorkService,
        artifacts: ArtifactStore,
        *,
        can_request: Callable[[PrincipalContext], bool],
        deadline: datetime,
        max_decisions: int,
        max_tool_calls: int,
        document_only: bool = False,
    ):
        self.work = work
        self.artifacts = artifacts
        self.can_request = can_request
        self.document_only = document_only
        self.deadline = deadline
        self.max_decisions = min(max_decisions, 24)
        self.max_tool_calls = min(max_tool_calls, 10)
        previous_authorize = self.work.authorize
        previous_model = self.work.runner.model

        def authorize(principal: PrincipalContext, request: WorkRequest) -> bool:
            if not request.command_id.startswith(_PREFIX):
                return previous_authorize(principal, request)
            try:
                query = self._query(request)
                photo = self._document_only(request)
                return (not photo or self.document_only) and request == self._request(
                    principal, query, document_only=photo
                )
            except (PermissionError, LookupError, ValueError, ToolRejected):
                return False

        class ReviewedModel:
            def next(self, context: WorkContext) -> WorkDecision:
                if context.frame.request.command_id.startswith(_PREFIX):
                    return InvoiceReconciliation._next(context)
                return previous_model.next(context)

        self.work.authorize = authorize
        self.work.runner.model = ReviewedModel()

    def start(self, principal: PrincipalContext, query: ReconciliationQuery) -> WorkFrame:
        request = self._request(principal, query, document_only=self.document_only)
        return self.work.submit(principal, request)

    @staticmethod
    def _document_only(request: WorkRequest) -> bool:
        return any(c.key == "review" and c.pointer == "/document_reviewed" for c in request.checks)

    def _request(
        self, principal: PrincipalContext, query: ReconciliationQuery, *, document_only: bool
    ) -> WorkRequest:
        if not self.can_request(principal):
            raise PermissionError("Invoice reconciliation requires a Finance session")
        tools = {
            item.tool: set(item.resource_ids)
            for item in self.work.runner.dispatcher.discover(principal, refs=frozenset(_TOOLS))
        }
        for tool, scope in zip(_TOOLS, ({ERP_RESOURCE}, _SCOPE, _SCOPE), strict=True):
            if not scope <= tools.get(tool, set()):
                raise PermissionError("Current tool grants do not cover this reconciliation")
        ref = jagadamba_invoice.resolve_invoice(
            self.artifacts, principal, query.invoice, query.invoice_revision
        )
        jagadamba_invoice.require_report_cutoff(
            jagadamba_invoice.load_invoice(self.artifacts, principal, ref), query.as_of
        )
        values = query.model_dump(mode="json")
        intent = [str(principal.tenant_id), str(principal.principal_id), values]
        if document_only:
            intent.append("reviewed_document")
        identity = hashlib.sha256(canonical_json(intent).encode()).hexdigest()
        report = {**values, "grace_rule": "after", "output_id": "reconciliation-" + identity}
        fields = (values, report, {"request": report})
        bindings = tuple(
            BoundStep(
                capability_id=_METHOD,
                capability_version=1,
                local_step_key=step,
                key=step,
                tools=(tool,),
            )
            for step, tool in zip(_STEPS, _TOOLS, strict=True)
        )
        return WorkRequest(
            command_id=_PREFIX + identity,
            instruction_digest=identity,
            outcome=(
                "Check the reviewed document and verify the ERP report."
                if document_only
                else "Check the reviewed invoice and voice note. Verify the ERP report."
            ),
            resource_ids=_SCOPE,
            checks=(
                CompletionCheck(
                    key="review",
                    description=(
                        "Finance reviewed a linked document"
                        if document_only
                        else "Invoice original and voice note are reviewed"
                    ),
                    tool=REVIEW_INVOICE_MEDIA,
                    resource_ids=frozenset({ERP_RESOURCE}),
                    pointer="/document_reviewed" if document_only else "/ready",
                    equals_json="true",
                ),
                CompletionCheck(
                    key="report",
                    description="Exact saved report passes independent ERP readback",
                    tool=VERIFY_INVOICE,
                    resource_ids=_SCOPE,
                    pointer="/valid",
                    equals_json="true",
                ),
            ),
            tools=_TOOLS,
            max_model_calls=self.max_decisions,
            max_tool_calls=self.max_tool_calls,
            deadline=self.deadline,
            step_bindings=bindings,
            step_requirements=(
                StepRequirement(step_key=_STEPS[0], readiness_checks=("review",)),
                StepRequirement(step_key=_STEPS[1], depends_on=(_STEPS[0],)),
                StepRequirement(
                    step_key=_STEPS[2], depends_on=(_STEPS[1],), readiness_checks=("report",)
                ),
            ),
            argument_constraints=tuple(
                ArgumentConstraint(
                    step_key=step, tool=tool, pointer="/" + name, equals_json=canonical_json(value)
                )
                for step, tool, args in zip(_STEPS, _TOOLS, fields, strict=True)
                for name, value in args.items()
            ),
            handoffs=(
                ArgumentHandoff(
                    source_step=_STEPS[1],
                    source_tool=REPORT_INVOICE,
                    output_pointer="/artifacts/0",
                    target_step=_STEPS[2],
                    target_tool=VERIFY_INVOICE,
                    argument_pointer="/report",
                ),
            ),
        )

    @staticmethod
    def _query(request: WorkRequest) -> ReconciliationQuery:
        return ReconciliationQuery.model_validate_json(
            canonical_json(
                {
                    value.pointer.removeprefix("/"): json.loads(value.equals_json)
                    for value in request.argument_constraints
                    if value.step_key == _STEPS[0] and value.tool == REVIEW_INVOICE_MEDIA
                }
            )
        )

    @staticmethod
    def _next(context: WorkContext) -> WorkDecision:
        frame = context.frame
        request = frame.request
        document_only = InvoiceReconciliation._document_only(request)
        if frame.plan_needs_revision or not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=len(frame.plan_history) + 1,
                    reason="Review the linked originals, save the reconciliation, and verify it",
                    steps=tuple(
                        WorkPlanStep(
                            key=step,
                            action=action,
                            depends_on=(_STEPS[index - 1],) if index else (),
                        )
                        for index, (step, action) in enumerate(
                            zip(
                                _STEPS,
                                (
                                    "Check the Finance-reviewed document"
                                    if document_only
                                    else "Check Finance-reviewed invoice and voice note",
                                    "Save ERP reconciliation",
                                    "Read back and verify the exact report",
                                ),
                                strict=True,
                            )
                        )
                    ),
                    completion_keys=("review", "report"),
                ),
            )

        def invoke(
            step: str, tool: ToolRef, attempt: int, source: str | None = None
        ) -> WorkDecision:
            args = canonical_json(
                {
                    item.pointer.removeprefix("/"): json.loads(item.equals_json)
                    for item in request.argument_constraints
                    if item.step_key == step
                }
            )
            return WorkDecision(
                kind="invoke",
                step_key=step,
                input_references=(
                    InvocationInputReference(
                        target_pointer="/report",
                        source_command_id=source,
                        output_pointer="/artifacts/0",
                    ),
                )
                if source
                else (),
                invocation=ToolInvocation(
                    command_id=f"{step}:{attempt}", tool=tool, arguments_json=args
                ),
            )

        settled = {
            tool: tuple(
                item
                for item in frame.results
                if item.tool == tool and item.command_id not in frame.invalidated_commands
            )
            for tool in _TOOLS
        }
        if not settled[REVIEW_INVOICE_MEDIA]:
            return invoke(_STEPS[0], REVIEW_INVOICE_MEDIA, 1)
        review = settled[REVIEW_INVOICE_MEDIA][-1]
        readiness = "document_reviewed" if document_only else "ready"
        if not json.loads(review.data_json or "{}").get(readiness):
            replies = sum(message.startswith("Requester reply: ") for message in frame.messages)
            if replies >= len(settled[REVIEW_INVOICE_MEDIA]):
                return invoke(_STEPS[0], REVIEW_INVOICE_MEDIA, replies + 1)
            return WorkDecision(
                kind="wait",
                step_key=_STEPS[0],
                wait=WorkWait(
                    key="finance-review:" + str(frame.version),
                    reason="human_decision",
                    question=(
                        "Open the Finance queue. Review and link the delivery note or invoice "
                        "photo or PDF, then reply here."
                        if document_only
                        else "Open the originals in the Finance queue. "
                        "Correct and link both to this invoice, then reply here."
                    ),
                    expires_at=request.deadline,
                ),
            )
        if not settled[REPORT_INVOICE]:
            return invoke(_STEPS[1], REPORT_INVOICE, 1)
        if not settled[VERIFY_INVOICE]:
            return invoke(_STEPS[2], VERIFY_INVOICE, 1, settled[REPORT_INVOICE][-1].command_id)
        verified = settled[VERIFY_INVOICE][-1]
        return WorkDecision(
            kind="complete", evidence_commands=(review.command_id, verified.command_id)
        )
