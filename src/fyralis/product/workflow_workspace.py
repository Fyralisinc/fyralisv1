"""Signed read projections from the installed workflow, source and Work owners."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, Literal, cast
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime

from fyralis.app.record_followups import FollowUpSource
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.app.staff_case_monitor import MonitorView, monitor_view
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX, StaffCase, StaffCaseService
from fyralis.app.staff_question_work import SEND, SentQuestion
from fyralis.connectors.operations.local_formats import CSV, read_table_with_rows
from fyralis.connectors.operations.workflow_records import (
    MEASURE_RECORDS,
    RecordCheck,
    RecordMeasurementsResult,
    evaluate_records,
)
from fyralis.execution.operating_inputs import StaffPresetName
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.product.workflow_understanding import (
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
from fyralis.product.workflow_workspace_domains import (
    DomainProjection,
    DomainRecord,
    build_workflow_domain,
    find_workflow_records,
    read_preset_observations,
)
from fyralis.tools import ArtifactRef, ToolRejected, canonical_json

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.staff_preset_runtime import PresetSource
    from fyralis.app.staff_questions import StaffQuestion
    from fyralis.connectors.operations.workflow_records import RecordRow
    from fyralis.execution.contracts import WorkFrame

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
    return cast(StaffPresetName, name)


def _kind_from_authoring(authoring_id: str) -> StaffPresetName:
    if not authoring_id.startswith(STAFF_PRESET_PREFIX):
        raise LookupError("This subscription is outside the installed workflows.")
    return _kind(authoring_id.removeprefix(STAFF_PRESET_PREFIX))


def _row_evidence(
    rows: tuple[tuple[RecordRow | None, tuple[ArtifactRef, ...]], ...],
) -> tuple[WorkspaceEvidence, ...]:
    by_ref: dict[ArtifactRef, set[int]] = defaultdict(set)
    for row, refs in rows:
        if row is None:
            continue
        for ref, positions in zip(refs, row.source_rows, strict=True):
            if positions and ref.evidence_id:
                by_ref[ref].update(positions)
    return tuple(
        WorkspaceEvidence(
            evidence_id=ref.evidence_id, revision=ref.logical_revision, artifact_id=ref.artifact_id,
            rows=tuple(sorted(positions)),
        )
        for ref, positions in by_ref.items() if ref.evidence_id is not None
    )


def _work_frames(service: StaffCaseService, p: PrincipalContext, case: StaffCase):
    for work_id in case.work_ids:
        try:
            frame = service.host.work.read_saved(p, work_id)
        except (LookupError, PermissionError, ToolRejected):
            continue
        if frame.request.command_id == work_id:
            yield frame


def _waiting_question(
    service: StaffCaseService, p: PrincipalContext, case: StaffCase, frame: WorkFrame,
) -> StaffQuestion | None:
    mailbox = service.host.staff_questions
    if mailbox is None or frame.wait is None or frame.wait.reason != "external_event":
        return None
    for result in frame.results:
        if (
            result.command_id != frame.wait.originating_action_id
            or result.tool != SEND
            or result.status != "completed"
            or result.command_id in frame.invalidated_commands
        ):
            continue
        receipt = SentQuestion.model_validate_json(result.data_json)
        if receipt.case_id != case.case_id:
            continue
        try:
            question = mailbox.read(p, receipt.native_id)
        except (PermissionError, LookupError):
            continue
        if (question.case_id, question.owner_id, question.recipient) == (
            case.case_id, str(p.principal_id), receipt.recipient,
        ):
            return question
    return None


def _source_changed(frame: WorkFrame, refs: tuple[ArtifactRef, ...]) -> bool:
    current = {(ref.resource_id, ref.artifact_id): ref for ref in refs}
    for result in frame.results:
        if (
            result.tool != MEASURE_RECORDS or result.status != "completed"
            or result.command_id in frame.invalidated_commands
        ):
            continue
        measures = RecordMeasurementsResult.model_validate_json(result.data_json)
        for measure in measures.results:
            for ref in measure.sources:
                head = current.get((ref.resource_id, ref.artifact_id))
                if head and (head.logical_revision, head.sha256) != (
                    ref.logical_revision, ref.sha256,
                ):
                    return True
    return False


def _waiting_actor(service, principal, case, frames, current_refs, *, may_remain_open=True):
    if not frames or frames[-1].status != "waiting" or frames[-1].wait is None:
        return None, False
    frame = frames[-1]
    if frame.wait.reason == "human_decision" and case.status == "open":
        return str(principal.principal_id), False
    question = _waiting_question(service, principal, case, frame)
    if question is None:
        return None, False
    if may_remain_open and question.replies and _source_changed(frame, current_refs):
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

    def setup(self, principal: PrincipalContext, kind: str):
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
                self.installation, principal, name, self.importer_setups[name],
            )
        raise PermissionError("This workflow setup is unavailable.")

    def _importer_setup_available(self, principal: PrincipalContext, kind: StaffPresetName) -> bool:
        from fyralis.product.staff_preset_setup import authorize_importer_setup

        if self.installation is None or kind not in self.importer_setups:
            return False
        try:
            authorize_importer_setup(
                self.installation, principal, kind, self.importer_setups[kind],
            )
        except PermissionError:
            return False
        return True

    def _native(self) -> StaffCaseService:
        if self.cases is None:
            raise PermissionError("This workflow subscription is unavailable.")
        return self.cases

    def index(
        self, principal: PrincipalContext, *, only: StaffPresetName | None = None,
    ) -> WorkflowWorkspaceIndex:
        grouped: dict[StaffPresetName, list[WorkspaceSubscription]] = defaultdict(list)
        service = self.cases
        use_native = False
        setup = frozenset()
        if service is not None:
            try:
                owned, setup = service.workspace_presets(
                    principal, STAFF_PRESET_PREFIX + only if only is not None else None,
                )
                use_native = True
            except PermissionError:
                owned = ()
            now = service.host.clock.now()
            for sid, authoring_id, ends_at, paused in owned:
                kind = _kind_from_authoring(authoring_id)
                grouped[kind].append(WorkspaceSubscription(
                    subscription_id=sid,
                    status="ended" if now >= ends_at else "paused" if paused else "active",
                ))
        entries = []
        for kind, label in _KIND_LABELS.items():
            if only is not None and kind != only:
                continue
            setup_available = (
                STAFF_PRESET_PREFIX + kind in setup
                or self._importer_setup_available(principal, kind)
            )
            subscriptions = tuple(grouped[kind])
            delegation = kind == "management" and self.management_available(principal)
            if use_native or setup_available or delegation:
                entries.append(WorkflowWorkspaceEntry(
                    kind=kind,
                    label=label,
                    status=(
                        "available" if subscriptions
                        else "setup_required" if setup_available
                        else "unavailable"
                    ),
                    setup_available=setup_available,
                    subscriptions=subscriptions,
                    management_delegation_available=delegation,
                ))
        return WorkflowWorkspaceIndex(workflows=tuple(entries))

    def _selected(self, principal, kind, subscription_id, *, with_cases=False):
        service = self._native()
        spec, pin, paused, entries = service.workspace_subscription(
            principal, subscription_id, with_cases=with_cases,
        )
        if spec.authoring_id != STAFF_PRESET_PREFIX + kind:
            raise PermissionError("This subscription does not belong to the selected workflow.")
        return spec, pin, paused, entries

    def detail(
        self,
        principal: PrincipalContext,
        kind: str,
        *,
        subscription_id: str | None = None,
        case_id: str | None = None,
        offset: int = 0,
    ) -> WorkflowWorkspaceDetail:
        detail, _, _ = self._detail(principal, kind, subscription_id, case_id, offset)
        return detail

    def follow_up_records(
        self, principal: PrincipalContext, kind: StaffPresetName, subscription_id: str,
        selectors: set[str],
    ) -> dict[str, tuple[DomainRecord, str]]:
        """Use one current source comparison to sign the requested exact record routes."""
        _, _, records = self._detail(
            principal, kind, subscription_id, None, follow_up_selectors=selectors,
        )
        return records

    def visible_follow_up_sources(
        self, principal: PrincipalContext, source_ids: tuple[EvidenceId, ...],
    ) -> frozenset[EvidenceId]:
        return self._native().host.evidence.visible_ids(principal.tenant_id, source_ids, principal)

    def historical_collection_postings(
        self, principal: PrincipalContext, sid: str, source: FollowUpSource,
    ) -> dict[tuple[str, ...], RecordRow]:
        """Replay a legacy request's accepted bank revision with its reviewed NPR selector."""
        service = self._native()
        spec, _, _, _ = self._selected(principal, "collections", sid)
        bank = spec.settlement.sources[1]
        if (bank.source.resource_id, bank.source.artifact_id) != (
            source.resource_id, source.artifact_id,
        ):
            return {}
        ref = service.host.artifacts.reference(
            principal, source.resource_id, source.artifact_id, source.logical_revision,
        )
        accepted = service._accepted(principal, ref)
        if accepted.evidence_id != source.evidence_id:
            return {}
        result = evaluate_records(
            service.host.artifacts, principal, RecordCheck(
                sources=(bank.model_copy(update={"source": accepted}),),
                operation="sum", comparison="ge", threshold="0",
            ),
        )
        return {row.key: row for row in result.rows}

    def _detail(
        self, principal, kind, subscription_id, case_id, offset=0, *,
        follow_up_selectors=frozenset(),
    ):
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
        spec, pin, _, entries = selected
        if (
            case_id is not None and not case_id.startswith("source-row:")
            and not any(case.case_id == case_id for case in entries)
        ):
            raise LookupError("This case is unavailable.")
        return self._snapshot(
            principal, name, subscription_id, spec, pin, entries, case_id, overview,
            follow_up_selectors=follow_up_selectors,
        )

    def attention_cases(
        self, principal: PrincipalContext, kind: StaffPresetName, subscription_id: str,
    ) -> tuple[WorkspaceCaseAttention, ...]:
        """Read open findings under the same live subscription and source scope as detail."""
        service = self._native()
        spec, _, _, entries = self._selected(principal, kind, subscription_id, with_cases=True)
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
            projected.append(WorkspaceCaseAttention(
                case_id=entry.case_id,
                key=entry.key,
                due_at=entry.due_at,
                work_ids=tuple(frame.request.command_id for frame in frames),
                next_actor=actor,
                basis_revision=_digest(*(ref.model_dump(mode="json") for ref in entry.sources)),
            ))
        return tuple(projected)

    def _snapshot(
        self, principal, kind, sid, spec, pin, entries, case_id, overview, *, follow_up_selectors,
    ):
        service = self._native()
        now = service.host.clock.now().astimezone(self.timezone)
        monitor = monitor_view(service, principal, sid)
        try:
            results = service._results(principal, spec)
        except (ValueError, OSError, LookupError):
            results = None

        refs = tuple(dict.fromkeys(ref for result in results or () for ref in result.sources))
        stale = bool(results) and any(
            case.sources and set(case.sources) != set(refs) for case in entries
        )
        coverage = (
            "stale" if stale
            else "current" if results and all(result.complete for result in results)
            else "unknown"
        )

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
            remains_open = bool(current) and service._status(
                current[0].get(entry.key), current[1].get(entry.key), tracked=True,
            ) == "open"
            projected.append(self._case_view(
                service, principal, safe, latest, results, monitor, refs, remains_open,
            ))
        projected.sort(key=lambda row: (
            row.status != "open", row.due_at is None, row.due_at, row.case_id,
        ))

        scope_id = _digest(
            service.host.connection_id, str(principal.tenant_id), str(principal.principal_id),
            sid, pin.model_dump(mode="json"),
        )
        domain = None
        if results is not None and not stale:
            try:
                observations = read_preset_observations(
                    service, principal, spec, authorized, results,
                )
                domain = build_workflow_domain(kind, observations, as_of=now, scope_id=scope_id)
            except (ValueError, OSError, LookupError):
                coverage = "unknown"
        analytics = self.analytics.summary(principal, sid, kind) if self.analytics else None

        selections = follow_up_selectors if case_id is None else {case_id}
        records = {}
        if selections and domain is not None:
            records = {
                selector: row for row in domain.records
                for selector in (row.id, row.source_record_id) if selector in selections
            }
            missing = selections - records.keys()
            if missing:
                records.update(find_workflow_records(
                    kind, observations, missing, as_of=now, scope_id=scope_id,
                ))
        cases_by_id = {row.case_id: row for row in projected}

        def select_case(selector, selected_record):
            native_id = selected_record.native_case_id if selected_record else selector
            chosen = cases_by_id.get(native_id)
            if chosen is not None and kind == "collections" and coverage == "current" and results:
                selector = spec.opening.sources[0]
                key = dict(zip(selector.keys, chosen.key, strict=True))
                source = results[0].sources[0]
                if (
                    self.understanding is not None
                    and chosen.evidence
                    and source.resource_id == "erp-receivables"
                    and {"dealer_id", "currency", "invoice_id"} <= key.keys()
                ):
                    chosen = WorkflowWorkspaceCase(
                        **chosen.model_dump(exclude={"understanding"}),
                        understanding=self.understanding(
                            principal, dealer_id=key["dealer_id"], currency=key["currency"],
                            invoice_id=key["invoice_id"], source=source,
                        ),
                    )
            return chosen

        record = records.get(case_id)
        chosen = select_case(case_id, record) if case_id is not None else None
        if case_id is not None and chosen is None and record is None:
            if stale:
                raise ReviewPending("The source record changed. Open the current records.")
            raise LookupError("This source record is unavailable.")
        if any(not service.host.artifacts.is_current(principal, ref) for ref in refs):
            raise ReviewPending("A source changed while opening this workspace. Read it again.")

        sources = tuple(
            WorkspaceSource(
                evidence_id=ref.evidence_id, revision=ref.logical_revision,
                artifact_id=ref.artifact_id,
            )
            for ref in refs if ref.evidence_id
        )
        source_revision = _digest(*(ref.model_dump(mode="json") for ref in refs)) if refs else None

        def sign_snapshot(selector, selected_record, selected_case):
            snapshot_cases = (selected_case,) if selected_case else ()
            snapshot_domain = None
            if selected_record is not None:
                snapshot_domain = selected_record.model_dump(mode="json")
            elif selector is None:
                snapshot_cases = projected
                if domain is not None:
                    snapshot_domain = domain.model_dump(
                        mode="json", exclude={"metrics": {"__all__": {"as_of"}}},
                    )
            return _digest(
                scope_id, principal.model_dump(mode="json"), selector, source_revision, coverage,
                self.timezone.key, now.date().isoformat(),
                int(now.timestamp()) // _CONTEXT_WINDOW_SECONDS, monitor.state, monitor.revision,
                [row.model_dump(mode="json") for row in snapshot_cases],
                snapshot_domain,
                analytics.snapshot_id if analytics else None,
            )

        selected_records = {
            selector: (selected_record, sign_snapshot(
                selector, selected_record, select_case(selector, selected_record),
            ))
            for selector, selected_record in records.items() if selector in follow_up_selectors
        }
        offset = overview["offset"]
        next_offset = offset + _PAGE_SIZE
        as_of = now if coverage == "current" else None
        if stale and monitor.last_successful_input_at is not None:
            as_of = monitor.last_successful_input_at.astimezone(self.timezone)
        detail = WorkflowWorkspaceDetail(
            **overview,
            subscription_id=sid,
            snapshot_id=sign_snapshot(case_id, record, chosen),
            as_of=as_of,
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
            next_offset=next_offset if next_offset < len(projected) else None,
            domain=domain,
            monitor=monitor,
            analytics=analytics,
        )
        return detail, refs, selected_records

    def _case_custody(self, principal, entry, frames, refs):
        service = self._native()
        mailbox = service.host.staff_questions
        reports = []
        if mailbox is not None:
            for report in entry.reports:
                try:
                    question = mailbox.read(principal, report.question_id)
                except (PermissionError, LookupError):
                    continue
                if (
                    (question.case_id, question.owner_id, question.recipient)
                    == (entry.case_id, str(principal.principal_id), report.recipient)
                    and any(
                        (reply.message_id, reply.text) == (report.message_id, report.text)
                        for reply in question.replies
                    )
                ):
                    reports.append(report)
        current = bool(refs) and set(entry.sources) == set(refs)
        return entry.model_copy(update={
            "work_ids": tuple(frame.request.command_id for frame in frames),
            "reports": tuple(reports),
            **({} if current else {
                "status": "unknown", "opening": None, "settlement": None, "sources": (),
                "value": None, "measurements": (), "progress": None, "commitments": (),
            }),
        })

    @staticmethod
    def _case_view(service, principal, case, frames, results, monitor, refs, remains_open):
        rows = []
        measures = []
        if case.sources and results:
            rows.extend(((case.opening, results[0].sources), (case.settlement, results[1].sources)))
            for measure in case.measurements:
                if set(measure.sources) <= set(case.sources):
                    rows.append((measure.row, measure.sources))
                    units = {unit for unit in measure.row.units if unit is not None}
                    measures.append(WorkspaceMeasure(
                        label=measure.label, value=measure.row.value,
                        unit=next(iter(units)) if len(units) == 1 else None,
                    ))
        next_actor, reply_waiting = _waiting_actor(
            service, principal, case, frames, refs, may_remain_open=remains_open,
        )
        return WorkflowWorkspaceCase(
            case_id=case.case_id,
            key=case.key,
            status=case.status,
            due_at=case.due_at,
            work_ids=case.work_ids,
            work_links=tuple(WorkspaceWorkLink(work_id=wid) for wid in case.work_ids),
            evidence=_row_evidence(tuple(rows)),
            reports=tuple(WorkspaceReport(
                recipient=report.recipient, text=report.text, received_at=report.received_at,
            ) for report in case.reports),
            measures=tuple(measures),
            next_actor=next_actor,
            reply_review_available=case.status == "open" and bool(monitor.available_actions),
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
        spec, _, _, _ = service.workspace_subscription(principal, subscription_id)
        name = _kind_from_authoring(spec.authoring_id)
        detail = self.detail(principal, name, subscription_id=subscription_id, case_id=case_id)
        if detail.coverage != "current" or (
            snapshot_id is not None and detail.snapshot_id != snapshot_id
        ):
            raise ReviewPending("This workflow snapshot changed. Open the current records.")
        return detail

    def metric(
        self, principal, kind, sid, snapshot_id, metric_id, *, offset=0,
        record_id=None, operation=None, evidence_id=None,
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
                    analytics, self.understanding, principal, sid, name, metric_id,
                    snapshot_id, record_id,
                ),
            )
        if operation == "evidence" and evidence_id is not None:
            return read_workflow_analytics_evidence(
                analytics, self.understanding, principal, sid, name, metric_id,
                snapshot_id, record_id, evidence_id,
            )
        raise LookupError("This metric record operation is unavailable.")

    def case_evidence(self, principal, kind, sid, snapshot_id, case_id, evidence_id):
        detail, refs, _ = self._detail(principal, kind, sid, case_id)
        if detail.stale or detail.snapshot_id != snapshot_id or (
            detail.coverage != "current" and (case_id is None or detail.selected_record is None)
        ):
            raise ReviewPending("This case snapshot changed. Open the current records.")
        ref = next((ref for ref in refs if ref.evidence_id == evidence_id), None)
        if case_id is None and ref is not None:
            return self._accepted_original(principal, ref, None)

        case = detail.selected_case
        record = detail.selected_record
        row_groups = []
        if ref is not None and case is not None and detail.coverage == "current":
            row_groups.extend(
                item.rows for item in case.evidence
                if (item.evidence_id, item.revision) == (evidence_id, ref.logical_revision)
            )
        if ref is not None and record is not None:
            row_groups.extend(
                item.row_numbers for item in record.source_refs
                if (item.row_numbers or detail.coverage == "current")
                and (item.resource_id, item.artifact_id, item.logical_revision, item.evidence_id)
                == (ref.resource_id, ref.artifact_id, ref.logical_revision, evidence_id)
            )
        if ref is not None and row_groups:
            return self._accepted_original(principal, ref, frozenset().union(*row_groups))
        if case is not None and detail.coverage == "current":
            return read_workflow_case_evidence(self.understanding, principal, case, evidence_id)
        raise LookupError("This workflow evidence is unavailable.")

    def _accepted_original(self, principal, ref, positions):
        from fyralis.product.goals import ProductEvidenceSource

        host = self._native().host
        source_id = ref.evidence_id
        if source_id is None:
            raise LookupError("This workflow evidence is unavailable.")
        sections = [f"{ref.artifact_id}\nAccepted revision {ref.logical_revision}"]
        if positions:
            if ref.media_type != CSV:
                raise LookupError("The original table format cannot be opened in this workflow.")
            original = read_table_with_rows(host.artifacts.read(principal, ref), ref.media_type)
            rows = [(number, cells) for number, cells in original if number in positions]
            if {number for number, _ in rows} != positions:
                raise ReviewPending("The contributing rows changed. Open the current records.")
            for number, cells in rows:
                values = "\n".join(f"{name}: {value}" for name, value in cells.items())
                sections.append(f"Row {number}\n{values}")
        elif positions is not None:
            sections.append("This source has no contributing rows for the selected record.")
        else:
            sections.append("Open a case or record to see the original rows it cites.")

        if not host.artifacts.is_current(principal, ref):
            raise ReviewPending("The original source changed. Open the current records.")
        original = host.evidence.get(principal.tenant_id, EvidenceId(source_id), principal)
        if original is None or original.stable_payload_digest != ref.payload_digest:
            raise LookupError("This workflow evidence is unavailable.")
        source = ProductEvidenceSource.from_evidence(original)
        return ProductEvidenceSource(
            **source.model_dump(exclude={"content"}), content="\n\n".join(sections),
        )
