"""Source-owned TDLib composition for the authenticated Sources executable."""

from __future__ import annotations

import sys
from collections.abc import Mapping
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
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingService,
    read_telegram_installation_v1,
)
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramInstallationConfigV1,
    TelegramOfficialOwnerProcessTransportV1,
    TelegramOnboardingClientV1,
    load_tdlib_native_pin_v1,
)
from fyralis.connectors.telegram import TelegramProcessTransportV1
from fyralis.connectors.telegram.errors import TelegramAcquisitionError
from fyralis.connectors.telegram.types import (
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    telegram_process_command_bytes_v1,
)
from fyralis.foundation import Contract


class TelegramSourceOnboardingRuntimeConfigV1(Contract):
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
        return self


class _MountedTelegramActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Telegram setup route")


class _TelegramOwner:
    """One lazy owner; close before changing its exact configuration or session role."""

    def __init__(
        self, config: TelegramSourceOnboardingRuntimeConfigV1, environment: Mapping[str, str]
    ) -> None:
        self._config = config
        authority = _load_authority(config.authority_path)
        pin = load_tdlib_native_pin_v1(config.native_pin_path)
        names = (
            authority.api_id_reference.variable_name,
            authority.api_hash_reference.variable_name,
            authority.session_encryption_key_reference.variable_name,
        )
        if any(not environment.get(name) for name in names):
            raise ValueError("required Telegram secret reference is unavailable")
        self._environment = {name: environment[name] for name in names}
        if environment.get("PYTHONPATH"):
            self._environment["PYTHONPATH"] = environment["PYTHONPATH"]
        self._pin = pin
        self._maximum_bytes = authority.limits.max_process_response_bytes
        self._transport: TelegramOfficialOwnerProcessTransportV1 | None = None
        self._configuration_path: Path | None = None

    def _open(self, configuration_path: Path) -> TelegramOfficialOwnerProcessTransportV1:
        if self._transport is not None and self._configuration_path != configuration_path:
            self.close()
        if self._transport is None:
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
            self._configuration_path = configuration_path
        return self._transport

    def exchange(self, request: bytes) -> bytes:
        return self._open(self._config.authority_path).exchange(request)

    def close(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
            self._configuration_path = None

    def exchange_active(self, request: bytes) -> bytes:
        return self._open(self._config.active_installation_path).exchange(request)

    def canary(self, installation: TelegramInstallationConfigV1, limit: int) -> int:
        if (
            installation.enabled
            or read_telegram_installation_v1(self._config.prepared_installation_path)
            != installation
            or installation.limits.max_history_items_per_page > limit
        ):
            raise ValueError("Telegram canary requires the exact bounded disabled installation")
        self.close()
        try:
            transport = self._open(self._config.prepared_installation_path)
            authority = _load_authority(self._config.authority_path)
            client = TelegramOnboardingClientV1(authority, transport)
            if client.authorization_state().state is not TelegramAuthorizationStateKindV1.READY:
                raise ValueError("Telegram canary requires current authorization")
            account = client.verify_account_identity()
            if account.user_id != installation.expected_account_user_id:
                raise ValueError("Telegram canary account identity changed")
            chat_id = installation.selected_dialogs[0].chat_id
            raw = transport.exchange(
                telegram_process_command_bytes_v1(
                    TelegramProcessCommandV1(
                        method=TelegramProcessMethodV1.HISTORY_PAGE, chat_id=chat_id
                    )
                )
            )
            page = TelegramRawPageResponseV1.model_validate_json(raw, strict=True)
            if (
                page.method is not TelegramProcessMethodV1.HISTORY_PAGE
                or page.account_user_id != account.user_id
                or page.chat_id != chat_id
                or page.request_cursor is not None
                or page.item_count > limit
                or read_telegram_installation_v1(self._config.prepared_installation_path)
                != installation
            ):
                raise ValueError("Telegram canary page authority or bound changed")
            return page.item_count
        except TelegramAcquisitionError as error:
            raise ValueError("Telegram bounded canary failed safely") from error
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
    environment: Mapping[str, str],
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
    owner = _TelegramOwner(config, environment)
    service = TelegramOnboardingService(authority, TelegramOnboardingClientV1(authority, owner))
    bridge = TelegramSourceOnboardingBridgeV1(
        authority=authority,
        service=service,
        lifecycle=lifecycle,
        session_secret_reference=config.session_secret_reference,
        run_bounded_canary=owner.canary,
        prepared_installation_path=config.prepared_installation_path,
        active_installation_path=config.active_installation_path,
    )
    return TelegramSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedTelegramActions()),
        mounted_app=TelegramSourceOnboardingHttpApp(
            bridge,
            installation_generation=authority.installation_generation,
            origin=origin,
        ),
        owner=owner,
        acquisition_transport=_TelegramActiveTransport(owner),
    )


class _TelegramActiveTransport:
    def __init__(self, owner: _TelegramOwner) -> None:
        self._owner = owner

    def exchange(self, request: bytes) -> bytes:
        return self._owner.exchange_active(request)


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


__all__ = [
    "TelegramActiveTransportRuntimeV1",
    "TelegramSourceOnboardingRuntimeConfigV1",
    "TelegramSourceOnboardingRuntimeV1",
    "compose_telegram_active_transport_v1",
    "compose_telegram_source_onboarding_runtime_v1",
]
