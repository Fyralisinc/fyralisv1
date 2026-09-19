import asyncio
import json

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
    assert bootstrap[2] == {"authenticated": True, "csrf_token": "csrf-token"}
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
