from __future__ import annotations

from typing import Any, Literal

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.connectors import (
    GrafanaInstallationConfigV1,
    GrafanaLifecycleResourceKindV1,
    GrafanaLifecycleStateV1,
    grafana_authority_digest_v1,
)
from fyralis.foundation import Clock
from fyralis.ingestion import AdaptedEvidenceCommandV1


class GrafanaAuthorizationProjectorV1:
    """Project one accepted Grafana occurrence into current fail-closed authority heads."""

    def __init__(self, connect: Any, *, clock: Clock) -> None:
        self._authorization = AuthorizationCoordinator(connect, clock=clock)

    def apply(
        self,
        configuration: GrafanaInstallationConfigV1,
        adapted: AdaptedEvidenceCommandV1,
        *,
        authority_version: int,
    ) -> None:
        config = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        command = AdaptedEvidenceCommandV1.model_validate(
            adapted.model_dump(mode="python"), strict=True
        )
        if authority_version < 1:
            raise ValueError("Grafana authority version must be positive")
        candidate = command.candidate
        claim = command.primary_object_claim
        if (
            candidate.tenant_id != config.tenant_id
            or candidate.source_instance_id != config.source_instance_id
            or not command.custody_fence_compartments
            or not all(
                value.startswith("grafana-pending-authorization:")
                for value in command.custody_fence_compartments
            )
        ):
            raise ValueError("Grafana authorization input differs from accepted custody")
        attributes = dict(candidate.attributes)
        if attributes.get(
            "source_primary_reference_value"
        ) != claim.reference_value or attributes.get("grafana_organization_id") != str(
            config.expected_organization_id
        ):
            raise ValueError("Grafana authorization primary claim is inconsistent")

        access_state, compartments = self._current_audience(config, attributes)
        expected_fence = frozenset(
            {f"grafana-pending-authorization:{grafana_authority_digest_v1(config)}"}
        )
        if access_state == "allowed" and command.custody_fence_compartments != expected_fence:
            access_state = "revoked"
            compartments = frozenset()
        if not config.enabled:
            access_state = "revoked"
            compartments = frozenset()
        self._authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                installation_generation=config.installation_generation,
                authority_version=authority_version,
                active=config.enabled,
            )
        )
        self._authorization.record_scope_access_batch(
            (
                ScopeAuthorizationV1(
                    tenant_id=config.tenant_id,
                    source_instance_id=config.source_instance_id,
                    scope_kind="installation",
                    reference_namespace="connector.installation.id",
                    reference_value=config.connector_installation_id,
                    authority_version=authority_version,
                    access_state="allowed" if config.enabled else "revoked",
                    required_compartments=frozenset(),
                ),
                ScopeAuthorizationV1(
                    tenant_id=config.tenant_id,
                    source_instance_id=config.source_instance_id,
                    scope_kind="primary",
                    reference_namespace=claim.reference_namespace,
                    reference_value=claim.reference_value,
                    authority_version=authority_version,
                    access_state=access_state,
                    required_compartments=compartments,
                ),
                ScopeAuthorizationV1(
                    tenant_id=config.tenant_id,
                    source_instance_id=config.source_instance_id,
                    scope_kind="item",
                    reference_namespace="source.item.key",
                    reference_value=candidate.source_item_key,
                    authority_version=authority_version,
                    access_state=access_state,
                    required_compartments=frozenset(),
                ),
            )
        )
        self._authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                authority_version=authority_version,
                lifecycle_state="active",
            )
        )
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                source_item_key=candidate.source_item_key,
                authority_version=authority_version,
                lifecycle_state="active",
            )
        )

    def apply_deleted_annotation(
        self,
        configuration: GrafanaInstallationConfigV1,
        adapted: AdaptedEvidenceCommandV1,
        lifecycle: GrafanaLifecycleStateV1,
        *,
        authority_version: int,
    ) -> None:
        config = GrafanaInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        command = AdaptedEvidenceCommandV1.model_validate(
            adapted.model_dump(mode="python"), strict=True
        )
        state = GrafanaLifecycleStateV1.model_validate(
            lifecycle.model_dump(mode="python"), strict=True
        )
        attributes = dict(command.candidate.attributes)
        if (
            authority_version < 1
            or state.tenant_id != config.tenant_id
            or state.source_instance_id != config.source_instance_id
            or state.connector_installation_id != config.connector_installation_id
            or state.installation_generation != config.installation_generation
            or state.resource_kind is not GrafanaLifecycleResourceKindV1.ANNOTATION
            or state.lifecycle_state != "deleted"
            or state.resource_id != attributes.get("grafana_annotation_id")
            or command.candidate.source_item_key
            != f"grafana:annotation:{attributes.get('grafana_occurrence_id')}"
        ):
            raise ValueError("Grafana deleted annotation differs from accepted Evidence")
        self._authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                reference_namespace=command.primary_object_claim.reference_namespace,
                reference_value=command.primary_object_claim.reference_value,
                authority_version=authority_version,
                lifecycle_state="removed",
            )
        )
        self._authorization.record_item_lifecycle(
            ItemLifecycleAuthorizationV1(
                tenant_id=config.tenant_id,
                source_instance_id=config.source_instance_id,
                source_item_key=command.candidate.source_item_key,
                authority_version=authority_version,
                lifecycle_state="deleted",
            )
        )

    @staticmethod
    def _current_audience(
        configuration: GrafanaInstallationConfigV1,
        attributes: dict[str, str],
    ) -> tuple[Literal["allowed", "revoked", "unknown"], frozenset[str]]:
        signal_type = attributes.get("native_signal_type")
        if signal_type == "observability.alert.occurrence":
            kind = "alert_rule"
            uid = attributes.get("grafana_rule_uid")
            selected = configuration.selected_alert_rule_uids
        elif signal_type == "observability.annotation.occurrence":
            uid = attributes.get("grafana_dashboard_uid")
            if uid == "none":
                audience = configuration.organization_annotation_required_compartments
                return ("unknown", frozenset()) if audience is None else ("allowed", audience)
            kind = "dashboard"
            selected = configuration.selected_dashboard_uids
        else:
            raise ValueError("Grafana authorization signal type is unsupported")
        if uid is None or uid not in selected:
            return "revoked", frozenset()
        audience = next(
            (
                item.required_compartments
                for item in configuration.resource_audiences
                if item.resource_kind == kind and item.resource_uid == uid
            ),
            None,
        )
        return ("unknown", frozenset()) if audience is None else ("allowed", audience)
