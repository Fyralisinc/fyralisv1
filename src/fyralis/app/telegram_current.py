"""Resolve only the latest reviewed Telegram generation from protected native artifacts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_credential_versions import PostgresSourceCredentialVersionStoreV1
from fyralis.app.telegram_native_authority import telegram_native_chat_authority_v2
from fyralis.app.telegram_onboarding import read_telegram_installation_v1
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors.telegram import TelegramInstallationConfigV1
from fyralis.ingestion import TrustedNativeChatAuthorityV1

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_telegram_runtime import (
        TelegramSourceOnboardingRuntimeConfigV1,
    )


class TelegramCurrentLifecycleStoreV2(Protocol):
    def credential_version_store(
        self, *, source_key: str, connector_installation_id: str, installation_generation: int
    ) -> PostgresSourceCredentialVersionStoreV1: ...
    def latest_generation(
        self, *, connector_installation_id: str, minimum_generation: int
    ) -> int: ...
    def load(
        self, *, connector_installation_id: str, installation_generation: int
    ) -> SourceConnectionLifecycleV1 | None: ...


def telegram_runtime_generation_v1(
    configuration: TelegramSourceOnboardingRuntimeConfigV1, generation: int
) -> TelegramSourceOnboardingRuntimeConfigV1:
    """Preserve floor/session paths and namespace reviewed successor artifacts."""
    floor = _load_authority(configuration.authority_path).installation_generation
    if type(generation) is not int or generation < floor:
        raise ValueError("Telegram runtime generation is below its configured floor")
    if generation == floor:
        return configuration
    return configuration.model_copy(
        update={
            name: path.parent / f"generation-{generation}" / path.name
            for name, path in (
                ("authority_path", configuration.authority_path),
                ("prepared_installation_path", configuration.prepared_installation_path),
                ("active_installation_path", configuration.active_installation_path),
            )
        }
    )


def _installation(path: Path) -> TelegramInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise PermissionError("Telegram current installation artifact is unavailable")
    if path.stat().st_size > 1_048_576:
        raise PermissionError("Telegram current installation artifact exceeds its bound")
    return read_telegram_installation_v1(path)


def telegram_original_account_v2(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    store: TelegramCurrentLifecycleStoreV2,
) -> int:
    """Pin the original verified account, including a never-activated correction."""
    floor = _load_authority(configuration.authority_path)
    original = _installation(configuration.active_installation_path)
    if original is not None:
        if any(
            getattr(original, key) != getattr(floor, key)
            for key in (
                "tenant_id",
                "source_instance_id",
                "connector_installation_id",
                "installation_generation",
                "account_owner_principal_id",
                "api_id_reference",
                "api_hash_reference",
                "session_encryption_key_reference",
            )
        ):
            raise PermissionError("Telegram original account authority changed")
        return original.expected_account_user_id
    lifecycle = store.load(
        connector_installation_id=floor.connector_installation_id,
        installation_generation=floor.installation_generation,
    )
    reference = lifecycle.snapshot.authority_reference if lifecycle else None
    match = re.fullmatch(r"telegram-user://([1-9][0-9]*)", reference or "")
    if (
        lifecycle is None
        or match is None
        or not any(
            receipt.to_state is SourceConnectionStateV1.AUTHORITY_VERIFIED
            for receipt in lifecycle.receipts
        )
    ):
        raise PermissionError("Telegram successor requires the original verified account")
    return int(match[1])


def load_current_telegram_configuration_v2(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    store: TelegramCurrentLifecycleStoreV2,
    tenant_id: str,
) -> TelegramInstallationConfigV1 | None:
    """A newer setup/pause/removal fences the predecessor; it is never fallback authority."""
    floor = _load_authority(configuration.authority_path)
    if floor.tenant_id != tenant_id:
        raise PermissionError("Telegram runtime tenant differs from approved authority")
    generation = store.latest_generation(
        connector_installation_id=floor.connector_installation_id,
        minimum_generation=floor.installation_generation,
    )
    selected = telegram_runtime_generation_v1(configuration, generation)
    lifecycle = store.load(
        connector_installation_id=floor.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    authority = _load_authority(selected.authority_path)
    if authority != floor.model_copy(update={"installation_generation": generation}):
        raise PermissionError("Telegram current account-owner/app authority changed")
    active = _installation(selected.active_installation_path)
    prepared = _installation(selected.prepared_installation_path)
    if active is None or prepared is None:
        return None
    if (
        active.tenant_id != tenant_id
        or active.source_instance_id != floor.source_instance_id
        or active.connector_installation_id != floor.connector_installation_id
        or active.installation_generation != generation
        or active.account_owner_principal_id != floor.account_owner_principal_id
        or active.api_id_reference != floor.api_id_reference
        or active.api_hash_reference != floor.api_hash_reference
        or active.session_encryption_key_reference != floor.session_encryption_key_reference
        or active.limits != floor.limits
        or prepared.enabled
        or prepared.model_copy(update={"enabled": True}) != active
    ):
        raise PermissionError("Telegram activation differs from exact current reviewed authority")
    if (
        generation != floor.installation_generation
        and telegram_original_account_v2(configuration, store=store)
        != active.expected_account_user_id
    ):
        raise PermissionError("Telegram successor requires the original exact account identity")
    telegram_native_chat_authority_v2(
        active,
        lifecycle.snapshot,
        session_reference=configuration.session_secret_reference.secret_id,
    )
    return active


def load_current_telegram_native_chat_authority_v2(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    store: TelegramCurrentLifecycleStoreV2,
    tenant_id: str,
) -> TrustedNativeChatAuthorityV1 | None:
    current = load_current_telegram_configuration_v2(
        configuration, store=store, tenant_id=tenant_id
    )
    if current is None:
        return None
    lifecycle = store.load(
        connector_installation_id=current.connector_installation_id,
        installation_generation=current.installation_generation,
    )
    if lifecycle is None:
        return None
    authority = telegram_native_chat_authority_v2(
        current,
        lifecycle.snapshot,
        session_reference=configuration.session_secret_reference.secret_id,
    )
    if (
        load_current_telegram_configuration_v2(configuration, store=store, tenant_id=tenant_id)
        != current
    ):
        raise PermissionError("Telegram current authority changed while loading")
    return authority


__all__ = [
    "TelegramCurrentLifecycleStoreV2",
    "load_current_telegram_configuration_v2",
    "load_current_telegram_native_chat_authority_v2",
    "telegram_original_account_v2",
    "telegram_runtime_generation_v1",
]
