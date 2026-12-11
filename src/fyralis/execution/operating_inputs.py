"""Shared typed readings and proposed operations for installed workflows."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from fyralis.execution.follow_up import FollowUpIntent
from fyralis.foundation import Contract

Key = Annotated[str, Field(min_length=1, max_length=200)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

PromiseAmount = Annotated[str, Field(pattern=r"^[0-9]{1,21}(\.[0-9]{1,12})?$")]


class PromiseReading(Contract):
    amount: PromiseAmount | None
    due_date: date | None
    question: Annotated[str, Field(max_length=240)] | None


class SuggestedCommitment(Contract):
    owner: Name | None
    action: Description
    due_date: date | None
    proof: Description | None


class CommitmentReading(Contract):
    items: Annotated[tuple[SuggestedCommitment, ...], Field(max_length=20)]


AnalyticsDomain = Literal[
    "procurement",
    "inventory",
    "receivables",
    "sales",
    "profitability",
    "cash_forecast",
    "expense_audit",
    "working_capital",
    "freight_audit",
]
StaffPresetName = Literal["collections", "orders", "lost_sales", "dispatch", "management", "daily"]


class ManagementBriefPolicy(Contract):
    domains: Annotated[tuple[AnalyticsDomain, ...], Field(min_length=1, max_length=12)]
    max_items: Annotated[int, Field(ge=1, le=20)]
    priority: Literal["severity", "recent", "exposure"]

    @model_validator(mode="after")
    def distinct_domains(self) -> "ManagementBriefPolicy":
        if len(self.domains) != len(set(self.domains)):
            raise ValueError("Remove duplicate workspaces from the briefing.")
        return self


class InvoiceConversationIntent(Contract):
    """A proposed interpretation. Ask still owns every binding and confirmation."""

    action: Literal[
        "teach",
        "reuse",
        "validate",
        "rerun",
        "revise",
        "answer",
        "include_deadline",
        "overdue_only",
        "run",
        "save",
        "confirm",
        "continue",
        "read",
        "advice",
        "clarify",
        "company",
    ]
    invoice: Key | None
    reply: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    next_action: Annotated[str, Field(min_length=1, max_length=200)] | None = None


class AskTurnIntent(Contract):
    route: Literal[
        "answer",
        "action",
        "data",
        "saved_view",
        "invoice_workflow",
        "follow_up",
        "clarify",
        "teach_workflow",
        "reuse_workflow",
        "staff_preset",
        "workspace_data",
    ]
    search_question: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    reply: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    saved_view: Literal["goal", "gap", "next", "inquiries"] | None = None
    invoice_workflow: InvoiceConversationIntent | None = None
    follow_up: FollowUpIntent | None = None
    staff_preset: StaffPresetName | None = None
    evidence_rows: Annotated[tuple[Annotated[int, Field(ge=2)], ...], Field(max_length=20)] = ()

    workspace_record_refs: tuple[Annotated[int, Field(ge=1)], ...] = Field(
        default=(), strict=False, max_length=12
    )

    @model_validator(mode="after")
    def coherent(self) -> "AskTurnIntent":
        # Interpret only the selected route. Providers sometimes repeat explanatory
        # text in the outer envelope alongside a valid typed workflow operation.
        if self.route == "invoice_workflow" and self.invoice_workflow is None:
            raise ValueError("Invoice workflow turns require an invoice operation")
        if self.route == "follow_up" and self.follow_up is None:
            raise ValueError("Follow-up turns require a typed operation")
        if (self.route == "staff_preset") != (self.staff_preset is not None):
            raise ValueError("An installed staff workflow must select one offered preset")
        if self.route == "saved_view" and self.saved_view is None:
            raise ValueError("Saved-view turns must name the saved record")
        if self.route in {"data", "clarify", "workspace_data"} and self.reply is None:
            raise ValueError("Data and clarification turns require a reply")
        if (self.route == "workspace_data") != bool(self.workspace_record_refs):
            raise ValueError("A workspace discovery reply requires issued record references")
        if len(set(self.workspace_record_refs)) != len(self.workspace_record_refs):
            raise ValueError("Workspace discovery record references must be distinct")
        return self
