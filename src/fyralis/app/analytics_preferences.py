"""Personal monitoring and in-product follow-ups over authorized analytics findings."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, TypeAdapter

from fyralis.app.collection_promises import (
    KATHMANDU,
    CollectionProgress,
    CollectionPromise,
    CollectionSource,
    PromiseAmount,
    PromiseReading,
    UpdateNote,
    collection_progress,
)
from fyralis.app.jagadamba_analytics import WORKFLOW_ANALYTICS, AnalyticsDomain
from fyralis.execution import (
    ComparisonSource,
    FollowUpCase,
    FollowUpDefinition,
    FollowUpProgress,
    Measurement,
    RuleValidation,
    replay_rule,
    verify_examples,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.tools import ArtifactRef

if TYPE_CHECKING:
    from fyralis.app.receivables_case_evidence import ReceivablesCaseEvidence

AnalyticsPreferenceDomain = AnalyticsDomain
Identifier = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^\S+$")]
Unit = Annotated[str, Field(min_length=1, max_length=16, pattern=r"^[A-Za-z%][A-Za-z0-9/%_-]*$")]
Threshold = Annotated[str, Field(pattern=r"^[0-9]{1,20}(\.[0-9]{1,12})?$")]


class AnalyticsPreferenceConflict(ValueError):
    """A replay changed its payload or a newer preference revision already exists."""


class PreferenceFinding(Contract):
    finding_id: Identifier
    category: Identifier
    amount: Annotated[str, Field(pattern=r"^-?[0-9]{1,24}(\.[0-9]{1,16})?$")] | None = None
    unit: Unit | None = None
    status: Literal["open", "resolved"] = "open"
    description: str = ""
    snapshot_revision: int | None = None
    source: ArtifactRef | None = None
    source_rows: tuple[int, ...] = ()
    comparison_subject: str | None = None
    comparison_period: date | None = None
    checking: bool = False


class _Command(Contract):
    command_id: Identifier
    expected_revision: Annotated[int, Field(ge=0)]


class _Watch(_Command):
    operation: Literal["watch"]
    preset: Identifier
    threshold: Threshold | None = None
    unit: Unit | None = None


class _Unwatch(_Command):
    operation: Literal["unwatch"]
    preset: Identifier


class _Note(_Command):
    operation: Literal["note"]
    finding_id: Identifier
    note: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")] | None


class _Snooze(_Command):
    operation: Literal["snooze"]
    finding_id: Identifier
    until: AwareDatetime | None


class _Reminder(_Command):
    operation: Literal["remind"]
    finding_id: Identifier
    at: AwareDatetime | None


class _Promise(_Command):
    operation: Literal["promise"]
    finding_id: Identifier
    snapshot_revision: Annotated[int, Field(ge=1)]
    note: UpdateNote
    amount: PromiseAmount
    due_date: date


class _CollectionFollowUp(_Command):
    operation: Literal["collection_follow_up"]
    finding_id: Identifier
    note: UpdateNote
    next_follow_up: date | None = None
    receipt_evidence_id: EvidenceId | None = None


class PromisePreview(Contract):
    finding_id: Identifier
    note: UpdateNote


class PublishFollowUp(_Command):
    definition: FollowUpDefinition
    validation: RuleValidation | None = None


class StartTaughtFollowUp(_Command):
    finding_id: Identifier
    snapshot_revision: int
    due_date: date
    note: UpdateNote
    amount: PromiseAmount | None = None


class LogTaughtFollowUp(_Command):
    finding_id: Identifier
    note: UpdateNote
    next_follow_up: date | None = None


AnalyticsPreferenceCommand = Annotated[
    _Watch | _Unwatch | _Note | _Snooze | _Reminder | _Promise | _CollectionFollowUp,
    Field(discriminator="operation"),
]
_COMMAND: TypeAdapter[AnalyticsPreferenceCommand] = TypeAdapter(AnalyticsPreferenceCommand)
_DOMAIN: TypeAdapter[AnalyticsPreferenceDomain] = TypeAdapter(AnalyticsPreferenceDomain)


class MonitoringPreset(Contract):
    preset: str
    label: str
    units: tuple[Unit, ...] = ()


class _WatchSetting(Contract):
    preset: str
    threshold: Threshold | None = None
    unit: Unit | None = None


class AnalyticsWatch(_WatchSetting):
    matching_findings: tuple[str, ...]


class _FindingSetting(Contract):
    finding_id: str
    note: str | None = None
    snoozed_until: AwareDatetime | None = None
    remind_at: AwareDatetime | None = None
    promise: CollectionPromise | None = None
    follow_up_case: FollowUpCase | None = None


class FindingPreference(Contract):
    finding_id: str
    note: str | None
    snoozed_until: AwareDatetime | None
    remind_at: AwareDatetime | None
    due: bool
    collection: CollectionProgress | None = None
    follow_up: FollowUpProgress | None = None


class AnalyticsPreferenceView(Contract):
    domain: AnalyticsPreferenceDomain
    revision: int
    presets: tuple[MonitoringPreset, ...]
    watchlist: tuple[AnalyticsWatch, ...]
    findings: tuple[FindingPreference, ...]
    promise_preview_available: bool = False
    follow_up_methods: tuple[FollowUpDefinition, ...] = ()
    comparison_findings: tuple[PreferenceFinding, ...] = ()


class _PreferenceState(Contract):
    watchlist: dict[str, _WatchSetting] = Field(default_factory=dict)
    findings: dict[str, _FindingSetting] = Field(default_factory=dict)
    follow_up_methods: dict[str, FollowUpDefinition] = Field(default_factory=dict)
    rule_validations: dict[str, RuleValidation] = Field(default_factory=dict)


class _Preset(Contract):
    label: str
    categories: tuple[str, ...]
    units: tuple[Unit, ...] = ()
    comparison: str | None = None


_PRESETS: dict[AnalyticsPreferenceDomain, dict[str, _Preset]] = {
    "procurement": {
        "price_variance": _Preset(
            label="Supplier price variance",
            categories=("price_increase", "price_decrease"),
            units=("%",),
        ),
        "volume_variance": _Preset(
            label="Purchase volume variance",
            categories=("volume_increase", "volume_decrease"),
            units=("%",),
        ),
        "landed_price_variance": _Preset(
            label="Comparable landed purchase prices",
            categories=("landed_price_variance",),
            units=("NPR/t",),
            comparison=(
                "Weighted landed NPR per tonne for the same supplier, plant, material and grade "
                "against the same completed calendar month last year"
            ),
        ),
    },
    "inventory": {
        "overdue_transfer": _Preset(
            label="Overdue transfers",
            categories=("overdue_transfer",),
            units=("t", "ea"),
        ),
        "route_discrepancy": _Preset(
            label="Transfer route discrepancies",
            categories=("route_discrepancy",),
        ),
        "transfer_discrepancy": _Preset(
            label="Transfer quantity discrepancies",
            categories=("transfer_discrepancy",),
            units=("t", "ea"),
        ),
    },
    "receivables": {
        "overdue_receivable": _Preset(
            label="Overdue receivables",
            categories=("overdue_receivable",),
        ),
        "credit_limit_exceeded": _Preset(
            label="Credit limit breaches",
            categories=("credit_limit_exceeded",),
        ),
    },
    "sales": {
        "dealer_sales_decline": _Preset(
            label="Dealer sales declines",
            categories=("dealer_sales_decline",),
            units=("t",),
            comparison="Dealer net posted tonnes against the same complete calendar month last year",
        ),
    },
    **{
        domain: {
            workflow.preset: _Preset(
                label=workflow.label,
                categories=workflow.categories,
                units=(workflow.unit,) if workflow.unit else (),
                comparison=workflow.comparison,
            )
        }
        for domain, workflow in WORKFLOW_ANALYTICS.items()
    },
}


class AnalyticsPreferences:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        access: Callable[
            [PrincipalContext, AnalyticsPreferenceDomain], Iterable[PreferenceFinding]
        ],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        collection_source: Callable[[PrincipalContext], CollectionSource | None] | None = None,
        comparison_source: Callable[
            [PrincipalContext, AnalyticsPreferenceDomain], ComparisonSource | None
        ]
        | None = None,
        interpret_promise: Callable[..., PromiseReading] | None = None,
        case_evidence: ReceivablesCaseEvidence | None = None,
    ) -> None:
        self._connect = connect
        self._access = access
        self._clock = clock
        self._collection_source = collection_source
        self._comparison_source = comparison_source
        self._interpret_promise = interpret_promise
        self._case_evidence = case_evidence

    @staticmethod
    def parse_command(body: bytes | str) -> AnalyticsPreferenceCommand:
        return _COMMAND.validate_json(body)

    def follow_up_context(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
    ) -> tuple[AnalyticsPreferenceView, dict[str, PreferenceFinding]]:
        visible = {finding.finding_id: finding for finding in self._access(principal, domain)}
        scope = (principal.tenant_id, principal.principal_id, domain)
        with self._connect() as connection:
            self._set_scope(connection, scope)
            revision, state = self._head(connection, scope)
        visible.update(
            self._comparison_findings(
                principal,
                state,
                self._comparisons(principal, domain),
            )
        )
        return self._project_collections(principal, domain, revision, state, visible), visible

    def _project_collections(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        revision: int,
        state: _PreferenceState,
        visible: dict[str, PreferenceFinding],
    ) -> AnalyticsPreferenceView:
        ledger = self._ledger(principal, domain, state)
        view = self._project(domain, revision, state, visible, self._clock(), ledger)
        if ledger is not None and self._case_evidence is not None:
            for finding in view.findings:
                if finding.collection is not None:
                    self._case_evidence.publish(principal, finding.collection, ledger, revision)
        return view

    def follow_up_today(self) -> date:
        return self._clock().astimezone(KATHMANDU).date()

    @staticmethod
    def check_follow_up_method(
        domain: AnalyticsPreferenceDomain,
        definition: FollowUpDefinition,
    ) -> None:
        if definition.preset not in _PRESETS[domain]:
            raise ValueError("Choose one of this workspace's installed findings.")
        cash = definition.preset == "overdue_receivable"
        if cash != (definition.evidence == "posted_cash"):
            raise ValueError(
                "Overdue invoices require posted cash. Other findings use verified resolution."
            )
        if bool(_PRESETS[domain][definition.preset].comparison) != (
            definition.comparison_rule is not None
        ):
            raise ValueError(
                "Supply opening and recovery percentages for a comparison preset only."
            )

    @staticmethod
    def follow_up_preset_options(domain: AnalyticsPreferenceDomain) -> dict[str, dict[str, Any]]:
        return {
            key: {
                "label": preset.label,
                "categories": preset.categories,
                "evidence": "posted_cash" if key == "overdue_receivable" else "finding_resolved",
                **({"comparison": preset.comparison} if preset.comparison else {}),
                **(
                    {
                        "case_behavior": (
                            "Each confirmed invoice case records its own promised amount and date. The case "
                            "is due on that date, and after each logged contact uses the taught follow-up interval. "
                            "It closes when Finance has posted at least the promised amount to that exact invoice."
                        )
                    }
                    if key == "overdue_receivable"
                    else {}
                ),
            }
            for key, preset in _PRESETS[domain].items()
        }

    def _comparisons(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
    ) -> ComparisonSource | None:
        if self._comparison_source and any(
            preset.comparison for preset in _PRESETS[domain].values()
        ):
            return self._comparison_source(principal, domain)
        return None

    def rule_source(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        preset: str,
    ) -> ComparisonSource:
        tuple(self._access(principal, domain))
        result = self._comparisons(principal, domain)
        if result is None or result.preset != preset:
            raise ValueError("Import a controlled ERP comparison export before teaching this rule.")
        return result

    @staticmethod
    def _comparison_findings(
        principal: PrincipalContext,
        state: _PreferenceState,
        source: ComparisonSource | None,
    ) -> dict[str, PreferenceFinding]:
        if source is None:
            return {}
        histories: dict[str, list[Measurement]] = defaultdict(list)
        for item in source.measurements:
            histories[item.subject].append(item)
        tracked = {
            (
                item.follow_up_case.definition.preset,
                item.follow_up_case.comparison_subject,
            ): item.follow_up_case
            for item in state.findings.values()
            if item.follow_up_case and item.follow_up_case.definition.comparison_rule
        }
        output = {}
        for method in state.follow_up_methods.values():
            if method.comparison_rule is None or method.preset != source.preset:
                continue
            subjects = set(histories) | {
                subject
                for preset, subject in tracked
                if preset == method.preset and subject is not None
            }
            for subject in sorted(subjects):
                case = tracked.get((method.preset, subject))
                definition = case.definition if case else method
                assert definition.comparison_rule is not None
                history = tuple(sorted(histories.get(subject, ()), key=lambda item: item.period))
                result = replay_rule(
                    definition.comparison_rule,
                    history,
                    source.period,
                    started=case.opened_period if case else None,
                )
                if case is None and result != "open":
                    continue
                current = history[-1] if history and history[-1].period == source.period else None
                identity = hashlib.sha256(
                    json.dumps(
                        [str(principal.tenant_id), method.preset, subject],
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest()
                key = "comparison-" + identity
                label = f"{source.subject_label} {subject}"
                observed, baseline = current.values() if current else ("", "")
                description = (
                    f"{label} measured {observed} {source.unit} against "
                    f"{baseline} {source.unit} in the comparable period"
                    if current
                    else f"{label} has no complete comparison"
                )
                output[key] = PreferenceFinding(
                    finding_id=key,
                    category=method.preset,
                    unit=source.unit,
                    status="resolved" if result == "recovered" else "open",
                    description=description,
                    snapshot_revision=source.snapshot.logical_revision,
                    source=source.original,
                    source_rows=current.source_rows if current else (),
                    comparison_subject=subject,
                    comparison_period=source.period,
                    checking=result == "unknown",
                )
        return output

    def preview_promise(
        self, principal: PrincipalContext, request: PromisePreview
    ) -> PromiseReading:
        visible = {f.finding_id: f for f in self._access(principal, "receivables")}
        self._authorize_collection("receivables", visible.get(request.finding_id))
        source = self._collection_source(principal) if self._collection_source else None
        invoice = source.open_invoice(request.finding_id) if source else None
        if invoice is None:
            raise ValueError("Refresh and choose an invoice from the current overdue balances.")
        if self._interpret_promise is None:
            return PromiseReading(
                amount=None, due_date=None, question="Enter the promised amount and date."
            )
        return self._interpret_promise(
            note=request.note.strip(),
            currency=invoice.currency,
            today=self._clock().astimezone(KATHMANDU).date(),
        )

    def _authorize_collection(
        self,
        domain: AnalyticsPreferenceDomain,
        finding: PreferenceFinding | None,
    ) -> None:
        if (
            domain != "receivables"
            or self._collection_source is None
            or finding is None
            or finding.category != "overdue_receivable"
        ):
            raise PermissionError("This invoice is outside the collections workspace")

    def _ledger(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        state: _PreferenceState,
    ) -> CollectionSource | None:
        if (
            domain == "receivables"
            and self._collection_source is not None
            and any(setting.promise is not None for setting in state.findings.values())
        ):
            return self._collection_source(principal)
        return None

    def read(
        self, principal: PrincipalContext, domain: AnalyticsPreferenceDomain
    ) -> AnalyticsPreferenceView:
        domain = _DOMAIN.validate_python(domain)
        return self.follow_up_context(principal, domain)[0]

    def change(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        command: AnalyticsPreferenceCommand
        | PublishFollowUp
        | StartTaughtFollowUp
        | LogTaughtFollowUp,
    ) -> AnalyticsPreferenceView:
        domain = _DOMAIN.validate_python(domain)
        visible = {finding.finding_id: finding for finding in self._access(principal, domain)}
        if isinstance(command, PublishFollowUp):
            self.check_follow_up_method(domain, command.definition)
        elif isinstance(command, (_Watch, _Unwatch)) and command.preset not in _PRESETS[domain]:
            raise ValueError("Choose an approved monitoring preset for this workspace")
        comparisons = self._comparisons(principal, domain)
        scope = (principal.tenant_id, principal.principal_id, domain)
        excluded = (
            {"receipt_evidence_id"}
            if (isinstance(command, _CollectionFollowUp) and command.receipt_evidence_id is None)
            else None
        )
        fingerprint = hashlib.sha256(command.model_dump_json(exclude=excluded).encode()).hexdigest()
        with self._connect() as connection:
            self._set_scope(connection, scope)
            # Serialize each principal/domain history so competing commands cannot lose updates.
            lock_key = json.dumps(("analytics-preferences", *scope), separators=(",", ":"))
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (lock_key,))
            revision, state = self._head(connection, scope)
            visible.update(self._comparison_findings(principal, state, comparisons))
            if (
                not isinstance(command, (PublishFollowUp, _Watch, _Unwatch))
                and command.finding_id not in visible
            ):
                raise PermissionError("This finding is outside the current analytics grant")
            if isinstance(command, (_Promise, _CollectionFollowUp)):
                self._authorize_collection(domain, visible.get(command.finding_id))
            existing = connection.execute(
                """SELECT intent_digest FROM tool_execution.analytics_preference_events
                    WHERE tenant_id = %s AND principal_id = %s
                    AND domain = %s AND command_id = %s""",
                (*scope, command.command_id),
            ).fetchone()
            if existing is not None:
                if existing[0] != fingerprint:
                    raise AnalyticsPreferenceConflict(
                        "Command ID belongs to a different preference"
                    )
            else:
                if command.expected_revision != revision:
                    raise AnalyticsPreferenceConflict(
                        "Preferences changed. Refresh and apply the correction again."
                    )
                if isinstance(command, PublishFollowUp):
                    validations = dict(state.rule_validations)
                    if command.definition.comparison_rule is not None:
                        validation = command.validation
                        if (
                            validation is None
                            or validation.rule != command.definition.comparison_rule
                            or comparisons is None
                            or comparisons.preset != command.definition.preset
                        ):
                            raise ValueError(
                                "Validate the exact rule against the approved ERP examples before publishing."
                            )
                        verify_examples(validation, comparisons)
                        validations[command.definition.preset] = validation
                    methods = {
                        **state.follow_up_methods,
                        command.definition.preset: command.definition,
                    }
                    state = state.model_copy(
                        update={"follow_up_methods": methods, "rule_validations": validations}
                    )
                    visible.update(self._comparison_findings(principal, state, comparisons))
                elif isinstance(command, (StartTaughtFollowUp, LogTaughtFollowUp)):
                    state = self._apply_taught(
                        principal, domain, state, visible[command.finding_id], command
                    )
                elif isinstance(command, (_Promise, _CollectionFollowUp)):
                    state = self._apply_collection(principal, state, command)
                else:
                    state = self._apply(domain, state, visible, command)
                revision += 1
                connection.execute(
                    """INSERT INTO tool_execution.analytics_preference_events
                       (tenant_id, principal_id, domain, revision, command_id, intent_digest,
                        preference_state, created_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        *scope,
                        revision,
                        command.command_id,
                        fingerprint,
                        Jsonb(state.model_dump(mode="json")),
                        self._clock(),
                    ),
                )
        return self._project_collections(principal, domain, revision, state, visible)

    def _apply_taught(
        self,
        principal: PrincipalContext,
        domain: AnalyticsPreferenceDomain,
        state: _PreferenceState,
        finding: PreferenceFinding,
        command: StartTaughtFollowUp | LogTaughtFollowUp,
    ) -> _PreferenceState:
        today = self._clock().astimezone(KATHMANDU).date()
        current = state.findings.get(
            finding.finding_id, _FindingSetting(finding_id=finding.finding_id)
        )
        captured = current.follow_up_case
        if isinstance(command, StartTaughtFollowUp):
            if command.snapshot_revision != finding.snapshot_revision:
                raise AnalyticsPreferenceConflict(
                    "ERP changed after the preview. Request a fresh update."
                )
            definition = next(
                (
                    method
                    for preset, method in state.follow_up_methods.items()
                    if finding.category in _PRESETS[domain][preset].categories
                ),
                None,
            )
            if definition is None or finding.status != "open":
                raise ValueError(
                    "Choose an open finding covered by a published follow-up workflow."
                )
            if captured is not None and captured.definition.comparison_rule is not None:
                definition = captured.definition
            if command.due_date < today:
                raise ValueError("Choose today or a later follow-up date.")
            captured = FollowUpCase(
                definition=definition,
                initial_note=command.note,
                next_follow_up=command.due_date,
                opened_period=(captured.opened_period if captured else finding.comparison_period),
                comparison_subject=finding.comparison_subject,
            )
            if definition.evidence == "posted_cash":
                if command.amount is None:
                    raise ValueError("Enter the promised amount before starting the follow-up.")
                state = self._apply_collection(
                    principal,
                    state,
                    _Promise(
                        operation="promise",
                        command_id=command.command_id,
                        expected_revision=command.expected_revision,
                        finding_id=finding.finding_id,
                        snapshot_revision=command.snapshot_revision,
                        note=command.note,
                        amount=command.amount,
                        due_date=command.due_date,
                    ),
                )
            elif command.amount is not None:
                raise ValueError("This workflow tracks a date. Leave the payment amount empty.")
        else:
            if captured is None:
                raise ValueError("Start a case before logging a follow-up.")
            next_date = command.next_follow_up or today + timedelta(
                days=captured.definition.follow_up_days
            )
            if next_date <= today:
                raise ValueError("Choose a follow-up date after today.")
            if captured.definition.evidence == "posted_cash":
                state = self._apply_collection(
                    principal,
                    state,
                    _CollectionFollowUp(
                        operation="collection_follow_up",
                        command_id=command.command_id,
                        expected_revision=command.expected_revision,
                        finding_id=finding.finding_id,
                        note=command.note,
                        next_follow_up=next_date,
                    ),
                )
            elif finding.status == "resolved":
                raise ValueError("ERP already resolved this finding.")
            captured = captured.model_copy(
                update={"last_note": command.note, "next_follow_up": next_date}
            )
        current = state.findings.get(finding.finding_id, current)
        setting = current.model_copy(update={"follow_up_case": captured})
        return state.model_copy(
            update={"findings": {**state.findings, finding.finding_id: setting}}
        )

    def _apply_collection(
        self,
        principal: PrincipalContext,
        state: _PreferenceState,
        command: _Promise | _CollectionFollowUp,
    ) -> _PreferenceState:
        assert self._collection_source is not None
        ledger = self._collection_source(principal)
        if ledger is None:
            raise ValueError("Import an accepted Finance export first.")
        now = self._clock()
        today = now.astimezone(KATHMANDU).date()
        current = state.findings.get(
            command.finding_id, _FindingSetting(finding_id=command.finding_id)
        )
        if isinstance(command, _Promise):
            if ledger.snapshot.logical_revision != command.snapshot_revision:
                raise AnalyticsPreferenceConflict(
                    "Finance imported a new export. Refresh the invoice."
                )
            invoice = ledger.open_invoice(command.finding_id)
            if invoice is None:
                raise ValueError("Refresh and choose an invoice from the current overdue balances.")
            assert invoice.invoice_id is not None
            if not Decimal(0) < Decimal(command.amount) <= invoice.amount:
                raise ValueError("Enter a positive promised amount within the invoice balance.")
            if command.due_date < today:
                raise ValueError("Choose today or a later promised date.")
            prior = tuple(
                row.allocation_id
                for row in ledger.account_payment_rows(invoice.dealer_id, invoice.currency)
                if row.invoice_id == invoice.invoice_id and row.allocation_id is not None
            )
            promise = CollectionPromise(
                dealer_id=invoice.dealer_id,
                invoice_id=invoice.invoice_id,
                currency=invoice.currency,
                baseline=ledger.snapshot,
                prior_allocations=prior,
                recorded_at=now,
                amount=command.amount,
                due_date=command.due_date,
                note=command.note.strip(),
                next_follow_up=command.due_date,
                receipt_evidence_id=current.promise.receipt_evidence_id
                if current.promise
                else None,
            )
        else:
            promise = cast(CollectionPromise, current.promise)
            if promise is None or collection_progress(promise, ledger, now).state == "paid":
                raise ValueError("Choose a promise with an open follow-up.")
            if command.receipt_evidence_id is not None:
                if self._case_evidence is None:
                    raise PermissionError("Receipt evidence is unavailable in this workspace.")
                self._case_evidence.receipt(principal, command.receipt_evidence_id)
            next_follow_up = command.next_follow_up or today + timedelta(days=1)
            if next_follow_up <= today:
                raise ValueError("Choose a follow-up date after today.")
            promise = CollectionPromise.model_validate(
                {
                    **promise.model_dump(),
                    "next_follow_up": next_follow_up,
                    "follow_up_note": command.note.strip(),
                    "followed_up_at": now,
                    "receipt_evidence_id": command.receipt_evidence_id
                    or promise.receipt_evidence_id,
                }
            )
        setting = _FindingSetting.model_validate({**current.model_dump(), "promise": promise})
        return state.model_copy(
            update={"findings": {**state.findings, command.finding_id: setting}}
        )

    @staticmethod
    def _set_scope(connection: Connection[Any], scope: tuple[str, str, str]) -> None:
        connection.execute(
            """SELECT set_config('fyralis.tenant_id', %s, true),
                      set_config('fyralis.principal_id', %s, true)""",
            scope[:2],
        )

    @staticmethod
    def _head(
        connection: Connection[Any], scope: tuple[str, str, str]
    ) -> tuple[int, _PreferenceState]:
        row = connection.execute(
            """SELECT revision, preference_state FROM tool_execution.analytics_preference_events
                WHERE tenant_id = %s AND principal_id = %s AND domain = %s
                ORDER BY revision DESC LIMIT 1""",
            scope,
        ).fetchone()
        if row is None:
            return 0, _PreferenceState()
        return row[0], _PreferenceState.model_validate_json(json.dumps(row[1]))

    @staticmethod
    def _apply(
        domain: AnalyticsPreferenceDomain,
        state: _PreferenceState,
        visible: dict[str, PreferenceFinding],
        command: AnalyticsPreferenceCommand,
    ) -> _PreferenceState:
        if isinstance(command, _Unwatch):
            watchlist = {
                preset: item for preset, item in state.watchlist.items() if preset != command.preset
            }
            return state.model_copy(update={"watchlist": watchlist})
        if isinstance(command, _Watch):
            preset = _PRESETS[domain][command.preset]
            observed = AnalyticsPreferences._observed_units(preset, visible.values())
            choices = observed | set(preset.units)
            unit = None
            if command.threshold is not None:
                defaults = observed or choices
                unit = command.unit or (next(iter(defaults)) if len(defaults) == 1 else None)
                if unit is None or unit not in choices:
                    raise ValueError("Choose the threshold unit for this monitoring preset")
            watchlist = dict(state.watchlist)
            watchlist[command.preset] = _WatchSetting(
                preset=command.preset, threshold=command.threshold, unit=unit
            )
            return state.model_copy(update={"watchlist": watchlist})
        findings = dict(state.findings)
        current = findings.get(command.finding_id, _FindingSetting(finding_id=command.finding_id))
        note, snoozed_until, remind_at = current.note, current.snoozed_until, current.remind_at
        if isinstance(command, _Note):
            note = command.note.strip() if command.note else None
        elif isinstance(command, _Snooze):
            snoozed_until = command.until.astimezone(UTC) if command.until else None
        else:
            remind_at = (
                cast(datetime, cast(_Reminder, command).at).astimezone(UTC)
                if cast(_Reminder, command).at
                else None
            )
        if (
            note is None
            and snoozed_until is None
            and remind_at is None
            and current.promise is None
            and current.follow_up_case is None
        ):
            findings.pop(command.finding_id, None)
        else:
            findings[command.finding_id] = _FindingSetting(
                finding_id=command.finding_id,
                note=note,
                snoozed_until=snoozed_until,
                remind_at=remind_at,
                promise=current.promise,
                follow_up_case=current.follow_up_case,
            )
        return state.model_copy(update={"findings": findings})

    @staticmethod
    def _observed_units(preset: _Preset, findings: Iterable[PreferenceFinding]) -> set[Unit]:
        return {
            finding.unit
            for finding in findings
            if finding.category in preset.categories
            and finding.unit is not None
            and finding.amount is not None
        }

    def _project(
        self,
        domain: AnalyticsPreferenceDomain,
        revision: int,
        state: _PreferenceState,
        visible: dict[str, PreferenceFinding],
        now: datetime,
        ledger: CollectionSource | None,
    ) -> AnalyticsPreferenceView:
        preset_catalog = _PRESETS[domain]
        snoozed = {
            key
            for key, item in state.findings.items()
            if item.snoozed_until is not None and item.snoozed_until > now
        }
        watchlist = []
        for preset_key, setting in sorted(state.watchlist.items()):
            preset = preset_catalog[preset_key]
            minimum = Decimal(setting.threshold) if setting.threshold is not None else None
            matches = tuple(
                sorted(
                    finding.finding_id
                    for finding in visible.values()
                    if finding.status == "open"
                    and finding.category in preset.categories
                    and finding.finding_id not in snoozed
                    and (
                        minimum is None
                        or (
                            finding.unit == setting.unit
                            and finding.amount is not None
                            and abs(Decimal(finding.amount)) >= minimum
                        )
                    )
                )
            )
            watchlist.append(AnalyticsWatch(**setting.model_dump(), matching_findings=matches))
        projected = []
        for key, item in sorted(state.findings.items()):
            finding = visible.get(key)
            if finding is None:
                continue
            payment = (
                collection_progress(item.promise, ledger, now)
                if item.promise is not None and ledger is not None
                else None
            )
            follow_up = None
            record = item.follow_up_case
            if record is not None:
                if payment is not None and record.definition.evidence == "posted_cash":
                    follow_up = FollowUpProgress(
                        record=record.model_copy(update={"next_follow_up": payment.next_follow_up}),
                        status=payment.state,
                        due=payment.follow_up_due,
                        source=payment.source if payment.source_rows else None,
                        source_rows=payment.source_rows,
                        verified_amount=payment.verified_amount,
                        currency=payment.promise.currency,
                    )
                elif record.definition.evidence == "finding_resolved":
                    resolved = finding.status == "resolved"
                    follow_up = FollowUpProgress(
                        record=record,
                        status="resolved"
                        if resolved
                        else "checking_erp"
                        if finding.checking
                        else "open",
                        due=not resolved
                        and now.astimezone(KATHMANDU).date() >= record.next_follow_up,
                        source=finding.source if resolved else None,
                        source_rows=finding.source_rows if resolved else (),
                    )
            projected.append(
                FindingPreference(
                    finding_id=item.finding_id,
                    note=item.note,
                    remind_at=item.remind_at,
                    snoozed_until=item.snoozed_until,
                    due=item.remind_at is not None and item.remind_at <= now and key not in snoozed,
                    collection=payment,
                    follow_up=follow_up,
                )
            )
        return AnalyticsPreferenceView(
            domain=domain,
            revision=revision,
            presets=tuple(
                MonitoringPreset(
                    preset=key,
                    label=preset.label,
                    units=tuple(
                        sorted(
                            set(preset.units)
                            | AnalyticsPreferences._observed_units(preset, visible.values())
                        )
                    ),
                )
                for key, preset in preset_catalog.items()
            ),
            watchlist=tuple(watchlist),
            findings=tuple(projected),
            follow_up_methods=tuple(
                state.follow_up_methods[key] for key in sorted(state.follow_up_methods)
            ),
            comparison_findings=tuple(
                item for item in visible.values() if item.comparison_subject is not None
            ),
            promise_preview_available=domain == "receivables"
            and self._interpret_promise is not None,
        )
