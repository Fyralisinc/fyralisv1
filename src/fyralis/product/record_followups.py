"""Issue and read explicit staff handoffs on the signed, reviewed workflow record."""

import asyncio
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, localcontext
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, ValidationError

from fyralis.app.record_followups import (
    FollowUpConflict,
    FollowUpFinanceOpening,
    FollowUpRecord,
    FollowUpSource,
    FollowUpUpdate,
    FollowUpUpdateCommand,
    IssueFollowUp,
    RecordFollowUps,
    VerifiedFollowUpSource,
)
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.execution.operating_inputs import StaffPresetName
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.staff_cases import _workspace_query
from fyralis.product.workflow_workspace import WorkflowWorkspace, WorkflowWorkspaceDetail
from fyralis.product.workflow_workspace_domains import DecimalText, DomainRecord
from fyralis.tools import ToolRejected

Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class RecordSelection(Contract):
    workflow: StaffPresetName
    subscription_id: Key
    case_id: Key


class RequestFollowUp(RecordSelection, IssueFollowUp):
    snapshot_id: Key


class FollowUpUpdateView(Contract):
    id: str
    author_id: str
    author_label: str
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    posted_at: AwareDatetime


class FollowUpView(Contract):
    id: str
    workflow: StaffPresetName
    subscription_id: str | None
    case_id: str | None
    record_label: str
    owner_id: str
    owner_label: str
    requester_id: str
    requester_label: str
    due_date: date
    requested_at: AwareDatetime
    accepted_at: AwareDatetime | None
    local_date: date
    accepted_local_date: date | None
    instruction: str | None
    status: Literal["requested", "accepted"]
    can_accept: bool
    can_update: bool
    latest_update_id: str | None
    updated_at: AwareDatetime | None
    updates: Annotated[tuple[FollowUpUpdateView, ...], Field(max_length=50)]


class FollowUpEvidence(VerifiedFollowUpSource):
    subscription_id: str
    snapshot_id: str
    case_id: str


class FollowUpFinance(Contract):
    currency: Literal["NPR"]
    overdue_balance: DecimalText
    net_posted_since_request: DecimalText | None
    bank_source: FollowUpEvidence
    balance_source: FollowUpEvidence


class FollowUpAttention(Contract):
    owner_label: str
    local_date: date
    days_overdue: int = Field(ge=0)
    accepted_at: AwareDatetime | None
    accepted_local_date: date | None
    reporting_timezone: str
    latest_update: FollowUpUpdateView | None
    finance: FollowUpFinance | None


class FollowUpOwner(Contract):
    id: str
    label: str


class FollowUpContext(Contract):
    eligible: bool
    owners: tuple[FollowUpOwner, ...]
    follow_up: FollowUpView | None
    snapshot_id: str


def _eligible(detail: WorkflowWorkspaceDetail, record: DomainRecord) -> bool:
    if (
        detail.stale
        or not record.in_current_cohort
        or not detail.monitor
        or detail.monitor.state in {"paused", "disabled"}
    ):
        return False
    if detail.kind == "collections" or record.reason or record.status == "unknown":
        return True
    # Partial fulfillment and unsigned quantities identify missing evidence even
    # when a valid original exists for part of the shipment.
    if detail.kind == "orders":
        return record.status in {
            "partial",
            "awaiting_clearance",
            "awaiting_acceptance",
            "approved_quantity_fulfilled",
        }
    cells = {cell.id: cell.value for cell in record.cells}
    if detail.kind == "dispatch":
        return record.status == "missing_receipt" or (
            record.status == "mismatch" and Decimal(cells.get("awaiting_acceptance") or "0") > 0
        )
    if detail.kind == "lost_sales":
        return record.status == "decline" and cells.get("later_posted") is None
    return False


def _bank_scope(source: FollowUpSource) -> tuple[str, str]:
    return source.resource_id, source.artifact_id


def _bank_revision(source: FollowUpSource) -> tuple[str, str, int, str | None]:
    return (*_bank_scope(source), source.logical_revision, source.evidence_id)


def _finance_values(
    record: DomainRecord,
) -> tuple[str, FollowUpSource, FollowUpFinanceOpening] | None:
    if not record.in_current_cohort or len(record.source_refs) != 2:
        return None
    # Collections' reviewed primary check binds aged invoice first, matched NPR bank second.
    aged, bank = (FollowUpSource.model_validate(ref.model_dump()) for ref in record.source_refs)
    npr = {cell.id: cell.value for cell in record.cells if cell.unit == "NPR"}
    balance, posted = npr.get("overdue_balance"), npr.get("net_posted")
    if (
        balance is None or posted is None
        or not (aged.evidence_id and aged.row_numbers and bank.evidence_id and bank.row_numbers)
    ):
        return None
    opening = FollowUpFinanceOpening(
        currency="NPR", net_posted=posted,
        bank_source=VerifiedFollowUpSource.model_validate(bank.model_dump()),
    )
    return balance, aged, opening


class WorkspaceFollowUps:
    def __init__(self, workspace: WorkflowWorkspace, store: RecordFollowUps):
        self.workspace = workspace
        self.store = store

    def _record(self, principal: PrincipalContext, selection: RecordSelection):
        detail = self.workspace.detail(
            principal,
            selection.workflow,
            subscription_id=selection.subscription_id,
            case_id=selection.case_id,
        )
        record = detail.selected_record
        if detail.stale:
            raise ReviewPending("Refresh the record before checking the follow-up.")
        if (
            not detail.snapshot_id
            or record is None
            or not any(ref.evidence_id and ref.row_numbers for ref in record.source_refs)
        ):
            raise LookupError("This source record is unavailable.")
        return detail, record

    def _issued_selection(self, principal, item):
        basis = self.store.basis(principal, item.follow_up_id)
        selection = RecordSelection(
            workflow=basis.workflow,
            subscription_id=basis.subscription_id,
            case_id=basis.case_id,
        )
        _, record = self._record(principal, selection)
        if record.key != basis.record_key:
            raise LookupError("This source record is unavailable.")
        return selection

    def attention(
        self, principal: PrincipalContext,
    ) -> tuple[tuple[FollowUpView, FollowUpAttention | None], ...]:
        today = self.store.local_date()
        visible = [
            (self._view(principal, item, local_date=today), None)
            for item in self.store.inbox(principal)
        ]
        issued = self.store.issued_attention(principal)
        scopes = defaultdict(set)
        for _, basis, _ in issued:
            scopes[basis.workflow, basis.subscription_id].add(basis.case_id)

        current = {}
        for (workflow, sid), selectors in scopes.items():
            try:
                current[workflow, sid] = self.workspace.follow_up_records(
                    principal, workflow, sid, selectors,
                )
            except (PermissionError, LookupError, ReviewPending, ToolRejected):
                continue
        finance_source_ids = tuple(dict.fromkeys(
            EvidenceId(ref.evidence_id)
            for _, basis, _ in issued if basis.workflow == "collections"
            and basis.case_id in current.get((basis.workflow, basis.subscription_id), {})
            for ref in basis.source_refs if ref.evidence_id
        ))
        authorized = (
            self.workspace.visible_follow_up_sources(principal, finance_source_ids)
            if finance_source_ids else frozenset()
        )
        legacy = {}
        for item, basis, update in issued:
            selected = current.get((basis.workflow, basis.subscription_id), {}).get(basis.case_id)
            if selected is None:
                continue
            record, snapshot_id = selected
            if record.key != basis.record_key or not any(
                ref.evidence_id and ref.row_numbers for ref in record.source_refs
            ):
                continue
            view = self._view(principal, item, local_date=today)
            finance = self._finance(principal, basis, record, snapshot_id, authorized, legacy)
            visible.append((view, FollowUpAttention(
                owner_label=view.owner_label,
                local_date=today,
                days_overdue=max(0, (today - item.due_date).days),
                accepted_at=view.accepted_at,
                accepted_local_date=view.accepted_local_date,
                reporting_timezone=self.store.reporting_timezone.key,
                latest_update=self._update_view(update) if update else None,
                finance=finance,
            )))
        return tuple(visible)

    def _finance(self, principal, basis, record, snapshot_id, authorized, legacy):
        values = _finance_values(record) if basis.workflow == "collections" else None
        if values is None:
            return None
        balance, aged, current = values
        bank = current.bank_source
        opening = basis.finance_opening
        previous_bank = next((
            ref for ref in basis.source_refs if _bank_scope(ref) == _bank_scope(bank)
            and ref.evidence_id in authorized and ref.logical_revision <= bank.logical_revision
        ), None)
        previous_total = None
        if previous_bank is not None:
            if opening is not None and (
                opening.bank_source.model_dump() == previous_bank.model_dump()
            ):
                previous_total = opening.net_posted
            elif "finance_opening" not in basis.model_fields_set:
                if previous_bank.model_dump() == bank.model_dump():
                    previous_total = current.net_posted
                else:
                    scope = (basis.subscription_id, _bank_revision(previous_bank))
                    if scope not in legacy:
                        try:
                            legacy[scope] = self.workspace.historical_collection_postings(
                                principal, basis.subscription_id, previous_bank,
                            )
                        except (PermissionError, LookupError, ValueError, OSError, ToolRejected):
                            legacy[scope] = {}
                    original = legacy[scope].get(basis.record_key)
                    if original and original.source_rows == (previous_bank.row_numbers,):
                        previous_total = original.operands[0]

        movement = None
        if previous_total is not None:
            with localcontext() as exact:
                exact.prec = 512
                movement = format(Decimal(current.net_posted) - Decimal(previous_total), "f")
        scope = {"subscription_id": basis.subscription_id, "case_id": basis.case_id,
                 "snapshot_id": snapshot_id}
        return FollowUpFinance(
            currency=current.currency,
            overdue_balance=balance,
            net_posted_since_request=movement,
            bank_source=FollowUpEvidence(**bank.model_dump(), **scope),
            balance_source=FollowUpEvidence(**aged.model_dump(), **scope),
        )

    def _update_view(self, update: FollowUpUpdate) -> FollowUpUpdateView:
        return FollowUpUpdateView(
            id=update.update_id,
            author_id=update.author_id,
            author_label=self.store.mailbox.display_name(update.author_id),
            text=update.text,
            posted_at=update.posted_at,
        )

    def _view(
        self, principal, item, selection=None, *, with_updates=False, local_date=None,
    ) -> FollowUpView:
        updates = (
            self.store.updates(principal, item.follow_up_id)
            if with_updates and item.latest_update_id is not None
            else ()
        )
        return FollowUpView(
            id=item.follow_up_id,
            workflow=item.workflow,
            subscription_id=selection.subscription_id if selection else None,
            case_id=selection.case_id if selection else None,
            record_label=item.record_label,
            owner_id=item.owner_id,
            owner_label=self.store.mailbox.display_name(item.owner_id),
            requester_id=item.requested_by,
            requester_label=self.store.mailbox.display_name(item.requested_by),
            due_date=item.due_date,
            requested_at=item.requested_at,
            accepted_at=item.accepted_at,
            local_date=self.store.local_date() if local_date is None else local_date,
            accepted_local_date=(
                self.store.local_date(item.accepted_at) if item.accepted_at else None
            ),
            instruction=item.instruction,
            status=item.status,
            can_accept=str(principal.principal_id) == item.owner_id and item.status == "requested",
            can_update=str(principal.principal_id) == item.owner_id and item.status == "accepted",
            latest_update_id=updates[-1].update_id if updates else item.latest_update_id,
            updated_at=updates[-1].posted_at if updates else item.updated_at,
            updates=tuple(self._update_view(update) for update in updates),
        )

    def context(self, principal, selection: RecordSelection) -> FollowUpContext:
        owners = self.store.owners(principal)
        detail, record = self._record(principal, selection)
        item = self.store.for_record(
            principal, selection.workflow, selection.subscription_id, record.key
        )
        eligible = _eligible(detail, record)
        return FollowUpContext(
            eligible=eligible,
            snapshot_id=detail.snapshot_id,
            owners=tuple(
                FollowUpOwner(id=x, label=self.store.mailbox.display_name(x)) for x in owners
            )
            if eligible
            else (),
            follow_up=self._view(principal, item, selection, with_updates=True) if item else None,
        )

    def issue(self, principal, request: RequestFollowUp) -> FollowUpView:
        owners = self.store.owners(principal)
        if request.owner_id not in owners:
            raise ValueError("Choose a staff owner from the list.")
        detail, record = self._record(principal, request)
        if detail.snapshot_id != request.snapshot_id or not _eligible(detail, record):
            raise FollowUpConflict(
                "The record changed or is paused. Reopen it to see the current position."
            )
        opening_finance = _finance_values(record) if request.workflow == "collections" else None
        target = FollowUpRecord(
            workflow=request.workflow,
            subscription_id=request.subscription_id,
            # Source IDs stay stable when a monitored case materializes on this row.
            case_id=record.source_record_id,
            record_key=record.key,
            record_label=record.label,
            snapshot_id=request.snapshot_id,
            source_refs=tuple(
                FollowUpSource.model_validate(ref.model_dump())
                for ref in record.source_refs
                if ref.evidence_id and ref.row_numbers
            ),
            finance_opening=opening_finance[2] if opening_finance is not None else None,
        )
        command = IssueFollowUp.model_validate(
            request.model_dump(include=set(IssueFollowUp.model_fields))
        )
        return self._view(
            principal, self.store.issue(principal, target, command), request, with_updates=True
        )

    def read(self, principal, follow_up_id: str) -> FollowUpView:
        item = self.store.read(principal, follow_up_id)
        selection = (
            self._issued_selection(principal, item)
            if item.requested_by == str(principal.principal_id)
            else None
        )
        return self._view(principal, item, selection, with_updates=True)

    def accept(self, principal, follow_up_id: str) -> FollowUpView:
        return self._view(principal, self.store.accept(principal, follow_up_id), with_updates=True)

    def add_update(self, principal, follow_up_id, command: FollowUpUpdateCommand) -> FollowUpView:
        self.store.add_update(principal, follow_up_id, command)
        return self.read(principal, follow_up_id)


def _validation_message(error: ValidationError) -> str:
    fields = {issue["loc"][0] for issue in error.errors() if issue["loc"]}
    if "due_date" in fields:
        return "Choose a valid due date."
    if "owner_id" in fields:
        return "Choose a staff owner from the list."
    if "text" in fields:
        return "Write an update of 1 to 1,000 characters."
    if "instruction" in fields:
        return "Keep the instruction to 500 characters or fewer."
    return "Check the record and request details."


async def follow_up_response(service, principal, scope, receive, send):
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if service is None:
        await respond(send, 403, {"error": "follow_up_access_denied"})
        return
    path = scope["path"].removeprefix("/workspace/follow-ups/")
    method = scope["method"]
    try:
        if path == "record" and method == "GET":
            values = _workspace_query(scope, set(RecordSelection.model_fields))
            selection = RecordSelection.model_validate(values)
            result = await asyncio.to_thread(service.context, principal, selection)
        elif path == "record" and method == "POST":
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await respond(send, 413, {"error": "request_too_large"})
                return
            request = RequestFollowUp.model_validate_json(body)
            result = await asyncio.to_thread(service.issue, principal, request)
        elif re.fullmatch("[0-9a-f]{64}", path) and method == "GET":
            result = await asyncio.to_thread(service.read, principal, path)
        elif re.fullmatch("[0-9a-f]{64}/(accept|updates)", path) and method == "POST":
            body = await ProductAskHttpApp._body(receive)
            if body is None:
                await respond(send, 413, {"error": "request_too_large"})
                return
            follow_up_id, action = path.split("/")
            if action == "accept":
                Contract.model_validate_json(body or b"{}")
                result = await asyncio.to_thread(service.accept, principal, follow_up_id)
            else:
                command = FollowUpUpdateCommand.model_validate_json(body)
                result = await asyncio.to_thread(
                    service.add_update, principal, follow_up_id, command
                )
        else:
            await respond(send, 404, {"error": "follow_up_unavailable"})
            return
    except (PermissionError, ToolRejected):
        await respond(send, 403, {"error": "follow_up_access_denied"})
        return
    except LookupError:
        await respond(send, 404, {"error": "follow_up_unavailable"})
        return
    except (FollowUpConflict, ReviewPending) as error:
        await respond(send, 409, {"error": "follow_up_conflict", "detail": str(error)[:500]})
        return
    except ValidationError as error:
        await respond(
            send, 422, {"error": "invalid_follow_up", "detail": _validation_message(error)}
        )
        return
    except ValueError as error:
        await respond(send, 422, {"error": "invalid_follow_up", "detail": str(error)[:500]})
        return
    await respond(send, 200, result.model_dump(mode="json"))
