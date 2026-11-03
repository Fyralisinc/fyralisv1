from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grafana_authority import GrafanaAuthorizationProjectorV1
from fyralis.app.grafana_context import (
    GrafanaContextNeedV1,
    GrafanaTrustedContextResolverV1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_grafana_authorization import _principal, _seed
from tests.connectors.test_grafana_context_map import _head, _inputs
from tests.ingestion.test_grafana_adapter import NOW, _annotation_envelope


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
