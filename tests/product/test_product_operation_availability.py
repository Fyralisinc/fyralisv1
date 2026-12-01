"""Host metadata follows configured permission and preview enforcement."""

import json
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.foundation import ObjectId, TenantId
from fyralis.product import ProductBrowserSessionApp
from fyralis.product.availability import product_availability
from scripts.serve_company_preview import preview_host
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import principal

ORIGIN = "http://127.0.0.1:5199"
SECRET = "product-operation-metadata-secret-0123456789"


def test_owner_choices_require_trusted_grant_and_authorized_object_read():
    viewer = principal(TenantId("product-availability"))
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=ObjectId("person-actor"),
        declaration_owner_object_ids=frozenset({ObjectId("visible"), ObjectId("hidden")}),
        clarification_owner_object_ids=frozenset({ObjectId("visible")}),
    )
    calls = []

    def get(tenant, owner, reader):
        calls.append((tenant, owner, reader))
        return SimpleNamespace(canonical_name="Rook") if owner == "visible" else None

    operations, owners = product_availability(
        SimpleNamespace(
            objects=SimpleNamespace(get=get),
            goal_declarations=SimpleNamespace(_authorizer=policy.declaration_authorizer),
            goal_clarifications=SimpleNamespace(_authorizer=policy.clarification_authorizer),
        ),
        policy,
    )
    assert owners == ({"object_id": "visible", "name": "Rook"},)
    assert operations["goal_create"] and operations["clarification"]
    assert not operations["decision_commit"]
    assert all(reader == viewer and tenant == viewer.tenant_id for tenant, _, reader in calls)
    unavailable, options = product_availability(
        SimpleNamespace(objects=SimpleNamespace(get=get)), policy
    )
    assert not unavailable["goal_create"] and not unavailable["clarification"]
    assert options == ()


def test_read_only_wrapper_reports_the_same_restriction_it_enforces(tmp_path):
    async def endpoint(scope, receive, send):
        raise AssertionError("read-only company command must not reach the product")

    product = ProductBrowserSessionApp(
        endpoint,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        actor_object_id="person-actor",
        operation_availability={"ask": False, "company_write": True, "goal_create": True},
        goal_owner_options=({"object_id": "visible", "name": "Rook"},),
    )
    app = preview_host(product, tmp_path)
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/api/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    session = json.loads(raw)
    assert session["actor_object_id"] == "person-actor"
    assert session["operations"] == {"ask": False, "company_write": False, "goal_create": False}
    assert session["goal_owner_options"] == []
    cookie = headers["set-cookie"].split(";", 1)[0]
    status, _, raw = invoke(
        app,
        method="POST",
        path="/api/goals",
        headers=(
            (b"cookie", cookie.encode()),
            (b"origin", ORIGIN.encode()),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
        ),
        body={"desired_state": "Launch Atlas"},
    )
    assert status == 403 and json.loads(raw)["error"] == "read_only_preview"
