"""Credential custody boundary for machine-credential source onboarding."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)

_DNS_SUBDOMAIN = re.compile(
    r"^[a-z0-9](?:[-a-z0-9.]{0,251}[a-z0-9])?$"
)
_SECRET_KEY = re.compile(r"^[A-Za-z0-9._-]{1,253}$")
_SOURCE_KEY = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_MAX_CREDENTIAL_BYTES = 65_536
_MAX_SERVICE_ACCOUNT_TOKEN_BYTES = 65_536


class SourceCredentialCustodyError(RuntimeError):
    """Safe custody failure whose message never contains secret material."""


class SourceCredentialProjectionPendingError(SourceCredentialCustodyError):
    """The submitted credential is not yet confirmed at its mounted read boundary."""


@dataclass(frozen=True, slots=True)
class KubernetesSecretTargetV1:
    """One pre-created Secret key that a source credential is allowed to replace."""

    namespace: str
    secret_name: str
    secret_key: str = "credential"

    def __post_init__(self) -> None:
        for label, value in (
            ("namespace", self.namespace),
            ("secret name", self.secret_name),
        ):
            if len(value) > 253 or _DNS_SUBDOMAIN.fullmatch(value) is None:
                raise ValueError(f"Kubernetes {label} is invalid")
        if _SECRET_KEY.fullmatch(self.secret_key) is None:
            raise ValueError("Kubernetes secret key is invalid")


class KubernetesSecretPatch(Protocol):
    def __call__(
        self,
        *,
        target: KubernetesSecretTargetV1,
        merge_patch: bytes,
    ) -> None: ...


class SourceCredentialStore(Protocol):
    def put(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        credential: SecretStr,
    ) -> SourceSecretReferenceV1: ...


class KubernetesSourceCredentialStoreV1:
    """Replace one key in an exact pre-created Kubernetes Secret.

    The closed target map is the authorization boundary. This store cannot create, list, read or
    delete Secrets and cannot select a name from operator input.
    """

    def __init__(
        self,
        *,
        targets: Mapping[str, KubernetesSecretTargetV1],
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        if not targets:
            raise ValueError("source credential store requires at least one target")
        normalized: dict[str, KubernetesSecretTargetV1] = {}
        identities: set[tuple[str, str, str]] = set()
        for source_key, target in targets.items():
            if _SOURCE_KEY.fullmatch(source_key) is None:
                raise ValueError("source credential target key is invalid")
            if not isinstance(target, KubernetesSecretTargetV1):
                raise TypeError("source credential target is invalid")
            SourceSecretReferenceV1(secret_id=_target_reference(target))
            identity = (target.namespace, target.secret_name, target.secret_key)
            if identity in identities:
                raise ValueError("source credential targets must not share a Secret key")
            identities.add(identity)
            normalized[source_key] = target
        self._targets = normalized
        self._patch_secret = patch_secret

    def put(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        credential: SecretStr,
    ) -> SourceSecretReferenceV1:
        if _SOURCE_KEY.fullmatch(source_key) is None or source_key not in self._targets:
            raise SourceCredentialCustodyError("source credential target is not configured")
        if not connector_installation_id.strip() or len(connector_installation_id) > 512:
            raise ValueError("connector installation ID is invalid")
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("installation generation must be positive")
        if not isinstance(credential, SecretStr):
            raise TypeError("source credential must be secret-wrapped")
        raw = credential.get_secret_value().encode("utf-8")
        if not raw or len(raw) > _MAX_CREDENTIAL_BYTES:
            raise ValueError("source credential byte length is invalid")

        target = self._targets[source_key]
        patch = json.dumps(
            {
                "metadata": {
                    "annotations": {
                        "fyralis.io/connector-installation-digest": hashlib.sha256(
                            connector_installation_id.encode("utf-8")
                        ).hexdigest(),
                        "fyralis.io/installation-generation": str(installation_generation),
                        "fyralis.io/source": source_key,
                    }
                },
                "data": {target.secret_key: base64.b64encode(raw).decode("ascii")},
            },
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        try:
            self._patch_secret(target=target, merge_patch=patch)
        except SourceCredentialCustodyError:
            raise
        except Exception as error:
            raise SourceCredentialCustodyError(
                "source credential could not be stored"
            ) from error
        return SourceSecretReferenceV1(
            secret_id=_target_reference(target)
        )


class AtomicKubernetesCredentialPairStoreV1:
    """Custody one provider-issued credential pair in one exact Secret patch."""

    def __init__(
        self,
        *,
        first_target: KubernetesSecretTargetV1,
        second_target: KubernetesSecretTargetV1,
        patch_secret: KubernetesSecretPatch,
    ) -> None:
        if (
            first_target.namespace != second_target.namespace
            or first_target.secret_name != second_target.secret_name
            or first_target.secret_key == second_target.secret_key
        ):
            raise ValueError("atomic credential pair must use distinct keys in one Secret")
        self._first = first_target
        self._second = second_target
        self._patch_secret = patch_secret

    def put(
        self,
        *,
        source_key: str,
        connector_installation_id: str,
        installation_generation: int,
        first_credential: SecretStr,
        second_credential: SecretStr,
    ) -> tuple[SourceSecretReferenceV1, SourceSecretReferenceV1]:
        if _SOURCE_KEY.fullmatch(source_key) is None:
            raise ValueError("source credential target key is invalid")
        if not connector_installation_id.strip() or len(connector_installation_id) > 512:
            raise ValueError("connector installation ID is invalid")
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("installation generation must be positive")
        if not isinstance(first_credential, SecretStr) or not isinstance(
            second_credential, SecretStr
        ):
            raise TypeError("source credentials must be secret-wrapped")
        first = first_credential.get_secret_value().encode("utf-8")
        second = second_credential.get_secret_value().encode("utf-8")
        if (
            not first
            or len(first) > _MAX_CREDENTIAL_BYTES
            or not second
            or len(second) > _MAX_CREDENTIAL_BYTES
        ):
            raise ValueError("source credential byte length is invalid")
        patch = json.dumps(
            {
                "metadata": {
                    "annotations": {
                        "fyralis.io/connector-installation-digest": hashlib.sha256(
                            connector_installation_id.encode("utf-8")
                        ).hexdigest(),
                        "fyralis.io/installation-generation": str(installation_generation),
                        "fyralis.io/source": source_key,
                    }
                },
                "data": {
                    self._first.secret_key: base64.b64encode(first).decode("ascii"),
                    self._second.secret_key: base64.b64encode(second).decode("ascii"),
                },
            },
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        try:
            self._patch_secret(target=self._first, merge_patch=patch)
        except SourceCredentialCustodyError:
            raise
        except Exception as error:
            raise SourceCredentialCustodyError(
                "source credential pair could not be stored"
            ) from error
        return (
            SourceSecretReferenceV1(secret_id=_target_reference(self._first)),
            SourceSecretReferenceV1(secret_id=_target_reference(self._second)),
        )


def _target_reference(target: KubernetesSecretTargetV1) -> str:
    return (
        "secret://kubernetes/"
        f"{target.namespace}/{target.secret_name}/{target.secret_key}"
    )


class MountedKubernetesSourceCredentialResolverV1:
    """Resolve only allowlisted Secret-volume files; never call the Kubernetes read API."""

    def __init__(
        self,
        *,
        targets: Mapping[str, KubernetesSecretTargetV1],
        mount_roots: Mapping[str, Path],
    ) -> None:
        if set(targets) != set(mount_roots) or not targets:
            raise ValueError("mounted source credential targets and roots must match")
        bindings: dict[str, tuple[Path, str]] = {}
        for source_key, target in targets.items():
            root = mount_roots[source_key]
            if not root.is_absolute():
                raise ValueError("source credential mount root must be absolute")
            reference = _target_reference(target)
            SourceSecretReferenceV1(secret_id=reference)
            if reference in bindings:
                raise ValueError("mounted source credential reference is duplicated")
            bindings[reference] = (root, target.secret_key)
        self._bindings = bindings

    def resolve(self, reference: SourceSecretReferenceV1) -> SecretStr:
        if not isinstance(reference, SourceSecretReferenceV1):
            raise TypeError("source credential resolver requires an opaque reference")
        try:
            root, secret_key = self._bindings[reference.secret_id]
        except KeyError as error:
            raise SourceCredentialCustodyError(
                "source credential reference is not mounted"
            ) from error
        try:
            resolved_root = root.resolve(strict=True)
            resolved = (root / secret_key).resolve(strict=True)
            if not resolved.is_file() or (
                resolved != resolved_root and resolved_root not in resolved.parents
            ):
                raise SourceCredentialCustodyError(
                    "source credential mount escaped its configured root"
                )
            raw = resolved.read_bytes()
        except SourceCredentialCustodyError:
            raise
        except OSError as error:
            raise SourceCredentialCustodyError(
                "source credential mount is unavailable"
            ) from error
        if not raw or len(raw) > _MAX_CREDENTIAL_BYTES:
            raise SourceCredentialCustodyError(
                "source credential mount has an invalid byte length"
            )
        try:
            value = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise SourceCredentialCustodyError(
                "source credential mount is not UTF-8"
            ) from error
        if not value:
            raise SourceCredentialCustodyError("source credential mount is empty")
        return SecretStr(value)


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class InClusterKubernetesSecretPatchV1:
    """One-shot in-cluster PATCH transport for pre-created Kubernetes Secrets."""

    def __init__(
        self,
        *,
        api_origin: str = "https://kubernetes.default.svc",
        token_path: Path = Path("/var/run/secrets/kubernetes.io/serviceaccount/token"),
        ca_path: Path = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"),
        timeout_seconds: int = 10,
        open_request: Callable[[Request, int], int] | None = None,
    ) -> None:
        if api_origin != "https://kubernetes.default.svc":
            raise ValueError("Kubernetes API origin must be the in-cluster service")
        if not token_path.is_absolute() or not ca_path.is_absolute():
            raise ValueError("Kubernetes service-account paths must be absolute")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 30:
            raise ValueError("Kubernetes request timeout is invalid")
        self._api_origin = api_origin
        self._token_path = token_path
        self._ca_path = ca_path
        self._timeout_seconds = timeout_seconds
        self._open_request = open_request or self._open

    def __call__(
        self,
        *,
        target: KubernetesSecretTargetV1,
        merge_patch: bytes,
    ) -> None:
        token = self._read_token()
        namespace = quote(target.namespace, safe="")
        secret_name = quote(target.secret_name, safe="")
        request = Request(
            (
                f"{self._api_origin}/api/v1/namespaces/{namespace}"
                f"/secrets/{secret_name}"
            ),
            data=merge_patch,
            method="PATCH",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/merge-patch+json",
            },
        )
        try:
            status = self._open_request(request, self._timeout_seconds)
        except (HTTPError, URLError, OSError) as error:
            raise SourceCredentialCustodyError(
                "Kubernetes rejected the source credential write"
            ) from error
        if status != 200:
            raise SourceCredentialCustodyError(
                "Kubernetes returned an unexpected source credential write status"
            )

    def _read_token(self) -> str:
        try:
            raw = self._token_path.read_bytes()
        except OSError as error:
            raise SourceCredentialCustodyError(
                "Kubernetes service-account token is unavailable"
            ) from error
        if not raw or len(raw) > _MAX_SERVICE_ACCOUNT_TOKEN_BYTES:
            raise SourceCredentialCustodyError(
                "Kubernetes service-account token is invalid"
            )
        try:
            token = raw.decode("ascii").strip()
        except UnicodeDecodeError as error:
            raise SourceCredentialCustodyError(
                "Kubernetes service-account token is invalid"
            ) from error
        if not token or any(character.isspace() for character in token):
            raise SourceCredentialCustodyError(
                "Kubernetes service-account token is invalid"
            )
        return token

    def _open(self, request: Request, timeout_seconds: int) -> int:
        try:
            context = ssl.create_default_context(cafile=str(self._ca_path))
        except (OSError, ssl.SSLError) as error:
            raise SourceCredentialCustodyError(
                "Kubernetes service-account CA is unavailable"
            ) from error
        opener = build_opener(_NoRedirects(), HTTPSHandler(context=context))
        with opener.open(request, timeout=timeout_seconds) as response:
            return int(response.status)


class SourceOnboardingCredentialEntryV1:
    """Store one submitted credential, then record only its opaque reference."""

    def __init__(
        self,
        *,
        source_key: str,
        lifecycle: SourceConnectionLifecycleV1,
        store: SourceCredentialStore,
        resolve_credential: Callable[[SourceSecretReferenceV1], SecretStr] | None = None,
    ) -> None:
        if _SOURCE_KEY.fullmatch(source_key) is None:
            raise ValueError("source key is invalid")
        self._source_key = source_key
        self._lifecycle = lifecycle
        self._store = store
        self._resolve_credential = resolve_credential

    def submit(
        self,
        *,
        installation_generation: int,
        credential: SecretStr,
    ) -> SourceSecretReferenceV1:
        snapshot = self._lifecycle.snapshot
        if (
            type(installation_generation) is not int
            or installation_generation != snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError(
                "source connection installation generation does not match"
            )
        if snapshot.state not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
        }:
            raise ValueError(
                "source credential may be submitted only before authority verification"
            )
        reference = self._store.put(
            source_key=self._source_key,
            connector_installation_id=snapshot.connector_installation_id,
            installation_generation=installation_generation,
            credential=credential,
        )
        if not isinstance(reference, SourceSecretReferenceV1):
            raise TypeError("source credential store returned an invalid reference")
        if self._resolve_credential is not None:
            try:
                resolved = self._resolve_credential(reference)
                matches = secrets.compare_digest(
                    hashlib.sha256(credential.get_secret_value().encode("utf-8")).digest(),
                    hashlib.sha256(resolved.get_secret_value().encode("utf-8")).digest(),
                )
            except Exception:
                raise SourceCredentialProjectionPendingError(
                    "source credential projection could not be confirmed; resubmit to retry"
                ) from None
            if not matches:
                raise SourceCredentialProjectionPendingError(
                    "source credential projection has not updated; resubmit to retry"
                )
        if snapshot.state is SourceConnectionStateV1.SETUP:
            self._lifecycle.record_authorization_ready(
                installation_generation=installation_generation,
                secret_reference=reference,
            )
        elif reference != snapshot.secret_reference:
            raise ValueError("replacement credential changed its configured secret reference")
        return reference


__all__ = [
    "AtomicKubernetesCredentialPairStoreV1",
    "InClusterKubernetesSecretPatchV1",
    "KubernetesSecretPatch",
    "KubernetesSecretTargetV1",
    "KubernetesSourceCredentialStoreV1",
    "MountedKubernetesSourceCredentialResolverV1",
    "SourceCredentialCustodyError",
    "SourceCredentialProjectionPendingError",
    "SourceCredentialStore",
    "SourceOnboardingCredentialEntryV1",
]
