import json

import pytest
from pydantic import SecretStr

from fyralis.product import ProductBrowserSessionApp
from scripts.serve_company_preview import preview_host
from tests.product.test_browser_session import Downstream, invoke

ORIGIN = "http://127.0.0.1:5176"
HEADERS = ((b"host", b"127.0.0.1:5176"),)
SECRET = "server-owned-local-preview-secret"


def with_client(app, client=("127.0.0.1", 12345)):
    async def call(scope, receive, send):
        await app({**scope, "client": client}, receive, send)

    return call


def session_app(downstream):
    return ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        direct_local_access=True,
        actor_object_id="existing-actor",
        operation_availability={"ask": True, "goal_create": False},
    )


def test_local_open_issues_existing_session_without_secret_then_corrects_csrf():
    downstream = Downstream()
    app = with_client(session_app(downstream))
    status, headers, session = invoke(app, "GET", "/session", HEADERS)
    assert status == 201 and session["authenticated"]
    assert session["actor_object_id"] == "existing-actor"
    assert session["operations"] == {"ask": True, "goal_create": False}
    assert SECRET not in repr((headers, session))
    assert "HttpOnly" in headers["set-cookie"] and "SameSite=Strict" in headers["set-cookie"]
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    assert invoke(app, "GET", "/company/projection", (*HEADERS, cookie))[0] == 200
    assert dict(downstream.calls[-1]["headers"])[b"authorization"] == ("Bearer " + SECRET).encode()
    assert invoke(app, "POST", "/ask", (*HEADERS, cookie))[0] == 403
    authorized = (
        *HEADERS,
        cookie,
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )
    assert invoke(app, "POST", "/ask", authorized)[0] == 200
    status, headers, same = invoke(app, "GET", "/session", (*HEADERS, cookie))
    assert status == 200 and same == session and "set-cookie" not in headers
    assert invoke(app, "DELETE", "/session", authorized)[0] == 200
    # Opening locally again, including after restart, never requires a saved secret.
    assert invoke(app, "GET", "/session", (*HEADERS, cookie))[0] == 201
    restarted = with_client(session_app(downstream))
    assert invoke(restarted, "GET", "/session", (*HEADERS, cookie))[0] == 201


@pytest.mark.parametrize(
    "client,headers",
    [
        (("203.0.113.7", 12345), HEADERS),
        (None, HEADERS),
        (("127.0.0.1", 12345), ()),
        (("127.0.0.1", 12345), ((b"host", b"attacker.example:5176"),)),
        (("127.0.0.1", 12345), (*HEADERS, (b"origin", b"https://attacker.example"))),
        (("127.0.0.1", 12345), (*HEADERS, (b"sec-fetch-site", b"cross-site"))),
    ],
)
def test_direct_session_stays_local_and_rejects_foreign_bootstrap(client, headers):
    downstream = Downstream()
    app = with_client(session_app(downstream), client)
    assert invoke(app, "GET", "/session", headers)[0] == 403
    assert downstream.calls == []


@pytest.mark.parametrize(
    "origin", ["http://0.0.0.0:5176", "http://fyralis.example", "https://127.0.0.1:5176"]
)
def test_direct_access_cannot_be_configured_for_a_non_preview_origin(origin):
    with pytest.raises(ValueError, match="HTTP loopback"):
        ProductBrowserSessionApp(
            Downstream(),
            bearer_secret=SecretStr(SECRET),
            origin=origin,
            direct_local_access=True,
        )


def test_local_session_uses_actual_preview_wrapper_and_preserves_read_only_scope(tmp_path):
    downstream = Downstream()
    app = with_client(preview_host(session_app(downstream), tmp_path))
    status, headers, body = invoke(app, "GET", "/api/session", HEADERS)
    assert status == 201 and body["operations"] == {
        "ask": True,
        "goal_create": False,
        "company_write": False,
    }
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    authorized = (
        *HEADERS,
        cookie,
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", body["csrf_token"].encode()),
    )
    assert invoke(app, "GET", "/api/company/projection", authorized)[0] == 200
    assert invoke(app, "POST", "/api/ask", authorized)[0] == 200
    status, _, denied = invoke(app, "POST", "/api/goals", authorized)
    assert status == 403 and denied == {"error": "read_only_preview"}
    assert SECRET not in json.dumps(body)


def test_invoice_write_profile_requires_signed_session_and_csrf(tmp_path):
    downstream = Downstream()
    app = with_client(preview_host(session_app(downstream), tmp_path, invoice_writes=True))
    _, headers, session = invoke(app, "GET", "/api/session", HEADERS)
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    assert invoke(app, "POST", "/api/invoices/import", (*HEADERS, cookie))[0] == 403
    authorized = (
        *HEADERS,
        cookie,
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )
    assert invoke(app, "POST", "/api/invoices/import", authorized)[0] == 200
    assert downstream.calls[-1]["path"] == "/invoices/import"
    assert invoke(app, "POST", "/api/goals", authorized)[0] == 403


def test_local_preview_ports_do_not_replace_each_others_browser_session():
    """Cookies share a host across ports, unlike browser origins."""
    apps = []
    cookies = {}
    sessions = []
    for port in (5176, 5182):
        origin = f"http://127.0.0.1:{port}"
        app = with_client(
            ProductBrowserSessionApp(
                Downstream(),
                bearer_secret=SecretStr(SECRET),
                origin=origin,
                secure_cookie=False,
                direct_local_access=True,
            )
        )
        host = (b"host", f"127.0.0.1:{port}".encode())
        shared = (b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode())
        status, headers, session = invoke(app, "GET", "/session", (host, shared))
        assert status == 201
        name, value = headers["set-cookie"].split(";", 1)[0].split("=", 1)
        cookies[name] = value
        apps.append((app, host, origin))
        sessions.append(session)
    assert len(cookies) == 2, "A second preview must not overwrite the first preview's cookie"
    shared = (b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode())
    for (app, host, origin), session in zip(apps, sessions, strict=True):
        authorized = (
            host,
            shared,
            (b"origin", origin.encode()),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
        )
        assert invoke(app, "POST", "/ask", authorized)[0] == 200
        assert invoke(app, "GET", "/session", (host, shared))[0] == 200
    assert (
        invoke(
            apps[1][0],
            "DELETE",
            "/session",
            (
                apps[1][1],
                shared,
                (b"origin", apps[1][2].encode()),
                (b"x-fyralis-csrf", sessions[1]["csrf_token"].encode()),
            ),
        )[0]
        == 200
    )
    assert (
        invoke(
            apps[0][0],
            "POST",
            "/ask",
            (
                apps[0][1],
                shared,
                (b"origin", apps[0][2].encode()),
                (b"x-fyralis-csrf", sessions[0]["csrf_token"].encode()),
            ),
        )[0]
        == 200
    )
