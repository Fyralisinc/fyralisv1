from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, PrincipalContext, SourceInstanceId, TenantId

from .errors import GrafanaAcquisitionError
from .lifecycle import GrafanaLifecycleStateV1
from .telemetry import GrafanaSavedQueryTemplateV1
from .types import (
    GrafanaInstallationConfigV1,
    GrafanaOperationalResourceKindV1,
    GrafanaOperationalResourceRevisionV1,
    grafana_authority_digest_v1,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GrafanaContextNodeKindV1(StrEnum):
    ALERT_RULE = "alert_rule"
    DASHBOARD = "dashboard"
    FOLDER = "folder"
    PANEL = "panel"
    QUERY_TEMPLATE = "query_template"
    DATA_SOURCE = "data_source"


class GrafanaContextEdgeKindV1(StrEnum):
    ALERT_RULE_LINKS_DASHBOARD = "alert_rule_links_dashboard"
    ALERT_RULE_LINKS_PANEL = "alert_rule_links_panel"
    DASHBOARD_CONTAINS_PANEL = "dashboard_contains_panel"
    FOLDER_CONTAINS_ALERT_RULE = "folder_contains_alert_rule"
    FOLDER_CONTAINS_DASHBOARD = "folder_contains_dashboard"
    PANEL_QUERIES_DATA_SOURCE = "panel_queries_data_source"
    PANEL_USES_QUERY_TEMPLATE = "panel_uses_query_template"


class GrafanaContextCustodyReferenceV1(Contract):
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    resource_kind: GrafanaOperationalResourceKindV1
    resource_uid: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    custody_resource_id: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    raw_digest: Sha256Hex


class GrafanaContextNodeV1(Contract):
    node_id: Sha256Hex
    kind: GrafanaContextNodeKindV1
    resource_uid: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    title: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    collection_version: Annotated[int, Field(ge=1)]
    revision_digest: Sha256Hex
    semantic_digest: Sha256Hex
    raw_custody_reference: Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
    raw_digest: Sha256Hex
    required_compartments: Annotated[frozenset[str], Field(min_length=1)]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)


class GrafanaContextEdgeV1(Contract):
    edge_id: Sha256Hex
    kind: GrafanaContextEdgeKindV1
    source_node_id: Sha256Hex
    target_node_id: Sha256Hex
    qualifier: str | None = None


class GrafanaContextManifestV1(Contract):
    schema_version: Literal["grafana-context-manifest-v1"] = "grafana-context-manifest-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    authority_digest: Sha256Hex
    nodes: tuple[GrafanaContextNodeV1, ...]
    edges: tuple[GrafanaContextEdgeV1, ...]
    manifest_digest: Sha256Hex

    @model_validator(mode="after")
    def digest_is_exact(self) -> GrafanaContextManifestV1:
        if self.manifest_digest != _manifest_digest(self):
            raise ValueError("Grafana context manifest digest does not match")
        node_ids = {node.node_id for node in self.nodes}
        if len(node_ids) != len(self.nodes):
            raise ValueError("Grafana context manifest contains a duplicate node")
        if any(
            node.node_id
            != _digest(("node", self.authority_digest, node.kind.value, node.resource_uid))
            for node in self.nodes
        ):
            raise ValueError("Grafana context node identity does not match")
        if self.nodes != tuple(
            sorted(self.nodes, key=lambda value: (value.kind.value, value.resource_uid))
        ):
            raise ValueError("Grafana context nodes are not in canonical order")
        if len({edge.edge_id for edge in self.edges}) != len(self.edges):
            raise ValueError("Grafana context manifest contains a duplicate edge")
        if any(
            edge.source_node_id not in node_ids or edge.target_node_id not in node_ids
            for edge in self.edges
        ):
            raise ValueError("Grafana context edge references an unknown node")
        if any(
            edge.edge_id
            != _digest(
                (
                    "edge",
                    self.authority_digest,
                    edge.kind.value,
                    edge.source_node_id,
                    edge.target_node_id,
                    edge.qualifier,
                )
            )
            for edge in self.edges
        ):
            raise ValueError("Grafana context edge identity does not match")
        if self.edges != tuple(
            sorted(
                self.edges,
                key=lambda value: (
                    value.kind.value,
                    value.source_node_id,
                    value.target_node_id,
                ),
            )
        ):
            raise ValueError("Grafana context edges are not in canonical order")
        return self


class GrafanaAuthorizedContextV1(Contract):
    manifest_digest: Sha256Hex
    origin_node_id: Sha256Hex
    nodes: tuple[GrafanaContextNodeV1, ...]
    edges: tuple[GrafanaContextEdgeV1, ...]
    truncated: bool


def build_grafana_context_manifest_v1(
    configuration: GrafanaInstallationConfigV1,
    resources: tuple[GrafanaOperationalResourceRevisionV1, ...],
    lifecycle_heads: tuple[GrafanaLifecycleStateV1, ...],
    custody_references: tuple[GrafanaContextCustodyReferenceV1, ...],
    query_templates: tuple[GrafanaSavedQueryTemplateV1, ...] = (),
) -> GrafanaContextManifestV1:
    """Build the exact current map; opaque provider-detail digests create no inferred edges."""
    config = GrafanaInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    if not config.enabled:
        raise GrafanaAcquisitionError("Grafana context authority is disabled")
    validated_resources = tuple(
        GrafanaOperationalResourceRevisionV1.model_validate(
            resource.model_dump(mode="python"), strict=True
        )
        for resource in resources
    )
    heads = tuple(
        GrafanaLifecycleStateV1.model_validate(head.model_dump(mode="python"), strict=True)
        for head in lifecycle_heads
    )
    custody = tuple(
        GrafanaContextCustodyReferenceV1.model_validate(
            reference.model_dump(mode="python"), strict=True
        )
        for reference in custody_references
    )
    templates = tuple(
        GrafanaSavedQueryTemplateV1.model_validate(template.model_dump(mode="python"), strict=True)
        for template in query_templates
    )
    resource_by_key = _unique(validated_resources, lambda value: (value.kind.value, value.uid))
    head_by_key = _unique(heads, lambda value: (value.resource_kind.value, value.resource_id))
    custody_by_key = _unique(custody, lambda value: (value.resource_kind.value, value.resource_uid))
    audience_by_key: dict[tuple[str, str], frozenset[str]] = {
        (audience.resource_kind, audience.resource_uid): audience.required_compartments
        for audience in config.resource_audiences
    }
    if set(head_by_key) != set(resource_by_key):
        raise GrafanaAcquisitionError("Grafana context requires every current lifecycle head")
    if set(custody_by_key) != set(resource_by_key):
        raise GrafanaAcquisitionError("Grafana context requires every raw custody reference")
    if not set(resource_by_key) <= set(audience_by_key):
        raise GrafanaAcquisitionError("Grafana context resource lacks an explicit audience")

    authority_digest = grafana_authority_digest_v1(config)
    nodes_by_key: dict[tuple[str, str], GrafanaContextNodeV1] = {}
    for key in sorted(resource_by_key):
        resource = resource_by_key[key]
        _validate_current(config, resource, head_by_key[key])
        reference = custody_by_key[key]
        if (
            reference.installation_generation != config.installation_generation
            or reference.authority_digest != authority_digest
        ):
            raise GrafanaAcquisitionError("Grafana context raw custody authority is not current")
        nodes_by_key[key] = _resource_node(
            authority_digest, resource, head_by_key[key], reference, audience_by_key[key]
        )

    edges: list[GrafanaContextEdgeV1] = []
    for key in sorted(resource_by_key):
        resource = resource_by_key[key]
        if resource.folder_uid is not None:
            folder_key = (GrafanaOperationalResourceKindV1.FOLDER.value, resource.folder_uid)
            folder = nodes_by_key.get(folder_key)
            if folder is None:
                raise GrafanaAcquisitionError("Grafana context parent folder is not current")
            kind = (
                GrafanaContextEdgeKindV1.FOLDER_CONTAINS_DASHBOARD
                if resource.kind is GrafanaOperationalResourceKindV1.DASHBOARD
                else GrafanaContextEdgeKindV1.FOLDER_CONTAINS_ALERT_RULE
            )
            edges.append(_edge(authority_digest, kind, folder.node_id, nodes_by_key[key].node_id))
        if resource.kind is not GrafanaOperationalResourceKindV1.ALERT_RULE:
            continue
        dashboard_uid = resource.annotations.get("dashboard_uid")
        panel_id = resource.annotations.get("panel_id")
        if dashboard_uid is None:
            continue
        dashboard_key = (GrafanaOperationalResourceKindV1.DASHBOARD.value, dashboard_uid)
        dashboard = nodes_by_key.get(dashboard_key)
        if dashboard is None:
            raise GrafanaAcquisitionError("Grafana alert references a non-current dashboard")
        if panel_id is None:
            edges.append(
                _edge(
                    authority_digest,
                    GrafanaContextEdgeKindV1.ALERT_RULE_LINKS_DASHBOARD,
                    nodes_by_key[key].node_id,
                    dashboard.node_id,
                )
            )
            continue
        if not panel_id.isdecimal():
            raise GrafanaAcquisitionError("Grafana alert panel ID is malformed")
        panel_uid = f"{dashboard_uid}:{panel_id}"
        panel_key = (GrafanaContextNodeKindV1.PANEL.value, panel_uid)
        panel = nodes_by_key.get(panel_key)
        if panel is None:
            reference = custody_by_key[key]
            panel = GrafanaContextNodeV1(
                node_id=_digest(("node", authority_digest, *panel_key)),
                kind=GrafanaContextNodeKindV1.PANEL,
                resource_uid=panel_uid,
                title=f"Panel {panel_id}",
                collection_version=resource.poll_revision,
                revision_digest=head_by_key[key].revision_digest,
                semantic_digest=_digest((resource.content_digest, dashboard_uid, panel_id)),
                raw_custody_reference=reference.custody_resource_id,
                raw_digest=reference.raw_digest,
                required_compartments=dashboard.required_compartments,
            )
            nodes_by_key[panel_key] = panel
            edges.append(
                _edge(
                    authority_digest,
                    GrafanaContextEdgeKindV1.DASHBOARD_CONTAINS_PANEL,
                    dashboard.node_id,
                    panel.node_id,
                )
            )
        edges.append(
            _edge(
                authority_digest,
                GrafanaContextEdgeKindV1.ALERT_RULE_LINKS_PANEL,
                nodes_by_key[key].node_id,
                panel.node_id,
                qualifier=panel_id,
            )
        )

    for template in sorted(
        templates,
        key=lambda value: (value.dashboard_uid, value.panel_id, value.ref_id),
    ):
        dashboard_key = (GrafanaOperationalResourceKindV1.DASHBOARD.value, template.dashboard_uid)
        dashboard = nodes_by_key.get(dashboard_key)
        dashboard_head = head_by_key.get(dashboard_key)
        if dashboard is None or dashboard_head is None:
            raise GrafanaAcquisitionError("Grafana saved query dashboard is not current")
        if (
            template.tenant_id != config.tenant_id
            or template.source_instance_id != config.source_instance_id
            or template.connector_installation_id != config.connector_installation_id
            or template.installation_generation != config.installation_generation
            or template.authority_digest != authority_digest
            or template.organization_id != config.expected_organization_id
            or template.poll_revision != dashboard_head.collection_version
            or template.dashboard_content_digest != dashboard_head.fact_digest
            or not dashboard.required_compartments <= template.required_compartments
        ):
            raise GrafanaAcquisitionError("Grafana saved query authority is not current")
        panel_uid = f"{template.dashboard_uid}:{template.panel_id}"
        panel_key = (GrafanaContextNodeKindV1.PANEL.value, panel_uid)
        panel = nodes_by_key.get(panel_key)
        if panel is None:
            panel = GrafanaContextNodeV1(
                node_id=_digest(("node", authority_digest, *panel_key)),
                kind=GrafanaContextNodeKindV1.PANEL,
                resource_uid=panel_uid,
                title=f"Panel {template.panel_id}",
                collection_version=template.poll_revision,
                revision_digest=dashboard_head.revision_digest,
                semantic_digest=_digest(
                    (template.dashboard_content_digest, str(template.panel_id))
                ),
                raw_custody_reference=template.raw_custody_reference,
                raw_digest=template.raw_digest,
                required_compartments=dashboard.required_compartments,
            )
            nodes_by_key[panel_key] = panel
            edges.append(
                _edge(
                    authority_digest,
                    GrafanaContextEdgeKindV1.DASHBOARD_CONTAINS_PANEL,
                    dashboard.node_id,
                    panel.node_id,
                )
            )
        elif panel.required_compartments != dashboard.required_compartments:
            raise GrafanaAcquisitionError("Grafana saved query panel audience is not current")

        query_uid = f"query:{template.template_digest}"
        query_key = (GrafanaContextNodeKindV1.QUERY_TEMPLATE.value, query_uid)
        if query_key in nodes_by_key:
            raise GrafanaAcquisitionError("Grafana saved query identity is duplicated")
        query_node = GrafanaContextNodeV1(
            node_id=_digest(("node", authority_digest, *query_key)),
            kind=GrafanaContextNodeKindV1.QUERY_TEMPLATE,
            resource_uid=query_uid,
            title=f"Query {template.ref_id}",
            collection_version=template.poll_revision,
            revision_digest=dashboard_head.revision_digest,
            semantic_digest=template.template_digest,
            raw_custody_reference=template.raw_custody_reference,
            raw_digest=template.raw_digest,
            required_compartments=template.required_compartments,
            annotations={"data_source_uid": template.data_source_uid},
        )
        nodes_by_key[query_key] = query_node

        # Scope the data-source use to this template. A shared node would have to union
        # unrelated dashboard audiences and could reveal otherwise hidden topology.
        data_source_uid = (
            f"data-source-use:{_digest((template.template_digest, template.data_source_uid))}"
        )
        data_source_key = (GrafanaContextNodeKindV1.DATA_SOURCE.value, data_source_uid)
        data_source_node = GrafanaContextNodeV1(
            node_id=_digest(("node", authority_digest, *data_source_key)),
            kind=GrafanaContextNodeKindV1.DATA_SOURCE,
            resource_uid=data_source_uid,
            title=template.data_source_uid,
            collection_version=template.poll_revision,
            revision_digest=dashboard_head.revision_digest,
            semantic_digest=_digest((template.data_source_uid, template.plugin_kind)),
            raw_custody_reference=template.raw_custody_reference,
            raw_digest=template.raw_digest,
            required_compartments=template.required_compartments,
            annotations={"plugin_kind": template.plugin_kind},
        )
        nodes_by_key[data_source_key] = data_source_node
        edges.extend(
            (
                _edge(
                    authority_digest,
                    GrafanaContextEdgeKindV1.PANEL_USES_QUERY_TEMPLATE,
                    panel.node_id,
                    query_node.node_id,
                    qualifier=template.ref_id,
                ),
                _edge(
                    authority_digest,
                    GrafanaContextEdgeKindV1.PANEL_QUERIES_DATA_SOURCE,
                    panel.node_id,
                    data_source_node.node_id,
                    qualifier=template.data_source_uid,
                ),
            )
        )

    nodes = tuple(
        sorted(nodes_by_key.values(), key=lambda value: (value.kind.value, value.resource_uid))
    )
    sorted_edges = tuple(
        sorted(
            edges,
            key=lambda value: (value.kind.value, value.source_node_id, value.target_node_id),
        )
    )
    provisional = GrafanaContextManifestV1.model_construct(
        tenant_id=config.tenant_id,
        source_instance_id=config.source_instance_id,
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        authority_digest=authority_digest,
        nodes=nodes,
        edges=sorted_edges,
        manifest_digest="0" * 64,
    )
    return GrafanaContextManifestV1(
        tenant_id=config.tenant_id,
        source_instance_id=config.source_instance_id,
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        authority_digest=authority_digest,
        nodes=nodes,
        edges=sorted_edges,
        manifest_digest=_manifest_digest(provisional),
    )


def retrieve_grafana_context_v1(
    manifest: GrafanaContextManifestV1,
    *,
    principal: PrincipalContext,
    origin_node_id: str,
    max_nodes: Annotated[int, Field(ge=1, le=100)],
) -> GrafanaAuthorizedContextV1:
    current = GrafanaContextManifestV1.model_validate(
        manifest.model_dump(mode="python"), strict=True
    )
    if not 1 <= max_nodes <= 100:
        raise ValueError("Grafana context node bound must be between 1 and 100")
    if principal.tenant_id != current.tenant_id:
        raise GrafanaAcquisitionError("Grafana context tenant does not match principal")
    visible = {
        node.node_id: node
        for node in current.nodes
        if node.required_compartments <= principal.compartments
    }
    if origin_node_id not in visible:
        raise GrafanaAcquisitionError("Grafana context origin is not authorized")
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in visible}
    visible_edges: list[GrafanaContextEdgeV1] = []
    for edge in current.edges:
        if edge.source_node_id in visible and edge.target_node_id in visible:
            adjacency[edge.source_node_id].add(edge.target_node_id)
            adjacency[edge.target_node_id].add(edge.source_node_id)
            visible_edges.append(edge)
    queue = deque([origin_node_id])
    selected: list[str] = []
    seen = {origin_node_id}
    while queue and len(selected) < max_nodes:
        node_id = queue.popleft()
        selected.append(node_id)
        for neighbor in sorted(adjacency[node_id]):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    selected_set = set(selected)
    return GrafanaAuthorizedContextV1(
        manifest_digest=current.manifest_digest,
        origin_node_id=origin_node_id,
        nodes=tuple(visible[node_id] for node_id in selected),
        edges=tuple(
            edge
            for edge in visible_edges
            if edge.source_node_id in selected_set and edge.target_node_id in selected_set
        ),
        truncated=bool(queue),
    )


def _validate_current(
    configuration: GrafanaInstallationConfigV1,
    resource: GrafanaOperationalResourceRevisionV1,
    head: GrafanaLifecycleStateV1,
) -> None:
    if head.installation_generation != configuration.installation_generation:
        raise GrafanaAcquisitionError("Grafana context lifecycle generation is not current")
    if (
        head.tenant_id != configuration.tenant_id
        or head.source_instance_id != configuration.source_instance_id
        or head.connector_installation_id != configuration.connector_installation_id
    ):
        raise GrafanaAcquisitionError("Grafana context lifecycle authority differs")
    if head.lifecycle_state != "active":
        raise GrafanaAcquisitionError("Grafana context lifecycle head is not active")
    if (
        head.resource_kind.value != resource.kind.value
        or head.resource_id != resource.uid
        or head.collection_version != resource.poll_revision
        or head.fact_digest != resource.content_digest
        or head.parent_uid != resource.folder_uid
        or resource.organization_id != configuration.expected_organization_id
    ):
        raise GrafanaAcquisitionError(
            "Grafana context resource differs from current lifecycle head"
        )


def _resource_node(
    authority_digest: str,
    resource: GrafanaOperationalResourceRevisionV1,
    head: GrafanaLifecycleStateV1,
    reference: GrafanaContextCustodyReferenceV1,
    compartments: frozenset[str],
) -> GrafanaContextNodeV1:
    return GrafanaContextNodeV1(
        node_id=_digest(("node", authority_digest, resource.kind.value, resource.uid)),
        kind=GrafanaContextNodeKindV1(resource.kind.value),
        resource_uid=resource.uid,
        title=resource.title,
        collection_version=resource.poll_revision,
        revision_digest=head.revision_digest,
        semantic_digest=resource.content_digest,
        raw_custody_reference=reference.custody_resource_id,
        raw_digest=reference.raw_digest,
        required_compartments=compartments,
        labels=resource.labels,
        annotations=resource.annotations,
    )


def _edge(
    authority_digest: str,
    kind: GrafanaContextEdgeKindV1,
    source: str,
    target: str,
    *,
    qualifier: str | None = None,
) -> GrafanaContextEdgeV1:
    return GrafanaContextEdgeV1(
        edge_id=_digest(("edge", authority_digest, kind.value, source, target, qualifier)),
        kind=kind,
        source_node_id=source,
        target_node_id=target,
        qualifier=qualifier,
    )


def _unique[Item](
    values: tuple[Item, ...], key: Callable[[Item], tuple[str, str]]
) -> dict[tuple[str, str], Item]:
    result: dict[tuple[str, str], Item] = {}
    for value in values:
        identity = key(value)
        if identity in result:
            raise GrafanaAcquisitionError("Grafana context input contains a duplicate resource")
        result[identity] = value
    return result


def _manifest_digest(manifest: GrafanaContextManifestV1) -> str:
    return _digest(manifest.model_dump(mode="json", exclude={"manifest_digest"}))


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
