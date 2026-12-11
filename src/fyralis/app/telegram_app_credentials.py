"""Telegram-owned API app custody and generated session-key projection; no provider calls."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import Field, SecretStr, field_validator

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1, SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import VersionedSourceCredentialStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialProjectionPendingError,
)
from fyralis.connectors import TelegramOnboardingAuthorityV1
from fyralis.connectors import write_trial_file_atomically as _atomic_write
from fyralis.foundation import Contract, SystemClock

if TYPE_CHECKING:
    from fyralis.app.telegram_current import TelegramCurrentLifecycleStoreV2


class TelegramAppConfigurationError(ValueError):
    """Safe app setup feedback; submitted/generated secret bytes never enter messages."""


class TelegramAppProjectionPending(SourceCredentialProjectionPendingError, ValueError):
    """The exact staged app bundle has not reached its acknowledged mounted boundary."""


class TelegramAppCredentialConfigV1(Contract):
    secret_target: KubernetesSecretTargetV1
    secret_mount_root: Path
    staging_directory: Path

    @field_validator("secret_mount_root", "staging_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Telegram app custody paths must be absolute")
        return value


class TelegramAppBundleV1(Contract):
    schema_version: Literal["telegram-app-credentials-v1"] = "telegram-app-credentials-v1"
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    account_owner_principal_id: str
    api_id: int = Field(ge=1, le=2_147_483_647)
    api_hash: SecretStr = Field(repr=False)
    session_encryption_key: SecretStr = Field(repr=False)

    @field_validator("api_hash")
    @classmethod
    def hash_shape(cls, value: SecretStr) -> SecretStr:
        if re.fullmatch(r"[a-fA-F0-9]{32}", value.get_secret_value()) is None:
            raise ValueError("Telegram requires the provider-issued API hash")
        return value

    @field_validator("session_encryption_key")
    @classmethod
    def private_key_shape(cls, value: SecretStr) -> SecretStr:
        if re.fullmatch(r"[a-f0-9]{64}", value.get_secret_value()) is None:
            raise ValueError("Telegram requires its generated private session key")
        return value

    def encoded(self) -> SecretStr:
        value = self.model_dump(mode="json", exclude={"api_hash", "session_encryption_key"})
        value["api_hash"] = self.api_hash.get_secret_value()
        value["session_encryption_key"] = self.session_encryption_key.get_secret_value()
        return SecretStr(json.dumps(value, sort_keys=True, separators=(",", ":")))


def _reference(config: TelegramAppCredentialConfigV1) -> SourceSecretReferenceV1:
    target = config.secret_target
    return SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )


def _mounted(config: TelegramAppCredentialConfigV1) -> SecretStr:
    path = config.secret_mount_root / config.secret_target.secret_key
    try:
        if path.stat().st_mode & 0o137:
            raise TelegramAppConfigurationError("Telegram app mount must be protected")
        return MountedKubernetesSourceCredentialResolverV1(
            targets={"telegram_app": config.secret_target},
            mount_roots={"telegram_app": config.secret_mount_root},
        ).resolve(_reference(config))
    except TelegramAppConfigurationError:
        raise
    except Exception:
        raise TelegramAppProjectionPending(
            "Telegram app projection is pending; retry confirmation"
        ) from None


def _bundle(raw: SecretStr, authority: TelegramOnboardingAuthorityV1) -> TelegramAppBundleV1:
    try:
        app = TelegramAppBundleV1.model_validate_json(raw.get_secret_value(), strict=True)
    except ValueError:
        raise TelegramAppConfigurationError(
            "Telegram app mount is invalid; correct app setup"
        ) from None
    if any(
        getattr(app, field) != getattr(authority, field)
        for field in (
            "tenant_id",
            "source_instance_id",
            "connector_installation_id",
            "installation_generation",
            "account_owner_principal_id",
        )
    ):
        raise TelegramAppProjectionPending(
            "Telegram app mount belongs to another setup; wait for projection"
        )
    return app


def load_telegram_app_environment_v1(
    configuration: TelegramAppCredentialConfigV1,
    authority: TelegramOnboardingAuthorityV1,
    *,
    store: TelegramCurrentLifecycleStoreV2,
) -> dict[str, str]:
    """Read-only ACTIVE bundle resolution for the owner SDK; never mutate process environment."""
    if (
        store.latest_generation(
            connector_installation_id=authority.connector_installation_id,
            minimum_generation=authority.installation_generation,
        )
        != authority.installation_generation
    ):
        raise TelegramAppConfigurationError("Telegram app belongs to an older setup")
    lifecycle = store.load(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    if lifecycle is not None and lifecycle.snapshot.state in {
        SourceConnectionStateV1.DISCONNECTED,
        SourceConnectionStateV1.PAUSED,
        SourceConnectionStateV1.ACTION_REQUIRED,
    }:
        raise TelegramAppConfigurationError("Telegram account setup is currently fenced")
    versions = store.credential_version_store(
        source_key="telegram_app",
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    active = versions.active()
    if active is None or versions.pending() is not None:
        raise TelegramAppProjectionPending("Confirm the saved Telegram app before connecting")
    raw = _mounted(configuration)
    if hashlib.sha256(raw.get_secret_value().encode()).hexdigest() != active.credential_digest:
        raise TelegramAppProjectionPending("Telegram app projection is pending; retry confirmation")
    app = _bundle(raw, authority)
    return {
        authority.api_id_reference.variable_name: str(app.api_id),
        authority.api_hash_reference.variable_name: app.api_hash.get_secret_value(),
        authority.session_encryption_key_reference.variable_name: (
            app.session_encryption_key.get_secret_value()
        ),
    }


class TelegramAppCredentialStoreV1:
    """Private atomic staging → existing digest versions/Secret PATCH → exact mounted ACTIVE."""

    def __init__(
        self,
        configuration: TelegramAppCredentialConfigV1,
        authority: TelegramOnboardingAuthorityV1,
        *,
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch,
        session_root: Path,
        predecessor_generation: int | None = None,
    ) -> None:
        self._config, self._authority, self._store = configuration, authority, store
        self._session_root, self._predecessor = session_root, predecessor_generation
        self._root = (
            configuration.staging_directory / f"generation-{authority.installation_generation}"
        )
        self._pending_path = self._root / "app.pending.json"
        self._versions = store.credential_version_store(
            source_key="telegram_app",
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
        )
        self._writer = VersionedSourceCredentialStoreV1(
            KubernetesSourceCredentialStoreV1(
                targets={"telegram_app": configuration.secret_target}, patch_secret=patch_secret
            ),
            self._versions,
            source_key="telegram_app",
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            credential_expiration=lambda _credential, _now: None,
        )

    def _current(self, *, editing: bool = False) -> None:
        a = self._authority
        if (
            self._store.latest_generation(
                connector_installation_id=a.connector_installation_id,
                minimum_generation=a.installation_generation,
            )
            != a.installation_generation
        ):
            raise TelegramAppConfigurationError("Telegram app setup is stale; reopen current setup")
        saved = self._store.load(
            connector_installation_id=a.connector_installation_id,
            installation_generation=a.installation_generation,
        )
        state = SourceConnectionStateV1.SETUP if saved is None else saved.snapshot.state
        if (editing and state is not SourceConnectionStateV1.SETUP) or state in {
            SourceConnectionStateV1.DISCONNECTED,
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            raise TelegramAppConfigurationError(
                "Reconnect and review a successor before changing this app"
            )

    def assert_editable(self) -> None:
        self._current(editing=True)

    @property
    def can_reuse_previous(self) -> bool:
        return self._predecessor is not None

    @contextmanager
    def _locked(self) -> Iterator[None]:
        for path in (self._config.staging_directory, self._root):
            if path.is_symlink() or (
                path.exists()
                and (
                    not path.is_dir()
                    or path.stat().st_mode & 0o077
                    or path.stat().st_uid != os.getuid()
                )
            ):
                raise TelegramAppConfigurationError(
                    "Telegram private app staging must remain owner-only"
                )
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self._root / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _staged(self) -> TelegramAppBundleV1 | None:
        path = self._pending_path
        if not path.exists():
            return None
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_mode & 0o077
            or path.stat().st_size > 16_384
        ):
            raise TelegramAppConfigurationError("Telegram private app staging is not protected")
        return _bundle(SecretStr(path.read_text()), self._authority)

    def _projected(self) -> TelegramAppBundleV1 | None:
        rows = tuple(
            v for v in (self._versions.active(), self._versions.pending()) if v is not None
        )
        if not rows:
            return None
        raw = _mounted(self._config)
        digest = hashlib.sha256(raw.get_secret_value().encode()).hexdigest()
        if not any(v.credential_digest == digest for v in rows):
            raise TelegramAppProjectionPending(
                "Restore the exact Telegram app projection before editing"
            )
        return _bundle(raw, self._authority)

    def _previous(self) -> TelegramAppBundleV1:
        a, generation = self._authority, self._predecessor
        if generation is None or generation != a.installation_generation - 1:
            raise TelegramAppConfigurationError(
                "A reviewed predecessor is required to reuse this app"
            )
        previous = self._store.load(
            connector_installation_id=a.connector_installation_id,
            installation_generation=generation,
        )
        if (
            previous is None
            or previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
            or not any(
                r.to_state is SourceConnectionStateV1.AUTHORITY_VERIFIED for r in previous.receipts
            )
        ):
            raise TelegramAppConfigurationError(
                "Retire the reviewed predecessor before reusing app custody"
            )
        versions = self._store.credential_version_store(
            source_key="telegram_app",
            connector_installation_id=a.connector_installation_id,
            installation_generation=generation,
        )
        active = versions.active()
        raw = _mounted(self._config)
        if (
            active is None
            or hashlib.sha256(raw.get_secret_value().encode()).hexdigest()
            != active.credential_digest
        ):
            raise TelegramAppProjectionPending(
                "Restore the exact previous app projection before reconnecting"
            )
        return _bundle(raw, a.model_copy(update={"installation_generation": generation}))

    def configure(self, *, api_id: str, api_hash: SecretStr) -> None:
        with self._locked():
            self._current(editing=True)
            if not api_id.isascii() or not api_id.isdecimal() or len(api_id) > 10:
                raise TelegramAppConfigurationError(
                    "Enter the API ID and API hash from your Telegram app"
                )
            prior = self._staged() or self._projected()
            if prior is None and self._predecessor is not None:
                prior = self._previous()
            if prior is None and self._session_root.exists() and any(self._session_root.iterdir()):
                raise TelegramAppConfigurationError(
                    "Restore app custody for this encrypted session; never regenerate its key"
                )
            key = (
                SecretStr(secrets.token_hex(32)) if prior is None else prior.session_encryption_key
            )
            try:
                app = TelegramAppBundleV1(
                    **{
                        name: getattr(self._authority, name)
                        for name in (
                            "tenant_id",
                            "source_instance_id",
                            "connector_installation_id",
                            "installation_generation",
                            "account_owner_principal_id",
                        )
                    },
                    api_id=int(api_id),
                    api_hash=api_hash,
                    session_encryption_key=key,
                )
            except ValueError:
                raise TelegramAppConfigurationError(
                    "Enter the provider-issued numeric API ID and 32-character API hash"
                ) from None
            encoded = app.encoded()
            # The only secret checkpoint is outside shared reference-only metadata.
            _atomic_write(self._pending_path, encoded.get_secret_value().encode())
            pending = self._versions.pending()
            digest = hashlib.sha256(encoded.get_secret_value().encode()).hexdigest()
            if pending is not None and pending.credential_digest != digest:
                self._versions.require_reconnect(
                    pending.credential_version, now=SystemClock().now()
                )
            self._writer.put(
                source_key="telegram_app",
                connector_installation_id=self._authority.connector_installation_id,
                installation_generation=self._authority.installation_generation,
                credential=encoded,
            )

    def reuse_previous(self) -> None:
        self._current(editing=True)
        previous = self._staged() or self._previous()
        self.configure(api_id=str(previous.api_id), api_hash=previous.api_hash)

    def confirm_projection(self) -> None:
        with self._locked():
            self._current()
            raw = _mounted(self._config)
            app = _bundle(raw, self._authority)
            version = self._versions.pending() or self._versions.active()
            if (
                version is None
                or hashlib.sha256(raw.get_secret_value().encode()).hexdigest()
                != version.credential_digest
            ):
                raise TelegramAppProjectionPending(
                    "The saved Telegram app has not reached its mounted boundary"
                )
            self._versions.confirm_projection(
                version.credential_version, raw, now=SystemClock().now()
            )
            staged = self._staged()
            if (
                staged is not None
                and staged.encoded().get_secret_value() == app.encoded().get_secret_value()
            ):
                self._pending_path.unlink()

    def is_ready(self) -> bool:
        try:
            load_telegram_app_environment_v1(self._config, self._authority, store=self._store)
            if self._pending_path.exists():
                self.confirm_projection()
            return True
        except (TelegramAppProjectionPending, TelegramAppConfigurationError):
            return False


__all__ = [
    "TelegramAppConfigurationError",
    "TelegramAppCredentialConfigV1",
    "TelegramAppCredentialStoreV1",
    "TelegramAppProjectionPending",
    "load_telegram_app_environment_v1",
]
