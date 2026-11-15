"""Concrete native canary and activation callbacks for Slack/Notion onboarding."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypeVar

from pydantic import SecretStr, ValidationError

from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_slack_canary import capture_slack_onboarding_canary_v1
from fyralis.app.trial_onboarding_oauth import TrialOAuthProvider
from fyralis.connectors import (
    NotionAcquisitionError,
    NotionClientV1,
    NotionInstallationConfigV1,
    SlackAcquisitionError,
    SlackInstallationConfigV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import TrialCustodyError
from fyralis.foundation import Contract

ResolveOnboardingSecret = Callable[[str], SecretStr]
_MAX_CONFIGURATION_BYTES = 1_048_576
_Configuration = TypeVar("_Configuration", bound=Contract)
_InstallationConfiguration = SlackInstallationConfigV1 | NotionInstallationConfigV1


class SlackNotionNativeOnboardingOperationsV1:
    """Run bounded native probes and enable the exact reviewed configuration.

    The caller owns secret storage. This class receives only a resolver and never persists or
    returns secret bytes. Activation writes a separate enabled contract; it does not start capture.
    """

    def __init__(
        self,
        *,
        resolve_secret: ResolveOnboardingSecret,
        activation_directory: Path,
        credential_refresh: Mapping[TrialOAuthProvider, Callable[[], SourceRuntimeCredentialV1]]
        | None = None,
    ) -> None:
        if not activation_directory.is_absolute():
            raise ValueError("source activation directory must be absolute")
        if activation_directory.exists() and (
            activation_directory.is_symlink() or not activation_directory.is_dir()
        ):
            raise ValueError("source activation directory is invalid")
        self._resolve_secret = resolve_secret
        self._activation_directory = activation_directory
        self._credential_refresh = dict(credential_refresh or {})

    def run_bounded_canary(
        self,
        provider: TrialOAuthProvider,
        configuration_path: Path,
        item_limit: int,
    ) -> int:
        try:
            if provider == "slack":
                slack_configuration = self._read(configuration_path, SlackInstallationConfigV1)
                root = Path(
                    tempfile.mkdtemp(
                        prefix=f"slack-canary-g{slack_configuration.installation_generation}-",
                        dir=configuration_path.parent,
                    )
                )
                return capture_slack_onboarding_canary_v1(
                    configuration=slack_configuration,
                    credential=self._credential(
                        slack_configuration.credential_reference.variable_name
                    ),
                    root=root,
                    current_configuration=lambda: self._read(
                        configuration_path, SlackInstallationConfigV1
                    ),
                    item_limit=item_limit,
                    credential_refresh=self._credential_refresh.get("slack"),
                )
            if provider == "notion":
                notion_configuration = self._read(configuration_path, NotionInstallationConfigV1)
                return NotionClientV1(
                    notion_configuration,
                    self._credential(notion_configuration.credential_reference.variable_name),
                    credential_refresh=self._credential_refresh.get("notion"),
                ).probe_disabled_selection(item_limit=item_limit)
        except (
            NotionAcquisitionError,
            OSError,
            SlackAcquisitionError,
            TrialCustodyError,
            ValidationError,
            ValueError,
        ) as error:
            raise TrialOnboardingError("source bounded canary failed safely") from error
        raise PermissionError("source onboarding provider does not match native operations")

    def activate_installation(
        self,
        provider: TrialOAuthProvider,
        configuration_path: Path,
        installation_generation: int,
        authority_reference: str,
    ) -> None:
        try:
            activated: Contract
            if provider == "slack":
                slack_configuration = self._read(configuration_path, SlackInstallationConfigV1)
                self._validate_activation(
                    enabled=slack_configuration.enabled,
                    actual_generation=slack_configuration.installation_generation,
                    expected_generation=installation_generation,
                    actual_authority=slack_configuration.expected_workspace_id,
                    expected_authority=authority_reference,
                )
                filename = "slack-installation.json"
                activated = slack_configuration.model_copy(update={"enabled": True})
            elif provider == "notion":
                notion_configuration = self._read(configuration_path, NotionInstallationConfigV1)
                self._validate_activation(
                    enabled=notion_configuration.enabled,
                    actual_generation=notion_configuration.installation_generation,
                    expected_generation=installation_generation,
                    actual_authority=notion_configuration.expected_workspace_identity,
                    expected_authority=authority_reference,
                )
                filename = "notion-installation.json"
                activated = notion_configuration.model_copy(update={"enabled": True})
            else:
                raise PermissionError("source onboarding provider does not match native operations")
            write_private_contract(
                self._activation_directory / filename,
                activated,
            )
        except PermissionError:
            raise
        except (OSError, ValidationError, ValueError) as error:
            raise TrialOnboardingError("source activation failed safely") from error

    def validate_active_installation(
        self,
        provider: TrialOAuthProvider,
        configuration_path: Path,
        installation_generation: int,
        authority_reference: str,
    ) -> None:
        """Verify the enabled artifact is exactly the reviewed disabled contract."""

        try:
            if provider == "slack":
                disabled_slack = self._read(configuration_path, SlackInstallationConfigV1)
                enabled_slack = self._read(
                    self._activation_directory / "slack-installation.json",
                    SlackInstallationConfigV1,
                )
                self._validate_active_pair(
                    disabled=disabled_slack,
                    enabled=enabled_slack,
                    installation_generation=installation_generation,
                    actual_authority=disabled_slack.expected_workspace_id,
                    authority_reference=authority_reference,
                )
            elif provider == "notion":
                disabled_notion = self._read(configuration_path, NotionInstallationConfigV1)
                enabled_notion = self._read(
                    self._activation_directory / "notion-installation.json",
                    NotionInstallationConfigV1,
                )
                self._validate_active_pair(
                    disabled=disabled_notion,
                    enabled=enabled_notion,
                    installation_generation=installation_generation,
                    actual_authority=disabled_notion.expected_workspace_identity,
                    authority_reference=authority_reference,
                )
            else:
                raise PermissionError("source onboarding provider does not match native operations")
        except PermissionError:
            raise
        except (OSError, ValidationError, ValueError) as error:
            raise TrialOnboardingError(
                "source active installation validation failed safely"
            ) from error

    @classmethod
    def _validate_active_pair(
        cls,
        *,
        disabled: _InstallationConfiguration,
        enabled: _InstallationConfiguration,
        installation_generation: int,
        actual_authority: str,
        authority_reference: str,
    ) -> None:
        cls._validate_activation(
            enabled=disabled.enabled,
            actual_generation=disabled.installation_generation,
            expected_generation=installation_generation,
            actual_authority=actual_authority,
            expected_authority=authority_reference,
        )
        if enabled != disabled.model_copy(update={"enabled": True}):
            raise ValueError("source enabled configuration does not match reviewed authority")

    def _credential(self, variable_name: str) -> SourceRuntimeCredentialV1:
        secret = self._resolve_secret(variable_name)
        if not isinstance(secret, SecretStr):
            raise ValueError("source secret resolver returned an invalid credential")
        return SourceRuntimeCredentialV1(secret=secret)

    @staticmethod
    def _read(
        path: Path,
        contract: type[_Configuration],
    ) -> _Configuration:
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise ValueError("source disabled configuration is invalid")
        stat = path.stat()
        if stat.st_mode & 0o077:
            raise ValueError("source disabled configuration permissions are too broad")
        if stat.st_size > _MAX_CONFIGURATION_BYTES:
            raise ValueError("source disabled configuration exceeded byte bound")
        return contract.model_validate_json(path.read_bytes(), strict=True)

    @staticmethod
    def _validate_activation(
        *,
        enabled: bool,
        actual_generation: int,
        expected_generation: int,
        actual_authority: str,
        expected_authority: str,
    ) -> None:
        if enabled:
            raise ValueError("source activation input must remain disabled")
        if actual_generation != expected_generation:
            raise ValueError("source activation generation does not match")
        if actual_authority != expected_authority:
            raise ValueError("source activation authority does not match")


__all__ = [
    "ResolveOnboardingSecret",
    "SlackNotionNativeOnboardingOperationsV1",
]
