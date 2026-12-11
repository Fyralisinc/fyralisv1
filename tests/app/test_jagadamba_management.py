"""Management briefing and investigation handoff over authorized native ERP revisions."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from fyralis.app.analytics_preferences import AnalyticsPreferenceView, PreferenceFinding
from fyralis.app.jagadamba_analytics import ANALYTICS_RESOURCES, AnalyticsService
from fyralis.app.jagadamba_management import ManagementBriefing, ManagementBriefPolicy
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.execution.follow_up import FollowUpDefinition
from fyralis.foundation import AccessLabel
from tests.tools.test_dispatch import P

FIXTURES = Path(__file__).parents[1] / "fixtures" / "jagadamba_analytics"
FIRST = datetime.fromisoformat("2026-12-02T10:30:00Z")
STALE = (FIXTURES / "inventory-stale.csv").read_bytes()
FRESH = (FIXTURES / "inventory.csv").read_bytes()
TRANSFER = "overdue_transfer|TR-LATE-1|COIL-HR"


def _publish(service, data, as_of, *, expected_revision=None):
    return service.accept(
        P,
        "inventory",
        f"inventory-import-{expected_revision or 0}",
        data,
        "text/csv",
        len(data.splitlines()) - 1,
        as_of,
        expected_revision=expected_revision,
    )


def _operations(tmp_path):
    permitted = {"inventory", "procurement"}
    for key in permitted:
        (tmp_path / key).mkdir()

    def authorize(principal, resource_id):
        return principal == P and resource_id in {ANALYTICS_RESOURCES[key] for key in permitted}

    artifacts = WorkArtifactService(
        {
            ANALYTICS_RESOURCES[key]: (tmp_path / key, AccessLabel(tenant_id=P.tenant_id))
            for key in ("inventory", "procurement")
        },
        authorize=authorize,
    )
    now = [FIRST]
    service = AnalyticsService(
        artifacts,
        can_import=lambda principal, key: principal == P and key in permitted,
        clock=lambda: now[0],
    )

    def follow_up(principal, domain):
        accepted = service.query(principal, domain)
        visible = {
            entry.finding_id: PreferenceFinding(
                finding_id=entry.finding_id,
                category=entry.category,
                amount=entry.amount,
                unit=entry.unit,
                status=entry.status,
                description=entry.description,
                snapshot_revision=accepted.snapshot.logical_revision,
                source=entry.source,
                source_rows=entry.source_rows,
            )
            for entry in accepted.findings
        }
        return (
            AnalyticsPreferenceView(
                domain=domain,
                revision=1,
                presets=(),
                watchlist=(),
                findings=(),
                follow_up_methods=(
                    FollowUpDefinition(
                        title="Track missing receipts",
                        preset="overdue_transfer",
                        evidence="finding_resolved",
                        follow_up_days=1,
                    ),
                ),
            ),
            visible,
        )

    return (
        service,
        ManagementBriefing(
            service,
            lambda principal: permitted if principal == P else (),
            follow_up_context=follow_up,
        ),
        permitted,
        now,
    )


def test_management_brief_follows_a_real_signed_off_source_through_omission_and_recovery(tmp_path):
    service, management, permitted, now = _operations(tmp_path)
    first = _publish(service, STALE, FIRST)
    original = service.query(P, "inventory").findings
    expected = next(record for record in original if record.key == TRANSFER)
    invalid = ManagementBriefPolicy(
        domains=("inventory", "receivables"), max_items=20, priority="severity"
    )
    with pytest.raises(PermissionError, match="unavailable"):
        management.show(P, invalid)

    approved = ManagementBriefPolicy(
        domains=("inventory", "procurement"), max_items=20, priority="severity"
    )
    brief = management.show(P, approved)
    assert {source.domain: source.status for source in brief.sources} == {
        "inventory": "current",
        "procurement": "missing",
    }
    item = next(entry for entry in brief.findings if entry.finding_id == expected.finding_id)
    handoff = management.investigate(
        P, approved, "inventory", item.finding_id, item.snapshot_revision
    )
    assert (item.source, item.source_rows) == (first.original, (22,))
    assert handoff.source == first.original and handoff.source_rows == (22,)
    assert handoff.action == "start_follow_up"

    now[0] = FIRST + timedelta(days=2)
    aged = management.show(P, approved)
    assert (
        next(entry for entry in aged.findings if entry.finding_id == item.finding_id).state
        == "stale"
    )
    with pytest.raises(ValueError, match="current"):
        management.investigate(P, approved, "inventory", item.finding_id, item.snapshot_revision)

    now[0] = datetime.fromisoformat("2026-12-02T10:45:00Z")
    truncated = b"\n".join(STALE.splitlines()[:-1]) + b"\n"
    second = _publish(service, truncated, now[0], expected_revision=first.snapshot.logical_revision)
    checking = next(
        entry
        for entry in management.show(P, approved).findings
        if entry.finding_id == item.finding_id
    )
    assert (checking.state, checking.source, checking.source_rows) == (
        "checking",
        first.original,
        (22,),
    )
    assert not checking.can_follow_up
    with pytest.raises(ValueError, match="revision"):
        management.investigate(P, approved, "inventory", item.finding_id, item.snapshot_revision)

    now[0] = datetime.fromisoformat("2026-12-02T12:00:00Z")
    third = _publish(service, FRESH, now[0], expected_revision=second.snapshot.logical_revision)
    verified = management.show(P, approved)
    assert item.finding_id not in {entry.finding_id for entry in verified.findings}
    assert verified.sources[0].snapshot == third.snapshot
    with pytest.raises(ValueError, match="open"):
        management.investigate(
            P, approved, "inventory", item.finding_id, third.snapshot.logical_revision
        )

    permitted.remove("inventory")
    assert management.available_domains(P) == ("procurement",)
    with pytest.raises(PermissionError, match="unavailable"):
        management.show(P, approved)


def test_management_policy_uses_explicit_scope_and_bounds(tmp_path):
    service, management, _permitted, _now = _operations(tmp_path)
    _publish(service, STALE, FIRST)
    with pytest.raises(ValueError, match="duplicate"):
        ManagementBriefPolicy(domains=("inventory", "inventory"), max_items=2, priority="severity")
    with pytest.raises(ValueError):
        ManagementBriefPolicy(domains=(), max_items=2, priority="severity")
    with pytest.raises(ValueError):
        ManagementBriefPolicy(domains=("inventory",), max_items=21, priority="severity")
    brief = management.show(
        P, ManagementBriefPolicy(domains=("inventory",), max_items=1, priority="recent")
    )
    assert len(brief.findings) == 1
    assert brief.open_count > 1
    assert {entry.domain for entry in brief.sources} == {"inventory"}


def test_taught_comparisons_keep_source_rows_and_rank_exposure_within_units():
    from types import SimpleNamespace

    from fyralis.app.analytics_preferences import FindingPreference
    from fyralis.app.jagadamba_analytics import AnalyticsResult
    from fyralis.app.jagadamba_management import management_brief_text
    from fyralis.execution.comparison_rules import UpperComparisonRule
    from fyralis.execution.follow_up import FollowUpCase, FollowUpProgress
    from fyralis.tools import ArtifactRef

    domain = "procurement"
    resource = ANALYTICS_RESOURCES[domain]
    snapshot = ArtifactRef(
        resource_id=resource,
        artifact_id="analytics-procurement",
        logical_revision=2,
        sha256="1" * 64,
        media_type="application/json",
        byte_count=10,
    )
    original = ArtifactRef(
        resource_id=resource,
        artifact_id="purchase-export",
        logical_revision=1,
        sha256="2" * 64,
        media_type="text/csv",
        byte_count=10,
    )
    report = AnalyticsResult(
        domain=domain,
        snapshot=snapshot,
        original=original,
        source_as_of=FIRST,
        as_of=FIRST,
        stale=False,
        sheet=None,
        data={"coverage": {"status": "partial"}},
        findings=(),
    )
    known = {
        key: PreferenceFinding(
            finding_id=key,
            category="landed_price_variance",
            description=f"Measurement {key}",
            amount=amount,
            unit=unit,
            snapshot_revision=revision,
            source=original,
            source_rows=(row,),
        )
        for key, amount, unit, revision, row in (
            ("small-val", "45", "NPR", 2, 2),
            ("high-val", "65", "NPR", 2, 3),
            ("rate", "7823", "NPR/t", 2, 5),
            ("unrelated-revision", "99", "NPR", 1, 6),
        )
    }
    method = FollowUpDefinition(
        title="Check landed costs",
        preset="landed_price_variance",
        evidence="finding_resolved",
        follow_up_days=2,
        comparison_rule=UpperComparisonRule(open_above_pct=110, recover_at_pct=105),
    )
    view = AnalyticsPreferenceView(
        domain=domain,
        revision=1,
        presets=(),
        watchlist=(),
        follow_up_methods=(method,),
        findings=(
            FindingPreference(
                finding_id="high-val",
                note=None,
                snoozed_until=None,
                remind_at=None,
                due=False,
                follow_up=FollowUpProgress(
                    record=FollowUpCase(
                        definition=method,
                        initial_note="Owner investigating",
                        next_follow_up=FIRST.date(),
                    ),
                    status="open",
                    due=False,
                ),
            ),
        ),
    )
    management = ManagementBriefing(
        SimpleNamespace(query=lambda principal, requested: report),
        lambda principal: (domain,),
        follow_up_context=lambda principal, requested: (view, known),
    )
    policy = ManagementBriefPolicy(domains=(domain,), max_items=3, priority="exposure")
    brief = management.show(P, policy)
    assert [entry.finding_id for entry in brief.findings] == ["high-val", "small-val", "rate"]
    assert brief.sources[0].coverage == "partial"
    assert "Exposure is ordered within each unit." in management_brief_text(brief)
    assert management.investigate(P, policy, domain, "high-val", 2).action == "log_follow_up"
    assert management.investigate(P, policy, domain, "small-val", 2).source_rows == (2,)
    with pytest.raises(ValueError, match="open"):
        management.investigate(P, policy, domain, "unrelated-revision", 2)
