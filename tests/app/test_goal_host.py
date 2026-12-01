"""Host identity and independent permissions are operator-owned, never request-owned."""

import asyncio
import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.app import GoalApiHttpApp, GoalHostPolicy
from fyralis.foundation import PrincipalContext

PRINCIPAL = PrincipalContext(
    tenant_id="host-tenant",
    principal_id="host-operator",
    compartments=frozenset({"private"}),
    policy_version=1,
)
TOKEN = "server-owned-random-bearer-token-0123456789"
BODY = {"command_id": "new-goal", "owner_object_id": "company", "desired_state": "Launch Atlas"}


def result(**fields):
    return SimpleNamespace(
        **fields,
        model_dump=lambda **_: fields,
        model_dump_json=lambda: json.dumps(fields),
    )


class Services:
    def __init__(self):
        self.calls = []

    def create(self, principal, request):
        self.calls.append(("create", principal, request))
        return result(goal={"goal_id": "goal-one"}, replayed=False)

    def get(self, principal, goal_id):
        self.calls.append(("get", principal, goal_id))
        return result(current_gap=result(freshness="unassessed"))

    def request_refresh(self, principal, goal_id, command_id):
        self.calls.append(("request_refresh", principal, goal_id, command_id))
        return result(refresh_id="refresh-one", status="pending")

    def submit(self, principal, request, *, expected_goal_id):
        self.calls.append(("submit", principal, request, expected_goal_id))
        return result(replayed=False, evidence_id="reply-one")

    def revise(self, principal, request):
        self.calls.append(("revise", principal, request))
        return result(replayed=False, goal={"goal_id": request.goal_id})


@pytest.fixture
def host():
    services = Services()
    runtime = SimpleNamespace(
        goal_declarations=services,
        goal_gaps=services,
        goal_clarifications=services,
        goal_next=None,
        goal_outcomes=None,
    )
    policy = GoalHostPolicy(principal=PRINCIPAL)
    return GoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy), services


def invoke(app, *, path="/goals", method="POST", body=BODY, authorization=None, headers=()):
    sent = []
    request_headers = [(b"content-type", b"application/json"), *headers]
    if authorization is None:
        authorization = "Bearer " + TOKEN
    if authorization:
        request_headers.append((b"authorization", authorization.encode("latin-1")))

    async def receive():
        return {"type": "http.request", "body": json.dumps(body).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {"type": "http", "path": path, "method": method, "headers": request_headers},
            receive,
            send,
        )
    )
    return sent[0]["status"], dict(sent[0]["headers"]), json.loads(sent[1]["body"])


def test_policy_defaults_are_denied_and_immutable():
    policy = GoalHostPolicy(principal=PRINCIPAL)
    goal = SimpleNamespace(tenant_id=PRINCIPAL.tenant_id, owner_object_id="company")
    assert policy.declaration_authorizer(PRINCIPAL, "company") is None
    assert policy.clarification_authorizer(PRINCIPAL, "company") is None
    assert not policy.gap_authorizer(PRINCIPAL, goal)
    assert not policy.next_authorizer(PRINCIPAL, goal)
    assert not policy.next_inquiry_authorizer(PRINCIPAL, goal)
    assert not policy.worker_authorizer(PRINCIPAL)
    assert not policy.review_authorizer(PRINCIPAL, goal)
    assert not policy.consolidation_authorizer(PRINCIPAL, goal)
    with pytest.raises(ValidationError):
        policy.actor_object_id = "forged"


def test_goal_maintenance_requires_separate_owner_grants():
    goal = SimpleNamespace(tenant_id=PRINCIPAL.tenant_id, owner_object_id="company")
    review = GoalHostPolicy(
        principal=PRINCIPAL,
        refresh_owner_object_ids=frozenset({"company"}),
        review_owner_object_ids=frozenset({"company"}),
    )
    assert review.review_authorizer(PRINCIPAL, goal)
    assert not review.consolidation_authorizer(PRINCIPAL, goal)
    consolidate = review.model_copy(update={"consolidate_owner_object_ids": frozenset({"company"})})
    assert consolidate.consolidation_authorizer(PRINCIPAL, goal)
    assert not consolidate.review_authorizer(
        PRINCIPAL.model_copy(update={"policy_version": 2}), goal
    )


@pytest.mark.parametrize(
    "field",
    [
        "declaration_owner_object_ids",
        "clarification_owner_object_ids",
        "graph_owner_object_ids",
        "authority_binding_owner_object_ids",
        "decision_owner_object_ids",
    ],
)
def test_human_permission_requires_explicit_actor(field):
    with pytest.raises(ValidationError, match="trusted actor"):
        GoalHostPolicy(principal=PRINCIPAL, **{field: frozenset({"company"})})


def test_independent_owner_permissions_and_full_principal_equality():
    policy = GoalHostPolicy(
        principal=PRINCIPAL,
        actor_object_id="person-one",
        declaration_owner_object_ids=frozenset({"company"}),
        clarification_owner_object_ids=frozenset({"project"}),
        refresh_owner_object_ids=frozenset({"team"}),
    )
    grant = policy.declaration_authorizer(PRINCIPAL, "company")
    assert grant.actor_object_id == "person-one"
    assert grant.required_compartments == PRINCIPAL.compartments
    assert policy.declaration_authorizer(PRINCIPAL, "project") is None
    assert policy.clarification_authorizer(PRINCIPAL, "company") is None
    assert policy.clarification_authorizer(PRINCIPAL, "project") == grant
    team = SimpleNamespace(tenant_id=PRINCIPAL.tenant_id, owner_object_id="team")
    assert policy.gap_authorizer(PRINCIPAL, team)
    assert policy.worker_authorizer(PRINCIPAL)
    assert not policy.gap_authorizer(
        PRINCIPAL, SimpleNamespace(tenant_id="other-tenant", owner_object_id="team")
    )
    for update in (
        {"tenant_id": "other-tenant"},
        {"principal_id": "other-reader"},
        {"compartments": frozenset()},
        {"policy_version": 2},
    ):
        other = PRINCIPAL.model_copy(update=update)
        assert policy.declaration_authorizer(other, "company") is None
        assert policy.clarification_authorizer(other, "project") is None
        assert not policy.gap_authorizer(other, team)
        assert not policy.worker_authorizer(other)


@pytest.mark.parametrize("token", ["", "short", "x" * 31, " " * 40, "x" * 32 + "\n", "é" * 40])
def test_invalid_host_secrets_are_rejected_without_echo(token):
    with pytest.raises(ValueError) as error:
        GoalApiHttpApp(
            SimpleNamespace(),
            bearer_secret=SecretStr(token),
            policy=GoalHostPolicy(principal=PRINCIPAL),
        )
    if token:
        assert token not in str(error.value)


@pytest.mark.parametrize(
    "authorization",
    [
        "",
        "Basic " + TOKEN,
        "Bearer wrong",
        "Bearer",
        "Bearer\t" + TOKEN,
        "Bearer " + TOKEN + " extra",
        "Bearer " + TOKEN + "," + TOKEN,
    ],
)
def test_bad_authorization_never_reaches_services(host, authorization):
    app, service = host
    status, headers, body = invoke(app, authorization=authorization)
    assert status == 401 and body == {"error": "authentication_required"}
    assert headers[b"www-authenticate"] == b"Bearer"
    assert not service.calls
    assert TOKEN not in repr(app)
    assert TOKEN not in repr(app.__dict__)


def test_duplicate_authorization_is_denied_before_header_dict_collapse(host):
    app, service = host
    status, _, _ = invoke(app, headers=((b"Authorization", ("Bearer " + TOKEN).encode()),))
    assert status == 401 and not service.calls


def test_authenticated_declaration_receives_only_configured_principal(host):
    app, service = host
    status, headers, body = invoke(app, authorization="bEaReR " + TOKEN)
    assert status == 201 and body["goal"]["goal_id"] == "goal-one"
    assert service.calls[0][0] == "create" and service.calls[0][1] is PRINCIPAL
    assert headers[b"cache-control"] == b"no-store"


@pytest.mark.parametrize("field", ["principal", "tenant_id", "actor_object_id", "grants"])
def test_body_cannot_spoof_host_identity_or_grants(host, field):
    app, service = host
    status, _, _ = invoke(app, body={**BODY, field: "forged"})
    assert status == 400 and not service.calls


@pytest.mark.parametrize(
    "path,method,body,operation,status",
    [
        ("/goals/goal-one/gap", "GET", {}, "get", 200),
        (
            "/goals/goal-one/gap/refresh",
            "POST",
            {"command_id": "refresh-one"},
            "request_refresh",
            202,
        ),
        (
            "/goals/goal-one/gap/clarifications",
            "POST",
            {
                "command_id": "reply",
                "assessment_id": "assessment",
                "goal_version_id": "version",
                "question_id": "question",
                "response_text": "Procurement is pending.",
            },
            "submit",
            201,
        ),
        (
            "/goals/goal-one/revise",
            "POST",
            {
                "command_id": "revise",
                "goal_id": "goal-one",
                "expected_version_id": "version",
                "desired_state": "Launch in October",
            },
            "revise",
            201,
        ),
    ],
)
def test_goal_routes_reuse_existing_adapters(host, path, method, body, operation, status):
    app, service = host
    assert invoke(app, path=path, method=method, body=body)[0] == status
    assert service.calls[0][0] == operation and service.calls[0][1] is PRINCIPAL


def test_unknown_route_has_safe_not_found(host):
    app, service = host
    assert invoke(app, path="/other")[0] == 404 and not service.calls


def test_lifespan_performs_no_service_or_provider_work(host):
    app, service = host
    messages = [{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}]
    sent = []

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(app({"type": "lifespan"}, receive, send))
    assert sent == [{"type": "lifespan.startup.complete"}, {"type": "lifespan.shutdown.complete"}]
    assert not service.calls


def test_real_host_declares_reads_and_queues_without_model(connection_factory):
    from fyralis.app import compose_runtime
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import TenantId
    from fyralis.objects import ObjectKind, ObjectRegistry
    from tests.goals.test_goal_runtime import GoalProvider
    from tests.retrieval.conftest import principal, register_object

    tenant = TenantId("real-goal-host")
    viewer = principal(tenant)
    registry = ObjectRegistry(connection_factory, EvidenceLedger(connection_factory))
    actor = register_object(registry, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    owner = register_object(registry, tenant, "Rook", "company", kind=ObjectKind.ORGANIZATION)
    project = register_object(registry, tenant, "Atlas", "project", kind=ObjectKind.PROJECT)
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor.object_id,
        declaration_owner_object_ids=frozenset({owner.object_id}),
        refresh_owner_object_ids=frozenset({owner.object_id}),
    )
    provider = GoalProvider()
    runtime = compose_runtime(
        connection_factory,
        provider,
        goal_declaration_authorizer=policy.declaration_authorizer,
        goal_clarification_authorizer=policy.clarification_authorizer,
        goal_gap_authorizer=policy.gap_authorizer,
        goal_gap_worker_authorizer=policy.worker_authorizer,
    )
    app = GoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    body = {
        **BODY,
        "owner_object_id": str(owner.object_id),
        "grounded_object_ids": [str(project.object_id)],
    }
    assert invoke(app, body=body, authorization="Bearer wrong")[0] == 401
    assert invoke(app, body={**body, "principal": {"principal_id": "forged"}})[0] == 400
    with connection_factory() as conn:
        assert conn.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
    status, _, created = invoke(app, body=body)
    assert status == 201, created
    goal_id = created["goal"]["goal_id"]
    status, _, read = invoke(app, path=f"/goals/{goal_id}", method="GET")
    assert status == 200 and read["current_gap"]["freshness"] == "unassessed"
    assert read["goal"]["owner_object_id"] == str(owner.object_id)
    status, _, queued = invoke(
        app, path=f"/goals/{goal_id}/gap/refresh", body={"command_id": "assess-first"}
    )
    assert status == 202 and queued["status"] == "pending"
    assert invoke(app, body=body)[0] == 200
    original = runtime.evidence.get(tenant, created["evidence_id"], viewer)
    assert original.candidate.author_locator == "person-object:" + str(actor.object_id)
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT (SELECT count(*) FROM semantic_runs.goal_versions), "
            "(SELECT count(*) FROM semantic_runs.goal_gap_refreshes), "
            "(SELECT count(*) FROM semantic_runs.goal_gap_assessments)"
        ).fetchone() == (1, 1, 0)
    assert not provider.requests
