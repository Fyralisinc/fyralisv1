"""Uncomposed guided Notion webhook verification; no provider calls or new tables.

The unsigned verification token is a credential, never audit custody. An operator
must confirm Notion accepted it, then review identities from a signed installation probe.
Signing credentials use a distinct fixed Secret target; OAuth custody is untouched.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr

from fyralis.app.source_oauth_state import SourceOAuthStateStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_credential_custody import SourceCredentialStore
from fyralis.app.webhook_ingress import WebhookIngressResponseV1
from fyralis.connectors.notion.events import Authority, verify_notion_installation_hint_v1
from fyralis.connectors.runtime.trial_files import _atomic_write
from fyralis.foundation import Clock, Contract, SystemClock


class NotionWebhookSetupRecordV1(Contract):
    schema_version: Literal["notion-webhook-setup-v1"] = "notion-webhook-setup-v1"
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    authority_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    nonce_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    expires_at: datetime
    stage: Literal[
        "pending", "receiving", "captured", "operator_confirmed", "probe_verified", "reviewed"
    ]
    token_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    integration_id: str | None = None
    subscription_id: str | None = None
    probe_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _record_digest(value: NotionWebhookSetupRecordV1) -> str:
    return _digest(value.model_dump_json().encode())


def _closed_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


class NotionWebhookSetupV1:
    """Trusted server-owned core; HTTP/operator composition and RBAC are separate gates.

    load_current_authority must independently enforce native latest ACTIVE/HEALTHY,
    tenant, protected approved pair and exact selected scope. require_operator must
    enforce the authenticated Sources operator and CSRF for mutating methods. Neither
    callback may come from request input. No plaintext token/nonce is persisted here.
    """

    def __init__(
        self,
        *,
        state_root: Path,
        load_current_authority: Callable[[], Authority],
        nonce_store: Callable[[Authority], SourceOAuthStateStoreV1],
        credential_store: SourceCredentialStore,
        resolve_verification_token: Callable[[], SecretStr],
        require_operator: Callable[[], None],
        public_base_url: str | None,
        clock: Clock | None = None,
    ) -> None:
        if not state_root.is_absolute() or state_root.is_symlink():
            raise ValueError("Notion webhook setup requires protected absolute state")
        state_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        state_root.chmod(0o700)
        self._root = state_root
        self._current = load_current_authority
        self._nonces = nonce_store
        self._credentials = credential_store
        self._resolve = resolve_verification_token
        self._operator = require_operator
        self._origin = public_base_url
        self._clock = clock or SystemClock()

    @contextmanager
    def _locked(self) -> Iterator[None]:
        fd = os.open(self._root / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _save(self, value: NotionWebhookSetupRecordV1) -> None:
        name = _record_digest(value)
        write_private_contract(self._root / "records" / (name + ".json"), value)
        _atomic_write(self._root / "current", name.encode())

    def _load(self) -> NotionWebhookSetupRecordV1:
        try:
            pointer = self._root / "current"
            if (
                pointer.is_symlink()
                or pointer.stat().st_mode & 0o077
                or pointer.stat().st_size != 64
            ):
                raise ValueError("invalid pointer")
            name = pointer.read_text()
            if any(c not in "0123456789abcdef" for c in name):
                raise ValueError("invalid pointer")
            path = self._root / "records" / (name + ".json")
            if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 16_384:
                raise ValueError("invalid record")
            value = NotionWebhookSetupRecordV1.model_validate_json(path.read_bytes(), strict=True)
            if _record_digest(value) != name:
                raise ValueError("record digest differs")
            return value
        except (OSError, ValueError):
            raise ValueError(
                "Notion webhook setup state is unavailable; start fresh setup"
            ) from None

    def _guard(self, value: NotionWebhookSetupRecordV1, *, expires: bool = True) -> Authority:
        authority = self._current()
        if (
            not authority.enabled
            or value.tenant_id != authority.tenant_id
            or value.source_instance_id != authority.source_instance_id
            or value.connector_installation_id != authority.connector_installation_id
            or value.installation_generation != authority.installation_generation
            or value.authority_digest != _digest(authority.model_dump_json().encode())
            or (expires and self._clock.now() >= value.expires_at)
        ):
            raise ValueError("Notion webhook setup changed or expired; start fresh setup")
        return authority

    def _mounted(self, value: NotionWebhookSetupRecordV1) -> SecretStr:
        self._guard(value)
        token = self._resolve()
        if (
            value.token_digest is None
            or _digest(token.get_secret_value().encode()) != value.token_digest
        ):
            raise ValueError(
                "Notion webhook verification token has not reached its mounted boundary"
            )
        self._guard(value)
        return token

    def begin(self) -> SecretStr:
        self._operator()
        if self._origin is None:
            raise ValueError(
                "Notion webhook setup unavailable until public HTTPS callbacks are configured"
            )
        url = urlsplit(self._origin)
        if (
            url.scheme != "https"
            or not url.netloc
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in {"", "/"}
            or url.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("Notion webhook setup requires configured public HTTPS callbacks")
        with self._locked():
            authority = self._current()
            if not authority.enabled:
                raise ValueError("Notion webhook setup requires current approved authority")
            nonce = secrets.token_urlsafe(32)
            value = NotionWebhookSetupRecordV1(
                tenant_id=str(authority.tenant_id),
                source_instance_id=str(authority.source_instance_id),
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                authority_digest=_digest(authority.model_dump_json().encode()),
                nonce_digest=_digest(nonce.encode()),
                expires_at=self._clock.now() + timedelta(minutes=10),
                stage="pending",
            )
            self._nonces(authority).issue(nonce, expires_at=value.expires_at)
            self._guard(value)
            self._save(value)
            return SecretStr(self._origin.rstrip("/") + "/webhooks/notion/setup/" + nonce)

    def receive_verification(self, nonce: SecretStr, body: bytes) -> WebhookIngressResponseV1:
        with self._locked():
            value = self._load()
            authority = self._guard(value)
            if (
                value.stage != "pending"
                or _digest(nonce.get_secret_value().encode()) != value.nonce_digest
            ):
                raise ValueError("Notion webhook pending verification is unavailable")
            if not isinstance(body, bytes) or not 1 <= len(body) <= 8192:
                raise ValueError("Notion webhook verification body exceeds bounds")
            try:
                payload = json.loads(body.decode(), object_pairs_hook=_closed_object)
                if not isinstance(payload, dict) or set(payload) != {"verification_token"}:
                    raise ValueError("invalid verification object")
                raw = payload["verification_token"]
                if not isinstance(raw, str) or not 1 <= len(raw.encode()) <= 4096:
                    raise ValueError("invalid verification token")
                token = SecretStr(raw)
            except (UnicodeError, ValueError, TypeError, RecursionError):
                raise ValueError("Notion webhook verification body is invalid") from None
            # A crash/failed PATCH after this durable stage cannot reuse the unsigned request.
            receiving = value.model_copy(update={"stage": "receiving"})
            self._save(receiving)
            self._nonces(authority).consume(nonce.get_secret_value(), now=self._clock.now())
            self._guard(value)
            try:
                self._credentials.put(
                    source_key="notion_webhook",
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    credential=token,
                )
            except Exception:
                raise ValueError("Notion webhook token custody failed; start fresh setup") from None
            self._guard(value)
            self._save(
                value.model_copy(
                    update={"stage": "captured", "token_digest": _digest(raw.encode())}
                )
            )
            return WebhookIngressResponseV1(status=200, headers={}, body=b"")

    def candidate(self) -> tuple[NotionWebhookSetupRecordV1, str]:
        self._operator()
        with self._locked():
            value = self._load()
            self._guard(value, expires=value.stage != "reviewed")
            return value, _record_digest(value)

    def reveal_candidate_token(self, *, expected_candidate_digest: str) -> SecretStr:
        self._operator()
        with self._locked():
            value = self._load()
            if (
                value.stage not in {"captured", "operator_confirmed", "probe_verified"}
                or _record_digest(value) != expected_candidate_digest
            ):
                raise ValueError("Notion webhook token is not available for operator verification")
            return self._mounted(value)

    def confirm_provider_verified(self, *, expected_candidate_digest: str) -> None:
        self._operator()
        with self._locked():
            value = self._load()
            if value.stage != "captured" or _record_digest(value) != expected_candidate_digest:
                raise ValueError("Notion webhook provider verification step is unavailable")
            self._mounted(value)
            self._save(value.model_copy(update={"stage": "operator_confirmed"}))

    def receive_probe(
        self, nonce: SecretStr, body: bytes, signature: str
    ) -> WebhookIngressResponseV1:
        with self._locked():
            value = self._load()
            authority = self._guard(value)
            if (
                value.stage not in {"operator_confirmed", "probe_verified"}
                or _digest(nonce.get_secret_value().encode()) != value.nonce_digest
            ):
                raise ValueError("Notion webhook signed probe is not pending")
            token = self._mounted(value)
            if not isinstance(body, bytes) or not 1 <= len(body) <= 1_048_576:
                raise ValueError("Notion webhook signed probe exceeds bounds")
            try:
                # These are CANDIDATE identities, never an active subscription pin yet.
                payload = json.loads(body.decode(), object_pairs_hook=_closed_object)
                integration, subscription = payload["integration_id"], payload["subscription_id"]
            except (UnicodeError, ValueError, TypeError, KeyError, RecursionError):
                raise ValueError("Notion webhook signed probe is malformed") from None
            signal = verify_notion_installation_hint_v1(
                body=body,
                signature=signature,
                verification_token=token,
                expected_workspace_id=authority.workspace_id,
                expected_integration_id=integration,
                expected_subscription_id=subscription,
                authority=authority,
                current_authority=lambda: self._guard(value),
            )
            if value.stage == "probe_verified":
                if (signal.integration_id, signal.subscription_id) != (
                    value.integration_id,
                    value.subscription_id,
                ):
                    raise ValueError("Notion webhook candidate identities changed")
            else:
                self._mounted(value)
                self._save(
                    value.model_copy(
                        update={
                            "stage": "probe_verified",
                            "integration_id": signal.integration_id,
                            "subscription_id": signal.subscription_id,
                            "probe_digest": signal.payload_digest,
                        }
                    )
                )
            return WebhookIngressResponseV1(status=200, headers={}, body=b"")

    def review_probe(self, *, expected_candidate_digest: str) -> None:
        self._operator()
        with self._locked():
            value = self._load()
            if (
                value.stage != "probe_verified"
                or _record_digest(value) != expected_candidate_digest
            ):
                raise ValueError("Notion webhook candidate review changed")
            self._mounted(value)
            self._save(value.model_copy(update={"stage": "reviewed"}))

    def callback_stage(self, nonce: SecretStr) -> str:
        """Public callback gate; never invokes operator-only setup views."""
        with self._locked():
            value = self._load()
            self._guard(value, expires=value.stage != "reviewed")
            if _digest(nonce.get_secret_value().encode()) != value.nonce_digest:
                raise ValueError("Notion webhook callback nonce is unavailable")
            return value.stage

    def configured_pins(self) -> tuple[str, str]:
        with self._locked():
            value = self._load()
            self._guard(value, expires=False)
            if (
                value.stage != "reviewed"
                or value.integration_id is None
                or value.subscription_id is None
            ):
                raise ValueError("Notion webhook subscription is not reviewed")
            token = self._resolve()
            if _digest(token.get_secret_value().encode()) != value.token_digest:
                raise ValueError("Notion webhook signing token changed")
            self._guard(value, expires=False)
            return value.integration_id, value.subscription_id
