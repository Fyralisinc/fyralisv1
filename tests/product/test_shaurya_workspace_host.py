"""The tenant presentation switch survives the real browser/preview boundary."""

import json

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import BrowserSessionView
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.serve_company_preview import preview_host
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_browser_product_e2e import ORIGIN, SECRET, invoke


def test_workspace_opt_in_is_presentation_only(connection_factory, tmp_path):
    policy = GoalHostPolicy(
        company_name="Shaurya Finance Demo",
        principal=PrincipalContext(
            tenant_id="workspace-test", principal_id="workspace-reader", policy_version=1
        ),
    )
    runtime = compose_runtime(connection_factory, GoalProvider())
    member = CompanyOperator(policy=policy, secret_file=tmp_path / "unused")
    for enabled, direct_local, workflow_home in (
        (True, False, False),
        (True, False, True),
        (True, True, False),
        (True, True, True),
        (False, True, True),
    ):
        roster = CompanyOperators.model_validate(
            {
                "operators": (member,),
                **({"shaurya_workspace": True} if enabled else {}),
            }
        )
        app = preview_host(
            ProductGoalBrowserHttpApp(
                runtime,
                policy=policy,
                bearer_secret=SecretStr(SECRET),
                origin=ORIGIN,
                secure_cookie=False,
                direct_local_access=direct_local,
                shaurya_workspace=roster.shaurya_workspace,
                shaurya_workflow_home=workflow_home,
                operation_availability={"ask": False},
            ),
            tmp_path,
        )
        status, headers, raw = invoke(
            app,
            method="POST",
            path="/api/session",
            headers=((b"origin", ORIGIN.encode()), (b"authorization", f"Bearer {SECRET}".encode())),
        )
        assert status == 201
        session = BrowserSessionView.model_validate_json(raw)
        assert session.company_name == (policy.company_name if enabled else None)
        assert session.reporting_timezone == ("Asia/Kathmandu" if enabled else None)
        operations = session.operations
        assert bool(operations.get("shaurya_workspace")) is enabled
        assert bool(operations.get("shaurya_workflow_home")) is (
            enabled and direct_local and workflow_home
        )
        assert not operations.get("ask")
        assert not operations.get("staff_case_subscriptions")
        cookie = headers["set-cookie"].split(";", 1)[0].encode()
        status, _, renewed = invoke(
            app, method="GET", path="/api/session", headers=((b"cookie", cookie),)
        )
        assert status == 200
        assert BrowserSessionView.model_validate_json(renewed).operations == operations
        status, _, index_body = invoke(
            app,
            method="GET",
            path="/api/work/staff-cases/workspace",
            headers=((b"cookie", cookie),),
        )
        if not enabled:
            assert status == 404
        else:
            assert status == 200
            assert json.loads(index_body) == {"workflows": []}


def test_workspace_configuration_validates_local_date_and_analytics_grants(tmp_path):
    import pytest
    from pydantic import ValidationError

    base = {
        "policy": {
            "principal": {"principal_id": "reader", "tenant_id": "plant", "policy_version": 1}
        },
        "secret_file": str(tmp_path / "unused"),
        "workflow_analytics_scopes": {
            "signed-subscription": {"domain": "receivables", "dealer_ids": ["dealer-17"]}
        },
    }
    with pytest.raises(ValidationError, match="analytics workspace"):
        CompanyOperator.model_validate_json(json.dumps(base))
    base["analytics_workspaces"] = [
        {"domain": "receivables", "root": str(tmp_path), "access": "read"}
    ]
    roster = {
        "operators": [base],
        "shaurya_workspace": True,
        "reporting_timezone": "Asia/Kathmandu",
    }
    assert (
        CompanyOperators.model_validate_json(json.dumps(roster)).reporting_timezone
        == "Asia/Kathmandu"
    )
    with pytest.raises(ValidationError, match="reporting timezone"):
        CompanyOperators.model_validate_json(
            json.dumps({**roster, "reporting_timezone": "Mars/Plant"})
        )
