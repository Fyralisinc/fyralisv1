import json

from pydantic import SecretStr

from fyralis.app import RuntimeSettingsService
from fyralis.foundation import PrincipalContext
from fyralis.product import ProductBrowserSessionApp
from fyralis.product.runtime_settings import ProductRuntimeSettingsHttpApp
from scripts.serve_company_preview import preview_host
from tests.product.test_browser_product_e2e import invoke

ORIGIN = "http://127.0.0.1:5199"
SECRET = "pilot-settings-test-secret-0123456789"


def test_settings_real_session_csrf_validation_conflict_and_explicit_correction(tmp_path, tenant):
    principal = PrincipalContext(tenant_id=tenant, principal_id="manager", policy_version=1)
    service = RuntimeSettingsService(tmp_path / "settings.json", tenant, lambda p: p == principal)
    endpoint = ProductRuntimeSettingsHttpApp(
        service, lambda h: principal if h.get("authorization") == "Bearer " + SECRET else None
    )
    sessions = ProductBrowserSessionApp(
        endpoint,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        operation_availability={"runtime_settings": True},
    )
    app = preview_host(sessions, tmp_path, settings_writes=True)
    assert invoke(app, method="GET", path="/api/runtime-settings")[0] == 401
    status, headers, body = invoke(
        app,
        method="POST",
        path="/api/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201 and json.loads(body)["operations"]["runtime_settings"]
    cookie = headers["set-cookie"].split(";", 1)[0].encode()
    safe = ((b"cookie", cookie),)
    status, _, body = invoke(app, method="GET", path="/api/runtime-settings", headers=safe)
    assert status == 200 and not json.loads(body)["restart_required"]
    edit = {"expected_revision": 0, "changes": {"automation.learning_every_batches": 10}}
    assert (
        invoke(app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit)[0] == 403
    )
    safe += (
        (b"origin", ORIGIN.encode()),
        (
            b"x-fyralis-csrf",
            json.loads(invoke(app, method="GET", path="/api/session", headers=safe)[2])[
                "csrf_token"
            ].encode(),
        ),
    )
    edit["changes"]["automation.learning_every_batches"] = 0
    status, _, body = invoke(
        app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit
    )
    assert status == 422 and "greater than or equal to 1" in json.loads(body)["message"]
    assert not service.path.exists()
    edit["changes"]["automation.learning_every_batches"] = 12
    status, _, body = invoke(
        app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit
    )
    assert status == 200 and json.loads(body)["restart_required"]
    assert (
        invoke(app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit)[0] == 409
    )
    edit.update(expected_revision=1, changes={"semantics.ask.max_search_rounds": 3})
    status, _, body = invoke(
        app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit
    )
    assert (
        status == 200 and json.loads(body)["settings"]["automation"]["learning_every_batches"] == 12
    )
    # Settings edit authority cannot unlock ordinary company writes.
    assert invoke(app, method="POST", path="/api/goals", headers=safe)[0] == 403
    service.authorize = lambda p: False
    assert invoke(app, method="GET", path="/api/runtime-settings", headers=safe)[0] == 403
    assert (
        invoke(app, method="PATCH", path="/api/runtime-settings", headers=safe, body=edit)[0] == 403
    )
