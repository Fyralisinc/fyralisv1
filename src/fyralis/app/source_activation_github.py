"""Bind an enabled GitHub onboarding generation to native governed acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from fyralis.app.github_installation_authority import github_authority_digest_v1
from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.github import (
    GitHubAcquisitionError,
    GitHubAppPrivateKeyV1,
    GitHubAppTokenExchangeConfigV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubGovernedAcquisitionWorker,
    GitHubInstallationAuthorityV1,
    GitHubInstallationTokenV1,
    GitHubResourceClientV1,
    GitHubRuntimeCredentialV1,
    github_acquisition_installation_v1,
    github_initial_work_resources_v1,
    mint_github_installation_token_v1,
)
from fyralis.connectors.github.governed import GitHubRawCustody
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawBroker

LoadGitHubAuthorityV1 = Callable[[], GitHubInstallationAuthorityV1 | None]
LoadGitHubLifecycleV1 = Callable[
    [GitHubInstallationAuthorityV1], SourceConnectionLifecycleV1 | None
]
ResolveGitHubPrivateKeyV1 = Callable[[GitHubInstallationAuthorityV1], SecretStr]
RecordGitHubAuthorityV1 = Callable[[GitHubInstallationAuthorityV1, datetime], None]


class GitHubActivationBindingProviderV1:
    """Discover one active generation and refresh its short-lived App token."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadGitHubAuthorityV1,
        load_lifecycle: LoadGitHubLifecycleV1,
        resolve_private_key: ResolveGitHubPrivateKeyV1,
        record_authority: RecordGitHubAuthorityV1,
        expected_authority_reference: str,
        credential_reference: str,
        http_limits: SourceHttpLimitsV1,
        objects: GitHubRawCustody,
        broker: RawBroker,
        owner_id: str,
        page_size: int = 100,
        max_pages: int = 100,
        max_resources: int = 10_000,
        max_requests: int = 1_000,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not credential_reference.startswith(
            "secret://"
        ) or not expected_authority_reference.startswith("github-app:"):
            raise ValueError("GitHub activation credential reference must be opaque")
        if not owner_id.strip():
            raise ValueError("GitHub activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_private_key = resolve_private_key
        self._record_authority = record_authority
        self._expected_authority_reference = expected_authority_reference
        self._credential_reference = credential_reference
        self._http_limits = http_limits
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._page_size = page_size
        self._max_pages = max_pages
        self._max_resources = max_resources
        self._max_requests = max_requests
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        authority = self._load_enabled()
        if authority is None:
            return ()
        if not authority.enabled:
            raise GitHubAcquisitionError("GitHub activation artifact is disabled")
        lifecycle = self._load_lifecycle(authority)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            return ()
        if (
            snapshot.connector_installation_id != authority.connector_installation_id
            or snapshot.installation_generation != authority.installation_generation
            or snapshot.authority_reference != self._expected_authority_reference
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id
            != authority.credential_private_key_reference.secret_id
            or frozenset(snapshot.selected_scope_ids)
            != frozenset(str(item) for item in authority.allowed_repository_ids)
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise GitHubAcquisitionError(
                "GitHub activation artifact does not match reviewed lifecycle authority"
            )
        key = (authority.connector_installation_id, authority.installation_generation)
        if self._generation_key != key:
            self._runner = self._build_runner(authority)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, authority: GitHubInstallationAuthorityV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("GitHub activation clock must be timezone-aware")
        authority_digest = github_authority_digest_v1(authority)
        installation = github_acquisition_installation_v1(
            authority,
            authority_digest=authority_digest,
            credential_reference=self._credential_reference,
        )
        proposed_resources = github_initial_work_resources_v1(
            installation,
            authority=authority,
            as_of=observed_at,
        )
        self._state.register_installation(installation, now=observed_at)
        self._record_authority(authority, observed_at)
        resources = []
        for proposed in proposed_resources:
            existing = self._state.registered_resource(
                installation,
                resource_id=proposed.resource_id,
                lane=proposed.lane,
            )
            if existing is None:
                self._state.register_resource(proposed, now=observed_at)
                resources.append(proposed)
            else:
                # In particular, retain the original bounded backfill window on restart.
                resources.append(existing)

        def current_authority() -> GitHubInstallationAuthorityV1:
            current = self._load_enabled()
            if current != authority:
                raise GitHubAcquisitionError(
                    "GitHub activation generation changed during acquisition"
                )
            return authority

        token: GitHubInstallationTokenV1 | None = None

        def current_credential() -> GitHubRuntimeCredentialV1:
            nonlocal token
            now = self._now()
            if now.tzinfo is None or now.utcoffset() is None:
                raise ValueError("GitHub activation clock must be timezone-aware")
            if token is None or token.expires_at <= now.astimezone(UTC) + timedelta(minutes=5):
                token = mint_github_installation_token_v1(
                    GitHubAppTokenExchangeConfigV1(
                        authority=authority,
                        http_limits=self._http_limits,
                    ),
                    GitHubAppPrivateKeyV1(private_key=self._resolve_private_key(authority)),
                    current_authority=current_authority,
                )
            return token.credential

        configuration = GitHubCloudAcquisitionConfigV1(
            authority=authority,
            http_limits=self._http_limits,
            page_size=self._page_size,
            max_pages=self._max_pages,
            max_resources=self._max_resources,
            max_requests=self._max_requests,
        )
        worker = GitHubGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration,
                current_credential,
                current_authority=current_authority,
            ),
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            tuple(
                durable_cycle_complete_probe_v1(self._state, installation, resource)
                for resource in resources
            ),
            now=self._now,
        )


__all__ = ["GitHubActivationBindingProviderV1"]
