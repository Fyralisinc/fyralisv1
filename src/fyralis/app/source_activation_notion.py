"""Bind one reviewed Notion OAuth resource scope to governed acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from fyralis.app.notion_configuration import (
    NotionInstallationConfiguration,
    notion_configuration_scope_ids_v1,
)
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
)
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import durable_cycle_complete_probe_v1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionAcquisitionError,
    NotionGovernedAcquisitionWorker,
    NotionInstallationAuthorityV1,
    NotionProviderFreeAcquisitionConfigV1,
    NotionResourceClientV1,
    NotionRuntimeCredentialV1,
    notion_acquisition_installation_v1,
    notion_selected_page_resources_v1,
)
from fyralis.connectors.notion.governed import (
    NotionGovernedResourceClient,
    NotionRawCustody,
)
from fyralis.connectors.notion.managed_acquisition import (
    ManagedNotionResourceClientV2,
    managed_notion_acquisition_installation_v2,
    managed_notion_selected_resources_v2,
)
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    PostgresAcquisitionState,
    RawBroker,
)

LoadNotionConfigurationV1 = Callable[[], NotionInstallationConfiguration | None]
LoadNotionLifecycleV1 = Callable[
    [NotionInstallationConfiguration], SourceConnectionLifecycleV1 | None
]
ResolveNotionCredentialV1 = Callable[[], SourceRuntimeCredentialV1]


class RecordNotionIngestionAuthorizationV1(Protocol):
    def __call__(
        self,
        *,
        configuration: NotionInstallationConfiguration,
        authority: NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2,
        observed_at: datetime,
    ) -> None: ...


@dataclass
class NotionNativeAcquisitionRunnerV1:
    """Report initial sync only after every recursively discovered resource completed."""

    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    worker: NotionGovernedAcquisitionWorker
    now: Callable[[], datetime]
    _initial_backfill_reported: bool = field(default=False, init=False, repr=False)

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        observed_at = self.now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Notion activation clock must be timezone-aware")
        self.worker.process_one(now=observed_at)
        if self._initial_backfill_reported:
            on_initial_backfill_complete()
            return
        resources = self.state.registered_resources(self.installation)
        if resources and all(
            durable_cycle_complete_probe_v1(self.state, self.installation, resource)()
            for resource in resources
        ):
            on_initial_backfill_complete()
            self._initial_backfill_reported = True


class NotionActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        authorities: PostgresNotionInstallationAuthorityStore,
        record_ingestion_authorization: RecordNotionIngestionAuthorizationV1 | None = None,
        load_enabled: LoadNotionConfigurationV1,
        load_lifecycle: LoadNotionLifecycleV1,
        resolve_credential: ResolveNotionCredentialV1,
        refresh_credential: ResolveNotionCredentialV1 | None = None,
        credential_reference: str,
        objects: NotionRawCustody,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        provider_free_base_url: str | None = None,
    ) -> None:
        if not credential_reference.startswith("secret://") or not owner_id.strip():
            raise ValueError("Notion activation runtime authority is malformed")
        self._state = state
        self._authorities = authorities
        self._record_ingestion_authorization = record_ingestion_authorization
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._refresh_credential = refresh_credential or resolve_credential
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._now = now
        self._provider_free_base_url = provider_free_base_url
        self._generation_key: tuple[str, int] | None = None
        self._runner: NotionNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        artifact = self._load_enabled()
        if artifact is None:
            return ()
        if not artifact.enabled:
            raise NotionAcquisitionError("Notion activation artifact is disabled")
        lifecycle = self._load_lifecycle(artifact)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if (
            snapshot.connector_installation_id != artifact.connector_installation_id
            or snapshot.installation_generation != artifact.installation_generation
            or snapshot.authority_reference != artifact.expected_workspace_identity
            or frozenset(snapshot.selected_scope_ids)
            != frozenset(notion_configuration_scope_ids_v1(artifact))
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise NotionAcquisitionError(
                "Notion activation artifact does not match reviewed lifecycle authority"
            )
        key = (artifact.connector_installation_id, artifact.installation_generation)
        if self._generation_key != key:
            self._runner = self._build_runner(artifact)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, artifact: NotionInstallationConfiguration
    ) -> NotionNativeAcquisitionRunnerV1:
        observed_at = self._now()
        authority: NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2
        if isinstance(artifact, ManagedNotionInstallationConfigV2):
            authority = managed_notion_authority_v2(artifact)
            installation = managed_notion_acquisition_installation_v2(
                authority,
                authority_digest=notion_authority_digest_v1(authority),
                credential_reference=self._credential_reference,
            )
            resources = managed_notion_selected_resources_v2(installation, authority)
        else:
            if not artifact.selected_pages:
                raise NotionAcquisitionError(
                    "Notion activation requires persisted per-page access authority"
                )
            authority = NotionInstallationAuthorityV1(
                enabled=True,
                tenant_id=artifact.tenant_id,
                source_instance_id=artifact.source_instance_id,
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=artifact.installation_generation,
                workspace_id=artifact.expected_workspace_identity,
                selected_pages=artifact.selected_pages,
            )
            installation = notion_acquisition_installation_v1(
                authority,
                authority_digest=notion_authority_digest_v1(authority),
                credential_reference=self._credential_reference,
            )
            resources = notion_selected_page_resources_v1(installation, authority=authority)
        self._state.register_installation(installation, now=observed_at)
        self._authorities.record(authority, recorded_at=observed_at)
        if self._record_ingestion_authorization is None:
            raise NotionAcquisitionError(
                "Notion ingestion service authorization issuer is not configured"
            )
        self._record_ingestion_authorization(
            configuration=artifact, authority=authority, observed_at=observed_at
        )
        for proposed in resources:
            if (
                self._state.registered_resource(
                    installation, resource_id=proposed.resource_id, lane=proposed.lane
                )
                is None
            ):
                self._state.register_resource(proposed, now=observed_at)

        def require_current_configuration() -> None:
            if self._load_enabled() != artifact:
                raise NotionAcquisitionError(
                    "Notion activation generation changed during acquisition"
                )

        credential = NotionRuntimeCredentialV1(secret=self._resolve_credential().secret)
        client: NotionGovernedResourceClient
        if isinstance(artifact, ManagedNotionInstallationConfigV2):
            assert isinstance(authority, ManagedNotionAuthorityV2)
            managed_authority = authority

            def current_managed_authority() -> ManagedNotionAuthorityV2:
                require_current_configuration()
                return managed_authority

            client = ManagedNotionResourceClientV2(
                artifact.model_copy(
                    update={"base_url": self._provider_free_base_url or artifact.base_url}
                ),
                credential,
                current_authority=current_managed_authority,
                credential_refresh=self._refresh_credential,
            )
        else:
            assert isinstance(authority, NotionInstallationAuthorityV1)
            page_authority = authority

            def current_page_authority() -> NotionInstallationAuthorityV1:
                require_current_configuration()
                return page_authority

            client = NotionResourceClientV1(
                NotionProviderFreeAcquisitionConfigV1(
                    authority=page_authority,
                    expected_bot_id=artifact.authorized_bot_id,
                    base_url=self._provider_free_base_url or "https://api.notion.com",
                    notion_version=artifact.notion_version,
                    http_limits=artifact.http_limits,
                    page_size=artifact.limits.page_size,
                    max_pages_per_resource=artifact.limits.max_pages,
                    max_depth=artifact.limits.max_depth,
                ),
                credential,
                current_authority=current_page_authority,
                credential_refresh=self._refresh_credential,
            )
        worker = NotionGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=client,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return NotionNativeAcquisitionRunnerV1(
            state=self._state,
            installation=installation,
            worker=worker,
            now=self._now,
        )


__all__ = ["NotionActivationBindingProviderV1", "NotionNativeAcquisitionRunnerV1"]
