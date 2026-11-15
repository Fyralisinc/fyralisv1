"""Strict Slack/Notion composition for the deployed Sources executable."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpResponse,
    SourceOnboardingMountedApp,
)
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_slack_notion import SlackNotionSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_slack_notion_http import SlackNotionSourceOnboardingHttpApp
from fyralis.app.source_onboarding_slack_notion_native import (
    SlackNotionNativeOnboardingOperationsV1,
)
from fyralis.app.trial_onboarding import TrialOnboardingConfigV1, TrialOnboardingService
from fyralis.app.trial_onboarding_oauth import (
    NOTION_REFRESH_TOKEN_VARIABLE,
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthCoordinator,
    TrialOAuthError,
    TrialOAuthProvider,
    TrialOAuthSettingsV1,
    TrialOAuthStateStore,
    TrialSecretStore,
    notion_access_token_from_bundle,
    notion_token_bundle_v1,
    slack_access_token_from_bundle,
    slack_token_bundle_expiration,
)
from fyralis.connectors import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from fyralis.connectors.slack.discovery import SlackDiscoveryAuthenticationError
from fyralis.foundation import Contract, TenantId


class SlackNotionTokenTargetV1(Contract):
    secret_namespace: str
    secret_name: str
    secret_key: str = "credential"
    secret_mount_root: Path

    @field_validator("secret_mount_root")
    @classmethod
    def absolute_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("OAuth token mount must be absolute")
        return value

    def target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.secret_namespace,
            secret_name=self.secret_name,
            secret_key=self.secret_key,
        )


class SlackNotionSourceOnboardingRuntimeConfigV1(Contract):
    installation_generation: int = Field(ge=1)
    canary_item_limit: int = Field(ge=1, le=100)
    expected_slack_workspace_id: str | None = Field(
        default=None, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"
    )
    expected_notion_workspace_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )
    slack_client_id: str
    notion_client_id: str
    slack_client_secret_reference: EnvironmentSecretReferenceV1
    slack_signing_secret_reference: EnvironmentSecretReferenceV1
    notion_client_secret_reference: EnvironmentSecretReferenceV1
    slack_token: SlackNotionTokenTargetV1
    slack_signing_secret: SlackNotionTokenTargetV1
    notion_token: SlackNotionTokenTargetV1
    disabled_configuration_directory: Path
    activation_directory: Path
    slack_oldest_timestamp: str

    @field_validator("disabled_configuration_directory", "activation_directory")
    @classmethod
    def absolute_directory(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("OAuth configuration directories must be absolute")
        return value

    @model_validator(mode="after")
    def validate_authority(self) -> SlackNotionSourceOnboardingRuntimeConfigV1:
        if self.disabled_configuration_directory.resolve() == self.activation_directory.resolve():
            raise ValueError("disabled and enabled OAuth configurations must be separate")
        # Validate the existing source contracts rather than duplicating their field grammar.
        self.oauth_settings("https://onboarding.invalid")
        self.trial_configuration("validation", "https://onboarding.invalid")
        for token in (self.slack_token, self.slack_signing_secret, self.notion_token):
            token.target()
        targets = {
            self.slack_token.target(),
            self.slack_signing_secret.target(),
            self.notion_token.target(),
        }
        if len(targets) != 3:
            raise ValueError("OAuth sources must not share a Secret key")
        projected_files = {
            token.secret_mount_root.resolve() / token.secret_key
            for token in (self.slack_token, self.slack_signing_secret, self.notion_token)
        }
        if len(projected_files) != 3:
            raise ValueError("OAuth sources must not share a projected token file")
        if (
            self.slack_client_secret_reference.variable_name
            == self.slack_signing_secret_reference.variable_name
        ):
            raise ValueError("Slack client and signing secrets must remain separate")
        return self

    def oauth_settings(self, origin: str) -> TrialOAuthSettingsV1:
        return TrialOAuthSettingsV1(
            public_base_url=origin,
            slack_client_id=self.slack_client_id,
            notion_client_id=self.notion_client_id,
            slack_client_secret_reference=self.slack_client_secret_reference,
            notion_client_secret_reference=self.notion_client_secret_reference,
            expected_slack_workspace_id=self.expected_slack_workspace_id,
            expected_notion_workspace_id=self.expected_notion_workspace_id,
        )

    def trial_configuration(self, tenant_id: str, origin: str) -> TrialOnboardingConfigV1:
        return TrialOnboardingConfigV1(
            oauth=self.oauth_settings(origin),
            tenant_id=TenantId(tenant_id),
            output_directory=self.disabled_configuration_directory,
            installation_generation=self.installation_generation,
            slack_oldest_timestamp=self.slack_oldest_timestamp,
        )


def slack_runtime_generation_v1(
    configuration: SlackNotionSourceOnboardingRuntimeConfigV1, generation: int
) -> SlackNotionSourceOnboardingRuntimeConfigV1:
    """Keep floor artifacts intact and give each reviewed successor its own custody paths."""
    if type(generation) is not int or generation < configuration.installation_generation:
        raise ValueError("Slack runtime generation is below its configured floor")
    if generation == configuration.installation_generation:
        return configuration
    return configuration.model_copy(
        update={
            "installation_generation": generation,
            "disabled_configuration_directory": configuration.disabled_configuration_directory
            / f"generation-{generation}",
            "activation_directory": configuration.activation_directory / f"generation-{generation}",
        }
    )


class KubernetesSlackNotionTokenStoreV1(TrialSecretStore):
    """Existing OAuth vault interface backed by two exact Secret PATCH/mount targets."""

    def __init__(
        self,
        *,
        configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
        patch_secret: KubernetesSecretPatch,
        credential_versions: Callable[
            [TrialOAuthProvider, str], PostgresSourceCredentialVersionStoreV1
        ]
        | None = None,
        validate_provider: Callable[[TrialOAuthProvider], None] | None = None,
    ) -> None:
        self._generation = configuration.installation_generation
        self._validate_provider = validate_provider
        self._credential_versions = credential_versions
        self._providers: dict[str, TrialOAuthProvider] = {
            SLACK_TOKEN_VARIABLE: "slack",
            NOTION_TOKEN_VARIABLE: "notion",
            NOTION_REFRESH_TOKEN_VARIABLE: "notion",
        }
        self._installation_ids: dict[TrialOAuthProvider, str] = {}
        if configuration.expected_slack_workspace_id is not None:
            self._installation_ids["slack"] = (
                f"trial-slack-{configuration.expected_slack_workspace_id}"
            )
        if configuration.expected_notion_workspace_id is not None:
            self._installation_ids["notion"] = (
                f"trial-notion-{configuration.expected_notion_workspace_id}"
            )
        targets = {
            "slack": configuration.slack_token.target(),
            "notion": configuration.notion_token.target(),
        }
        self._store = KubernetesSourceCredentialStoreV1(targets=targets, patch_secret=patch_secret)
        self._resolver = MountedKubernetesSourceCredentialResolverV1(
            targets=targets,
            mount_roots={
                "slack": configuration.slack_token.secret_mount_root,
                "notion": configuration.notion_token.secret_mount_root,
            },
        )
        self.references = {
            provider: SourceSecretReferenceV1(
                secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
            for provider, target in targets.items()
        }
        self._versioned_stores: dict[TrialOAuthProvider, VersionedSourceCredentialStoreV1] = {}
        self._versions: dict[TrialOAuthProvider, PostgresSourceCredentialVersionStoreV1] = {}
        self._versioned_resolvers: dict[
            TrialOAuthProvider, VersionedSourceCredentialResolverV1
        ] = {}
        for provider, installation_id in self._installation_ids.items():
            self._bind_versions(provider, installation_id)

    def put(self, variable_name: str, value: SecretStr) -> None:
        provider = self._provider(variable_name)
        if provider == "notion":
            raise TrialOAuthError("Notion credentials must be stored as one token pair")
        self._put_provider_value(provider, value)

    def bind_installation(self, provider: TrialOAuthProvider, workspace_id: str) -> None:
        installation_id = f"trial-{provider}-{workspace_id}"
        existing = self._installation_ids.get(provider)
        if existing is not None and existing != installation_id:
            raise TrialOAuthError("OAuth workspace does not match configured installation")
        self._installation_ids[provider] = installation_id
        self._bind_versions(provider, installation_id)

    def put_notion_tokens(self, access_token: SecretStr, refresh_token: SecretStr) -> None:
        self._put_provider_value(
            "notion",
            notion_token_bundle_v1(
                access_token.get_secret_value(), refresh_token.get_secret_value()
            ),
        )

    def _put_provider_value(self, provider: TrialOAuthProvider, value: SecretStr) -> None:
        self._validate(provider)
        installation_id = self._installation_ids.get(provider)
        if installation_id is None:
            raise TrialOAuthError("OAuth workspace is not bound to credential custody")
        store = self._versioned_stores.get(provider, self._store)
        store.put(
            source_key=provider,
            connector_installation_id=installation_id,
            installation_generation=self._generation,
            credential=value,
        )

    def resolve(self, variable_name: str) -> SecretStr:
        provider = self._provider(variable_name)
        self._validate(provider)
        try:
            resolver = self._versioned_resolvers.get(provider)
            resolved = (
                resolver.resolve(self.references[provider])
                if resolver is not None
                else self._resolver.resolve(self.references[provider])
            )
        except SourceCredentialCustodyError as error:
            raise SourceCredentialProjectionPendingError(
                "OAuth token projection has not reached the mounted boundary"
            ) from error
        if provider == "slack":
            return slack_access_token_from_bundle(resolved)
        try:
            payload = json.loads(resolved.get_secret_value())
            if (
                type(payload) is not dict
                or payload.get("schema_version") != "notion-oauth-token-pair-v1"
                or type(payload.get("access_token")) is not str
                or type(payload.get("refresh_token")) is not str
            ):
                raise ValueError("invalid token pair")
            field = "access_token" if variable_name == NOTION_TOKEN_VARIABLE else "refresh_token"
            return SecretStr(payload[field])
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise TrialOAuthError("stored Notion token pair is malformed") from error

    def variable_names(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    def resolve_bundle(self, provider: TrialOAuthProvider) -> SecretStr:
        self._validate(provider)
        resolver = self._versioned_resolvers.get(provider)
        if resolver is None:
            raise TrialOAuthError("OAuth credential version store is unavailable")
        return resolver.resolve(self.references[provider])

    def versions(self, provider: TrialOAuthProvider) -> PostgresSourceCredentialVersionStoreV1:
        try:
            return self._versions[provider]
        except KeyError:
            raise TrialOAuthError("OAuth credential version store is unavailable") from None

    def custody(self, provider: TrialOAuthProvider) -> VersionedSourceCredentialStoreV1:
        try:
            return self._versioned_stores[provider]
        except KeyError:
            raise TrialOAuthError("OAuth versioned custody is unavailable") from None

    def retire(self, provider: TrialOAuthProvider) -> None:
        """Replace a disconnected generation's mount without creating a live version."""

        installation_id = self.installation_id(provider)
        unusable_access = "revoked-" + secrets.token_urlsafe(48)
        if provider == "slack":
            now = datetime.now(UTC)
            credential = SecretStr(
                json.dumps(
                    {
                        "access_token": unusable_access,
                        "expires_at": (now + timedelta(days=1)).isoformat().replace("+00:00", "Z"),
                        "expires_in": 86400,
                        "issued_at": now.isoformat().replace("+00:00", "Z"),
                        "refresh_token": "revoked-" + secrets.token_urlsafe(48),
                        "schema_version": "slack-oauth-user-token-bundle-v1",
                        "token_type": "Bearer",
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            credential = notion_token_bundle_v1(
                unusable_access, "revoked-" + secrets.token_urlsafe(48)
            )
        self._store.put(
            source_key=provider,
            connector_installation_id=installation_id,
            installation_generation=self._generation,
            credential=credential,
        )

    def installation_id(self, provider: TrialOAuthProvider) -> str:
        try:
            return self._installation_ids[provider]
        except KeyError:
            raise TrialOAuthError("OAuth workspace is not bound to credential custody") from None

    def _provider(self, variable_name: str) -> TrialOAuthProvider:
        try:
            return self._providers[variable_name]
        except KeyError:
            raise TrialOAuthError("OAuth token reference is not configured") from None

    def _validate(self, provider: TrialOAuthProvider) -> None:
        if self._validate_provider is not None:
            self._validate_provider(provider)

    def _bind_versions(self, provider: TrialOAuthProvider, installation_id: str) -> None:
        if self._credential_versions is None or provider in self._versioned_stores:
            return
        versions = self._credential_versions(provider, installation_id)
        self._versions[provider] = versions

        def expiration(bundle: SecretStr, now: datetime) -> datetime | None:
            return slack_token_bundle_expiration(bundle, now) if provider == "slack" else None

        self._versioned_stores[provider] = VersionedSourceCredentialStoreV1(
            self._store,
            versions,
            source_key=provider,
            connector_installation_id=installation_id,
            installation_generation=self._generation,
            credential_expiration=expiration,
        )
        self._versioned_resolvers[provider] = VersionedSourceCredentialResolverV1(
            self._resolver.resolve,
            versions,
        )


class _MountedOAuthActions:
    def available_actions(self, snapshot: object) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted OAuth setup route")


class _OAuthLifecycleSlot:
    """Expose one stable hub binding while OAuth discovers its durable installation ID."""

    def __init__(self, lifecycle: SourceConnectionLifecycleV1) -> None:
        self._lifecycle = lifecycle

    @property
    def snapshot(self) -> SourceConnectionSnapshotV1:
        return self._lifecycle.snapshot

    def bind(self, lifecycle: SourceConnectionLifecycleV1) -> None:
        self._lifecycle = lifecycle


class SlackNotionSourceOnboardingRuntimeV1:
    """Compose the existing provider-owned bridges without acquiring content or enabling workers."""

    def __init__(
        self,
        configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
        *,
        tenant_id: str,
        origin: str,
        environment: Mapping[str, str],
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch | None = None,
        _dynamic_slack: bool = True,
        _providers: tuple[TrialOAuthProvider, ...] = ("slack", "notion"),
    ) -> None:
        slack_identity = (
            f"trial-slack-{configuration.expected_slack_workspace_id}"
            if configuration.expected_slack_workspace_id is not None
            else None
        )
        if slack_identity is None:
            previous = store.load_single_with_prefix(
                connector_installation_prefix="trial-slack-",
                installation_generation=configuration.installation_generation,
            )
            if previous is not None:
                slack_identity = previous.snapshot.connector_installation_id

        def latest_slack() -> int:
            nonlocal slack_identity
            if slack_identity is None:
                discovered = store.load_single_with_prefix(
                    connector_installation_prefix="trial-slack-",
                    installation_generation=configuration.installation_generation,
                )
                if discovered is not None:
                    slack_identity = discovered.snapshot.connector_installation_id
            return (
                configuration.installation_generation
                if slack_identity is None
                else store.latest_generation(
                    connector_installation_id=slack_identity,
                    minimum_generation=configuration.installation_generation,
                )
            )

        def validate_generation(provider: TrialOAuthProvider, generation: int) -> None:
            if provider == "slack" and latest_slack() != generation:
                raise TrialOnboardingError("Slack generation is stale; return to current setup")

        def validate_credential(provider: TrialOAuthProvider) -> None:
            validate_generation(provider, configuration.installation_generation)
            if provider == "slack" and slack_identity is not None:
                saved = store.load(
                    connector_installation_id=slack_identity,
                    installation_generation=configuration.installation_generation,
                )
                if (
                    saved is not None
                    and saved.snapshot.state is SourceConnectionStateV1.DISCONNECTED
                ):
                    raise TrialOnboardingError("Slack predecessor credentials are fenced")

        # Do not rebuild an obsolete Slack grant while composing the unchanged Notion binding.
        providers = tuple(
            provider
            for provider in _providers
            if not (provider == "slack" and latest_slack() > configuration.installation_generation)
        )
        settings = configuration.oauth_settings(origin)

        def resolve_app_secret(reference: EnvironmentSecretReferenceV1) -> str:
            value = environment.get(reference.variable_name, "")
            if not value or len(value) > 4096:
                raise TrialOAuthError("OAuth app secret reference is not available")
            return value

        for target in (configuration.slack_token, configuration.notion_token):
            if not target.secret_mount_root.is_dir():
                raise ValueError("OAuth token mount directory is unavailable")
        secret_patch = patch_secret or InClusterKubernetesSecretPatchV1()
        signing_secret_store = KubernetesSourceCredentialStoreV1(
            targets={"slack_signing": configuration.slack_signing_secret.target()},
            patch_secret=secret_patch,
        )

        def ensure_slack_signing_secret() -> None:
            # Setup must remain reachable before the administrator supplies the distinct
            # signing secret. Content review and activation still require its real custody.
            signing_secret_store.put(
                source_key="slack_signing",
                connector_installation_id=f"slack-app-{configuration.slack_client_id}",
                installation_generation=configuration.installation_generation,
                credential=SecretStr(
                    resolve_app_secret(configuration.slack_signing_secret_reference)
                ),
            )

        if environment.get(configuration.slack_signing_secret_reference.variable_name):
            ensure_slack_signing_secret()
        tokens = KubernetesSlackNotionTokenStoreV1(
            configuration=configuration,
            patch_secret=secret_patch,
            credential_versions=lambda provider, installation_id: store.credential_version_store(
                source_key=provider,
                connector_installation_id=installation_id,
                installation_generation=configuration.installation_generation,
            ),
            validate_provider=validate_credential,
        )
        oauth = TrialOAuthCoordinator(
            settings,
            TrialOAuthStateStore(
                durable_stores={
                    cast(TrialOAuthProvider, provider): store.oauth_state_store(
                        source_key=provider,
                        connector_installation_id=(
                            f"trial-{provider}-{workspace}"
                            if workspace is not None
                            else f"pending-{provider}-oauth"
                        ),
                        installation_generation=configuration.installation_generation,
                    )
                    for provider, workspace in (
                        ("slack", configuration.expected_slack_workspace_id),
                        ("notion", configuration.expected_notion_workspace_id),
                    )
                }
            ),
            tokens,
            resolve_client_secret=resolve_app_secret,
        )

        def manager(provider: TrialOAuthProvider) -> SourceOAuthCredentialManagerV1:
            installation_id = tokens.installation_id(provider)
            return SourceOAuthCredentialManagerV1(
                provider_name=provider.title(),
                oauth=oauth,
                access_token=(
                    slack_access_token_from_bundle
                    if provider == "slack"
                    else notion_access_token_from_bundle
                ),
                token_expiration=(
                    slack_token_bundle_expiration
                    if provider == "slack"
                    else lambda _bundle, _now: datetime.max.replace(tzinfo=UTC)
                ),
                versions=tokens.versions(provider),
                custody=tokens.custody(provider),
                resolve_bundle=lambda _reference: tokens.resolve_bundle(provider),
                secret_reference=tokens.references[provider],
                source_key=provider,
                connector_installation_id=installation_id,
                installation_generation=configuration.installation_generation,
            )

        def refresh_for(
            provider: TrialOAuthProvider,
        ) -> Callable[[], SourceRuntimeCredentialV1]:
            def refresh_credential() -> SourceRuntimeCredentialV1:
                validate_credential(provider)
                return manager(provider).credential(force_refresh=True)

            return refresh_credential

        refresh = {provider: refresh_for(provider) for provider in providers}
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=tokens.resolve,
            activation_directory=configuration.activation_directory,
            credential_refresh=refresh,
        )

        def run_bounded_canary(provider: TrialOAuthProvider, path: Path, limit: int) -> int:
            if provider == "slack":
                ensure_slack_signing_secret()
            return operations.run_bounded_canary(provider, path, limit)

        def activate_installation(
            provider: TrialOAuthProvider, path: Path, generation: int, authority: str
        ) -> None:
            if provider == "slack":
                ensure_slack_signing_secret()
            operations.activate_installation(provider, path, generation, authority)

        def validate_active_installation(
            provider: TrialOAuthProvider, path: Path, generation: int, authority: str
        ) -> None:
            if provider == "slack":
                ensure_slack_signing_secret()
            operations.validate_active_installation(provider, path, generation, authority)

        service = TrialOnboardingService(
            configuration.trial_configuration(tenant_id, origin),
            oauth,
            tokens,
            credential_refresh=refresh,
        )
        self._lifecycles: dict[TrialOAuthProvider, SourceConnectionLifecycleV1] = {}
        self._slots: dict[TrialOAuthProvider, _OAuthLifecycleSlot] = {}
        workspaces: tuple[tuple[TrialOAuthProvider, str | None], ...] = (
            ("slack", configuration.expected_slack_workspace_id),
            ("notion", configuration.expected_notion_workspace_id),
        )
        for provider, workspace in workspaces:
            if provider not in providers:
                continue
            installation_id = f"trial-{provider}-{workspace}" if workspace is not None else None
            lifecycle = (
                store.load(
                    connector_installation_id=installation_id,
                    installation_generation=configuration.installation_generation,
                )
                if installation_id is not None
                else store.load_single_with_prefix(
                    connector_installation_prefix=f"trial-{provider}-",
                    installation_generation=configuration.installation_generation,
                )
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=(installation_id or f"pending-{provider}-oauth"),
                    installation_generation=configuration.installation_generation,
                    canary_item_limit=configuration.canary_item_limit,
                    commit_transition=(
                        store.commit_transition if installation_id is not None else None
                    ),
                )
            elif lifecycle.snapshot.canary_item_limit != configuration.canary_item_limit:
                raise ValueError("OAuth canary bound changed for the saved generation")
            if (
                lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
                and lifecycle.snapshot.secret_reference != tokens.references[provider]
            ):
                raise ValueError("OAuth token target changed for the saved generation")
            if not lifecycle.snapshot.connector_installation_id.startswith("pending-"):
                workspace_identity = lifecycle.snapshot.connector_installation_id.removeprefix(
                    f"trial-{provider}-"
                )
                tokens.bind_installation(provider, workspace_identity)
                self._lifecycles[provider] = lifecycle
            self._slots[provider] = _OAuthLifecycleSlot(lifecycle)

        def create_lifecycle(installation_id: str) -> SourceConnectionLifecycleV1:
            nonlocal slack_identity
            provider: TrialOAuthProvider
            if installation_id.startswith("trial-slack-"):
                provider = "slack"
            elif installation_id.startswith("trial-notion-"):
                provider = "notion"
            else:
                raise TrialOAuthError("OAuth installation identity is invalid")
            expected = {
                "slack": configuration.expected_slack_workspace_id,
                "notion": configuration.expected_notion_workspace_id,
            }[provider]
            if expected is not None and installation_id != f"trial-{provider}-{expected}":
                raise TrialOAuthError("OAuth workspace does not match configured installation")
            if provider == "slack":
                if slack_identity is not None and slack_identity != installation_id:
                    raise TrialOAuthError("Slack workspace differs from the saved installation")
                slack_identity = installation_id
            lifecycle = self._lifecycles.get(provider)
            if lifecycle is None:
                lifecycle = store.load(
                    connector_installation_id=installation_id,
                    installation_generation=configuration.installation_generation,
                )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=installation_id,
                    installation_generation=configuration.installation_generation,
                    canary_item_limit=configuration.canary_item_limit,
                    commit_transition=store.commit_transition,
                )
            if lifecycle.snapshot.connector_installation_id != installation_id:
                raise TrialOAuthError("OAuth workspace does not match saved installation")
            self._lifecycles[provider] = lifecycle
            self._slots[provider].bind(lifecycle)
            return lifecycle

        self.bridge = SlackNotionSourceOnboardingBridgeV1(
            service,
            installation_generation=configuration.installation_generation,
            canary_item_limit=configuration.canary_item_limit,
            slack_secret_reference=tokens.references["slack"],
            notion_secret_reference=tokens.references["notion"],
            run_bounded_canary=run_bounded_canary,
            activate_installation=activate_installation,
            validate_active_installation=validate_active_installation,
            create_lifecycle=create_lifecycle,
            disconnect_installation=lambda provider: (
                oauth.uninstall_slack(manager("slack").credential().secret)
                if provider == "slack"
                else None
            ),
            retire_credential=tokens.retire,
            validate_generation=validate_generation,
        )
        for provider, lifecycle in self._lifecycles.items():
            if lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
                self.bridge.attach_authorization_pending(provider, lifecycle=lifecycle)
            elif lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
                try:
                    self.bridge.recompose(provider, lifecycle=lifecycle)
                except TrialOnboardingError as error:
                    if (
                        provider != "slack"
                        or lifecycle.snapshot.state
                        not in {
                            SourceConnectionStateV1.ACTIVE,
                            SourceConnectionStateV1.HEALTHY,
                        }
                        or not isinstance(error.__cause__, SlackDiscoveryAuthenticationError)
                    ):
                        raise
                    # The provider definitively denied this credential. Persist the fence once;
                    # later setup GETs/restarts attach ACTION_REQUIRED without another auth.test.
                    lifecycle.require_action(
                        installation_generation=configuration.installation_generation
                    )
                    versions = tokens.versions("slack")
                    for version in (versions.pending(), versions.active()):
                        if version is not None:
                            versions.require_reconnect(
                                version.credential_version, now=datetime.now(UTC)
                            )
                    self.bridge.recompose(provider, lifecycle=lifecycle)
        self.bindings = {
            provider: SourceOnboardingBinding(
                cast(SourceConnectionLifecycleV1, slot), _MountedOAuthActions()
            )
            for provider, slot in self._slots.items()
        }
        self.mounted_apps: dict[str, SourceOnboardingMountedApp] = {
            provider: SlackNotionSourceOnboardingHttpApp(
                self.bridge,
                provider=provider,
                installation_generation=configuration.installation_generation,
                origin=origin,
                slack_signing_secret_location=(
                    f"{configuration.slack_signing_secret_reference.variable_name}; "
                    f"Kubernetes Secret {configuration.slack_signing_secret.secret_namespace}/"
                    f"{configuration.slack_signing_secret.secret_name}, "
                    f"key {configuration.slack_signing_secret.secret_key}"
                    if provider == "slack"
                    else None
                ),
            )
            for provider in self._slots
        }
        if _dynamic_slack:
            self._mount_current_slack(
                configuration,
                tenant_id=tenant_id,
                origin=origin,
                environment=environment,
                store=store,
                patch_secret=secret_patch,
            )

    def _mount_current_slack(
        self,
        configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
        *,
        tenant_id: str,
        origin: str,
        environment: Mapping[str, str],
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        cached = self if "slack" in self._slots else None
        generation = configuration.installation_generation

        def identity() -> str | None:
            if configuration.expected_slack_workspace_id is not None:
                return f"trial-slack-{configuration.expected_slack_workspace_id}"
            original = store.load_single_with_prefix(
                connector_installation_prefix="trial-slack-",
                installation_generation=configuration.installation_generation,
            )
            return None if original is None else original.snapshot.connector_installation_id

        def current() -> SlackNotionSourceOnboardingRuntimeV1:
            nonlocal cached, generation
            installation_id = identity()
            latest = (
                configuration.installation_generation
                if installation_id is None
                else (
                    store.latest_generation(
                        connector_installation_id=installation_id,
                        minimum_generation=configuration.installation_generation,
                    )
                )
            )
            saved = (
                None
                if installation_id is None
                else store.load(
                    connector_installation_id=installation_id,
                    installation_generation=latest,
                )
            )
            if (
                cached is None
                or generation != latest
                or (saved is not None and saved.snapshot != cached._slots["slack"].snapshot)
            ):
                effective = slack_runtime_generation_v1(configuration, latest)
                if installation_id is not None:
                    effective = effective.model_copy(
                        update={
                            "expected_slack_workspace_id": installation_id.removeprefix(
                                "trial-slack-"
                            )
                        }
                    )
                cached = SlackNotionSourceOnboardingRuntimeV1(
                    effective,
                    tenant_id=tenant_id,
                    origin=origin,
                    environment=environment,
                    store=store,
                    patch_secret=patch_secret,
                    _dynamic_slack=False,
                    _providers=("slack",),
                )
                generation = latest
            return cached

        def reconnect() -> None:
            runtime = current()
            lifecycle = runtime._slots["slack"]._lifecycle
            snapshot = lifecycle.snapshot
            installation_id = snapshot.connector_installation_id
            if (
                installation_id.startswith("pending-")
                or snapshot.state is SourceConnectionStateV1.SETUP
            ):
                raise TrialOnboardingError("Finish the current Slack authorization first")
            if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                lifecycle.disconnect(installation_generation=snapshot.installation_generation)
            versions = store.credential_version_store(
                source_key="slack",
                connector_installation_id=installation_id,
                installation_generation=snapshot.installation_generation,
            )
            active = versions.active()
            now = datetime.now(UTC)
            if (
                active is not None
                and active.refresh_lease_expires_at is not None
                and active.refresh_lease_expires_at > now
            ):
                raise TrialOnboardingError("Wait for the in-flight Slack refresh before reconnect")
            for version in (versions.pending(), active):
                if version is not None:
                    versions.require_reconnect(version.credential_version, now=now)
            store.start_successor(
                connector_installation_id=installation_id,
                predecessor_generation=snapshot.installation_generation,
            )

        initial = current()
        # Keep the actual app separate from its delegating mount, including for floor generation.
        apps: dict[int, SlackNotionSourceOnboardingHttpApp] = {}

        def app() -> SlackNotionSourceOnboardingHttpApp:
            runtime = current()
            key = id(runtime)
            if key not in apps:
                mounted = runtime.mounted_apps["slack"]
                assert isinstance(mounted, SlackNotionSourceOnboardingHttpApp)
                mounted._reconnect = reconnect
                apps.clear()
                apps[key] = mounted
            return apps[key]

        # Retain the original app before replacing the floor mount with the delegate.
        app()
        self.bindings["slack"] = SourceOnboardingBinding(
            cast(SourceConnectionLifecycleV1, initial._slots["slack"]),
            _MountedOAuthActions(),
            lifecycle_provider=lambda: cast(SourceConnectionLifecycleV1, current()._slots["slack"]),
        )
        self.mounted_apps["slack"] = _CurrentSlackHttpApp(app)


class _CurrentSlackHttpApp:
    def __init__(self, current: Callable[[], SlackNotionSourceOnboardingHttpApp]) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return SlackNotionSourceOnboardingHttpApp.allows_unauthenticated(method, path)

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current().handle(method, path, headers, body, csrf_token=csrf_token)
