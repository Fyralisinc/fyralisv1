from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import replace
from threading import Event
from urllib.parse import urlencode

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_admin_http import (
    SourceCardView,
    SourceDetailView,
    SourceOnboardingAdminHttpApp,
    SourceOnboardingAdminHttpResponse,
    SourceOnboardingMountedApp,
    build_source_onboarding_admin_server,
)


class FakeController:
    def __init__(self) -> None:
        self.actions: list[tuple[str, int, str]] = []
        self.detail = SourceDetailView(
            key="slack",
            name="Slack <primary>",
            status="needs setup",
            prerequisites=("Workspace admin approval", "A & B"),
            current_step="Authorize the workspace",
            next_action="Begin the bounded canary",
            generation=7,
            actions=("authorize", "start canary"),
            authorization_ownership="customer_owned_app",
            official_documentation_url="https://api.slack.com/authentication/oauth-v2",
        )

    def list_sources(self) -> tuple[SourceCardView, ...]:
        return (
            SourceCardView(
                key="slack",
                name="Slack <primary>",
                status=self.detail.status,
                summary="No workspace authority yet.",
            ),
            SourceCardView(
                key="notion",
                name="Notion",
                status="active",
                summary="Bounded pages are active.",
            ),
        )

    def get_source(self, source_key: str) -> SourceDetailView | None:
        return self.detail if source_key == "slack" else None

    def apply_action(self, *, source_key: str, generation: int, action: str) -> None:
        self.actions.append((source_key, generation, action))


def _app(
    controller: FakeController,
    *,
    mounted_apps: dict[str, SourceOnboardingMountedApp] | None = None,
) -> SourceOnboardingAdminHttpApp:
    tokens = iter(("session-secret", "csrf-secret"))
    return SourceOnboardingAdminHttpApp(
        controller,
        bootstrap_token=SecretStr("bootstrap-secret"),
        origin="http://127.0.0.1:9080",
        secure_cookie=False,
        token_factory=lambda: next(tokens),
        mounted_apps=mounted_apps,
    )


def _login(app: SourceOnboardingAdminHttpApp) -> tuple[str, str]:
    response = app.handle(
        "POST",
        "/session",
        {"Content-Type": "application/x-www-form-urlencoded"},
        b"token=bootstrap-secret",
    )
    assert response.status == 303
    cookie = response.headers["Set-Cookie"].split(";", 1)[0]
    assert "HttpOnly" in response.headers["Set-Cookie"]
    assert "SameSite=Lax" in response.headers["Set-Cookie"]
    assert "SameSite=Strict" not in response.headers["Set-Cookie"]
    return cookie, "csrf-secret"


def test_bootstrap_token_is_accepted_only_as_exact_post_body_and_never_rendered() -> None:
    app = _app(FakeController())

    login = app.handle("GET", "/", {}, b"")
    assert login.status == 200
    assert 'type="password"' in login.body.decode()
    assert "bootstrap-secret" not in login.body.decode()
    query_attempt = app.handle("GET", "/sources?token=bootstrap-secret", {}, b"")
    assert query_attempt.status == 401
    assert app.handle("GET", "/session?token=bootstrap-secret", {}, b"").status == 405
    assert (
        app.handle(
            "POST",
            "/session?token=bootstrap-secret",
            {"Content-Type": "application/x-www-form-urlencoded"},
            b"token=bootstrap-secret",
        ).status
        == 400
    )
    assert (
        app.handle(
            "POST",
            "/session",
            {"Content-Type": "application/x-www-form-urlencoded"},
            b"token=wrong",
        ).status
        == 401
    )

    cookie, _csrf = _login(app)
    assert app.handle("GET", "/", {"Cookie": cookie}, b"").headers["Location"] == "/sources"
    assert (
        app.handle(
            "POST",
            "/session",
            {"Content-Type": "application/x-www-form-urlencoded"},
            b"token=bootstrap-secret",
        ).status
        == 401
    )
    sources = app.handle("GET", "/sources", {"Cookie": cookie}, b"")
    assert sources.status == 200
    text = sources.body.decode()
    assert "Slack &lt;primary&gt;" in text
    assert "needs setup" in text
    assert "Notion" in text
    assert "bootstrap-secret" not in text
    assert "session-secret" not in text
    assert "csrf-secret" not in text
    assert "bootstrap-secret" not in repr(sources)
    assert "Status: needs setup" in text
    assert "Workspace admin approval" in text
    assert "A &amp; B" in text
    assert "Setup is unavailable in this server." in text
    assert "/setup" not in text
    assert "<main" in text
    assert "<script" not in text


def test_source_detail_is_accessible_escaped_and_carries_csrf_action_fields() -> None:
    app = _app(FakeController())
    cookie, csrf = _login(app)

    detail = app.handle("GET", "/sources/slack", {"Cookie": cookie}, b"")
    assert detail.status == 200
    text = detail.body.decode()
    assert "Slack &lt;primary&gt;" in text
    assert "Workspace admin approval" in text
    assert "A &amp; B" in text
    assert "Authorize the workspace" in text
    assert "Begin the bounded canary" in text
    assert "Authorization ownership: <b>customer owned app</b>" in text
    assert 'href="https://api.slack.com/authentication/oauth-v2"' in text
    assert f'name="csrf_token" value="{csrf}"' in text
    assert 'name="source_key" value="slack"' in text
    assert 'name="generation" value="7"' in text
    assert 'name="action" value="authorize"' in text
    assert app.handle("GET", "/sources/missing", {"Cookie": cookie}, b"").status == 404


def test_source_action_requires_session_origin_csrf_and_exact_form() -> None:
    controller = FakeController()
    app = _app(controller)
    cookie, csrf = _login(app)
    body = urlencode(
        {
            "csrf_token": csrf,
            "source_key": "slack",
            "generation": "7",
            "action": "start canary",
        }
    ).encode()
    headers = {
        "Cookie": cookie,
        "Origin": "http://127.0.0.1:9080",
        "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
    }

    assert app.handle("POST", "/sources/action", {}, body).status == 401
    assert (
        app.handle(
            "POST",
            "/sources/action",
            {**headers, "Origin": "https://evil.invalid"},
            body,
        ).status
        == 403
    )
    bad_csrf = body.replace(b"csrf-secret", b"wrong")
    assert app.handle("POST", "/sources/action", headers, bad_csrf).status == 403
    assert (
        app.handle(
            "POST",
            "/sources/action",
            {**headers, "Content-Type": "application/json"},
            body,
        ).status
        == 415
    )

    accepted = app.handle("POST", "/sources/action", headers, body)
    assert accepted.status == 303
    assert accepted.headers["Location"] == "/sources/slack"
    assert controller.actions == [("slack", 7, "start canary")]


@pytest.fixture(scope="module")
def operator_hash() -> SecretStr:
    from fyralis.app.source_admin_password import create_source_admin_password_hash

    return create_source_admin_password_hash(SecretStr("a-long-operator-test-password"))


@pytest.mark.parametrize("expiry", ["idle", "absolute", "logout", "replacement", "restart"])
def test_operator_expiry_revocation_and_corrected_login_complete_action(
    operator_hash: SecretStr,
    expiry: str,
) -> None:
    controller = FakeController()
    now = [0.0]

    def fresh() -> SourceOnboardingAdminHttpApp:
        return SourceOnboardingAdminHttpApp(
            controller,
            password_hash=operator_hash,
            origin="https://setup.example",
            monotonic=lambda: now[0],
        )

    app = fresh()
    headers = {
        "Origin": "https://setup.example",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    def login() -> tuple[str, str]:
        response = app.handle(
            "POST", "/session", headers, b"password=a-long-operator-test-password"
        )
        assert response.status == 303
        assert "Secure" in response.headers["Set-Cookie"]
        cookie = response.headers["Set-Cookie"].split(";", 1)[0]
        settings = app.handle("GET", "/session/settings", {"Cookie": cookie}, b"")
        from html.parser import HTMLParser

        class Inputs(HTMLParser):
            csrf = ""

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                values = dict(attrs)
                if tag == "input" and values.get("name") == "csrf_token":
                    self.csrf = values.get("value") or ""

        parser = Inputs()
        parser.feed(settings.body.decode())
        assert parser.csrf
        return cookie, parser.csrf

    assert app.handle("POST", "/session", headers, b"token=bootstrap-secret").status == 400
    assert app.handle("POST", "/session", headers, b"password=wrong-password-value").status == 401
    cookie, csrf = login()
    if expiry == "idle":
        now[0] = 1800
    elif expiry == "absolute":
        for instant in range(1000, 28_001, 1000):
            now[0] = instant
            assert app.handle("GET", "/sources", {"Cookie": cookie}, b"").status == 200
        now[0] = 28_800
    elif expiry == "logout":
        body = urlencode({"csrf_token": csrf}).encode()
        assert app.handle("GET", "/session/logout", {"Cookie": cookie}, b"").status == 405
        assert (
            app.handle(
                "POST", "/session/logout", {**headers, "Cookie": cookie}, b"csrf_token=wrong"
            ).status
            == 403
        )
        response = app.handle("POST", "/session/logout", {**headers, "Cookie": cookie}, body)
        assert response.status == 303 and "Max-Age=0" in response.headers["Set-Cookie"]
    elif expiry == "replacement":
        login()
    else:
        app = fresh()
    action = urlencode(
        {"csrf_token": csrf, "source_key": "slack", "generation": "7", "action": "start canary"}
    ).encode()
    assert (
        app.handle("POST", "/sources/action", {**headers, "Cookie": cookie}, action).status == 401
    )
    # Correct the original expired/revoked request with a fresh login and CSRF token.
    now[0] += 60
    cookie, csrf = login()
    action = urlencode(
        {"csrf_token": csrf, "source_key": "slack", "generation": "7", "action": "start canary"}
    ).encode()
    assert (
        app.handle("POST", "/sources/action", {**headers, "Cookie": cookie}, action).status == 303
    )
    assert controller.actions == [("slack", 7, "start canary")]


def test_operator_login_throttle_origin_and_rotation(operator_hash: SecretStr) -> None:
    now = [0.0]
    app = SourceOnboardingAdminHttpApp(
        FakeController(),
        password_hash=operator_hash,
        origin="https://setup.example",
        monotonic=lambda: now[0],
    )
    headers = {
        "Origin": "https://setup.example",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    body = b"password=a-long-operator-test-password"
    assert (
        app.handle("POST", "/session", {**headers, "Origin": "https://evil.invalid"}, body).status
        == 403
    )
    for _ in range(5):
        assert (
            app.handle("POST", "/session", headers, b"password=wrong-password-value").status == 401
        )
    assert app.handle("POST", "/session", headers, body).status == 429
    now[0] = 60
    assert app.handle("POST", "/session", headers, body).status == 303
    from fyralis.app.source_admin_password import create_source_admin_password_hash

    rotated = SourceOnboardingAdminHttpApp(
        FakeController(),
        origin="https://setup.example",
        password_hash=create_source_admin_password_hash(SecretStr("replacement-operator-password")),
    )
    assert rotated.handle("POST", "/session", headers, body).status == 401
    assert (
        rotated.handle(
            "POST", "/session", headers, b"password=replacement-operator-password"
        ).status
        == 303
    )


@pytest.mark.parametrize(
    ("status", "action"),
    [
        ("Needs setup", "Connect"),
        ("Authority verified", "Continue setup"),
        ("Scope selected", "Continue setup"),
        ("Ready to activate", "Continue setup"),
        ("Initial sync", "View connection"),
        ("Healthy", "View connection"),
        ("Paused", "Review connection"),
        ("Action required", "Review connection"),
        ("Disconnected", "Review connection"),
    ],
)
def test_mounted_source_flow_reuses_hub_session_and_csrf_without_exposing_it(
    status: str,
    action: str,
) -> None:
    class Mounted:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, str]] = []

        def allows_unauthenticated(self, method: str, path: str) -> bool:
            return method == "GET" and path == "/oauth/callback?state=valid"

        def handle(
            self,
            method: str,
            path: str,
            headers: Mapping[str, str],
            body: bytes,
            *,
            csrf_token: str,
        ) -> SourceOnboardingAdminHttpResponse:
            del headers, body
            self.calls.append((method, path, csrf_token))
            return SourceOnboardingAdminHttpResponse(
                200,
                {"Content-Type": "text/plain", "Cache-Control": "no-store"},
                b"mounted source setup\n",
            )

    mounted = Mounted()
    controller = FakeController()
    controller.detail = replace(controller.detail, status=status)
    app = _app(controller, mounted_apps={"slack": mounted})

    assert app.handle("GET", "/sources/slack/setup", {}, b"").status == 401
    assert (
        app.handle("GET", "/sources/slack/setup/oauth/callback?state=valid", {}, b"").status == 401
    )
    public_callback = app.handle("GET", "/oauth/slack/callback?state=valid", {}, b"")
    assert public_callback.status == 200
    cookie, _csrf = _login(app)
    hub = app.handle("GET", "/sources", {"Cookie": cookie}, b"")
    assert hub.status == 200
    hub_html = hub.body.decode()
    assert (
        f'href="/sources/slack/setup" aria-label="{action}: Slack &lt;primary&gt;">{action}</a>'
    ) in hub_html
    assert f"Status: {status}" in hub_html
    assert "Workspace admin approval" in hub_html
    assert "/sources/notion/setup" not in hub_html
    assert all(secret not in hub_html for secret in ("session-secret", "csrf-secret"))
    setup = app.handle("GET", "/sources/slack/setup", {"Cookie": cookie}, b"")
    assert setup.status == 200
    assert setup.body == b"mounted source setup\n"
    detail = app.handle("GET", "/sources/slack", {"Cookie": cookie}, b"")
    assert '/sources/slack/setup">Continue setup</a>' in detail.body.decode()

    response = app.handle("GET", "/sources/slack/setup/authorize", {"Cookie": cookie}, b"")
    assert response.status == 200
    assert response.body == b"mounted source setup\n"
    assert mounted.calls == [
        ("GET", "/oauth/callback?state=valid", ""),
        ("GET", "/", "csrf-secret"),
        ("GET", "/authorize", "csrf-secret"),
    ]
    assert app.handle("GET", "/sources/notion/setup", {"Cookie": cookie}, b"").status == 404


def test_mounted_html_inherits_hub_security_headers_and_accessible_styles() -> None:
    class Mounted:
        def allows_unauthenticated(self, method: str, path: str) -> bool:
            return False

        def handle(
            self,
            method: str,
            path: str,
            headers: Mapping[str, str],
            body: bytes,
            *,
            csrf_token: str,
        ) -> SourceOnboardingAdminHttpResponse:
            del method, path, headers, body, csrf_token
            return SourceOnboardingAdminHttpResponse(
                200,
                {"Content-Type": "text/html; charset=utf-8"},
                b"<!doctype html><html><head><title>Setup</title></head><body>setup</body></html>",
            )

    app = _app(FakeController(), mounted_apps={"slack": Mounted()})
    cookie, _csrf = _login(app)
    response = app.handle("GET", "/sources/slack/setup", {"Cookie": cookie}, b"")

    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert b":focus-visible" in response.body


def test_miro_provider_callback_reaches_mounted_app_without_hub_session() -> None:
    class Mounted:
        def allows_unauthenticated(self, method: str, path: str) -> bool:
            return method == "GET" and path == "/oauth/callback?state=valid&code=code"

        def handle(
            self,
            method: str,
            path: str,
            headers: Mapping[str, str],
            body: bytes,
            *,
            csrf_token: str,
        ) -> SourceOnboardingAdminHttpResponse:
            del headers, body
            assert (method, path, csrf_token) == (
                "GET",
                "/oauth/callback?state=valid&code=code",
                "",
            )
            return SourceOnboardingAdminHttpResponse(200, {}, b"Miro connected")

    app = _app(FakeController(), mounted_apps={"miro": Mounted()})

    response = app.handle("GET", "/oauth/miro/callback?state=valid&code=code", {}, b"")

    assert response.status == 200
    assert response.body == b"Miro connected"


def test_responses_have_secure_headers_body_bounds_and_loopback_server_default() -> None:
    app = _app(FakeController())
    cookie, _csrf = _login(app)
    response = app.handle("GET", "/sources", {"Cookie": cookie}, b"")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "same-origin"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert (
        app.handle(
            "POST",
            "/session",
            {"Content-Type": "application/x-www-form-urlencoded"},
            b"x" * 65_537,
        ).status
        == 413
    )

    server = build_source_onboarding_admin_server(app)
    assert server.server_address[0] == "127.0.0.1"
    server.server_close()
    try:
        build_source_onboarding_admin_server(app, host="0.0.0.0")
    except ValueError as error:
        assert "loopback" in str(error)
    else:
        raise AssertionError("non-loopback bind was accepted")
    import ssl

    with pytest.raises(ValueError, match="loopback"):
        build_source_onboarding_admin_server(app, host="0.0.0.0", allow_non_loopback=True)
    tls_server = build_source_onboarding_admin_server(
        app,
        host="0.0.0.0",
        allow_non_loopback=True,
        tls_context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER),
    )
    assert tls_server.server_address[0] == "0.0.0.0"
    tls_server.server_close()


@pytest.mark.parametrize(
    ("method", "target"),
    [
        ("GET", "/sources/slack/setup"),
        ("GET", "/oauth/slack/callback?state=valid"),
        ("GET", "/sources/slack"),
        ("GET", "/sources"),
        ("POST", "/sources/action"),
    ],
)
def test_mounted_source_mutation_serializes_callbacks_actions_and_reads(
    method: str,
    target: str,
) -> None:
    entered = Event()
    release = Event()
    second_started = Event()

    class Mounted:
        def allows_unauthenticated(self, method: str, path: str) -> bool:
            return True

        def handle(
            self,
            method: str,
            path: str,
            headers: Mapping[str, str],
            body: bytes,
            *,
            csrf_token: str,
        ) -> SourceOnboardingAdminHttpResponse:
            if path == "/hold":
                entered.set()
                assert release.wait(5)
            return SourceOnboardingAdminHttpResponse(200, {}, b"source result")

    app = _app(FakeController(), mounted_apps={"slack": Mounted(), "notion": Mounted()})
    cookie, csrf = _login(app)
    headers = {
        "Cookie": cookie,
        "Origin": "http://127.0.0.1:9080",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    body = urlencode(
        {
            "csrf_token": csrf,
            "source_key": "slack",
            "generation": "7",
            "action": "authorize",
        }
    ).encode()

    def second_request() -> SourceOnboardingAdminHttpResponse:
        second_started.set()
        return app.handle(method, target, headers, body)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(app.handle, "POST", "/sources/slack/setup/hold", headers, b"")
        try:
            assert entered.wait(5)
            second = executor.submit(second_request)
            assert second_started.wait(5)
            with pytest.raises(TimeoutError):
                second.result(timeout=0.05)
            if target != "/sources":
                # A source-local request does not block another source's callback.
                assert app.handle("GET", "/oauth/notion/callback", {}, b"").status == 200
        finally:
            release.set()
        assert first.result(timeout=5).status == 200
        assert second.result(timeout=5).status in {200, 303}


@pytest.mark.parametrize("target", ["/sources", "/sources/slack/setup"])
def test_unauthenticated_get_guides_native_login_without_weakening_mutations(target: str) -> None:
    controller = FakeController()
    app = _app(controller)
    denied = app.handle("GET", target, {}, b"")
    assert denied.status == 401
    assert b'<a href="/">Sign in' in denied.body
    assert b"bootstrap-secret" not in denied.body
    mutation = app.handle("POST", "/sources/action", {}, b"")
    assert mutation.status == 401
    assert controller.actions == []
    login = app.handle("GET", "/", {}, b"")
    assert login.status == 200 and b'form method="post" action="/session"' in login.body
    cookie, _csrf = _login(app)
    corrected = app.handle("GET", "/sources", {"Cookie": cookie}, b"")
    assert corrected.status == 200 and b"Slack" in corrected.body


def test_managed_operator_login_over_verified_local_tls(
    operator_hash: SecretStr, tmp_path, monkeypatch
) -> None:
    import ipaddress
    import socket
    import ssl
    from datetime import UTC, datetime, timedelta
    from http.client import HTTPSConnection
    from threading import Thread

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    from fyralis.app import bounded_ingestion_http as module

    monkeypatch.setattr(module, "_ADMISSION_SECONDS", 0.5)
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
    cert_path, key_path = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    app = SourceOnboardingAdminHttpApp(
        FakeController(), password_hash=operator_hash, origin="https://127.0.0.1"
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    server = build_source_onboarding_admin_server(app, tls_context=context)
    # Finalize the ephemeral test origin after bind, before any request is served.
    app._origin = f"https://127.0.0.1:{server.server_port}"
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = HTTPSConnection(
        "127.0.0.1",
        server.server_port,
        context=ssl.create_default_context(cafile=str(cert_path)),
        timeout=5,
    )
    stalled = socket.create_connection(server.server_address, timeout=3)
    try:
        headers = {"Origin": app._origin, "Content-Type": "application/x-www-form-urlencoded"}
        client.request("POST", "/session", b"password=mistaken-password-value", headers)
        response = client.getresponse()
        assert response.status == 401 and b"try signing in again" in response.read()
        client.request("POST", "/session", b"password=a-long-operator-test-password", headers)
        response = client.getresponse()
        assert response.status == 303
        cookie = response.getheader("Set-Cookie")
        response.read()
        assert cookie and "Secure" in cookie and "HttpOnly" in cookie
        client.request("GET", "/sources", headers={"Cookie": cookie.split(";", 1)[0]})
        response = client.getresponse()
        assert response.status == 200 and b"Operator session" in response.read()
        assert stalled.recv(1) == b""  # Incomplete TLS expired without blocking accept.
    finally:
        stalled.close()
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_native_truncated_login_does_not_consume_bootstrap_and_corrects():
    import socket
    from http.client import HTTPConnection
    from threading import Thread

    app = _app(FakeController())
    server = build_source_onboarding_admin_server(app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        body = b"token=bootstrap-secret"
        with socket.create_connection(server.server_address, timeout=2) as client:
            client.sendall(
                b"POST /session HTTP/1.0\r\nContent-Type: application/x-www-form-urlencoded\r\nContent-Length: 1000\r\n\r\n"
                + body
            )
            client.shutdown(socket.SHUT_WR)
            response = client.recv(4096)
            assert b" 400 " in response
        assert not app._sessions
        corrected = HTTPConnection(*server.server_address, timeout=2)
        try:
            corrected.request(
                "POST", "/session", body, {"Content-Type": "application/x-www-form-urlencoded"}
            )
            response = corrected.getresponse()
            assert response.status == 303
            response.read()
        finally:
            corrected.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize("listener", ["operator", "jira-broker", "webhook"])
@pytest.mark.parametrize(
    "prefix",
    [
        b"GET /sources HTTP/1.0\r\nX-Slow: ",
        b"POST /session HTTP/1.0\r\nContent-Length: 1000\r\n\r\ntoken=",
    ],
)
def test_native_admission_bounds_connections_and_absolute_reads(monkeypatch, prefix, listener):
    import socket
    import time
    from http.client import HTTPConnection
    from threading import Thread

    from fyralis.app import bounded_ingestion_http as module

    monkeypatch.setattr(module, "_MAX_CONNECTIONS", 1)
    monkeypatch.setattr(module, "_ADMISSION_SECONDS", 0.4)
    app = _app(FakeController())
    if listener == "operator":
        server = build_source_onboarding_admin_server(app)
    elif listener == "webhook":
        from fyralis.app.webhook_ingress import (
            WebhookIngressV1,
            WebhookRouteBindingV1,
            build_webhook_ingress_server_v1,
        )

        server = build_webhook_ingress_server_v1(
            WebhookIngressV1((WebhookRouteBindingV1("/session", lambda request: None),))
        )
    else:
        from fyralis.app.jira_byoc_http import jira_broker_http_server

        class BrokerAdapter:
            def handle(self, *args):
                method, path, headers, body = args
                response = app.handle(
                    method, path, {k.title(): v for k, v in headers.items()}, body
                )
                return response.status, dict(response.headers), response.body

        server = jira_broker_http_server(BrokerAdapter(), ("127.0.0.1", 0))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with socket.create_connection(server.server_address, timeout=2) as stalled:
            stalled.sendall(prefix)
            limit = time.monotonic() + 2
            while server._slots._value != 0 and time.monotonic() < limit:
                time.sleep(0.005)
            assert server._slots._value == 0
            with socket.create_connection(server.server_address, timeout=2) as excess:
                # No handler is admitted beyond the cap, even before any HTTP bytes.
                assert excess.recv(1) == b""
            start = time.monotonic()
            for _ in range(20):
                try:
                    stalled.sendall(b"x")
                except OSError:
                    break
                time.sleep(0.05)
            while stalled.recv(4096):
                assert time.monotonic() - start < 2
            assert time.monotonic() - start < 2
        assert not app._sessions
        limit = time.monotonic() + 2
        while server._slots._value != 1 and time.monotonic() < limit:
            time.sleep(0.005)
        assert server._slots._value == 1
        corrected = HTTPConnection(*server.server_address, timeout=2)
        try:
            corrected.request(
                "POST",
                "/session",
                b"token=bootstrap-secret",
                {"Content-Type": "application/x-www-form-urlencoded"},
            )
            response = corrected.getresponse()
            assert response.status == (204 if listener == "webhook" else 303)
            response.read()
        finally:
            corrected.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_complete_request_keeps_controller_budget(monkeypatch):
    import time
    from http.client import HTTPConnection
    from threading import Thread

    from fyralis.app import bounded_ingestion_http as module

    monkeypatch.setattr(module, "_ADMISSION_SECONDS", 0.05)
    app = _app(FakeController())
    handle = app.handle

    def slow_handle(*args):
        time.sleep(0.15)
        return handle(*args)

    monkeypatch.setattr(app, "handle", slow_handle)
    server = build_source_onboarding_admin_server(app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = HTTPConnection(*server.server_address, timeout=2)
    try:
        client.request(
            "POST",
            "/session",
            b"token=bootstrap-secret",
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        response = client.getresponse()
        assert response.status == 303
        response.read()
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
