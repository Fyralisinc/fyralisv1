"""The analytics profile admits its signed product routes and keeps writes scoped."""

import pytest

from fyralis.app import AnalyticsNotFound, GoalHostPolicy
from fyralis.foundation import PrincipalContext
from scripts.company_host_config import AnalyticsWorkspace, CompanyOperator, CompanyOperators
from scripts.serve_company_preview import preview_host
from scripts.serve_company_work_team import validate_jagadamba_roster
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


def test_reviewed_analytics_storage_keeps_roles_on_one_domain_source(tmp_path):
    warehouse = tmp_path / "warehouse"
    warehouse.mkdir()
    other_root = tmp_path / "different-warehouse"
    other_root.mkdir()
    warehouse_scope = AnalyticsWorkspace(domain="inventory", root=warehouse, access="read")
    importer = CompanyOperator(
        policy=GoalHostPolicy(
            principal=PrincipalContext(tenant_id="steel", principal_id="intake", policy_version=1)
        ),
        secret_file=tmp_path / "fixture-importer.token",
        analytics_workspaces=(warehouse_scope.model_copy(update={"access": "import"}),),
    )
    executive = CompanyOperator(
        policy=GoalHostPolicy(
            principal=PrincipalContext(
                tenant_id="steel", principal_id="executive", policy_version=1
            ),
        ),
        secret_file=tmp_path / "fixture-executive.token",
        analytics_workspaces=(warehouse_scope,),
    )
    roster = CompanyOperators(operators=(importer, executive))
    validate_jagadamba_roster(roster, [None, None])
    service = executive.analytics_service()
    assert service is not None
    with pytest.raises(AnalyticsNotFound):
        service.query(executive.policy.principal, "inventory")
    with pytest.raises(PermissionError):
        service.query(importer.policy.principal, "inventory")
    with pytest.raises(PermissionError):
        service.query(executive.policy.principal, "procurement")
    changed = executive.model_copy(update={
        "analytics_workspaces": (warehouse_scope.model_copy(update={"root": other_root}),)
    })
    other_roster = CompanyOperators(operators=(importer, changed))
    with pytest.raises(ValueError, match="same reviewed storage"):
        validate_jagadamba_roster(other_roster, [None, None])
