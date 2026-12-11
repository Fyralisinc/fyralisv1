"""Issue and read explicit staff handoffs on the signed, reviewed workflow record."""

from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from pydantic import AwareDatetime, BaseModel, Field, PositiveInt, ValidationError

from fyralis.app import (
    STAFF_EXPORT_MEDIA_TYPE,
    DecimalText,
    DomainRecord,
    FollowUpConflict,
    FollowUpFinanceOpening,
    FollowUpRecord,
    FollowUpSource,
    FollowUpUpdate,
    FollowUpUpdateCommand,
    IssueFollowUp,
    RecordFollowUp,
    RecordFollowUps,
    RecordRow,
    ReviewPending,
    SharedFollowUpStatus,
    VerifiedFollowUpSource,
    accepted_staff_case_source,
    measure_reviewed_collections_amounts,
)
from fyralis.execution import StaffPresetName
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.staff_cases import _workspace_query
from fyralis.product.workflow_workspace import WorkflowWorkspace, WorkflowWorkspaceDetail
from fyralis.tools import ArtifactRef, ToolRejected

if TYPE_CHECKING:
    from fyralis.product.gateway_application import ASGIReceive, ASGISend
    from fyralis.product.goals import ProductEvidenceSource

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


class FollowUpOwner(Contract):
    id: str
    label: str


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
    dispatch_reconciled: bool = Field(default=False, exclude_if=lambda value: not value)
    reviewer_choices: tuple[FollowUpOwner, ...] = ()
    shared_with: FollowUpOwner | None = None


class ShareFollowUp(Contract):
    reviewer_id: Key


class SharedSourceView(Contract):
    artifact_id: str
    logical_revision: PositiveInt
    row_numbers: Annotated[tuple[PositiveInt, ...], Field(min_length=1)]


class SharedFinanceView(Contract):
    currency: Literal["NPR"]
    overdue_balance: Annotated[str, Field(pattern=r"^\d+(?:\.\d+)?$")]
    net_posted: DecimalText


class SharedFollowUpView(Contract):
    id: str
    record_label: str
    owner_label: str
    due_date: date
    requested_at: AwareDatetime
    accepted_at: AwareDatetime | None
    status: Literal["requested", "accepted"]
    source: SharedSourceView | None = None
    bank_source: SharedSourceView | None = None
    finance: SharedFinanceView | None = None


class SharedFollowUpsView(Contract):
    items: tuple[SharedFollowUpView, ...]


class FollowUpEvidence(VerifiedFollowUpSource):
    subscription_id: str
    snapshot_id: str
    case_id: str


class FollowUpFinance(Contract):
    currency: Literal["NPR"]
    overdue_balance: DecimalText
    net_posted_since_request: DecimalText | None
    remaining_promise: DecimalText | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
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
    dispatch_reconciled: bool = Field(default=False, exclude_if=lambda value: not value)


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
        return record.status in {"missing_receipt", "mismatch"}
    if detail.kind == "lost_sales":
        return record.status == "decline" and cells.get("later_posted") is None
    return False


def _dispatch_reconciled(item: RecordFollowUp, record: DomainRecord | None) -> bool:
    if (
        item.workflow != "dispatch"
        or item.accepted_at is None
        or record is None
        or not record.in_current_cohort
        or record.status != "reconciled"
        or record.reason
    ):
        return False
    quantities = {
        cell.id: (cell.value, cell.unit)
        for cell in record.cells
        if cell.id in {"shipped", "unloaded", "accepted"} and cell.value and cell.unit
    }
    originals = {
        ref.evidence_id for ref in record.source_refs if ref.evidence_id and ref.row_numbers
    }
    return len(quantities) == 3 and len(set(quantities.values())) == 1 and len(originals) == 2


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
        balance is None
        or posted is None
        or not (aged.evidence_id and aged.row_numbers and bank.evidence_id and bank.row_numbers)
    ):
        return None
    opening = FollowUpFinanceOpening(
        currency="NPR",
        net_posted=posted,
        bank_source=VerifiedFollowUpSource.model_validate(bank.model_dump()),
    )
    return balance, aged, opening


class WorkspaceFollowUps:
    def __init__(self, workspace: WorkflowWorkspace, store: RecordFollowUps):
        self.workspace = workspace
        self.store = store

    def _record(
        self, principal: PrincipalContext, selection: RecordSelection
    ) -> tuple[WorkflowWorkspaceDetail, DomainRecord]:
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

    def _issued_record(
        self,
        principal: PrincipalContext,
        item: RecordFollowUp,
    ) -> tuple[RecordSelection, DomainRecord]:
        basis = self.store.basis(principal, item.follow_up_id)
        selection = RecordSelection(
            workflow=basis.workflow,
            subscription_id=basis.subscription_id,
            case_id=basis.case_id,
        )
        _, record = self._record(principal, selection)
        if record.key != basis.record_key:
            raise LookupError("This source record is unavailable.")
        return selection, record

    def attention(
        self,
        principal: PrincipalContext,
    ) -> tuple[tuple[FollowUpView, FollowUpAttention | None], ...]:
        today = self.store.local_date()
        visible: list[tuple[FollowUpView, FollowUpAttention | None]] = [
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
                    principal,
                    workflow,
                    sid,
                    selectors,
                )
            except (PermissionError, LookupError, ReviewPending, ToolRejected):
                continue
        finance_source_ids = tuple(
            dict.fromkeys(
                EvidenceId(ref.evidence_id)
                for _, basis, _ in issued
                if basis.workflow == "collections"
                and basis.case_id in current.get((basis.workflow, basis.subscription_id), {})
                for ref in basis.source_refs
                if ref.evidence_id
            )
        )
        authorized = (
            self.workspace.visible_follow_up_sources(principal, finance_source_ids)
            if finance_source_ids
            else frozenset()
        )
        legacy: dict[
            tuple[str, tuple[str, str, int, str | None]], dict[tuple[str, ...], RecordRow]
        ] = {}
        for item, basis, update in issued:
            selected = current.get((basis.workflow, basis.subscription_id), {}).get(basis.case_id)
            if selected is None:
                continue
            record, snapshot_id = selected
            if record.key != basis.record_key or not any(
                ref.evidence_id and ref.row_numbers for ref in record.source_refs
            ):
                continue
            view = self._view(principal, item, local_date=today, record=record)
            finance = self._finance(principal, basis, record, snapshot_id, authorized, legacy)
            visible.append(
                (
                    view,
                    FollowUpAttention(
                        owner_label=view.owner_label,
                        local_date=today,
                        days_overdue=max(0, (today - item.due_date).days),
                        accepted_at=view.accepted_at,
                        accepted_local_date=view.accepted_local_date,
                        reporting_timezone=self.store.reporting_timezone.key,
                        latest_update=self._update_view(update) if update else None,
                        finance=finance,
                        dispatch_reconciled=view.dispatch_reconciled,
                    ),
                )
            )
        return tuple(visible)

    def _finance(
        self,
        principal: PrincipalContext,
        basis: FollowUpRecord,
        record: DomainRecord,
        snapshot_id: str,
        authorized: frozenset[EvidenceId],
        legacy: dict[
            tuple[str, tuple[str, str, int, str | None]], dict[tuple[str, ...], RecordRow]
        ],
    ) -> FollowUpFinance | None:
        values = _finance_values(record) if basis.workflow == "collections" else None
        if values is None:
            return None
        balance, aged, current = values
        bank = current.bank_source
        opening = basis.finance_opening
        previous_bank = next(
            (
                ref
                for ref in basis.source_refs
                if _bank_scope(ref) == _bank_scope(bank)
                and ref.evidence_id in authorized
                and ref.logical_revision <= bank.logical_revision
            ),
            None,
        )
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
                    legacy_scope = (basis.subscription_id, _bank_revision(previous_bank))
                    if legacy_scope not in legacy:
                        try:
                            legacy[legacy_scope] = self.workspace.historical_collection_postings(
                                principal,
                                basis.subscription_id,
                                previous_bank,
                            )
                        except (PermissionError, LookupError, ValueError, OSError, ToolRejected):
                            legacy[legacy_scope] = {}
                    original = legacy[legacy_scope].get(basis.record_key)
                    if original and original.source_rows == (previous_bank.row_numbers,):
                        previous_total = original.operands[0]

        movement = None
        if previous_total is not None:
            with localcontext() as exact:
                exact.prec = 512
                movement = format(Decimal(current.net_posted) - Decimal(previous_total), "f")
        remaining_promise = None
        if record.reviewed_promise is not None:
            remaining_promise = next(
                (
                    cell.value
                    for cell in record.cells
                    if cell.id == "remaining_promise" and cell.unit == current.currency
                ),
                None,
            )
        scope = {
            "subscription_id": basis.subscription_id,
            "case_id": basis.case_id,
            "snapshot_id": snapshot_id,
        }
        return FollowUpFinance(
            currency=current.currency,
            overdue_balance=balance,
            net_posted_since_request=movement,
            remaining_promise=remaining_promise,
            bank_source=FollowUpEvidence(**{**bank.model_dump(), **scope}),
            balance_source=FollowUpEvidence(**{**aged.model_dump(), **scope}),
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
        self,
        principal: PrincipalContext,
        item: RecordFollowUp,
        selection: RecordSelection | None = None,
        *,
        with_updates: bool = False,
        local_date: date | None = None,
        share_controls: bool = False,
        record: DomainRecord | None = None,
    ) -> FollowUpView:
        updates = (
            self.store.updates(principal, item.follow_up_id)
            if with_updates and item.latest_update_id is not None
            else ()
        )
        reviewer_choices: tuple[FollowUpOwner, ...] = ()
        shared_with = None
        if (
            share_controls
            and item.workflow == "collections"
            and str(principal.principal_id) == item.requested_by == self.store.issuer
        ):
            reviewer_choices = tuple(
                self._member(actor)
                for actor in self.store.owners(principal)
                if actor != item.owner_id
            )
            reviewer = self.store.shared_reviewer(principal, item.follow_up_id)
            shared_with = self._member(reviewer) if reviewer else None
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
            dispatch_reconciled=_dispatch_reconciled(item, record),
            reviewer_choices=reviewer_choices,
            shared_with=shared_with,
        )

    def _member(self, actor: str) -> FollowUpOwner:
        return FollowUpOwner(id=actor, label=self.store.mailbox.display_name(actor))

    def context(self, principal: PrincipalContext, selection: RecordSelection) -> FollowUpContext:
        owners = self.store.owners(principal)
        detail, record = self._record(principal, selection)
        item = self.store.for_record(
            principal, selection.workflow, selection.subscription_id, record.key
        )
        eligible = _eligible(detail, record)
        return FollowUpContext(
            eligible=eligible,
            snapshot_id=cast(str, detail.snapshot_id),
            owners=tuple(self._member(actor) for actor in owners) if eligible else (),
            follow_up=self._view(
                principal,
                item,
                selection,
                with_updates=True,
                share_controls=True,
                record=record,
            )
            if item
            else None,
        )

    def issue(self, principal: PrincipalContext, request: RequestFollowUp) -> FollowUpView:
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
            principal,
            self.store.issue(principal, target, command),
            request,
            with_updates=True,
            share_controls=True,
        )

    def read(self, principal: PrincipalContext, follow_up_id: str) -> FollowUpView:
        item = self.store.read(principal, follow_up_id)
        selection, record = (
            self._issued_record(principal, item)
            if item.requested_by == str(principal.principal_id)
            else (None, None)
        )
        return self._view(
            principal,
            item,
            selection,
            with_updates=True,
            share_controls=True,
            record=record,
        )

    def share(
        self, principal: PrincipalContext, follow_up_id: str, command: ShareFollowUp
    ) -> FollowUpView:
        item = self.store.read(principal, follow_up_id)
        if item.workflow != "collections":
            raise PermissionError("Only a Collections follow-up can be shared for review.")
        selection, record = self._issued_record(principal, item)
        spec, *_ = self.workspace._selected(
            principal,
            selection.workflow,
            selection.subscription_id,
        )
        sources = {
            (ref.resource_id, ref.artifact_id): VerifiedFollowUpSource.model_validate(
                ref.model_dump()
            )
            for ref in record.source_refs
            if ref.evidence_id and ref.row_numbers
        }
        aged = bank = None
        if len(spec.settlement.sources) == 2:
            aged, bank = (
                sources.get((entry.source.resource_id, entry.source.artifact_id))
                for entry in spec.settlement.sources
            )
        self.store.share(principal, follow_up_id, command.reviewer_id, aged, bank)
        return self._view(principal, item, selection, with_updates=True, share_controls=True)

    def revoke(self, principal: PrincipalContext, follow_up_id: str) -> FollowUpView:
        item = self.store.revoke(principal, follow_up_id)
        try:
            selection, _ = self._issued_record(principal, item)
        except (PermissionError, LookupError, ReviewPending, ToolRejected):
            selection = None
        return self._view(principal, item, selection, with_updates=True, share_controls=True)

    def _authorized_original(
        self,
        principal: PrincipalContext,
        source: VerifiedFollowUpSource | None,
    ) -> ArtifactRef | None:
        host = self.workspace.installation
        if (
            source is None
            or host is None
            or not host.authorize_artifact_read(
                principal,
                source.resource_id,
                "preview",
            )
        ):
            return None
        try:
            original = host.artifacts.reference(
                principal,
                source.resource_id,
                source.artifact_id,
                source.logical_revision,
            )
            if original.media_type != STAFF_EXPORT_MEDIA_TYPE or not host.artifacts.is_current(
                principal, original
            ):
                return None
            accepted = accepted_staff_case_source(host, principal, original)
        except (LookupError, ReviewPending, ToolRejected, OSError, ValueError):
            return None
        return accepted if accepted.evidence_id == source.evidence_id else None

    def _source_view(self, source: VerifiedFollowUpSource | None) -> SharedSourceView | None:
        if source is None:
            return None
        return SharedSourceView(
            artifact_id=source.artifact_id,
            logical_revision=source.logical_revision,
            row_numbers=source.row_numbers,
        )

    def _shared_view(
        self,
        item: SharedFollowUpStatus,
        *,
        source: SharedSourceView | None = None,
        bank_source: SharedSourceView | None = None,
        finance: SharedFinanceView | None = None,
    ) -> SharedFollowUpView:
        return SharedFollowUpView(
            id=item.follow_up_id,
            record_label=item.record_label,
            owner_label=self.store.mailbox.display_name(item.owner_id),
            due_date=item.due_date,
            requested_at=item.requested_at,
            accepted_at=item.accepted_at,
            status="accepted" if item.accepted_at else "requested",
            source=source,
            bank_source=bank_source,
            finance=finance,
        )

    def shared(self, principal: PrincipalContext) -> SharedFollowUpsView:
        return SharedFollowUpsView(
            items=tuple(self._shared_view(item) for item in self.store.shared(principal))
        )

    def _shared_record(
        self, principal: PrincipalContext, follow_up_id: str
    ) -> SharedFollowUpStatus:
        items = self.store.shared(principal, follow_up_id)
        if not items:
            raise LookupError("This shared follow-up is unavailable.")
        return items[0]

    def shared_record(self, principal: PrincipalContext, follow_up_id: str) -> SharedFollowUpView:
        item = self._shared_record(principal, follow_up_id)
        aged = self._authorized_original(principal, item.source)
        bank = self._authorized_original(principal, item.bank_source)
        finance = self._shared_finance(principal, item, aged, bank)
        if finance is not None:
            current = self._shared_record(principal, follow_up_id)
            if (item.source, item.bank_source) != (current.source, current.bank_source):
                raise LookupError("This shared comparison changed. Open the current follow-up.")
            live_aged = self._authorized_original(principal, current.source)
            live_bank = self._authorized_original(principal, current.bank_source)
            if (aged, bank) != (live_aged, live_bank):
                finance = None
            item, aged, bank = current, live_aged, live_bank
        return self._shared_view(
            item,
            source=self._source_view(item.source) if aged is not None else None,
            bank_source=self._source_view(item.bank_source) if bank is not None else None,
            finance=finance,
        )

    def _shared_finance(
        self,
        principal: PrincipalContext,
        item: SharedFollowUpStatus,
        aged: ArtifactRef | None,
        bank: ArtifactRef | None,
    ) -> SharedFinanceView | None:
        host = self.workspace.installation
        if (
            host is None
            or aged is None
            or bank is None
            or item.source is None
            or item.bank_source is None
        ):
            return None
        try:
            amounts = measure_reviewed_collections_amounts(
                host.artifacts,
                principal,
                (aged, bank),
                (item.source.row_numbers, item.bank_source.row_numbers),
            )
        except (LookupError, ToolRejected, OSError, ValueError):
            return None
        if amounts is None:
            return None
        overdue_balance, net_posted = amounts
        return SharedFinanceView(
            currency="NPR",
            overdue_balance=overdue_balance,
            net_posted=net_posted,
        )

    def shared_original(
        self, principal: PrincipalContext, follow_up_id: str, source_kind: str
    ) -> ProductEvidenceSource:
        item = self._shared_record(principal, follow_up_id)
        source = item.bank_source if source_kind == "bank-source" else item.source
        original = self._authorized_original(principal, source)
        if source is None or original is None:
            raise LookupError("This shared original is unavailable.")
        result = self.workspace._accepted_original(
            principal,
            original,
            frozenset(source.row_numbers),
        )
        current = self._shared_record(principal, follow_up_id)
        pinned = current.bank_source if source_kind == "bank-source" else current.source
        host = self.workspace.installation
        if (
            source != pinned
            or host is None
            or not host.authorize_artifact_read(
                principal,
                source.resource_id,
                "preview",
            )
        ):
            raise LookupError("This shared original changed. Open the current follow-up.")
        return result

    def accept(self, principal: PrincipalContext, follow_up_id: str) -> FollowUpView:
        return self._view(principal, self.store.accept(principal, follow_up_id), with_updates=True)

    def add_update(
        self, principal: PrincipalContext, follow_up_id: str, command: FollowUpUpdateCommand
    ) -> FollowUpView:
        self.store.add_update(principal, follow_up_id, command)
        return self.read(principal, follow_up_id)


def _validation_message(error: ValidationError) -> str:
    fields = {issue["loc"][0] for issue in error.errors() if issue["loc"]}
    if "due_date" in fields:
        return "Choose a valid due date."
    if "owner_id" in fields:
        return "Choose a staff owner from the list."
    if "reviewer_id" in fields:
        return "Choose a reviewer from the signed staff list."
    if "text" in fields:
        return "Write an update of 1 to 1,000 characters."
    if "instruction" in fields:
        return "Keep the instruction to 500 characters or fewer."
    return "Check the record and request details."


async def follow_up_response(
    service: WorkspaceFollowUps,
    principal: PrincipalContext | None,
    scope: Mapping[str, Any],
    receive: ASGIReceive,
    send: ASGISend,
) -> None:
    respond = ProductAskHttpApp._send
    if principal is None:
        await respond(send, 401, {"error": "authentication_required"})
        return
    if service is None:
        await respond(send, 403, {"error": "follow_up_access_denied"})
        return
    path = scope["path"].removeprefix("/workspace/follow-ups/")
    method = scope["method"]
    result: BaseModel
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
        elif re.fullmatch("[0-9a-f]{64}/share", path) and method in {"POST", "DELETE"}:
            follow_up_id, _ = path.split("/")
            if method == "DELETE":
                result = await asyncio.to_thread(service.revoke, principal, follow_up_id)
            else:
                body = await ProductAskHttpApp._body(receive)
                if body is None:
                    await respond(send, 413, {"error": "request_too_large"})
                    return
                command = ShareFollowUp.model_validate_json(body)
                result = await asyncio.to_thread(service.share, principal, follow_up_id, command)
        elif path == "shared" and method == "GET":
            result = await asyncio.to_thread(service.shared, principal)
        elif re.fullmatch("shared/[0-9a-f]{64}", path) and method == "GET":
            _, follow_up_id = path.split("/")
            result = await asyncio.to_thread(service.shared_record, principal, follow_up_id)
        elif re.fullmatch("shared/[0-9a-f]{64}/(source|bank-source)", path) and method == "GET":
            _, follow_up_id, kind = path.split("/")
            result = await asyncio.to_thread(service.shared_original, principal, follow_up_id, kind)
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
                update_command = FollowUpUpdateCommand.model_validate_json(body)
                result = await asyncio.to_thread(
                    service.add_update, principal, follow_up_id, update_command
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
