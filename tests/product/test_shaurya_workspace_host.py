"""The tenant presentation switch survives the real browser/preview boundary."""

import asyncio
import json

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import BrowserSessionView, ProductOperatorRouter
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.serve_company_preview import preview_host
from tests.goals.test_goal_runtime import GoalProvider
from tests.product.test_browser_product_e2e import ORIGIN, SECRET, invoke
from tests.product.test_unified_ask import request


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


def test_morning_brief_opt_in_is_per_operator_and_preserves_signed_authority(
    connection_factory, tmp_path
):
    question = "What operating results can I verify?"
    answer = "The available records do not establish an operating result."

    class ScriptedAsk:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.context.trigger.question == question
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(AnswerSegment(text=answer, factual=False),),
                        coverage_statement="The available records are empty.",
                    ),
                )
            )

    people = ("executive", "staff")
    roster = CompanyOperators.model_validate(
        {
            "shaurya_workspace": True,
            "operators": tuple(
                {
                    "policy": GoalHostPolicy(
                        company_name="Shaurya Finance Demo",
                        principal=PrincipalContext(
                            tenant_id="workspace-test", principal_id=person, policy_version=1
                        ),
                    ),
                    "secret_file": tmp_path / person,
                    **({"shaurya_morning_brief": True} if person == "executive" else {}),
                }
                for person in people
            ),
        }
    )
    model = ScriptedAsk()
    runtime = compose_runtime(connection_factory, model)
    profiles = []
    for member, person in zip(roster.operators, people, strict=True):
        secret = SecretStr(SECRET + person)
        profiles.append(
            (
                secret,
                ProductGoalBrowserHttpApp(
                    runtime,
                    policy=member.policy,
                    bearer_secret=secret,
                    origin=ORIGIN,
                    secure_cookie=False,
                    require_session_context=True,
                    shaurya_workspace=roster.shaurya_workspace,
                    shaurya_morning_brief=member.shaurya_morning_brief,
                ),
            )
        )
    app = preview_host(ProductOperatorRouter(tuple(profiles)), tmp_path)
    assert invoke(app, method="GET", path="/api/work/staff-cases/workspace")[0] == 401

    async def ask_and_read(headers):
        status, result = await request(
            app,
            headers,
            "/api/ask",
            "POST",
            {
                "request_id": "executive-ask-retained",
                "question": question,
                "mode": "quick_answer",
            },
        )
        assert status in {200, 202}, result
        if status == 202:
            status, result = await request(
                app, headers, f"/api/ask/{result['conversation_id']}/events"
            )
        assert status == 200 and result["status"] == "completed", result
        assert answer in result["answer"]

    operations = []
    for person in people:
        status, headers, raw = invoke(
            app,
            method="POST",
            path="/api/session",
            headers=(
                (b"origin", ORIGIN.encode()),
                (b"authorization", f"Bearer {SECRET}{person}".encode()),
            ),
        )
        assert status == 201
        session = BrowserSessionView.model_validate_json(raw)
        assert session.identity is not None and session.identity.principal_id == person
        operations.append(session.operations)
        cookie = ((b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),)
        status, _, renewed = invoke(app, method="GET", path="/api/session", headers=cookie)
        assert status == 200
        assert BrowserSessionView.model_validate_json(renewed).operations == session.operations
        status, _, index = invoke(
            app,
            method="GET",
            path="/api/work/staff-cases/workspace",
            headers=(*cookie, (b"x-fyralis-session-context", session.session_context.encode())),
        )
        assert status == 200
        assert json.loads(index) == {"workflows": []}
        if person == "executive":
            assert model.calls == 0
            ask_headers = (
                *cookie,
                (b"origin", ORIGIN.encode()),
                (b"x-fyralis-session-context", session.session_context.encode()),
                (b"x-fyralis-csrf", session.csrf_token.encode()),
            )

            asyncio.run(ask_and_read(ask_headers))
            assert model.calls == 1

    executive, staff = operations
    assert executive.pop("shaurya_morning_brief") is True
    assert "shaurya_morning_brief" not in staff
    assert executive == staff
    assert executive["ask"]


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


def test_signed_web_roster_display_names_are_separate_from_identity(tmp_path):
    from fyralis.app.staff_questions import StaffQuestions

    def member(actor, **fields):
        return CompanyOperator(
            policy=GoalHostPolicy(
                principal=PrincipalContext(
                    tenant_id="team",
                    principal_id=actor,
                    policy_version=1,
                )
            ),
            secret_file=tmp_path / "unused",
            **fields,
        )

    roster = CompanyOperators(
        operators=(
            member("sales-east", staff_display_name="Rina Karki", web_staff_questions=True),
            member("sales-west", commitment_name="Rina Karki", web_staff_questions=True),
            member("stores", web_staff_questions=True),
            member("other", commitment_name="Hidden name"),
        )
    )
    names = roster.staff_display_names()
    assert names == {"sales-east": "Rina Karki", "sales-west": "Rina Karki"}
    web = StaffQuestions(
        None,
        "team",
        frozenset({"sales-east", "sales-west", "stores"}),
        channel="web",
        display_names=names,
    )
    assert web.display_name("sales-east") == "Rina Karki (sales-east)"
    assert web.display_name("sales-west") == "Rina Karki (sales-west)"
    assert web.display_name("stores") == "Stores"
    assert web.actor(roster.operators[0].policy.principal) == "sales-east"
