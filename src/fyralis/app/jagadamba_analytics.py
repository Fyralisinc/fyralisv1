"""Accepted ERP analytics revisions and findings with original-source custody."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from importlib import import_module
from types import ModuleType
from typing import Annotated, Any, Literal

from pydantic import Field, JsonValue

from fyralis.app.collection_promises import CollectionSource
from fyralis.connectors import (
    CSV,
    read_table_with_rows,
    receivables_control_total,
    receivables_evaluate,
    receivables_normalize,
    receivables_payment_rows,
    receivables_validate_payment_cutoff,
    sales_control_total,
    sales_evaluate,
    sales_last_complete_month,
    sales_measurements,
    sales_normalize,
    sales_validate_cutoff,
)
from fyralis.execution import (
    AnalyticsDomain as AnalyticsDomain,
)
from fyralis.execution import ComparisonSource
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, ToolRejected, canonical_json


@dataclass(frozen=True)
class WorkflowAnalytics:
    preset: str
    label: str
    categories: tuple[str, ...]
    unit: str
    subject: str = ""
    comparison: str | None = None


WORKFLOW_ANALYTICS: dict[AnalyticsDomain, WorkflowAnalytics] = {
    "profitability": WorkflowAnalytics(
        "low_contribution_margin",
        "Low sales contribution",
        ("low_contribution_margin",),
        "NPR/t",
        "Dealer / product / region",
        "Net contribution per tonne after discounts, freight, financing and variable costs "
        "against the approved contribution target for the same dealer, product and region",
    ),
    "cash_forecast": WorkflowAnalytics(
        "cash_reserve_shortfall",
        "Projected cash below reserve",
        ("cash_reserve_shortfall",),
        "account_currency",
        "Cash account",
        "Minimum projected cash during the next 30 covered calendar days against the approved "
        "reserve for the same cash account and currency",
    ),
    "expense_audit": WorkflowAnalytics(
        "expense_exceptions",
        "Expense and payment exceptions",
        (
            "duplicate_invoice",
            "payment_overrun",
            "invoice_approval_variance",
            "unapplied_supplier_credit",
        ),
        "",
    ),
    "working_capital": WorkflowAnalytics(
        "inventory_capital_exposure",
        "Excess capital in stock",
        ("inventory_capital_exposure",),
        "NPR",
        "Plant / SKU",
        "ERP closing stock carrying value against the approved holding ceiling for the same "
        "plant and SKU in the latest completed calendar month",
    ),
    "freight_audit": WorkflowAnalytics(
        "freight_rate_variance",
        "Freight above approved cost",
        ("freight_rate_variance",),
        "currency",
        "Carrier / route",
        "Posted freight billed net of matched credits against approved expected cost for the "
        "same controlled carrier, route, currency and completed month",
    ),
}


ANALYTICS_RESOURCES: dict[AnalyticsDomain, str] = {
    "procurement": "erp-procurement",
    "inventory": "erp-inventory",
    "receivables": "erp-receivables",
    "sales": "erp-sales",
    **{domain: "erp-" + domain.replace("_", "-") for domain in WORKFLOW_ANALYTICS},
}
_JSON = "application/json"
_MAX_ROWS = 5_000
_REFRESH_INTERVAL = timedelta(days=1)

NormalizedRows = list[dict[str, Any]]
ControlTotal = str | Decimal | Mapping[str, str | Decimal] | None


class AnalyticsNotFound(LookupError):
    """The granted domain has no matching accepted revision."""


class AnalyticsImport(Contract):
    domain: AnalyticsDomain
    snapshot: ArtifactRef
    original: ArtifactRef
    sheet: str | None
    source_as_of: datetime
    rows: Annotated[int, Field(ge=1, le=_MAX_ROWS)]


class _Condition(Contract):
    key: Annotated[str, Field(min_length=1, max_length=512)]
    category: Annotated[str, Field(min_length=1, max_length=100)]
    severity: Annotated[str, Field(min_length=1, max_length=64)]
    amount: str | None = None
    unit: str | None = None
    description: Annotated[str, Field(min_length=1, max_length=1000)]
    source_rows: tuple[Annotated[int, Field(ge=2)], ...]


class AnalyticsFinding(_Condition):
    finding_id: str
    status: Literal["open", "resolved"]
    source: ArtifactRef
    opened_at: datetime
    changed_at: datetime


class AnalyticsResult(Contract):
    domain: AnalyticsDomain
    snapshot: ArtifactRef
    original: ArtifactRef
    sheet: str | None
    source_as_of: datetime
    as_of: datetime
    stale: bool
    data: dict[str, JsonValue]
    findings: tuple[AnalyticsFinding, ...]


class _AcceptedAnalyticsExport(Contract):
    schema_version: Literal[1] = 1
    domain: AnalyticsDomain
    original: ArtifactRef
    sheet: str | None
    source_as_of: datetime
    request_digest: str
    rows: tuple[dict[str, JsonValue], ...]
    findings: tuple[AnalyticsFinding, ...]
    control_total_verified: bool = False


def _workflow_adapter(domain: AnalyticsDomain) -> ModuleType:
    # Names come from the reviewed catalog. An export or Ask message cannot select a module.
    return import_module(f"fyralis.connectors.operations.jagadamba_{domain}")


def _domain_adapter(
    domain: AnalyticsDomain,
) -> tuple[
    Callable[[NormalizedRows], NormalizedRows],
    Callable[..., dict[str, Any]],
    Callable[[NormalizedRows], ControlTotal] | None,
]:
    if domain in WORKFLOW_ANALYTICS:
        adapter = _workflow_adapter(domain)
        return adapter.normalize, adapter.evaluate, adapter.control_total
    if domain == "procurement":
        from fyralis.connectors import jagadamba_procurement

        return (
            jagadamba_procurement.normalize,
            jagadamba_procurement.evaluate,
            jagadamba_procurement.control_total,
        )
    if domain == "inventory":
        from fyralis.connectors import jagadamba_inventory

        return jagadamba_inventory.normalize, jagadamba_inventory.evaluate, None
    if domain == "sales":
        return sales_normalize, sales_evaluate, sales_control_total

    return (
        receivables_normalize,
        receivables_evaluate,
        receivables_control_total,
    )


def _aware(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Choose a source date and time with a timezone")
    return value.astimezone(UTC)


def _amount(value: str | Decimal) -> Decimal:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise ValueError("Use an exact decimal ERP control total") from None
    if not amount.is_finite():
        raise ValueError("Use a finite ERP control total")
    return amount


def _matched_control(actual: ControlTotal, expected: str | dict[str, str]) -> bool:
    if isinstance(actual, Mapping):
        if isinstance(expected, str) and len(actual) == 1:
            return _amount(next(iter(actual.values()))) == _amount(expected)
        if isinstance(expected, dict):
            return {unit: _amount(value) for unit, value in actual.items()} == {
                unit: _amount(value) for unit, value in expected.items()
            }
        return False
    return actual is not None and isinstance(expected, str) and _amount(actual) == _amount(expected)


def _evaluate(
    domain: AnalyticsDomain,
    rows: NormalizedRows,
    as_of: datetime,
    source_as_of: datetime,
    filters: dict[str, str],
) -> dict[str, Any]:
    _, evaluate, _ = _domain_adapter(domain)
    if domain == "inventory":
        return evaluate(rows, as_of, filters, data_as_of=source_as_of)
    if domain == "sales" or domain in WORKFLOW_ANALYTICS:
        return evaluate(rows, min(as_of, source_as_of), filters)
    if domain == "receivables":
        return evaluate(
            rows,
            min(as_of, source_as_of),
            filters,
            expected_as_of=as_of if filters.get("view") == "collections_queue" else None,
        )
    operands = dict(filters)
    view = operands.pop("view", "landed_cost")
    if view not in {"landed_cost", "supplier_comparison", "price_trend", "volume_trend"}:
        raise ValueError("Choose an available procurement view")
    return evaluate(rows, min(as_of, source_as_of), operands)


def _conditions(result: dict[str, Any], source_rows: set[int]) -> tuple[_Condition, ...]:
    conditions = tuple(
        _Condition.model_validate_json(canonical_json(item)) for item in result.get("findings", ())
    )
    identities = {(entry.category, entry.key) for entry in conditions}
    if len(identities) != len(conditions) or any(
        not set(entry.source_rows) <= source_rows for entry in conditions
    ):
        raise ValueError("Analytics findings require unique identities and exact source rows")
    return conditions


def _resolution_rows(result: dict[str, Any], source_rows: set[int]) -> dict[str, tuple[int, ...]]:
    closures = result.get("resolved_finding_rows", {})
    if not isinstance(closures, dict):
        raise ValueError("Analytics coverage requires an explicit source for each resolution")
    resolved = {}
    for key, rows in closures.items():
        if (
            not isinstance(key, str)
            or not isinstance(rows, (list, tuple))
            or not rows
            or any(type(row) is not int or row not in source_rows for row in rows)
        ):
            raise ValueError("Analytics finding resolution must cite current ERP source rows")
        resolved[key] = tuple(sorted(set(rows)))
    return resolved


def _merge_findings(
    principal: PrincipalContext,
    domain: AnalyticsDomain,
    previous: tuple[AnalyticsFinding, ...],
    active: tuple[_Condition, ...],
    original: ArtifactRef,
    source_as_of: datetime,
    resolved: dict[str, tuple[int, ...]],
) -> tuple[AnalyticsFinding, ...]:
    earlier = {(entry.category, entry.key): entry for entry in previous}
    findings = {}
    for condition in active:
        key = (condition.category, condition.key)
        old = earlier.pop(key, None)
        details = condition.model_dump()
        changed = (
            old is None
            or old.status == "resolved"
            or any(details[field] != getattr(old, field) for field in details)
        )
        identifier = sha256(
            canonical_json([str(principal.tenant_id), domain, *key]).encode()
        ).hexdigest()
        findings[key] = AnalyticsFinding(
            **details,
            finding_id="finding-" + identifier,
            status="open",
            source=original,
            opened_at=old.opened_at if old else source_as_of,
            changed_at=source_as_of if changed or old is None else old.changed_at,
        )
    for key, old in earlier.items():
        if old.status == "open" and old.key in resolved:
            findings[key] = old.model_copy(
                update={
                    "status": "resolved",
                    "changed_at": source_as_of,
                    "source": original,
                    "source_rows": resolved[old.key],
                }
            )
        else:
            findings[key] = old
    return tuple(findings[key] for key in sorted(findings))


class AnalyticsService:
    def __init__(
        self,
        artifacts: ArtifactStore,
        *,
        can_import: Callable[[PrincipalContext, AnalyticsDomain], bool],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._artifacts = artifacts
        self._can_import = can_import
        self._clock = clock

    def _load(
        self, principal: PrincipalContext, domain: AnalyticsDomain, ref: ArtifactRef
    ) -> _AcceptedAnalyticsExport:
        snapshot = _AcceptedAnalyticsExport.model_validate_json(
            self._artifacts.read(principal, ref)
        )
        manifest = self._artifacts.manifest(principal, ref)
        if (
            snapshot.domain != domain
            or ref.resource_id != ANALYTICS_RESOURCES[domain]
            or ref.artifact_id != "analytics-" + domain
            or ref.media_type != _JSON
            or snapshot.original.resource_id != ref.resource_id
            or manifest.sources != (snapshot.original,)
        ):
            raise PermissionError("Accepted analytics source lineage changed")
        return snapshot

    def _resolve(
        self, principal: PrincipalContext, domain: AnalyticsDomain, revision: int | None
    ) -> tuple[ArtifactRef, _AcceptedAnalyticsExport]:
        try:
            ref = self._artifacts.reference(
                principal, ANALYTICS_RESOURCES[domain], "analytics-" + domain, revision
            )
        except KeyError:
            raise AnalyticsNotFound("No matching accepted analytics revision") from None
        return ref, self._load(principal, domain, ref)

    @staticmethod
    def _accepted(ref: ArtifactRef, snapshot: _AcceptedAnalyticsExport) -> AnalyticsImport:
        return AnalyticsImport(
            domain=snapshot.domain,
            snapshot=ref,
            original=snapshot.original,
            sheet=snapshot.sheet,
            source_as_of=snapshot.source_as_of,
            rows=len(snapshot.rows),
        )

    def accept(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
        command_id: str,
        content: bytes,
        media_type: str,
        expected_rows: int,
        source_as_of: datetime,
        *,
        sheet: str | None = None,
        expected_revision: int | None = None,
        expected_total: str | dict[str, str] | None = None,
    ) -> AnalyticsImport:
        if not self._can_import(principal, domain):
            raise PermissionError("Analytics import requires a granted ERP importer")
        if not 1 <= len(command_id) <= 200 or not 1 <= expected_rows <= _MAX_ROWS:
            raise ValueError("Supply a command ID and a positive bounded control row count")
        if media_type == CSV and sheet is not None:
            raise ValueError("A CSV original has no worksheet")
        resource = ANALYTICS_RESOURCES[domain]
        cutoff = _aware(source_as_of)
        content_digest = sha256(content).hexdigest()
        request_digest = sha256(
            canonical_json(
                [
                    domain,
                    cutoff.isoformat(),
                    media_type,
                    sheet,
                    content_digest,
                    expected_rows,
                    expected_revision,
                    expected_total,
                ]
            ).encode()
        ).hexdigest()
        saved = self._artifacts.receipt(principal, resource, command_id)
        if saved is not None:
            saved_snapshot = self._load(principal, domain, saved)
            if saved_snapshot.request_digest != request_digest:
                raise ToolRejected(
                    "command_conflict", "The command already accepted another export"
                )
            return self._accepted(saved, saved_snapshot)

        recorded = read_table_with_rows(content, media_type, sheet)
        if len(recorded) != expected_rows:
            raise ValueError("The complete export must match the ERP control row count")
        if any("source_row" in row for _, row in recorded):
            raise ValueError("Source row locations are assigned from the original export")
        normalize, _, control_total = _domain_adapter(domain)
        rows = normalize([{**row, "source_row": number} for number, row in recorded])
        locators = {number for number, _ in recorded}
        if len(rows) != expected_rows or {row.get("source_row") for row in rows} != locators:
            raise ValueError("Normalized ERP rows must preserve their exact originals")
        if expected_total is None and (
            domain in {"receivables", "sales"} or domain in WORKFLOW_ANALYTICS
        ):
            raise ValueError("This export requires dated Finance control totals")
        if domain == "receivables":
            receivables_validate_payment_cutoff(rows, cutoff)
        elif domain == "sales":
            sales_validate_cutoff(rows, cutoff)
        elif domain in WORKFLOW_ANALYTICS:
            validate = getattr(_workflow_adapter(domain), "validate_cutoff", None)
            if validate is not None:
                validate(rows, cutoff)
        if expected_total is not None and (
            control_total is None or not _matched_control(control_total(rows), expected_total)
        ):
            raise ValueError("ERP export does not match the supplied Finance control total")
        artifact_id = "analytics-" + domain
        current = self._artifacts.head(principal, resource, artifact_id)
        previous = self._load(principal, domain, current) if current is not None else None
        if current is not None and previous is not None:
            if cutoff < previous.source_as_of:
                raise ValueError("An older ERP source cannot replace the current accepted export")
            if (
                cutoff == previous.source_as_of
                and content_digest == previous.original.sha256
                and sheet == previous.sheet
                and media_type == previous.original.media_type
                and (
                    domain != "procurement"
                    or expected_total is None
                    or previous.control_total_verified
                )
            ):
                return self._accepted(current, previous)
        if expected_revision != (current.logical_revision if current is not None else None):
            raise ToolRejected(
                "revision_conflict", "Read the accepted revision before replacing it"
            )
        protect_corrections = (
            domain in {"receivables", "sales"}
            or domain in WORKFLOW_ANALYTICS
            or (domain == "procurement" and expected_total is not None)
        )
        if protect_corrections and current and previous and previous.source_as_of == cutoff:
            revision = self._artifacts.manifest(principal, current).previous_revision
            while revision is not None:
                historical_ref, historical = self._resolve(principal, domain, revision)
                if historical.source_as_of != cutoff:
                    break
                if (
                    historical.original.sha256 == content_digest
                    and historical.original.media_type == media_type
                    and historical.sheet == sheet
                ):
                    raise ValueError("A superseded export cannot replace this revision")
                revision = self._artifacts.manifest(principal, historical_ref).previous_revision
        projection = _evaluate(domain, rows, cutoff, cutoff, {})
        conditions = _conditions(projection, locators)
        resolved = _resolution_rows(projection, locators)
        original_id = (
            "erp-export-"
            + sha256(canonical_json([str(principal.principal_id), command_id]).encode()).hexdigest()
        )
        original = self._artifacts.put(
            principal, command_id + ":original", resource, original_id, content, media_type
        )
        snapshot = _AcceptedAnalyticsExport(
            domain=domain,
            original=original,
            sheet=sheet,
            source_as_of=cutoff,
            request_digest=request_digest,
            rows=tuple(rows),
            control_total_verified=expected_total is not None,
            findings=_merge_findings(
                principal,
                domain,
                previous.findings if previous else (),
                conditions,
                original,
                cutoff,
                resolved,
            ),
        )
        ref = self._artifacts.put(
            principal,
            command_id,
            resource,
            artifact_id,
            canonical_json(snapshot.model_dump(mode="json")).encode(),
            _JSON,
            expected_revision=expected_revision,
            sources=(original,),
        )
        return self._accepted(ref, snapshot)

    def query(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
        *,
        as_of: datetime | None = None,
        revision: int | None = None,
        filters: dict[str, str] | None = None,
    ) -> AnalyticsResult:
        ref, snapshot = self._resolve(principal, domain, revision)
        filters = filters or {}
        cutoff = snapshot.source_as_of
        if as_of is not None:
            cutoff = _aware(as_of)
        elif (
            revision is None
            and domain == "receivables"
            and filters.get("view") == "collections_queue"
        ):
            cutoff = max(cutoff, _aware(self._clock()))
        freshness_clock = (
            cutoff if as_of is not None or revision is not None else _aware(self._clock())
        )
        data = _evaluate(domain, list(snapshot.rows), cutoff, snapshot.source_as_of, filters)
        coverage = data.get("coverage", {})
        stale = freshness_clock - snapshot.source_as_of > _REFRESH_INTERVAL or (
            isinstance(coverage, dict) and coverage.get("status") == "stale"
        )
        for source in {finding.source for finding in snapshot.findings} - {snapshot.original}:
            if source.resource_id != ref.resource_id:
                raise PermissionError("Accepted analytics finding source changed")
            self._artifacts.manifest(principal, source)
        return AnalyticsResult(
            domain=domain,
            snapshot=ref,
            original=snapshot.original,
            sheet=snapshot.sheet,
            source_as_of=snapshot.source_as_of,
            as_of=cutoff,
            stale=stale,
            data=data,
            findings=snapshot.findings,
        )

    def collection_source(
        self, principal: PrincipalContext, revision: int | None = None
    ) -> CollectionSource | None:
        try:
            ref, snapshot = self._resolve(principal, "receivables", revision)
        except AnalyticsNotFound:
            return None
        return CollectionSource(
            snapshot=ref,
            original=snapshot.original,
            as_of=snapshot.source_as_of,
            findings={
                finding.finding_id: finding.key
                for finding in snapshot.findings
                if finding.category == "overdue_receivable" and finding.status == "open"
            },
            rows=receivables_payment_rows(list(snapshot.rows), snapshot.source_as_of),
            label=self._artifacts.manifest(principal, snapshot.original).access,
        )

    def comparison_source(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
    ) -> ComparisonSource | None:
        workflow = WORKFLOW_ANALYTICS.get(domain)
        if domain not in {"sales", "procurement"} and (
            workflow is None or workflow.comparison is None
        ):
            return None
        try:
            ref, snapshot = self._resolve(principal, domain, None)
        except AnalyticsNotFound:
            return None
        if workflow is not None:
            adapter = _workflow_adapter(domain)
            return ComparisonSource(
                snapshot=ref,
                original=snapshot.original,
                preset=workflow.preset,
                period=adapter.period(snapshot.source_as_of),
                subject_label=workflow.subject,
                unit=workflow.unit,
                measurements=(
                    adapter.measurements(list(snapshot.rows), snapshot.source_as_of)
                    if _aware(self._clock()) - snapshot.source_as_of <= _REFRESH_INTERVAL
                    else ()
                ),
            )
        if domain == "procurement":
            from fyralis.connectors import jagadamba_procurement

            return ComparisonSource(
                snapshot=ref,
                original=snapshot.original,
                preset="landed_price_variance",
                period=jagadamba_procurement.comparison_period(snapshot.source_as_of),
                subject_label="Supplier",
                unit="NPR/t",
                measurements=(
                    jagadamba_procurement.price_measurements(
                        list(snapshot.rows), snapshot.source_as_of
                    )
                    if snapshot.control_total_verified
                    else ()
                ),
            )
        return ComparisonSource(
            snapshot=ref,
            original=snapshot.original,
            preset="dealer_sales_decline",
            period=sales_last_complete_month(snapshot.source_as_of),
            subject_label="Dealer",
            unit="t",
            measurements=sales_measurements(list(snapshot.rows), snapshot.source_as_of),
        )

    def read_original(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
        revision: int | None = None,
        *,
        finding_id: str | None = None,
    ) -> tuple[ArtifactRef, bytes]:
        _, snapshot = self._resolve(principal, domain, revision)
        original = snapshot.original
        if finding_id is not None:
            match = next(
                (item for item in snapshot.findings if item.finding_id == finding_id), None
            )
            if match is None:
                raise AnalyticsNotFound("No matching finding in this accepted revision")
            original = match.source
        return original, self._artifacts.read(principal, original)

    def read_original_rows(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
        revision: int,
        *,
        expected: ArtifactRef,
        sheet: str | None,
        locators: tuple[int, ...],
    ) -> tuple[tuple[int, dict[str, str | None]], ...]:
        source, content = self.read_original(principal, domain, revision)
        if source != expected:
            raise PermissionError("Accepted ERP original changed.")
        positions = set(locators)
        rows = tuple(
            (
                number,
                {key: str(value) if value is not None else None for key, value in cells.items()},
            )
            for number, cells in read_table_with_rows(content, source.media_type, sheet)
            if number in positions
        )
        if {number for number, _ in rows} != positions:
            raise PermissionError("Accepted ERP row locations changed.")
        return rows
