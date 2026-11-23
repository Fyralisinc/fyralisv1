import asyncio
import http.client
import json
import socket
import threading
import time

import uvicorn
from pydantic import SecretStr

from fyralis.product import ProductBrowserSessionApp

SECRET = "browser-session-test-secret-0123456789"
ORIGIN = "https://fyralis.example"


class Downstream:
    def __init__(self) -> None:
        self.calls = []

    async def __call__(self, scope, receive, send):
        self.calls.append(scope)
        body = b'{"ok":true}'
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})


def invoke(app, method, path, headers=()):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {"type": "http", "method": method, "path": path, "headers": list(headers)},
            receive,
            send,
        )
    )
    response_headers = {key.decode(): value.decode() for key, value in sent[0]["headers"]}
    return sent[0]["status"], response_headers, json.loads(sent[1]["body"])


def test_browser_session_exchanges_bearer_and_forwards_only_server_owned_authentication():
    downstream = Downstream()
    tokens = iter(("session-token", "csrf-token"))
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        token_factory=lambda: next(tokens),
    )

    denied = invoke(app, "GET", "/company/projection")
    assert denied[0] == 401
    bootstrap = invoke(
        app,
        "POST",
        "/session",
        ((b"origin", ORIGIN.encode()), (b"authorization", f"Bearer {SECRET}".encode())),
    )
    assert bootstrap[0] == 201
    from fyralis.product.session import BrowserSessionView

    view = BrowserSessionView.model_validate_json(json.dumps(bootstrap[2]))
    assert view.authenticated and view.csrf_token == "csrf-token"
    assert view.schema_version == "product-browser-session-v1" and view.session_context
    assert "HttpOnly" in bootstrap[1]["set-cookie"]
    assert "Secure" in bootstrap[1]["set-cookie"]
    cookie = bootstrap[1]["set-cookie"].split(";", 1)[0]

    assert invoke(app, "GET", "/session", ((b"cookie", cookie.encode()),))[0] == 200
    assert invoke(app, "GET", "/company/projection", ((b"cookie", cookie.encode()),))[0] == 200
    forwarded = dict(downstream.calls[-1]["headers"])
    assert forwarded[b"authorization"] == f"Bearer {SECRET}".encode()
    assert SECRET not in repr(bootstrap)


def test_browser_session_requires_origin_and_csrf_for_mutation_and_logout_revokes_it():
    downstream = Downstream()
    tokens = iter(("session-token", "csrf-token"))
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        token_factory=lambda: next(tokens),
    )
    bootstrap = invoke(
        app,
        "POST",
        "/session",
        ((b"origin", ORIGIN.encode()), (b"authorization", f"Bearer {SECRET}".encode())),
    )
    cookie = bootstrap[1]["set-cookie"].split(";", 1)[0]
    assert "Secure" not in bootstrap[1]["set-cookie"]
    assert invoke(app, "POST", "/scenarios", ((b"cookie", cookie.encode()),))[0] == 403
    allowed = invoke(
        app,
        "POST",
        "/scenarios",
        (
            (b"cookie", cookie.encode()),
            (b"origin", ORIGIN.encode()),
            (b"x-fyralis-csrf", b"csrf-token"),
        ),
    )
    assert allowed[0] == 200
    assert invoke(app, "DELETE", "/session", ((b"cookie", cookie.encode()),))[0] == 403
    assert invoke(app, "GET", "/company/projection", ((b"cookie", cookie.encode()),))[0] == 200
    assert (
        invoke(
            app,
            "DELETE",
            "/session",
            (
                (b"cookie", cookie.encode()),
                (b"origin", b"https://attacker.example"),
                (b"x-fyralis-csrf", b"csrf-token"),
            ),
        )[0]
        == 403
    )
    assert (
        invoke(
            app,
            "DELETE",
            "/session",
            (
                (b"cookie", cookie.encode()),
                (b"origin", ORIGIN.encode()),
                (b"x-fyralis-csrf", b"csrf-token"),
            ),
        )[0]
        == 200
    )
    assert invoke(app, "GET", "/company/projection", ((b"cookie", cookie.encode()),))[0] == 401
    assert invoke(app, "DELETE", "/session", ((b"cookie", cookie.encode()),))[0] == 401


def test_browser_session_rejects_bad_bootstrap_and_ignores_malformed_cookies():
    downstream = Downstream()
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        token_factory=lambda: "token",
    )

    assert invoke(app, "POST", "/session")[0] == 403
    assert (
        invoke(
            app,
            "POST",
            "/session",
            ((b"origin", ORIGIN.encode()), (b"authorization", b"Bearer wrong")),
        )[0]
        == 401
    )
    assert invoke(app, "GET", "/session", ((b"cookie", b"broken; a=b"),))[0] == 401
    assert invoke(app, "PUT", "/session")[0] == 405


def test_browser_sessions_are_isolated_and_do_not_survive_process_restart():
    downstream = Downstream()
    tokens = iter(("session-a", "csrf-a", "session-b", "csrf-b"))
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        token_factory=lambda: next(tokens),
    )
    login_headers = (
        (b"origin", ORIGIN.encode()),
        (b"authorization", f"Bearer {SECRET}".encode()),
    )
    first = invoke(app, "POST", "/session", login_headers)
    second = invoke(app, "POST", "/session", login_headers)
    first_cookie = first[1]["set-cookie"].split(";", 1)[0]
    second_cookie = second[1]["set-cookie"].split(";", 1)[0]

    assert invoke(app, "GET", "/session", ((b"cookie", first_cookie.encode()),))[0] == 200
    assert invoke(app, "GET", "/session", ((b"cookie", second_cookie.encode()),))[0] == 200
    assert (
        invoke(
            app,
            "POST",
            "/scenarios",
            (
                (b"cookie", second_cookie.encode()),
                (b"origin", ORIGIN.encode()),
                (b"x-fyralis-csrf", b"csrf-a"),
            ),
        )[0]
        == 403
    )
    assert (
        invoke(
            app,
            "DELETE",
            "/session",
            (
                (b"cookie", first_cookie.encode()),
                (b"origin", ORIGIN.encode()),
                (b"x-fyralis-csrf", b"csrf-a"),
            ),
        )[0]
        == 200
    )
    assert invoke(app, "GET", "/session", ((b"cookie", second_cookie.encode()),))[0] == 200

    restarted = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
    )
    assert (
        invoke(restarted, "GET", "/session", ((b"cookie", second_cookie.encode()),))[0]
        == 401
    )


def test_browser_session_boundary_serves_real_http_over_loopback():
    downstream = Downstream()
    tokens = iter(("network-session", "network-csrf"))
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin="http://127.0.0.1:5173",
        secure_cookie=False,
        token_factory=lambda: next(tokens),
    )
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            log_level="error",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started

    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(
            "POST",
            "/session",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Authorization": f"Bearer {SECRET}",
            },
        )
        login = connection.getresponse()
        login_payload = json.loads(login.read())
        assert login.status == 201
        cookie = login.getheader("Set-Cookie").split(";", 1)[0]
        assert login_payload["csrf_token"] == "network-csrf"

        connection.request("GET", "/company/home", headers={"Cookie": cookie})
        home = connection.getresponse()
        assert home.status == 200
        assert json.loads(home.read()) == {"ok": True}
        assert dict(downstream.calls[-1]["headers"])[b"authorization"] == (
            f"Bearer {SECRET}".encode()
        )
    finally:
        connection.close()
        server.should_exit = True
        thread.join(timeout=5)
    assert not thread.is_alive()
