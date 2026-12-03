"""Exercise the standalone executable without provider calls or real credentials."""

import hashlib
import json
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

import pytest
from cryptography.fernet import Fernet

from fyralis.app.jira_byoc_service import private_file


def test_private_configuration_rejects_readable_or_linked_secret(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("synthetic")
    secret.chmod(0o644)
    with pytest.raises(ValueError):
        private_file(secret)
    secret.chmod(0o600)
    assert private_file(secret) == b"synthetic"
    link = tmp_path / "link"
    link.symlink_to(secret)
    with pytest.raises(ValueError):
        private_file(link)


def test_actual_service_process_cold_restart_and_loopback_only_plaintext(tmp_path):
    private = tmp_path / "service"
    private.mkdir(mode=0o700)
    for name, value in [
        ("publisher", "PRIVATE-PUBLISHER"),
        ("key", Fernet.generate_key().decode()),
    ]:
        p = private / name
        p.write_text(value)
        p.chmod(0o600)
    config = {
        "origin": "https://authorization.example",
        "client_id": "test-publisher",
        "client_secret_file": str(private / "publisher"),
        "encryption_key_file": str(private / "key"),
        "state_path": str(private / "database" / "state.db"),
        "enrollments": [
            {
                "deployment_id": "qa",
                "tenant_id": "tenant-qa",
                "connector_id": "jira-qa",
                "callback": "https://qa.example/oauth/jira/callback",
                "credential_digest": hashlib.sha256(b"fake-deployment-secret").hexdigest(),
            }
        ],
    }
    path = private / "config.json"
    path.write_text(json.dumps(config))
    path.chmod(0o600)
    bad = subprocess.run(
        [
            sys.executable,
            "-m",
            "fyralis.app.jira_byoc_service",
            "--config",
            str(path),
            "--listen",
            "0.0.0.0",
        ],
        capture_output=True,
        timeout=20,
    )
    assert bad.returncode != 0 and b"requires TLS" in bad.stderr
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    fence = subprocess.run(
        [
            sys.executable,
            "-m",
            "fyralis.app.jira_byoc_service",
            "--config",
            str(path),
            "--fence-restored-state",
        ],
        capture_output=True,
        timeout=20,
    )
    assert fence.returncode == 0 and b"grants fenced" in fence.stdout
    for _ in range(2):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "fyralis.app.jira_byoc_service",
                "--config",
                str(path),
                "--port",
                str(port),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 20
            while True:
                try:
                    with urlopen(f"http://127.0.0.1:{port}/readyz", timeout=1) as response:
                        assert response.status == 200
                        break
                except OSError:
                    if process.poll() is not None or time.monotonic() > deadline:
                        pytest.fail("service did not become ready")
                    time.sleep(0.05)
        finally:
            process.terminate()
            out, err = process.communicate(timeout=10)
        assert process.returncode == 0
        assert b"PRIVATE-PUBLISHER" not in out + err
    assert b"PRIVATE-PUBLISHER" not in (private / "database" / "state.db").read_bytes()
