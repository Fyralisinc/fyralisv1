"""Bounded subscriptions to an already published Work method, with source-verified cases."""

from __future__ import annotations

import hashlib
import json
import logging
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta
from decimal import Decimal, localcontext
from string import Formatter
from threading import Lock
from typing import TYPE_CHECKING, Annotated, Any, Literal, Self, TypedDict, cast

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, JsonValue, model_validator

from fyralis.app.jagadamba_staff_presets import require_daily_opening
from fyralis.app.staff_case_monitor import admissions_paused, record_monitor_check
from fyralis.app.staff_collection_cutoff import (
    KATHMANDU,
    CollectionsCutoff,
    approved_collections_cutoff,
    latest_collections_cutoff,
)
from fyralis.connectors import (
    RECORDS_CHECK,
    RecordCheck,
    RecordResult,
    RecordRow,
    evaluate_records,
    parse_record_decimal,
    read_table_with_rows,
)
from fyralis.evidence import EvidenceLedger
from fyralis.execution import (
    AskPreparationContext,
    CapabilityBindingRef,
    PreparationAuthority,
    PreparationCommand,
    PreparationFeedback,
    PreparationRecipe,
    WorkConflict,
    WorkFrame,
    WorkNotFound,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    ToolInvocation,
    ToolRejected,
    canonical_json,
)

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.staff_collections_evidence import StaffCollectionsEvidence
    from fyralis.app.staff_preset_runtime import StaffPresetRuntime
    from fyralis.app.staff_questions import StaffQuestions, StaffQuestionView
    from fyralis.app.staff_workflow_evidence import StaffWorkflowEvidence
    from fyralis.app.workflow_authoring import WorkflowAuthoringService

    class _CaseObservations(TypedDict):
        progress: StaffCaseProgress | None
        commitments: tuple[StaffCaseCommitment, ...]

    class _ProgressBasis(TypedDict):
        baseline: str
        baseline_sources: tuple[ArtifactRef, ...]
        baseline_rows: tuple[int, ...]
        unit: str | None

    class _CommitmentTerms(TypedDict):
        message_id: str
        promised: str
        due_at: datetime


Key = Annotated[str, Field(min_length=1, max_length=200)]
Amount = Annotated[str, Field(min_length=1, max_length=100)]
CaseStatus = Literal["open", "verified", "unknown"]
_ACTIVE_WORK = {"queued", "running", "waiting"}
_WORK_PREFIX = "staff-case:"
STAFF_PRESET_PREFIX = "jagadamba-staff:"
_WORKSPACE_COMPARISONS = 96
_WORKSPACE_COMPARISON_ROWS = 2048
_WORKSPACE_ORIGINAL_BYTES = 32 * 1024 * 1024


class _WorkspaceOriginals:
    """Keep verified bytes for the duration of one signed workspace read."""

    def __init__(self, store: ArtifactStore, principal: PrincipalContext) -> None:
        self.store = store
        self.principal = principal
        self._originals: dict[ArtifactRef, bytes] = {}
        self._bytes = 0

    def read(self, principal: PrincipalContext, ref: ArtifactRef) -> bytes:
        if principal != self.principal:
            raise PermissionError("A workspace read belongs to its signed principal.")
        raw = self._originals.get(ref)
        if raw is None:
            raw = self.store.read(principal, ref)
            if self._bytes + len(raw) <= _WORKSPACE_ORIGINAL_BYTES:
                self._originals[ref] = raw
                self._bytes += len(raw)
        return raw


@dataclass(frozen=True)
class _CaseMethod:
    method: CapabilityBindingRef
    instruction: str
    outcome: str


class CaseSourceSlot(Contract):
    check: Literal["opening", "settlement"]
    index: int = Field(ge=0, lt=8)
    field: Literal[
        "resource_id",
        "artifact_id",
        "logical_revision",
        "sha256",
        "media_type",
        "byte_count",
        "evidence_id",
        "payload_digest",
        "reference_json",
    ]


class StaffCaseSubscription(Contract):
    authoring_id: Key
    opening: RecordCheck
    settlement: RecordCheck
    values: dict[Key, JsonValue] = Field(default_factory=dict, max_length=64)
    key_slots: dict[Key, Annotated[int, Field(ge=0, lt=4)]] = Field(
        default_factory=dict, max_length=64
    )
    case_slot: Key | None = None
    source_slots: dict[Key, CaseSourceSlot] = Field(default_factory=dict, max_length=64)
    text_slots: dict[Key, Annotated[str, Field(min_length=1, max_length=2000)]] = Field(
        default_factory=dict, max_length=64
    )
    progress_source: int | None = Field(default=None, ge=0, lt=8)
    follow_up_seconds: int | None = Field(default=None, ge=1, le=31536000)
    collections_cutoff: CollectionsCutoff | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    collections_promises: tuple[Key, Key] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    ends_at: AwareDatetime
    max_cases: int = Field(default=10, ge=1, le=100)
    max_runs: int = Field(default=20, ge=1, le=500)

    @model_validator(mode="after")
    def mappings(self) -> StaffCaseSubscription:
        if (self.collections_cutoff is not None or self.collections_promises is not None) and (
            self.authoring_id != STAFF_PRESET_PREFIX + "collections"
            or self.collections_cutoff is None
            or self.collections_promises is None
            or self.follow_up_seconds is not None
            or self.progress_source != 1
            or self.values.get("staff_channel") != "web"
        ):
            raise ValueError("Use the reviewed signed Collections promise and cutoff policy.")
        if self.progress_source is not None and self.progress_source >= len(
            self.settlement.sources
        ):
            raise ValueError("The commitment measure must select a settlement source.")
        width = len(self.opening.sources[0].keys)
        if len(self.settlement.sources[0].keys) != width or any(
            pos >= width for pos in self.key_slots.values()
        ):
            raise ValueError("Use the same business key for opening, settlement and Work inputs.")
        names = [*self.values, *self.key_slots, *self.source_slots, *self.text_slots]
        fields = {"value", *(f"key_{i}" for i in range(width))}
        for template in self.text_slots.values():
            if any(
                (field is not None and field not in fields) or conversion or fmt
                for _, field, fmt, conversion in Formatter().parse(template)
            ):
                raise ValueError("Use literal text and named case keys or the comparison value.")
        if self.case_slot:
            names.append(self.case_slot)
        if len(names) != len(set(names)) or "work_id" in names:
            raise ValueError("Each taught input must have one source. Work assigns its own ID.")
        for selector in self.source_slots.values():
            if selector.index >= len(getattr(self, selector.check).sources):
                raise ValueError("The selected source position is outside the reviewed check.")
        return self


class StaffCaseInstallment(Contract):
    commitment_id: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    amount: Amount
    due_at: AwareDatetime


class StaffCaseReplyReview(Contract):
    question_id: Key
    message_id: Key
    due_at: AwareDatetime | None = None
    amount: Amount | None = None
    reason: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    installments: tuple[StaffCaseInstallment, ...] = Field(
        default=(), max_length=20, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def terms(self) -> StaffCaseReplyReview:
        if self.installments:
            if self.amount is not None:
                raise ValueError("Record a single amount or separate installments.")
            if len({term.commitment_id for term in self.installments}) != len(self.installments):
                raise ValueError("Give each installment a distinct reference within the question.")
        elif self.due_at is None:
            raise ValueError("Choose a follow-up date or record dated installments.")
        return self


class StaffCaseReport(StaffCaseReplyReview):
    recipient: Key
    text: str
    received_at: AwareDatetime


class CollectionsPromiseReview(Contract):
    logical_revision: int = Field(ge=1)
    row_number: int = Field(ge=2)


class CollectionsPromiseTerms(Contract):
    account: Key
    bill: Key
    currency: Literal["NPR"]
    staff: Key
    amount: Amount
    due_at: AwareDatetime
    reported_at: AwareDatetime
    text: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]

    @model_validator(mode="after")
    def terms(self) -> CollectionsPromiseTerms:
        if parse_record_decimal(self.amount) <= 0 or self.due_at <= self.reported_at:
            raise ValueError("Use a positive amount and a cutoff following the staff report.")
        return self


class ReviewedCollectionsPromise(CollectionsPromiseTerms):
    source: ArtifactRef
    source_row: int = Field(ge=2)

    @model_validator(mode="after")
    def accepted_source(self) -> ReviewedCollectionsPromise:
        if not self.source.evidence_id or not self.source.payload_digest:
            raise ValueError("The Sales report requires an accepted original.")
        return self


class StaffCaseProgress(Contract):
    question_id: Key | None
    message_id: Key
    promised: str
    baseline: str
    baseline_sources: tuple[ArtifactRef, ...]
    baseline_rows: tuple[int, ...]
    unit: str | None
    due_at: AwareDatetime
    posted: str | None = None
    sources: tuple[ArtifactRef, ...] = ()
    status: Literal["pending", "partial", "kept", "missed", "unknown"] = "unknown"

    def observed(
        self,
        index: int | None,
        row: RecordRow | None,
        sources: tuple[ArtifactRef, ...],
        now: datetime,
    ) -> Self:
        amount = (
            row.operands[index] if index is not None and row and row.status != "unknown" else None
        )
        if amount is None or cast(RecordRow, row).units[cast(int, index)] != self.unit:
            return self.with_posting(None, sources, now)
        with localcontext() as context:
            context.prec = 512
            return self.with_posting(Decimal(amount) - Decimal(self.baseline), sources, now)

    def with_posting(
        self, deposited: Decimal | None, sources: tuple[ArtifactRef, ...], now: datetime
    ) -> Self:
        if deposited is None:
            status = "unknown"
        elif deposited >= Decimal(self.promised):
            status = "kept"
        elif now >= self.due_at:
            status = "missed"
        elif deposited > 0:
            status = "partial"
        else:
            status = "pending"
        return self.model_copy(
            update={
                "status": status,
                "posted": format(deposited, "f") if deposited is not None else None,
                "sources": sources,
            }
        )


class StaffCaseCommitment(StaffCaseProgress):
    commitment_id: Key
    question_id: Key


class StaffCaseMeasurement(Contract):
    label: Key
    row: RecordRow
    sources: tuple[ArtifactRef, ...]


class StaffCase(Contract):
    case_id: Key
    key: tuple[str, ...]
    status: CaseStatus
    due_at: AwareDatetime | None = None
    opening: RecordRow | None = None
    settlement: RecordRow | None = None
    sources: tuple[ArtifactRef, ...] = ()
    value: str | None = None
    work_ids: tuple[str, ...] = ()
    reports: tuple[StaffCaseReport, ...] = ()
    collection_promise: ReviewedCollectionsPromise | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    collection_inquiry_work_id: Key | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    progress: StaffCaseProgress | None = Field(default=None, exclude_if=lambda value: value is None)
    commitments: tuple[StaffCaseCommitment, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    measurements: tuple[StaffCaseMeasurement, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    # A durable reservation pins the exact native command across a worker crash.
    pending: PreparationCommand | None = Field(default=None, exclude_if=lambda v: v is None)
    needs_run: bool = False


def _observed_commitments(
    commitments: tuple[StaffCaseCommitment, ...],
    index: int | None,
    row: RecordRow | None,
    sources: tuple[ArtifactRef, ...],
    now: datetime,
) -> tuple[StaffCaseCommitment, ...]:
    if not commitments:
        return ()
    amount = row.operands[index] if index is not None and row and row.status != "unknown" else None
    if amount is None or any(
        cast(RecordRow, row).units[cast(int, index)] != term.unit for term in commitments
    ):
        return tuple(term.with_posting(None, sources, now) for term in commitments)
    with localcontext() as context:
        context.prec = 512
        total = Decimal(amount)
        allocated = []
        end = Decimal(commitments[0].baseline)
        for term in commitments:
            # Each installment starts beyond its own baseline and all earlier allocations.
            start = max(Decimal(term.baseline), end)
            movement = min(Decimal(term.promised), max(Decimal(0), total - start))
            allocated.append(term.with_posting(movement, sources, now))
            end = start + movement
        return tuple(allocated)


def _observations(
    case: StaffCase,
    index: int | None,
    row: RecordRow | None,
    sources: tuple[ArtifactRef, ...],
    now: datetime,
) -> _CaseObservations:
    return {
        "progress": case.progress.observed(index, row, sources, now) if case.progress else None,
        "commitments": _observed_commitments(case.commitments, index, row, sources, now),
    }


def _unverified_case(case: StaffCase, spec: StaffCaseSubscription, now: datetime) -> StaffCase:
    return case.model_copy(
        update={
            "status": "unknown",
            "value": None,
            "opening": None,
            "settlement": None,
            "sources": (),
            "measurements": (),
            **_observations(case, spec.progress_source, None, (), now),
            "pending": None,
            "needs_run": case.needs_run or case.status == "verified" or case.pending is not None,
        }
    )


def _next_follow_up(
    commitments: tuple[StaffCaseCommitment, ...], after: datetime, follow_up: datetime | None = None
) -> datetime | None:
    next_dates = [
        term.due_at for term in commitments if term.due_at > after and term.status != "kept"
    ]
    if follow_up is not None:
        next_dates.append(follow_up)
    return min(next_dates, default=None)


def accepted_staff_case_source(
    host: CompanyWorkInstallation, p: PrincipalContext, head: ArtifactRef
) -> ArtifactRef:
    # An unpublished workspace revision cannot serve as independent business evidence.
    with host.connect() as conn:
        row = conn.execute(
            "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
            "AND source_instance_id=%s "
            "AND source_item_key=%s AND revision_key=%s",
            (
                str(p.tenant_id),
                str(host.artifact_source(head.resource_id)),
                head.artifact_id,
                f"{head.logical_revision}:{head.sha256}",
            ),
        ).fetchone()
    evidence = (
        cast(EvidenceLedger, host.evidence).get(p.tenant_id, EvidenceId(row[0]), p) if row else None
    )
    if evidence is None:
        raise PermissionError("A subscribed record must be a visible accepted source occurrence.")
    content = json.loads(evidence.candidate.content)
    with host.connect() as conn:
        delivered = conn.execute(
            "SELECT intent_json,output_json FROM tool_execution.actions "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s AND status='confirmed'",
            (str(p.tenant_id), content.get("native_principal"), content.get("native_command")),
        ).fetchone()
    if delivered is None or json.loads(delivered[0])["tool"] not in (
        {"tool_id": "artifact.upload", "version": 1},
        {"tool_id": "artifact.import", "version": 1},
    ):
        raise PermissionError("The source requires a confirmed original import.")
    receipt = ArtifactOutput.model_validate_json(delivered[1])
    if not any(
        host.artifacts._base(item) == host.artifacts._base(head) for item in receipt.artifacts
    ):
        raise PermissionError("The import receipt differs from the subscribed source.")
    ref = head.model_copy(
        update={
            "evidence_id": str(evidence.evidence_id),
            "payload_digest": evidence.stable_payload_digest,
        }
    )
    host.artifacts.manifest(p, ref)
    return ref


class StaffCaseService:
    def __init__(self, host: CompanyWorkInstallation, authoring: WorkflowAuthoringService) -> None:
        self.host, self.authoring, self.connect = host, authoring, host.connect
        self.presets: StaffPresetRuntime | None = None
        self.collection_evidence: StaffCollectionsEvidence | None = None
        self.workflow_evidence: StaffWorkflowEvidence | None = None
        self._workspace_read_authorizer: ContextVar[
            tuple[_WorkspaceOriginals, Callable[[str, bool], None]] | None
        ] = ContextVar("staff_case_workspace_read_authorizer", default=None)
        self._workspace_comparisons: OrderedDict[tuple[PrincipalContext, str], RecordResult] = (
            OrderedDict()
        )
        self._comparison_lock = Lock()
        self._issuing: ContextVar[PreparationCommand | None] = ContextVar(
            "staff_case_issuing", default=None
        )
        self._next_operator = 0

    @contextmanager
    def _db(self, p: PrincipalContext) -> Iterator[Connection[Any]]:
        with self.connect() as conn, conn.transaction():
            conn.execute(
                "SELECT set_config('fyralis.tenant_id',%s,true),"
                "set_config('fyralis.principal_id',%s,true)",
                self._owner(p),
            )
            yield conn

    @staticmethod
    def _owner(p: PrincipalContext) -> tuple[str, str]:
        return str(p.tenant_id), str(p.principal_id)

    @contextmanager
    def workspace_read_authority(self, p: PrincipalContext) -> Iterator[None]:
        """Share current preset references and verified originals in one signed read."""
        presets = self.presets
        if presets is None or self._current_workspace_authorizer(p) is not None:
            yield
            return
        originals = _WorkspaceOriginals(self.host.artifacts, p)
        token = self._workspace_read_authorizer.set((originals, presets.read_authorizer(p)))
        try:
            yield
        finally:
            self._workspace_read_authorizer.reset(token)

    def _current_workspace_authorizer(
        self, p: PrincipalContext
    ) -> Callable[[str, bool], None] | None:
        scope = self._workspace_read_authorizer.get()
        return scope[1] if scope is not None and scope[0].principal == p else None

    def _compare_records(self, p: PrincipalContext, rule: RecordCheck) -> RecordResult:
        scope = self._workspace_read_authorizer.get()
        if scope is None or scope[0].principal != p:
            return evaluate_records(self.host.artifacts, p, rule)
        originals = scope[0]
        refs = tuple(dict.fromkeys(source.source for source in rule.sources))
        if sum(ref.byte_count for ref in refs) > _WORKSPACE_ORIGINAL_BYTES:
            return evaluate_records(originals, p, rule)
        # Reauthorize and verify the exact immutable bytes in each signed read. The
        # cache holds arithmetic only. Callers still check current heads and cutoffs.
        for ref in refs:
            originals.read(p, ref)
        key = p, rule.model_dump_json()
        with self._comparison_lock:
            result = self._workspace_comparisons.get(key)
            if result is not None:
                self._workspace_comparisons.move_to_end(key)
                return result
        result = evaluate_records(originals, p, rule)
        if len(result.rows) <= _WORKSPACE_COMPARISON_ROWS:
            with self._comparison_lock:
                self._workspace_comparisons[key] = result
                self._workspace_comparisons.move_to_end(key)
                if len(self._workspace_comparisons) > _WORKSPACE_COMPARISONS:
                    self._workspace_comparisons.popitem(last=False)
        return result

    def _workspace_binding(
        self,
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        expected: CapabilityBindingRef | None,
        *,
        require_sales_report: bool = True,
    ) -> _CaseMethod:
        authorize = self._current_workspace_authorizer(p)
        if authorize is not None:
            return self._binding(
                p,
                spec,
                expected,
                require_sales_report=require_sales_report,
                preset_authorizer=authorize,
            )
        if require_sales_report:
            return self._binding(p, spec, expected)
        return self._binding(p, spec, expected, require_sales_report=False)

    def _binding(
        self,
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        expected: CapabilityBindingRef | None = None,
        *,
        require_sales_report: bool = True,
        preset_authorizer: Callable[[str, bool], None] | None = None,
    ) -> _CaseMethod:
        self.authoring.operator(p, "use")
        if spec.authoring_id.startswith(STAFF_PRESET_PREFIX):
            if self.presets is None:
                raise PermissionError("This built-in workflow is unavailable.")
            method = self.presets.pin(spec.authoring_id)
            if expected is not None and method != expected:
                raise PermissionError("The reviewed built-in workflow version changed.")
            if preset_authorizer is None:
                self.presets.validate_plan(p, spec, require_sales_report=require_sales_report)
            else:
                self.presets.check_plan(spec)
                preset_authorizer(spec.authoring_id, require_sales_report)
            self._authorize_sources(p, spec)
            title = self.presets.title(spec.authoring_id)
            return _CaseMethod(method, f"Run {title}", f"Verify the case records for {title}.")
        frame = self.authoring.store.read(p, spec.authoring_id)
        published_method = frame.method
        if (
            frame.phase != "reusable"
            or published_method is None
            or (expected is not None and published_method != expected)
        ):
            raise PermissionError(
                "A case subscription requires the exact published, reviewed method."
            )
        binding = self.host.execution.read(
            p,
            CapabilityReference(
                capability_id=published_method.capability_id,
                version=published_method.capability_version,
            ),
            published_method.binding_version,
        )
        if binding.preparation is None:
            raise PermissionError("The published method has no executable inputs.")
        slots = {slot.key for slot in binding.preparation.slots}
        supplied = {*spec.values, *spec.source_slots, *spec.key_slots, *spec.text_slots}
        if spec.case_slot:
            supplied.add(spec.case_slot)
        required = {
            slot.key
            for slot in binding.preparation.slots
            if slot.required and slot.key != "work_id"
        }
        if supplied - slots or required - supplied:
            raise ValueError(
                "Map the published method's required inputs and use only its declared slots."
            )
        self._authorize_sources(p, spec)
        return _CaseMethod(
            published_method,
            frame.command.instruction,
            frame.draft.outcome.description if frame.draft else frame.command.outcome,
        )

    @staticmethod
    def _preset_selection(command: PreparationCommand) -> bool:
        return command.selection is not None and command.selection.capability_id.startswith(
            STAFF_PRESET_PREFIX
        )

    def preset_recipe(
        self, p: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationRecipe | None:
        if not self._preset_selection(command):
            return None
        if (
            self.presets is None
            or command.context.kind != "ask"
            or not command.command_id.startswith(_WORK_PREFIX)
            or (current and self._issuing.get() != command)
        ):
            raise PermissionError("Built-in Work starts from a confirmed scheduled case.")
        self.authoring.operator(p, "use")
        case_id = command.command_id.rsplit(":", 1)[0]
        with self._db(p) as conn:
            row = conn.execute(
                "SELECT c.state::text,s.specification::text,s.method::text,s.paused "
                "FROM tool_execution.staff_cases c "
                "JOIN tool_execution.staff_case_subscriptions s "
                "USING (tenant_id,principal_id,subscription_id) "
                "WHERE c.tenant_id=%s AND c.principal_id=%s AND c.case_id=%s",
                (*self._owner(p), case_id),
            ).fetchone()
        if row is None:
            raise PermissionError("The confirmed case is unavailable.")
        case = StaffCase.model_validate_json(row[0])
        spec = StaffCaseSubscription.model_validate_json(row[1])
        pin = CapabilityBindingRef.model_validate_json(row[2])
        if (
            pin != command.selection
            or pin != self.presets.pin(spec.authoring_id)
            or (current and (row[3] or self.host.clock.now() >= spec.ends_at))
            or (case.pending != command and (current or command.command_id not in case.work_ids))
        ):
            raise PermissionError("Work must match the case's confirmed workflow and reservation.")
        # The scheduler verifies the approved plan before reserving its command.
        # Work admission separately compares the rebuilt exact recipe and grounded scope.
        return self.presets.recipe(p, command)

    def preset_authority(
        self, p: PrincipalContext, command: PreparationCommand, allowed: PreparationAuthority
    ) -> PreparationAuthority:
        if not self._preset_selection(command):
            return allowed
        self.authoring.operator(p, "use")
        tools = {tool.tool for tool in self.authoring._tools(p)}
        return replace(
            allowed,
            tools=tuple(tool for tool in allowed.tools if tool in tools),
            resource_ids=allowed.resource_ids & self.authoring.policy.resource_ids,
            deadline=min(allowed.deadline, self.authoring.policy.expires_at),
        )

    def _authorize_sources(self, p: PrincipalContext, spec: StaffCaseSubscription) -> None:
        if RECORDS_CHECK not in self.authoring.policy.tools:
            raise PermissionError("The reviewed installation does not admit the records checker.")
        scopes = {
            s.source.resource_id for rule in (spec.opening, spec.settlement) for s in rule.sources
        }
        for rule in (spec.opening, spec.settlement):
            self.host.dispatcher.reauthorize(
                p,
                ToolInvocation(
                    tool=RECORDS_CHECK,
                    command_id="staff-case-source-check",
                    arguments_json=rule.model_dump_json(),
                ),
                resource_ids=self.authoring.policy.resource_ids,
            )
        if not scopes <= self.authoring.policy.resource_ids:
            raise PermissionError("The source check exceeds the employee's current records grant.")

    def preview(self, p: PrincipalContext, spec: StaffCaseSubscription) -> CapabilityBindingRef:
        if self.host.saved_reads_only:
            raise PermissionError("This installation permits saved reads only.")
        self.authoring.operator(p, "author")
        now = self.host.clock.now()
        if not now < spec.ends_at <= self.authoring.policy.expires_at:
            raise ValueError("Choose a future end within the reviewed policy.")
        frame = self._binding(p, spec)
        reviewed_sources = {}
        for rule in (spec.opening, spec.settlement):
            for selector in rule.sources:
                if not self.host.artifacts.is_current(p, selector.source):
                    raise ValueError(
                        "A reviewed source revision changed. Review the current original."
                    )
                reviewed_sources[selector.source] = self._accepted(p, selector.source)
            evaluate_records(self.host.artifacts, p, rule)
        if spec.collections_cutoff is not None:
            approved_collections_cutoff(
                self.host.artifacts,
                p,
                tuple(reviewed_sources.values()),
                spec.collections_cutoff,
                now,
            )
        return frame.method

    def _lock_reviewed_installation(
        self,
        conn: Connection[Any],
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        method: CapabilityBindingRef,
    ) -> None:
        identity = hashlib.sha256(
            canonical_json(
                [
                    self._owner(p),
                    spec.authoring_id,
                    method.model_dump(mode="json"),
                ]
            ).encode()
        ).hexdigest()
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("staff-reviewed-installation:" + identity,),
        )

    def _matching_installations(
        self,
        conn: Connection[Any],
        p: PrincipalContext,
        spec: StaffCaseSubscription,
        method: CapabilityBindingRef,
    ) -> list[tuple[str, bool]]:
        return conn.execute(
            "SELECT subscription_id,paused FROM tool_execution.staff_case_subscriptions "
            "WHERE tenant_id=%s AND principal_id=%s AND specification=%s AND method=%s",
            (
                *self._owner(p),
                Jsonb(spec.model_dump(mode="json")),
                Jsonb(method.model_dump(mode="json")),
            ),
        ).fetchall()

    def require_unique_resume(
        self,
        conn: Connection[Any],
        p: PrincipalContext,
        sid: str,
        spec: StaffCaseSubscription,
        method: CapabilityBindingRef,
    ) -> None:
        from fyralis.app.staff_case_monitor import MonitorConflict

        self._lock_reviewed_installation(conn, p, spec, method)
        if any(
            other != sid and not hard_pause and not admissions_paused(conn, self._owner(p), other)
            for other, hard_pause in self._matching_installations(conn, p, spec, method)
        ):
            raise MonitorConflict(
                "An identical workflow is already active. Use its existing monitor."
            )

    def activate_review(
        self,
        p: PrincipalContext,
        command_id: str,
        spec: StaffCaseSubscription,
        *,
        expected_method: CapabilityBindingRef | None,
        subscription_id: str | None = None,
        check_review: Callable[[], None] = lambda: None,
    ) -> tuple[str, CapabilityBindingRef]:
        """Resolve an exact reviewed installation across channel request identities.

        Administrative subscribe keeps its explicit per-command semantics. Channel
        activation serializes the same owner and pinned method, then compares the
        full plan; different reviewed terms remain independent installations.
        """
        method = self.preview(p, spec)
        if method != expected_method:
            raise PermissionError("The confirmed method differs from the preview.")
        with self._db(p) as conn:
            self._lock_reviewed_installation(conn, p, spec, method)
            check_review()
            # A historical acknowledgement and an already persisted alias must
            # always return their original identity, including a paused one.
            selected = subscription_id
            if (
                selected is None
                and conn.execute(
                    "SELECT 1 FROM tool_execution.staff_case_subscriptions WHERE tenant_id=%s "
                    "AND principal_id=%s AND subscription_id=%s",
                    (*self._owner(p), command_id),
                ).fetchone()
            ):
                selected = command_id
            if selected is not None:
                saved, pin, _ = self._subscription(conn, p, selected)
                if saved != spec or pin != method:
                    raise ValueError("The activation receipt identifies different reviewed terms.")
                self._binding(p, saved, pin)
                check_review()
                return selected, pin
            candidates = self._matching_installations(conn, p, spec, method)
            if candidates:
                selected, _ = min(
                    candidates,
                    key=lambda row: (
                        row[1] or admissions_paused(conn, self._owner(p), row[0]),
                        row[0],
                    ),
                )
                self._binding(p, spec, method)
                check_review()
                return selected, method
            pinned = self.subscribe(
                p, command_id, spec, expected_method=method, before_commit=check_review
            )
            return command_id, pinned

    def subscribe(
        self,
        p: PrincipalContext,
        command_id: str,
        spec: StaffCaseSubscription,
        *,
        expected_method: CapabilityBindingRef | None = None,
        before_commit: Callable[[], None] = lambda: None,
    ) -> CapabilityBindingRef:
        if not 1 <= len(command_id) <= 200:
            raise ValueError("The subscription needs a bounded command ID.")
        self.authoring.operator(p, "author")
        with self._db(p) as conn:
            exists = conn.execute(
                "SELECT 1 FROM tool_execution.staff_case_subscriptions WHERE tenant_id=%s "
                "AND principal_id=%s AND subscription_id=%s",
                (*self._owner(p), command_id),
            ).fetchone()
            if exists:
                saved, method, _ = self._subscription(conn, p, command_id)
                if saved != spec or (expected_method is not None and expected_method != method):
                    raise ValueError(
                        "The subscription command already names different reviewed terms."
                    )
                self._binding(p, spec, method)
                return method
        method = self.preview(p, spec)
        if expected_method is not None and expected_method != method:
            raise PermissionError("The confirmed method differs from the preview.")
        with self._db(p) as conn:
            key = (*self._owner(p), command_id)
            before_commit()
            conn.execute(
                """INSERT INTO tool_execution.staff_case_subscriptions
                    (tenant_id,principal_id,subscription_id,specification,method,ends_at)
                    VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (
                    *key,
                    Jsonb(spec.model_dump(mode="json")),
                    Jsonb(method.model_dump(mode="json")),
                    spec.ends_at,
                ),
            )
            saved, pinned, _ = self._subscription(conn, p, command_id)
            if saved != spec or pinned != method:
                raise ValueError("The subscription command already names different reviewed terms.")
        return method

    def _subscription(
        self, conn: Connection[Any], p: PrincipalContext, sid: str, *, lock: bool = False
    ) -> tuple[StaffCaseSubscription, CapabilityBindingRef, bool]:
        row = conn.execute(
            "SELECT specification::text,method::text,paused "
            "FROM tool_execution.staff_case_subscriptions "
            "WHERE tenant_id=%s AND principal_id=%s AND subscription_id=%s"
            + (" FOR UPDATE" if lock else ""),
            (*self._owner(p), sid),
        ).fetchone()
        if row is None:
            raise PermissionError("This case subscription is unavailable.")
        return (
            StaffCaseSubscription.model_validate_json(row[0]),
            CapabilityBindingRef.model_validate_json(row[1]),
            row[2],
        )

    def subscriptions(self, p: PrincipalContext) -> tuple[str, ...]:
        self.authoring.operator(p, "use")
        with self._db(p) as conn:
            return tuple(
                row[0]
                for row in conn.execute(
                    "SELECT subscription_id FROM tool_execution.staff_case_subscriptions "
                    "WHERE tenant_id=%s "
                    "AND principal_id=%s ORDER BY subscription_id",
                    self._owner(p),
                )
            )

    def workspace_presets(
        self,
        p: PrincipalContext,
        authoring_id: str | None = None,
    ) -> tuple[tuple[tuple[str, str, datetime, bool], ...], frozenset[str]]:
        """Read and authorize the owner's installed preset index and available setup entries."""
        shared = self.shared_workspace_owner(p)
        try:
            owned, setup = self._workspace_presets_for_owner(p, p, authoring_id)
        except PermissionError:
            if shared is None:
                raise
            owned, setup = (), frozenset()
        if shared is None:
            return owned, setup
        visible, _ = self._workspace_presets_for_owner(p, shared, authoring_id)
        owned_ids = {entry[0] for entry in owned}
        return (*owned, *(entry for entry in visible if entry[0] not in owned_ids)), setup

    def _workspace_presets_for_owner(
        self, p: PrincipalContext, owner: PrincipalContext, authoring_id: str | None
    ) -> tuple[tuple[tuple[str, str, datetime, bool], ...], frozenset[str]]:
        shared = p != owner
        if not shared:
            self.authoring.operator(p, "use")
        presets = self.presets
        if presets is None:
            return (), frozenset()
        authorize = (
            None
            if shared
            else (self._current_workspace_authorizer(p) or presets.read_authorizer(p))
        )
        with self._db(owner) as conn:
            matcher = " = %s" if authoring_id else " LIKE %s"
            rows = conn.execute(
                "SELECT s.subscription_id,s.specification::text,s.method::text,s.paused OR "
                "COALESCE((SELECT m.action='pause' "
                "FROM tool_execution.staff_case_monitor_commands m "
                "WHERE (m.tenant_id,m.principal_id,m.subscription_id) = "
                "(s.tenant_id,s.principal_id,s.subscription_id) "
                "ORDER BY m.revision DESC LIMIT 1),false) "
                "FROM tool_execution.staff_case_subscriptions s WHERE s.tenant_id=%s "
                "AND s.principal_id=%s AND s.specification->>'authoring_id'"
                + matcher
                + " ORDER BY s.subscription_id",
                (*self._owner(owner), authoring_id or STAFF_PRESET_PREFIX + "%"),
            ).fetchall()
        visible = []
        for sid, plan, binding, paused in rows:
            spec = StaffCaseSubscription.model_validate_json(plan)
            pin = CapabilityBindingRef.model_validate_json(binding)
            try:
                if pin != presets.pin(spec.authoring_id):
                    continue
                presets.check_plan(spec)
                if authorize is None:
                    self._authorize_shared_workspace(p, spec)
                else:
                    authorize(spec.authoring_id, False)
                    self._authorize_sources(p, spec)
            except (LookupError, PermissionError, ToolRejected):
                continue
            visible.append((sid, spec.authoring_id, spec.ends_at, paused))
        if self.host.saved_reads_only or shared:
            return tuple(visible), frozenset()
        try:
            self.authoring.operator(p, "author")
        except PermissionError:
            return tuple(visible), frozenset()
        readable = self.host.artifact_read_resources(p, "preview")
        setup = set()
        for name, config in presets.configs.items():
            candidate = STAFF_PRESET_PREFIX + name
            if authoring_id is not None and candidate != authoring_id:
                continue
            if not {source.resource_id for source in config.sources.values()} <= readable:
                continue
            try:
                cast(Callable[[str, bool], None], authorize)(candidate, True)
            except PermissionError:
                continue
            setup.add(candidate)
        return tuple(visible), frozenset(setup)

    def _cases(self, conn: Connection[Any], p: PrincipalContext, sid: str) -> tuple[StaffCase, ...]:
        return tuple(
            StaffCase.model_validate_json(row[0])
            for row in conn.execute(
                "SELECT state::text FROM tool_execution.staff_cases "
                "WHERE tenant_id=%s AND principal_id=%s "
                "AND subscription_id=%s ORDER BY case_id",
                (*self._owner(p), sid),
            )
        )

    def cases(self, p: PrincipalContext, subscription_id: str) -> tuple[StaffCase, ...]:
        with self._db(p) as conn:
            spec, pin, _ = self._subscription(conn, p, subscription_id)
            self._binding(p, spec, pin)
            entries = self._cases(conn, p, subscription_id)
        return self._visible_entries(p, spec, entries)

    def _visible_entries(
        self, p: PrincipalContext, spec: StaffCaseSubscription, entries: tuple[StaffCase, ...]
    ) -> tuple[StaffCase, ...]:
        if spec.collections_cutoff is None or not entries:
            return entries
        now = self.host.clock.now()
        try:
            refs = {ref for result in self._results(p, spec, now=now) for ref in result.sources}
        except (PermissionError, ValueError, OSError, LookupError):
            refs = set()
        return tuple(
            case if refs and set(case.sources) == refs else _unverified_case(case, spec, now)
            for case in entries
        )

    def shared_workspace_owner(self, p: PrincipalContext) -> PrincipalContext | None:
        owner = self.host.workflow_workspace_owner
        if (
            owner is not None
            and owner != p
            and owner.tenant_id == p.tenant_id
            and str(p.principal_id) in self.host.workflow_workspace_readers
            and str(p.principal_id) in self.host.workflow_evidence_readers
        ):
            return owner
        return None

    def _authorize_shared_workspace(self, p: PrincipalContext, spec: StaffCaseSubscription) -> None:
        resources = {
            source.source.resource_id
            for rule in (spec.opening, spec.settlement)
            for source in rule.sources
        }
        if not resources or not resources <= self.host.artifact_read_resources(p, "preview"):
            raise PermissionError("Workflow reading requires all reviewed original grants.")

    def workspace_subscription(
        self, p: PrincipalContext, subscription_id: str, *, with_cases: bool = False
    ) -> tuple[StaffCaseSubscription, CapabilityBindingRef, bool, tuple[StaffCase, ...]]:
        return self._workspace_subscription(p, subscription_id, with_cases=with_cases)[:4]

    def workspace_read_subscription(
        self, p: PrincipalContext, subscription_id: str, *, with_cases: bool = False
    ) -> tuple[StaffCaseSubscription, CapabilityBindingRef, bool, tuple[StaffCase, ...], bool]:
        return self._workspace_subscription(p, subscription_id, with_cases=with_cases, shared=True)

    def _workspace_subscription(
        self, p: PrincipalContext, subscription_id: str, *, with_cases: bool, shared: bool = False
    ) -> tuple[StaffCaseSubscription, CapabilityBindingRef, bool, tuple[StaffCase, ...], bool]:
        if not 1 <= len(subscription_id) <= 200:
            raise ValueError("Select a bounded subscription ID.")
        owner = p
        try:
            with self._db(p) as conn:
                spec, pin, paused = self._subscription(conn, p, subscription_id)
        except PermissionError:
            shared_owner = self.shared_workspace_owner(p) if shared else None
            if shared_owner is None:
                raise
            owner = shared_owner
            with self._db(owner) as conn:
                spec, pin, paused = self._subscription(conn, owner, subscription_id)
        read_only = owner != p
        # Live binding checks use the pool independently of the subscription read.
        if read_only:
            if self.presets is None or pin != self.presets.pin(spec.authoring_id):
                raise PermissionError("The reviewed workflow is unavailable.")
            self.presets.check_plan(spec)
            self._authorize_shared_workspace(p, spec)
        else:
            self._workspace_binding(
                p,
                spec,
                pin,
                require_sales_report=spec.collections_promises is None,
            )
        entries: tuple[StaffCase, ...] = ()
        if with_cases:
            with self._db(owner) as conn:
                entries = self._cases(conn, owner, subscription_id)
            if read_only:
                entries = tuple(
                    StaffCase(
                        case_id=case.case_id,
                        key=case.key,
                        status=case.status,
                        opening=case.opening,
                        settlement=case.settlement,
                        sources=case.sources,
                        measurements=case.measurements,
                    )
                    for case in entries
                )
        return spec, pin, paused, entries, read_only

    def _save(self, conn: Connection[Any], p: PrincipalContext, sid: str, case: StaffCase) -> None:
        # Revalidate the full wire contract before persistence.
        payload = StaffCase.model_validate_json(case.model_dump_json()).model_dump(mode="json")
        conn.execute(
            """INSERT INTO tool_execution.staff_cases
                (tenant_id,principal_id,subscription_id,case_id,state)
               VALUES (%s,%s,%s,%s,%s) ON CONFLICT (tenant_id,principal_id,subscription_id,case_id)
               DO UPDATE SET state=EXCLUDED.state""",
            (*self._owner(p), sid, case.case_id, Jsonb(payload)),
        )

    def _accepted(self, p: PrincipalContext, head: ArtifactRef) -> ArtifactRef:
        return accepted_staff_case_source(self.host, p, head)

    def _results(
        self, p: PrincipalContext, spec: StaffCaseSubscription, *, now: datetime | None = None
    ) -> tuple[RecordResult, RecordResult]:
        heads = {}
        results = []
        for rule in (spec.opening, spec.settlement):
            if spec.authoring_id == STAFF_PRESET_PREFIX + "daily":
                rule = require_daily_opening(rule)
            selectors = []
            for selector in rule.sources:
                ref = selector.source
                key = ref.resource_id, ref.artifact_id
                if key not in heads:
                    head = self.host.artifacts.head(p, *key)
                    if head is None:
                        raise PermissionError("A subscribed original is no longer available.")
                    heads[key] = self._accepted(p, head)
                selectors.append(selector.model_copy(update={"source": heads[key]}))
            result = self._compare_records(p, rule.model_copy(update={"sources": tuple(selectors)}))
            results.append(result)
        if spec.collections_cutoff is not None:
            approved_collections_cutoff(
                self.host.artifacts,
                p,
                tuple(heads.values()),
                spec.collections_cutoff,
                self.host.clock.now() if now is None else now,
            )
        if any(not self.host.artifacts.is_current(p, head) for head in heads.values()):
            raise ValueError("A source changed during the comparison. Read it again.")
        return results[0], results[1]

    @staticmethod
    def _status(
        opening: RecordRow | None, settlement: RecordRow | None, *, tracked: bool
    ) -> CaseStatus:
        if settlement and settlement.status == "met":
            return "verified"
        # The opening threshold starts a case. A partial movement cannot retire it.
        if (
            settlement
            and settlement.status == "unmet"
            and opening
            and opening.status != "unknown"
            and (tracked or opening.status == "met")
        ):
            return "open"
        return "unknown"

    def _current_collection_inquiry(
        self,
        p: PrincipalContext,
        case: StaffCase,
        spec: StaffCaseSubscription,
        results: tuple[RecordResult, RecordResult],
        now: datetime,
    ) -> bool:
        if case.collection_promise is None or case.progress is None:
            return False
        promise = case.collection_promise
        if not self.host.artifacts.is_current(p, promise.source):
            return False
        opened, settled = (
            next((row for row in result.rows if row.key == case.key), None) for result in results
        )
        cutoff = latest_collections_cutoff(now, cast(time, spec.collections_cutoff))
        return (
            self._status(opened, settled, tracked=True) == "open"
            and case.progress.observed(
                spec.progress_source, settled, results[1].sources, cutoff
            ).status
            == "missed"
        )

    def _command(
        self,
        spec: StaffCaseSubscription,
        frame: _CaseMethod,
        case: StaffCase,
        results: tuple[RecordResult, RecordResult],
        work_id: str,
    ) -> PreparationCommand:
        values = dict(spec.values)
        values.update({name: case.key[index] for name, index in spec.key_slots.items()})
        if spec.case_slot:
            values[spec.case_slot] = case.case_id
        fields: dict[str, str | None] = {f"key_{i}": value for i, value in enumerate(case.key)}
        fields["value"] = next(row.value for row in results[1].rows if row.key == case.key)
        values.update(
            {slot: template.format_map(fields) for slot, template in spec.text_slots.items()}
        )
        if spec.collections_cutoff is not None and case.collection_promise is not None:
            promise = case.collection_promise
            due = promise.due_at.astimezone(KATHMANDU).strftime("%A, %d %B %Y")
            values["question0"] = (
                f"For {case.key[0]}, invoice {case.key[1]}, the Sales report recorded a "
                f"promise of NPR {Decimal(promise.amount):,f} for {due}. "
                "Finance's current cutoff still shows the promise was not fully covered. "
                "What changed, and when does the customer expect to pay the remainder?"
            )
        for name, slot in spec.source_slots.items():
            result = results[0 if slot.check == "opening" else 1]
            ref = result.sources[slot.index]
            values[name] = (
                ref.model_dump_json()
                if slot.field == "reference_json"
                else getattr(ref, slot.field)
            )
        return PreparationCommand(
            command_id=work_id,
            selection=frame.method,
            values=values,
            context=AskPreparationContext(question_run_id=work_id),
            instruction=frame.instruction,
            outcome=frame.outcome,
        )

    def _retire(self, p: PrincipalContext, work: WorkFrame, reason: str) -> None:
        if work.status not in _ACTIVE_WORK:
            return
        # A concurrent Work advancement is retried by its next native worker turn.
        with suppress(WorkConflict):
            self.host.work.control_response(
                p,
                work.request.command_id,
                command_id=f"{work.request.command_id}:retire:{reason}",
                expected_version=work.version,
                kind="cancel",
                message="Source settlement or the reviewed follow-up retired this assignment.",
            )

    def _settle_collection_inquiry(
        self, p: PrincipalContext, case: StaffCase, now: datetime
    ) -> str | None:
        from fyralis.app.staff_question_work import SEND

        work_id = cast(str, case.collection_inquiry_work_id)
        work = self.host.work.read_saved(p, work_id)
        for question in self._questions(p, case):
            if not question.closed:
                cast("StaffQuestions", self.host.staff_questions).close_settled(
                    p, question.question_id, case.case_id, now
                )
        self._retire(p, work, "settled")
        if not any(invocation.tool == SEND for invocation in work.invocations):
            # A scheduler cancellation is durable. It can release this unsent slot on a
            # later correction, even if the worker stopped before saving the case again.
            with suppress(WorkNotFound):
                acknowledgement = self.host.work.store.control_acknowledgement(
                    p, work_id, f"{work_id}:retire:settled"
                )
                if acknowledgement.operation == "cancel":
                    return None
        return work_id

    def _reserve(self, p: PrincipalContext, sid: str) -> tuple[PreparationCommand, ...]:
        prior: StaffCase | None
        now = self.host.clock.now()
        with self._db(p) as conn:
            spec, pin, paused = self._subscription(conn, p, sid, lock=True)
            if paused or now >= spec.ends_at:
                return ()
            frame = self._binding(p, spec, pin)
            saved = {case.key: case for case in self._cases(conn, p, sid)}
            owner = self._owner(p)
            if admissions_paused(conn, owner, sid):
                # An earlier admission may have committed Work before its case acknowledged it.
                return tuple(case.pending for case in saved.values() if case.pending is not None)
            if spec.collections_cutoff is not None:
                committed = []
                for case in saved.values():
                    if case.pending is not None:
                        with suppress(WorkNotFound):
                            self.host.work.read_saved(p, case.pending.command_id)
                            committed.append(case.pending)
                if committed:
                    return tuple(committed)
            try:
                results = self._results(p, spec, now=now)
                measurements: dict[tuple[str, ...], list[StaffCaseMeasurement]] = {}
                if self.presets is not None and spec.authoring_id.startswith(STAFF_PRESET_PREFIX):
                    for label, measure in self.presets.measurements(p, spec, results):
                        for row in measure.rows:
                            measurements.setdefault(row.key, []).append(
                                StaffCaseMeasurement(label=label, row=row, sources=measure.sources)
                            )
            except (PermissionError, ValueError, OSError, LookupError):
                record_monitor_check(conn, owner, sid, now, succeeded=False)
                # Keep the last due and action history, but withdraw evidence-derived claims.
                for prior in saved.values():
                    unknown = _unverified_case(prior, spec, now)
                    if unknown != prior:
                        self._save(conn, p, sid, unknown)
                return ()
            record_monitor_check(conn, owner, sid, now, succeeded=True)
            opening, settlement = ({row.key: row for row in result.rows} for result in results)
            sources = tuple(dict.fromkeys(ref for result in results for ref in result.sources))
            cutoff = (
                latest_collections_cutoff(now, spec.collections_cutoff)
                if spec.collections_cutoff is not None
                else None
            )
            issued = sum(
                len(case.work_ids) + int(case.pending is not None) for case in saved.values()
            )
            pending = []
            for key in sorted(saved.keys() | opening.keys()):
                prior = saved.get(key)
                new_case = prior is None
                opened, settled = opening.get(key), settlement.get(key)
                status = self._status(opened, settled, tracked=prior is not None)
                if prior is None:
                    if status != "open" or len(saved) >= spec.max_cases:
                        continue
                    business_id = hashlib.sha256(
                        canonical_json([*self._owner(p), sid, key]).encode()
                    ).hexdigest()[:40]
                    prior = StaffCase(
                        case_id=_WORK_PREFIX + business_id,
                        key=key,
                        status="open",
                        needs_run=cutoff is None,
                    )
                    saved[key] = prior
                observations = _observations(
                    prior, spec.progress_source, settled, results[1].sources, cutoff or now
                )
                commitments = observations["commitments"]
                due = prior.due_at
                due_terms = [term for term in commitments if term.due_at == due]
                if (
                    status == "open"
                    and due_terms
                    and all(term.status == "kept" for term in due_terms)
                ):
                    next_regular = (
                        cast(datetime, due) + timedelta(seconds=spec.follow_up_seconds)
                        if spec.follow_up_seconds
                        else None
                    )
                    due = _next_follow_up(commitments, cast(datetime, due), next_regular)
                    if due and due >= spec.ends_at:
                        due = None
                needs = prior.needs_run or (prior.status == "verified" and status != "verified")
                candidate = prior.pending
                inquiry = prior.collection_inquiry_work_id
                if cutoff is not None:
                    progress = observations["progress"]
                    needs = bool(
                        prior.collection_promise
                        and prior.collection_inquiry_work_id is None
                        and progress
                        and progress.status == "missed"
                        and progress.due_at <= cutoff
                        and self.host.artifacts.is_current(p, prior.collection_promise.source)
                    )
                    if not needs or (candidate is not None and prior.sources != sources):
                        candidate = None
                    if inquiry and (
                        status == "verified" or (progress and progress.status == "kept")
                    ):
                        inquiry = self._settle_collection_inquiry(p, prior, now)
                if status != "open":
                    if status == "verified":
                        due, needs = None, False
                        if cutoff is None and prior.work_ids and prior.status != "verified":
                            with suppress(PermissionError, LookupError, WorkConflict):
                                self._retire(
                                    p, self.host.work.read(p, prior.work_ids[-1]), "settled"
                                )
                    elif candidate is not None:
                        needs = True
                    # A reserved command whose effects have not yet run can be suppressed.
                    candidate = None
                elif (
                    candidate is None
                    and issued < spec.max_runs
                    and (needs or (cutoff is None and due and due <= now))
                ):
                    ready = not prior.work_ids or needs
                    if not ready:
                        work = self.host.work.read(p, prior.work_ids[-1])
                        if (
                            work.status == "waiting"
                            and work.wait
                            and work.wait.reason == "external_event"
                        ):
                            self._retire(p, work, "due")
                            work = self.host.work.read(p, prior.work_ids[-1])
                            ready = work.status == "cancelled"
                        else:
                            ready = work.status == "completed"
                    if ready:
                        work_id = f"{prior.case_id}:{len(prior.work_ids) + 1}"
                        candidate = self._command(spec, frame, prior, results, work_id)
                        issued += 1
                        next_regular = (
                            now + timedelta(seconds=spec.follow_up_seconds)
                            if spec.follow_up_seconds
                            else None
                        )
                        due = _next_follow_up(commitments, now, next_regular)
                        if due and due >= spec.ends_at:
                            due = None
                        needs = False
                if candidate is not None:
                    pending.append(candidate)
                updated = prior.model_copy(
                    update=dict(
                        status=status,
                        due_at=due,
                        opening=opened,
                        settlement=settled,
                        sources=sources,
                        measurements=tuple(measurements.get(key, ())),
                        value=settled.value if settled else None,
                        pending=candidate,
                        needs_run=needs,
                        collection_inquiry_work_id=inquiry,
                        **observations,
                    )
                )
                if new_case or updated != prior:
                    self._save(conn, p, sid, updated)
            return tuple(pending)

    def _issue(self, p: PrincipalContext, sid: str, command: PreparationCommand) -> None:
        with self._db(p) as conn:
            spec, pin, paused = self._subscription(conn, p, sid, lock=True)
            if paused or self.host.clock.now() >= spec.ends_at:
                return
            self._binding(p, spec, pin)
            case_id = command.command_id.rsplit(":", 1)[0]
            row = conn.execute(
                "SELECT state::text FROM tool_execution.staff_cases "
                "WHERE tenant_id=%s AND principal_id=%s "
                "AND subscription_id=%s AND case_id=%s",
                (*self._owner(p), sid, case_id),
            ).fetchone()
            if not row:
                return
            case = StaffCase.model_validate_json(row[0])
            if case.pending != command or case.status != "open":
                return
            paused_admission = admissions_paused(conn, self._owner(p), sid)
            result: WorkFrame | PreparationFeedback | None = None
            if spec.collections_cutoff is not None or paused_admission:
                with suppress(WorkNotFound):
                    result = self.host.work.read_saved(p, command.command_id)
            if result is None and paused_admission:
                return
            if result is None and spec.collections_cutoff is not None:
                now = self.host.clock.now()
                results = self._results(p, spec, now=now)
                refs = tuple(dict.fromkeys(ref for result in results for ref in result.sources))
                if not self._current_collection_inquiry(p, case, spec, results, now):
                    return
                if (
                    tuple(
                        ArtifactRef.model_validate_json(cast(str, command.values[f"source{i}"]))
                        for i in range(len(refs))
                    )
                    != refs
                ):
                    return
            if result is None:
                token = self._issuing.set(command) if self._preset_selection(command) else None
                try:
                    result = self.host.work.prepare_command(p, command)
                finally:
                    if token is not None:
                        self._issuing.reset(token)
            if isinstance(result, PreparationFeedback):
                raise ValueError(result.message)
            request = result.request
            if (
                request.command_id,
                request.capability_id,
                request.capability_version,
                request.execution_binding_version,
            ) != (
                command.command_id,
                pin.capability_id,
                pin.capability_version,
                pin.binding_version,
            ):
                raise PermissionError("Work did not issue the exact reviewed binding.")
            self._save(
                conn,
                p,
                sid,
                case.model_copy(
                    update={
                        "pending": None,
                        "work_ids": (*case.work_ids, command.command_id),
                        "collection_inquiry_work_id": (
                            command.command_id if spec.collections_cutoff is not None else None
                        ),
                    }
                ),
            )

    def poll(self, p: PrincipalContext) -> None:
        if self.host.saved_reads_only:
            return
        for sid in self.subscriptions(p):
            try:
                for command in self._reserve(p, sid):
                    self._issue(p, sid, command)
                if self.collection_evidence is not None:
                    self.collection_evidence.publish_subscription(p, sid)
                if self.workflow_evidence is not None:
                    self.workflow_evidence.publish_subscription(p, sid)
            except (PermissionError, ValueError, LookupError, WorkConflict):
                # One missing grant, retired method or incomplete source cannot block other methods.
                logging.getLogger(__name__).info(
                    "Staff case subscription unavailable: %s", sid, exc_info=True
                )

    def poll_operators(
        self, principal: Callable[[TenantId, PrincipalId], PrincipalContext | None], *, limit: int
    ) -> None:
        operators = [op for op in self.authoring.policy.operators if "use" in op.rights]
        if not operators:
            return
        for _ in range(min(len(operators), limit)):
            index = self._next_operator % len(operators)
            self._next_operator = index + 1
            actor = operators[index].principal_id
            try:
                p = principal(self.host.tenant_id, PrincipalId(actor))
                if p is not None and str(p.principal_id) == actor:
                    self.poll(p)
            except (PermissionError, ValueError, LookupError):
                logging.getLogger(__name__).info(
                    "Staff case poll unavailable for %s", actor, exc_info=True
                )

    def validate_write(
        self, p: PrincipalContext, work: WorkFrame, invocation: ToolInvocation
    ) -> None:
        work_id = work.request.command_id
        if not work_id.startswith(_WORK_PREFIX):
            return
        case_id = work_id.rsplit(":", 1)[0]
        from fyralis.app.staff_question_work import SEND, SendQuestion

        if (
            invocation.tool == SEND
            and SendQuestion.model_validate_json(invocation.arguments_json).case_id != case_id
        ):
            raise ToolRejected("wrong_case", "Use the exact business case for this question.")
        with self._db(p) as conn:
            row = conn.execute(
                "SELECT subscription_id,state::text FROM tool_execution.staff_cases "
                "WHERE tenant_id=%s "
                "AND principal_id=%s AND case_id=%s",
                (*self._owner(p), case_id),
            ).fetchone()
            if row:
                sid, state = row
                case = StaffCase.model_validate_json(state)
                spec, _, paused = self._subscription(conn, p, sid)
                if (
                    not paused
                    and self.host.clock.now() < spec.ends_at
                    and case.work_ids[-1:] == (work_id,)
                ):
                    self._authorize_sources(p, spec)
                    now = self.host.clock.now()
                    try:
                        results = self._results(p, spec, now=now)
                    except (ValueError, OSError, LookupError) as exc:
                        raise ToolRejected(
                            "case_changed", "Reconcile the current source before writing."
                        ) from exc
                    opened, settled = (
                        next((r for r in result.rows if r.key == case.key), None)
                        for result in results
                    )
                    if (
                        self._status(opened, settled, tracked=True) == "open"
                        and case.status == "open"
                        and (
                            spec.collections_cutoff is None
                            or invocation.tool != SEND
                            or (
                                case.collection_inquiry_work_id == work_id
                                and self._current_collection_inquiry(p, case, spec, results, now)
                            )
                        )
                    ):
                        return
        raise ToolRejected(
            "case_changed", "The source or subscription no longer authorizes this case action."
        )

    def _question_deliveries(
        self, p: PrincipalContext, case: StaffCase
    ) -> tuple[tuple[str, StaffQuestionView], ...]:
        from fyralis.app.staff_question_work import SEND, SentQuestion

        mailbox = self.host.staff_questions
        if mailbox is None:
            return ()
        questions = {}
        for work_id in case.work_ids:
            for result in self.host.work.read(p, work_id).results:
                if result.tool != SEND or result.status != "completed":
                    continue
                receipt = SentQuestion.model_validate_json(cast(str, result.data_json))
                if receipt.case_id != case.case_id:
                    continue
                question = mailbox.view(p, receipt.native_id)
                if (question.case_id, question.recipient, question.owner_id) != (
                    case.case_id,
                    receipt.recipient,
                    str(p.principal_id),
                ):
                    raise PermissionError(
                        "The delivered question no longer matches this Work case."
                    )
                questions[question.question_id] = (work_id, question)
        return tuple(questions.values())

    def _questions(self, p: PrincipalContext, case: StaffCase) -> tuple[StaffQuestionView, ...]:
        return tuple(question for _, question in self._question_deliveries(p, case))

    def questions(
        self, p: PrincipalContext, subscription_id: str, case_id: str
    ) -> tuple[StaffQuestionView, ...]:
        case = next(
            (case for case in self.cases(p, subscription_id) if case.case_id == case_id), None
        )
        if case is None:
            raise PermissionError("This case is unavailable.")
        return self._questions(p, case)

    def pause(self, p: PrincipalContext, subscription_id: str) -> None:
        if self.host.saved_reads_only:
            raise PermissionError("This installation permits saved reads only.")
        self.authoring.operator(p, "author")
        with self._db(p) as conn:
            self._subscription(conn, p, subscription_id, lock=True)
            conn.execute(
                "UPDATE tool_execution.staff_case_subscriptions SET paused=true WHERE tenant_id=%s "
                "AND principal_id=%s AND subscription_id=%s",
                (*self._owner(p), subscription_id),
            )

    def review_collection_promise(
        self,
        p: PrincipalContext,
        subscription_id: str,
        case_id: str,
        review: CollectionsPromiseReview,
    ) -> StaffCase:
        if self.host.saved_reads_only:
            raise PermissionError("This installation permits saved reads only.")
        self.authoring.operator(p, "author")
        with self._db(p) as conn:
            spec, pin, paused = self._subscription(conn, p, subscription_id, lock=True)
            self._binding(p, spec, pin)
            case = next(
                (
                    entry
                    for entry in self._cases(conn, p, subscription_id)
                    if entry.case_id == case_id
                ),
                None,
            )
            if case is None or spec.collections_promises is None:
                raise PermissionError("Choose the exact reviewed Collections case.")
            current = case.collection_promise
            if current and (current.source.logical_revision, current.source_row) == (
                review.logical_revision,
                review.row_number,
            ):
                self.host.artifacts.manifest(p, current.source)
                return self._visible_entries(p, spec, (case,))[0]
            now = self.host.clock.now()
            if (
                paused
                or admissions_paused(conn, self._owner(p), subscription_id)
                or case.status != "open"
                or now >= spec.ends_at
                or case.pending is not None
                or case.collection_inquiry_work_id is not None
            ):
                raise ValueError("Review an open Collections promise before its inquiry is issued.")
            store = self.host.artifacts
            head = store.head(p, *spec.collections_promises)
            if head is None or head.logical_revision != review.logical_revision:
                raise ValueError("Open the current accepted Sales report before reviewing it.")
            source = self._accepted(p, head)
            rows = read_table_with_rows(store.read(p, source), source.media_type)
            row = next((row for number, row in rows if number == review.row_number), None)
            if row is None:
                raise ValueError("Choose an actual data row in the accepted Sales report.")
            terms = CollectionsPromiseTerms.model_validate_json(canonical_json(row))
            if (terms.account, terms.bill) != case.key or terms.staff != spec.values["recipient0"]:
                raise ValueError("Choose the Sales report for this exact account and invoice.")
            if not (
                terms.reported_at <= now < terms.due_at < spec.ends_at
                and terms.due_at.astimezone(KATHMANDU).time() == spec.collections_cutoff
            ):
                raise ValueError("Use a reported promise with a future reviewed reporting cutoff.")
            if current and terms.reported_at < current.reported_at:
                raise ValueError("A newer Sales report has already been reviewed for this case.")
            _, result = self._results(p, spec, now=now)
            settled = next((item for item in result.rows if item.key == case.key), None)
            index = cast(int, spec.progress_source)
            if settled is None or settled.status != "unmet" or settled.operands[index] is None:
                raise ValueError("The current Finance originals cannot establish a baseline.")
            promise = ReviewedCollectionsPromise(
                **terms.model_dump(), source=source, source_row=review.row_number
            )
            previous = case.progress
            progress = StaffCaseProgress(
                question_id=None,
                message_id=hashlib.sha256(
                    canonical_json([source.evidence_id, review.row_number]).encode()
                ).hexdigest(),
                promised=promise.amount,
                baseline=previous.baseline if previous else cast(str, settled.operands[index]),
                baseline_sources=previous.baseline_sources if previous else result.sources,
                baseline_rows=previous.baseline_rows if previous else settled.source_rows[index],
                unit=settled.units[index],
                due_at=promise.due_at,
            ).observed(index, settled, result.sources, now)
            if not store.is_current(p, source):
                raise ValueError("The Sales report changed. Open its current revision.")
            updated = case.model_copy(
                update={
                    "collection_promise": promise,
                    "progress": progress,
                    "due_at": promise.due_at,
                }
            )
            self._save(conn, p, subscription_id, updated)
            return updated

    def review_reply(
        self, p: PrincipalContext, subscription_id: str, case_id: str, review: StaffCaseReplyReview
    ) -> StaffCase:
        if self.host.saved_reads_only:
            raise PermissionError("This installation permits saved reads only.")
        self.authoring.operator(p, "author")
        with self._db(p) as conn:
            spec, pin, paused = self._subscription(conn, p, subscription_id, lock=True)
            self._binding(p, spec, pin)
            cases = self._cases(conn, p, subscription_id)
            case = next((c for c in cases if c.case_id == case_id), None)
            if case is None or self.host.staff_questions is None:
                raise PermissionError("This case or staff inbox is unavailable.")
            question = self.host.staff_questions.read(p, review.question_id)
            if question.owner_id != str(p.principal_id) or question.case_id != case.case_id:
                raise PermissionError("Review the exact question issued for this case.")
            prior = next(
                (
                    r
                    for r in case.reports
                    if r.question_id == review.question_id and r.message_id == review.message_id
                ),
                None,
            )
            if prior:
                if (
                    prior.model_dump(include=set(StaffCaseReplyReview.model_fields))
                    != review.model_dump()
                ):
                    raise ValueError("The same reply was already reviewed with different terms.")
                return self._visible_entries(p, spec, (case,))[0]
            now = self.host.clock.now()
            dates = [term.due_at for term in review.installments]
            if review.due_at is not None:
                dates.append(review.due_at)
            if (
                paused
                or case.status != "open"
                or any(not now < due < spec.ends_at for due in dates)
            ):
                raise ValueError(
                    "Only an active case can schedule a future follow-up in the reviewed window."
                )
            if not question.replies or question.replies[-1].message_id != review.message_id:
                raise ValueError("Review the latest signed reply to this exact question.")
            reply = question.replies[-1]
            if not review.installments and any(
                report.received_at > reply.received_at for report in case.reports
            ):
                raise ValueError("A newer case reply has already been reviewed.")
            if question.question_id not in {item.question_id for item in self._questions(p, case)}:
                raise ValueError("The question has no matching issued Work delivery receipt.")
            report = StaffCaseReport(
                **review.model_dump(),
                recipient=question.recipient,
                text=reply.text,
                received_at=reply.received_at,
            )
            # This reply describes the next expected action. Keep the exact original
            # Sales promise and its Finance baseline for reconciliation.
            if spec.collections_cutoff is not None:
                if review.installments or (
                    review.amount is not None and parse_record_decimal(review.amount) <= 0
                ):
                    raise ValueError("Review a dated status and a positive amount if reported.")
                measurements = {}
            else:
                measurements = self._review_measurements(p, case, spec, review, now)
            due = review.due_at
            commitments = measurements.get("commitments", case.commitments)
            if commitments:
                due = _next_follow_up(commitments, now, due)
                if (
                    case.due_at
                    and case.due_at <= now
                    and any(
                        term.due_at == case.due_at and term.status != "kept" for term in commitments
                    )
                ):
                    due = case.due_at
            updated = case.model_copy(
                update={
                    "due_at": due,
                    "reports": (*case.reports, report),
                    **measurements,
                }
            )
            self._save(conn, p, subscription_id, updated)
            return self._visible_entries(p, spec, (updated,))[0]

    def _review_measurements(
        self,
        p: PrincipalContext,
        case: StaffCase,
        spec: StaffCaseSubscription,
        review: StaffCaseReplyReview,
        now: datetime,
    ) -> dict[str, Any]:
        index = spec.progress_source
        if review.installments and index is None:
            raise ValueError("This subscription needs a source measure to verify installments.")
        if review.amount is not None and case.commitments:
            raise ValueError("Update the individual installments using their existing references.")
        if index is None or (review.amount is None and not review.installments):
            return {"progress": None}
        amounts = [term.amount for term in review.installments]
        if review.amount is not None:
            amounts.append(review.amount)
        if any(parse_record_decimal(amount) <= 0 for amount in amounts):
            raise ValueError("Review a positive promised quantity in the source's units.")
        _, result = self._results(p, spec)
        row = next((item for item in result.rows if item.key == case.key), None)
        if row is None or row.status != "unmet" or row.operands[index] is None:
            raise ValueError("The current source cannot establish an open commitment baseline.")
        basis: _ProgressBasis = {
            "baseline": cast(str, row.operands[index]),
            "baseline_sources": result.sources,
            "baseline_rows": row.source_rows[index],
            "unit": row.units[index],
        }
        previous = case.progress
        if previous and previous.question_id == review.question_id:
            for key in basis:
                cast(dict[str, Any], basis)[key] = getattr(previous, key)

        if review.installments:
            if previous and previous.question_id != review.question_id:
                raise ValueError("Use the original reviewed question to replace a single promise.")
            commitments = {
                (term.question_id, term.commitment_id): term for term in case.commitments
            }
            unit = row.units[index]
            if (previous and previous.unit != unit) or any(
                term.unit != unit for term in commitments.values()
            ):
                raise ValueError("The current source unit differs from the reviewed installments.")
            # Corrections preserve the original allocation order.
            for term in sorted(
                review.installments, key=lambda item: (item.due_at, item.commitment_id)
            ):
                commitment_key = review.question_id, term.commitment_id
                existing = commitments.get(commitment_key)
                terms: _CommitmentTerms = {
                    "message_id": review.message_id,
                    "promised": term.amount,
                    "due_at": term.due_at,
                }
                commitments[commitment_key] = (
                    existing.model_copy(update=terms)
                    if existing
                    else StaffCaseCommitment(
                        commitment_id=term.commitment_id,
                        question_id=review.question_id,
                        **terms,
                        **basis,
                    )
                )
            return {
                "progress": None,
                "commitments": _observed_commitments(
                    tuple(commitments.values()), index, row, result.sources, now
                ),
            }
        progress = StaffCaseProgress(
            question_id=review.question_id,
            message_id=review.message_id,
            promised=cast(str, review.amount),
            due_at=cast(datetime, review.due_at),
            **basis,
        )
        return {"progress": progress.observed(index, row, result.sources, now)}
