import json
import os
import ssl
import threading
from collections.abc import Iterator
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pydantic import ValidationError

from fyralis.app.github_pull_code_oidc_discovery import (
    GitHubPullCodeOidcDiscoveryConfigV1,
    OidcDiscoveryJwksProviderV1,
)
from fyralis.app.github_pull_code_oidc_https import (
    GitHubPullCodeOidcHttpsConfigV1,
    OidcHttpsTransportError,
    OidcUrlLibHttpsTransportV1,
)
from tests.app.test_github_pull_code_oidc_identity import NOW, _b64url


class _Clock:
    def now(self) -> datetime:
        return datetime.fromtimestamp(NOW, tz=UTC)


class _ServerState:
    def __init__(self) -> None:
        self.base_url = ""
        self.hits: list[str] = []
        self.request_headers: dict[str, str] = {}
        self.jwks: dict[str, object] = {"keys": []}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    state: _ServerState

    def do_GET(self) -> None:
        self.state.hits.append(self.path)
        self.state.request_headers = {key.casefold(): value for key, value in self.headers.items()}
        if self.path == "/.well-known/openid-configuration":
            self._json(
                {
                    "issuer": self.state.base_url,
                    "jwks_uri": self.state.base_url + "jwks.json",
                }
            )
        elif self.path == "/jwks.json":
            self._json(self.state.jwks)
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", self.state.base_url + "target")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/target":
            self._json({"unexpected": True})
        elif self.path == "/oversized-length":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "999999")
            self.end_headers()
        elif self.path == "/oversized-stream":
            body = b"x" * 65
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/slow":
            threading.Event().wait(1.25)
            with suppress(BrokenPipeError, ssl.SSLError):
                self._json({"too_late": True})
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def _json(self, payload: object) -> None:
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


class _TlsServer:
    def __init__(self, server: ThreadingHTTPServer, state: _ServerState, cert_path: Path) -> None:
        self.server = server
        self.state = state
        self.cert_path = cert_path

    @property
    def base_url(self) -> str:
        return self.state.base_url


@pytest.fixture
def tls_server(tmp_path: Path) -> Iterator[_TlsServer]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(tz=UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(private_key, hashes.SHA256())
    )
    cert_path = tmp_path / "oidc-test-cert.pem"
    key_path = tmp_path / "oidc-test-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    state = _ServerState()
    handler = type("BoundHandler", (_Handler,), {"state": state})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.minimum_version = ssl.TLSVersion.TLSv1_2
    server_context.load_cert_chain(cert_path, key_path)
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    port = server.server_address[1]
    state.base_url = f"https://localhost:{port}/"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield _TlsServer(server, state, cert_path)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _trusted_context(server: _TlsServer) -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=str(server.cert_path))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _transport(server: _TlsServer) -> OidcUrlLibHttpsTransportV1:
    return OidcUrlLibHttpsTransportV1(
        GitHubPullCodeOidcHttpsConfigV1(enabled=True),
        ssl_context=_trusted_context(server),
    )


def _jwk(private_key: rsa.RSAPrivateKey) -> dict[str, str]:
    public = private_key.public_key().public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": "local-key-1",
        "n": _b64url(public.n),
        "e": _b64url(public.e),
    }


def test_https_transport_configuration_is_disabled_and_closed() -> None:
    assert GitHubPullCodeOidcHttpsConfigV1().enabled is False
    with pytest.raises(ValidationError, match="extra"):
        GitHubPullCodeOidcHttpsConfigV1.model_validate(
            {"enabled": False, "verify_tls": False}, strict=True
        )


def test_disabled_transport_fails_before_network(tls_server: _TlsServer) -> None:
    transport = OidcUrlLibHttpsTransportV1(GitHubPullCodeOidcHttpsConfigV1())

    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed"):
        transport.fetch(tls_server.base_url, timeout_seconds=1, maximum_body_bytes=1024)

    assert tls_server.state.hits == []


def test_https_transport_fetches_discovery_and_jwks_without_ambient_proxy(
    tls_server: _TlsServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tls_server.state.jwks = {"keys": [_jwk(signing_key)]}
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    transport = _transport(tls_server)
    provider = OidcDiscoveryJwksProviderV1(
        GitHubPullCodeOidcDiscoveryConfigV1(
            enabled=True,
            issuer=tls_server.base_url,
            request_timeout_seconds=2,
        ),
        transport=transport,
        clock=_Clock(),
    )

    keys = provider.read("local-key-1")

    assert keys.keys[0].kid == "local-key-1"
    assert tls_server.state.hits == ["/.well-known/openid-configuration", "/jwks.json"]
    assert tls_server.state.request_headers["accept"] == "application/json"
    assert tls_server.state.request_headers["accept-encoding"] == "identity"
    assert "authorization" not in tls_server.state.request_headers
    assert "cookie" not in tls_server.state.request_headers


def test_https_transport_rejects_redirect_without_following_target(tls_server: _TlsServer) -> None:
    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed") as captured:
        _transport(tls_server).fetch(
            tls_server.base_url + "redirect", timeout_seconds=2, maximum_body_bytes=1024
        )

    assert captured.value.__cause__ is None
    assert tls_server.state.hits == ["/redirect"]


def test_https_transport_requires_trusted_certificate_and_matching_hostname(
    tls_server: _TlsServer,
) -> None:
    default_transport = OidcUrlLibHttpsTransportV1(GitHubPullCodeOidcHttpsConfigV1(enabled=True))
    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed"):
        default_transport.fetch(tls_server.base_url, timeout_seconds=2, maximum_body_bytes=1024)

    wrong_host_url = tls_server.base_url.replace("localhost", "127.0.0.1")
    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed"):
        _transport(tls_server).fetch(wrong_host_url, timeout_seconds=2, maximum_body_bytes=1024)


def test_https_transport_rejects_insecure_injected_context() -> None:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

    with pytest.raises(ValueError, match="certificate and hostname verification"):
        OidcUrlLibHttpsTransportV1(
            GitHubPullCodeOidcHttpsConfigV1(enabled=True), ssl_context=context
        )

    legacy_context = ssl.create_default_context()
    legacy_context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
    with pytest.raises(ValueError, match=r"TLS 1\.2"):
        OidcUrlLibHttpsTransportV1(
            GitHubPullCodeOidcHttpsConfigV1(enabled=True), ssl_context=legacy_context
        )


@pytest.mark.parametrize("path", ["oversized-length", "oversized-stream"])
def test_https_transport_enforces_body_bound_before_return(
    tls_server: _TlsServer, path: str
) -> None:
    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed"):
        _transport(tls_server).fetch(
            tls_server.base_url + path, timeout_seconds=2, maximum_body_bytes=64
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://identity.invalid/keys",
        "https://user@identity.invalid/keys",
        "https://identity.invalid/keys?tenant=unsafe",
        "https://identity.invalid/keys#fragment",
    ],
)
def test_https_transport_rejects_ambiguous_url_before_network(url: str) -> None:
    transport = OidcUrlLibHttpsTransportV1(GitHubPullCodeOidcHttpsConfigV1(enabled=True))

    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed") as captured:
        transport.fetch(url, timeout_seconds=2, maximum_body_bytes=1024)

    assert captured.value.__cause__ is None
    assert url not in str(captured.value)


def test_https_transport_does_not_log_or_mutate_proxy_environment(
    tls_server: _TlsServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy-user:proxy-secret@127.0.0.1:1")
    before = dict(os.environ)

    _transport(tls_server).fetch(
        tls_server.base_url + "jwks.json", timeout_seconds=2, maximum_body_bytes=1024
    )

    assert dict(os.environ) == before


def test_https_transport_enforces_socket_timeout(tls_server: _TlsServer) -> None:
    with pytest.raises(OidcHttpsTransportError, match="OIDC HTTPS request failed"):
        _transport(tls_server).fetch(
            tls_server.base_url + "slow", timeout_seconds=1, maximum_body_bytes=1024
        )
