"""Bind reviewed public Slack OAuth scope to governed native acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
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
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
    RawBroker,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackGovernedAcquisitionWorker,
    SlackInstallationAuthorityV1,
    SlackInstallationConfigV1,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    SlackRuntimeCredentialV1,
    slack_acquisition_installation_v1,
    slack_incremental_public_resources_v1,
    slack_initial_public_resources_v1,
    slack_restricted_resources_v1,
)
from fyralis.connectors.slack.governed import SlackRawCustody

LoadSlackConfigurationV1 = Callable[[], SlackInstallationConfigV1 | None]
LoadSlackLifecycleV1 = Callable[[SlackInstallationConfigV1], SourceConnectionLifecycleV1 | None]
ResolveSlackCredentialV1 = Callable[[], SourceRuntimeCredentialV1]


def slack_installation_authority_v1(
    artifact: SlackInstallationConfigV1,
) -> SlackInstallationAuthorityV1:
    """Derive the exact reviewed authority shared by poll and event ingestion."""

    if not artifact.enabled or not artifact.selected_conversations:
        raise SlackAcquisitionError("Slack activation requires enabled reviewed authority")
    timestamp = Decimal(artifact.oldest_timestamp)
    seconds = int(timestamp)
    history_start = datetime.fromtimestamp(seconds, tz=UTC) + timedelta(
        microseconds=int((timestamp - seconds) * 1_000_000)
    )
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id=artifact.tenant_id,
        source_instance_id=artifact.source_instance_id,
        connector_installation_id=artifact.connector_installation_id,
        installation_generation=artifact.installation_generation,
        workspace_id=artifact.expected_workspace_id,
        authorized_user_id=artifact.authorized_user_id,
        approved_history_start=history_start,
        public_channels=tuple(
            item
            for item in artifact.selected_conversations
            if item.conversation_kind == "public_channel"
        ),
        restricted_conversations=tuple(
            item
            for item in artifact.selected_conversations
            if item.conversation_kind != "public_channel"
        ),
    )


@dataclass
class SlackNativeAcquisitionRunnerV1:
    """Finish a bounded snapshot, then register non-overlapping polling windows."""

    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    authority: SlackInstallationAuthorityV1
    worker: SlackGovernedAcquisitionWorker
    initial_range_end: datetime
    now: Callable[[], datetime]
    poll_interval: timedelta = timedelta(minutes=5)
    _completed_cycles: dict[tuple[str, AcquisitionLaneV1], int] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        if self.poll_interval <= timedelta():
            raise ValueError("Slack live poll interval must be positive")

    def process_once(self, *, on_initial_backfill_complete: Callable[[], None]) -> None:
        installation = self.installation
        observed_at = self.now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Slack activation clock must be timezone-aware")
        self.worker.process_one(now=observed_at)
        resources = self.state.registered_resources(installation)
        cursors = {
            (item.resource_id, item.lane): item
            for item in self.state.registered_resource_cursors(installation)
        }

        def complete(resource: AcquisitionResourceV1) -> bool:
            key = (resource.resource_id, resource.lane)
            cursor = cursors.get(key)
            if cursor is None:
                self._completed_cycles.pop(key, None)
                return False
            if cursor.cycle_complete and self._completed_cycles.get(key) == cursor.cursor_version:
                return True
            self._completed_cycles.pop(key, None)
            proven = durable_cycle_complete_probe_v1(self.state, installation, resource)()
            if proven and cursor.cycle_complete:
                self._completed_cycles[key] = cursor.cursor_version
            return proven

        initial = tuple(
            item
            for item in resources
            if item.range_end is not None and item.range_end <= self.initial_range_end
        )
        if initial and all(complete(item) for item in initial):
            on_initial_backfill_complete()
        if not resources or not all(complete(item) for item in resources):
            return
        completed_ends = [item.range_end for item in resources if item.range_end is not None]
        if not completed_ends:
            return
        latest_end = max(completed_ends)
        if observed_at < latest_end + self.poll_interval:
            return
        for resource in slack_incremental_public_resources_v1(
            installation,
            authority=self.authority,
            range_start=latest_end,
            range_end=observed_at,
        ):
            if (
                self.state.registered_resource(
                    installation,
                    resource_id=resource.resource_id,
                    lane=resource.lane,
                )
                is None
            ):
                self.state.register_resource(resource, now=observed_at)
        if self.authority.restricted_conversations:
            for resource in slack_restricted_resources_v1(
                installation,
                authority=self.authority,
                range_start=latest_end,
                range_end=observed_at,
            ):
                if (
                    self.state.registered_resource(
                        installation,
                        resource_id=resource.resource_id,
                        lane=resource.lane,
                    )
                    is None
                ):
                    self.state.register_resource(resource, now=observed_at)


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
        refresh_credential: ResolveSlackCredentialV1 | None = None,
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
        self._refresh_credential = refresh_credential or resolve_credential
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._now = now
        self._provider_free_base_url = provider_free_base_url
        self._generation_key: tuple[str, int] | None = None
        self._runner: SlackNativeAcquisitionRunnerV1 | None = None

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

    def _build_runner(self, artifact: SlackInstallationConfigV1) -> SlackNativeAcquisitionRunnerV1:
        if not artifact.selected_conversations:
            raise SlackAcquisitionError(
                "Slack activation requires persisted per-conversation access authority"
            )
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Slack activation clock must be timezone-aware")
        authority = slack_installation_authority_v1(artifact)
        if authority.approved_history_start >= observed_at:
            raise SlackAcquisitionError("Slack approved history start must precede activation")
        digest = slack_authority_digest_v1(authority)
        installation = slack_acquisition_installation_v1(
            authority,
            authority_digest=digest,
            credential_reference=self._credential_reference,
        )
        self._state.register_installation(installation, now=observed_at)
        self._authorities.record(authority, recorded_at=observed_at)
        for proposed in slack_initial_public_resources_v1(
            installation, authority=authority, as_of=observed_at
        ):
            existing = self._state.registered_resource(
                installation, resource_id=proposed.resource_id, lane=proposed.lane
            )
            if existing is None:
                self._state.register_resource(proposed, now=observed_at)
        if authority.restricted_conversations:
            for proposed in slack_restricted_resources_v1(
                installation,
                authority=authority,
                range_start=authority.approved_history_start,
                range_end=observed_at,
            ):
                existing = self._state.registered_resource(
                    installation, resource_id=proposed.resource_id, lane=proposed.lane
                )
                if existing is None:
                    self._state.register_resource(proposed, now=observed_at)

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
            credential_refresh=self._refresh_credential,
        )
        worker = SlackGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=client,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return SlackNativeAcquisitionRunnerV1(
            state=self._state,
            installation=installation,
            authority=authority,
            worker=worker,
            initial_range_end=observed_at,
            now=self._now,
        )


__all__ = ["SlackActivationBindingProviderV1", "SlackNativeAcquisitionRunnerV1"]
