"""First-time key custody under the immutable deployment-approved DWD policy."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialCustodyError,
    SourceCredentialProjectionPendingError,
)
from fyralis.connectors import (
    GoogleWorkspaceDwdAuthorityV1,
)
from fyralis.connectors import (
    GoogleWorkspaceServiceAccountKeyV1 as _ServiceAccountKeyV1,
)
from fyralis.connectors import write_trial_file_atomically as _atomic_write


class GoogleWorkspaceKeySetupV1:
    def __init__(
        self,
        *,
        authority: GoogleWorkspaceDwdAuthorityV1,
        administrator_subject: str,
        target: KubernetesSecretTargetV1,
        mount: Path,
        receipt: Path,
        lifecycles: Callable[[], Mapping[str, SourceConnectionLifecycleV1]],
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        self.authority, self.administrator = authority, administrator_subject
        self.target, self.mount, self.receipt = target, mount, receipt
        self.lifecycles, self.patch = lifecycles, patch_secret

    def _editable(self) -> None:
        for lifecycle in self.lifecycles().values():
            if (
                lifecycle.snapshot.state
                not in {
                    SourceConnectionStateV1.SETUP,
                    SourceConnectionStateV1.AUTHORIZATION_READY,
                }
                or lifecycle.snapshot.selected_scope_ids
            ):
                raise SourceCredentialCustodyError(
                    "Shared key changes require reviewed setup of all three services."
                )

    def _key(self, value: SecretStr) -> _ServiceAccountKeyV1:
        raw = value.get_secret_value()
        try:
            if not raw or len(raw.encode()) > 32768:
                raise ValueError

            def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
                result: dict[str, object] = {}
                for k, v in pairs:
                    if k in result:
                        raise ValueError
                    result[k] = v
                return result

            key = _ServiceAccountKeyV1.model_validate(
                json.loads(raw, object_pairs_hook=unique), strict=True
            )
            private = serialization.load_pem_private_key(
                key.private_key.get_secret_value().encode(), password=None
            )
            if (
                key.type != "service_account"
                or key.client_email.casefold() != self.authority.service_account_email
                or key.client_id != self.authority.service_account_client_id
                or key.token_uri != "https://oauth2.googleapis.com/token"
                or not isinstance(private, RSAPrivateKey)
                or private.key_size < 2048
            ):
                raise ValueError
            return key
        except (ValueError, TypeError, UnsupportedAlgorithm):
            raise SourceCredentialCustodyError(
                "Upload a valid JSON service-account key matching the approved client ID and email."
            ) from None

    def _mounted(self) -> SecretStr:
        path = self.mount / self.target.secret_key
        if not path.exists():
            raise SourceCredentialProjectionPendingError("Shared key projection is pending; retry.")
        if path.stat().st_mode & 0o137:
            raise SourceCredentialCustodyError("The shared key mount must be protected.")
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"google_workspace": self.target}, mount_roots={"google_workspace": self.mount}
        )
        value = resolver.resolve(
            SourceSecretReferenceV1(secret_id=self.authority.key_reference.secret_id)
        )
        self._key(value)
        return value

    def _metadata(self, value: SecretStr) -> dict[str, str]:
        return {
            "approved_policy_sha256": hashlib.sha256(
                self.authority.model_dump_json().encode()
            ).hexdigest(),
            "key_sha256": hashlib.sha256(value.get_secret_value().encode()).hexdigest(),
        }

    def _write(self, value: SecretStr) -> None:
        parent = self.receipt.parent
        if parent.is_symlink() or (parent.exists() and parent.stat().st_mode & 0o077):
            raise SourceCredentialCustodyError("Shared key setup metadata must be protected.")
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.receipt.is_symlink():
            raise SourceCredentialCustodyError("Shared key setup metadata must be protected.")
        _atomic_write(self.receipt, json.dumps(self._metadata(value), sort_keys=True).encode())

    def save(self, value: SecretStr) -> None:
        self._editable()
        self._key(value)
        lc = self.lifecycles()["gmail"].snapshot
        KubernetesSourceCredentialStoreV1(
            targets={"google_workspace": self.target}, patch_secret=self.patch
        ).put(
            source_key="google_workspace",
            connector_installation_id=lc.connector_installation_id,
            installation_generation=lc.installation_generation,
            credential=value,
        )
        self._editable()
        self._write(value)

    def confirm(self) -> None:
        try:
            if (
                self.receipt.parent.is_symlink()
                or self.receipt.is_symlink()
                or self.receipt.stat().st_mode & 0o077
                or self.receipt.stat().st_size > 16384
            ):
                raise ValueError
            expected = json.loads(self.receipt.read_bytes())
        except (OSError, ValueError):
            raise SourceCredentialCustodyError(
                "Upload or explicitly reuse the approved shared key first."
            ) from None
        if expected != self._metadata(self._mounted()):
            raise SourceCredentialProjectionPendingError(
                "Shared key projection differs; wait and retry."
            )

    def reuse(self) -> None:
        self._editable()
        if self.receipt.exists():
            self.confirm()
        else:
            self._write(self._mounted())

    def ready(self) -> bool:
        try:
            self.confirm()
            return True
        except SourceCredentialCustodyError:
            return False
