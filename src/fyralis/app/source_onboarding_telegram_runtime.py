"""Source-owned TDLib composition for the authenticated Sources executable."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_telegram_bridge import TelegramSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_telegram_http import TelegramSourceOnboardingHttpApp
from fyralis.app.telegram_app_credentials import (
    TelegramAppCredentialConfigV1,
    TelegramAppCredentialStoreV1,
    load_telegram_app_environment_v1,
)
from fyralis.app.telegram_current import (
    TelegramCurrentLifecycleStoreV2,
    load_current_telegram_configuration_v2,
    telegram_runtime_generation_v1,
)
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingService,
    read_telegram_installation_v1,
)
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.app.telegram_session_ownership import (
    TelegramSessionAccountMismatchError,
    TelegramSessionBusyError,
    TelegramSessionOwnershipV1,
)
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramInstallationConfigV1,
    TelegramOfficialOwnerProcessTransportV1,
    TelegramOnboardingClientV1,
    load_tdlib_native_pin_v1,
)
from fyralis.connectors.telegram import TelegramProcessTransportV1
from fyralis.connectors.telegram.custody import telegram_raw_page_bundle_v1
from fyralis.connectors.telegram.errors import (
    TelegramAcquisitionError,
    TelegramOwnerDiagnosticError,
    TelegramOwnerFailureCodeV1,
    TelegramOwnerPhaseV1,
)
from fyralis.connectors.telegram.history_policy import TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1
from fyralis.connectors.telegram.normalization import normalize_telegram_raw_page_v1
from fyralis.connectors.telegram.types import (
    TelegramAccountResponseV1,
    TelegramAuthorizationResponseV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    telegram_process_command_bytes_v1,
)
from fyralis.foundation import Contract


class TelegramSourceOnboardingRuntimeConfigV1(Contract):
    app_credentials: TelegramAppCredentialConfigV1 | None = None
    authority_path: Path
    library_path: Path
    native_pin_path: Path
    session_root: Path
    application_version: str = Field(min_length=1, max_length=128)
    session_secret_reference: SourceSecretReferenceV1
    prepared_installation_path: Path
    active_installation_path: Path
    canary_item_limit: int = Field(ge=1, le=100)

    @field_validator(
        "authority_path",
        "library_path",
        "native_pin_path",
        "session_root",
        "prepared_installation_path",
        "active_installation_path",
    )
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Telegram source onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def distinct_artifacts(self) -> TelegramSourceOnboardingRuntimeConfigV1:
        paths = (
            self.authority_path,
            self.prepared_installation_path,
            self.active_installation_path,
        )
        if len({path.resolve() for path in paths}) != 3:
            raise ValueError("Telegram source onboarding artifacts must be distinct")
        if not self.application_version.strip():
            raise ValueError("Telegram application version is required")
        if self.app_credentials is not None:
            target = self.app_credentials.secret_target
            expected_reference = (
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
            if self.session_secret_reference.secret_id != expected_reference:
                raise ValueError("Telegram session custody must reference its guided app Secret")
            staging = self.app_credentials.staging_directory.resolve()
            roots = tuple(path.parent.resolve() for path in paths)
            if any(staging == root or root in staging.parents for root in roots):
                raise ValueError("Telegram app staging must be outside shared reference metadata")
            session = self.session_root.resolve()
            if staging == session or session in staging.parents or staging in session.parents:
                raise ValueError(
                    "Telegram app staging and encrypted session roots must be separate"
                )
        return self


class _MountedTelegramActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Telegram setup route")


class _TelegramOwner:
    """One lazy owner; close before changing its exact configuration or session role."""

    def __init__(
        self,
        config: TelegramSourceOnboardingRuntimeConfigV1,
        environment: Mapping[str, str] | Callable[[], Mapping[str, str]],
        *,
        validate_current: Callable[[], None] | None = None,
        expected_account_user_id: int | None = None,
    ) -> None:
        self._config = config
        self._validate_current = validate_current or (lambda: None)
        self._expected_account_user_id = expected_account_user_id
        authority = _load_authority(config.authority_path)
        pin = load_tdlib_native_pin_v1(config.native_pin_path)
        names = (
            authority.api_id_reference.variable_name,
            authority.api_hash_reference.variable_name,
            authority.session_encryption_key_reference.variable_name,
        )
        self._environment_loader = environment if callable(environment) else None
        self._environment: dict[str, str] = {}
        self._secret_names = names
        if not callable(environment):
            self._set_environment(environment)
        self._pin = pin
        self._maximum_bytes = authority.limits.max_process_response_bytes
        self._transport: TelegramOfficialOwnerProcessTransportV1 | None = None
        self._configuration_path: Path | None = None
        self._session_ownership = TelegramSessionOwnershipV1()

    def _set_environment(self, environment: Mapping[str, str]) -> None:
        if any(not environment.get(name) for name in self._secret_names):
            raise ValueError("required Telegram secret reference is unavailable")
        self._environment = {name: environment[name] for name in self._secret_names}
        if environment.get("PYTHONPATH"):
            self._environment["PYTHONPATH"] = environment["PYTHONPATH"]

    def _open(self, configuration_path: Path) -> TelegramOfficialOwnerProcessTransportV1:
        if self._transport is not None and self._configuration_path != configuration_path:
            self.close()
        if self._transport is None:
            if self._environment_loader is not None:
                self._set_environment(self._environment_loader())
            self._session_ownership.acquire(self._config.session_root)
            try:
                self._transport = TelegramOfficialOwnerProcessTransportV1(
                    (
                        sys.executable,
                        "-m",
                        "fyralis.connectors.telegram.tdlib_owner_cli",
                        "--library",
                        str(self._config.library_path),
                        "--native-pin",
                        str(self._config.native_pin_path),
                        "--configuration",
                        str(configuration_path),
                        "--session-root",
                        str(self._config.session_root),
                        "--application-version",
                        self._config.application_version,
                    ),
                    expected_source_commit=self._pin.source_commit,
                    expected_tdlib_version=self._pin.expected_version,
                    environment=self._environment,
                    startup_timeout_milliseconds=30_000,
                    exchange_timeout_milliseconds=60_000,
                    max_response_bytes=self._maximum_bytes,
                )
            except Exception:
                self._session_ownership.release()
                raise
            self._configuration_path = configuration_path
        return self._transport

    def exchange(self, request: bytes) -> bytes:
        return self._exchange_at(self._config.authority_path, request)

    def _exchange_at(self, path: Path, request: bytes) -> bytes:
        try:
            self._validate_current()
            self._validate_environment()
            raw = self._open(path).exchange(request)
            command = TelegramProcessCommandV1.model_validate_json(request, strict=True)
            if command.method is TelegramProcessMethodV1.ACCOUNT_IDENTITY:
                account = TelegramAccountResponseV1.model_validate_json(raw, strict=True).account
                if (
                    self._expected_account_user_id is not None
                    and account.user_id != self._expected_account_user_id
                ):
                    raise TelegramSessionAccountMismatchError(
                        "Telegram session account differs from original review"
                    )
            self._validate_current()
            self._validate_environment()
            if command.method is TelegramProcessMethodV1.CANCEL_PENDING_QR:
                state = TelegramAuthorizationResponseV1.model_validate_json(raw, strict=True)
                if state.authorization.state is TelegramAuthorizationStateKindV1.CLOSED:
                    self.close()
            return raw
        except Exception:
            self.close()
            raise

    def _validate_environment(self) -> None:
        if self._environment_loader is not None and self._transport is not None:
            current = self._environment_loader()
            if any(current.get(name) != self._environment.get(name) for name in self._secret_names):
                raise PermissionError("Telegram app projection changed; reconnect the owner")

    def close(self) -> None:
        try:
            if self._transport is not None:
                self._transport.close()
        finally:
            self._transport = None
            self._configuration_path = None
            self._session_ownership.release()

    def exchange_active(self, request: bytes) -> bytes:
        return self._exchange_at(self._config.active_installation_path, request)

    def canary(self, installation: TelegramInstallationConfigV1, limit: int) -> int:
        try:
            if (
                installation.enabled
                or read_telegram_installation_v1(self._config.prepared_installation_path)
                != installation
                or installation.limits.max_history_items_per_page > limit
            ):
                raise ValueError("Telegram disabled canary configuration differs")
        except (TelegramAcquisitionError, ValueError):
            raise TelegramOwnerDiagnosticError(
                phase=TelegramOwnerPhaseV1.CANARY_CONFIGURATION,
                failure_code=TelegramOwnerFailureCodeV1.CANARY_REJECTED,
            ) from None
        self.close()
        phase = TelegramOwnerPhaseV1.CANARY_AUTHORIZATION
        try:
            transport = _TelegramConfigurationTransport(
                self, self._config.prepared_installation_path
            )
            authority = _load_authority(self._config.authority_path)
            client = TelegramOnboardingClientV1(authority, transport)
            if client.authorization_state().state is not TelegramAuthorizationStateKindV1.READY:
                raise ValueError("Telegram canary requires current authorization")
            phase = TelegramOwnerPhaseV1.CANARY_ACCOUNT
            account = client.verify_account_identity()
            if account.user_id != installation.expected_account_user_id:
                raise ValueError("Telegram canary account identity changed")
            chat_id = installation.selected_dialogs[0].chat_id
            phase = TelegramOwnerPhaseV1.CANARY_HISTORY
            raw = transport.exchange(
                telegram_process_command_bytes_v1(
                    TelegramProcessCommandV1(
                        method=TelegramProcessMethodV1.HISTORY_PAGE, chat_id=chat_id
                    )
                )
            )
            phase = TelegramOwnerPhaseV1.CANARY_PAGE
            page = TelegramRawPageResponseV1.model_validate_json(raw, strict=True)
            if (
                len(raw) > installation.limits.max_process_response_bytes
                or page.method is not TelegramProcessMethodV1.HISTORY_PAGE
                or page.account_user_id != account.user_id
                or page.chat_id != chat_id
                or page.request_cursor is not None
                or page.item_count > limit
                or read_telegram_installation_v1(self._config.prepared_installation_path)
                != installation
            ):
                raise ValueError("Telegram canary page authority or bound changed")
            phase = TelegramOwnerPhaseV1.CANARY_NORMALIZATION
            normalize_telegram_raw_page_v1(
                telegram_raw_page_bundle_v1(
                    installation,
                    page.to_page(
                        installation_generation=installation.installation_generation,
                        raw_response=raw,
                    ),
                ),
                installation,
            )
            return page.item_count
        except (
            TelegramSessionBusyError,
            TelegramSessionAccountMismatchError,
            TelegramOwnerDiagnosticError,
        ):
            raise
        except (TelegramAcquisitionError, ValueError):
            raise TelegramOwnerDiagnosticError(
                phase=phase,
                failure_code=TelegramOwnerFailureCodeV1.CANARY_REJECTED,
            ) from None
        finally:
            self.close()


@dataclass(frozen=True)
class TelegramSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: TelegramSourceOnboardingHttpApp
    owner: _TelegramOwner
    acquisition_transport: TelegramProcessTransportV1

    def close(self) -> None:
        self.owner.close()


def compose_telegram_source_onboarding_runtime_v1(
    config: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    environment: Mapping[str, str] | Callable[[], Mapping[str, str]],
    validate_current: Callable[[], None] | None = None,
    expected_account_user_id: int | None = None,
    reconnect: Callable[[], None] | None = None,
    require_generation: bool = False,
    restore_existing_artifacts: bool = True,
    lifecycle_action: Callable[[str], None] | None = None,
    app_store: TelegramAppCredentialStoreV1 | None = None,
    app_changed: Callable[[], None] | None = None,
) -> TelegramSourceOnboardingRuntimeV1:
    authority = _load_authority(config.authority_path)
    if authority.tenant_id != tenant_id:
        raise ValueError("Telegram source onboarding tenant does not match runtime")
    if authority.limits.max_history_items_per_page > config.canary_item_limit:
        raise ValueError("Telegram authority history page exceeds the onboarding canary bound")
    lifecycle = store.load(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            canary_item_limit=config.canary_item_limit,
            commit_transition=store.commit_transition,
        )
    elif lifecycle.snapshot.canary_item_limit != config.canary_item_limit:
        raise ValueError("Telegram canary bound changed for the saved generation")
    if (
        lifecycle.snapshot.secret_reference is not None
        and lifecycle.snapshot.secret_reference != config.session_secret_reference
    ):
        raise ValueError("Telegram session reference changed for the saved generation")
    owner = _TelegramOwner(
        config,
        environment,
        validate_current=validate_current,
        expected_account_user_id=expected_account_user_id,
    )
    service = TelegramOnboardingService(authority, TelegramOnboardingClientV1(authority, owner))
    bridge = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=service,
        lifecycle=lifecycle,
        session_secret_reference=config.session_secret_reference,
        run_bounded_canary=owner.canary,
        prepared_installation_path=config.prepared_installation_path,
        active_installation_path=config.active_installation_path,
        validate_current=validate_current,
        restore_existing_artifacts=restore_existing_artifacts,
    )
    return TelegramSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedTelegramActions()),
        mounted_app=TelegramSourceOnboardingHttpApp(
            bridge,
            installation_generation=authority.installation_generation,
            origin=origin,
            reconnect=reconnect,
            require_generation=require_generation,
            allow_existing_session_refresh=app_store is not None
            or expected_account_user_id is not None,
            lifecycle_action=lifecycle_action,
            app_store=app_store,
            app_changed=app_changed,
            max_history_items_per_chat=TELEGRAM_MANAGED_HISTORY_ITEMS_PER_CHAT_V1
            if app_store is not None
            else None,
        ),
        owner=owner,
        acquisition_transport=_TelegramActiveTransport(owner),
    )


class _TelegramActiveTransport:
    def __init__(self, owner: _TelegramOwner) -> None:
        self._owner = owner

    def exchange(self, request: bytes) -> bytes:
        return self._owner.exchange_active(request)


class _TelegramConfigurationTransport:
    def __init__(self, owner: _TelegramOwner, path: Path) -> None:
        self._owner, self._path = owner, path

    def exchange(self, request: bytes) -> bytes:
        return self._owner._exchange_at(self._path, request)


@dataclass(frozen=True)
class TelegramActiveTransportRuntimeV1:
    """Dedicated production TDLib owner for one activated poll process."""

    transport: TelegramProcessTransportV1
    _owner: _TelegramOwner

    def close(self) -> None:
        self._owner.close()


def compose_telegram_active_transport_v1(
    config: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    environment: Mapping[str, str],
) -> TelegramActiveTransportRuntimeV1:
    owner = _TelegramOwner(config, environment)
    return TelegramActiveTransportRuntimeV1(
        transport=_TelegramActiveTransport(owner),
        _owner=owner,
    )


class TelegramManagedActiveTransportV2:
    """One lazy native owner follows only the latest exact reviewed active generation."""

    def __init__(
        self,
        config: TelegramSourceOnboardingRuntimeConfigV1,
        *,
        store: TelegramCurrentLifecycleStoreV2,
        tenant_id: str,
        environment: Mapping[str, str],
    ) -> None:
        self._config = config
        self._store = store
        self._tenant_id = tenant_id
        self._environment = dict(environment)
        self._owner: _TelegramOwner | None = None
        self._current: TelegramInstallationConfigV1 | None = None

    def current_configuration(self) -> TelegramInstallationConfigV1 | None:
        try:
            current = load_current_telegram_configuration_v2(
                self._config, store=self._store, tenant_id=self._tenant_id
            )
        except Exception:
            self.close()
            raise
        if current != self._current:
            self.close()
            self._current = current
        return current

    def exchange(self, request: bytes) -> bytes:
        current = self.current_configuration()
        if current is None:
            raise TelegramAcquisitionError(
                "Telegram current reviewed session is unavailable; restore approved account scope"
            )
        if self._owner is None:
            selected = telegram_runtime_generation_v1(self._config, current.installation_generation)
            app_credentials = selected.app_credentials
            if app_credentials is None:
                raise ValueError("Managed Telegram requires guided app setup")

            def sdk_environment() -> Mapping[str, str]:
                values = load_telegram_app_environment_v1(
                    app_credentials,
                    _load_authority(selected.authority_path),
                    store=self._store,
                )
                if self._environment.get("PYTHONPATH"):
                    values["PYTHONPATH"] = self._environment["PYTHONPATH"]
                return values

            self._owner = _TelegramOwner(
                selected, sdk_environment, expected_account_user_id=current.expected_account_user_id
            )
        try:
            raw = self._owner.exchange_active(request)
            if self.current_configuration() != current:
                raise TelegramAcquisitionError(
                    "Telegram current authority changed during native read"
                )
            return raw
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        if self._owner is not None:
            self._owner.close()
        self._owner = None
        self._current = None


__all__ = [
    "TelegramActiveTransportRuntimeV1",
    "TelegramManagedActiveTransportV2",
    "TelegramSourceOnboardingRuntimeConfigV1",
    "TelegramSourceOnboardingRuntimeV1",
    "compose_telegram_active_transport_v1",
    "compose_telegram_source_onboarding_runtime_v1",
]
