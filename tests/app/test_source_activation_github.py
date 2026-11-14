from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast

import pytest
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
)
from fyralis.app.source_activation_github import GitHubActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors.github import (
    GitHubAcquisitionError,
    GitHubInstallationAuthorityV1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_source_onboarding_github_discord_signal import _github_authority

NOW = datetime(2026, 11, 8, 12, tzinfo=UTC)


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


def _artifact() -> GitHubInstallationAuthorityV1:
    return _github_authority().model_copy(update={"enabled": True})


def _lifecycle(template: GitHubInstallationAuthorityV1) -> SourceConnectionLifecycleV1:
    value = SourceConnectionLifecycleV1(
        connector_installation_id=template.connector_installation_id,
        installation_generation=template.installation_generation,
        canary_item_limit=3,
    )
    value.record_authorization_ready(
        installation_generation=template.installation_generation,
        secret_reference=SourceSecretReferenceV1(
            secret_id=template.credential_private_key_reference.secret_id
        ),
    )
    value.record_authority_verified(
        installation_generation=template.installation_generation,
        authority_reference="github-app:" + github_authority_digest_v1(template),
    )
    value.record_scope_selected(
        installation_generation=template.installation_generation,
        scope_ids=tuple(str(item) for item in template.allowed_repository_ids),
    )
    value.record_bounded_canary_passed(
        installation_generation=template.installation_generation, item_count=2
    )
    value.record_ready(installation_generation=template.installation_generation)
    value.activate(installation_generation=template.installation_generation)
    return value


def _provider(
    state: State,
    current: list[GitHubInstallationAuthorityV1],
    recorded: list[GitHubInstallationAuthorityV1],
) -> GitHubActivationBindingProviderV1:
    template = _github_authority()
    return GitHubActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: current[0],
        load_lifecycle=lambda _authority: _lifecycle(template),
        resolve_private_key=lambda _authority: SecretStr("private-key"),
        record_authority=lambda authority, _at: recorded.append(authority),
        expected_authority_reference="github-app:" + github_authority_digest_v1(template),
        credential_reference=template.credential_private_key_reference.secret_id,
        http_limits=SourceHttpLimitsV1(),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="github-worker-a",
        now=lambda: NOW,
    )


def test_provider_omits_action_required_generation_without_building_runner() -> None:
    state = State()
    artifact = _artifact()
    lifecycle = _lifecycle(_github_authority())
    lifecycle.require_action(installation_generation=artifact.installation_generation)
    provider = GitHubActivationBindingProviderV1(
        state=cast(PostgresAcquisitionState, state),
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _: lifecycle,
        resolve_private_key=lambda _: pytest.fail("fenced generation cannot mint tokens"),
        record_authority=lambda *_: pytest.fail("fenced generation cannot publish authority"),
        expected_authority_reference="github-app:"
        + github_authority_digest_v1(_github_authority()),
        credential_reference=artifact.credential_private_key_reference.secret_id,
        http_limits=SourceHttpLimitsV1(),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="recovery-proof",
        now=lambda: NOW,
    )
    assert provider() == ()
    assert provider() == ()
    assert state.installations == [] and state.resources == []


def test_provider_registers_exact_reviewed_scope_and_bounded_history() -> None:
    state = State()
    artifact = _artifact()
    recorded: list[GitHubInstallationAuthorityV1] = []
    provider = _provider(state, [artifact], recorded)

    first = provider()[0]
    second = provider()[0]

    assert first.runner is second.runner
    assert recorded == [artifact]
    assert len(state.installations) == 1
    assert len(state.resources) == len(artifact.allowed_repository_ids) * 5
    backfills = [item for item in state.resources if item.range_start is not None]
    assert len(backfills) == len(artifact.allowed_repository_ids)
    assert all(item.range_end == NOW for item in backfills)


def test_provider_rejects_review_mismatch_and_mid_cycle_authority_change() -> None:
    state = State()
    current = [_artifact()]
    provider = _provider(state, current, [])
    runner = cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)
    current[0] = current[0].model_copy(update={"allowed_repository_ids": (101,)})

    with pytest.raises(GitHubAcquisitionError, match="generation changed"):
        runner.worker.client.assert_current_authority()  # type: ignore[attr-defined]
    with pytest.raises(GitHubAcquisitionError, match="reviewed lifecycle authority"):
        _provider(State(), current, [])()


@pytest.mark.postgres
def test_provider_records_authority_that_normalization_can_reload(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    artifact = _artifact()
    template = _github_authority()
    state = PostgresAcquisitionState(connection_factory)
    authorities = PostgresGitHubInstallationAuthorityStore(connection_factory)
    provider = GitHubActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: artifact,
        load_lifecycle=lambda _authority: _lifecycle(template),
        resolve_private_key=lambda _authority: SecretStr("private-key"),
        record_authority=lambda authority, at: authorities.record(authority, recorded_at=at),
        expected_authority_reference="github-app:" + github_authority_digest_v1(template),
        credential_reference=artifact.credential_private_key_reference.secret_id,
        http_limits=SourceHttpLimitsV1(),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="github-worker-a",
        now=lambda: NOW,
    )

    assert len(provider()) == 1
    loaded = authorities.load(
        AuthorityAssertionV1(
            tenant_id=artifact.tenant_id,
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            source_type="github",
        )
    )
    assert loaded.allowed_repository_ids == artifact.allowed_repository_ids
