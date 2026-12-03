from __future__ import annotations

from datetime import timedelta

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grafana_authority import GrafanaAuthorizationProjectorV1
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors.grafana import (
    GrafanaLifecycleMutationV1,
    GrafanaLifecycleResourceKindV1,
    GrafanaResourceAudienceV1,
    PostgresGrafanaLifecycleState,
    trusted_grafana_authority_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import (
    IngestionCoordinator,
    NormalizedDeliveryV1,
    RejectedNormalizedEnvelopeV1,
    adapt_grafana_snapshot_v1,
    serialize_normalized_envelope_v1,
)
from tests.ingestion.test_grafana_adapter import (
    NOW,
    _alert_envelope,
    _annotation_envelope,
    _configuration,
    _descriptor,
)


def _configuration_with_audience(*compartments: str):
    return _configuration(
        resource_audiences=(
            GrafanaResourceAudienceV1(
                resource_kind="alert_rule",
                resource_uid="rule-checkout-latency",
                required_compartments=frozenset(compartments),
            ),
        )
    )


def _principal(*compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TenantId("tenant-synthetic"),
        principal_id=PrincipalId("semantic-worker"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def _seed(connection_factory, configuration, envelope_factory=_alert_envelope):
    envelope = envelope_factory()
    authority = trusted_grafana_authority_v1(configuration)
    adapted = adapt_grafana_snapshot_v1(
        envelope, authority=authority, active_descriptor=_descriptor()
    )
    assert not isinstance(adapted, RejectedNormalizedEnvelopeV1)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: NOW,
        source_grounding_policy_version="grafana-occurrence-v1",
        accepted_normalizer_version="grafana-normalizer-v1",
    )
    outcome = coordinator.coordinate_grafana_v1(
        NormalizedDeliveryV1(
            cluster_id="synthetic-cluster",
            stream_name="fyralis.v1.normalized.grafana",
            partition=1,
            offset=envelope.root.raw_lineage.offset,
            envelope_bytes=serialize_normalized_envelope_v1(envelope),
        ),
        authority=authority,
        active_descriptor=_descriptor(),
    )
    grounding = ExactGroundingWorker(connection_factory, ledger, clock=FrozenClock(NOW)).run_batch(
        worker_id="grafana-grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert grounding.completed_pending_authorization == 1
    return adapted, outcome.grounding_work_id, outcome.route_event_id, outcome.evidence_id, ledger


def test_current_explicit_rule_audience_promotes_without_exposing_custody_fence(
    connection_factory,
) -> None:
    configuration = _configuration_with_audience("operations")
    adapted, work_id, route_id, evidence_id, ledger = _seed(connection_factory, configuration)
    principal = _principal("operations")
    assert ledger.get(TenantId("tenant-synthetic"), evidence_id, principal) is None
    assert (
        ledger.visible_ids(TenantId("tenant-synthetic"), (evidence_id,), principal) == frozenset()
    )
    assert ledger.through_sequence(TenantId("tenant-synthetic"), 100, principal) == ()
    GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW)).apply(
        configuration, adapted, authority_version=1
    )
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))

    decision = authorization.evaluate(
        tenant_id=TenantId("tenant-synthetic"),
        grounding_work_id=work_id,
        principal=principal,
    )

    assert decision.decision == "READY_FOR_THINK"
    assert authorization.route_is_currently_authorized(
        tenant_id=TenantId("tenant-synthetic"), route_event_id=route_id, principal=principal
    )
    visible = ledger.get(TenantId("tenant-synthetic"), evidence_id, principal)
    assert visible is not None
    assert ledger.visible_ids(TenantId("tenant-synthetic"), (evidence_id,), principal) == frozenset(
        {evidence_id}
    )
    for denied in (
        _principal("other"),
        principal.model_copy(update={"principal_id": "other-reader"}),
        principal.model_copy(update={"policy_version": 2}),
    ):
        assert (
            ledger.visible_ids(TenantId("tenant-synthetic"), (evidence_id,), denied) == frozenset()
        )
        assert ledger.get(TenantId("tenant-synthetic"), evidence_id, denied) is None
        assert ledger.get_many(TenantId("tenant-synthetic"), (evidence_id,), denied) == ()
        assert ledger.through_sequence(TenantId("tenant-synthetic"), 100, denied) == ()
    assert [
        item.evidence_id
        for item in ledger.through_sequence(TenantId("tenant-synthetic"), 100, principal)
    ] == [evidence_id]
    assert any(
        item.startswith("grafana-pending-authorization:")
        for item in visible.candidate.access.required_compartments
    )
    with connection_factory() as connection:
        required = connection.execute(
            "SELECT required_compartments FROM evidence.evidence_authorization_heads"
        ).fetchone()[0]
    assert required == ["operations"]


def test_annotation_uses_current_dashboard_audience(connection_factory) -> None:
    configuration = _configuration(
        resource_audiences=(
            GrafanaResourceAudienceV1(
                resource_kind="dashboard",
                resource_uid="dashboard-checkout",
                required_compartments=frozenset({"operations"}),
            ),
        )
    )
    adapted, work_id, _route_id, _evidence_id, _ledger = _seed(
        connection_factory, configuration, _annotation_envelope
    )
    GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW)).apply(
        configuration, adapted, authority_version=1
    )

    decision = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).evaluate(
        tenant_id=TenantId("tenant-synthetic"),
        grounding_work_id=work_id,
        principal=_principal("operations"),
    )

    assert decision.decision == "READY_FOR_THINK"


def test_narrowing_deselection_disconnect_and_generation_change_revoke_ready(
    connection_factory,
) -> None:
    configuration = _configuration_with_audience("operations")
    adapted, work_id, route_id, evidence_id, ledger = _seed(connection_factory, configuration)
    projector = GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW))
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    operations = _principal("operations")
    projector.apply(configuration, adapted, authority_version=1)
    assert (
        authorization.evaluate(
            tenant_id=TenantId("tenant-synthetic"),
            grounding_work_id=work_id,
            principal=operations,
        ).decision
        == "READY_FOR_THINK"
    )

    transitions = (
        (_configuration_with_audience("security"), True),
        (
            _configuration(
                selected_alert_rule_uids=(),
                resource_audiences=(
                    GrafanaResourceAudienceV1(
                        resource_kind="dashboard",
                        resource_uid="dashboard-checkout",
                        required_compartments=frozenset({"operations"}),
                    ),
                ),
            ),
            True,
        ),
        (configuration.model_copy(update={"enabled": False}), True),
        (configuration.model_copy(update={"installation_generation": 4}), False),
    )
    version = 2
    for changed, restore_same_generation in transitions:
        projector.apply(changed, adapted, authority_version=version)
        decision = authorization.evaluate(
            tenant_id=TenantId("tenant-synthetic"),
            grounding_work_id=work_id,
            principal=operations,
        )
        assert decision.decision == "ACCESS_PARKED"
        assert not authorization.route_is_currently_authorized(
            tenant_id=TenantId("tenant-synthetic"),
            route_event_id=route_id,
            principal=operations,
        )
        assert ledger.get(TenantId("tenant-synthetic"), evidence_id, operations) is None
        assert (
            ledger.visible_ids(TenantId("tenant-synthetic"), (evidence_id,), operations)
            == frozenset()
        )
        assert ledger.through_sequence(TenantId("tenant-synthetic"), 100, operations) == ()
        version += 1
        if not restore_same_generation:
            continue
        projector.apply(configuration, adapted, authority_version=version)
        restored = authorization.evaluate(
            tenant_id=TenantId("tenant-synthetic"),
            grounding_work_id=work_id,
            principal=operations,
        )
        assert restored.decision == "READY_FOR_THINK"
        version += 1


def test_missing_resource_audience_fails_closed(connection_factory) -> None:
    configuration = _configuration()
    adapted, work_id, _route_id, _evidence_id, _ledger = _seed(connection_factory, configuration)
    GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW)).apply(
        configuration, adapted, authority_version=1
    )

    decision = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).evaluate(
        tenant_id=TenantId("tenant-synthetic"),
        grounding_work_id=work_id,
        principal=_principal("operations"),
    )

    assert decision.decision == "ACCESS_PARKED"


def test_exact_deleted_annotation_hides_retained_evidence(connection_factory) -> None:
    configuration = _configuration(
        resource_audiences=(
            GrafanaResourceAudienceV1(
                resource_kind="dashboard",
                resource_uid="dashboard-checkout",
                required_compartments=frozenset({"operations"}),
            ),
        )
    )
    adapted, work_id, _route_id, evidence_id, ledger = _seed(
        connection_factory, configuration, _annotation_envelope
    )
    projector = GrafanaAuthorizationProjectorV1(connection_factory, clock=FrozenClock(NOW))
    projector.apply(configuration, adapted, authority_version=1)
    lifecycle = PostgresGrafanaLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=NOW)
    deleted = lifecycle.apply(
        configuration,
        GrafanaLifecycleMutationV1(
            resource_kind=GrafanaLifecycleResourceKindV1.ANNOTATION,
            resource_id="501",
            collection_version=12,
            lifecycle_state="deleted",
            basis="exact_provider_event",
            fact_digest="d" * 64,
            parent_uid="dashboard-checkout",
        ),
        observed_at=NOW,
    ).current

    projector.apply_deleted_annotation(configuration, adapted, deleted, authority_version=2)
    operations = _principal("operations")

    assert (
        AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
        .evaluate(
            tenant_id=TenantId("tenant-synthetic"),
            grounding_work_id=work_id,
            principal=operations,
        )
        .decision
        == "ACCESS_PARKED"
    )
    assert ledger.get(TenantId("tenant-synthetic"), evidence_id, operations) is None
