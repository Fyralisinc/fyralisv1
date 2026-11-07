"""Concrete supervised signal-cli onboarding composition."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import subprocess
import threading
import time
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Self
from uuid import UUID

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_signal import (
    SignalOnboardingConfigurationV1,
    SignalOnboardingConversationV1,
    SignalOnboardingInventoryV1,
    SignalSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_signal_http import SignalSourceOnboardingHttpApp
from fyralis.connectors import SignalNativeAuthorityV1
from fyralis.foundation import Contract

_ALLOWED_METHODS = frozenset(
    {"finishLink", "listAccounts", "listContacts", "listGroups", "startLink"}
)


class SignalSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for one unofficial linked-device generation."""

    authority: SignalNativeAuthorityV1
    executable_path: Path
    disabled_configuration_path: Path
    activation_directory: Path
    device_name: str = Field(default="Fyralis", min_length=1, max_length=64)
    canary_item_limit: int = Field(ge=1, le=100)
    startup_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    rpc_timeout_seconds: float = Field(default=30.0, gt=0, le=120)

    @field_validator("executable_path", "disabled_configuration_path", "activation_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Signal onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def disabled_and_distinct(self) -> Self:
        enabled = self.activation_directory / "signal-native-installation.json"
        if self.authority.enabled:
            raise ValueError("Signal onboarding authority must start disabled")
        if self.disabled_configuration_path.resolve() == enabled.resolve():
            raise ValueError("Signal disabled and enabled artifacts must differ")
        if not self.device_name.strip():
            raise ValueError("Signal linked-device name is required")
        return self


class _SignalConfigurationArtifactV1(Contract):
    schema_version: str = "signal-onboarding-configuration-v1"
    authority: SignalNativeAuthorityV1
    selected_conversation_ids: tuple[str, ...]


class SignalCliJsonRpcClientV1:
    """One bounded newline-delimited JSON-RPC exchange over a local Unix socket."""

    def __init__(self, socket_path: Path, *, timeout_seconds: float, maximum_bytes: int) -> None:
        self._path = socket_path
        self._timeout = timeout_seconds
        self._maximum_bytes = maximum_bytes
        self._next_id = 0
        self._lock = threading.Lock()

    def call(self, method: str, params: dict[str, object] | None = None) -> object:
        if method not in _ALLOWED_METHODS:
            raise TrialOnboardingError("Signal onboarding RPC method is not permitted")
        with self._lock:
            self._next_id += 1
            request_id = f"fyralis-onboarding-{self._next_id}"
        request: dict[str, object] = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
        }
        if params is not None:
            request["params"] = params
        payload = json.dumps(request, separators=(",", ":"), sort_keys=True).encode() + b"\n"
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
                connection.settimeout(self._timeout)
                connection.connect(str(self._path))
                connection.sendall(payload)
                response = self._read_line(connection)
        except (OSError, TimeoutError) as error:
            raise TrialOnboardingError("Signal linked-device RPC failed safely") from error
        try:
            decoded = json.loads(response)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise TrialOnboardingError("Signal linked-device RPC response is malformed") from error
        if (
            not isinstance(decoded, dict)
            or set(decoded) not in ({"jsonrpc", "id", "result"}, {"jsonrpc", "id", "error"})
            or decoded.get("jsonrpc") != "2.0"
            or decoded.get("id") != request_id
        ):
            raise TrialOnboardingError("Signal linked-device RPC response changed")
        if "error" in decoded:
            raise TrialOnboardingError("Signal linked-device RPC was rejected")
        return decoded["result"]

    def _read_line(self, connection: socket.socket) -> bytes:
        result = bytearray()
        while len(result) <= self._maximum_bytes:
            chunk = connection.recv(min(65_536, self._maximum_bytes + 1 - len(result)))
            if not chunk:
                break
            result.extend(chunk)
            newline = result.find(b"\n")
            if newline >= 0:
                if result[newline + 1 :]:
                    raise TrialOnboardingError("Signal RPC returned multiple response frames")
                return bytes(result[:newline])
        if len(result) > self._maximum_bytes:
            raise TrialOnboardingError("Signal linked-device RPC response exceeded its bound")
        raise TrialOnboardingError("Signal linked-device RPC response was incomplete")


class SignalCliDaemonOwnerV1:
    """Own one exact, version-pinned, privacy-bounded signal-cli daemon."""

    def __init__(
        self,
        config: SignalSourceOnboardingRuntimeConfigV1,
        *,
        environment: Mapping[str, str],
    ) -> None:
        self._config = config
        self._authority = config.authority
        self._state_directory = self._resolve_state_directory(environment)
        self._process: subprocess.Popen[bytes] | None = None
        self._client: SignalCliJsonRpcClientV1 | None = None
        self._link_thread: threading.Thread | None = None
        self._link_result: str | None = None
        self._link_error: Exception | None = None
        self._link_uri: str | None = None
        self._link_lock = threading.Lock()
        self._verify_executable()

    def start_link(self) -> SecretStr:
        client = self._open()
        result = _object(client.call("startLink"), "startLink")
        uri = _string(result.get("deviceLinkUri"), "deviceLinkUri")
        if not uri.startswith("sgnl://linkdevice?"):
            raise TrialOnboardingError("Signal linked-device URI is invalid")
        with self._link_lock:
            if self._link_thread is not None:
                raise TrialOnboardingError("Signal linked-device request is already pending")
            self._link_uri = uri
            self._link_thread = threading.Thread(
                target=self._finish_link,
                name="fyralis-signal-link",
                daemon=True,
            )
            self._link_thread.start()
        return SecretStr(uri)

    def complete_link(self) -> SignalOnboardingInventoryV1 | None:
        with self._link_lock:
            thread = self._link_thread
            error = self._link_error
            result = self._link_result
        if thread is not None and thread.is_alive():
            return None
        if error is not None:
            raise TrialOnboardingError("Signal linked-device approval failed safely") from error
        if result is not None and result != self._authority.account_aci:
            raise TrialOnboardingError("Signal linked account differs from configured authority")
        return self.inventory()

    def inventory(self) -> SignalOnboardingInventoryV1:
        client = self._open()
        accounts = _array(client.call("listAccounts"), "listAccounts")
        matching = [
            value
            for raw in accounts
            if (value := _object(raw, "account")).get("aci") == self._authority.account_aci
        ]
        if len(matching) != 1:
            raise TrialOnboardingError("Signal linked account authority is unavailable")
        account: dict[str, object] = {"account": self._authority.account_aci}
        groups = _array(client.call("listGroups", account), "listGroups")
        contacts = _array(
            client.call("listContacts", {**account, "allRecipients": True}), "listContacts"
        )
        conversations: dict[str, SignalOnboardingConversationV1] = {}
        for raw in groups:
            value = _object(raw, "group")
            if (
                value.get("isMember") is not True
                or value.get("isBlocked") is True
                or value.get("isTerminated") is True
            ):
                continue
            group_id = _string(value.get("id"), "group id")
            name = _display_name(value, fallbacks=("name",), fallback=group_id)
            conversation_id = f"group:{group_id}"
            conversations[conversation_id] = SignalOnboardingConversationV1(
                conversation_id, name
            )
        for raw in contacts:
            value = _object(raw, "contact")
            if (
                value.get("isBlocked") is True
                or value.get("isHidden") is True
                or value.get("unregistered") is True
            ):
                continue
            uuid = _string(value.get("uuid"), "contact uuid")
            try:
                canonical = str(UUID(uuid))
            except ValueError as error:
                raise TrialOnboardingError("Signal contact identity is malformed") from error
            if canonical != uuid or uuid == self._authority.account_aci:
                continue
            name = _display_name(
                value,
                fallbacks=("name", "givenName", "nickName", "number", "username"),
                fallback=uuid,
            )
            conversation_id = f"recipient:{uuid}"
            conversations[conversation_id] = SignalOnboardingConversationV1(
                conversation_id, name
            )
        if not conversations:
            raise TrialOnboardingError("Signal linked account has no selectable conversations")
        return SignalOnboardingInventoryV1(
            account_aci=self._authority.account_aci,
            conversations=tuple(conversations[key] for key in sorted(conversations)),
        )

    def canary(self, configuration: SignalOnboardingConfigurationV1, limit: int) -> int:
        if configuration.authority.enabled or configuration.authority != self._authority:
            raise TrialOnboardingError("Signal canary requires exact disabled authority")
        inventory = self.inventory()
        visible = {item.conversation_id for item in inventory.conversations}
        if not set(configuration.selected_conversation_ids) <= visible:
            raise TrialOnboardingError("Signal canary scope is no longer visible")
        return min(len(configuration.selected_conversation_ids), limit)

    def close(self) -> None:
        process = self._process
        self._process = None
        self._client = None
        if process is None:
            return
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)

    def _open(self) -> SignalCliJsonRpcClientV1:
        process = self._process
        if process is not None and process.poll() is None and self._client is not None:
            return self._client
        if process is not None:
            self.close()
        socket_path = Path(self._authority.unix_socket_path)
        socket_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (
            socket_path.parent.is_symlink()
            or not socket_path.parent.is_dir()
            or socket_path.parent.stat().st_mode & 0o077
        ):
            raise TrialOnboardingError("Signal runtime socket directory custody is invalid")
        if socket_path.exists() or socket_path.is_symlink():
            socket_path.unlink()
        command = (
            str(self._config.executable_path),
            "--data-dir",
            str(self._state_directory),
            "--scrub-log",
            "daemon",
            "--socket",
            str(socket_path),
            "--ignore-attachments",
            "--ignore-stories",
            "--ignore-avatars",
            "--ignore-stickers",
            "--no-receive-stdout",
            "--receive-mode",
            "manual",
        )
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        except OSError as error:
            raise TrialOnboardingError("Signal daemon could not start safely") from error
        deadline = time.monotonic() + self._config.startup_timeout_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise TrialOnboardingError("Signal daemon exited during startup")
            if socket_path.is_socket():
                self._client = SignalCliJsonRpcClientV1(
                    socket_path,
                    timeout_seconds=self._config.rpc_timeout_seconds,
                    maximum_bytes=self._authority.maximum_event_bytes,
                )
                return self._client
            time.sleep(0.01)
        self.close()
        raise TrialOnboardingError("Signal daemon startup timed out")

    def _finish_link(self) -> None:
        try:
            uri = self._link_uri
            if uri is None:
                raise TrialOnboardingError("Signal linked-device URI is unavailable")
            result = _object(
                self._open().call(
                    "finishLink", {"deviceLinkUri": uri, "deviceName": self._config.device_name}
                ),
                "finishLink",
            )
            aci = _string(result.get("aci"), "linked account ACI")
            if str(UUID(aci)) != aci:
                raise TrialOnboardingError("Signal linked account ACI is malformed")
            with self._link_lock:
                self._link_result = aci
        except Exception as error:
            with self._link_lock:
                self._link_error = error

    def _resolve_state_directory(self, environment: Mapping[str, str]) -> Path:
        variable = self._authority.local_state_directory_reference.variable_name
        raw = environment.get(variable)
        if not isinstance(raw, str) or not raw:
            raise ValueError("Signal local state directory reference is unavailable")
        path = Path(raw)
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("Signal local state directory must be an absolute confined path")
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.is_symlink() or not path.is_dir() or path.stat().st_mode & 0o077:
            raise ValueError("Signal local state directory custody is invalid")
        return path

    def _verify_executable(self) -> None:
        path = self._config.executable_path
        if path.is_symlink() or not path.is_file():
            raise ValueError("Signal executable is unavailable")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != self._authority.bridge_executable_sha256:
            raise ValueError("Signal executable digest differs from authority")
        try:
            result = subprocess.run(
                (str(path), "--version"),
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("Signal executable version check failed") from error
        if result.stdout.decode(errors="replace").strip() not in {
            self._authority.bridge_version,
            f"signal-cli {self._authority.bridge_version}",
        }:
            raise ValueError("Signal executable version differs from authority")


class _MountedSignalActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Signal setup route")


@dataclass(frozen=True, slots=True)
class SignalSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: SignalSourceOnboardingHttpApp
    owner: SignalCliDaemonOwnerV1

    def close(self) -> None:
        self.owner.close()


def compose_signal_source_onboarding_runtime_v1(
    config: SignalSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    environment: Mapping[str, str],
) -> SignalSourceOnboardingRuntimeV1:
    """Bind one exact local daemon owner to durable reviewed scope artifacts."""
    authority = config.authority
    if str(authority.tenant_id) != tenant_id:
        raise ValueError("Signal source onboarding tenant does not match runtime")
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
        raise ValueError("Signal canary bound changed for the saved generation")
    owner = SignalCliDaemonOwnerV1(config, environment=environment)
    enabled_path = config.activation_directory / "signal-native-installation.json"

    def persist(value: SignalOnboardingConfigurationV1) -> None:
        write_private_contract(
            enabled_path if value.authority.enabled else config.disabled_configuration_path,
            _SignalConfigurationArtifactV1(
                authority=value.authority,
                selected_conversation_ids=value.selected_conversation_ids,
            ),
        )

    def load(enabled: bool) -> SignalOnboardingConfigurationV1:
        path = enabled_path if enabled else config.disabled_configuration_path
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
                raise ValueError("unprotected artifact")
            artifact = _SignalConfigurationArtifactV1.model_validate_json(
                path.read_bytes(), strict=True
            )
        except (OSError, ValueError) as error:
            raise TrialOnboardingError("Signal reviewed configuration is unavailable") from error
        if artifact.authority.enabled is not enabled:
            raise TrialOnboardingError("Signal configuration enablement differs from artifact")
        return SignalOnboardingConfigurationV1(
            artifact.authority, artifact.selected_conversation_ids
        )

    try:
        bridge = SignalSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority_template=authority,
            start_link=owner.start_link,
            complete_link=owner.complete_link,
            run_bounded_canary=owner.canary,
            persist_configuration=persist,
            load_configuration=load,
        )
    except Exception:
        owner.close()
        raise
    return SignalSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedSignalActions()),
        mounted_app=SignalSourceOnboardingHttpApp(
            bridge,
            installation_generation=authority.installation_generation,
            origin=origin,
        ),
        owner=owner,
    )


def _object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise TrialOnboardingError(f"Signal {label} response is malformed")
    return value


def _array(value: object, label: str) -> list[object]:
    if not isinstance(value, list) or len(value) > 100_000:
        raise TrialOnboardingError(f"Signal {label} response is malformed")
    return value


def _string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 4_096:
        raise TrialOnboardingError(f"Signal {label} is malformed")
    return value


def _display_name(
    value: dict[str, object], *, fallbacks: tuple[str, ...], fallback: str
) -> str:
    for key in fallbacks:
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()[:512]
    return fallback[:512]


__all__ = [
    "SignalCliDaemonOwnerV1",
    "SignalCliJsonRpcClientV1",
    "SignalSourceOnboardingRuntimeConfigV1",
    "SignalSourceOnboardingRuntimeV1",
    "compose_signal_source_onboarding_runtime_v1",
]
