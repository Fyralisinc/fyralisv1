import threading
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Annotated, TypeVar

from pydantic import Field, ValidationError, field_validator

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_notion_trial_configuration,
    build_slack_trial_configuration,
    write_private_contract,
)
from fyralis.app.trial_onboarding_oauth import (
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthConnectionV1,
    TrialOAuthCoordinator,
    TrialOAuthProvider,
    TrialOAuthSettingsV1,
    TrialSecretStore,
)
from fyralis.connectors import (
    NotionAcquisitionError,
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
    NotionDiscoveryResultV1,
    NotionInstallationConfigV1,
    SlackAcquisitionError,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SlackInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import Contract, TenantId

_MAX_CONFIGURATION_BYTES = 1_048_576
_Configuration = TypeVar("_Configuration", bound=Contract)


class TrialOnboardingConfigV1(Contract):
    oauth: TrialOAuthSettingsV1
    tenant_id: TenantId
    output_directory: Path
    installation_generation: Annotated[int, Field(ge=1)] = 1
    slack_oldest_timestamp: str
    notion_version: str = "2022-06-28"

    @field_validator("output_directory")
    @classmethod
    def output_is_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("trial onboarding output directory must be absolute")
        return value

    @field_validator("slack_oldest_timestamp")
    @classmethod
    def slack_history_boundary_is_positive(cls, value: str) -> str:
        try:
            valid = Decimal(value) > 0
        except Exception as error:
            raise ValueError("Slack oldest timestamp must be a positive timestamp") from error
        if not valid:
            raise ValueError("Slack oldest timestamp must be greater than zero")
        return value


class TrialOnboardingSnapshotV1(Contract):
    slack: SlackDiscoveryResultV1 | None = None
    notion: NotionDiscoveryResultV1 | None = None


class TrialOnboardingSaveResultV1(Contract):
    slack_configuration_path: Path | None = None
    notion_configuration_path: Path | None = None


class TrialOnboardingService:
    """In-memory, disposable OAuth/discovery session; generated configs remain disabled."""

    def __init__(
        self,
        configuration: TrialOnboardingConfigV1,
        oauth: TrialOAuthCoordinator,
        secrets_store: TrialSecretStore,
        credential_refresh: Mapping[TrialOAuthProvider, Callable[[], SourceRuntimeCredentialV1]]
        | None = None,
    ) -> None:
        self._configuration = configuration
        self._oauth = oauth
        self._secrets = secrets_store
        self._credential_refresh = dict(credential_refresh or {})
        self._slack: SlackDiscoveryResultV1 | None = None
        self._notion: NotionDiscoveryResultV1 | None = None
        self._lock = threading.Lock()

    def begin(self, provider: TrialOAuthProvider) -> str:
        return self._oauth.begin(provider)

    def deny(self, provider: TrialOAuthProvider, *, state: str, error: str) -> None:
        self._oauth.deny(provider, state=state, error=error)

    def complete(
        self,
        provider: TrialOAuthProvider,
        *,
        state: str,
        code: str,
    ) -> TrialOnboardingSnapshotV1:
        connection = self.complete_authorization(provider, state=state, code=code)
        return self.verify_authority(provider, connection.external_installation_id)

    def complete_authorization(
        self,
        provider: TrialOAuthProvider,
        *,
        state: str,
        code: str,
    ) -> TrialOAuthConnectionV1:
        """Exchange and custody the grant without depending on secret projection latency."""

        return self._oauth.complete(provider, state=state, code=code)

    def verify_authority(
        self,
        provider: TrialOAuthProvider,
        expected_workspace_identity: str,
    ) -> TrialOnboardingSnapshotV1:
        """Discover provider authority after the custodied grant reaches its mount."""

        if provider == "slack":
            slack_inventory = self._discover_slack()
            if slack_inventory.workspace_id != expected_workspace_identity:
                raise TrialOnboardingError("Slack discovery returned a different workspace")
            with self._lock:
                self._slack = slack_inventory
        else:
            notion_inventory = self._discover_notion()
            if notion_inventory.workspace_identity != expected_workspace_identity:
                raise TrialOnboardingError("Notion discovery returned a different workspace")
            with self._lock:
                self._notion = notion_inventory
        return self.snapshot()

    def recompose_existing(
        self,
        provider: TrialOAuthProvider,
        *,
        expected_workspace_identity: str,
        selected_scope_ids: frozenset[str] = frozenset(),
    ) -> TrialOnboardingSaveResultV1:
        """Rebuild process-local discovery from existing token/config authority.

        OAuth state and discovery inventories deliberately remain process-local. A restart resolves
        the already stored provider token, rediscovers the workspace and, when scope was selected,
        exact-checks the existing disabled configuration without rewriting it.
        """

        try:
            if provider == "slack":
                slack_inventory = self._discover_slack()
                if slack_inventory.workspace_id != expected_workspace_identity:
                    raise TrialOnboardingError(
                        "Slack restart discovery returned a different workspace"
                    )
                slack_path = None
                if selected_scope_ids:
                    slack_path = self._configuration.output_directory / "slack-installation.json"
                    actual_slack = self._read_configuration(
                        slack_path, SlackInstallationConfigV1
                    )
                    restricted_compartments = {
                        item.channel_id: item.access.required_compartments
                        for item in actual_slack.selected_conversations
                        if item.conversation_kind != "public_channel"
                    }
                    expected_slack = build_slack_trial_configuration(
                        slack_inventory,
                        selected_conversation_ids=selected_scope_ids,
                        tenant_id=self._configuration.tenant_id,
                        source_instance_id=f"trial-slack-{slack_inventory.workspace_id}",
                        connector_installation_id=f"trial-slack-{slack_inventory.workspace_id}",
                        installation_generation=self._configuration.installation_generation,
                        credential_variable_name=SLACK_TOKEN_VARIABLE,
                        oldest_timestamp=self._configuration.slack_oldest_timestamp,
                        base_url=self._configuration.oauth.slack_api_origin,
                        restricted_compartments=restricted_compartments,
                    )
                    if actual_slack != expected_slack:
                        raise TrialOnboardingError(
                            "Slack restart configuration does not match durable authority"
                        )
                with self._lock:
                    self._slack = slack_inventory
                return TrialOnboardingSaveResultV1(slack_configuration_path=slack_path)
            if provider == "notion":
                notion_inventory = self._discover_notion()
                if notion_inventory.workspace_identity != expected_workspace_identity:
                    raise TrialOnboardingError(
                        "Notion restart discovery returned a different workspace"
                    )
                notion_path = None
                if selected_scope_ids:
                    notion_path = self._configuration.output_directory / "notion-installation.json"
                    actual_notion = self._read_configuration(
                        notion_path, NotionInstallationConfigV1
                    )
                    expected_notion = build_notion_trial_configuration(
                        notion_inventory,
                        selected_page_ids=selected_scope_ids,
                        tenant_id=self._configuration.tenant_id,
                        source_instance_id=(f"trial-notion-{notion_inventory.workspace_identity}"),
                        connector_installation_id=(
                            f"trial-notion-{notion_inventory.workspace_identity}"
                        ),
                        installation_generation=self._configuration.installation_generation,
                        credential_variable_name=NOTION_TOKEN_VARIABLE,
                        base_url=self._configuration.oauth.notion_api_origin,
                        notion_version=self._configuration.notion_version,
                        page_compartments={
                            item.page_id: item.access.required_compartments
                            for item in actual_notion.selected_pages
                        },
                    )
                    if actual_notion != expected_notion:
                        raise TrialOnboardingError(
                            "Notion restart configuration does not match durable authority"
                        )
                with self._lock:
                    self._notion = notion_inventory
                return TrialOnboardingSaveResultV1(notion_configuration_path=notion_path)
        except TrialOnboardingError:
            raise
        except (
            NotionAcquisitionError,
            OSError,
            SlackAcquisitionError,
            ValidationError,
            ValueError,
        ) as error:
            raise TrialOnboardingError("source restart recomposition failed safely") from error
        raise PermissionError("trial onboarding provider is unsupported")

    def snapshot(self) -> TrialOnboardingSnapshotV1:
        with self._lock:
            return TrialOnboardingSnapshotV1(slack=self._slack, notion=self._notion)

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
        slack_restricted_compartments: Mapping[str, frozenset[str]] | None = None,
        notion_page_compartments: Mapping[str, frozenset[str]] | None = None,
    ) -> TrialOnboardingSaveResultV1:
        snapshot = self.snapshot()
        slack_path: Path | None = None
        notion_path: Path | None = None
        if slack_conversation_ids:
            if snapshot.slack is None:
                raise TrialOnboardingError("Slack must be connected before selecting resources")
            slack = build_slack_trial_configuration(
                snapshot.slack,
                selected_conversation_ids=slack_conversation_ids,
                tenant_id=self._configuration.tenant_id,
                source_instance_id=f"trial-slack-{snapshot.slack.workspace_id}",
                connector_installation_id=f"trial-slack-{snapshot.slack.workspace_id}",
                installation_generation=self._configuration.installation_generation,
                credential_variable_name=SLACK_TOKEN_VARIABLE,
                oldest_timestamp=self._configuration.slack_oldest_timestamp,
                base_url=self._configuration.oauth.slack_api_origin,
                restricted_compartments=slack_restricted_compartments,
            )
            slack_path = self._configuration.output_directory / "slack-installation.json"
            write_private_contract(slack_path, slack)
        if notion_page_ids:
            if snapshot.notion is None:
                raise TrialOnboardingError("Notion must be connected before selecting resources")
            notion = build_notion_trial_configuration(
                snapshot.notion,
                selected_page_ids=notion_page_ids,
                tenant_id=self._configuration.tenant_id,
                source_instance_id=f"trial-notion-{snapshot.notion.workspace_identity}",
                connector_installation_id=f"trial-notion-{snapshot.notion.workspace_identity}",
                installation_generation=self._configuration.installation_generation,
                credential_variable_name=NOTION_TOKEN_VARIABLE,
                base_url=self._configuration.oauth.notion_api_origin,
                notion_version=self._configuration.notion_version,
                page_compartments=notion_page_compartments,
            )
            notion_path = self._configuration.output_directory / "notion-installation.json"
            write_private_contract(notion_path, notion)
        if slack_path is None and notion_path is None:
            raise TrialOnboardingError("select at least one discovered resource")
        return TrialOnboardingSaveResultV1(
            slack_configuration_path=slack_path,
            notion_configuration_path=notion_path,
        )

    def _discover_slack(self) -> SlackDiscoveryResultV1:
        return SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=self._configuration.oauth.slack_api_origin,
                include_private_channels=True,
                include_direct_messages=True,
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=self._secrets.resolve(SLACK_TOKEN_VARIABLE)),
            credential_refresh=self._credential_refresh.get("slack"),
        ).discover()

    def _discover_notion(self) -> NotionDiscoveryResultV1:
        return NotionDiscoveryClientV1(
            NotionDiscoveryConfigV1(
                base_url=self._configuration.oauth.notion_api_origin,
                notion_version=self._configuration.notion_version,
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=self._secrets.resolve(NOTION_TOKEN_VARIABLE)),
            credential_refresh=self._credential_refresh.get("notion"),
        ).discover()

    @staticmethod
    def _read_configuration(path: Path, contract: type[_Configuration]) -> _Configuration:
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise TrialOnboardingError("source restart configuration is unavailable")
        stat = path.stat()
        if stat.st_mode & 0o077 or stat.st_size > _MAX_CONFIGURATION_BYTES:
            raise TrialOnboardingError("source restart configuration is not protected")
        return contract.model_validate_json(path.read_bytes(), strict=True)


__all__ = [
    "TrialOnboardingConfigV1",
    "TrialOnboardingSaveResultV1",
    "TrialOnboardingService",
    "TrialOnboardingSnapshotV1",
]
