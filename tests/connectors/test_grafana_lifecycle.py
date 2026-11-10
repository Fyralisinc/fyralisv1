from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.connectors.grafana import (
    GrafanaLifecycleMutationV1,
    GrafanaLifecycleResourceKindV1,
    GrafanaRawPageKindV1,
    PostgresGrafanaLifecycleState,
    grafana_alert_lifecycle_mutation_v1,
    grafana_annotation_lifecycle_mutation_v1,
    grafana_resource_lifecycle_mutation_v1,
    normalize_grafana_annotation_page_v1,
    normalize_grafana_configuration_page_v1,
    normalize_grafana_webhook_v1,
    plan_grafana_lifecycle_reconciliation_v1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from tests.connectors.test_grafana_normalization import (
    FIXTURES,
    _delivery,
    _page,
)
from tests.connectors.test_grafana_normalization import (
    _configuration as _normalization_configuration,
)
from tests.ingestion.test_grafana_adapter import _configuration

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _mutation(
    kind: GrafanaLifecycleResourceKindV1,
    resource_id: str,
    state: str,
    *,
    version: int,
    digest: str = "a" * 64,
    parent_uid: str | None = None,
    basis: str = "custodied_poll",
) -> GrafanaLifecycleMutationV1:
    return GrafanaLifecycleMutationV1(
        resource_kind=kind,
        resource_id=resource_id,
        collection_version=version,
        lifecycle_state=state,
        basis=basis,
        fact_digest=digest,
        parent_uid=parent_uid,
    )


def _state(connection_factory) -> PostgresGrafanaLifecycleState:
    state = PostgresGrafanaLifecycleState(connection_factory)
    state.register_configuration(_configuration(), now=NOW)
    return state


def test_verified_webhook_and_poll_revisions_share_one_lifecycle_contract() -> None:
    configuration = _normalization_configuration()
    alert_raw = (FIXTURES / "normalization_v1" / "default_webhook.json").read_bytes()
    annotation_raw = (FIXTURES / "normalization_v1" / "annotations.json").read_bytes()
    dashboard_raw = (FIXTURES / "contracts_v1" / "dashboards_app_page_1.json").read_bytes()

    alert = normalize_grafana_webhook_v1(configuration, _delivery(alert_raw), delivery_revision=7)[
        0
    ]
    annotation = normalize_grafana_annotation_page_v1(
        configuration,
        _page(
            GrafanaRawPageKindV1.ANNOTATIONS,
            "annotations:dashboard-checkout",
            annotation_raw,
        ),
        poll_revision=11,
    )[0]
    dashboard = normalize_grafana_configuration_page_v1(
        configuration,
        _page(GrafanaRawPageKindV1.DASHBOARDS, "dashboards", dashboard_raw),
        poll_revision=20,
    )[0]

    assert grafana_alert_lifecycle_mutation_v1(alert).basis == "verified_webhook"
    assert grafana_annotation_lifecycle_mutation_v1(annotation).resource_id == "501"
    assert grafana_resource_lifecycle_mutation_v1(dashboard).resource_kind == "dashboard"


def test_alert_resolution_is_terminal_and_restart_replay_is_idempotent(connection_factory) -> None:
    state = _state(connection_factory)
    firing = _mutation(
        GrafanaLifecycleResourceKindV1.ALERT_OCCURRENCE,
        "occurrence-1",
        "firing",
        version=7,
        parent_uid="rule-checkout-latency",
        basis="verified_webhook",
    )
    resolved = firing.model_copy(
        update={"collection_version": 8, "lifecycle_state": "resolved", "fact_digest": "b" * 64}
    )

    assert state.apply(_configuration(), firing, observed_at=NOW).disposition == "advanced"
    assert state.apply(_configuration(), resolved, observed_at=NOW).disposition == "advanced"
    restarted = PostgresGrafanaLifecycleState(connection_factory)
    assert restarted.apply(_configuration(), resolved, observed_at=NOW).disposition == "duplicate"
    with pytest.raises(GrafanaAcquisitionError, match="same collection version"):
        restarted.apply(
            _configuration(),
            resolved.model_copy(update={"lifecycle_state": "firing"}),
            observed_at=NOW,
        )
    assert (
        restarted.apply(
            _configuration(),
            firing.model_copy(update={"collection_version": 9}),
            observed_at=NOW,
        ).disposition
        == "stale"
    )
    assert (
        restarted.current(
            _configuration(),
            resource_kind=GrafanaLifecycleResourceKindV1.ALERT_OCCURRENCE,
            resource_id="occurrence-1",
        ).lifecycle_state
        == "resolved"
    )


def test_annotation_correction_and_exact_deletion_advance_but_absence_is_inert(
    connection_factory,
) -> None:
    state = _state(connection_factory)
    active = _mutation(
        GrafanaLifecycleResourceKindV1.ANNOTATION,
        "501",
        "active",
        version=11,
        parent_uid="dashboard-checkout",
    )
    corrected = active.model_copy(update={"collection_version": 12, "fact_digest": "b" * 64})
    deleted = corrected.model_copy(
        update={
            "basis": "exact_provider_event",
            "collection_version": 13,
            "fact_digest": "c" * 64,
            "lifecycle_state": "deleted",
        }
    )

    state.apply(_configuration(), active, observed_at=NOW)
    assert state.apply(_configuration(), corrected, observed_at=NOW).disposition == "advanced"
    assert (
        plan_grafana_lifecycle_reconciliation_v1(
            previous=(corrected,), current=(), inventory_complete=True
        ).mutations
        == ()
    )
    assert plan_grafana_lifecycle_reconciliation_v1(
        previous=(corrected,), current=(), inventory_complete=True
    ).unconfirmed_missing == (("annotation", "501"),)
    receipt = state.apply(_configuration(), deleted, observed_at=NOW)
    assert receipt.current.lifecycle_state == "deleted"


def test_dashboard_move_and_exact_deletion_are_durable(connection_factory) -> None:
    state = _state(connection_factory)
    original = _mutation(
        GrafanaLifecycleResourceKindV1.DASHBOARD,
        "dashboard-checkout",
        "active",
        version=20,
        parent_uid="folder-ops",
    )
    moved = original.model_copy(
        update={"collection_version": 21, "fact_digest": "b" * 64, "parent_uid": "folder-sre"}
    )
    deleted = moved.model_copy(
        update={
            "basis": "exact_provider_event",
            "collection_version": 22,
            "fact_digest": "c" * 64,
            "lifecycle_state": "deleted",
        }
    )

    state.apply(_configuration(), original, observed_at=NOW)
    assert state.apply(_configuration(), moved, observed_at=NOW).disposition == "moved"
    assert state.apply(_configuration(), deleted, observed_at=NOW).disposition == "advanced"
    assert (
        state.current(
            _configuration(),
            resource_kind=GrafanaLifecycleResourceKindV1.DASHBOARD,
            resource_id="dashboard-checkout",
        ).lifecycle_state
        == "deleted"
    )


def test_same_version_conflict_and_installation_generation_drift_fail_closed(
    connection_factory,
) -> None:
    state = _state(connection_factory)
    mutation = _mutation(
        GrafanaLifecycleResourceKindV1.ALERT_RULE,
        "rule-checkout-latency",
        "active",
        version=4,
        parent_uid="folder-ops",
    )
    state.apply(_configuration(), mutation, observed_at=NOW)

    with pytest.raises(GrafanaAcquisitionError, match="same collection version"):
        state.apply(
            _configuration(),
            mutation.model_copy(update={"fact_digest": "b" * 64}),
            observed_at=NOW,
        )
    with pytest.raises(GrafanaAcquisitionError, match="authority is not current"):
        state.apply(_configuration(installation_generation=4), mutation, observed_at=NOW)


def test_state_contract_rejects_impossible_resource_state_pairs() -> None:
    with pytest.raises(ValueError, match="resource and lifecycle state"):
        _mutation(
            GrafanaLifecycleResourceKindV1.FOLDER,
            "folder-ops",
            "resolved",
            version=1,
        )
    with pytest.raises(ValueError, match="exact provider event"):
        _mutation(
            GrafanaLifecycleResourceKindV1.ANNOTATION,
            "501",
            "deleted",
            version=1,
        )


def test_lifecycle_state_rejects_fabricated_revision_digest(connection_factory) -> None:
    state = (
        _state(connection_factory)
        .apply(
            _configuration(),
            _mutation(
                GrafanaLifecycleResourceKindV1.ANNOTATION,
                "501",
                "active",
                version=1,
                parent_uid="dashboard-checkout",
            ),
            observed_at=NOW,
        )
        .current
    )

    with pytest.raises(ValueError, match="revision digest"):
        type(state).model_validate(
            {**state.model_dump(mode="python"), "revision_digest": "f" * 64}, strict=True
        )
