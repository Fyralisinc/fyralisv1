"""Real native services through operator cookies, CSRF, role routing and original-source reads."""

import asyncio
import json
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.app.capability_requests import CreateCapabilityRequest
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from tests.capabilities.test_operations_service import (
    CONFIRMED,
    DELIVERED,
    OperationalIntake,
)
from tests.capabilities.test_operations_service import (
    operations_env as operations_env,
)

ORIGIN = "http://127.0.0.1:5197"


@pytest.mark.parametrize("failure_type", [RuntimeError, KeyError])
def test_incomplete_review_retry_preserves_run_and_allows_explicit_new_assessment(
    operations_env, monkeypatch, failure_type
):
    e = operations_env
    intake = OperationalIntake()
    e.learning.propose_atomic_joint_batch = intake.propose_atomic_joint_batch
    token = SecretStr("recovery-planner-012345678901234567890123456789")
    grant = e.grants[str(e.planner.principal_id)]
    app = ProductGoalBrowserHttpApp(
        e.app,
        bearer_secret=token,
        policy=GoalHostPolicy(
            principal=e.planner,
            actor_object_id=grant.actor_object_id,
            capability_provider_object_id=e.owner.object_id,
            capability_roles=grant.roles,
            capability_resource_object_ids=grant.resource_object_ids,
        ),
        origin=ORIGIN,
        secure_cookie=False,
    )
    status, headers, session = invoke(
        app,
        "/session",
        method="POST",
        headers=(
            (b"origin", ORIGIN.encode()),
            (b"authorization", ("Bearer " + token.get_secret_value()).encode()),
        ),
    )
    assert status == 201
    headers = (
        (b"cookie", headers[b"set-cookie"].split(b";", 1)[0]),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
    record = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="recovery-create", terms=e.terms)
    ).request
    path = "/capability-requests/" + record.request_id
    original = e.learning.run_learning_pass_with_tools
    dispatches = []

    def interrupted(request, select, prepare, **options):
        dispatches.append(request.learning_run_id)

        def issue_then_fail(seed):
            prepare(seed)
            raise failure_type("Controlled failure after native question issuance")

        return original(request, select, issue_then_fail, **options)

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", interrupted)
    command = {"command_id": "interrupted-review", "expected_version": record.version}
    assert invoke(app, path + "/assess", method="POST", body=command, headers=headers)[0] == 500
    assert len(dispatches) == 1
    status, _, failure = invoke(app, path + "/assess", method="POST", body=command, headers=headers)
    assert status == 409 and failure["error"] == "capability_review_incomplete"
    assert failure["learning_run_id"] == dispatches[0]
    assert "original run is preserved" in failure["message"]
    assert len(dispatches) == 1  # Exact retry settles only; no second provider dispatch.
    with e.connection_factory() as c:
        failed = c.execute(
            "SELECT status,provider_sessions FROM semantic_runs.learning_passes "
            "WHERE tenant_id=%s AND learning_run_id=%s",
            (e.tenant, dispatches[0]),
        ).fetchone()
    assert failed == ("inflight", 1)
    assert e.app.capability_requests.get(e.planner, record.request_id) == record

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", original)
    status, _, receipt = invoke(
        app,
        path + "/assess",
        method="POST",
        body={"command_id": "explicit-new-review", "expected_version": record.version},
        headers=headers,
    )
    assert status == 200, receipt
    updated = receipt["request"]
    assert updated["status"] == "needs_information"
    status, _, receipt = invoke(
        app,
        path + "/answer",
        method="POST",
        body={
            "command_id": "recovery-answer",
            "expected_version": updated["version"],
            "response_text": "CementCo: " + CONFIRMED + " 120 tonnes available and booked.",
        },
        headers=headers,
    )
    assert status == 200, receipt
    assert receipt["request"]["status"] == "ready"
    assert receipt["request"]["assessment"]["assessment"]["capability"]["version"] == 2
    # Terms and the newer assessment share immutable ancestors. Check each complete
    # basis once per read, and prove that the following read starts a fresh boundary.
    loop = e.app.scientific_learning_loop
    authorize = loop._authorize_learning_contexts
    bases = []

    def counted(request, contexts, **options):
        if request.seed_id is not None:
            bases.append((str(request.principal.principal_id), request.seed_id))
        return authorize(request, contexts, **options)

    monkeypatch.setattr(loop, "_authorize_learning_contexts", counted)
    e.app.capability_requests.get(e.planner, record.request_id)
    assert bases and len(bases) == len(set(bases)), bases
    first = tuple(bases)
    bases.clear()
    e.app.capability_requests.get(e.planner, record.request_id)
    assert tuple(bases) == first
    with e.connection_factory() as c:
        assert (
            c.execute(
                "SELECT status,provider_sessions FROM semantic_runs.learning_passes "
                "WHERE tenant_id=%s AND learning_run_id=%s",
                (e.tenant, dispatches[0]),
            ).fetchone()
            == failed
        )


def invoke(app, path, *, method="GET", body=None, headers=()):
    sent = []
    url = urlsplit(path)
    raw = json.dumps(body).encode() if body is not None else b""

    async def receive():
        return {"type": "http.request", "body": raw}

    async def send(value):
        sent.append(value)

    asyncio.run(
        app(
            {
                "type": "http",
                "path": url.path,
                "method": method,
                "query_string": url.query.encode(),
                "headers": list(headers),
            },
            receive,
            send,
        )
    )
    return sent[0]["status"], dict(sent[0]["headers"]), json.loads(sent[1]["body"])


def test_http_request_to_accepted_delivery_and_feedback_with_four_operator_sessions(operations_env):
    e = operations_env
    intake = OperationalIntake()
    e.learning.propose_atomic_joint_batch = intake.propose_atomic_joint_batch
    people = [e.origin, e.planner, e.loader, e.acceptor]
    profiles = []
    tokens = []
    for index, person in enumerate(people):
        grant = e.grants[str(person.principal_id)]
        token = SecretStr(f"operator-{index}-secret-012345678901234567890123456789")
        tokens.append(token)
        policy = GoalHostPolicy(
            principal=person,
            actor_object_id=grant.actor_object_id,
            capability_provider_object_id=e.owner.object_id,
            capability_roles=grant.roles,
            capability_resource_object_ids=grant.resource_object_ids,
            company_name="CementCo qualification",
        )
        profiles.append(
            (
                token,
                ProductGoalBrowserHttpApp(
                    e.app,
                    bearer_secret=token,
                    policy=policy,
                    origin=ORIGIN,
                    secure_cookie=False,
                    operation_availability={"ask": False},
                ),
            )
        )
    app = ProductOperatorRouter(tuple(profiles))
    assert invoke(app, "/capability-requests")[0] == 401
    sessions = []
    for i, token in enumerate(tokens):
        status, headers, session = invoke(
            app,
            "/session",
            method="POST",
            headers=(
                (b"origin", ORIGIN.encode()),
                (b"authorization", ("Bearer " + token.get_secret_value()).encode()),
            ),
        )
        assert status == 201 and session["actor_object_id"] == str(
            e.grants[str(people[i].principal_id)].actor_object_id
        )
        assert session["capability_provider_options"] == [
            {"object_id": str(e.owner.object_id), "name": "CementCo"}
        ]
        sessions.append((headers[b"set-cookie"].split(b";", 1)[0], session["csrf_token"]))

    def call(actor, path, body=None, *, extra=(), origin=ORIGIN):
        cookie, csrf = sessions[actor]
        headers = (
            (b"cookie", cookie),
            (b"origin", origin.encode()),
            (b"x-fyralis-csrf", csrf.encode()),
            (b"content-type", b"application/json"),
            *extra,
        )
        return invoke(
            app, path, method="GET" if body is None else "POST", body=body, headers=headers
        )

    status, _, catalog = call(0, f"/capabilities?provider_object_id={e.owner.object_id}")
    assert status == 200 and len(catalog["items"]) == 1
    create = {"command_id": "http-create", "terms": e.terms.model_dump(mode="json")}
    assert call(0, "/capability-requests", create, origin="http://untrusted.invalid")[0] == 403
    assert (
        call(0, "/capability-requests", create | {"principal": {"principal_id": "planner"}})[0]
        == 400
    )
    status, _, receipt = call(0, "/capability-requests", create)
    assert status == 200, receipt
    r = receipt["request"]
    path = "/capability-requests/" + r["request_id"]
    assert call(0, "/capability-requests", create)[2]["replayed"]
    status, _, detail = call(1, path)
    assert status == 200 and detail["resources"][0]["name"] == "Loading bay 1"
    status, _, value = call(
        1, path + "/assess", {"command_id": "http-assess", "expected_version": r["version"]}
    )
    assert status == 200, value
    r = value["request"]
    assert r["status"] == "needs_information"
    reply = {
        "command_id": "http-answer",
        "expected_version": r["version"],
        "response_text": "CementCo: "
        + CONFIRMED
        + " 120 tonnes unallocated for the request, maintenance complete, "
        "transport/loading booked and grade released.",
    }
    assert call(2, path + "/answer", reply)[0] == 403
    status, _, value = call(1, path + "/answer", reply)
    assert status == 200, value
    r = value["request"]
    assert r["status"] == "ready"
    commitment = {
        "assessment_run_id": r["assessment"]["learning_run_id"],
        "capability": r["assessment"]["assessment"]["capability"],
        "promised_by": (e.instant + timedelta(hours=20)).isoformat(),
        "reservation_reference": "Plant dispatch register41",
        "inventory_evidence_ids": [r["evidence_ids"][-1]],
        "resources": [
            {
                "resource_object_id": str(e.bay.object_id),
                "starts_at": (e.instant + timedelta(hours=2)).isoformat(),
                "ends_at": (e.instant + timedelta(hours=3)).isoformat(),
            }
        ],
    }
    commit = {
        "action": "commit",
        "command_id": "http-commit",
        "expected_version": r["version"],
        "commitment": commitment,
    }
    # A supplied bearer cannot change the actor selected by an existing browser cookie.
    assert (
        call(
            2,
            path + "/commands",
            commit,
            extra=((b"authorization", ("Bearer " + tokens[1].get_secret_value()).encode()),),
        )[0]
        == 403
    )
    status, _, value = call(1, path + "/commands", commit)
    assert status == 200, value
    r = value["request"]
    status, _, value = call(
        2,
        path + "/commands",
        {"action": "start", "command_id": "http-start", "expected_version": r["version"]},
    )
    assert status == 200, value
    r = value["request"]
    e.clock.at = e.instant + timedelta(hours=5)

    def report(quantity, key):
        return {
            "action": "report",
            "command_id": key,
            "expected_version": r["version"],
            "report": {
                "quantity": quantity,
                "unit": "tonne",
                "observed_at": (e.instant + timedelta(hours=4)).isoformat(),
                "completed": True,
                "note": "CementCo: "
                + (DELIVERED if quantity == "120" else "Only 90 tonnes delivered."),
            },
        }

    status, _, value = call(2, path + "/commands", report("90", "http-short"))
    assert status == 200, value
    r = value["request"]

    def accept():
        return {
            "action": "accept",
            "command_id": "http-accept-" + str(r["version"]),
            "expected_version": r["version"],
            "acceptance": {
                "report_evidence_id": r["report"]["evidence_id"],
                "confirmed_criteria": r["terms"]["acceptance_criteria"],
                "destination_confirmed": True,
                "specification_confirmed": True,
                "note": "Customer checked the ticket and quality release.",
            },
        }

    status, _, error = call(3, path + "/commands", accept())
    assert status == 409 and "short or late" in error["message"]
    status, _, value = call(2, path + "/commands", report("120", "http-full"))
    assert status == 200, value
    r = value["request"]
    report_id = r["report"]["evidence_id"]
    status, _, value = call(3, path + "/commands", accept())
    assert status == 200, value
    r = value["request"]
    assert r["status"] == "fulfilled"
    learn = {"command_id": "http-learn", "expected_version": r["version"], "evidence_id": report_id}
    status, _, value = call(1, path + "/learn", learn)
    assert status == 200, value
    r = value["request"]
    assert r["status"] == "fulfilled" and r["feedback"]["assessment"]["capability"]["version"] == 3
    assert call(1, path + "/learn", learn)[2]["replayed"]
    calls = (e.learning.calls, intake.calls)
    assert call(3, path + "/history")[0] == 200
    status, _, source = call(3, path + "/evidence?evidence_id=" + report_id)
    assert status == 200 and DELIVERED in source["content"]
    assert (e.learning.calls, intake.calls) == calls
    cookie, csrf = sessions[1]
    assert (
        invoke(
            app,
            "/session",
            method="DELETE",
            headers=(
                (b"cookie", cookie),
                (b"origin", ORIGIN.encode()),
                (b"x-fyralis-csrf", csrf.encode()),
            ),
        )[0]
        == 200
    )
    assert call(1, path)[0] == 401 and call(3, path)[0] == 200
