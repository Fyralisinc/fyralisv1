"""Slack app custody and generation-bound, token-free registration receipts."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import Field, SecretStr, field_validator

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1, SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.connectors import validate_trial_base_url
from fyralis.connectors import write_trial_file_atomically as _atomic_write
from fyralis.foundation import Contract

if TYPE_CHECKING:
    from fyralis.app.slack_app_creation import SlackCreatedApp


class SlackAppConfigurationError(PermissionError):
    """Safe, fixed Slack app setup failure; never includes submitted credential bytes."""


class SlackAppProjectionPending(SourceCredentialProjectionPendingError):
    """Acknowledged app custody has not reached the protected mounted boundary."""


class SlackAppCredentialConfigV1(Contract):
    secret_target: KubernetesSecretTargetV1
    secret_mount_root: Path
    state_directory: Path

    @field_validator("secret_mount_root", "state_directory")
    @classmethod
    def absolute_mount(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Slack app mount must be absolute")
        return value

    @field_validator("state_directory")
    @classmethod
    def protected_state(cls, value: Path) -> Path:
        if value.is_symlink() or (
            value.exists() and (not value.is_dir() or value.stat().st_mode & 0o077)
        ):
            raise ValueError("Slack app state must be protected")
        return value


class SlackAppSetupReceiptV1(Contract):
    schema_version: Literal["slack-app-setup-receipt-v1"] = "slack-app-setup-receipt-v1"
    tenant_id: str
    connector_installation_id: str | None
    installation_generation: int
    redirect_uri: str
    app_binding: str = Field(pattern=r"^[a-f0-9]{64}$")


class SlackAppCredentialsV1(Contract):
    schema_version: Literal["slack-oauth-app-credentials-v1"] = "slack-oauth-app-credentials-v1"
    tenant_id: str = Field(min_length=1, max_length=512)
    connector_installation_id: str | None = Field(default=None, min_length=1, max_length=512)
    installation_generation: int = Field(ge=1)
    client_id: str
    client_secret: SecretStr = Field(repr=False)
    signing_secret: SecretStr = Field(repr=False)
    redirect_uri: str
    expected_workspace_id: str | None = Field(default=None, exclude=True, repr=False)

    @field_validator("client_id")
    @classmethod
    def provider_id(cls, value: str) -> str:
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value) is None:
            raise ValueError("Slack app requires its provider-issued Client ID")
        return value

    @field_validator("client_secret", "signing_secret")
    @classmethod
    def bounded_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw or len(raw.encode()) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in raw):
            raise ValueError("Slack app Client secret is invalid")
        return value

    @property
    def binding(self) -> str:
        # Internal only: never included in an authorization URL, HTML or logs.
        return hashlib.sha256(self._encoded().get_secret_value().encode()).hexdigest()

    def _encoded(self) -> SecretStr:
        payload = self.model_dump(mode="json", exclude={"client_secret", "signing_secret"})
        payload["client_secret"] = self.client_secret.get_secret_value()
        payload["signing_secret"] = self.signing_secret.get_secret_value()
        return SecretStr(json.dumps(payload, sort_keys=True, separators=(",", ":")))


class SlackAppCreationReceiptV1(Contract):
    tenant_id: str
    installation_generation: int
    redirect_uri: str
    phase: Literal[
        "request_started", "rejected", "created", "saved", "reviewed_absent", "manual_imported"
    ]
    app_name: str = Field(default="Fyralis", min_length=1, max_length=35)
    app_id: str | None = Field(default=None, pattern=r"^A[A-Z0-9]{1,63}$")
    app_binding: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    previous_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SlackAppCredentialStoreV1:
    def __init__(
        self,
        configuration: SlackAppCredentialConfigV1,
        *,
        tenant_id: str,
        connector_installation_id: str | None,
        installation_generation: int,
        origin: str,
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        self._config = configuration
        self._root = configuration.state_directory / f"generation-{installation_generation}"
        self._tenant = tenant_id
        self._connector = connector_installation_id
        self._generation = installation_generation
        self._callback = validate_trial_base_url(origin) + "/oauth/slack/callback"
        self._store = store
        self._writer = KubernetesSourceCredentialStoreV1(
            targets={"slack_app": configuration.secret_target}, patch_secret=patch_secret
        )
        self._mounted = MountedKubernetesSourceCredentialResolverV1(
            targets={"slack_app": configuration.secret_target},
            mount_roots={"slack_app": configuration.secret_mount_root},
        )
        target = configuration.secret_target
        self._reference = SourceSecretReferenceV1(
            secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )

    def _current(self, *, editing: bool = False) -> str | None:
        connector = self._connector
        if connector is None:
            discovered = self._store.load_single_with_prefix(
                connector_installation_prefix="trial-slack-",
                installation_generation=self._generation,
            )
            if discovered is not None:
                connector = discovered.snapshot.connector_installation_id
        lifecycle = None
        if connector is not None:
            if (
                self._store.latest_generation(
                    connector_installation_id=connector, minimum_generation=self._generation
                )
                != self._generation
            ):
                raise SlackAppConfigurationError(
                    "Slack app belongs to an older setup. Reopen current setup."
                )
            lifecycle = self._store.load(
                connector_installation_id=connector, installation_generation=self._generation
            )
        state = SourceConnectionStateV1.SETUP if lifecycle is None else lifecycle.snapshot.state
        if state is SourceConnectionStateV1.DISCONNECTED or (
            editing and state is not SourceConnectionStateV1.SETUP
        ):
            raise SlackAppConfigurationError("Review reconnect before changing this Slack app.")
        return connector

    @contextmanager
    def _locked(self) -> Iterator[None]:
        for path in (self._config.state_directory, self._root):
            if path.is_symlink() or (
                path.exists() and (not path.is_dir() or path.stat().st_mode & 0o077)
            ):
                raise SlackAppConfigurationError("Slack app state directory is not protected.")
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        descriptor = os.open(self._root / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)

    @property
    def creation_app_name(self) -> str:
        identity = f"{self._tenant}:{self._generation}:{self._callback}"
        return "Fyralis-" + hashlib.sha256(identity.encode()).hexdigest()[:10]

    def _creation(self) -> tuple[SlackAppCreationReceiptV1, str] | None:
        pointer = self._root / "creation-current"
        if pointer.is_symlink():
            raise SlackAppConfigurationError("App creation history pointer is not protected.")
        if not pointer.exists():
            return None
        try:
            if pointer.is_symlink() or pointer.stat().st_mode & 0o077:
                raise ValueError
            digest = pointer.read_text()
            if re.fullmatch(r"[a-f0-9]{64}", digest) is None:
                raise ValueError
            if (self._root / "creation-records").is_symlink():
                raise ValueError
            path = self._root / "creation-records" / (digest + ".json")
            if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 16384:
                raise ValueError
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError
            receipt = SlackAppCreationReceiptV1.model_validate_json(raw)
            if (receipt.tenant_id, receipt.installation_generation, receipt.redirect_uri) != (
                self._tenant,
                self._generation,
                self._callback,
            ):
                raise ValueError
            return receipt, digest
        except (OSError, ValueError):
            raise SlackAppConfigurationError(
                "App creation history needs administrator review. "
                "Use manual app setup for correction."
            ) from None

    def _record_creation(self, phase: str, **fields: object) -> None:
        if (self._root / "creation-records").is_symlink():
            raise SlackAppConfigurationError("App creation history directory is not protected.")
        previous = self._creation()
        value = SlackAppCreationReceiptV1.model_validate(
            {
                "tenant_id": self._tenant,
                "installation_generation": self._generation,
                "redirect_uri": self._callback,
                "app_name": self.creation_app_name,
                "phase": phase,
                "previous_digest": previous[1] if previous else None,
                **fields,
            }
        )
        raw = value.model_dump_json().encode()
        digest = hashlib.sha256(raw).hexdigest()
        _atomic_write(self._root / "creation-records" / (digest + ".json"), raw)
        _atomic_write(self._root / "creation-current", digest.encode())

    def creation_status(self) -> SlackAppCreationReceiptV1 | None:
        with self._locked():
            self._current()
            value = self._creation()
            return value[0] if value else None

    def review_no_app_created(self) -> None:
        with self._locked():
            self._current(editing=True)
            value = self._creation()
            if value is None or value[0].phase != "request_started":
                raise SlackAppConfigurationError("This attempt does not need a no-app review.")
            self._record_creation("reviewed_absent")

    def create_from_configuration_token(
        self, token: SecretStr, *, create: Callable[[SecretStr], SlackCreatedApp]
    ) -> SlackAppCredentialsV1:
        from fyralis.app.slack_app_creation import SlackAppCreationRejected

        # Hold the generation-owned lock across the one-shot request and custody. A second POST
        # cannot race into a duplicate. Persist only intent/IDs/digests, never this admin token.
        with self._locked():
            self._current(editing=True)
            previous = self._creation()
            record = previous[0] if previous else None
            if record is not None and record.phase in {"created", "saved", "manual_imported"}:
                app = self._load_mounted()
                if app.binding != record.app_binding:
                    raise SlackAppConfigurationError(
                        "The created app's credentials have not reached custody. Open that app in "
                        "Slack and use the manual fields below; do not create another app."
                    )
                saved = self._configure(
                    client_id=app.client_id,
                    client_secret=app.client_secret,
                    signing_secret=app.signing_secret,
                )
                self._record_creation("saved", app_id=record.app_id, app_binding=saved.binding)
                return saved
            if record is not None and record.phase == "request_started":
                raise SlackAppConfigurationError(
                    "A prior creation outcome is unknown. Check Your Apps, then explicitly "
                    "confirm no app was created, or import its credentials below."
                )
            if (self._root / "current").exists():
                raise SlackAppConfigurationError("An app is already saved. Continue authorization.")
            self._record_creation("request_started")
            try:
                created = create(token)
            except SlackAppCreationRejected:
                self._record_creation("rejected")
                raise
            # The request may have succeeded before a timeout/crash. Other failures deliberately
            # retain request_started; neither a page refresh nor another POST creates again.
            try:
                app = SlackAppCredentialsV1(
                    tenant_id=self._tenant,
                    connector_installation_id=self._connector,
                    installation_generation=self._generation,
                    redirect_uri=self._callback,
                    client_id=created.client_id,
                    client_secret=created.client_secret,
                    signing_secret=created.signing_secret,
                )
            except ValueError:
                raise SlackAppConfigurationError(
                    "Slack returned incomplete app credentials. Reconcile the app in Slack first."
                ) from None
            self._record_creation("created", app_id=created.app_id, app_binding=app.binding)
            self._current(editing=True)
            saved = self._configure(
                client_id=app.client_id,
                client_secret=app.client_secret,
                signing_secret=app.signing_secret,
            )
            self._record_creation("saved", app_id=created.app_id, app_binding=saved.binding)
            return saved

    def configure(
        self, *, client_id: str, client_secret: SecretStr, signing_secret: SecretStr
    ) -> SlackAppCredentialsV1:
        with self._locked():
            saved = self._configure(
                client_id=client_id, client_secret=client_secret, signing_secret=signing_secret
            )
            previous = self._creation()
            if previous is not None:
                self._record_creation(
                    "manual_imported", app_id=previous[0].app_id, app_binding=saved.binding
                )
            return saved

    def _configure(
        self, *, client_id: str, client_secret: SecretStr, signing_secret: SecretStr
    ) -> SlackAppCredentialsV1:
        self._current(editing=True)
        if client_secret.get_secret_value() == signing_secret.get_secret_value():
            raise SlackAppConfigurationError(
                "Use Slack's distinct Signing Secret, not its OAuth Client secret."
            )
        try:
            app = SlackAppCredentialsV1(
                tenant_id=self._tenant,
                connector_installation_id=self._connector,
                installation_generation=self._generation,
                client_id=client_id,
                client_secret=client_secret,
                signing_secret=signing_secret,
                redirect_uri=self._callback,
            )
        except ValueError:
            raise SlackAppConfigurationError(
                "Enter the provider-issued Slack Client ID, Client secret and distinct "
                "Signing Secret."
            ) from None
        self._writer.put(
            source_key="slack_app",
            connector_installation_id=self._connector or "slack",
            installation_generation=self._generation,
            credential=app._encoded(),
        )
        self._current(editing=True)
        receipt = SlackAppSetupReceiptV1(
            tenant_id=self._tenant,
            connector_installation_id=self._connector,
            installation_generation=self._generation,
            redirect_uri=self._callback,
            app_binding=app.binding,
        )
        raw = receipt.model_dump_json().encode()
        name = hashlib.sha256(raw).hexdigest()
        _atomic_write(self._root / "records" / (name + ".json"), raw)
        _atomic_write(self._root / "current", name.encode())
        return app

    def _receipt(self) -> SlackAppSetupReceiptV1:
        try:
            pointer = self._root / "current"
            if self._root.is_symlink() or self._config.state_directory.is_symlink():
                raise ValueError
            if pointer.is_symlink() or pointer.stat().st_mode & 0o077:
                raise ValueError
            if pointer.stat().st_size != 64:
                raise ValueError
            name = pointer.read_text()
            if re.fullmatch(r"[a-f0-9]{64}", name) is None:
                raise ValueError
            path = self._root / "records" / (name + ".json")
            if (
                path.is_symlink()
                or path.stat().st_mode & 0o077
                or self._root.resolve() not in path.resolve().parents
            ):
                raise ValueError
            if path.stat().st_size > 16384:
                raise ValueError
            raw = path.read_bytes()
            if len(raw) > 16384 or hashlib.sha256(raw).hexdigest() != name:
                raise ValueError
            receipt = SlackAppSetupReceiptV1.model_validate_json(raw)
            if (receipt.tenant_id, receipt.installation_generation, receipt.redirect_uri) != (
                self._tenant,
                self._generation,
                self._callback,
            ):
                raise ValueError
            if receipt.connector_installation_id not in {None, self._connector}:
                raise ValueError
            return receipt
        except (OSError, ValueError):
            raise SlackAppConfigurationError(
                "Save Slack app setup before starting authorization."
            ) from None

    def load(self) -> SlackAppCredentialsV1:
        receipt = self._receipt()
        return self.confirm(receipt.app_binding)

    def _load_mounted(self, *, retired: bool = False) -> SlackAppCredentialsV1:
        if not retired:
            self._current()
        path = self._config.secret_mount_root / self._config.secret_target.secret_key
        try:
            mode = path.stat().st_mode
        except FileNotFoundError:
            raise SlackAppProjectionPending(
                "Slack app projection is pending. Retry setup shortly."
            ) from None
        except OSError:
            raise SlackAppConfigurationError("Slack app mount cannot be read safely.") from None
        # Kubernetes projects root-owned Secret files to the hardened pod's fsGroup.
        # Group read is deliberate; group/world writes, execution and all world access deny.
        if mode & 0o137:
            raise SlackAppConfigurationError("Slack app mount must be protected.")
        try:
            app = SlackAppCredentialsV1.model_validate_json(
                self._mounted.resolve(self._reference).get_secret_value()
            )
        except (SourceCredentialCustodyError, ValueError):
            raise SlackAppConfigurationError(
                "Slack app mount is invalid. Correct app setup."
            ) from None
        if (app.tenant_id, app.redirect_uri) != (
            self._tenant,
            self._callback,
        ) or app.connector_installation_id not in {None, self._connector}:
            raise SlackAppConfigurationError("Slack app does not match current setup and callback.")
        if app.installation_generation != self._generation:
            if (
                not retired
                and app.installation_generation < self._generation
                and self._acknowledged(app)
            ):
                raise SlackAppProjectionPending(
                    "Slack app projection is pending. Retry setup shortly."
                )
            raise SlackAppConfigurationError("Slack app generation differs from current setup.")
        connector = self._connector if retired else self._current()
        return app.model_copy(
            update={
                "expected_workspace_id": None
                if connector is None
                else connector.removeprefix("trial-slack-")
            }
        )

    def _acknowledged(self, app: SlackAppCredentialsV1) -> bool:
        candidate = (
            SlackAppSetupReceiptV1(
                tenant_id=app.tenant_id,
                connector_installation_id=app.connector_installation_id,
                installation_generation=app.installation_generation,
                redirect_uri=app.redirect_uri,
                app_binding=app.binding,
            )
            .model_dump_json()
            .encode()
        )
        root = self._config.state_directory / f"generation-{app.installation_generation}"
        path = root / "records" / (hashlib.sha256(candidate).hexdigest() + ".json")
        try:
            return (
                not root.is_symlink()
                and not path.is_symlink()
                and root.resolve() in path.resolve().parents
                and not path.stat().st_mode & 0o077
                and path.read_bytes() == candidate
            )
        except OSError:
            return False

    def confirm(self, expected_binding: str) -> SlackAppCredentialsV1:
        app = self._load_mounted()
        if app.binding != expected_binding:
            if self._acknowledged(app):
                raise SlackAppProjectionPending(
                    "Slack app projection is pending. Retry setup shortly."
                )
            raise SlackAppConfigurationError("Slack app mount has not been acknowledged by setup.")
        return app

    def reuse_previous(
        self,
        *,
        predecessor_generation: int,
        legacy_client_id: str | None = None,
        legacy_client_secret: SecretStr | None = None,
        legacy_signing_secret: SecretStr | None = None,
    ) -> SlackAppCredentialsV1:
        """Explicit operator action only; reuse app authentication, never the old grant/scope."""
        self._current(editing=True)
        connector = self._current()
        if connector is None or predecessor_generation != self._generation - 1:
            raise SlackAppConfigurationError("A reviewed predecessor is required to reuse the app.")

        def require_retired() -> None:
            previous = self._store.load(
                connector_installation_id=connector, installation_generation=predecessor_generation
            )
            versions = self._store.credential_version_store(
                source_key="slack",
                connector_installation_id=connector,
                installation_generation=predecessor_generation,
            )
            if (
                previous is None
                or previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
                or versions.active() is not None
                or versions.pending() is not None
            ):
                raise SlackAppConfigurationError(
                    "Retire the predecessor grant before reusing its app."
                )

        require_retired()
        previous = SlackAppCredentialStoreV1(
            self._config,
            tenant_id=self._tenant,
            connector_installation_id=connector,
            installation_generation=predecessor_generation,
            origin=self._callback.removesuffix("/oauth/slack/callback"),
            store=self._store,
            patch_secret=lambda **_: None,
        )
        if (previous._root / "current").exists():
            receipt = previous._receipt()
            app = previous._load_mounted(retired=True)
            if app.binding != receipt.app_binding:
                raise SlackAppConfigurationError(
                    "Previous app projection is incomplete; enter app credentials."
                )
            client_id, client_secret, signing_secret = (
                app.client_id,
                app.client_secret,
                app.signing_secret,
            )
        else:
            if (
                legacy_client_id is None
                or legacy_client_secret is None
                or legacy_signing_secret is None
            ):
                raise SlackAppConfigurationError(
                    "Previous app is unavailable; enter app credentials."
                )
            client_id, client_secret, signing_secret = (
                legacy_client_id,
                legacy_client_secret,
                legacy_signing_secret,
            )
        require_retired()
        return self.configure(
            client_id=client_id, client_secret=client_secret, signing_secret=signing_secret
        )

    @property
    def loader(self) -> Callable[[], SlackAppCredentialsV1]:
        return self.load
