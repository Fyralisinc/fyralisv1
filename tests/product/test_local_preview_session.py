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
        downstream, bearer_secret=SecretStr(SECRET), origin=ORIGIN,
        secure_cookie=False, direct_local_access=True,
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
    assert dict(downstream.calls[-1]["headers"])[b"authorization"] == (
        "Bearer " + SECRET
    ).encode()
    assert invoke(app, "POST", "/ask", (*HEADERS, cookie))[0] == 403
    authorized = (*HEADERS, cookie, (b"origin", ORIGIN.encode()),
                  (b"x-fyralis-csrf", session["csrf_token"].encode()))
    assert invoke(app, "POST", "/ask", authorized)[0] == 200
    status, headers, same = invoke(app, "GET", "/session", (*HEADERS, cookie))
    assert status == 200 and same == session and "set-cookie" not in headers
    assert invoke(app, "DELETE", "/session", authorized)[0] == 200
    # Opening locally again, including after restart, never requires a saved secret.
    assert invoke(app, "GET", "/session", (*HEADERS, cookie))[0] == 201
    restarted = with_client(session_app(downstream))
    assert invoke(restarted, "GET", "/session", (*HEADERS, cookie))[0] == 201


@pytest.mark.parametrize("client,headers", [
    (("203.0.113.7", 12345), HEADERS),
    (None, HEADERS),
    (("127.0.0.1", 12345), ()),
    (("127.0.0.1", 12345), ((b"host", b"attacker.example:5176"),)),
    (("127.0.0.1", 12345), (*HEADERS, (b"origin", b"https://attacker.example"))),
    (("127.0.0.1", 12345), (*HEADERS, (b"sec-fetch-site", b"cross-site"))),
])
def test_direct_session_stays_local_and_rejects_foreign_bootstrap(client, headers):
    downstream = Downstream()
    app = with_client(session_app(downstream), client)
    assert invoke(app, "GET", "/session", headers)[0] == 403
    assert downstream.calls == []


@pytest.mark.parametrize("origin", ["http://0.0.0.0:5176", "http://fyralis.example",
                                   "https://127.0.0.1:5176"])
def test_direct_access_cannot_be_configured_for_a_non_preview_origin(origin):
    with pytest.raises(ValueError, match="HTTP loopback"):
        ProductBrowserSessionApp(
            Downstream(), bearer_secret=SecretStr(SECRET), origin=origin,
            direct_local_access=True,
        )


def test_local_session_uses_actual_preview_wrapper_and_preserves_read_only_scope(tmp_path):
    downstream = Downstream()
    app = with_client(preview_host(session_app(downstream), tmp_path))
    status, headers, body = invoke(app, "GET", "/api/session", HEADERS)
    assert status == 201 and body["operations"] == {
        "ask": True, "goal_create": False, "company_write": False,
    }
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    authorized = (*HEADERS, cookie, (b"origin", ORIGIN.encode()),
                  (b"x-fyralis-csrf", body["csrf_token"].encode()))
    assert invoke(app, "GET", "/api/company/projection", authorized)[0] == 200
    assert invoke(app, "POST", "/api/ask", authorized)[0] == 200
    status, _, denied = invoke(app, "POST", "/api/goals", authorized)
    assert status == 403 and denied == {"error": "read_only_preview"}
    assert SECRET not in json.dumps(body)
