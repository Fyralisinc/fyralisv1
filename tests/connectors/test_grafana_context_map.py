from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors.grafana import (
    GrafanaContextCustodyReferenceV1,
    GrafanaLifecycleResourceKindV1,
    GrafanaLifecycleStateV1,
    GrafanaOperationalResourceKindV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaResourceAudienceV1,
    build_grafana_context_manifest_v1,
    grafana_authority_digest_v1,
    retrieve_grafana_context_v1,
)
from fyralis.connectors.grafana.errors import GrafanaAcquisitionError
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from tests.ingestion.test_grafana_adapter import _configuration

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _resource(
    kind: GrafanaOperationalResourceKindV1,
    uid: str,
    *,
    title: str,
    parent: str | None,
    version: int,
    annotations: dict[str, str] | None = None,
) -> GrafanaOperationalResourceRevisionV1:
    return GrafanaOperationalResourceRevisionV1(
        organization_id=42,
        kind=kind,
        uid=uid,
        title=title,
        folder_uid=parent,
        rule_group="checkout-slo" if kind is GrafanaOperationalResourceKindV1.ALERT_RULE else None,
        labels=(
            {"service": "checkout"} if kind is GrafanaOperationalResourceKindV1.ALERT_RULE else {}
        ),
        annotations=annotations or {},
        provider_detail_digest=(kind.value[0] * 64),
        poll_revision=version,
        content_digest=(str(version % 10) * 64),
    )


def _head(
    resource: GrafanaOperationalResourceRevisionV1,
    *,
    lifecycle_state: str = "active",
    basis: str = "custodied_poll",
) -> GrafanaLifecycleStateV1:
    kind = GrafanaLifecycleResourceKindV1(resource.kind.value)
    key = (
        "tenant-synthetic",
        "grafana:synthetic",
        "grafana-installation-synthetic",
        3,
        kind.value,
        resource.uid,
    )
    mutation = {
        "resource_kind": kind.value,
        "resource_id": resource.uid,
        "collection_version": resource.poll_revision,
        "lifecycle_state": lifecycle_state,
        "basis": basis,
        "fact_digest": resource.content_digest,
        "parent_uid": resource.folder_uid,
    }
    return GrafanaLifecycleStateV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        resource_kind=kind,
        resource_id=resource.uid,
        collection_version=resource.poll_revision,
        lifecycle_state=lifecycle_state,
        transition_kind="advanced",
        basis=basis,
        fact_digest=resource.content_digest,
        parent_uid=resource.folder_uid,
        revision_digest=hashlib.sha256(
            json.dumps(
                (*key, mutation), ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest(),
        observed_at=NOW,
    )


def _inputs():
    folder = _resource(
        GrafanaOperationalResourceKindV1.FOLDER,
        "folder-ops",
        title="Operations",
        parent=None,
        version=11,
    )
    dashboard = _resource(
        GrafanaOperationalResourceKindV1.DASHBOARD,
        "dashboard-checkout",
        title="Checkout Overview",
        parent="folder-ops",
        version=12,
    )
    rule = _resource(
        GrafanaOperationalResourceKindV1.ALERT_RULE,
        "rule-checkout-latency",
        title="Checkout latency",
        parent="folder-ops",
        version=13,
        annotations={"dashboard_uid": "dashboard-checkout", "panel_id": "7"},
    )
    resources = (folder, dashboard, rule)
    audiences = tuple(
        GrafanaResourceAudienceV1(
            resource_kind=resource.kind.value,
            resource_uid=resource.uid,
            required_compartments=frozenset({"operations"}),
        )
        for resource in resources
    )
    configuration = _configuration(resource_audiences=audiences)
    digest_char = {"folder": "a", "dashboard": "b", "alert_rule": "c"}
    custody = tuple(
        GrafanaContextCustodyReferenceV1(
            installation_generation=configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(configuration),
            resource_kind=resource.kind,
            resource_uid=resource.uid,
            custody_resource_id=f"grafana-page:{resource.kind.value}",
            raw_digest=(digest_char[resource.kind.value] * 64),
        )
        for resource in resources
    )
    return configuration, resources, tuple(_head(item) for item in resources), custody


def _principal(*compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TenantId("tenant-synthetic"),
        principal_id=PrincipalId("context-reader"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def test_manifest_is_deterministic_and_contains_only_exact_proven_relationships() -> None:
    configuration, resources, heads, custody = _inputs()

    first = build_grafana_context_manifest_v1(configuration, resources, heads, custody)
    second = build_grafana_context_manifest_v1(
        configuration, tuple(reversed(resources)), tuple(reversed(heads)), tuple(reversed(custody))
    )

    assert first == second
    assert first.manifest_digest == second.manifest_digest
    assert [(node.kind, node.resource_uid) for node in first.nodes] == [
        ("alert_rule", "rule-checkout-latency"),
        ("dashboard", "dashboard-checkout"),
        ("folder", "folder-ops"),
        ("panel", "dashboard-checkout:7"),
    ]
    assert {(edge.kind, edge.qualifier) for edge in first.edges} == {
        ("dashboard_contains_panel", None),
        ("folder_contains_alert_rule", None),
        ("folder_contains_dashboard", None),
        ("alert_rule_links_panel", "7"),
    }
    assert all(node.raw_custody_reference for node in first.nodes)
    assert not any(node.kind in {"data_source", "query_template"} for node in first.nodes)


def test_retrieval_filters_access_before_traversal_and_is_bounded() -> None:
    configuration, resources, heads, custody = _inputs()
    manifest = build_grafana_context_manifest_v1(configuration, resources, heads, custody)
    rule = next(node for node in manifest.nodes if node.kind == "alert_rule")

    visible = retrieve_grafana_context_v1(
        manifest, principal=_principal("operations"), origin_node_id=rule.node_id, max_nodes=3
    )

    assert len(visible.nodes) == 3
    assert visible.truncated is True
    assert all(
        node.required_compartments <= _principal("operations").compartments
        for node in visible.nodes
    )
    with pytest.raises(GrafanaAcquisitionError, match="not authorized"):
        retrieve_grafana_context_v1(
            manifest, principal=_principal("security"), origin_node_id=rule.node_id, max_nodes=10
        )
    with pytest.raises(GrafanaAcquisitionError, match="tenant"):
        retrieve_grafana_context_v1(
            manifest,
            principal=_principal("operations").model_copy(update={"tenant_id": "other-tenant"}),
            origin_node_id=rule.node_id,
            max_nodes=10,
        )


def test_builder_fails_closed_on_missing_audience_stale_head_or_generation_change() -> None:
    configuration, resources, heads, custody = _inputs()
    with pytest.raises(GrafanaAcquisitionError, match="explicit audience"):
        build_grafana_context_manifest_v1(
            configuration.model_copy(update={"resource_audiences": ()}),
            resources,
            heads,
            custody,
        )
    with pytest.raises(GrafanaAcquisitionError, match="current lifecycle head"):
        build_grafana_context_manifest_v1(
            configuration,
            resources,
            heads[:-1],
            custody,
        )
    with pytest.raises(GrafanaAcquisitionError, match="generation"):
        build_grafana_context_manifest_v1(
            configuration.model_copy(update={"installation_generation": 4}),
            resources,
            heads,
            custody,
        )


def test_move_replaces_folder_edge_and_deleted_resources_are_not_current() -> None:
    configuration, resources, heads, custody = _inputs()
    folder, dashboard, rule = resources
    second_folder = _resource(
        GrafanaOperationalResourceKindV1.FOLDER,
        "folder-sre",
        title="SRE",
        parent=None,
        version=14,
    )
    moved = dashboard.model_copy(
        update={"folder_uid": "folder-sre", "poll_revision": 15, "content_digest": "5" * 64}
    )
    changed_resources = (folder, second_folder, moved, rule)
    changed_configuration = configuration.model_copy(
        update={
            "selected_folder_uids": ("folder-ops", "folder-sre"),
            "resource_audiences": tuple(
                sorted(
                    (
                        *configuration.resource_audiences,
                        GrafanaResourceAudienceV1(
                            resource_kind="folder",
                            resource_uid="folder-sre",
                            required_compartments=frozenset({"operations"}),
                        ),
                    ),
                    key=lambda item: (item.resource_kind, item.resource_uid),
                )
            ),
        }
    )
    changed_custody = tuple(
        GrafanaContextCustodyReferenceV1(
            installation_generation=changed_configuration.installation_generation,
            authority_digest=grafana_authority_digest_v1(changed_configuration),
            resource_kind=item.kind,
            resource_uid=item.uid,
            custody_resource_id=f"grafana-page:{item.kind.value}",
            raw_digest="d" * 64,
        )
        for item in changed_resources
    )
    manifest = build_grafana_context_manifest_v1(
        changed_configuration,
        changed_resources,
        tuple(_head(item) for item in changed_resources),
        changed_custody,
    )
    dashboard_node = next(node for node in manifest.nodes if node.kind == "dashboard")
    parent_edges = [
        edge
        for edge in manifest.edges
        if edge.kind == "folder_contains_dashboard"
        and edge.target_node_id == dashboard_node.node_id
    ]
    assert len(parent_edges) == 1
    sre = next(node for node in manifest.nodes if node.resource_uid == "folder-sre")
    assert parent_edges[0].source_node_id == sre.node_id

    deleted_head = _head(rule, lifecycle_state="deleted", basis="exact_provider_event")
    with pytest.raises(GrafanaAcquisitionError, match="not active"):
        build_grafana_context_manifest_v1(
            configuration, resources, (*heads[:-1], deleted_head), custody
        )
