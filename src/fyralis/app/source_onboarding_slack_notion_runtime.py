"""Strict Slack/Notion composition for the deployed Sources executable."""

from __future__ import annotations

import json
import secrets
import uuid
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.notion_app_credentials import (
    NotionAppConfigurationError,
    NotionAppCredentialConfigV1,
    NotionAppCredentialStoreV1,
)
from fyralis.app.notion_coverage_state import NotionCoverageAwaitingCapture, NotionCoverageSummaryV1
from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.app.notion_webhook_configuration import NotionWebhookRuntimeConfigV1
from fyralis.app.notion_webhook_runtime import compose_notion_webhook_runtime_v1
from fyralis.app.slack_app_credentials import (
    SlackAppConfigurationError,
    SlackAppCredentialConfigV1,
    SlackAppCredentialStoreV1,
    SlackAppCredentialsV1,
)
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
from fyralis.app.source_oauth_credential_manager import (
    SourceOAuthCredentialManagerV1,
    SourceOAuthCredentialRefreshError,
)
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
    NotionCanaryReviewValidationError,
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
    notion_identity_from_bundle_v1,
    notion_token_bundle_v1,
    slack_access_token_from_bundle,
    slack_token_bundle_expiration,
)
from fyralis.connectors import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion.discovery import NotionDiscoveryAuthenticationError
from fyralis.connectors.notion.governed import notion_acquisition_installation_v1
from fyralis.connectors.notion.managed_acquisition import managed_notion_acquisition_installation_v2
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.notion.types import NotionInstallationAuthorityV1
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
    # Internal sentinels satisfy the unchanged component settings contract only.
    # Guided issuance always requires the acknowledged provider app loader.
    slack_client_id: str = "unconfigured"
    notion_client_id: str = "unconfigured"
    slack_client_secret_reference: EnvironmentSecretReferenceV1 = EnvironmentSecretReferenceV1(
        variable_name="SLACK_CLIENT_SECRET"
    )
    slack_signing_secret_reference: EnvironmentSecretReferenceV1 = EnvironmentSecretReferenceV1(
        variable_name="SLACK_SIGNING_SECRET"
    )
    notion_client_secret_reference: EnvironmentSecretReferenceV1 = EnvironmentSecretReferenceV1(
        variable_name="NOTION_CLIENT_SECRET"
    )
    slack_token: SlackNotionTokenTargetV1
    slack_signing_secret: SlackNotionTokenTargetV1
    notion_token: SlackNotionTokenTargetV1
    notion_webhook: NotionWebhookRuntimeConfigV1 | None = None
    notion_app: NotionAppCredentialConfigV1 | None = None
    slack_app: SlackAppCredentialConfigV1 | None = None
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
        for source, app, client_id in (
            ("slack", self.slack_app, self.slack_client_id),
            ("notion", self.notion_app, self.notion_client_id),
        ):
            if app is None and (
                f"{source}_client_id" not in self.model_fields_set
                or client_id == "unconfigured"
                or not client_id.strip()
            ):
                raise ValueError(
                    f"{source.title()} requires a guided app or explicit legacy Client ID"
                )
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
        if self.notion_webhook is not None:
            webhook = self.notion_webhook
            if webhook.secret_target.namespace != self.notion_token.secret_namespace:
                raise ValueError("Notion webhook Secret must use the approved source namespace")
            if (webhook.secret_target.namespace, webhook.secret_target.secret_name) in {
                (token.secret_namespace, token.secret_name)
                for token in (self.slack_token, self.slack_signing_secret, self.notion_token)
            }:
                raise ValueError("Notion webhook requires a dedicated Secret")
            if (
                webhook.secret_mount_root.resolve()
                in {
                    token.secret_mount_root.resolve()
                    for token in (self.slack_token, self.slack_signing_secret, self.notion_token)
                }
                or webhook.secret_mount_root.resolve() / webhook.secret_target.secret_key
                in projected_files
            ):
                raise ValueError("Notion webhook requires a separate projected mount")
        if self.notion_app is not None:
            app = self.notion_app
            forbidden = {
                (token.secret_namespace, token.secret_name)
                for token in (self.slack_token, self.slack_signing_secret, self.notion_token)
            }
            if self.notion_webhook is not None:
                target = self.notion_webhook.secret_target
                forbidden.add((target.namespace, target.secret_name))
            if (
                app.secret_target.namespace != self.notion_token.secret_namespace
                or (app.secret_target.namespace, app.secret_target.secret_name) in forbidden
            ):
                raise ValueError("Notion app requires a dedicated Secret in the approved namespace")
            if app.secret_mount_root.resolve() in {
                token.secret_mount_root.resolve()
                for token in (self.slack_token, self.slack_signing_secret, self.notion_token)
            } or (
                self.notion_webhook is not None
                and app.secret_mount_root.resolve()
                == self.notion_webhook.secret_mount_root.resolve()
            ):
                raise ValueError("Notion app requires a separate projected mount")
        if self.slack_app is not None:
            slack_app_config = self.slack_app
            others = [self.notion_app, self.notion_webhook]
            if (
                self.notion_app is not None
                and slack_app_config.state_directory.resolve()
                == self.notion_app.state_directory.resolve()
            ):
                raise ValueError("Slack and Notion require separate app state directories")
            if slack_app_config.secret_target.namespace != self.slack_token.secret_namespace or (
                slack_app_config.secret_target.namespace,
                slack_app_config.secret_target.secret_name,
            ) in {
                (t.secret_namespace, t.secret_name)
                for t in (self.slack_token, self.slack_signing_secret, self.notion_token)
            } | {
                (a.secret_target.namespace, a.secret_target.secret_name)
                for a in others
                if a is not None
            }:
                raise ValueError("Slack app requires a dedicated Secret in the approved namespace")
            if slack_app_config.secret_mount_root.resolve() in {
                t.secret_mount_root.resolve()
                for t in (self.slack_token, self.slack_signing_secret, self.notion_token)
            } | {a.secret_mount_root.resolve() for a in others if a is not None}:
                raise ValueError("Slack app requires a separate projected mount")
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


def notion_runtime_generation_v1(
    configuration: SlackNotionSourceOnboardingRuntimeConfigV1, generation: int
) -> SlackNotionSourceOnboardingRuntimeConfigV1:
    """Namespace a reviewed Notion successor without rewriting its predecessor artifacts."""
    return slack_runtime_generation_v1(configuration, generation)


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

    def put_notion_tokens(
        self,
        access_token: SecretStr,
        refresh_token: SecretStr,
        *,
        workspace_id: str | None = None,
        bot_id: str | None = None,
    ) -> None:
        self._put_provider_value(
            "notion",
            notion_token_bundle_v1(
                access_token.get_secret_value(),
                refresh_token.get_secret_value(),
                workspace_id=workspace_id,
                bot_id=bot_id,
            ),
        )

    def notion_identity(self) -> tuple[str, str] | None:
        self._validate("notion")
        return notion_identity_from_bundle_v1(self.resolve_bundle("notion"))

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
        versions = self._versions.get(provider)
        if versions is not None:
            now = datetime.now(UTC)
            for version in (versions.pending(), versions.active()):
                if version is not None:
                    versions.require_reconnect(version.credential_version, now=now)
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
        identities: dict[TrialOAuthProvider, str | None] = {
            cast(TrialOAuthProvider, provider): (
                f"trial-{provider}-{workspace}" if workspace is not None else None
            )
            for provider, workspace in (
                ("slack", configuration.expected_slack_workspace_id),
                ("notion", configuration.expected_notion_workspace_id),
            )
        }

        def latest(provider: TrialOAuthProvider) -> int:
            if identities[provider] is None:
                discovered = store.load_single_with_prefix(
                    connector_installation_prefix=f"trial-{provider}-",
                    installation_generation=configuration.installation_generation,
                )
                if discovered is not None:
                    identities[provider] = discovered.snapshot.connector_installation_id
            installation_id = identities[provider]
            return (
                configuration.installation_generation
                if installation_id is None
                else store.latest_generation(
                    connector_installation_id=installation_id,
                    minimum_generation=configuration.installation_generation,
                )
            )

        def validate_generation(provider: TrialOAuthProvider, generation: int) -> None:
            if latest(provider) != generation:
                raise TrialOnboardingError(
                    f"{provider.title()} generation is stale; return to current setup"
                )

        def validate_credential(provider: TrialOAuthProvider) -> None:
            validate_generation(provider, configuration.installation_generation)
            if provider == "notion" and notion_app is not None:
                notion_app.load()
            if provider == "slack" and slack_app is not None:
                slack_app.load()
            installation_id = identities[provider]
            if installation_id is not None:
                saved = store.load(
                    connector_installation_id=installation_id,
                    installation_generation=configuration.installation_generation,
                )
                if (
                    saved is not None
                    and saved.snapshot.state is SourceConnectionStateV1.DISCONNECTED
                ):
                    raise TrialOnboardingError(
                        f"{provider.title()} predecessor credentials are fenced"
                    )

        providers = tuple(
            provider
            for provider in _providers
            if latest(provider) == configuration.installation_generation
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
        notion_app = (
            None
            if configuration.notion_app is None
            else NotionAppCredentialStoreV1(
                configuration.notion_app,
                tenant_id=tenant_id,
                connector_installation_id=identities["notion"],
                installation_generation=configuration.installation_generation,
                origin=origin,
                store=store,
                patch_secret=secret_patch,
            )
        )

        slack_app = (
            None
            if configuration.slack_app is None
            else SlackAppCredentialStoreV1(
                configuration.slack_app,
                tenant_id=tenant_id,
                connector_installation_id=identities["slack"],
                installation_generation=configuration.installation_generation,
                origin=origin,
                store=store,
                patch_secret=secret_patch,
            )
        )

        signing_secret_store = KubernetesSourceCredentialStoreV1(
            targets={"slack_signing": configuration.slack_signing_secret.target()},
            patch_secret=secret_patch,
        )

        def ensure_slack_signing_secret() -> None:
            # Setup must remain reachable before the administrator supplies the distinct
            # signing secret. Content review and activation still require its real custody.
            app = slack_app.load() if slack_app is not None else None
            client_id = app.client_id if app else configuration.slack_client_id
            signing_secret_store.put(
                source_key="slack_signing",
                connector_installation_id=f"slack-app-{client_id}",
                installation_generation=configuration.installation_generation,
                credential=app.signing_secret
                if app
                else SecretStr(resolve_app_secret(configuration.slack_signing_secret_reference)),
            )

        if slack_app is None and environment.get(
            configuration.slack_signing_secret_reference.variable_name
        ):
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
            notion_app=None if notion_app is None else notion_app.load,
            slack_app=None if slack_app is None else slack_app.load,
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
                try:
                    return manager(provider).credential(force_refresh=True)
                except SourceOAuthCredentialRefreshError as error:
                    if provider == "notion" and tokens.versions(provider).active() is None:
                        raise NotionDiscoveryAuthenticationError(
                            "Notion credential requires administrator reconnect"
                        ) from error
                    raise

            return refresh_credential

        refresh = {provider: refresh_for(provider) for provider in providers}
        operations = SlackNotionNativeOnboardingOperationsV1(
            resolve_secret=tokens.resolve,
            activation_directory=configuration.activation_directory,
            credential_refresh=refresh,
            validate_provider=validate_credential,
        )

        def run_bounded_canary(provider: TrialOAuthProvider, path: Path, limit: int) -> int:
            validate_credential(provider)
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
            configuration.trial_configuration(tenant_id, origin).model_copy(
                update={"notion_version": "2025-09-03"}
            ),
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
            if identities[provider] is not None and identities[provider] != installation_id:
                raise TrialOAuthError("OAuth workspace differs from the saved installation")
            identities[provider] = installation_id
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
            validate_canary_review=operations.validate_canary_review,
            create_lifecycle=create_lifecycle,
            disconnect_installation=lambda provider: (
                oauth.uninstall_slack(manager("slack").credential().secret)
                if provider == "slack"
                else oauth.revoke_notion(manager("notion").credential().secret)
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
                except NotionCanaryReviewValidationError:
                    lifecycle.require_action(
                        installation_generation=configuration.installation_generation
                    )
                    self.bridge.recompose(provider, lifecycle=lifecycle)
                except (TrialOnboardingError, SourceOAuthCredentialRefreshError) as error:
                    terminal_credential = isinstance(
                        error.__cause__,
                        (SlackDiscoveryAuthenticationError, NotionDiscoveryAuthenticationError),
                    ) or (
                        isinstance(error, SourceOAuthCredentialRefreshError)
                        and tokens.versions(provider).active() is None
                    )
                    if (
                        lifecycle.snapshot.state
                        not in {
                            SourceConnectionStateV1.ACTIVE,
                            SourceConnectionStateV1.HEALTHY,
                        }
                        or not terminal_credential
                    ):
                        raise
                    # The provider definitively denied this credential. Persist the fence once;
                    # later setup GETs/restarts attach ACTION_REQUIRED without another auth.test.
                    lifecycle.require_action(
                        installation_generation=configuration.installation_generation
                    )
                    versions = tokens.versions(provider)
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

        def project_slack_signing(app: SlackAppCredentialsV1) -> None:
            signing_secret_store.put(
                source_key="slack_signing",
                connector_installation_id=f"slack-app-{app.client_id}",
                installation_generation=configuration.installation_generation,
                credential=app.signing_secret,
            )

        def configure_slack_app(**values: object) -> None:
            if slack_app is None:
                raise SlackAppConfigurationError("Guided Slack app setup is not configured.")
            app = slack_app.configure(
                client_id=cast(str, values["client_id"]),
                client_secret=cast(SecretStr, values["client_secret"]),
                signing_secret=cast(SecretStr, values["signing_secret"]),
            )
            project_slack_signing(app)

        def create_slack_app_automatically(token: SecretStr) -> None:
            from fyralis.app.slack_app_creation import create_slack_app

            if slack_app is None:
                raise SlackAppConfigurationError("Guided Slack app setup is not configured.")
            app = slack_app.create_from_configuration_token(
                token,
                create=lambda value: create_slack_app(
                    value, origin=origin, app_name=slack_app.creation_app_name
                ),
            )
            project_slack_signing(app)

        def reuse_slack_app() -> None:
            if slack_app is None:
                raise SlackAppConfigurationError("Guided Slack app setup is not configured.")
            app = slack_app.reuse_previous(
                predecessor_generation=configuration.installation_generation - 1,
                legacy_client_id=configuration.slack_client_id,
                legacy_client_secret=SecretStr(
                    environment.get(configuration.slack_client_secret_reference.variable_name, "")
                ),
                legacy_signing_secret=SecretStr(
                    environment.get(configuration.slack_signing_secret_reference.variable_name, "")
                ),
            )
            project_slack_signing(app)

        def slack_app_preflight() -> str | None:
            if slack_app is None:
                return None
            try:
                app = slack_app.load()
                target = configuration.slack_signing_secret.target()
                mounted = MountedKubernetesSourceCredentialResolverV1(
                    targets={"slack_signing": target},
                    mount_roots={
                        "slack_signing": configuration.slack_signing_secret.secret_mount_root
                    },
                )
                reference = SourceSecretReferenceV1(
                    secret_id=(
                        f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
                    )
                )
                if (
                    mounted.resolve(reference).get_secret_value()
                    != app.signing_secret.get_secret_value()
                ):
                    return "Slack Signing Secret projection is pending. Retry setup shortly."
            except (SlackAppConfigurationError, SourceCredentialProjectionPendingError) as error:
                return str(error)
            except SourceCredentialCustodyError:
                return "Slack Signing Secret projection is pending. Retry setup shortly."
            return None

        def notion_app_preflight() -> str | None:
            if notion_app is not None:
                try:
                    notion_app.load()
                except (
                    NotionAppConfigurationError,
                    SourceCredentialProjectionPendingError,
                ) as error:
                    return str(error)
                return None
            client_id = settings.notion_client_id
            valid_id = bool(client_id.strip())
            if settings.notion_api_origin == "https://api.notion.com":
                try:
                    valid_id = uuid.UUID(client_id).int != 0
                except (ValueError, AttributeError):
                    valid_id = False
            variable = configuration.notion_client_secret_reference.variable_name
            secret = environment.get(variable, "")
            if not valid_id or not secret or len(secret) > 4096:
                return (
                    "Notion app setup is incomplete. Configure the provider-issued Client ID "
                    f"and the Client secret in protected deployment reference {variable}, "
                    "then restart this onboarding workload. No authorization was started."
                )
            return None

        def reuse_notion_app() -> None:
            if notion_app is None:
                raise NotionAppConfigurationError("Guided Notion app setup is not configured.")
            notion_app.reuse_previous(
                predecessor_generation=configuration.installation_generation - 1,
                legacy_client_id=configuration.notion_client_id,
                legacy_client_secret=SecretStr(
                    environment.get(configuration.notion_client_secret_reference.variable_name, "")
                ),
            )

        def notion_current_coverage() -> tuple[NotionCoverageSummaryV1 | None, Mapping[str, str]]:
            # Import lazily: the poll loader consumes the existing runtime configuration models.
            from fyralis.app.source_poll_runtime_environment import (
                load_current_notion_configuration_v1,
            )

            artifact = load_current_notion_configuration_v1(
                configuration, store=store, tenant_id=tenant_id
            )
            if artifact is None:
                raise PermissionError("Notion coverage approved installation is unavailable")
            names = {f"page/{item.page_id}": item.display_name for item in artifact.selected_pages}
            if isinstance(artifact, ManagedNotionInstallationConfigV2):
                names.update(
                    {
                        f"data_source/{item.data_source_id}": item.display_name
                        for item in artifact.selected_data_sources
                    }
                )
                authority = managed_notion_authority_v2(artifact)
                installation = managed_notion_acquisition_installation_v2(
                    authority,
                    authority_digest=notion_authority_digest_v1(authority),
                    credential_reference=tokens.references["notion"].secret_id,
                )
            else:
                page_authority = NotionInstallationAuthorityV1(
                    enabled=artifact.enabled,
                    tenant_id=artifact.tenant_id,
                    source_instance_id=artifact.source_instance_id,
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=artifact.installation_generation,
                    workspace_id=artifact.expected_workspace_identity,
                    selected_pages=artifact.selected_pages,
                )
                installation = notion_acquisition_installation_v1(
                    page_authority,
                    authority_digest=notion_authority_digest_v1(page_authority),
                    credential_reference=tokens.references["notion"].secret_id,
                )
            try:
                summary = store.notion_coverage_store().read_current(installation)
            except NotionCoverageAwaitingCapture:
                return None, names
            return summary, names

        webhook_operator = ContextVar("notion_webhook_operator", default=False)

        def require_webhook_operator() -> None:
            if not webhook_operator.get():
                raise ValueError("Notion webhook setup requires an authenticated operator request")

        notion_webhook = (
            compose_notion_webhook_runtime_v1(
                configuration=configuration,
                tenant_id=tenant_id,
                origin=origin,
                store=store,
                require_operator=require_webhook_operator,
                patch_secret=secret_patch,
            )
            if "notion" in self._slots
            else None
        )

        self.mounted_apps: dict[str, SourceOnboardingMountedApp] = {
            provider: SlackNotionSourceOnboardingHttpApp(
                self.bridge,
                provider=provider,
                installation_generation=configuration.installation_generation,
                origin=origin,
                app_preflight=notion_app_preflight if provider == "notion" else slack_app_preflight,
                slack_app_configure=configure_slack_app
                if provider == "slack" and slack_app is not None
                else None,
                slack_app_create=create_slack_app_automatically
                if provider == "slack" and slack_app is not None
                else None,
                slack_app_creation_status=slack_app.creation_status
                if provider == "slack" and slack_app is not None
                else None,
                slack_app_review_creation=slack_app.review_no_app_created
                if provider == "slack" and slack_app is not None
                else None,
                slack_app_reuse=reuse_slack_app
                if provider == "slack" and slack_app is not None
                else None,
                notion_app_configure=notion_app.configure
                if provider == "notion" and notion_app is not None
                else None,
                notion_app_reuse=reuse_notion_app
                if provider == "notion" and notion_app is not None
                else None,
                notion_webhook_setup=notion_webhook.setup
                if provider == "notion" and notion_webhook
                else None,
                notion_webhook_operator=webhook_operator if provider == "notion" else None,
                notion_webhook_public=bool(notion_webhook and notion_webhook.public_base_url),
                notion_current_coverage=notion_current_coverage if provider == "notion" else None,
                notion_canary_review=(
                    lambda: operations.notion_canary_review(
                        configuration.disabled_configuration_directory / "notion-installation.json"
                    )
                )
                if provider == "notion"
                else None,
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
            for provider in _providers:
                self._mount_current_provider(
                    configuration,
                    provider=provider,
                    tenant_id=tenant_id,
                    origin=origin,
                    environment=environment,
                    store=store,
                    patch_secret=secret_patch,
                )

    def _mount_current_provider(
        self,
        configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
        *,
        provider: TrialOAuthProvider,
        tenant_id: str,
        origin: str,
        environment: Mapping[str, str],
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        cached = self if provider in self._slots else None
        generation = configuration.installation_generation

        def identity() -> str | None:
            workspace = getattr(configuration, f"expected_{provider}_workspace_id")
            if workspace is not None:
                return f"trial-{provider}-{workspace}"
            original = store.load_single_with_prefix(
                connector_installation_prefix=f"trial-{provider}-",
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
                or (saved is not None and saved.snapshot != cached._slots[provider].snapshot)
            ):
                effective = slack_runtime_generation_v1(configuration, latest)
                if installation_id is not None:
                    effective = effective.model_copy(
                        update={
                            f"expected_{provider}_workspace_id": installation_id.removeprefix(
                                f"trial-{provider}-"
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
                    _providers=(provider,),
                )
                generation = latest
            return cached

        def reconnect(expected_generation: int | None = None) -> None:
            runtime = current()
            lifecycle = runtime._slots[provider]._lifecycle
            snapshot = lifecycle.snapshot
            if (
                expected_generation is not None
                and snapshot.installation_generation != expected_generation
            ):
                raise TrialOnboardingError("Notion reconnect generation is stale")
            installation_id = snapshot.connector_installation_id
            if (
                installation_id.startswith("pending-")
                or snapshot.state is SourceConnectionStateV1.SETUP
            ):
                raise TrialOnboardingError("Finish the current source authorization first")
            if provider != "notion" and snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                lifecycle.disconnect(installation_generation=snapshot.installation_generation)
            versions = store.credential_version_store(
                source_key=provider,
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
                raise TrialOnboardingError("Wait for the in-flight source refresh before reconnect")
            if provider == "notion":
                owner = secrets.token_urlsafe(18)
                if active is not None and not versions.claim_refresh(
                    active.credential_version,
                    owner=owner,
                    now=now,
                    lease_expires_at=now + timedelta(minutes=2),
                ):
                    raise TrialOnboardingError(
                        "Wait for the in-flight Notion refresh before reconnect"
                    )
                pending = versions.pending()
                if pending is not None:
                    versions.require_reconnect(pending.credential_version, now=now)
                if active is not None:
                    versions.require_reconnect(
                        active.credential_version, now=now, expected_refresh_owner=owner
                    )
                if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                    lifecycle.disconnect(installation_generation=snapshot.installation_generation)
            else:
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
                mounted = runtime.mounted_apps[provider]
                assert isinstance(mounted, SlackNotionSourceOnboardingHttpApp)
                if provider == "notion":
                    expected_generation = runtime._slots[provider].snapshot.installation_generation

                    def reconnect_current() -> None:
                        reconnect(expected_generation)

                    mounted._reconnect = reconnect_current
                else:
                    mounted._reconnect = reconnect
                apps.clear()
                apps[key] = mounted
            return apps[key]

        # Retain the original app before replacing the floor mount with the delegate.
        app()
        self.bindings[provider] = SourceOnboardingBinding(
            cast(SourceConnectionLifecycleV1, initial._slots[provider]),
            _MountedOAuthActions(),
            lifecycle_provider=lambda: cast(
                SourceConnectionLifecycleV1, current()._slots[provider]
            ),
        )
        self.mounted_apps[provider] = _CurrentOAuthHttpApp(app)


class _CurrentOAuthHttpApp:
    def __init__(self, current: Callable[[], SlackNotionSourceOnboardingHttpApp]) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return SlackNotionSourceOnboardingHttpApp.allows_unauthenticated(method, path)

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current().handle(method, path, headers, body, csrf_token=csrf_token)
