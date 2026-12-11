"""Management briefings over authorized Analytics findings and their native follow-ups."""

from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from fyralis.app.analytics_preferences import (
    AnalyticsPreferences,
    AnalyticsPreferenceView,
    PreferenceFinding,
)
from fyralis.app.jagadamba_analytics import (
    ANALYTICS_RESOURCES,
    AnalyticsDomain,
    AnalyticsNotFound,
    AnalyticsService,
)
from fyralis.execution import (
    ManagementBriefPolicy as ManagementBriefPolicy,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef

_FollowUpContext = Callable[
    [PrincipalContext, AnalyticsDomain],
    tuple[AnalyticsPreferenceView, Mapping[str, PreferenceFinding]],
]
_Action = Literal["start_follow_up", "log_follow_up"]
_RANK = {"critical": 0, "high": 1, "warning": 2, "medium": 2, "review": 3, "low": 4}


class ManagementSource(Contract):
    domain: AnalyticsDomain
    status: Literal["current", "stale", "missing"]
    snapshot: ArtifactRef | None = None
    original: ArtifactRef | None = None
    source_as_of: AwareDatetime | None = None
    coverage: str | None = None


class ManagementFinding(Contract):
    domain: AnalyticsDomain
    finding_id: Annotated[str, Field(min_length=1, max_length=160)]
    category: str
    severity: str
    description: str
    amount: str | None
    unit: str | None
    state: Literal["current", "stale", "checking"]
    source: ArtifactRef
    source_rows: tuple[Annotated[int, Field(ge=2)], ...]
    snapshot_revision: Annotated[int, Field(ge=1)]
    changed_at: AwareDatetime
    can_follow_up: bool
    action: _Action | None = None


class ManagementBrief(Contract):
    policy: ManagementBriefPolicy
    sources: tuple[ManagementSource, ...]
    findings: tuple[ManagementFinding, ...]
    open_count: Annotated[int, Field(ge=0)]


class ManagementInvestigation(Contract):
    domain: AnalyticsDomain
    finding_id: str
    snapshot_revision: int
    description: str
    source: ArtifactRef
    source_rows: tuple[Annotated[int, Field(ge=2)], ...]
    action: _Action


def _magnitude(amount: str | None) -> Decimal:
    if amount is None:
        return Decimal(0)
    try:
        value = Decimal(amount)
    except InvalidOperation:
        return Decimal(0)
    return value.copy_abs() if value.is_finite() else Decimal(0)


def _priority(
    entry: ManagementFinding, priority: str
) -> tuple[str | int | float | bool | Decimal, ...]:
    recency = -entry.changed_at.timestamp()
    severity = _RANK.get(entry.severity.casefold(), 3)
    # Group by unit before comparing size. Exposure is ranked within each unit.
    size = (entry.unit is None, entry.unit or "", _magnitude(entry.amount).copy_negate())
    order: tuple[str | int | float | bool | Decimal, ...]
    if priority == "exposure":
        order = (*size, severity, recency)
    elif priority == "severity":
        order = (severity, recency, *size)
    else:
        order = (recency, severity, *size)
    return (entry.state != "current", *order, entry.domain, entry.finding_id)


class ManagementBriefing:
    def __init__(
        self,
        service: AnalyticsService,
        authorized_domains: Callable[[PrincipalContext], Iterable[AnalyticsDomain]],
        *,
        follow_up_context: _FollowUpContext | None = None,
    ) -> None:
        self._service = service
        self._authorized_domains = authorized_domains
        self._follow_up_context = follow_up_context

    def available_domains(self, principal: PrincipalContext) -> tuple[AnalyticsDomain, ...]:
        return tuple(sorted(set(self._authorized_domains(principal))))

    def validate_policy(
        self,
        principal: PrincipalContext,
        policy: ManagementBriefPolicy,
    ) -> ManagementBriefPolicy:
        if not set(policy.domains) <= set(self.available_domains(principal)):
            raise PermissionError("The briefing includes an unavailable analytics workspace.")
        return policy

    def _workspace(
        self,
        principal: PrincipalContext,
        domain: AnalyticsDomain,
    ) -> tuple[ManagementSource, tuple[ManagementFinding, ...]]:
        try:
            current = self._service.query(principal, domain)
        except AnalyticsNotFound:
            return ManagementSource(domain=domain, status="missing"), ()
        if current.domain != domain or (
            current.snapshot.resource_id != ANALYTICS_RESOURCES[domain]
            or current.original.resource_id != current.snapshot.resource_id
        ):
            raise PermissionError("The briefing source is outside the selected workspace.")
        snapshot = current.snapshot
        coverage = current.data.get("coverage")
        coverage_status = coverage.get("status") if isinstance(coverage, dict) else None
        source = ManagementSource(
            domain=domain,
            status="stale" if current.stale else "current",
            snapshot=snapshot,
            original=current.original,
            source_as_of=current.source_as_of,
            coverage=coverage_status if isinstance(coverage_status, str) else None,
        )
        view, visible = (
            self._follow_up_context(principal, domain)
            if self._follow_up_context is not None
            else (None, {})
        )
        if view is not None and view.domain != domain:
            raise PermissionError("The follow-up scope is outside the selected workspace.")
        presets = AnalyticsPreferences.follow_up_preset_options(domain) if view else {}
        covered = {
            category
            for method in (view.follow_up_methods if view else ())
            for category in presets[method.preset]["categories"]
        }
        tracked = {
            item.finding_id
            for item in (view.findings if view else ())
            if item.follow_up is not None and item.follow_up.status not in {"paid", "resolved"}
        }

        def project(
            finding_id: str,
            category: str,
            severity: str,
            description: str,
            amount: str | None,
            unit: str | None,
            finding_source: ArtifactRef,
            rows: tuple[int, ...],
            changed_at: datetime,
            *,
            checking: bool = False,
        ) -> ManagementFinding:
            known = visible.get(finding_id)
            state: Literal["current", "stale", "checking"] = (
                "stale"
                if current.stale
                else "checking"
                if checking or finding_source != current.original or not rows
                else "current"
            )
            action: _Action | None = None
            if (
                state == "current"
                and known is not None
                and (
                    known.status == "open"
                    and known.snapshot_revision == snapshot.logical_revision
                    and known.source == finding_source
                    and known.source_rows == rows
                    and not known.checking
                )
            ):
                if finding_id in tracked:
                    action = "log_follow_up"
                elif known.category in covered:
                    action = "start_follow_up"
            return ManagementFinding(
                domain=domain,
                finding_id=finding_id,
                category=category,
                severity=severity,
                description=description,
                amount=amount,
                unit=unit,
                state=state,
                source=finding_source,
                source_rows=rows,
                snapshot_revision=snapshot.logical_revision,
                changed_at=changed_at,
                can_follow_up=action is not None,
                action=action,
            )

        findings = [
            project(
                finding.finding_id,
                finding.category,
                finding.severity,
                finding.description,
                finding.amount,
                finding.unit,
                finding.source,
                finding.source_rows,
                finding.changed_at,
            )
            for finding in current.findings
            if finding.status == "open"
        ]
        native = {finding.finding_id for finding in current.findings}
        findings.extend(
            project(
                finding.finding_id,
                finding.category,
                "review",
                finding.description,
                finding.amount,
                finding.unit,
                finding.source,
                finding.source_rows,
                current.source_as_of,
                checking=finding.checking,
            )
            for finding in visible.values()
            if finding.finding_id not in native
            and finding.status == "open"
            and finding.snapshot_revision == snapshot.logical_revision
            and finding.source == current.original
        )
        return source, tuple(findings)

    def show(self, principal: PrincipalContext, policy: ManagementBriefPolicy) -> ManagementBrief:
        self.validate_policy(principal, policy)
        sources = []
        findings: list[ManagementFinding] = []
        for domain in policy.domains:
            source, scoped = self._workspace(principal, domain)
            sources.append(source)
            findings.extend(scoped)
        findings.sort(key=lambda finding: _priority(finding, policy.priority))
        return ManagementBrief(
            policy=policy,
            sources=tuple(sources),
            findings=tuple(findings[: policy.max_items]),
            open_count=len(findings),
        )

    def investigate(
        self,
        principal: PrincipalContext,
        policy: ManagementBriefPolicy,
        domain: AnalyticsDomain,
        finding_id: str,
        snapshot_revision: int,
    ) -> ManagementInvestigation:
        self.validate_policy(principal, policy)
        if domain not in policy.domains:
            raise PermissionError("Choose a finding from an authorized briefing workspace.")
        source, findings = self._workspace(principal, domain)
        if source.snapshot is None or source.snapshot.logical_revision != snapshot_revision:
            raise ValueError("The ERP revision changed. Refresh the management briefing.")
        finding = next((entry for entry in findings if entry.finding_id == finding_id), None)
        if finding is None:
            raise ValueError("Choose an open finding in the current briefing.")
        if finding.state != "current":
            raise ValueError(
                "This finding needs a current source. Refresh before starting an investigation."
            )
        if finding.action is None:
            raise ValueError(
                "Publish a follow-up method for this finding in its analytics workspace."
            )
        return ManagementInvestigation(
            domain=domain,
            finding_id=finding.finding_id,
            snapshot_revision=finding.snapshot_revision,
            description=finding.description,
            source=finding.source,
            source_rows=finding.source_rows,
            action=finding.action,
        )


def management_brief_text(brief: ManagementBrief) -> str:
    """Render the native projection; the model only teaches the selection policy."""
    lines = [f"Management briefing · {brief.open_count} open findings in the selected workspaces."]
    if brief.policy.priority == "exposure":
        lines.append("Exposure is ordered within each unit.")
    for source in brief.sources:
        context = f" · ERP as of {source.source_as_of.isoformat()}" if source.source_as_of else ""
        coverage = f" · coverage {source.coverage}" if source.coverage else ""
        lines.append(
            f"- {source.domain.replace('_', ' ').title()} · {source.status}{context}{coverage}"
        )
    for finding in brief.findings:
        evidence = ", ".join(str(row) for row in finding.source_rows)
        amount = (
            f" · {finding.amount} {finding.unit}"
            if finding.amount is not None and finding.unit
            else ""
        )
        lines.append(
            f"- {finding.domain.replace('_', ' ').title()} · {finding.state}{amount} · "
            f"{finding.description}" + (f" · ERP rows {evidence}" if evidence else "")
        )
    return "\n".join(lines)
