"""Fireflies machine-credential onboarding through the native GraphQL contract."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_fireflies_canary import (
    FirefliesPreviewCanaryReceiptV1,
    capture_fireflies_preview_v1,
    fireflies_canary_configuration_v1,
    verify_fireflies_preview_v1,
)
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    FirefliesCoverageModeV1,
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    FirefliesMalformedResponse,
    FirefliesNormalizationError,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteConfiguration = Callable[[FirefliesInstallationConfigV1], None]
LoadConfiguration = Callable[[], FirefliesInstallationConfigV1]

FIREFLIES_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1(
        "coverage_mode",
        "Coverage mode",
        options=(
            ("principal_accessible", "Meetings accessible to this user"),
            ("enterprise_super_admin_team", "Enterprise super-admin team coverage"),
        ),
    ),
)


class FirefliesMachineCredentialOperationsV1:
    """Source-owned identity, scope, canary and activation operations."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        credential_variable_name: str,
        webhook_signing_secret_variable_name: str,
        webhook_resend_on_change: bool,
        api_url: str = "https://api.fireflies.ai",
        resolve_secret: ResolveSecret,
        write_disabled: WriteConfiguration,
        write_enabled: WriteConfiguration,
        load_disabled: LoadConfiguration | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        canary_directory: Path | None = None,
        load_canary: Callable[[], FirefliesPreviewCanaryReceiptV1] | None = None,
        persist_canary: Callable[[FirefliesPreviewCanaryReceiptV1], None] | None = None,
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._credential_variable_name = credential_variable_name
        self._webhook_signing_secret_variable_name = webhook_signing_secret_variable_name
        self._webhook_resend_on_change = webhook_resend_on_change
        self._api_url = api_url
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._now = now
        self._configuration: FirefliesInstallationConfigV1 | None = None
        self._canary_directory = canary_directory
        self._load_canary = load_canary
        self._persist_canary = persist_canary
        self._canary: FirefliesPreviewCanaryReceiptV1 | None = None
        self._canary_error: str | None = None

    def recover(
        self,
        _reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        configuration = self._configuration_from(
            values, enabled=False, expected_user_id=authority_reference
        )
        if self._load_disabled is None or self._load_disabled() != configuration:
            raise ValueError("Fireflies reviewed disabled configuration is unavailable")
        self._configuration = configuration
        if canary_item_count is not None:
            try:
                if self._load_canary is None:
                    raise ValueError("Fireflies sealed body preview is unavailable")
                self._canary = self._load_canary()
                self.validate_canary()
                if self._canary.item_count != canary_item_count:
                    raise ValueError("Fireflies body preview count differs from lifecycle")
            except (ValueError, OSError):
                self._canary = None
                self._canary_error = (
                    "The previous canary did not verify a sealed human transcript "
                    "body. Read and review a fresh body sample."
                )

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        provisional = self._configuration_from(
            values, enabled=False, expected_user_id="pending-provider-discovery"
        )
        principal = self._client(provisional, reference).discover_principal()
        self._configuration = self._configuration_from(
            values, enabled=False, expected_user_id=principal.user_id
        )
        coverage = self._configuration.coverage_mode.value
        return MachineCredentialProviderResultV1(
            authority_reference=principal.user_id,
            scopes=(MachineCredentialScopeV1(f"coverage:{coverage}", coverage.replace("_", " ")),),
        )

    def bind_scope(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        values: Mapping[str, str],
    ) -> None:
        del reference
        configuration = self._configuration_from(
            values, enabled=False, expected_user_id=authority_reference
        )
        expected = (f"coverage:{configuration.coverage_mode.value}",)
        if authority_reference != configuration.expected_user_id or scope_ids != expected:
            raise ValueError("Fireflies selected scope does not match verified authority")
        self._write_disabled(configuration)
        self._configuration = configuration

    def run_canary(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        configuration = self._require_configuration(authority_reference, scope_ids)
        now = self._now()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Fireflies canary clock must be timezone-aware")
        # The provider query contract encodes millisecond precision. Seal that exact window.
        now = now.replace(microsecond=(now.microsecond // 1000) * 1000)
        self._canary = None
        self._canary_error = None
        directory = self._canary_directory
        if directory is None:
            directory = Path(tempfile.mkdtemp(prefix="fyralis-fireflies-canary-"))
            self._canary_directory = directory
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if (
            not directory.is_absolute()
            or directory.is_symlink()
            or directory.stat().st_mode & 0o077
        ):
            raise ValueError("Fireflies preview custody must use a protected private directory")
        root = Path(tempfile.mkdtemp(prefix=f"review-{self._generation}-", dir=directory))

        def current() -> FirefliesInstallationConfigV1:
            return self._load_disabled() if self._load_disabled is not None else configuration

        try:
            active = fireflies_canary_configuration_v1(configuration, item_limit)
            self._canary = capture_fireflies_preview_v1(
                configuration=configuration,
                client=self._client(active, reference),
                root=root,
                item_limit=item_limit,
                from_date=now - timedelta(days=30),
                to_date=now,
                current_configuration=current,
            )
            if self._persist_canary is not None:
                self._persist_canary(self._canary)
        except (ValueError, FirefliesNormalizationError, FirefliesMalformedResponse) as error:
            self._canary_error = (
                str(error)
                if str(error).startswith("No readable nonempty")
                else (
                    "The Fireflies body could not be parsed or verified for this reviewed scope. "
                    "Check transcript access and retry the canary."
                )
            )
            raise
        except Exception:
            self._canary_error = (
                "The Fireflies body preview could not complete for this reviewed "
                "account. Check credentials and transcript access, then retry."
            )
            raise
        return self._canary.item_count

    def validate_canary(self) -> None:
        if self._canary_error is not None:
            raise ValueError(self._canary_error)
        configuration = self._configuration
        if self._canary is None or configuration is None or self._canary_directory is None:
            raise ValueError(
                "Run a fresh Fireflies human transcript body canary before review or activation"
            )
        try:
            receipt = self._load_canary() if self._load_canary is not None else self._canary
            if receipt != self._canary:
                raise ValueError("Fireflies sealed preview receipt changed; read and review again")
            verify_fireflies_preview_v1(
                configuration=configuration,
                receipt=receipt,
                directory=self._canary_directory,
                current_configuration=self._load_disabled
                if self._load_disabled is not None
                else lambda: configuration,
            )
        except (ValueError, OSError):
            self._canary_error = (
                "The sealed Fireflies body preview is no longer valid for this "
                "reviewed scope. Read and review a fresh body sample."
            )
            raise ValueError(self._canary_error) from None

    def preview_summary(self) -> str | None:
        if self._canary_error is not None:
            return self._canary_error
        if self._canary is None:
            return None
        value = self._canary
        return (
            f"Verified 1 human transcript body: “{value.sample_title}” "
            f"({value.sentence_count} sentences, {value.section_count} parsed sections). "
            f"{value.empty_count} empty candidate(s) skipped within the reviewed bound. "
            "This is a private preview; ingestion starts after activation."
        )

    def preview_failure(self) -> str | None:
        return self._canary_error

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        configuration = self._require_configuration(authority_reference, scope_ids)
        self.validate_canary()
        self._write_enabled(configuration.model_copy(update={"enabled": True}))

    def disconnect(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._require_configuration(authority_reference, scope_ids)

    def _configuration_from(
        self,
        values: Mapping[str, str],
        *,
        enabled: bool,
        expected_user_id: str,
    ) -> FirefliesInstallationConfigV1:
        return FirefliesInstallationConfigV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            enabled=enabled,
            api_url=self._api_url,
            credential_reference=EnvironmentSecretReferenceV1(
                variable_name=self._credential_variable_name
            ),
            webhook_enabled=True,
            webhook_resend_on_change=self._webhook_resend_on_change,
            webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
                variable_name=self._webhook_signing_secret_variable_name
            ),
            expected_user_id=expected_user_id,
            coverage_mode=FirefliesCoverageModeV1(values["coverage_mode"]),
        )

    def _client(
        self, configuration: FirefliesInstallationConfigV1, reference: SourceSecretReferenceV1
    ) -> FirefliesGraphQLClientV1:
        return FirefliesGraphQLClientV1(
            configuration.model_copy(update={"enabled": True}),
            SourceRuntimeCredentialV1(secret=self._resolve_secret(reference)),
        )

    def _require_configuration(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> FirefliesInstallationConfigV1:
        configuration = self._configuration
        if configuration is None:
            raise ValueError("Fireflies disabled configuration is unavailable")
        expected = (f"coverage:{configuration.coverage_mode.value}",)
        if configuration.expected_user_id != authority_reference or scope_ids != expected:
            raise ValueError("Fireflies reviewed authority changed")
        return configuration


__all__ = [
    "FIREFLIES_ONBOARDING_FIELDS_V1",
    "FirefliesMachineCredentialOperationsV1",
]
