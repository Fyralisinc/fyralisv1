from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grafana_authority import GrafanaAuthorizationProjectorV1
from fyralis.app.grafana_context import (
    GrafanaContextNeedV1,
    GrafanaGovernedTelemetryResolverV1,
    GrafanaTrustedContextResolverV1,
)
from fyralis.connectors import (
    GrafanaDataSourcePolicyV1,
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaSavedQueryPageCustodyV1,
    GrafanaTelemetryCustodyReceiptV1,
    GrafanaTelemetryPolicyV1,
    GrafanaTelemetryQueryWindowV1,
    GrafanaTelemetrySnapshotV1,
    PostgresGrafanaLifecycleState,
    grafana_authority_digest_v1,
    grafana_resource_lifecycle_mutation_v1,
    normalize_grafana_configuration_page_v1,
    normalize_grafana_saved_queries_v1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_grafana_authorization import _principal, _seed
from tests.connectors.test_grafana_context_map import _head, _inputs
from tests.ingestion.test_grafana_adapter import NOW, _annotation_envelope

TELEMETRY_FIXTURE = (
    Path(__file__).parents[1]
    / "connectors"
    / "fixtures"
    / "grafana"
    / "telemetry_v1"
    / "dashboard_queries.json"
)


def _resolver(connection_factory):
    configuration, resources, heads, custody = _inputs()
    rule = next(item for item in resources if item.kind == "alert_rule")
    updated_rule = rule.model_copy(
        update={
            "annotations": {
                **rule.annotations,
                "runbook_url": "https://runbooks.example.invalid/checkout",
                "runbookURL": "https://user:secret@example.invalid/private",
            },
            "content_digest": hashlib.sha256(b"rule-with-runbook").hexdigest(),
        }
    )
    resources = tuple(updated_rule if item.uid == rule.uid else item for item in resources)
    heads = tuple(_head(item) for item in resources)
    return (
        configuration,
        GrafanaTrustedContextResolverV1(EvidenceLedger(connection_factory, clock=FrozenClock(NOW))),
        resources,
        heads,
        custody,
    )


def _authorize(connection_factory, configuration, adapted, work_id) -> None:
    principal = _principal("operations")
    GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW)).apply(
        configuration, adapted, authority_version=1
    )
    decision = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).evaluate(
        tenant_id=configuration.tenant_id,
        grounding_work_id=work_id,
        principal=principal,
    )
    assert decision.decision == "READY_FOR_THINK"


def test_trusted_visible_alert_derives_rule_origin_and_inert_runbook(connection_factory) -> None:
    configuration, resolver, resources, heads, custody = _resolver(connection_factory)
    adapted, work_id, _route_id, evidence_id, _ledger = _seed(connection_factory, configuration)
    _authorize(connection_factory, configuration, adapted, work_id)
    result = resolver.resolve(
        configuration,
        resources=resources,
        lifecycle_heads=heads,
        custody_references=custody,
        principal=_principal("operations"),
        need=GrafanaContextNeedV1(evidence_ids=(evidence_id,)),
    )

    assert len(result.origins) == 1
    origin = result.origins[0]
    assert origin.evidence_id == evidence_id
    assert origin.origin_kind == "alert_rule"
    assert origin.origin_resource_uid == "rule-checkout-latency"
    assert {item.url for item in result.runbooks} == {"https://runbooks.example.invalid/checkout"}
    assert all("secret" not in item.url for item in result.runbooks)
    assert len(origin.context.nodes) == 4


def test_annotation_origin_is_derived_from_exact_dashboard_and_panel(connection_factory) -> None:
    configuration, resolver, resources, heads, custody = _resolver(connection_factory)
    adapted, work_id, _route_id, evidence_id, _ledger = _seed(
        connection_factory, configuration, _annotation_envelope
    )
    _authorize(connection_factory, configuration, adapted, work_id)

    result = resolver.resolve(
        configuration,
        resources=resources,
        lifecycle_heads=heads,
        custody_references=custody,
        principal=_principal("operations"),
        need=GrafanaContextNeedV1(evidence_ids=(evidence_id,)),
    )

    assert result.origins[0].origin_kind == "panel"
    assert result.origins[0].origin_resource_uid == "dashboard-checkout:7"
    assert result.origins[0].context.origin_node_id == result.origins[0].origin_node_id


def test_request_cannot_choose_tenant_source_node_query_or_time_range() -> None:
    values = {
        "evidence_ids": ("evidence-1",),
    }
    for forbidden in (
        "tenant_id",
        "source_instance_id",
        "origin_node_id",
        "query",
        "time_range",
        "max_nodes_per_evidence",
    ):
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            GrafanaContextNeedV1.model_validate({**values, forbidden: "attacker-choice"})


def test_missing_current_visibility_and_authority_drift_fail_closed(connection_factory) -> None:
    configuration, resolver, resources, heads, custody = _resolver(connection_factory)
    adapted, work_id, _route_id, evidence_id, _ledger = _seed(connection_factory, configuration)
    need = GrafanaContextNeedV1(evidence_ids=(evidence_id,))
    with pytest.raises(GrafanaAcquisitionError, match="not currently visible"):
        resolver.resolve(
            configuration,
            resources=resources,
            lifecycle_heads=heads,
            custody_references=custody,
            principal=_principal("operations"),
            need=need,
        )

    _authorize(connection_factory, configuration, adapted, work_id)
    changed = configuration.model_copy(update={"installation_generation": 4})
    with pytest.raises(GrafanaAcquisitionError, match="authority"):
        resolver.resolve(
            changed,
            resources=resources,
            lifecycle_heads=heads,
            custody_references=custody,
            principal=_principal("operations"),
            need=need,
        )


def test_need_is_unique_sorted_and_strictly_bounded() -> None:
    assert GrafanaContextNeedV1(evidence_ids=("evidence-b", "evidence-a")).evidence_ids == (
        "evidence-a",
        "evidence-b",
    )
    with pytest.raises(ValidationError, match="unique"):
        GrafanaContextNeedV1(evidence_ids=("evidence-1", "evidence-1"))
    with pytest.raises(ValidationError, match="malformed"):
        GrafanaContextNeedV1(evidence_ids=(" ",))
    with pytest.raises(ValidationError):
        GrafanaContextNeedV1(evidence_ids=tuple(f"evidence-{index}" for index in range(17)))
    with pytest.raises(ValueError, match="node bound"):
        GrafanaTrustedContextResolverV1(object(), max_nodes_per_evidence=101)


class _TelemetryExecutor:
    def __init__(self) -> None:
        self.calls = []

    def execute(
        self,
        template,
        *,
        current_dashboard_head,
        window,
        principal,
        evidence_ids,
        observed_at,
    ) -> GrafanaTelemetrySnapshotV1:
        self.calls.append(
            (template, current_dashboard_head, window, principal, evidence_ids, observed_at)
        )
        return GrafanaTelemetrySnapshotV1(
            status="available",
            parked_reason=None,
            tenant_id=template.tenant_id,
            source_instance_id=template.source_instance_id,
            connector_installation_id=template.connector_installation_id,
            installation_generation=template.installation_generation,
            authority_digest=template.authority_digest,
            template_digest=template.template_digest,
            data_source_uid=template.data_source_uid,
            plugin_kind=template.plugin_kind,
            window=window,
            observed_at=observed_at,
            evidence_ids=evidence_ids,
            custody=GrafanaTelemetryCustodyReceiptV1(
                request_custody_reference="memory://request",
                response_custody_reference="memory://response",
                request_digest="a" * 64,
                response_digest="b" * 64,
            ),
            series=(),
        )


def _query_context():
    configuration, resources, _heads, custody = _inputs()
    raw = TELEMETRY_FIXTURE.read_bytes()
    page = GrafanaRawPageV1(
        installation_generation=configuration.installation_generation,
        authority_digest=grafana_authority_digest_v1(configuration),
        kind=GrafanaRawPageKindV1.DASHBOARDS,
        resource_id="dashboards",
        item_count=1,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    policy = GrafanaTelemetryPolicyV1(
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_TELEMETRY_TOKEN"
        ),
        data_sources=(
            GrafanaDataSourcePolicyV1(
                uid="prom-main",
                plugin_kind="prometheus_mimir",
                required_compartments=frozenset({"operations"}),
            ),
        ),
    )
    page_custody = GrafanaSavedQueryPageCustodyV1(
        installation_generation=configuration.installation_generation,
        authority_digest=grafana_authority_digest_v1(configuration),
        page_resource_id="dashboards",
        custody_resource_id="grafana-page:dashboard",
        raw_digest=page.raw_digest,
    )
    template = normalize_grafana_saved_queries_v1(
        configuration, page, page_custody, policy, poll_revision=12
    )[0]
    dashboard = normalize_grafana_configuration_page_v1(configuration, page, poll_revision=12)[0]
    current_resources = tuple(dashboard if item.kind == "dashboard" else item for item in resources)
    current_heads = tuple(_head(item) for item in current_resources)
    current_custody = tuple(
        item.model_copy(
            update={
                "authority_digest": grafana_authority_digest_v1(configuration),
                "raw_digest": page.raw_digest,
            }
        )
        if item.resource_kind == "dashboard"
        else item
        for item in custody
    )
    return configuration, current_resources, current_heads, current_custody, template


def test_governed_telemetry_executes_only_query_reachable_from_visible_evidence(
    connection_factory,
) -> None:
    configuration, resources, heads, custody, template = _query_context()
    adapted, work_id, _route_id, evidence_id, _ledger = _seed(connection_factory, configuration)
    _authorize(connection_factory, configuration, adapted, work_id)
    executor = _TelemetryExecutor()
    service = GrafanaGovernedTelemetryResolverV1(
        GrafanaTrustedContextResolverV1(EvidenceLedger(connection_factory, clock=FrozenClock(NOW))),
        executor,
    )
    lifecycle = PostgresGrafanaLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=NOW)
    heads = tuple(
        lifecycle.apply(
            configuration,
            grafana_resource_lifecycle_mutation_v1(resource),
            observed_at=NOW,
        ).current
        for resource in resources
    )
    window = GrafanaTelemetryQueryWindowV1(
        from_time=NOW - timedelta(minutes=30),
        to_time=NOW + timedelta(minutes=30),
    )

    result = service.resolve_and_execute(
        configuration,
        resources=resources,
        lifecycle_heads=heads,
        custody_references=custody,
        query_templates=(template,),
        principal=_principal("operations"),
        need=GrafanaContextNeedV1(evidence_ids=(evidence_id,)),
        window=window,
        observed_at=NOW,
    )

    assert len(result.snapshots) == 1
    assert result.snapshots[0].template_digest == template.template_digest
    assert executor.calls[0][0] == template
    assert executor.calls[0][1].resource_id == template.dashboard_uid
    assert executor.calls[0][4] == (evidence_id,)
    assert {
        node.semantic_digest
        for origin in result.context.origins
        for node in origin.context.nodes
        if node.kind == "query_template"
    } == {template.template_digest}


def test_governed_telemetry_fails_before_execution_when_visibility_or_template_drifts(
    connection_factory,
) -> None:
    configuration, resources, heads, custody, template = _query_context()
    adapted, work_id, _route_id, evidence_id, _ledger = _seed(connection_factory, configuration)
    executor = _TelemetryExecutor()
    service = GrafanaGovernedTelemetryResolverV1(
        GrafanaTrustedContextResolverV1(EvidenceLedger(connection_factory, clock=FrozenClock(NOW))),
        executor,
    )
    arguments = {
        "resources": resources,
        "lifecycle_heads": heads,
        "custody_references": custody,
        "query_templates": (template,),
        "principal": _principal("operations"),
        "need": GrafanaContextNeedV1(evidence_ids=(evidence_id,)),
        "window": GrafanaTelemetryQueryWindowV1(from_time=NOW - timedelta(minutes=30), to_time=NOW),
        "observed_at": NOW,
    }
    with pytest.raises(GrafanaAcquisitionError, match="not currently visible"):
        service.resolve_and_execute(configuration, **arguments)
    assert executor.calls == []

    _authorize(connection_factory, configuration, adapted, work_id)
    with pytest.raises(GrafanaAcquisitionError, match="template"):
        service.resolve_and_execute(
            configuration,
            **{**arguments, "query_templates": ()},
        )
    assert executor.calls == []
