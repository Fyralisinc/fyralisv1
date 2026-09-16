"""Externally callable declarations never take principal or authority from JSON."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from fyralis.app.goal_declaration_http import GoalDeclarationHttpApp
from fyralis.app.goal_declarations import GoalDeclarationConflict, GoalDeclarationDenied
from fyralis.foundation import PrincipalContext

PRINCIPAL = PrincipalContext(tenant_id="tenant-auth", principal_id="person-auth", policy_version=1)
PAYLOAD = {
    "command_id": "declare-1",
    "owner_object_id": "obj-owner",
    "desired_state": "Launch Atlas by September 30.",
    "grounded_object_ids": ["obj-atlas"],
}


class Service:
    def __init__(self, *, error=None, replayed=False):
        self.calls = []
        self.error = error
        self.replayed = replayed

    def create(self, principal, request):
        self.calls.append((principal, request))
        if self.error:
            raise self.error
        payload = {"goal": {"goal_id": "goal-one"}, "replayed": self.replayed}
        return SimpleNamespace(replayed=self.replayed, model_dump_json=lambda: json.dumps(payload))


def invoke(
    app, payload=PAYLOAD, *, body=None, chunks=None, headers=None, method="POST", path="/goals"
):
    sent = []
    messages = chunks or [
        {"type": "http.request", "body": body if body is not None else json.dumps(payload).encode()}
    ]

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "method": method,
                "path": path,
                "headers": [(b"content-type", b"application/json")] if headers is None else headers,
            },
            receive,
            send,
        )
    )
    if not sent:
        return None, {}, None
    return sent[0]["status"], dict(sent[0]["headers"]), json.loads(sent[1]["body"])


@pytest.mark.parametrize("replayed,status", [(False, 201), (True, 200)])
def test_http_declaration_uses_authenticated_principal_and_returns_receipt(replayed, status):
    service = Service(replayed=replayed)
    seen = []

    def authenticate(headers):
        seen.append(headers)
        return PRINCIPAL if headers.get("authorization") == "Bearer trusted" else None

    app = GoalDeclarationHttpApp(service, authenticate=authenticate)
    result, headers, body = invoke(
        app,
        headers=[
            (b"Content-Type", b"application/json; charset=utf-8"),
            (b"Authorization", b"Bearer trusted"),
        ],
    )
    assert result == status
    assert body["goal"]["goal_id"] == "goal-one"
    assert body["replayed"] is replayed
    assert headers[b"cache-control"] == b"no-store"
    assert service.calls[0][0] is PRINCIPAL
    assert service.calls[0][1].owner_object_id == "obj-owner"
    assert "Authorization" not in seen[0]


@pytest.mark.parametrize("field", ["principal", "tenant_id", "author", "grants", "actor_object_id"])
def test_http_body_cannot_supply_authentication_or_authority(field):
    service = Service()
    app = GoalDeclarationHttpApp(service, authenticate=lambda _: PRINCIPAL)
    status, _, body = invoke(app, {**PAYLOAD, field: "forged-private-value"})
    assert status == 400
    assert body == {"error": "invalid_goal_declaration"}
    assert not service.calls


@pytest.mark.parametrize("raw", [b"{", b"null", b"[]", b'"text"', b"{}", b"\xff"])
def test_http_rejects_invalid_json_without_echoing_input(raw):
    service = Service()
    status, _, body = invoke(
        GoalDeclarationHttpApp(service, authenticate=lambda _: PRINCIPAL), body=raw
    )
    assert status == 400
    assert body == {"error": "invalid_goal_declaration"}
    assert not service.calls


@pytest.mark.parametrize(
    "error,status,code",
    [
        (GoalDeclarationDenied("private authority details"), 403, "goal_declaration_denied"),
        (GoalDeclarationConflict("private stored command"), 409, "goal_declaration_conflict"),
        (RuntimeError("private database connection"), 500, "goal_declaration_unavailable"),
    ],
)
def test_http_maps_service_errors_without_private_diagnostics(error, status, code):
    actual, _, body = invoke(
        GoalDeclarationHttpApp(Service(error=error), authenticate=lambda _: PRINCIPAL)
    )
    assert actual == status
    assert body == {"error": code}


def test_http_bounds_streaming_body_and_supports_disconnect():
    service = Service()
    app = GoalDeclarationHttpApp(service, authenticate=lambda _: PRINCIPAL)
    chunks = [
        {"type": "http.request", "body": b" " * 40000, "more_body": True},
        {"type": "http.request", "body": b" " * 30000, "more_body": True},
    ]
    assert invoke(app, chunks=chunks)[0] == 413
    assert not service.calls
    assert invoke(app, chunks=[{"type": "http.disconnect"}]) == (None, {}, None)


def test_http_routes_and_authentication_fail_before_service():
    service = Service()
    app = GoalDeclarationHttpApp(service, authenticate=lambda _: None)
    assert invoke(app)[0] == 401
    assert invoke(app, path="/other")[0] == 404
    status, headers, _ = invoke(app, method="GET")
    assert status == 405
    assert headers[b"allow"] == b"POST"
    authenticated = GoalDeclarationHttpApp(service, authenticate=lambda _: PRINCIPAL)
    assert invoke(authenticated, headers=[])[0] == 415
    assert not service.calls


def test_asgi_declaration_persists_original_evidence_and_exact_retry(connection_factory):
    from fyralis.app import compose_runtime
    from fyralis.app.goal_declarations import GoalDeclarationGrant
    from fyralis.foundation import TenantId
    from fyralis.objects import ObjectKind
    from tests.goals.test_goal_runtime import GoalProvider
    from tests.retrieval.conftest import principal, register_object

    tenant = TenantId("goal-http-integration")
    viewer = principal(tenant)
    selected = {}
    provider = GoalProvider()

    def authorize(actual, owner):
        if actual == viewer and owner == selected["company"].object_id:
            return GoalDeclarationGrant(actor_object_id=selected["actor"].object_id)
        return None

    runtime = compose_runtime(connection_factory, provider, goal_declaration_authorizer=authorize)
    selected.update(
        actor=register_object(runtime.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON),
        company=register_object(
            runtime.objects, tenant, "Rook", "company", kind=ObjectKind.ORGANIZATION
        ),
        project=register_object(
            runtime.objects, tenant, "Atlas", "project", kind=ObjectKind.PROJECT
        ),
    )
    application = GoalDeclarationHttpApp(
        runtime.goal_declarations,
        authenticate=lambda headers: (
            viewer if headers.get("authorization") == "Bearer operator" else None
        ),
    )
    payload = {
        "command_id": "external-launch-declaration",
        "owner_object_id": str(selected["company"].object_id),
        "desired_state": "Launch Atlas by September 30, 2026.",
        "grounded_object_ids": [str(selected["project"].object_id)],
    }
    headers = [(b"content-type", b"application/json"), (b"authorization", b"Bearer operator")]
    first_status, _, created = invoke(application, payload, headers=headers)
    assert first_status == 201, created
    assert created["goal"]["owner_object_id"] == payload["owner_object_id"]
    assert created["goal"]["desired_state"] == payload["desired_state"]
    assert created["goal"]["supporting_evidence_ids"] == [created["evidence_id"]]
    assert not created["replayed"]
    second_status, _, replayed = invoke(application, payload, headers=headers)
    assert second_status == 200, replayed
    assert replayed == {**created, "replayed": True}
    original = runtime.evidence.get(tenant, created["evidence_id"], viewer)
    assert original is not None
    assert payload["desired_state"] in original.candidate.content
    assert original.candidate.author_locator == "person-object:" + str(selected["actor"].object_id)
    assert dict(original.candidate.attributes)["authenticated_principal_id"] == str(
        viewer.principal_id
    )
    with connection_factory() as connection:
        counts = connection.execute(
            "SELECT (SELECT count(*) FROM evidence.items), "
            "(SELECT count(*) FROM semantic_runs.goal_versions), "
            "(SELECT count(*) FROM semantic_runs.runs), "
            "(SELECT count(*) FROM semantic_runs.object_local_state_effects)"
        ).fetchone()
    assert counts == (1, 1, 1, 0)
    assert not provider.requests
