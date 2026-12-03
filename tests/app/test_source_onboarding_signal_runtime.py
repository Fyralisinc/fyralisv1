from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

import pytest

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionTransitionReceiptV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_signal_runtime import (
    SignalCliJsonRpcClientV1,
    SignalSourceOnboardingRuntimeConfigV1,
    compose_signal_source_onboarding_runtime_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.signal import SignalNativeAuthorityV1
from fyralis.foundation import SourceInstanceId, TenantId

ACI = "11111111-1111-4111-8111-111111111111"
CONTACT = "22222222-2222-4222-8222-222222222222"
ORIGIN = "https://fyralis.example"


class _MemoryStore:
    def __init__(self) -> None:
        self.snapshot: SourceConnectionSnapshotV1 | None = None
        self.receipts: list[SourceConnectionTransitionReceiptV1] = []

    def load(self, **_kwargs) -> SourceConnectionLifecycleV1 | None:  # type: ignore[no-untyped-def]
        if self.snapshot is None:
            return None
        return SourceConnectionLifecycleV1.restore(
            snapshot=self.snapshot,
            receipts=tuple(self.receipts),
            commit_transition=self.commit_transition,
        )

    def commit_transition(
        self,
        previous: SourceConnectionSnapshotV1,
        replacement: SourceConnectionSnapshotV1,
        receipt: SourceConnectionTransitionReceiptV1,
    ) -> None:
        if self.snapshot is not None and previous != self.snapshot:
            raise AssertionError("stale test writer")
        self.snapshot = replacement
        self.receipts.append(receipt)


_FAKE_SIGNAL_CLI = f'''#!/usr/bin/env python3
import json
import os
import signal
import socket
import sys

if "--version" in sys.argv:
    print("signal-cli 0.14.9")
    raise SystemExit(0)

socket_path = sys.argv[sys.argv.index("--socket") + 1]
data_dir = sys.argv[sys.argv.index("--data-dir") + 1]
with open(os.path.join(data_dir, "daemon-argv.json"), "w", encoding="utf-8") as stream:
    json.dump(sys.argv[1:], stream)

listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
listener.bind(socket_path)
os.chmod(socket_path, 0o600)
listener.listen(20)

def stop(*_args):
    listener.close()
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)
while True:
    connection, _ = listener.accept()
    with connection:
        raw = b""
        while not raw.endswith(b"\\n"):
            value = connection.recv(65536)
            if not value:
                break
            raw += value
        request = json.loads(raw)
        method = request["method"]
        if method == "startLink":
            result = {{"deviceLinkUri": "sgnl://linkdevice?uuid=synthetic&pub_key=synthetic"}}
        elif method == "finishLink":
            result = {{"number": None, "aci": "{ACI}"}}
        elif method == "listAccounts":
            result = [{{"number": None, "aci": "{ACI}"}}]
        elif method == "listGroups":
            result = [{{
                "id": "Z3JvdXAtMQ==", "name": "Atlas Engineering", "description": "",
                "isMember": True, "isBlocked": False, "messageExpirationTime": 0,
                "members": [], "pendingMembers": [], "requestingMembers": [], "admins": [],
                "banned": [], "permissionAddMember": "EVERY_MEMBER",
                "permissionEditDetails": "EVERY_MEMBER", "permissionSendMessage": "EVERY_MEMBER",
                "groupInviteLink": None, "isTerminated": False
            }}]
        elif method == "listContacts":
            result = [{{
                "number": "+15550000001", "uuid": "{CONTACT}", "username": None,
                "name": "Maya", "givenName": "Maya", "familyName": None,
                "nickName": None, "nickGivenName": None, "nickFamilyName": None,
                "note": None, "color": None, "isArchived": False, "isBlocked": False,
                "isHidden": False, "messageExpirationTime": 0, "profileSharing": True,
                "unregistered": False, "profile": None
            }}]
        else:
            response = {{"jsonrpc": "2.0", "id": request["id"], "error": {{"code": -1}}}}
            connection.sendall(json.dumps(response).encode() + b"\\n")
            continue
        response = {{"jsonrpc": "2.0", "id": request["id"], "result": result}}
        connection.sendall(json.dumps(response).encode() + b"\\n")
'''


def _executable(tmp_path: Path) -> Path:
    path = tmp_path / "signal-cli"
    path.write_text(_FAKE_SIGNAL_CLI)
    path.chmod(0o700)
    return path


def _config(tmp_path: Path, socket_path: Path) -> SignalSourceOnboardingRuntimeConfigV1:
    executable = _executable(tmp_path)
    authority = SignalNativeAuthorityV1(
        tenant_id=TenantId("tenant-atlas"),
        source_instance_id=SourceInstanceId("signal:atlas"),
        connector_installation_id="signal-atlas",
        installation_generation=3,
        account_aci=ACI,
        account_owner_principal_id="principal-owner",
        account_wide_collection_approved=True,
        bridge_version="0.14.9",
        bridge_executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        unix_socket_path=str(socket_path),
        local_state_directory_reference=EnvironmentSecretReferenceV1(
            variable_name="SIGNAL_STATE_DIRECTORY"
        ),
    )
    return SignalSourceOnboardingRuntimeConfigV1(
        authority=authority,
        executable_path=executable,
        disabled_configuration_path=tmp_path / "disabled/signal.json",
        activation_directory=tmp_path / "active",
        canary_item_limit=2,
        startup_timeout_seconds=5,
        rpc_timeout_seconds=5,
    )


def _post(app, path: str, csrf: str, **values: object):  # type: ignore[no-untyped-def]
    body = urlencode({"csrf_token": csrf, "generation": "3", **values}, doseq=True).encode()
    return app.handle(
        "POST",
        path,
        {"origin": ORIGIN, "content-type": "application/x-www-form-urlencoded"},
        body,
        csrf_token=csrf,
    )


@pytest.fixture
def signal_socket():
    # Unix-domain paths are bounded on macOS and Linux; own a short private directory.
    with tempfile.TemporaryDirectory(prefix="fyr-sig-", dir="/tmp") as directory:
        yield Path(directory) / "rpc.sock"


@pytest.mark.skipif(
    sys.platform != "linux",
    reason="Signal daemon authority requires Linux /run or /var/run; no runtime guard is weakened",
)
def test_signal_runtime_links_inventories_canaries_activates_and_recovers(
    tmp_path: Path,
) -> None:
    socket_path = Path(f"/run/user/{os.getuid()}/fyralis-signal-{uuid.uuid4().hex}.sock")
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    config = _config(tmp_path, socket_path)
    store = _MemoryStore()
    runtime = compose_signal_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-atlas",
        origin=ORIGIN,
        store=store,  # type: ignore[arg-type]
        environment={"SIGNAL_STATE_DIRECTORY": str(state)},
    )
    try:
        assert _post(runtime.mounted_app, "/link", "csrf").status == 303
        for _ in range(100):
            response = _post(runtime.mounted_app, "/refresh", "csrf")
            if runtime.binding.lifecycle.snapshot.state.value == "authority_verified":
                assert response.status == 303
                break
            time.sleep(0.01)
        else:
            raise AssertionError("linked-device fixture did not complete")
        assert (
            _post(
                runtime.mounted_app,
                "/selection",
                "csrf",
                conversation_id=["group:Z3JvdXAtMQ==", f"recipient:{CONTACT}"],
            ).status
            == 303
        )
        assert _post(runtime.mounted_app, "/canary", "csrf").status == 303
        assert runtime.binding.lifecycle.snapshot.canary_item_count == 2
        assert _post(runtime.mounted_app, "/ready", "csrf").status == 303
        assert _post(runtime.mounted_app, "/activate", "csrf").status == 303
    finally:
        runtime.close()

    argv = json.loads((state / "daemon-argv.json").read_text())
    assert "--receive-mode" in argv and argv[argv.index("--receive-mode") + 1] == "manual"
    assert {"--ignore-attachments", "--ignore-stories", "--no-receive-stdout"} <= set(argv)
    disabled = config.disabled_configuration_path.read_bytes()
    enabled_path = config.activation_directory / "signal-native-installation.json"
    enabled = enabled_path.read_bytes()
    assert config.disabled_configuration_path.stat().st_mode & 0o777 == 0o600
    assert enabled_path.stat().st_mode & 0o777 == 0o600
    assert b"sgnl://" not in disabled + enabled
    assert str(state).encode() not in disabled + enabled

    restarted = compose_signal_source_onboarding_runtime_v1(
        config,
        tenant_id="tenant-atlas",
        origin=ORIGIN,
        store=store,  # type: ignore[arg-type]
        environment={"SIGNAL_STATE_DIRECTORY": str(state)},
    )
    try:
        assert restarted.binding.lifecycle.snapshot.state.value == "active"
    finally:
        restarted.close()
        socket_path.unlink(missing_ok=True)


def test_signal_runtime_rejects_changed_binary_and_broad_state_custody(tmp_path: Path) -> None:
    socket_path = Path(f"/run/user/{os.getuid()}/fyralis-signal-{uuid.uuid4().hex}.sock")
    config = _config(tmp_path, socket_path)
    state = tmp_path / "state"
    state.mkdir(mode=0o755)
    with pytest.raises(ValueError, match="custody"):
        compose_signal_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=_MemoryStore(),  # type: ignore[arg-type]
            environment={"SIGNAL_STATE_DIRECTORY": str(state)},
        )
    state.chmod(0o700)
    config.executable_path.write_text(_FAKE_SIGNAL_CLI + "\n")
    config.executable_path.chmod(0o700)
    with pytest.raises(ValueError, match="digest"):
        compose_signal_source_onboarding_runtime_v1(
            config,
            tenant_id="tenant-atlas",
            origin=ORIGIN,
            store=_MemoryStore(),  # type: ignore[arg-type]
            environment={"SIGNAL_STATE_DIRECTORY": str(state)},
        )


def test_signal_json_rpc_rejects_extra_frames(signal_socket: Path) -> None:
    path = signal_socket
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)

    def respond() -> None:
        connection, _ = server.accept()
        with connection:
            request = json.loads(connection.recv(65_536))
            response = {"jsonrpc": "2.0", "id": request["id"], "result": []}
            raw = json.dumps(response).encode() + b"\n" + json.dumps(response).encode() + b"\n"
            connection.sendall(raw)

    import threading

    thread = threading.Thread(target=respond)
    thread.start()
    try:
        client = SignalCliJsonRpcClientV1(path, timeout_seconds=1, maximum_bytes=4096)
        with pytest.raises(TrialOnboardingError, match="multiple"):
            client.call("listAccounts")
    finally:
        thread.join(timeout=2)
        server.close()


def test_signal_config_contains_no_state_directory_or_link_secret(tmp_path: Path) -> None:
    socket_path = Path(f"/run/user/{os.getuid()}/fyralis-signal-{uuid.uuid4().hex}.sock")
    payload = _config(tmp_path, socket_path).model_dump_json()
    assert "sgnl://" not in payload
    assert str(tmp_path / "state") not in payload
    assert "SIGNAL_STATE_DIRECTORY" in payload
    assert stat.S_ISREG(_config(tmp_path, socket_path).executable_path.stat().st_mode)
