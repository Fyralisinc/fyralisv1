import threading
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_notion_trial_configuration,
    build_slack_trial_configuration,
    write_private_contract,
)
from fyralis.app.trial_onboarding_oauth import (
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthCoordinator,
    TrialOAuthProvider,
    TrialOAuthSettingsV1,
    TrialSecretStore,
)
from fyralis.connectors import (
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
    NotionDiscoveryResultV1,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import Contract, TenantId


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
    ) -> None:
        self._configuration = configuration
        self._oauth = oauth
        self._secrets = secrets_store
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
        connection = self._oauth.complete(provider, state=state, code=code)
        if provider == "slack":
            slack_inventory = SlackDiscoveryClientV1(
                SlackDiscoveryConfigV1(
                    base_url=self._configuration.oauth.slack_api_origin,
                    include_private_channels=True,
                    include_direct_messages=True,
                    http_limits=SourceHttpLimitsV1(),
                ),
                SourceRuntimeCredentialV1(secret=self._secrets.resolve(SLACK_TOKEN_VARIABLE)),
            ).discover()
            if slack_inventory.workspace_id != connection.external_installation_id:
                raise TrialOnboardingError("Slack discovery returned a different workspace")
            with self._lock:
                self._slack = slack_inventory
        else:
            notion_inventory = NotionDiscoveryClientV1(
                NotionDiscoveryConfigV1(
                    base_url=self._configuration.oauth.notion_api_origin,
                    notion_version=self._configuration.notion_version,
                    http_limits=SourceHttpLimitsV1(),
                ),
                SourceRuntimeCredentialV1(secret=self._secrets.resolve(NOTION_TOKEN_VARIABLE)),
            ).discover()
            if notion_inventory.workspace_identity != connection.external_installation_id:
                raise TrialOnboardingError("Notion discovery returned a different workspace")
            with self._lock:
                self._notion = notion_inventory
        return self.snapshot()

    def snapshot(self) -> TrialOnboardingSnapshotV1:
        with self._lock:
            return TrialOnboardingSnapshotV1(slack=self._slack, notion=self._notion)

    def save_selection(
        self,
        *,
        slack_conversation_ids: frozenset[str],
        notion_page_ids: frozenset[str],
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
            )
            notion_path = self._configuration.output_directory / "notion-installation.json"
            write_private_contract(notion_path, notion)
        if slack_path is None and notion_path is None:
            raise TrialOnboardingError("select at least one discovered resource")
        return TrialOnboardingSaveResultV1(
            slack_configuration_path=slack_path,
            notion_configuration_path=notion_path,
        )


__all__ = [
    "TrialOnboardingConfigV1",
    "TrialOnboardingSaveResultV1",
    "TrialOnboardingService",
    "TrialOnboardingSnapshotV1",
]
