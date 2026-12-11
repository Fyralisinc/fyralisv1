import hashlib
import json
import subprocess
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import pytest
from cryptography.fernet import Fernet, InvalidToken

from fyralis.app.jira_byoc_broker import JiraBrokerEnrollment, JiraBrokerError, JiraByocBroker
from fyralis.app.jira_byoc_client import JiraBrokerOAuthCoordinatorV1
from fyralis.app.jira_byoc_http import JiraBrokerHttpApp, jira_broker_http_server
from fyralis.app.jira_byoc_store import EncryptedJiraBrokerStore
from fyralis.app.jira_byoc_types import JiraBrokerAccessV1, JiraByocBrokerConfigV1
from fyralis.app.source_oauth_state import MemorySourceOAuthStateStoreV1
from fyralis.app.source_onboarding_jira_oauth import JiraOAuthError
from fyralis.foundation import FrozenClock
from tests.app.test_jira_byoc_broker_core import Provider

CREDENTIAL = "enrollment-test-" + "x" * 40


def enroll():
    return JiraBrokerEnrollment(
        "qa",
        "tenant-qa",
        "jira-qa",
        "https://byoc.example/oauth/jira/callback",
        hashlib.sha256(CREDENTIAL.encode()).hexdigest(),
    )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


@pytest.fixture
def live(tmp_path):
    key = Fernet.generate_key()
    path = tmp_path / "private" / "state.db"
    provider = Provider()
    broker = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    server = jira_broker_http_server(JiraBrokerHttpApp(broker), ("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    config = JiraByocBrokerConfigV1.model_validate_json(
        json.dumps(
            {
                "base_url": base,
                "deployment_id": "qa",
                "credential_reference": {"variable_name": "TEST_BROKER_CREDENTIAL"},
            }
        )
    )
    client = JiraBrokerOAuthCoordinatorV1(
        configuration=config,
        credential=lambda: CREDENTIAL,
        tenant_id="tenant-qa",
        connector_id="jira-qa",
        generation=1,
        origin="https://byoc.example",
        states=MemorySourceOAuthStateStoreV1(),
        clock=FrozenClock(datetime.fromtimestamp(1000, UTC)),
    )
    try:
        yield broker, client, provider, base, path, key
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def authorize(client, base):
    url = client.begin()
    provider_state = parse_qs(urlsplit(url).query)["state"][0]
    with pytest.raises(HTTPError) as result:
        build_opener(NoRedirect()).open(
            base + "/oauth/jira/callback?state=" + provider_state + "&code=synthetic-provider-code"
        )
    assert result.value.code == 303
    callback = parse_qs(urlsplit(result.value.headers["Location"]).query)
    return client.complete(state=callback["state"][0], code=callback["code"][0])


def test_real_http_authorization_access_only_refresh_and_cold_store(live):
    _broker, client, provider, base, path, key = live
    grant = authorize(client, base)
    value = json.loads(grant.token_bundle.get_secret_value())
    assert value["schema_version"] == "jira-broker-access-v1"
    assert "refresh_token" not in value and "PRIVATE-REFRESH" not in json.dumps(value)
    assert client.discover_sites(grant.token_bundle)[0].cloud_id == "site-a"
    newer = client.refresh(grant.token_bundle)
    assert json.loads(newer.get_secret_value())["revision"] == 2
    assert provider.exchanges == provider.rotations == 1
    # Response loss/local staging failure can ask again with the prior revision safely.
    assert client.refresh(grant.token_bundle) == newer and provider.rotations == 1
    cold = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    assert (
        cold.token(enroll(), generation=1, grant_id=value["grant_id"], known_revision=2)["revision"]
        == 2
    )
    assert b"PRIVATE-REFRESH" not in path.read_bytes() and b"access-" not in path.read_bytes()
    with (
        pytest.raises(InvalidToken),
        EncryptedJiraBrokerStore(path, encryption_key=Fernet.generate_key()).transaction(),
    ):
        pass
    # A caller cannot downgrade to a legacy refresh-pair payload.
    with pytest.raises(ValueError):
        JiraBrokerAccessV1.model_validate_json(json.dumps({**value, "refresh_token": "bad"}))
    client.retire()
    with pytest.raises(JiraOAuthError):
        client.refresh(newer)


def test_http_auth_fields_origin_and_callback_replay(live):
    broker, client, provider, base, _path, _key = live
    app = JiraBrokerHttpApp(broker)
    headers = {
        "content-type": "application/json",
        "authorization": "Bearer " + CREDENTIAL,
        "x-fyralis-deployment": "qa",
    }
    body = json.dumps({"generation": 1, "return_state": "x" * 32, "challenge": "a" * 64}).encode()
    for h in [
        {**headers, "authorization": "Bearer wrong"},
        {**headers, "x-fyralis-deployment": "foreign"},
        {**headers, "origin": "https://foreign.example"},
    ]:
        assert app.handle("POST", "/v1/jira/begin", h, body)[0] in {400, 401}
    assert app.handle("POST", "/v1/jira/begin", headers, body[:-1] + b',"generation":2}')[0] == 400
    authorize(client, base)
    before = provider.exchanges
    assert app.handle("GET", "/oauth/jira/callback?state=missing&code=x", {}, b"")[0] == 400
    assert provider.exchanges == before
    assert "PRIVATE-REFRESH" not in str(app.handle("POST", "/v1/jira/token", headers, b"{}"))


def test_ambiguous_refresh_survives_restart_without_second_provider_call(live):
    _broker, client, provider, base, path, key = live
    grant = authorize(client, base)
    payload = json.loads(grant.token_bundle.get_secret_value())
    provider.fail = True
    from fyralis.app.source_oauth_credential_manager import (
        SourceOAuthCredentialRefreshTransientError,
    )

    with pytest.raises(SourceOAuthCredentialRefreshTransientError):
        client.refresh(grant.token_bundle)
    cold = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1100.0,
    )
    with pytest.raises(JiraBrokerError, match="reauthorize"):
        cold.token(enroll(), generation=1, grant_id=payload["grant_id"], known_revision=1)
    assert provider.rotations == 1


def test_parallel_refresh_has_one_owner_and_lost_response_reuses_current_revision(live):
    broker, client, provider, base, _path, _key = live
    grant = authorize(client, base)
    payload = json.loads(grant.token_bundle.get_secret_value())
    entered = threading.Event()
    release = threading.Event()
    original = provider.refresh
    out = []

    def blocked(bundle):
        entered.set()
        assert release.wait(5)
        return original(bundle)

    provider.refresh = blocked
    e = enroll()

    def refresh():
        out.append(
            broker.token(
                e, generation=1, grant_id=payload["grant_id"], known_revision=1, force_refresh=True
            )
        )

    thread = threading.Thread(target=refresh)
    thread.start()
    assert entered.wait(5)
    try:
        with pytest.raises(JiraBrokerError, match="refresh_pending"):
            broker.token(
                e, generation=1, grant_id=payload["grant_id"], known_revision=1, force_refresh=True
            )
    finally:
        release.set()
        thread.join()
    assert provider.rotations == 1 and len(out) == 1
    assert (
        client.refresh(grant.token_bundle).get_secret_value()
        == JiraBrokerAccessV1.model_validate_json(json.dumps(out[0])).encoded().get_secret_value()
    )
    assert provider.rotations == 1


def test_cold_enrollment_reassignment_and_backup_restore_are_fenced(live, tmp_path):
    _broker, client, provider, base, path, key = live
    grant = authorize(client, base)
    payload = json.loads(grant.token_bundle.get_secret_value())
    other = JiraBrokerEnrollment(
        "qa", "foreign-tenant", "jira-qa", enroll().callback, enroll().credential_digest
    )
    reassigned = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(other,),
        now=lambda: 1000.0,
    )
    with pytest.raises(JiraBrokerError, match="enrollment_changed"):
        reassigned.token(other, generation=1, grant_id=payload["grant_id"], known_revision=1)
    backup = tmp_path / "restore-private"
    backup.mkdir(mode=0o700)
    copy = backup / "state.db"
    copy.write_bytes(path.read_bytes())
    copy.chmod(0o600)
    # Run the real offline maintenance entrypoint in fresh processes. It must not contact a
    # provider or start a listener; this operates only on the synthetic encrypted copy.
    for name, content in (("key", key), ("client-secret", b"synthetic-client-secret")):
        target = backup / name
        target.write_bytes(content)
        target.chmod(0o600)
    configuration = backup / "config.json"
    configuration.write_text(
        json.dumps(
            {
                "origin": "https://broker.example",
                "client_id": "synthetic-client",
                "client_secret_file": str(backup / "client-secret"),
                "encryption_key_file": str(backup / "key"),
                "state_path": str(copy),
                "enrollments": [asdict(enroll())],
            }
        )
    )
    configuration.chmod(0o600)
    offline = """
import socket
def forbidden(*args, **kwargs):
    raise AssertionError('offline restore fencing must neither connect nor listen')
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.socket.bind = forbidden
from fyralis.app.jira_byoc_service import main
main()
"""
    for _ in range(2):
        maintenance = subprocess.run(
            [
                sys.executable,
                "-c",
                offline,
                "--config",
                str(configuration),
                "--fence-restored-state",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert maintenance.returncode == 0, maintenance.stderr
        assert "Restored Jira grants fenced" in maintenance.stdout
    restored = JiraByocBroker(
        store=EncryptedJiraBrokerStore(copy, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    restored.fence_restored_state()
    restored.fence_restored_state()  # Repeating offline maintenance does not skip generations.
    restored.begin(enroll(), generation=2, return_state="x" * 32, challenge="a" * 64)
    with pytest.raises(JiraBrokerError, match="stale_generation"):
        restored.token(enroll(), generation=1, grant_id=payload["grant_id"], known_revision=1)
    assert provider.rotations == 0

    @contextmanager
    def serving(broker):
        server = jira_broker_http_server(JiraBrokerHttpApp(broker), ("127.0.0.1", 0))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def successor_client(base, generation):
        return JiraBrokerOAuthCoordinatorV1(
            configuration=JiraByocBrokerConfigV1.model_validate_json(
                json.dumps(
                    {
                        "base_url": base,
                        "deployment_id": "qa",
                        "credential_reference": {"variable_name": "TEST_BROKER_CREDENTIAL"},
                    }
                )
            ),
            credential=lambda: CREDENTIAL,
            tenant_id="tenant-qa",
            connector_id="jira-qa",
            generation=generation,
            origin="https://byoc.example",
            states=MemorySourceOAuthStateStoreV1(),
            clock=FrozenClock(datetime.fromtimestamp(1000, UTC)),
        )

    with serving(restored) as recovered_base:
        old = successor_client(recovered_base, 1)
        with pytest.raises(JiraOAuthError, match="fresh authorization"):
            old.refresh(grant.token_bundle)
        with pytest.raises(JiraOAuthError, match="fresh authorization"):
            old.begin()
        assert provider.exchanges == 1 and provider.rotations == 0
        successor = successor_client(recovered_base, 2)
        corrected = authorize(successor, recovered_base)
        corrected_payload = json.loads(corrected.token_bundle.get_secret_value())
        assert corrected_payload["installation_generation"] == 2
        assert corrected_payload["grant_id"] != payload["grant_id"]
        assert "refresh_token" not in corrected_payload
        assert successor.discover_sites(corrected.token_bundle)[0].cloud_id == "site-a"
        refreshed = successor.refresh(corrected.token_bundle)
        assert json.loads(refreshed.get_secret_value())["revision"] == 2
        assert provider.exchanges == 2 and provider.rotations == 1
    cold = JiraByocBroker(
        store=EncryptedJiraBrokerStore(copy, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    with serving(cold) as cold_base:
        successor = successor_client(cold_base, 2)
        assert successor.refresh(corrected.token_bundle) == refreshed
        assert successor.discover_sites(refreshed)[0].cloud_id == "site-a"
        with pytest.raises(JiraOAuthError, match="fresh authorization"):
            successor_client(cold_base, 1).refresh(grant.token_bundle)
        assert provider.exchanges == 2 and provider.rotations == 1
    assert b"PRIVATE-REFRESH" not in copy.read_bytes() and b"access-" not in copy.read_bytes()


def test_successful_provider_rotation_with_failed_store_commit_requires_reauthorization(live):
    broker, client, provider, base, path, key = live
    grant = authorize(client, base)
    payload = json.loads(grant.token_bundle.get_secret_value())
    from contextlib import contextmanager

    original = broker._store

    class FailingCommit:
        calls = 0

        @contextmanager
        def transaction(self):
            self.calls += 1
            with original.transaction() as state:
                yield state
                if self.calls == 2:
                    raise OSError("simulated durable publication failure")

    broker._store = FailingCommit()
    with pytest.raises(OSError):
        broker.token(
            enroll(),
            generation=1,
            grant_id=payload["grant_id"],
            known_revision=1,
            force_refresh=True,
        )
    cold = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1100.0,
    )
    with pytest.raises(JiraBrokerError, match="reauthorize"):
        cold.token(enroll(), generation=1, grant_id=payload["grant_id"], known_revision=1)
    assert provider.rotations == 1


def test_readiness_detects_wrong_encryption_key_without_provider_call(live):
    broker, _client, provider, _base, path, _key = live
    assert JiraBrokerHttpApp(broker).handle("GET", "/readyz", {}, b"")[0] == 200
    original = path.read_bytes()
    broker._store = EncryptedJiraBrokerStore(path, encryption_key=Fernet.generate_key())
    assert JiraBrokerHttpApp(broker).handle("GET", "/readyz", {}, b"")[0] == 503
    assert path.read_bytes() == original and provider.exchanges == provider.rotations == 0


def test_expired_byoc_access_credential_can_refresh_its_bound_grant(live):
    from datetime import UTC, datetime

    from pydantic import SecretStr

    from fyralis.app.source_onboarding_jira_oauth import jira_token_bundle_expiration

    _broker, client, provider, base, _path, _key = live
    grant = authorize(client, base)
    payload = json.loads(grant.token_bundle.get_secret_value())
    payload["expires_at"] = 900.0
    expired = SecretStr(json.dumps(payload))
    assert (
        jira_token_bundle_expiration(expired, datetime.fromtimestamp(1000, UTC)).timestamp()
        == 900.0
    )
    refreshed = client.refresh(expired)
    assert json.loads(refreshed.get_secret_value())["revision"] == 2 and provider.rotations == 1


def test_scoped_ca_trust_and_hostname_verification(tmp_path, monkeypatch):
    import ipaddress
    import socket
    import ssl
    from datetime import timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    from fyralis.app import bounded_ingestion_http
    from fyralis.app.source_oauth_credential_manager import (
        SourceOAuthCredentialRefreshTransientError,
    )

    monkeypatch.setattr(bounded_ingestion_http, "_ADMISSION_SECONDS", 0.4)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "local-test")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False
        )
        .add_extension(
            x509.KeyUsage(True, False, True, False, False, True, True, False, False), True
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), False)
        .sign(key, hashes.SHA256())
    )
    ca, private = tmp_path / "ca.pem", tmp_path / "key.pem"
    ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    broker = JiraByocBroker(
        store=EncryptedJiraBrokerStore(
            tmp_path / "state" / "state.db", encryption_key=Fernet.generate_key()
        ),
        provider=Provider(),
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    with pytest.raises(ValueError, match="requires TLS"):
        jira_broker_http_server(JiraBrokerHttpApp(broker), ("0.0.0.0", 0))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(ca, private)
    server = jira_broker_http_server(
        JiraBrokerHttpApp(broker), ("127.0.0.1", 0), tls_context=context
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def client(host, trusted):
        config = JiraByocBrokerConfigV1.model_validate(
            {
                "base_url": f"https://{host}:{server.server_port}",
                "deployment_id": "qa",
                "credential_reference": {"variable_name": "TEST_BROKER_CREDENTIAL"},
                "ca_certificate_path": ca if trusted else None,
            }
        )
        return JiraBrokerOAuthCoordinatorV1(
            configuration=config,
            credential=lambda: CREDENTIAL,
            tenant_id="tenant-qa",
            connector_id="jira-qa",
            generation=1,
            origin="https://byoc.example",
            states=MemorySourceOAuthStateStoreV1(),
        )

    stalled = socket.create_connection(server.server_address, timeout=2)
    try:
        assert client("127.0.0.1", True).begin().startswith("https://auth.atlassian.com/")
        for host, trust in [("127.0.0.1", False), ("localhost", True)]:
            with pytest.raises(SourceOAuthCredentialRefreshTransientError):
                client(host, trust).begin()
        assert stalled.recv(1) == b""
        with pytest.raises(ValueError):
            JiraByocBrokerConfigV1.model_validate(
                {
                    "base_url": "https://example.com",
                    "deployment_id": "qa",
                    "credential_reference": {"variable_name": "TEST_BROKER_CREDENTIAL"},
                    "ca_certificate_path": "relative.pem",
                }
            )
    finally:
        stalled.close()
        server.shutdown()
        server.server_close()
        thread.join()


def test_native_truncated_begin_has_feedback_no_durable_flow_and_corrects(live):
    import socket
    from http.client import HTTPConnection, HTTPResponse

    _broker, client, provider, base, path, key = live
    verifier = "synthetic-verifier-" + "x" * 40
    body = json.dumps(
        {
            "generation": 1,
            "return_state": "x" * 32,
            "challenge": hashlib.sha256(verifier.encode()).hexdigest(),
        }
    ).encode()
    with socket.create_connection(("127.0.0.1", urlsplit(base).port), timeout=2) as request:
        request.sendall(
            b"POST /v1/jira/begin HTTP/1.0\r\nContent-Type: application/json\r\n"
            + f"Authorization: Bearer {CREDENTIAL}\r\nX-Fyralis-Deployment: qa\r\nContent-Length: 1000\r\n\r\n".encode()
            + body
        )
        request.shutdown(socket.SHUT_WR)
        response = HTTPResponse(request)
        response.begin()
        assert response.status == 400
        assert b"resend" in response.read()
    with EncryptedJiraBrokerStore(path, encryption_key=key).transaction() as state:
        assert not state["flows"] and not state["grants"] and not state["heads"]
    # Correct framing of the exact original payload, not a replacement begin request.
    corrected = HTTPConnection("127.0.0.1", urlsplit(base).port, timeout=2)
    try:
        corrected.request(
            "POST",
            "/v1/jira/begin",
            body,
            {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + CREDENTIAL,
                "X-Fyralis-Deployment": "qa",
            },
        )
        response = corrected.getresponse()
        assert response.status == 200
        url = json.loads(response.read())["authorization_url"]
    finally:
        corrected.close()
    state = parse_qs(urlsplit(url).query)["state"][0]
    with pytest.raises(HTTPError) as result:
        build_opener(NoRedirect()).open(
            base + "/oauth/jira/callback?state=" + state + "&code=synthetic-provider-code"
        )
    assert result.value.code == 303
    callback = parse_qs(urlsplit(result.value.headers["Location"]).query)
    assert callback["state"] == ["x" * 32]
    value = client._request(
        "redeem", {"generation": 1, "code": callback["code"][0], "verifier": verifier}
    )
    assert value["revision"] == 1
    assert provider.exchanges == 1
    cold = JiraByocBroker(
        store=EncryptedJiraBrokerStore(path, encryption_key=key),
        provider=provider,
        enrollments=(enroll(),),
        now=lambda: 1000.0,
    )
    assert (
        cold.token(enroll(), generation=1, grant_id=value["grant_id"], known_revision=1)["revision"]
        == 1
    )
