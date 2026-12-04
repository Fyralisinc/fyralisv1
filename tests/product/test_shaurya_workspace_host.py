"""The tenant presentation switch survives the real browser/preview boundary."""
import json

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.product import ProductGoalBrowserHttpApp
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.serve_company_preview import preview_host
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_browser_product_e2e import ORIGIN, SECRET, invoke


def test_workspace_opt_in_is_presentation_only(connection_factory, tmp_path):
    policy = GoalHostPolicy(company_name="Shaurya Finance Demo", principal=PrincipalContext(
        tenant_id="workspace-test", principal_id="workspace-reader", policy_version=1
    ))
    runtime = compose_runtime(connection_factory, GoalProvider())
    member = CompanyOperator(policy=policy, secret_file=tmp_path / "unused")
    for enabled in (True, False):
        roster = CompanyOperators.model_validate({
            "operators": (member,),
            **({"shaurya_workspace": True} if enabled else {}),
        })
        app = preview_host(ProductGoalBrowserHttpApp(
            runtime, policy=policy, bearer_secret=SecretStr(SECRET),
            origin=ORIGIN, secure_cookie=False, shaurya_workspace=roster.shaurya_workspace,
            operation_availability={"ask": False},
        ), tmp_path)
        status, headers, raw = invoke(app, method="POST", path="/api/session", headers=(
            (b"origin", ORIGIN.encode()), (b"authorization", f"Bearer {SECRET}".encode())
        ))
        assert status == 201
        session = json.loads(raw)
        assert session.get("company_name") == (policy.company_name if enabled else None)
        operations = session["operations"]
        assert bool(operations.get("shaurya_workspace")) is enabled
        assert not operations.get("ask")
        assert not operations.get("staff_case_subscriptions")
        cookie = headers["set-cookie"].split(";", 1)[0].encode()
        status, _, _ = invoke(app, method="GET", path="/api/work/staff-cases/workspace",
                              headers=((b"cookie", cookie),))
        if not enabled:
            assert status == 404
        else:
            assert status in (200, 403)
