"""Protected deployment-publisher Jira app setup; never customer app registration."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path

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
from fyralis.connectors import write_trial_file_atomically as _atomic_write
from fyralis.foundation import Contract


class JiraPublisherAppConfigV1(Contract):
    secret_target: KubernetesSecretTargetV1
    secret_mount_root: Path
    state_directory: Path

    @field_validator("secret_mount_root", "state_directory")
    @classmethod
    def absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Jira publisher paths must be absolute")
        return value


class JiraPublisherAppCredentialsV1(Contract):
    tenant_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    redirect_uri: str
    client_id: str = Field(min_length=1, max_length=512, pattern=r"^[A-Za-z0-9._-]+$")
    client_secret: SecretStr = Field(repr=False)

    @field_validator("client_secret")
    @classmethod
    def bounded_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if not raw or len(raw) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in raw):
            raise ValueError("Jira app secret is invalid")
        return value

    def encoded(self) -> SecretStr:
        value = self.model_dump(mode="json", exclude={"client_secret"})
        value["client_secret"] = self.client_secret.get_secret_value()
        return SecretStr(json.dumps(value, sort_keys=True, separators=(",", ":")))

    @property
    def binding(self) -> str:
        value = json.loads(self.encoded().get_secret_value())
        value.pop("installation_generation")
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class JiraPublisherAppStoreV1:
    def __init__(
        self,
        configuration: JiraPublisherAppConfigV1,
        *,
        tenant_id: str,
        connector_installation_id: str,
        installation_generation: int,
        origin: str,
        store: PostgresSourceConnectionStoreV1,
        patch_secret: KubernetesSecretPatch | None = None,
    ) -> None:
        self.config = configuration
        self.tenant, self.connector, self.generation = (
            tenant_id,
            connector_installation_id,
            installation_generation,
        )
        self.callback = origin.rstrip("/") + "/oauth/jira/callback"
        self.store = store
        self.patch = patch_secret
        self.root = configuration.state_directory / f"generation-{installation_generation}"
        self.reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{configuration.secret_target.namespace}/"
                f"{configuration.secret_target.secret_name}/{configuration.secret_target.secret_key}"
            )
        )

    def _current(self, *, editing: bool = False) -> None:
        if (
            self.store.latest_generation(
                connector_installation_id=self.connector, minimum_generation=self.generation
            )
            != self.generation
        ):
            raise SourceCredentialCustodyError("Reopen the current Jira setup.")
        lc = self.store.load(
            connector_installation_id=self.connector, installation_generation=self.generation
        )
        state = lc.snapshot.state if lc else SourceConnectionStateV1.SETUP
        if state is SourceConnectionStateV1.DISCONNECTED or (
            editing and state is not SourceConnectionStateV1.SETUP
        ):
            raise SourceCredentialCustodyError(
                "Review reconnect before changing publisher app setup."
            )

    def _directory(self) -> None:
        for path in (self.config.state_directory, self.root):
            if path.is_symlink() or (
                path.exists() and (not path.is_dir() or path.stat().st_mode & 0o077)
            ):
                raise SourceCredentialCustodyError("Jira publisher metadata must be protected.")
            path.mkdir(mode=0o700, parents=True, exist_ok=True)

    def save(self, *, client_id: str, client_secret: SecretStr) -> None:
        self._directory()
        fd = os.open(self.root / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self._current(editing=True)
            app = JiraPublisherAppCredentialsV1(
                tenant_id=self.tenant,
                connector_installation_id=self.connector,
                installation_generation=self.generation,
                redirect_uri=self.callback,
                client_id=client_id,
                client_secret=client_secret,
            )
            if self.patch is None:
                raise SourceCredentialCustodyError("Publisher app custody is not available.")
            KubernetesSourceCredentialStoreV1(
                targets={"jira_app": self.config.secret_target}, patch_secret=self.patch
            ).put(
                source_key="jira_app",
                connector_installation_id=self.connector,
                installation_generation=self.generation,
                credential=app.encoded(),
            )
            self._current(editing=True)
            receipt = {
                "tenant_id": self.tenant,
                "connector_installation_id": self.connector,
                "installation_generation": self.generation,
                "redirect_uri": self.callback,
                "binding": app.binding,
            }
            _atomic_write(self.root / "receipt.json", json.dumps(receipt, sort_keys=True).encode())
        finally:
            os.close(fd)

    def _mounted(self, *, reuse: bool = False) -> JiraPublisherAppCredentialsV1:
        path = self.config.secret_mount_root / self.config.secret_target.secret_key
        if not path.exists():
            raise SourceCredentialProjectionPendingError(
                "Publisher app mount is pending; retry setup."
            )
        if path.stat().st_mode & 0o137:
            raise SourceCredentialCustodyError("Publisher app mount is not protected.")
        mounted = MountedKubernetesSourceCredentialResolverV1(
            targets={"jira_app": self.config.secret_target},
            mount_roots={"jira_app": self.config.secret_mount_root},
        )
        try:
            app = JiraPublisherAppCredentialsV1.model_validate_json(
                mounted.resolve(self.reference).get_secret_value()
            )
        except ValueError:
            raise SourceCredentialCustodyError("Correct the publisher app setup.") from None
        if (app.tenant_id, app.connector_installation_id, app.redirect_uri) != (
            self.tenant,
            self.connector,
            self.callback,
        ):
            raise SourceCredentialCustodyError("Publisher app identity or callback differs.")
        if app.installation_generation != self.generation and not (
            reuse and app.installation_generation < self.generation
        ):
            raise SourceCredentialProjectionPendingError("Publisher app projection is pending.")
        return app

    def load(self) -> JiraPublisherAppCredentialsV1:
        self._current()
        path = self.root / "receipt.json"
        try:
            if (
                self.config.state_directory.is_symlink()
                or self.root.is_symlink()
                or path.is_symlink()
                or path.stat().st_mode & 0o077
                or path.stat().st_size > 16384
            ):
                raise ValueError
            receipt = json.loads(path.read_bytes())
        except (OSError, ValueError):
            raise SourceCredentialCustodyError(
                "Save or explicitly reuse the publisher app first."
            ) from None
        app = self._mounted()
        expected = {
            "tenant_id": self.tenant,
            "connector_installation_id": self.connector,
            "installation_generation": self.generation,
            "redirect_uri": self.callback,
            "binding": app.binding,
        }
        if receipt != expected:
            raise SourceCredentialProjectionPendingError(
                "Publisher app projection is pending; retry."
            )
        return app

    def reuse(self) -> None:
        self._current(editing=True)
        if (self.root / "receipt.json").exists():
            self.load()
            return
        app = self._mounted(reuse=True)
        self.save(client_id=app.client_id, client_secret=app.client_secret)
