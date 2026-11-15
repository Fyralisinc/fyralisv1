"""Bind one reviewed Jira Cloud onboarding generation to governed acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from fyralis.app.jira_installation_authority import jira_authority_digest_v1
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.jira import (
    JiraAcquisitionError,
    JiraAcquisitionLimitsV1,
    JiraAuthModeV1,
    JiraCloudTrialInstallationConfigV1,
    JiraGovernedAcquisitionWorker,
    JiraInstallationConfigV1,
    JiraResourceClientV1,
    JiraRuntimeCredentialV1,
    JiraSecretReferenceV1,
    jira_acquisition_installation_v1,
    jira_project_resource_v1,
)
from fyralis.connectors.jira.governed import JiraRawCustody, _comment_resource_ids
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    PostgresAcquisitionState,
    RawBroker,
)
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
)

LoadJiraConfigurationV1 = Callable[[], JiraCloudTrialInstallationConfigV1 | None]
LoadJiraLifecycleV1 = Callable[
    [JiraCloudTrialInstallationConfigV1], SourceConnectionLifecycleV1 | None
]
ResolveJiraCredentialV1 = Callable[[], SourceRuntimeCredentialV1]
RecordJiraAuthorityV1 = Callable[[TrustedJiraAuthorityV1, datetime], None]


class JiraActivationBindingProviderV1:
    """Keep an exact Jira generation bound to durable backfill and live resources."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadJiraConfigurationV1,
        load_lifecycle: LoadJiraLifecycleV1,
        resolve_credential: ResolveJiraCredentialV1,
        record_authority: RecordJiraAuthorityV1,
        refresh_credential: ResolveJiraCredentialV1 | None = None,
        credential_reference: JiraSecretReferenceV1,
        objects: JiraRawCustody,
        broker: RawBroker,
        backfill_start: datetime,
        backfill_end: datetime,
        owner_id: str,
        limits: JiraAcquisitionLimitsV1 | None = None,
        provider_free_base_url: str | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if (
            backfill_start.tzinfo is None
            or backfill_start.utcoffset() is None
            or backfill_end.tzinfo is None
            or backfill_end.utcoffset() is None
            or backfill_start >= backfill_end
        ):
            raise ValueError("Jira activation requires an ordered aware backfill window")
        if not owner_id.strip():
            raise ValueError("Jira activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._refresh_credential = refresh_credential or resolve_credential
        self._record_authority = record_authority
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._backfill_start = backfill_start
        self._backfill_end = backfill_end
        self._owner_id = owner_id
        self._limits = limits or JiraAcquisitionLimitsV1()
        self._provider_free_base_url = provider_free_base_url
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        artifact = self._load_enabled()
        if artifact is None:
            return ()
        if not artifact.enabled:
            raise JiraAcquisitionError("Jira activation artifact is disabled")
        lifecycle = self._load_lifecycle(artifact)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            return ()
        if (
            snapshot.connector_installation_id != artifact.connector_installation_id
            or snapshot.installation_generation != artifact.installation_generation
            or snapshot.authority_reference != artifact.expected_account_id
            or frozenset(snapshot.selected_scope_ids) != artifact.allowed_project_ids
        ):
            raise JiraAcquisitionError(
                "Jira activation artifact does not match reviewed lifecycle authority"
            )
        key = (artifact.connector_installation_id, artifact.installation_generation)
        if self._generation_key != key:
            self._runner = self._build_runner(artifact)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, artifact: JiraCloudTrialInstallationConfigV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Jira activation clock must be timezone-aware")
        if self._backfill_end > observed_at:
            raise ValueError("Jira activation backfill cannot end in the future")
        authority = jira_activation_authority_v1(artifact)
        configuration = JiraInstallationConfigV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            enabled=True,
            base_url=self._provider_free_base_url or "https://api.atlassian.com",
            cloud_id=artifact.cloud_id,
            auth_mode=JiraAuthModeV1.OAUTH_BEARER,
            credential_reference=self._credential_reference,
            allowed_project_ids=artifact.allowed_project_ids,
            limits=self._limits,
        )
        configuration.validate_backfill_start(self._backfill_start, now=self._backfill_end)
        installation = jira_acquisition_installation_v1(
            configuration, authority_digest=jira_authority_digest_v1(authority)
        )
        self._state.register_installation(installation, now=observed_at)
        self._record_authority(authority, observed_at)
        backfills = []
        for project_id in sorted(configuration.allowed_project_ids):
            for proposed in (
                jira_project_resource_v1(
                    installation,
                    project_id=project_id,
                    lane=AcquisitionLaneV1.BACKFILL,
                    range_start=self._backfill_start,
                    range_end=self._backfill_end,
                ),
                jira_project_resource_v1(
                    installation,
                    project_id=project_id,
                    lane=AcquisitionLaneV1.LIVE,
                ),
            ):
                existing = self._state.registered_resource(
                    installation,
                    resource_id=proposed.resource_id,
                    lane=proposed.lane,
                )
                resource = proposed
                if existing is None:
                    self._state.register_resource(proposed, now=observed_at)
                else:
                    resource = existing
                if resource.lane is AcquisitionLaneV1.BACKFILL:
                    backfills.append(resource)

        # Existing backfill children are already governed known issue identities. Restore their
        # live counterpart natively without a history scan or altering any backfill cursor/range.
        windows = {
            resource.resource_id: (resource.range_start, resource.range_end)
            for resource in backfills
        }
        for child in self._state.registered_resources(installation):
            if child.lane is not AcquisitionLaneV1.BACKFILL or "/issue/" not in child.resource_id:
                continue
            project, _issue = _comment_resource_ids(child.resource_id)
            if project not in configuration.allowed_project_ids or windows.get(
                f"project/{project}"
            ) != (child.range_start, child.range_end):
                raise JiraAcquisitionError(
                    "Jira known child does not match its persisted reviewed backfill range"
                )
            self._state.register_resource(
                child.model_copy(
                    update={"lane": AcquisitionLaneV1.LIVE, "range_start": None, "range_end": None}
                ),
                now=observed_at,
            )

        def initial_backfill_complete() -> bool:
            return all(
                durable_cycle_complete_probe_v1(self._state, installation, resource)()
                for resource in self._state.registered_resources(installation)
                if resource.lane is AcquisitionLaneV1.BACKFILL
            )

        def current_configuration() -> JiraInstallationConfigV1:
            current = self._load_enabled()
            if current != artifact:
                raise JiraAcquisitionError("Jira activation generation changed during acquisition")
            return configuration

        initial = self._resolve_credential()
        worker = JiraGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=JiraResourceClientV1(
                configuration,
                JiraRuntimeCredentialV1(secret=initial.secret),
                credential_refresh=self._refresh_credential,
                current_configuration=current_configuration,
                live_updated_since={
                    resource.resource_id.removeprefix("project/"): resource.range_end
                    for resource in backfills
                    if resource.range_end is not None
                },
            ),
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            (initial_backfill_complete,),
            now=self._now,
        )


def jira_activation_authority_v1(
    artifact: JiraCloudTrialInstallationConfigV1,
) -> TrustedJiraAuthorityV1:
    """Derive ingestion-service scope from the explicitly approved project selection.

    These project compartments are not employee ACL discovery or company-wide access proof.
    Explicit component/trial authority APIs retain their caller-supplied access labels.
    """
    if not artifact.enabled:
        raise JiraAcquisitionError("Jira typed authority requires an enabled activation artifact")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            source_type="jira",
            active=True,
        ),
        allowed_project_ids=artifact.allowed_project_ids,
        accepted_project_access=tuple(
            TrustedJiraProjectAccessV1(
                project_id=project,
                access=AccessLabel(
                    tenant_id=artifact.tenant_id,
                    required_compartments=frozenset({f"jira.project:{project}"}),
                ),
            )
            for project in sorted(artifact.allowed_project_ids)
        ),
        native_signal_type=None,
    )


__all__ = ["JiraActivationBindingProviderV1", "jira_activation_authority_v1"]
