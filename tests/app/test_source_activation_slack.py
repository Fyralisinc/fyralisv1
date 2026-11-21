from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_slack import (
    SlackActivationBindingProviderV1,
    SlackNativeAcquisitionRunnerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.connectors.slack import (
    SlackAcquisitionError,
    SlackInstallationAuthorityV1,
    SlackInstallationConfigV1,
    SlackTrialLimitsV1,
    SlackTrustedChannelV1,
)
from fyralis.connectors.slack.types import SlackConversationKind
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 11, 8, tzinfo=UTC)


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        self.installations.append(installation)

    def registered_resource(
        self,
        _installation: AcquisitionInstallationV1,
        *,
        resource_id: str,
        lane: object,
    ) -> AcquisitionResourceV1 | None:
        return next(
            (
                item
                for item in self.resources
                if item.resource_id == resource_id and item.lane is lane
            ),
            None,
        )

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        self.resources.append(resource)

    def completed_cycle_attempts(
        self,
        _installation: AcquisitionInstallationV1,
        _resource: AcquisitionResourceV1,
    ) -> tuple[object, ...]:
        return (object(),)

    def registered_resources(
        self, _installation: AcquisitionInstallationV1
    ) -> tuple[AcquisitionResourceV1, ...]:
        return tuple(self.resources)


class Authorities:
    def __init__(self) -> None:
        self.values: list[SlackInstallationAuthorityV1] = []

    def record(self, authority: SlackInstallationAuthorityV1, *, recorded_at: datetime) -> None:
        assert recorded_at == NOW
        self.values.append(authority)


def _artifact(
    *,
    enabled: bool = True,
    conversation_kinds: frozenset[SlackConversationKind] = frozenset({"public_channel"}),
) -> SlackInstallationConfigV1:
    restricted = "private_channel" in conversation_kinds
    selected = (
        SlackTrustedChannelV1(
            channel_id="C-ONE",
            display_name="#one",
            access=AccessLabel(tenant_id="tenant-a"),
        ),
        SlackTrustedChannelV1(
            channel_id="C-TWO",
            display_name="#two",
            conversation_kind="private_channel" if restricted else "public_channel",
            access=AccessLabel(
                tenant_id="tenant-a",
                required_compartments=(
                    frozenset({"team:private"}) if restricted else frozenset()
                ),
            ),
        ),
    )
    return SlackInstallationConfigV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("trial-slack-T-ACME"),
        connector_installation_id="trial-slack-T-ACME",
        installation_generation=3,
        enabled=enabled,
        base_url="https://slack.com",
        expected_workspace_id="T-ACME",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="SLACK_OAUTH_BUNDLE"
        ),
        allowed_channel_ids=frozenset({"C-ONE", "C-TWO"}),
        authorized_user_id="U-ADMIN",
        selected_conversations=selected,
        conversation_kinds=conversation_kinds,
        oldest_timestamp="1735689600.000000",
        http_limits=SourceHttpLimitsV1(),
        limits=SlackTrialLimitsV1(),
    )


def _lifecycle() -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="trial-slack-T-ACME",
        installation_generation=3,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://slack/a"),
    )
    value.record_authority_verified(
        installation_generation=3, authority_reference="T-ACME"
    )
    value.record_scope_selected(
        installation_generation=3, scope_ids=("C-ONE", "C-TWO")
    )
    value.record_bounded_canary_passed(installation_generation=3, item_count=2)
    value.record_ready(installation_generation=3)
    value.activate(installation_generation=3)
    return value


def _provider(
    state: State,
    authorities: Authorities,
    load_enabled: Callable[[], SlackInstallationConfigV1 | None],
    *,
    lifecycle: SourceConnectionLifecycleV1 | None = None,
) -> SlackActivationBindingProviderV1:
    return SlackActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        authorities=cast(PostgresSlackInstallationAuthorityStore, authorities),
        load_enabled=load_enabled,
        load_lifecycle=lambda _artifact: lifecycle,
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("slack-access-token")
        ),
        credential_reference="secret://kubernetes/fyralis/slack/credential",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="slack-worker-a",
        provider_free_base_url="http://127.0.0.1:43123",
        now=lambda: NOW,
    )


def test_provider_registers_typed_public_authority_and_bounded_history() -> None:
    state = State()
    authorities = Authorities()
    artifact = _artifact()
    provider = _provider(state, authorities, lambda: artifact, lifecycle=_lifecycle())

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert len(state.installations) == len(authorities.values) == 1
    assert tuple(item.channel_id for item in authorities.values[0].public_channels) == (
        "C-ONE",
        "C-TWO",
    )
    assert all(
        not item.access.required_compartments
        for item in authorities.values[0].public_channels
    )
    assert [item.resource_id for item in state.resources] == [
        "channel/C-ONE/history",
        "channel/C-TWO/history",
    ]


def test_provider_preserves_restricted_scope_access_labels() -> None:
    state = State()
    authorities = Authorities()
    provider = _provider(
        state,
        authorities,
        lambda: _artifact(
            conversation_kinds=frozenset({"public_channel", "private_channel"})
        ),
        lifecycle=_lifecycle(),
    )

    assert len(provider()) == 1
    restricted = authorities.values[0].restricted_conversations
    assert len(restricted) == 1
    assert restricted[0].access.required_compartments == frozenset({"team:private"})
    assert state.resources[1].resource_id.startswith("channel/C-TWO/window/")


def test_provider_rejects_review_mismatch_and_artifact_mutation() -> None:
    state = State()
    authorities = Authorities()
    current = [_artifact()]
    lifecycle = _lifecycle()
    provider = _provider(state, authorities, lambda: current[0], lifecycle=lifecycle)
    binding = provider()[0]
    current[0] = current[0].model_copy(
        update={"allowed_channel_ids": frozenset({"C-ONE"})}
    )
    with pytest.raises(SlackAcquisitionError, match="generation changed"):
        runner = cast(SlackNativeAcquisitionRunnerV1, binding.runner)
        runner.worker.client.assert_current_authority()

    with pytest.raises(SlackAcquisitionError, match="reviewed lifecycle authority"):
        _provider(
            State(), Authorities(), lambda: current[0], lifecycle=lifecycle
        )()


@pytest.mark.postgres
def test_provider_records_authority_that_normalization_can_reload(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(connection_factory)
    authorities = PostgresSlackInstallationAuthorityStore(connection_factory)
    artifact = _artifact()
    provider = SlackActivationBindingProviderV1(
        state=state,
        authorities=authorities,
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _artifact: _lifecycle(),
        resolve_credential=lambda: SourceRuntimeCredentialV1(
            secret=SecretStr("slack-access-token")
        ),
        credential_reference="secret://kubernetes/fyralis/slack/credential",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="slack-worker-a",
        provider_free_base_url="http://127.0.0.1:43123",
        now=lambda: NOW,
    )

    assert len(provider()) == 1
    loaded = authorities.load(
        AuthorityAssertionV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            source_type="slack",
        )
    )
    assert loaded.workspace_id == "T-ACME"
    assert tuple(item.channel_id for item in loaded.public_channels) == ("C-ONE", "C-TWO")


@pytest.mark.postgres
def test_completed_snapshot_registers_restart_safe_live_windows(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    empty_history = json.dumps(
        {"ok": True, "messages": [], "has_more": False},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-ACME","user_id":"U-ADMIN"}'),
        (200, {}, empty_history),
        (200, {}, empty_history),
    ]
    with mock_source(responses) as (base_url, requests):
        state = PostgresAcquisitionState(connection_factory)
        authorities = PostgresSlackInstallationAuthorityStore(connection_factory)
        artifact = _artifact()
        clock = [NOW]
        provider = SlackActivationBindingProviderV1(
            state=state,
            authorities=authorities,
            load_enabled=lambda: artifact,
            load_lifecycle=lambda _artifact: _lifecycle(),
            resolve_credential=lambda: SourceRuntimeCredentialV1(
                secret=SecretStr("slack-access-token")
            ),
            credential_reference="secret://kubernetes/fyralis/slack/credential",
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="slack-worker-a",
            provider_free_base_url=base_url,
            now=lambda: clock[0],
        )
        runner = cast(SlackNativeAcquisitionRunnerV1, provider()[0].runner)
        completed: list[bool] = []
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))
        clock[0] = NOW + timedelta(minutes=6)
        runner.process_once(on_initial_backfill_complete=lambda: completed.append(True))

    resources = state.registered_resources(runner.installation)
    assert completed
    assert [item.resource_id for item in resources if "/window/" in item.resource_id] == [
        "channel/C-ONE/window/1794096000000000/1794096360000000",
        "channel/C-TWO/window/1794096000000000/1794096360000000",
    ]
    assert [path.split("?", 1)[0] for path, _ in requests] == [
        "/api/auth.test",
        "/api/conversations.history",
        "/api/conversations.history",
    ]
