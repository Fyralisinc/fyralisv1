"""Signed read projections from the installed workflow, source and Work owners."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from contextlib import nullcontext
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field

from fyralis.answering import WorkspaceAskScope
from fyralis.app import (
    STAFF_PRESET_PREFIX,
    STAFF_QUESTION_SEND,
    DomainObservation,
    DomainProjection,
    DomainRecord,
    FollowUpSource,
    MonitorView,
    ReviewPending,
    SentQuestion,
    StaffCase,
    StaffCaseService,
    build_workflow_domain,
    find_workflow_records,
    historical_workflow_collection_postings,
    latest_collections_cutoff,
    monitor_view,
    read_preset_observations,
    read_staff_original_rows,
    source_record_id,
    workflow_work_inputs_changed,
)
from fyralis.execution import CapabilityBindingRef, StaffPresetName
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.product.dealer_order_journeys import (
    DealerOrderJourney,
    dealer_order_journeys,
    has_dealer_order_candidates,
)
from fyralis.product.workflow_understanding import (
    CaseInquiryReply,
    CaseUnderstanding,
    CaseUnderstandingReader,
    read_workflow_analytics_evidence,
    read_workflow_analytics_understanding,
    read_workflow_case_evidence,
)
from fyralis.product.workflow_workspace_analytics import (
    WorkflowAnalyticsSummary,
    WorkflowWorkspaceAnalytics,
)
from fyralis.tools import ArtifactRef, ToolRejected, canonical_json

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fyralis.app import (
        CompanyWorkInstallation,
        PresetSource,
        RecordResult,
        RecordRow,
        StaffCaseSubscription,
        StaffQuestion,
    )
    from fyralis.evidence import EvidenceLedger
    from fyralis.execution import WorkFrame, WorkWait
    from fyralis.product.goals import ProductEvidenceSource
    from fyralis.product.staff_preset_setup import StaffPresetSetup
    from fyralis.product.workflow_workspace_analytics import (
        WorkflowAnalyticsOriginal,
        WorkflowAnalyticsRecords,
    )

_KIND_LABELS: dict[StaffPresetName, str] = {
    "collections": "Collections",
    "orders": "Dealer orders",
    "lost_sales": "Dealer sales",
    "dispatch": "Dispatch",
    "management": "Management",
    "daily": "Daily reconciliation",
}
_SCOPE_LABEL = "My authorized workflow subscriptions"
_PAGE_SIZE = 25
_CONTEXT_WINDOW_SECONDS = 1800
_ASK_WORKFLOW_KINDS: tuple[StaffPresetName, ...] = (
    "collections",
    "orders",
    "lost_sales",
    "dispatch",
    "management",
    "daily",
)
_ASK_RECORDS_PER_SUBSCRIPTION = 4
_ASK_EXCEPTION_STATUSES = frozenset(
    {
        "outstanding",
        "awaiting_clearance",
        "awaiting_acceptance",
        "partial",
        "decline",
        "missing_receipt",
        "mismatch",
        "shortage",
        "surplus",
    }
)
_Status = Literal["available", "setup_required", "unavailable"]


class WorkspaceSubscription(Contract):
    subscription_id: str
    status: Literal["active", "paused", "ended"]


class WorkflowWorkspaceEntry(Contract):
    kind: StaffPresetName
    label: str
    status: _Status
    scope_label: str = _SCOPE_LABEL
    setup_available: bool
    subscriptions: tuple[WorkspaceSubscription, ...]
    management_delegation_available: bool = False


class WorkflowWorkspaceIndex(Contract):
    workflows: tuple[WorkflowWorkspaceEntry, ...]


class WorkspaceSource(Contract):
    evidence_id: str
    revision: int
    artifact_id: str | None = None


class WorkspaceEvidence(WorkspaceSource):
    rows: tuple[int, ...]


class WorkspaceWorkLink(Contract):
    work_id: str


class WorkspaceReport(Contract):
    recipient: str
    text: str
    received_at: AwareDatetime


class WorkspaceMeasure(Contract):
    label: str
    value: str | None
    unit: str | None


class WorkflowWorkspaceCase(Contract):
    case_id: str
    key: tuple[str, ...]
    status: Literal["open", "verified", "unknown"]
    due_at: AwareDatetime | None
    work_ids: tuple[str, ...]
    work_links: tuple[WorkspaceWorkLink, ...]
    evidence: tuple[WorkspaceEvidence, ...]
    reports: tuple[WorkspaceReport, ...]
    measures: tuple[WorkspaceMeasure, ...]
    next_actor: str | None
    reply_review_available: bool
    reply_waiting_for_source_refresh: bool = False
    understanding: CaseUnderstanding | None = None


class WorkspaceAskSource(WorkspaceEvidence):
    kind: StaffPresetName
    scope: WorkspaceAskScope


class WorkspaceAskRecord(Contract):
    kind: StaffPresetName
    scope: WorkspaceAskScope
    record: DomainRecord
    observed_at: AwareDatetime
    finance_reporting_cutoff: AwareDatetime | None = None
    workflow_coverage: Literal["current", "unknown"]


class WorkspaceCaseAttention(Contract):
    case_id: str
    key: tuple[str, ...]
    due_at: AwareDatetime | None
    work_ids: tuple[str, ...]
    next_actor: str | None
    basis_revision: str


class WorkflowWorkspaceDetail(WorkflowWorkspaceEntry):
    subscription_id: str | None = None
    snapshot_id: str | None = None
    as_of: AwareDatetime | None = None
    finance_reporting_cutoff: AwareDatetime | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    read_only: bool = Field(default=False, exclude_if=lambda value: not value)
    reporting_timezone: str
    local_date: date | None = None
    source_revision: str | None = None
    stale: bool = False
    coverage: Literal["current", "stale", "unknown"] = "unknown"
    sources: tuple[WorkspaceSource, ...] = ()
    active_case_ids: tuple[str, ...] = ()
    cases: tuple[WorkflowWorkspaceCase, ...] = ()
    selection_id: str | None = None
    selected_case: WorkflowWorkspaceCase | None = None
    selected_record: DomainRecord | None = None
    latest_inquiry_reply: CaseInquiryReply | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    offset: int = 0
    next_offset: int | None = None
    domain: DomainProjection | None = None
    monitor: MonitorView | None = None
    analytics: WorkflowAnalyticsSummary | None = None


class WorkspaceMetricUnderstanding(Contract):
    understanding: CaseUnderstanding | None


def _digest(*values: object) -> str:
    return hashlib.sha256(canonical_json(values).encode()).hexdigest()


def _kind(name: str) -> StaffPresetName:
    if name not in _KIND_LABELS:
        raise LookupError("This workspace is unavailable.")
    return name


def _kind_from_authoring(authoring_id: str) -> StaffPresetName:
    if not authoring_id.startswith(STAFF_PRESET_PREFIX):
        raise LookupError("This subscription is outside the installed workflows.")
    return _kind(authoring_id.removeprefix(STAFF_PRESET_PREFIX))


def _ask_candidates(
    kind: StaffPresetName,
    observations: Sequence[DomainObservation],
    domain: DomainProjection,
    cases: Sequence[WorkflowWorkspaceCase],
    message: str,
    *,
    as_of: datetime,
    scope_id: str,
) -> dict[str, DomainRecord]:
    message = message.casefold()
    mentions = {
        item.key: sum(
            len(part) >= 2
            and re.search(r"(?<!\w)" + re.escape(part.casefold()) + r"(?!\w)", message) is not None
            for part in item.key
        )
        for item in observations
    }
    displayed_keys = {record.key for record in domain.records}
    named = sorted(
        (
            item
            for item in observations
            if item.measures[0] is not None
            and item.key not in displayed_keys
            and mentions[item.key]
        ),
        key=lambda observation: -mentions[observation.key],
    )
    selectors = {
        item.case.case_id if item.case else source_record_id(scope_id, item.key)
        for item in named[:_ASK_RECORDS_PER_SUBSCRIPTION]
    }
    exact = (
        find_workflow_records(
            kind,
            observations,
            selectors,
            as_of=as_of,
            scope_id=scope_id,
        )
        if selectors
        else {}
    )
    open_priority = {
        case.case_id: position for position, case in enumerate(cases) if case.status == "open"
    }

    def rank(record: DomainRecord) -> tuple[int, bool, bool, Decimal, int, tuple[str, ...]]:
        outstanding = next(
            (cell.value for cell in record.cells if cell.id == "overdue_balance"),
            None,
        )
        return (
            -mentions.get(record.key, 0),
            record.status not in _ASK_EXCEPTION_STATUSES,
            record.status != "unknown",
            -Decimal(outstanding or "0"),
            open_priority.get(record.id, len(cases)),
            record.key,
        )

    candidates = (
        record
        for record in (*domain.records, *exact.values())
        if record.in_current_cohort and any(ref.row_numbers for ref in record.source_refs)
    )
    return {
        record.id: record for record in sorted(candidates, key=rank)[:_ASK_RECORDS_PER_SUBSCRIPTION]
    }


def _row_evidence(
    rows: Iterable[tuple[tuple[tuple[int, ...], ...], tuple[ArtifactRef, ...]]],
) -> tuple[WorkspaceEvidence, ...]:
    by_ref: dict[ArtifactRef, set[int]] = defaultdict(set)
    for positions_by_file, refs in rows:
        for ref, positions in zip(refs, positions_by_file, strict=True):
            if positions and ref.evidence_id:
                by_ref[ref].update(positions)
    return tuple(
        WorkspaceEvidence(
            evidence_id=ref.evidence_id,
            revision=ref.logical_revision,
            artifact_id=ref.artifact_id,
            rows=tuple(sorted(positions)),
        )
        for ref, positions in by_ref.items()
        if ref.evidence_id is not None
    )


def _work_frames(
    service: StaffCaseService, p: PrincipalContext, case: StaffCase
) -> Iterator[WorkFrame]:
    for work_id in case.work_ids:
        try:
            frame = service.host.work.read_saved(p, work_id)
        except (LookupError, PermissionError, ToolRejected):
            continue
        if frame.request.command_id == work_id:
            yield frame


def _waiting_question(
    service: StaffCaseService,
    p: PrincipalContext,
    case: StaffCase,
    frame: WorkFrame,
) -> StaffQuestion | None:
    mailbox = service.host.staff_questions
    if mailbox is None or frame.wait is None or frame.wait.reason != "external_event":
        return None
    for result in frame.results:
        if (
            result.command_id != frame.wait.originating_action_id
            or result.tool != STAFF_QUESTION_SEND
            or result.status != "completed"
            or result.command_id in frame.invalidated_commands
        ):
            continue
        receipt = SentQuestion.model_validate_json(cast(str, result.data_json))
        if receipt.case_id != case.case_id:
            continue
        try:
            question = mailbox.read(p, receipt.native_id)
        except (PermissionError, LookupError):
            continue
        if (question.case_id, question.owner_id, question.recipient) == (
            case.case_id,
            str(p.principal_id),
            receipt.recipient,
        ):
            return question
    return None


def _waiting_actor(
    service: StaffCaseService,
    principal: PrincipalContext,
    case: StaffCase,
    frames: Sequence[WorkFrame],
    current_refs: tuple[ArtifactRef, ...],
    *,
    may_remain_open: bool = True,
) -> tuple[str | None, bool]:
    if not frames or frames[-1].status != "waiting" or frames[-1].wait is None:
        return None, False
    frame = frames[-1]
    if cast("WorkWait", frame.wait).reason == "human_decision" and case.status == "open":
        return str(principal.principal_id), False
    question = _waiting_question(service, principal, case, frame)
    if question is None:
        return None, False
    if may_remain_open and question.replies and workflow_work_inputs_changed(frame, current_refs):
        return None, True
    if case.status == "open" and not question.replies:
        return question.recipient, False
    return None, False


class WorkflowWorkspace:
    def __init__(
        self,
        cases: StaffCaseService | None,
        *,
        analytics: WorkflowWorkspaceAnalytics | None = None,
        understanding: CaseUnderstandingReader | None = None,
        reporting_timezone: str = "UTC",
        importer_setups: Mapping[str, Mapping[str, PresetSource]] | None = None,
        installation: CompanyWorkInstallation | None = None,
        management_available: Callable[[PrincipalContext], bool] | None = None,
    ) -> None:
        self.cases = cases
        self.analytics = analytics
        self.understanding = understanding
        self.timezone = ZoneInfo(reporting_timezone)
        self.importer_setups = importer_setups or {}
        self.installation = installation or (cases.host if cases is not None else None)
        self.management_available = management_available or (lambda _principal: False)

    def setup(self, principal: PrincipalContext, kind: str) -> StaffPresetSetup:
        from fyralis.product.staff_preset_setup import read_preset_setup

        name = _kind(kind)
        if self.cases is not None:
            try:
                return read_preset_setup(self.cases, principal, name)
            except PermissionError:
                if self.installation is None or name not in self.importer_setups:
                    raise
        if self.installation is not None and name in self.importer_setups:
            from fyralis.product.staff_preset_setup import read_importer_setup

            return read_importer_setup(
                self.installation,
                principal,
                name,
                self.importer_setups[name],
            )
        raise PermissionError("This workflow setup is unavailable.")

    def _importer_setup_available(self, principal: PrincipalContext, kind: StaffPresetName) -> bool:
        from fyralis.product.staff_preset_setup import authorize_importer_setup

        if self.installation is None or kind not in self.importer_setups:
            return False
        try:
            authorize_importer_setup(
                self.installation,
                principal,
                kind,
                self.importer_setups[kind],
            )
        except PermissionError:
            return False
        return True

    def _native(self) -> StaffCaseService:
        if self.cases is None:
            raise PermissionError("This workflow subscription is unavailable.")
        return self.cases

    def index(
        self,
        principal: PrincipalContext,
        *,
        only: StaffPresetName | None = None,
    ) -> WorkflowWorkspaceIndex:
        grouped: dict[StaffPresetName, list[WorkspaceSubscription]] = defaultdict(list)
        service = self.cases
        use_native = False
        setup: frozenset[str] = frozenset()
        if service is not None:
            try:
                owned, setup = service.workspace_presets(
                    principal,
                    STAFF_PRESET_PREFIX + only if only is not None else None,
                )
                use_native = True
            except PermissionError:
                owned = ()
            now = service.host.clock.now()
            for sid, authoring_id, ends_at, paused in owned:
                kind = _kind_from_authoring(authoring_id)
                grouped[kind].append(
                    WorkspaceSubscription(
                        subscription_id=sid,
                        status="ended" if now >= ends_at else "paused" if paused else "active",
                    )
                )
        entries = []
        for kind, label in _KIND_LABELS.items():
            if only is not None and kind != only:
                continue
            setup_available = STAFF_PRESET_PREFIX + kind in setup or self._importer_setup_available(
                principal, kind
            )
            subscriptions = tuple(grouped[kind])
            delegation = kind == "management" and self.management_available(principal)
            if use_native or setup_available or delegation:
                entries.append(
                    WorkflowWorkspaceEntry(
                        kind=kind,
                        label=label,
                        status=(
                            "available"
                            if subscriptions
                            else "setup_required"
                            if setup_available
                            else "unavailable"
                        ),
                        setup_available=setup_available,
                        subscriptions=subscriptions,
                        management_delegation_available=delegation,
                    )
                )
        return WorkflowWorkspaceIndex(workflows=tuple(entries))

    def _selected(
        self,
        principal: PrincipalContext,
        kind: str,
        subscription_id: str,
        *,
        with_cases: bool = False,
    ) -> tuple[StaffCaseSubscription, CapabilityBindingRef, bool, tuple[StaffCase, ...], bool]:
        service = self._native()
        spec, pin, paused, entries, read_only = service.workspace_read_subscription(
            principal,
            subscription_id,
            with_cases=with_cases,
        )
        if spec.authoring_id != STAFF_PRESET_PREFIX + kind:
            raise PermissionError("This subscription does not belong to the selected workflow.")
        return spec, pin, paused, entries, read_only

    def detail(
        self,
        principal: PrincipalContext,
        kind: str,
        *,
        subscription_id: str | None = None,
        case_id: str | None = None,
        offset: int = 0,
    ) -> WorkflowWorkspaceDetail:
        service = self.cases
        with service.workspace_read_authority(principal) if service is not None else nullcontext():
            detail, _, _ = self._detail(principal, kind, subscription_id, case_id, offset)
        return detail

    def follow_up_records(
        self,
        principal: PrincipalContext,
        kind: StaffPresetName,
        subscription_id: str,
        selectors: set[str],
    ) -> dict[str, tuple[DomainRecord, str]]:
        """Use one current source comparison to sign the requested exact record routes."""
        with self._native().workspace_read_authority(principal):
            _, _, records = self._detail(
                principal,
                kind,
                subscription_id,
                None,
                follow_up_selectors=selectors,
            )
        return records

    def visible_follow_up_sources(
        self,
        principal: PrincipalContext,
        source_ids: tuple[EvidenceId, ...],
    ) -> frozenset[EvidenceId]:
        return cast("EvidenceLedger", self._native().host.evidence).visible_ids(
            principal.tenant_id, source_ids, principal
        )

    def historical_collection_postings(
        self,
        principal: PrincipalContext,
        sid: str,
        source: FollowUpSource,
    ) -> dict[tuple[str, ...], RecordRow]:
        service = self._native()
        spec, _, _, _, _ = self._selected(principal, "collections", sid)
        return historical_workflow_collection_postings(service, principal, spec, source)

    def _detail(
        self,
        principal: PrincipalContext,
        kind: str,
        subscription_id: str | None,
        case_id: str | None,
        offset: int = 0,
        *,
        follow_up_selectors: Collection[str] = frozenset(),
        ask_message: str | None = None,
    ) -> tuple[
        WorkflowWorkspaceDetail, tuple[ArtifactRef, ...], dict[str, tuple[DomainRecord, str]]
    ]:
        name = _kind(kind)
        if offset < 0:
            raise ValueError("Choose a nonnegative case offset.")
        if subscription_id is not None:
            selected = self._selected(principal, name, subscription_id, with_cases=True)
        elif case_id is not None:
            raise ValueError("Choose the exact subscription before opening this case.")
        else:
            selected = None

        index = self.index(principal, only=name)
        entry = index.workflows[0] if index.workflows else None
        if entry is None:
            raise LookupError("This workspace is unavailable.")
        overview = {
            **{field: getattr(entry, field) for field in WorkflowWorkspaceEntry.model_fields},
            "reporting_timezone": self.timezone.key,
            "offset": offset,
        }
        if subscription_id is None:
            if len(entry.subscriptions) != 1:
                return WorkflowWorkspaceDetail(**overview), (), {}
            subscription_id = entry.subscriptions[0].subscription_id
            selected = self._selected(principal, name, subscription_id, with_cases=True)
        assert selected is not None
        spec, pin, _, entries, read_only = selected
        if (
            case_id is not None
            and not case_id.startswith("source-row:")
            and not any(case.case_id == case_id for case in entries)
        ):
            raise LookupError("This case is unavailable.")
        return self._snapshot(
            principal,
            name,
            subscription_id,
            spec,
            pin,
            entries,
            case_id,
            overview,
            follow_up_selectors=follow_up_selectors,
            ask_message=ask_message,
            read_only=read_only,
        )

    def attention_cases(
        self,
        principal: PrincipalContext,
        kind: StaffPresetName,
        subscription_id: str,
    ) -> tuple[WorkspaceCaseAttention, ...]:
        """Read open findings under the same live subscription and source scope as detail."""
        service = self._native()
        spec, _, _, entries, read_only = self._selected(
            principal, kind, subscription_id, with_cases=True
        )
        if read_only:
            return ()
        if not any(entry.status == "open" for entry in entries):
            return ()
        try:
            results = service._results(principal, spec)
        except (ValueError, OSError, LookupError):
            return ()
        refs = tuple(dict.fromkeys(ref for result in results for ref in result.sources))
        if not refs or any(not service.host.artifacts.is_current(principal, ref) for ref in refs):
            return ()
        projected = []
        for entry in entries:
            if entry.status != "open" or set(entry.sources) != set(refs):
                continue
            frames = tuple(_work_frames(service, principal, entry))
            actor, _ = _waiting_actor(service, principal, entry, frames, refs)
            projected.append(
                WorkspaceCaseAttention(
                    case_id=entry.case_id,
                    key=entry.key,
                    due_at=entry.due_at,
                    work_ids=tuple(frame.request.command_id for frame in frames),
                    next_actor=actor,
                    basis_revision=_digest(*(ref.model_dump(mode="json") for ref in entry.sources)),
                )
            )
        return tuple(projected)

    def _record_scope(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        pin: CapabilityBindingRef,
    ) -> str:
        return _digest(
            self._native().host.connection_id,
            str(principal.tenant_id),
            str(principal.principal_id),
            subscription_id,
            pin.model_dump(mode="json"),
        )

    def dealer_order_journeys(self, principal: PrincipalContext) -> tuple[DealerOrderJourney, ...]:
        """Read the current cross-workflow record under the viewer's own source grants."""
        service = self.cases
        if service is None or service.presets is None:
            return ()
        required_workflows: tuple[StaffPresetName, ...] = ("orders", "collections")
        if not set(required_workflows) <= service.presets.configs.keys():
            return ()
        index = self.index(principal)
        workflows = {workflow.kind: workflow.subscriptions for workflow in index.workflows}
        if not all(workflows.get(kind) for kind in required_workflows):
            return ()

        subscriptions: dict[str, str] = {}
        originals: dict[EvidenceId, ArtifactRef] = {}
        now = service.host.clock.now().astimezone(self.timezone)

        def current_records(kind: StaffPresetName) -> tuple[DomainRecord, ...]:
            # The company's reviewed preset pins one set of originals per workflow. A second
            # accessible subscription over those same originals does not create a second order.
            for subscription in workflows.get(kind, ()):
                sid = subscription.subscription_id
                try:
                    spec, pin, _, _, read_only = self._selected(
                        principal,
                        kind,
                        sid,
                    )
                    results = service._results(principal, spec, now=now)
                    observations = read_preset_observations(
                        service,
                        principal,
                        spec,
                        (),
                        results,
                        workspace_shared_view=read_only,
                    )
                    as_of = (
                        latest_collections_cutoff(now, spec.collections_cutoff)
                        if spec.collections_cutoff is not None
                        else now
                    )
                    scope_id = self._record_scope(principal, sid, pin)
                    records = find_workflow_records(
                        kind,
                        observations,
                        {
                            source_record_id(scope_id, row.key)
                            for row in observations
                            if row.measures[0] is not None
                        },
                        as_of=as_of,
                        scope_id=scope_id,
                    )
                except (ReviewPending, ToolRejected, LookupError, OSError, ValueError):
                    continue
                originals.update(
                    (EvidenceId(ref.evidence_id), ref)
                    for result in results
                    for ref in result.sources
                    if ref.evidence_id
                )
                subscriptions.update((record.id, sid) for record in records.values())
                return tuple(records.values())
            return ()

        artifacts = service.host.artifacts
        orders = current_records("orders")
        if not has_dealer_order_candidates(artifacts, principal, orders, as_of=now):
            return ()
        collections = current_records("collections")
        if not collections:
            return ()
        journeys = dealer_order_journeys(
            artifacts,
            principal,
            orders=orders,
            collections=collections,
            dispatch=current_records("dispatch"),
            subscription_ids=subscriptions,
            as_of=now,
        )
        source_ids = tuple(
            dict.fromkeys(
                EvidenceId(source)
                for linked in journeys.values()
                for journey in linked
                for source in journey.evidence_ids
            )
        )
        if not source_ids:
            return ()
        visible = self.visible_follow_up_sources(principal, source_ids)
        current = set()
        for source in visible & originals.keys():
            try:
                if artifacts.is_current(principal, originals[source]):
                    current.add(source)
            except (ToolRejected, LookupError, OSError):
                continue
        return tuple(
            journey
            for linked in journeys.values()
            for journey in linked
            if all(EvidenceId(source) in current for source in journey.evidence_ids)
        )

    def _snapshot(
        self,
        principal: PrincipalContext,
        kind: StaffPresetName,
        sid: str,
        spec: StaffCaseSubscription,
        pin: CapabilityBindingRef,
        entries: tuple[StaffCase, ...],
        case_id: str | None,
        overview: dict[str, Any],
        *,
        follow_up_selectors: Collection[str],
        ask_message: str | None,
        read_only: bool,
    ) -> tuple[
        WorkflowWorkspaceDetail, tuple[ArtifactRef, ...], dict[str, tuple[DomainRecord, str]]
    ]:
        service = self._native()
        now = service.host.clock.now().astimezone(self.timezone)
        monitor = None if read_only else monitor_view(service, principal, sid)
        try:
            results = service._results(principal, spec, now=now)
        except (ValueError, OSError, LookupError):
            results = None

        refs = tuple(dict.fromkeys(ref for result in results or () for ref in result.sources))
        stale = bool(results) and any(
            case.sources and set(case.sources) != set(refs) for case in entries
        )
        coverage: Literal["current", "stale", "unknown"] = (
            "stale"
            if stale
            else "current"
            if results and all(result.complete for result in results)
            else "unknown"
        )

        finance_cutoff = (
            latest_collections_cutoff(now, spec.collections_cutoff)
            if results is not None and not stale and spec.collections_cutoff is not None
            else None
        )
        comparison_at = finance_cutoff or now

        authorized = []
        projected = []
        current = tuple({row.key: row for row in result.rows} for result in results or ())
        for entry in entries:
            frames = tuple(_work_frames(service, principal, entry))
            safe = self._case_custody(principal, entry, frames, refs)
            authorized.append(safe)
            latest = (
                frames if frames and frames[-1].request.command_id == entry.work_ids[-1] else ()
            )
            remains_open = (
                bool(current)
                and service._status(
                    current[0].get(entry.key),
                    current[1].get(entry.key),
                    tracked=True,
                )
                == "open"
            )
            projected.append(
                self._case_view(
                    service,
                    principal,
                    safe,
                    latest,
                    results,
                    monitor,
                    refs,
                    remains_open,
                )
            )
        projected.sort(
            key=lambda row: (
                row.status != "open",
                row.due_at is None,
                row.due_at,
                row.case_id,
            )
        )

        scope_id = self._record_scope(principal, sid, pin)
        domain = None
        if results is not None and not stale:
            try:
                observations = read_preset_observations(
                    service,
                    principal,
                    spec,
                    authorized,
                    results,
                    workspace_shared_view=read_only,
                )
                domain = build_workflow_domain(
                    kind,
                    observations,
                    as_of=comparison_at,
                    scope_id=scope_id,
                )
            except (ValueError, OSError, LookupError):
                coverage = "unknown"
        analytics = self.analytics.summary(principal, sid, kind) if self.analytics else None

        records = {}
        selections = follow_up_selectors if case_id is None else {case_id}
        if ask_message is not None and domain is not None:
            records = _ask_candidates(
                kind,
                observations,
                domain,
                projected,
                ask_message,
                as_of=comparison_at,
                scope_id=scope_id,
            )
            follow_up_selectors = tuple(records)
        elif selections and domain is not None:
            records = {
                selector: row
                for row in domain.records
                for selector in (row.id, row.source_record_id)
                if selector in selections
            }
            missing = set(selections) - records.keys()
            if missing:
                records.update(
                    find_workflow_records(
                        kind,
                        observations,
                        missing,
                        as_of=comparison_at,
                        scope_id=scope_id,
                    )
                )
        cases_by_id = {row.case_id: row for row in projected}

        def select_case(
            selector: str | None, selected_record: DomainRecord | None
        ) -> WorkflowWorkspaceCase | None:
            native_id = selected_record.native_case_id if selected_record else selector
            chosen = cases_by_id.get(cast(str, native_id))
            if chosen is not None and kind == "collections" and self.understanding is not None:
                opening_source = spec.opening.sources[0]
                key = dict(zip(opening_source.keys, chosen.key, strict=True))
                if spec.collections_cutoff is not None and {"account", "bill"} <= key.keys():
                    chosen = WorkflowWorkspaceCase(
                        **chosen.model_dump(exclude={"understanding"}),
                        understanding=self.understanding.for_staff_collection(
                            principal,
                            dealer_id=key["account"],
                            invoice_id=key["bill"],
                            originals=results[1].sources
                            if coverage == "current" and results
                            else None,
                            case_owner=service.shared_workspace_owner(principal)
                            if read_only
                            else None,
                        ),
                    )
                elif (
                    coverage == "current"
                    and results
                    and chosen.evidence
                    and results[0].sources[0].resource_id == "erp-receivables"
                    and {"dealer_id", "currency", "invoice_id"} <= key.keys()
                ):
                    chosen = WorkflowWorkspaceCase(
                        **chosen.model_dump(exclude={"understanding"}),
                        understanding=self.understanding(
                            principal,
                            dealer_id=key["dealer_id"],
                            currency=key["currency"],
                            invoice_id=key["invoice_id"],
                            source=results[0].sources[0],
                        ),
                    )
            return chosen

        record = records.get(cast(str, case_id))
        chosen = select_case(case_id, record) if case_id is not None else None
        if case_id is not None and chosen is None and record is None:
            if stale:
                raise ReviewPending("The source record changed. Open the current records.")
            raise LookupError("This source record is unavailable.")
        if any(not service.host.artifacts.is_current(principal, ref) for ref in refs):
            raise ReviewPending("A source changed while opening this workspace. Read it again.")

        sources = tuple(
            WorkspaceSource(
                evidence_id=ref.evidence_id,
                revision=ref.logical_revision,
                artifact_id=ref.artifact_id,
            )
            for ref in refs
            if ref.evidence_id
        )
        source_revision = _digest(*(ref.model_dump(mode="json") for ref in refs)) if refs else None

        def sign_snapshot(
            selector: str | None,
            selected_record: DomainRecord | None,
            selected_case: WorkflowWorkspaceCase | None,
        ) -> str:
            snapshot_cases: Sequence[WorkflowWorkspaceCase] = (
                (selected_case,) if selected_case else ()
            )
            snapshot_domain = None
            if selected_record is not None:
                # Exact original hashes already pin the optional posting display fields.
                snapshot_domain = selected_record.model_dump(
                    mode="json", exclude={"finance_postings"}
                )
            elif selector is None:
                snapshot_cases = projected
                if domain is not None:
                    snapshot_domain = domain.model_dump(
                        mode="json",
                        exclude={
                            "metrics": {"__all__": {"as_of"}},
                            "records": {"__all__": {"finance_postings"}},
                        },
                    )
            return _digest(
                scope_id,
                principal.model_dump(mode="json"),
                selector,
                source_revision,
                coverage,
                self.timezone.key,
                now.date().isoformat(),
                int(now.timestamp()) // _CONTEXT_WINDOW_SECONDS,
                monitor.state if monitor else None,
                monitor.revision if monitor else None,
                [row.model_dump(mode="json") for row in snapshot_cases],
                snapshot_domain,
                analytics.snapshot_id if analytics else None,
                *((finance_cutoff.isoformat(),) if finance_cutoff is not None else ()),
            )

        selected_records = {
            selector: (
                records[selector],
                sign_snapshot(
                    selector,
                    records[selector],
                    select_case(selector, records[selector]),
                ),
            )
            for selector in follow_up_selectors
            if selector in records
        }
        offset = overview["offset"]
        next_offset = offset + _PAGE_SIZE
        as_of = now if coverage == "current" else None
        if stale and monitor is not None and monitor.last_successful_input_at is not None:
            as_of = monitor.last_successful_input_at.astimezone(self.timezone)
        detail = WorkflowWorkspaceDetail(
            **overview,
            subscription_id=sid,
            snapshot_id=sign_snapshot(case_id, record, chosen),
            as_of=as_of,
            finance_reporting_cutoff=finance_cutoff,
            read_only=read_only,
            local_date=now.date(),
            source_revision=source_revision,
            stale=stale,
            coverage=coverage,
            sources=sources,
            active_case_ids=tuple(row.case_id for row in projected if row.status == "open"),
            cases=tuple(projected[offset:next_offset]),
            selection_id=case_id,
            selected_case=chosen,
            selected_record=record,
            latest_inquiry_reply=(
                self.understanding.for_staff_dispatch(
                    principal, service.host.connection_id, refs, record.key
                )
                if kind == "dispatch" and record is not None and self.understanding is not None
                else None
            ),
            next_offset=next_offset if next_offset < len(projected) else None,
            domain=domain,
            monitor=monitor,
            analytics=analytics,
        )
        return detail, refs, selected_records

    def _reviewed_promise_sources_visible(
        self, principal: PrincipalContext, entry: StaffCase
    ) -> bool:
        host = self._native().host
        promise, progress = entry.collection_promise, entry.progress
        if promise is None or progress is None or len(progress.baseline_sources) != 2:
            return False
        bank = progress.baseline_sources[1]
        if not all(
            ref.evidence_id and host.authorize_artifact_read(principal, ref.resource_id, "preview")
            for ref in (promise.source, bank)
        ):
            return False
        try:
            host.artifacts.manifest(principal, bank)
            return host.artifacts.is_current(principal, promise.source)
        except (PermissionError, OSError, LookupError, ValueError):
            return False

    def _case_custody(
        self,
        principal: PrincipalContext,
        entry: StaffCase,
        frames: Sequence[WorkFrame],
        refs: tuple[ArtifactRef, ...],
    ) -> StaffCase:
        service = self._native()
        mailbox = service.host.staff_questions
        reports = []
        if mailbox is not None:
            for report in entry.reports:
                try:
                    question = mailbox.read(principal, report.question_id)
                except (PermissionError, LookupError):
                    continue
                if (question.case_id, question.owner_id, question.recipient) == (
                    entry.case_id,
                    str(principal.principal_id),
                    report.recipient,
                ) and any(
                    (reply.message_id, reply.text) == (report.message_id, report.text)
                    for reply in question.replies
                ):
                    reports.append(report)
        current = bool(refs) and set(entry.sources) == set(refs)
        promise_hidden = entry.collection_promise is not None and (
            not current or not self._reviewed_promise_sources_visible(principal, entry)
        )
        return entry.model_copy(
            update={
                "work_ids": tuple(frame.request.command_id for frame in frames),
                "reports": tuple(reports),
                **(
                    {"collection_promise": None, "progress": None, "due_at": None}
                    if promise_hidden
                    else {}
                ),
                **(
                    {}
                    if current
                    else {
                        "status": "unknown",
                        "opening": None,
                        "settlement": None,
                        "sources": (),
                        "value": None,
                        "measurements": (),
                        "progress": None,
                        "commitments": (),
                    }
                ),
            }
        )

    @staticmethod
    def _case_view(
        service: StaffCaseService,
        principal: PrincipalContext,
        case: StaffCase,
        frames: Sequence[WorkFrame],
        results: tuple[RecordResult, RecordResult] | None,
        monitor: MonitorView | None,
        refs: tuple[ArtifactRef, ...],
        remains_open: bool,
    ) -> WorkflowWorkspaceCase:
        rows: list[tuple[RecordRow | None, tuple[ArtifactRef, ...]]] = []
        measures = []
        if case.sources and results:
            rows.extend(((case.opening, results[0].sources), (case.settlement, results[1].sources)))
            for measure in case.measurements:
                if set(measure.sources) <= set(case.sources):
                    rows.append((measure.row, measure.sources))
                    units = {unit for unit in measure.row.units if unit is not None}
                    measures.append(
                        WorkspaceMeasure(
                            label=measure.label,
                            value=measure.row.value,
                            unit=next(iter(units)) if len(units) == 1 else None,
                        )
                    )
        next_actor, reply_waiting = _waiting_actor(
            service,
            principal,
            case,
            frames,
            refs,
            may_remain_open=remains_open,
        )
        return WorkflowWorkspaceCase(
            case_id=case.case_id,
            key=case.key,
            status=case.status,
            due_at=case.due_at,
            work_ids=case.work_ids,
            work_links=tuple(WorkspaceWorkLink(work_id=wid) for wid in case.work_ids),
            evidence=_row_evidence((row.source_rows, sources) for row, sources in rows if row),
            reports=tuple(
                WorkspaceReport(
                    recipient=report.recipient,
                    text=report.text,
                    received_at=report.received_at,
                )
                for report in case.reports
            ),
            measures=tuple(measures),
            next_actor=next_actor,
            reply_review_available=(
                case.status == "open" and monitor is not None and bool(monitor.available_actions)
            ),
            reply_waiting_for_source_refresh=reply_waiting,
        )

    def resolve_ask(
        self,
        principal: PrincipalContext,
        subscription_id: str,
        snapshot_id: str | None,
        case_id: str | None,
    ) -> WorkflowWorkspaceDetail:
        service = self._native()
        spec, _, _, _, _ = service.workspace_read_subscription(principal, subscription_id)
        name = _kind_from_authoring(spec.authoring_id)
        detail = self.detail(principal, name, subscription_id=subscription_id, case_id=case_id)
        if detail.coverage != "current" or (
            snapshot_id is not None and detail.snapshot_id != snapshot_id
        ):
            raise ReviewPending("This workflow snapshot changed. Open the current records.")
        return detail

    def discover_ask(
        self,
        principal: PrincipalContext,
        message: str,
    ) -> tuple[WorkspaceAskRecord, ...]:
        """Find a bounded set of current source-backed records through the signed index."""
        if self.cases is None:
            return ()
        with self.cases.workspace_read_authority(principal):
            return self._discover_ask(principal, message)

    def _discover_ask(
        self,
        principal: PrincipalContext,
        message: str,
    ) -> tuple[WorkspaceAskRecord, ...]:
        candidates = []
        for entry in self.index(principal).workflows:
            if entry.kind not in _ASK_WORKFLOW_KINDS:
                continue
            for subscription in entry.subscriptions:
                try:
                    detail, _, records = self._detail(
                        principal,
                        entry.kind,
                        subscription.subscription_id,
                        None,
                        ask_message=message,
                    )
                except (PermissionError, LookupError, ReviewPending):
                    continue
                if detail.stale or detail.coverage not in {"current", "unknown"}:
                    continue
                observed_at = detail.as_of or self._native().host.clock.now().astimezone(
                    self.timezone
                )
                for record, snapshot in records.values():
                    candidates.append(
                        WorkspaceAskRecord(
                            kind=entry.kind,
                            observed_at=observed_at,
                            finance_reporting_cutoff=detail.finance_reporting_cutoff,
                            workflow_coverage=cast(Literal["current", "unknown"], detail.coverage),
                            record=record,
                            scope=WorkspaceAskScope(
                                subscription_id=subscription.subscription_id,
                                snapshot_id=snapshot,
                                case_id=record.id,
                            ),
                        )
                    )
        visible = self._ask_visible_sources(principal, (choice.record for choice in candidates))
        return tuple(
            choice for choice in candidates if self._ask_originals_visible(choice.record, visible)
        )

    def resolve_discovered_ask(
        self,
        principal: PrincipalContext,
        scopes: Sequence[WorkspaceAskScope],
    ) -> tuple[WorkspaceAskRecord, ...]:
        """Reopen exact contributing records and check current original-source grants."""
        with self._native().workspace_read_authority(principal):
            choices = tuple(self._resolve_discovered_ask(principal, scope) for scope in scopes)
            visible = self._ask_visible_sources(principal, (choice.record for choice in choices))
            if any(not self._ask_originals_visible(choice.record, visible) for choice in choices):
                raise PermissionError("The discovery record originals are unavailable.")
            return choices

    def _resolve_discovered_ask(
        self,
        principal: PrincipalContext,
        scope: WorkspaceAskScope,
    ) -> WorkspaceAskRecord:
        service = self._native()
        spec, _, _, _, _ = service.workspace_read_subscription(principal, scope.subscription_id)
        kind = _kind_from_authoring(spec.authoring_id)
        if scope.case_id is None or kind not in _ASK_WORKFLOW_KINDS:
            raise PermissionError("The discovery record is unavailable.")
        try:
            detail = self.detail(
                principal,
                kind,
                subscription_id=scope.subscription_id,
                case_id=scope.case_id,
            )
        except (LookupError, ValueError) as error:
            raise ReviewPending("The discovery record changed.") from error
        record = detail.selected_record
        if (
            detail.stale
            or detail.coverage not in {"current", "unknown"}
            or detail.snapshot_id != scope.snapshot_id
            or record is None
            or not record.in_current_cohort
        ):
            raise ReviewPending("The discovery record changed.")
        return WorkspaceAskRecord(
            kind=kind,
            scope=scope,
            record=record,
            workflow_coverage=cast(Literal["current", "unknown"], detail.coverage),
            observed_at=detail.as_of or service.host.clock.now().astimezone(self.timezone),
            finance_reporting_cutoff=detail.finance_reporting_cutoff,
        )

    def _ask_visible_sources(
        self,
        principal: PrincipalContext,
        records: Iterable[DomainRecord],
    ) -> frozenset[EvidenceId]:
        source_ids = tuple(
            dict.fromkeys(
                EvidenceId(ref.evidence_id)
                for record in records
                for ref in record.citable_sources
                if ref.evidence_id
            )
        )
        return self.visible_follow_up_sources(principal, source_ids) if source_ids else frozenset()

    @staticmethod
    def _ask_originals_visible(record: DomainRecord, visible: frozenset[EvidenceId]) -> bool:
        return bool(record.source_refs) and all(
            ref.evidence_id is not None and EvidenceId(ref.evidence_id) in visible
            for ref in record.citable_sources
        )

    def metric(
        self,
        principal: PrincipalContext,
        kind: str,
        sid: str,
        snapshot_id: str,
        metric_id: str,
        *,
        offset: int = 0,
        record_id: str | None = None,
        operation: str | None = None,
        evidence_id: str | None = None,
    ) -> (
        WorkflowAnalyticsRecords
        | WorkflowAnalyticsOriginal
        | WorkspaceMetricUnderstanding
        | ProductEvidenceSource
    ):
        name = _kind(kind)
        self._selected(principal, name, sid)
        analytics = self.analytics
        if analytics is None:
            raise LookupError("This metric is unavailable.")
        if record_id is None:
            return analytics.records(principal, sid, name, metric_id, snapshot_id, offset=offset)
        if operation == "original":
            return analytics.original(principal, sid, name, metric_id, snapshot_id, record_id)
        if operation == "understanding":
            return WorkspaceMetricUnderstanding(
                understanding=read_workflow_analytics_understanding(
                    analytics,
                    self.understanding,
                    principal,
                    sid,
                    name,
                    metric_id,
                    snapshot_id,
                    record_id,
                ),
            )
        if operation == "evidence" and evidence_id is not None:
            return read_workflow_analytics_evidence(
                analytics,
                self.understanding,
                principal,
                sid,
                name,
                metric_id,
                snapshot_id,
                record_id,
                evidence_id,
            )
        raise LookupError("This metric record operation is unavailable.")

    def case_evidence(
        self,
        principal: PrincipalContext,
        kind: str,
        sid: str,
        snapshot_id: str,
        case_id: str | None,
        evidence_id: str,
    ) -> ProductEvidenceSource:
        detail, refs, _ = self._detail(principal, kind, sid, case_id)
        if (
            detail.stale
            or detail.snapshot_id != snapshot_id
            or (
                detail.coverage != "current" and (case_id is None or detail.selected_record is None)
            )
        ):
            raise ReviewPending("This case snapshot changed. Open the current records.")
        ref = next((ref for ref in refs if ref.evidence_id == evidence_id), None)
        if case_id is None and ref is not None:
            return self._accepted_original(principal, ref, None)

        case = detail.selected_case
        record = detail.selected_record
        row_groups: list[tuple[int, ...]] = []
        if ref is not None and case is not None and detail.coverage == "current":
            row_groups.extend(
                item.rows
                for item in case.evidence
                if (item.evidence_id, item.revision) == (evidence_id, ref.logical_revision)
            )
        if ref is not None and record is not None:
            row_groups.extend(
                item.row_numbers
                for item in record.citable_sources
                if (item.row_numbers or detail.coverage == "current")
                and (item.resource_id, item.artifact_id, item.logical_revision, item.evidence_id)
                == (ref.resource_id, ref.artifact_id, ref.logical_revision, evidence_id)
            )
        if ref is not None and row_groups:
            return self._accepted_original(principal, ref, frozenset().union(*row_groups))
        if record is not None and (promise := record.reviewed_promise) is not None:
            locations = ((promise.source, True), (promise.baseline_source, False))
            for location, require_current in locations:
                if location.evidence_id != evidence_id:
                    continue
                service = self._native()
                ref = service.host.artifacts.reference(
                    principal,
                    location.resource_id,
                    location.artifact_id,
                    location.logical_revision,
                )
                accepted = service._accepted(principal, ref)
                if accepted.evidence_id != evidence_id:
                    raise ReviewPending("The reviewed promise original changed.")
                return self._accepted_original(
                    principal,
                    accepted,
                    frozenset(location.row_numbers),
                    require_current=require_current,
                )
        if case is not None and detail.coverage == "current":
            return read_workflow_case_evidence(self.understanding, principal, case, evidence_id)
        raise LookupError("This workflow evidence is unavailable.")

    def _accepted_original(
        self,
        principal: PrincipalContext,
        ref: ArtifactRef,
        positions: frozenset[int] | None,
        *,
        require_current: bool = True,
    ) -> ProductEvidenceSource:
        from fyralis.product.goals import ProductEvidenceSource

        host = self._native().host
        source_id = ref.evidence_id
        if source_id is None:
            raise LookupError("This workflow evidence is unavailable.")
        sections = [f"{ref.artifact_id}\nAccepted revision {ref.logical_revision}"]
        if positions:
            for number, cells in read_staff_original_rows(
                host.artifacts, principal, ref, positions
            ):
                values = "\n".join(f"{name}: {value}" for name, value in cells.items())
                sections.append(f"Row {number}\n{values}")
        elif positions is not None:
            sections.append("This source has no contributing rows for the selected record.")
        else:
            sections.append("Open a case or record to see the original rows it cites.")

        if require_current and not host.artifacts.is_current(principal, ref):
            raise ReviewPending("The original source changed. Open the current records.")
        original = cast("EvidenceLedger", host.evidence).get(
            principal.tenant_id, EvidenceId(source_id), principal
        )
        if original is None or original.stable_payload_digest != ref.payload_digest:
            raise LookupError("This workflow evidence is unavailable.")
        source = ProductEvidenceSource.from_evidence(original)
        return ProductEvidenceSource(
            **source.model_dump(exclude={"content"}),
            content="\n\n".join(sections),
        )
