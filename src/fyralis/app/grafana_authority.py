from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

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

if TYPE_CHECKING:
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_machine_runtime import GrafanaSourceOnboardingRuntimeConfigV1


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


def load_current_grafana_configuration_v1(
    configuration: GrafanaSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> GrafanaInstallationConfigV1 | None:
    """Load the current protected reviewed pair, never a predecessor floor artifact."""
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionStateV1,
        SourceSecretReferenceV1,
    )
    from fyralis.connectors import EnvironmentSecretReferenceV1

    generation = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    lifecycle = store.load(
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    selected = (
        configuration
        if generation == configuration.installation_generation
        else (
            configuration.model_copy(
                update={
                    "installation_generation": generation,
                    "artifact_directory": configuration.artifact_directory
                    / f"generation-{generation}",
                }
            )
        )
    )
    _, approved_path, enabled_path, _ = selected.artifact_paths()

    def read(path: Path) -> GrafanaInstallationConfigV1 | None:
        if not path.exists():
            return None
        if (
            not path.is_absolute()
            or path.is_symlink()
            or not path.is_file()
            or path.stat().st_mode & 0o077
            or path.stat().st_size > 1_048_576
        ):
            raise PermissionError("Grafana reviewed artifact is not protected")
        try:
            return GrafanaInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
        except (OSError, ValueError) as error:
            raise PermissionError("Grafana reviewed artifact is malformed") from error

    artifact, approved = read(enabled_path), read(approved_path)
    target = configuration.target()
    secret = SourceSecretReferenceV1(
        secret_id=(
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
    )
    if (
        artifact is None
        or approved is None
        or approved.enabled
        or not artifact.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
        or artifact.tenant_id != tenant_id
        or artifact.source_instance_id != configuration.source_instance_id
        or artifact.connector_installation_id != configuration.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.credential_reference
        != EnvironmentSecretReferenceV1(variable_name=configuration.credential_variable_name)
        or artifact.webhook.signing_secret_reference
        != EnvironmentSecretReferenceV1(
            variable_name=configuration.webhook_signing_secret_variable_name
        )
        or lifecycle.snapshot.secret_reference != secret
        or lifecycle.snapshot.authority_reference != f"org:{artifact.expected_organization_id}"
        or set(lifecycle.snapshot.selected_scope_ids)
        != {
            *(f"folder:{v}" for v in artifact.selected_folder_uids),
            *(f"dashboard:{v}" for v in artifact.selected_dashboard_uids),
            *(f"alert:{v}" for v in artifact.selected_alert_rule_uids),
        }
    ):
        raise PermissionError(
            "Grafana activation differs from current reviewed authority; reconnect and review"
        )
    return artifact
