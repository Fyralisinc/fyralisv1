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


@pytest.mark.parametrize("tls", [False, True])
def test_actual_service_process_cold_restart_and_loopback_only_plaintext(tmp_path, tls):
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
    import ssl

    tls_args = []
    context = None
    if tls:
        import ipaddress
        from datetime import UTC, datetime, timedelta

        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )
        ca, key_path = private / "cert.pem", private / "tls-key.pem"
        ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        key_path.chmod(0o600)
        tls_args = ["--listen", "0.0.0.0", "--tls-certificate", str(ca), "--tls-key", str(key_path)]
        context = ssl.create_default_context(cafile=str(ca))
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
                *tls_args,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            deadline = time.monotonic() + 20
            while True:
                try:
                    with urlopen(
                        f"{'https' if tls else 'http'}://127.0.0.1:{port}/readyz",
                        timeout=1,
                        context=context,
                    ) as response:
                        assert response.status == 200
                        break
                except OSError:
                    if process.poll() is not None or time.monotonic() > deadline:
                        pytest.fail("service did not become ready")
                    time.sleep(0.05)
            if tls:
                # The actual service must accept healthy TLS clients while another never
                # starts its handshake, then release that connection at the fixed deadline.
                with socket.create_connection(("127.0.0.1", port), timeout=12) as stalled:
                    with urlopen(
                        f"https://127.0.0.1:{port}/readyz", timeout=2, context=context
                    ) as response:
                        assert response.status == 200
                    assert stalled.recv(1) == b""
        finally:
            process.terminate()
            out, err = process.communicate(timeout=10)
        assert process.returncode == 0
        assert b"PRIVATE-PUBLISHER" not in out + err
    assert b"PRIVATE-PUBLISHER" not in (private / "database" / "state.db").read_bytes()
