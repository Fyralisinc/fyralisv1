from __future__ import annotations

import hashlib
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator

from fyralis.connectors import (
    GrafanaAcquisitionError,
    GrafanaAuthorizedContextV1,
    GrafanaContextCustodyReferenceV1,
    GrafanaContextNodeKindV1,
    GrafanaContextNodeV1,
    GrafanaInstallationConfigV1,
    GrafanaLifecycleStateV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaSavedQueryTemplateV1,
    build_grafana_context_manifest_v1,
    grafana_authority_digest_v1,
    retrieve_grafana_context_v1,
)
from fyralis.evidence import EvidenceReader
from fyralis.foundation import Contract, EvidenceId, PrincipalContext

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GrafanaContextNeedV1(Contract):
    """A model may cite visible Evidence, but cannot select provider coordinates or a query."""

    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=16)]

    @field_validator("evidence_ids")
    @classmethod
    def evidence_is_unique_and_sorted(
        cls, values: tuple[EvidenceId, ...]
    ) -> tuple[EvidenceId, ...]:
        if any(
            not value.strip()
            or len(value) > 4096
            or any(ord(character) < 32 for character in value)
            for value in values
        ):
            raise ValueError("Grafana context Evidence ID is malformed")
        if len(values) != len(set(values)):
            raise ValueError("Grafana context Evidence IDs must be unique")
        return tuple(sorted(values))


class GrafanaContextOriginV1(Contract):
    evidence_id: EvidenceId
    origin_kind: GrafanaContextNodeKindV1
    origin_resource_uid: str
    origin_node_id: Sha256Hex
    context: GrafanaAuthorizedContextV1


class GrafanaRunbookCoordinateV1(Contract):
    source_node_id: Sha256Hex
    url: Annotated[str, Field(min_length=1, max_length=8192)]
    url_digest: Sha256Hex
    trust: Literal["untrusted_external_coordinate"] = "untrusted_external_coordinate"


class GrafanaTrustedContextResultV1(Contract):
    manifest_digest: Sha256Hex
    origins: tuple[GrafanaContextOriginV1, ...]
    runbooks: tuple[GrafanaRunbookCoordinateV1, ...]


class GrafanaTrustedContextResolverV1:
    """Resolve visible Grafana Evidence to exact current map origins; never accepts provider IDs."""

    def __init__(self, evidence: EvidenceReader, *, max_nodes_per_evidence: int = 16) -> None:
        if not 1 <= max_nodes_per_evidence <= 100:
            raise ValueError("Grafana trusted context node bound must be between 1 and 100")
        self._evidence = evidence
        self._max_nodes_per_evidence = max_nodes_per_evidence

    def resolve(
        self,
        configuration: GrafanaInstallationConfigV1,
        *,
        resources: tuple[GrafanaOperationalResourceRevisionV1, ...],
        lifecycle_heads: tuple[GrafanaLifecycleStateV1, ...],
        custody_references: tuple[GrafanaContextCustodyReferenceV1, ...],
        query_templates: tuple[GrafanaSavedQueryTemplateV1, ...] = (),
        principal: PrincipalContext,
        need: GrafanaContextNeedV1,
    ) -> GrafanaTrustedContextResultV1:
        config = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        request = GrafanaContextNeedV1.model_validate(need.model_dump(mode="python"), strict=True)
        caller = PrincipalContext.model_validate(principal.model_dump(mode="python"), strict=True)
        if caller.tenant_id != config.tenant_id:
            raise GrafanaAcquisitionError("Grafana context principal tenant differs")
        authority_digest = grafana_authority_digest_v1(config)
        evidence_inputs: list[tuple[EvidenceId, dict[str, str]]] = []
        for evidence_id in request.evidence_ids:
            evidence = self._evidence.get(config.tenant_id, evidence_id, caller)
            if evidence is None:
                raise GrafanaAcquisitionError("Grafana Evidence is not currently visible")
            candidate = evidence.candidate
            if candidate.source_instance_id != config.source_instance_id:
                raise GrafanaAcquisitionError("Grafana Evidence source differs from context")
            attributes = dict(candidate.attributes)
            if (
                len(attributes) != len(candidate.attributes)
                or attributes.get("grafana_organization_id") != str(config.expected_organization_id)
                or candidate.access.required_compartments
                != frozenset({f"grafana-pending-authorization:{authority_digest}"})
            ):
                raise GrafanaAcquisitionError("Grafana Evidence authority differs from context")
            evidence_inputs.append((evidence_id, attributes))

        manifest = build_grafana_context_manifest_v1(
            config,
            resources,
            lifecycle_heads,
            custody_references,
            query_templates,
        )
        nodes = {(node.kind.value, node.resource_uid): node for node in manifest.nodes}
        origins: list[GrafanaContextOriginV1] = []
        runbooks: dict[tuple[str, str], GrafanaRunbookCoordinateV1] = {}
        for evidence_id, attributes in evidence_inputs:
            origin = _origin(nodes, attributes)
            context = retrieve_grafana_context_v1(
                manifest,
                principal=caller,
                origin_node_id=origin.node_id,
                max_nodes=self._max_nodes_per_evidence,
            )
            origins.append(
                GrafanaContextOriginV1(
                    evidence_id=evidence_id,
                    origin_kind=origin.kind,
                    origin_resource_uid=origin.resource_uid,
                    origin_node_id=origin.node_id,
                    context=context,
                )
            )
            for node in context.nodes:
                for key, value in node.annotations.items():
                    if key.casefold() not in {"runbook_url", "runbookurl"}:
                        continue
                    safe = _safe_runbook_url(value)
                    if safe is None:
                        continue
                    coordinate = GrafanaRunbookCoordinateV1(
                        source_node_id=node.node_id,
                        url=safe,
                        url_digest=hashlib.sha256(safe.encode()).hexdigest(),
                    )
                    runbooks[(node.node_id, safe)] = coordinate
        return GrafanaTrustedContextResultV1(
            manifest_digest=manifest.manifest_digest,
            origins=tuple(origins),
            runbooks=tuple(runbooks[key] for key in sorted(runbooks)),
        )


def _origin(
    nodes: dict[tuple[str, str], GrafanaContextNodeV1], attributes: dict[str, str]
) -> GrafanaContextNodeV1:
    signal_type = attributes.get("native_signal_type")
    if signal_type == "observability.alert.occurrence":
        key = (GrafanaContextNodeKindV1.ALERT_RULE.value, attributes.get("grafana_rule_uid", ""))
    elif signal_type == "observability.annotation.occurrence":
        dashboard_uid = attributes.get("grafana_dashboard_uid", "")
        if not dashboard_uid or dashboard_uid == "none":
            raise GrafanaAcquisitionError("Grafana annotation has no exact configuration origin")
        panel_id = attributes.get("grafana_panel_id", "none")
        panel_key = (
            GrafanaContextNodeKindV1.PANEL.value,
            f"{dashboard_uid}:{panel_id}",
        )
        key = (
            panel_key
            if panel_id != "none" and panel_key in nodes
            else (GrafanaContextNodeKindV1.DASHBOARD.value, dashboard_uid)
        )
    else:
        raise GrafanaAcquisitionError("Evidence is not a supported Grafana occurrence")
    origin = nodes.get(key)
    if origin is None:
        raise GrafanaAcquisitionError("Grafana Evidence origin is not current")
    return origin


def _safe_runbook_url(value: str) -> str | None:
    if (
        value != value.strip()
        or len(value) > 8192
        or any(ord(character) < 32 for character in value)
    ):
        return None
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        return None
    return value
