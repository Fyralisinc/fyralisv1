from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from pydantic import SecretStr

from fyralis.app.jira_installation_authority import (
    PostgresJiraInstallationAuthorityStore,
    jira_authority_digest_v1,
)
from fyralis.app.source_activation_jira import (
    JiraActivationBindingProviderV1,
    jira_activation_authority_v1,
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
from fyralis.connectors.jira import (
    JiraAcquisitionError,
    JiraAuthModeV1,
    JiraCloudTrialInstallationConfigV1,
    JiraSecretReferenceV1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.ingestion import (
    AuthorityAssertionV1,
)

NOW = datetime(2026, 11, 8, tzinfo=UTC)


class State:
    def __init__(self) -> None:
        self.installations: list[AcquisitionInstallationV1] = []
        self.resources: list[AcquisitionResourceV1] = []

    def register_installation(
        self, installation: AcquisitionInstallationV1, *, now: datetime
    ) -> None:
        assert now.tzinfo is not None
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
        assert now.tzinfo is not None
        if resource not in self.resources:
            self.resources.append(resource)

    def registered_resources(self, _installation):
        return tuple(self.resources)

    def completed_cycle_attempts(
        self,
        _installation: AcquisitionInstallationV1,
        _resource: AcquisitionResourceV1,
    ) -> tuple[object, ...]:
        return (object(),)


def _artifact(*, enabled: bool = True) -> JiraCloudTrialInstallationConfigV1:
    return JiraCloudTrialInstallationConfigV1(
        tenant_id="tenant-a",
        source_instance_id="jira:a",
        connector_installation_id="jira-installation-a",
        installation_generation=3,
        enabled=enabled,
        site_url="https://example.atlassian.net",
        cloud_id="cloud-a",
        auth_mode=JiraAuthModeV1.OAUTH_BEARER,
        expected_account_id="account-a",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="JIRA_OAUTH_BUNDLE"),
        allowed_project_ids=frozenset({"10001", "10002"}),
        http_limits=SourceHttpLimitsV1(),
    )


def _lifecycle() -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id="jira-installation-a",
        installation_generation=3,
        canary_item_limit=10,
    )
    value.record_authorization_ready(
        installation_generation=3,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://jira/a"),
    )
    value.record_authority_verified(installation_generation=3, authority_reference="account-a")
    value.record_scope_selected(installation_generation=3, scope_ids=("10001", "10002"))
    value.record_bounded_canary_passed(installation_generation=3, item_count=2)
    value.record_ready(installation_generation=3)
    value.activate(installation_generation=3)
    return value


def _provider(
    state: State,
    load_enabled,
    *,
    lifecycle: SourceConnectionLifecycleV1 | None = None,
    record_authority=lambda _authority, _now: None,
    refresh_credential=None,
    backfill_start=datetime(2026, 10, 9, tzinfo=UTC),
    backfill_end=NOW,
    now=lambda: NOW,
) -> JiraActivationBindingProviderV1:
    return JiraActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=load_enabled,
        load_lifecycle=lambda _artifact: lifecycle,
        resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("jira-access-token")),
        record_authority=record_authority,
        refresh_credential=refresh_credential,
        credential_reference=JiraSecretReferenceV1(
            secret_name="jira-oauth", secret_key="credential"
        ),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        backfill_start=backfill_start,
        backfill_end=backfill_end,
        owner_id="jira-worker-a",
        provider_free_base_url="http://127.0.0.1:43123",
        now=now,
    )


def test_provider_registers_bounded_backfill_and_live_per_selected_project() -> None:
    state = State()
    artifact = _artifact()
    lifecycle = _lifecycle()
    provider = _provider(state, lambda: artifact, lifecycle=lifecycle)

    first = provider()
    second = provider()

    assert len(first) == len(second) == 1
    assert first[0].runner is second[0].runner
    assert len(state.installations) == 1
    assert state.installations[0].authority_digest == jira_authority_digest_v1(
        jira_activation_authority_v1(artifact)
    )
    assert [(item.resource_id, item.lane.value) for item in state.resources] == [
        ("project/10001", "backfill"),
        ("project/10001", "live"),
        ("project/10002", "backfill"),
        ("project/10002", "live"),
    ]
    assert all(
        item.range_start == datetime(2026, 10, 9, tzinfo=UTC) and item.range_end == NOW
        for item in state.resources
        if item.lane.value == "backfill"
    )


def test_provider_reuses_persisted_backfill_bounds_on_restart(monkeypatch) -> None:
    from fyralis.app import source_activation_jira as activation

    original_client = activation.JiraResourceClientV1
    cutoffs = []

    def client(*args, **kwargs):
        cutoffs.append(kwargs["live_updated_since"])
        return original_client(*args, **kwargs)

    monkeypatch.setattr(activation, "JiraResourceClientV1", client)
    state = State()
    artifact = _artifact()
    lifecycle = _lifecycle()
    _provider(state, lambda: artifact, lifecycle=lifecycle)()
    original = tuple(state.resources)

    restarted = _provider(
        state,
        lambda: artifact,
        lifecycle=lifecycle,
        backfill_start=datetime(2026, 10, 10, tzinfo=UTC),
        backfill_end=NOW + timedelta(days=1),
        now=lambda: NOW + timedelta(days=1),
    )
    restarted()

    assert tuple(state.resources) == original
    assert cutoffs == [{"10001": NOW, "10002": NOW}] * 2


def test_provider_waits_for_artifact_and_lifecycle_and_rejects_disabled() -> None:
    state = State()
    assert _provider(state, lambda: None)() == ()
    assert _provider(state, lambda: _artifact(), lifecycle=None)() == ()
    with pytest.raises(JiraAcquisitionError, match="disabled"):
        _provider(state, lambda: _artifact(enabled=False), lifecycle=_lifecycle())()


@pytest.mark.parametrize("action", ["pause", "require_action", "disconnect"])
def test_provider_leaves_nonactive_generation_inert_without_blocking_discovery(action: str) -> None:
    state = State()
    lifecycle = _lifecycle()
    getattr(lifecycle, action)(installation_generation=3)
    provider = _provider(state, _artifact, lifecycle=lifecycle)
    assert provider() == ()
    assert state.installations == []
    assert state.resources == []


def test_provider_rejects_artifact_that_does_not_match_reviewed_scope() -> None:
    state = State()
    artifact = _artifact().model_copy(update={"allowed_project_ids": frozenset({"10001"})})

    with pytest.raises(JiraAcquisitionError, match="reviewed lifecycle authority"):
        _provider(state, lambda: artifact, lifecycle=_lifecycle())()


def test_runner_fails_closed_if_enabled_artifact_changes_after_binding() -> None:
    state = State()
    current = [_artifact()]
    provider = _provider(state, lambda: current[0], lifecycle=_lifecycle())
    binding = provider()[0]
    current[0] = current[0].model_copy(update={"allowed_project_ids": frozenset({"10001"})})

    with pytest.raises(JiraAcquisitionError, match="generation changed"):
        binding.runner.worker.client.fetch(state.resources[0], cursor=None)


def test_derived_authority_has_exact_selected_project_service_compartments() -> None:
    authority = jira_activation_authority_v1(_artifact())
    assert authority.native_signal_type is None
    assert {
        item.project_id: item.access.required_compartments
        for item in authority.accepted_project_access
    } == {
        "10001": frozenset({"jira.project:10001"}),
        "10002": frozenset({"jira.project:10002"}),
    }
    with pytest.raises(JiraAcquisitionError, match="enabled"):
        jira_activation_authority_v1(_artifact(enabled=False))


def test_authority_persistence_failure_does_not_register_resources_then_correction_succeeds() -> (
    None
):
    state = State()
    fail = [True]

    def record(_authority, _observed_at):
        if fail[0]:
            raise RuntimeError("typed authority persistence unavailable")

    provider = _provider(state, _artifact, lifecycle=_lifecycle(), record_authority=record)
    with pytest.raises(RuntimeError, match="persistence unavailable"):
        provider()
    assert state.resources == []
    fail[0] = False
    assert len(provider()) == 1
    assert len(state.resources) == 4


def test_activation_persists_exact_typed_authority_and_restarts(connection_factory) -> None:
    artifact = _artifact()
    authority = jira_activation_authority_v1(artifact)
    state = PostgresAcquisitionState(connection_factory)
    store = PostgresJiraInstallationAuthorityStore(connection_factory)
    recorded = []

    def record(value, observed_at):
        store.record(value, recorded_at=observed_at)
        recorded.append(value)

    for _ in range(2):
        _provider(state, lambda: artifact, lifecycle=_lifecycle(), record_authority=record)()
    assertion = AuthorityAssertionV1(**authority.installation.model_dump(exclude={"active"}))
    assert PostgresJiraInstallationAuthorityStore(connection_factory).load(assertion) == authority
    assert recorded == [authority, authority]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.jira_installation_authorities"
        ).fetchone() == (1,)


def test_binding_supplies_distinct_forced_refresh_callback(monkeypatch) -> None:
    from fyralis.app import source_activation_jira as activation

    original = activation.JiraResourceClientV1
    callbacks = []
    refreshed = []

    def client(*args, **kwargs):
        callbacks.append(kwargs["credential_refresh"])
        return original(*args, **kwargs)

    def force_refresh():
        refreshed.append(True)
        return SourceRuntimeCredentialV1(secret=SecretStr("synthetic-rotated-token"))

    monkeypatch.setattr(activation, "JiraResourceClientV1", client)
    provider = _provider(
        State(), _artifact, lifecycle=_lifecycle(), refresh_credential=force_refresh
    )
    assert len(provider()) == 1
    assert refreshed == []
    assert callbacks[0]().secret.get_secret_value() == "synthetic-rotated-token"
    assert refreshed == [True]
