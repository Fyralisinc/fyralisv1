"""Bind reviewed public Slack OAuth scope to governed native acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    slack_authority_digest_v1,
)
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
from fyralis.connectors.runtime import PostgresAcquisitionState, RawBroker
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackGovernedAcquisitionWorker,
    SlackInstallationAuthorityV1,
    SlackInstallationConfigV1,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    SlackRuntimeCredentialV1,
    SlackTrustedChannelV1,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
)
from fyralis.connectors.slack.governed import SlackRawCustody
from fyralis.foundation import AccessLabel

LoadSlackConfigurationV1 = Callable[[], SlackInstallationConfigV1 | None]
LoadSlackLifecycleV1 = Callable[
    [SlackInstallationConfigV1], SourceConnectionLifecycleV1 | None
]
ResolveSlackCredentialV1 = Callable[[], SourceRuntimeCredentialV1]


class SlackActivationBindingProviderV1:
    """Keep one exact public-channel Slack generation durably bound to acquisition."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        authorities: PostgresSlackInstallationAuthorityStore,
        load_enabled: LoadSlackConfigurationV1,
        load_lifecycle: LoadSlackLifecycleV1,
        resolve_credential: ResolveSlackCredentialV1,
        credential_reference: str,
        objects: SlackRawCustody,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        provider_free_base_url: str | None = None,
    ) -> None:
        if not credential_reference.startswith("secret://") or not owner_id.strip():
            raise ValueError("Slack activation runtime authority is malformed")
        self._state = state
        self._authorities = authorities
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._now = now
        self._provider_free_base_url = provider_free_base_url
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        artifact = self._load_enabled()
        if artifact is None:
            return ()
        if not artifact.enabled:
            raise SlackAcquisitionError("Slack activation artifact is disabled")
        lifecycle = self._load_lifecycle(artifact)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if (
            snapshot.connector_installation_id != artifact.connector_installation_id
            or snapshot.installation_generation != artifact.installation_generation
            or snapshot.authority_reference != artifact.expected_workspace_id
            or frozenset(snapshot.selected_scope_ids) != artifact.allowed_channel_ids
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise SlackAcquisitionError(
                "Slack activation artifact does not match reviewed lifecycle authority"
            )
        key = (artifact.connector_installation_id, artifact.installation_generation)
        if self._generation_key != key:
            self._runner = self._build_runner(artifact)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, artifact: SlackInstallationConfigV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        if artifact.conversation_kinds != frozenset({"public_channel"}):
            raise SlackAcquisitionError(
                "Slack private and direct-message activation requires explicit access labels"
            )
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Slack activation clock must be timezone-aware")
        timestamp = Decimal(artifact.oldest_timestamp)
        seconds = int(timestamp)
        history_start = datetime.fromtimestamp(seconds, tz=UTC) + timedelta(
            microseconds=int((timestamp - seconds) * 1_000_000)
        )
        if history_start >= observed_at:
            raise SlackAcquisitionError("Slack approved history start must precede activation")
        authority = SlackInstallationAuthorityV1(
            enabled=True,
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            workspace_id=artifact.expected_workspace_id,
            approved_history_start=history_start,
            public_channels=tuple(
                SlackTrustedChannelV1(
                    channel_id=channel_id,
                    display_name=channel_id,
                    access=AccessLabel(tenant_id=artifact.tenant_id),
                )
                for channel_id in sorted(artifact.allowed_channel_ids)
            ),
        )
        digest = slack_authority_digest_v1(authority)
        installation = slack_acquisition_installation_v1(
            authority,
            authority_digest=digest,
            credential_reference=self._credential_reference,
        )
        self._state.register_installation(installation, now=observed_at)
        self._authorities.record(authority, recorded_at=observed_at)
        backfills = []
        for proposed in slack_initial_public_resources_v1(
            installation, authority=authority, as_of=observed_at
        ):
            existing = self._state.registered_resource(
                installation, resource_id=proposed.resource_id, lane=proposed.lane
            )
            resource = proposed
            if existing is None:
                self._state.register_resource(proposed, now=observed_at)
            else:
                resource = existing
            backfills.append(resource)

        def current_authority() -> SlackInstallationAuthorityV1:
            if self._load_enabled() != artifact:
                raise SlackAcquisitionError(
                    "Slack activation generation changed during acquisition"
                )
            return authority

        credential = self._resolve_credential()
        client = SlackResourceClientV1(
            SlackProviderFreeAcquisitionConfigV1(
                authority=authority,
                base_url=self._provider_free_base_url or "https://slack.com",
                http_limits=artifact.http_limits,
                page_size=artifact.limits.page_size,
                max_pages=artifact.limits.max_pages_per_resource,
            ),
            SlackRuntimeCredentialV1(secret=credential.secret),
            current_authority=current_authority,
            credential_refresh=self._resolve_credential,
        )
        worker = SlackGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=client,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            tuple(
                durable_cycle_complete_probe_v1(self._state, installation, resource)
                for resource in backfills
            ),
            now=self._now,
        )


__all__ = ["SlackActivationBindingProviderV1"]
