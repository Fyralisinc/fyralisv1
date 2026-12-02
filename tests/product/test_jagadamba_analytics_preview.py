"""The analytics profile admits its signed product routes and keeps writes scoped."""

from scripts.serve_company_preview import preview_host
from tests.product.test_browser_session import Downstream, invoke
from tests.product.test_local_preview_session import HEADERS, ORIGIN, session_app, with_client


def test_analytics_import_uses_signed_preview_boundary(tmp_path):
    downstream = Downstream()
    app = with_client(preview_host(session_app(downstream), tmp_path, analytics_writes=True))
    _, headers, session = invoke(app, "GET", "/api/session", HEADERS)
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    route = "/api/analytics/inventory/import"
    assert invoke(app, "POST", route, (*HEADERS, cookie))[0] == 403
    authorized = (
        *HEADERS,
        cookie,
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
    )
    assert invoke(app, "POST", route, authorized)[0] == 200
    assert downstream.calls[-1]["path"] == "/analytics/inventory/import"
    assert invoke(app, "POST", "/api/analytics/inventory/payment", authorized)[0] == 403
    assert invoke(app, "POST", "/api/goals", authorized)[0] == 403
