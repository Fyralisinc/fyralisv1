"""Guided, generation-fenced Telegram reconnect over the existing native setup service."""

from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Mapping
from threading import RLock

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
)
from fyralis.app.source_onboarding_telegram_runtime import (
    TelegramManagedActiveTransportV2,
    TelegramSourceOnboardingRuntimeConfigV1,
    TelegramSourceOnboardingRuntimeV1,
    _MountedTelegramActions,
    compose_telegram_source_onboarding_runtime_v1,
)
from fyralis.app.telegram_app_credentials import (
    TelegramAppCredentialStoreV1,
    load_telegram_app_environment_v1,
)
from fyralis.app.telegram_current import (
    telegram_original_account_v2,
    telegram_runtime_generation_v1,
)
from fyralis.app.telegram_onboarding import read_telegram_installation_v1
from fyralis.app.telegram_onboarding_runtime import _load_authority


class TelegramManagedOnboardingRuntimeV2:
    def __init__(
        self,
        config: TelegramSourceOnboardingRuntimeConfigV1,
        *,
        tenant_id: str,
        origin: str,
        store: PostgresSourceConnectionStoreV1,
        environment: Mapping[str, str],
        patch_secret: KubernetesSecretPatch | None = None,
    ) -> None:
        self._config, self._tenant, self._origin = config, tenant_id, origin
        self._store, self._environment = store, environment
        self._floor = _load_authority(config.authority_path)
        if config.app_credentials is None:
            raise ValueError("Managed Telegram requires guided app credential custody")
        self._patch_secret = patch_secret or InClusterKubernetesSecretPatchV1()
        if self._floor.tenant_id != tenant_id:
            raise PermissionError("Telegram managed setup tenant differs from approved authority")
        self._lock = RLock()
        self._cached: TelegramSourceOnboardingRuntimeV1 | None = None
        self._generation = 0
        initial = self.current_runtime()
        self.binding = SourceOnboardingBinding(
            initial.binding.lifecycle,
            _MountedTelegramActions(),
            lifecycle_provider=lambda: self.current_runtime().binding.lifecycle,
        )
        self.mounted_app = _TelegramCurrentGenerationAppV2(self)
        self.acquisition_transport = TelegramManagedActiveTransportV2(
            config, store=store, tenant_id=tenant_id, environment=environment
        )

    def _generation_authority(
        self, selected: TelegramSourceOnboardingRuntimeConfigV1, generation: int
    ) -> None:
        expected = self._floor.model_copy(update={"installation_generation": generation})
        path = selected.authority_path
        if path.exists():
            if _load_authority(path) != expected:
                raise PermissionError("Telegram successor app/account-owner authority changed")
            return
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if path.parent.is_symlink() or stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
            raise PermissionError("Telegram successor authority directory must remain private")
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(descriptor, "w") as stream:
                stream.write(expected.model_dump_json())
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                if _load_authority(path) != expected:
                    raise PermissionError(
                        "Telegram successor authority was concurrently replaced"
                    ) from None
        finally:
            os.unlink(temporary)

    def current_runtime(self) -> TelegramSourceOnboardingRuntimeV1:
        with self._lock:
            generation = self._store.latest_generation(
                connector_installation_id=self._floor.connector_installation_id,
                minimum_generation=self._floor.installation_generation,
            )
            saved = self._store.load(
                connector_installation_id=self._floor.connector_installation_id,
                installation_generation=generation,
            )
            if (
                self._cached is not None
                and self._generation == generation
                and (saved is None or saved.snapshot == self._cached.binding.lifecycle.snapshot)
            ):
                return self._cached
            if self._cached is not None:
                self._cached.close()
                self._cached = None
            selected = telegram_runtime_generation_v1(self._config, generation)
            self._generation_authority(selected, generation)
            expected_account = None
            if generation > self._floor.installation_generation:
                expected_account = telegram_original_account_v2(self._config, store=self._store)
            reference: list[TelegramSourceOnboardingRuntimeV1] = []
            app_credentials = selected.app_credentials
            assert app_credentials is not None
            selected_authority = _load_authority(selected.authority_path)
            app = TelegramAppCredentialStoreV1(
                app_credentials,
                selected_authority,
                store=self._store,
                patch_secret=self._patch_secret,
                session_root=selected.session_root,
                predecessor_generation=generation - 1
                if generation > self._floor.installation_generation
                else None,
            )

            def owner_environment() -> Mapping[str, str]:
                values = load_telegram_app_environment_v1(
                    app_credentials, selected_authority, store=self._store
                )
                if self._environment.get("PYTHONPATH"):
                    values["PYTHONPATH"] = self._environment["PYTHONPATH"]
                return values

            def app_changed() -> None:
                if self._cached is not None:
                    self._cached.close()
                    self._cached = None

            def validate_current() -> None:
                latest = self._store.latest_generation(
                    connector_installation_id=self._floor.connector_installation_id,
                    minimum_generation=self._floor.installation_generation,
                )
                persisted = self._store.load(
                    connector_installation_id=self._floor.connector_installation_id,
                    installation_generation=latest,
                )
                if (
                    latest != generation
                    or not reference
                    or self._cached is not reference[0]
                    or (
                        persisted is not None
                        and (
                            persisted.snapshot != reference[0].binding.lifecycle.snapshot
                            or persisted.snapshot.state
                            in {
                                SourceConnectionStateV1.PAUSED,
                                SourceConnectionStateV1.DISCONNECTED,
                                SourceConnectionStateV1.ACTION_REQUIRED,
                            }
                        )
                    )
                ):
                    raise SourceConnectionGenerationError(
                        "Telegram setup is stale; return to current setup"
                    )

            fenced = saved is not None and saved.snapshot.state in {
                SourceConnectionStateV1.DISCONNECTED,
                SourceConnectionStateV1.ACTION_REQUIRED,
            }
            runtime = compose_telegram_source_onboarding_runtime_v1(
                selected,
                tenant_id=self._tenant,
                origin=self._origin,
                store=self._store,
                environment=owner_environment,
                validate_current=validate_current,
                expected_account_user_id=expected_account,
                reconnect=lambda: self.reconnect(generation),
                require_generation=True,
                restore_existing_artifacts=not fenced,
                lifecycle_action=lambda action: self.lifecycle_action(generation, action),
                app_store=app,
                app_changed=app_changed,
            )
            reference.append(runtime)
            self._cached, self._generation = runtime, generation
            return runtime

    def reconnect(self, expected_generation: int) -> None:
        with self._lock:
            runtime = self.current_runtime()
            lifecycle = runtime.binding.lifecycle
            snapshot = lifecycle.snapshot
            if snapshot.installation_generation != expected_generation or snapshot.state not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.ACTION_REQUIRED,
                SourceConnectionStateV1.DISCONNECTED,
                SourceConnectionStateV1.PAUSED,
                SourceConnectionStateV1.AUTHORITY_VERIFIED,
                SourceConnectionStateV1.SCOPE_SELECTED,
                SourceConnectionStateV1.CANARY_PASSED,
                SourceConnectionStateV1.READY,
            }:
                raise SourceConnectionGenerationError(
                    "Telegram reconnect requires the current reviewed generation"
                )
            selected = telegram_runtime_generation_v1(self._config, expected_generation)
            active = (
                read_telegram_installation_v1(selected.active_installation_path)
                if selected.active_installation_path.exists()
                else None
            )
            prepared = (
                read_telegram_installation_v1(selected.prepared_installation_path)
                if selected.prepared_installation_path.exists()
                else None
            )
            account = telegram_original_account_v2(self._config, store=self._store)
            if (
                snapshot.authority_reference != f"telegram-user://{account}"
                or snapshot.secret_reference != self._config.session_secret_reference
                or not any(
                    r.to_state is SourceConnectionStateV1.AUTHORITY_VERIFIED
                    for r in lifecycle.receipts
                )
            ):
                raise PermissionError("Telegram reconnect lacks exact previous reviewed custody")
            if active is not None and (
                not active.enabled
                or prepared is None
                or prepared.model_copy(update={"enabled": True}) != active
            ):
                raise PermissionError("Telegram reconnect lacks exact active custody")
            if prepared is None:
                if snapshot.selected_scope_ids or snapshot.state not in {
                    SourceConnectionStateV1.AUTHORITY_VERIFIED,
                    SourceConnectionStateV1.DISCONNECTED,
                }:
                    raise PermissionError("Telegram reconnect lacks its selected scope artifact")
            elif (
                prepared.enabled
                or prepared.expected_account_user_id != account
                or any(
                    getattr(prepared, key) != getattr(_load_authority(selected.authority_path), key)
                    for key in (
                        "tenant_id",
                        "source_instance_id",
                        "connector_installation_id",
                        "installation_generation",
                        "account_owner_principal_id",
                        "api_id_reference",
                        "api_hash_reference",
                        "session_encryption_key_reference",
                        "limits",
                    )
                )
                or set(snapshot.selected_scope_ids)
                != {f"telegram-dialog://{item.chat_id}" for item in prepared.selected_dialogs}
            ):
                raise PermissionError("Telegram reconnect lacks exact prepared custody")
            runtime.close()
            if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                lifecycle.disconnect(installation_generation=expected_generation)
            self._store.start_successor(
                connector_installation_id=self._floor.connector_installation_id,
                predecessor_generation=expected_generation,
            )
            self._cached = None

    def lifecycle_action(self, expected_generation: int, action: str) -> None:
        with self._lock:
            runtime = self.current_runtime()
            lifecycle = runtime.binding.lifecycle
            if lifecycle.snapshot.installation_generation != expected_generation:
                raise SourceConnectionGenerationError("Telegram lifecycle action is stale")
            if action == "pause":
                lifecycle.pause(installation_generation=expected_generation)
            elif action == "disconnect":
                if lifecycle.snapshot.state not in {
                    SourceConnectionStateV1.ACTIVE,
                    SourceConnectionStateV1.HEALTHY,
                    SourceConnectionStateV1.PAUSED,
                    SourceConnectionStateV1.ACTION_REQUIRED,
                }:
                    raise ValueError("Telegram disconnect requires a reviewed connection")
                lifecycle.disconnect(installation_generation=expected_generation)
            else:
                raise ValueError("Telegram lifecycle action is unavailable")
            runtime.close()
            self._cached = None
            if hasattr(self, "acquisition_transport"):
                self.acquisition_transport.current_configuration()

    def close(self) -> None:
        with self._lock:
            if self._cached is not None:
                self._cached.close()
                self._cached = None
            if hasattr(self, "acquisition_transport"):
                self.acquisition_transport.close()


class _TelegramCurrentGenerationAppV2:
    def __init__(self, runtime: TelegramManagedOnboardingRuntimeV2) -> None:
        self._runtime = runtime

    @staticmethod
    def allows_unauthenticated(method: str, path: str) -> bool:
        return False

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        with self._runtime._lock:
            return self._runtime.current_runtime().mounted_app.handle(
                method, path, headers, body, csrf_token=csrf_token
            )


def compose_telegram_source_onboarding_runtime_v2(
    config: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    environment: Mapping[str, str],
    patch_secret: KubernetesSecretPatch | None = None,
) -> TelegramManagedOnboardingRuntimeV2:
    return TelegramManagedOnboardingRuntimeV2(
        config,
        tenant_id=tenant_id,
        origin=origin,
        store=store,
        environment=environment,
        patch_secret=patch_secret,
    )


__all__ = ["TelegramManagedOnboardingRuntimeV2", "compose_telegram_source_onboarding_runtime_v2"]
