"""Real loopback HTTP/native stores; every semantic decision and tool is injected."""

import hashlib
import http.client
import json
import os
import socket
import time
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread

import uvicorn
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.execution import WorkDecision, WorkInput, WorkWorker
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from tests.capabilities import test_operations_http as requests_http
from tests.capabilities.test_operations_service import CONFIRMED, OperationalIntake
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.capabilities.test_request_work import install, plan
from tests.execution.test_runner import Script
from tests.tools.test_dispatch import request

LABEL = "[SIMULATED HUMAN ANSWER; SYNTHETIC LOCAL QUALIFICATION ONLY] "


class SocketApp:
    def __init__(self):
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.server = None
        self.thread = None
        self.calls = []

    def invoke(self, app, path, *, method="GET", body=None, headers=()):
        if self.server is None:
            self.server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=self.port,
                    lifespan="off",
                    log_level="error",
                    access_log=False,
                )
            )
            self.thread = Thread(target=self.server.run, kwargs={"sockets": [self.socket]})
            self.thread.start()
            deadline = time.monotonic() + 5
            while not self.server.started and self.thread.is_alive():
                assert time.monotonic() < deadline, "Isolated HTTP listener failed readiness"
                time.sleep(0.01)
            assert self.server.started
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=40)
        raw = json.dumps(body).encode() if body is not None else b""
        try:
            connection.request(
                method, path, raw, headers={k.decode(): v.decode() for k, v in headers}
            )
            response = connection.getresponse()
            content = response.read()
            value = json.loads(content)
            response_headers = {k.lower().encode(): v.encode() for k, v in response.getheaders()}
            record = value.get("request", {})
            work = value.get("work", {})
            self.calls.append(
                {
                    "method": method,
                    "path": path,
                    "status": response.status,
                    "request_body_sha256": hashlib.sha256(raw).hexdigest(),
                    "response_sha256": hashlib.sha256(content).hexdigest(),
                    "request_id": record.get("request_id"),
                    "request_status": record.get("status"),
                    "request_version": record.get("version"),
                    "work_status": work.get("status") if isinstance(work, dict) else None,
                    "linked_work_count": len(work) if isinstance(work, list) else None,
                    "replayed": value.get("replayed"),
                }
            )
            return response.status, response_headers, value
        finally:
            connection.close()

    def close(self):
        if self.server is not None:
            self.server.should_exit = True
        if self.thread is not None:
            self.thread.join(8)
            assert not self.thread.is_alive(), "Synthetic HTTP server failed to stop"
        self.socket.close()


def profiles(e, runtime, origin):
    people = (e.origin, e.planner, e.loader, e.acceptor)
    result = []
    for index, person in enumerate(people):
        token = SecretStr("isolated-local-operator-" + str(index) + "-" + "a" * 32)
        grant = e.grants[str(person.principal_id)]
        result.append(
            (
                token,
                ProductGoalBrowserHttpApp(
                    runtime,
                    bearer_secret=token,
                    policy=GoalHostPolicy(
                        principal=person,
                        actor_object_id=grant.actor_object_id,
                        capability_provider_object_id=e.owner.object_id,
                        capability_roles=grant.roles,
                        capability_resource_object_ids=grant.resource_object_ids,
                        company_name="SYNTHETIC CementCo qualification",
                    ),
                    origin=origin,
                    secure_cookie=False,
                    operation_availability={"ask": False},
                ),
            )
        )
    return ProductOperatorRouter(tuple(result)), tuple(item[0] for item in result)


def sessions(host, app, tokens):
    values = []
    for token in tokens:
        status, headers, value = host.invoke(
            app,
            "/session",
            method="POST",
            headers=(
                (b"origin", host.url.encode()),
                (b"authorization", ("Bearer " + token.get_secret_value()).encode()),
            ),
        )
        assert status == 201
        values.append(
            (
                (b"cookie", headers[b"set-cookie"].split(b";", 1)[0]),
                (b"origin", host.url.encode()),
                (b"x-fyralis-csrf", value["csrf_token"].encode()),
                (b"content-type", b"application/json"),
            )
        )
    return values


def call(host, app, headers, actor, path, body=None):
    return host.invoke(
        app, path, method="GET" if body is None else "POST", body=body, headers=headers[actor]
    )


def counts(e):
    tables = (
        "semantic_runs.learning_passes",
        "semantic_runs.capability_versions",
        "semantic_runs.capability_request_versions",
        "tool_execution.work",
    )
    with e.connection_factory() as connection:
        return {
            table: connection.execute("SELECT count(*) FROM " + table).fetchone()[0]
            for table in tables
        }


def receipt(name, hosts, phases, e):
    root = Path(os.environ.get("FYRALIS_LOCAL_HTTP_PROOF", ""))
    assert str(root) != ".", "Use an explicit new qualification receipt directory"
    root.mkdir(parents=True, exist_ok=True)
    output = root / (name + ".json")
    assert not output.exists()
    with e.connection_factory() as connection:
        db = connection.info.dbname
        assert db.startswith("fyralis_test_")
    output.write_text(
        json.dumps(
            {
                "at_utc": datetime.now(UTC).isoformat(),
                "database": db,
                "scope": "Real TCP HTTP + authenticated native app + PostgreSQL. All company data, "
                "semantic choices, human answers and tools are synthetic/injected. No live "
                "model, paid provider, company API, message or original Alpen access.",
                "simulated_human_answer_label": LABEL,
                "phases": phases,
                "http": [
                    {
                        "url": host.url,
                        "server_stopped": not host.thread.is_alive(),
                        "routes": host.calls,
                    }
                    for host in hosts
                ],
                "canonical_counts": counts(e),
            },
            indent=2,
        )
        + "\n"
    )


def test_live_request_gap_answer_publication_delivery_restart_and_revocation(
    operations_env, monkeypatch
):
    e = operations_env
    first = SocketApp()
    second = SocketApp()
    try:
        monkeypatch.setattr(requests_http, "ORIGIN", first.url)
        monkeypatch.setattr(requests_http, "invoke", first.invoke)
        monkeypatch.setattr(requests_http, "CONFIRMED", LABEL + CONFIRMED)
        # Execute the established four-role native flow over actual TCP, including
        # wrong recipient and short-delivery rejection followed by corrected completion.
        requests_http.test_http_request_to_accepted_delivery_and_feedback_with_four_operator_sessions(
            e
        )
        created = next(row for row in first.calls if row["request_id"] is not None)
        rid = created["request_id"]
        path = "/capability-requests/" + rid
        before = counts(e)
        first.close()

        def forbidden(*args, **kwargs):
            raise AssertionError("Saved native reads/replay must not dispatch semantic work")

        monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", forbidden)
        monkeypatch.setattr(e.learning, "propose_atomic_joint_batch", forbidden)
        cold = e.compose()
        app, tokens = profiles(e, cold, second.url)
        assert second.invoke(app, path)[0] == 401  # Restart does not revive prior sessions.
        auth = sessions(second, app, tokens)
        status, _, saved = call(second, app, auth, 3, path)
        assert status == 200 and saved["request"]["status"] == "fulfilled"
        assert saved["request"]["feedback"]["assessment"]["capability"]["version"] == 3
        assert call(
            second,
            app,
            auth,
            0,
            "/capability-requests",
            {"command_id": "http-create", "terms": e.terms.model_dump(mode="json")},
        )[2]["replayed"]
        assert call(second, app, auth, 3, path + "/history")[0] == 200
        with e.connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
                "WHERE evidence_id=%s",
                (str(e.private.evidence_id),),
            )
        assert call(second, app, auth, 3, path)[0] == 403
        assert (
            call(
                second,
                app,
                auth,
                0,
                "/capability-requests",
                {"command_id": "http-create", "terms": e.terms.model_dump(mode="json")},
            )[0]
            == 403
        )
        with e.connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE evidence_id=%s",
                (str(e.private.evidence_id),),
            )
        assert call(second, app, auth, 3, path)[2]["request"] == saved["request"]
        assert counts(e) == before
    finally:
        first.close()
        second.close()
    receipt(
        "request-loop",
        (first, second),
        {
            "gap_status": "needs_information",
            "recipient": "synthetic Maya",
            "human_answer": "explicitly labelled simulated source",
            "reassessment": "ready; capability v2",
            "accepted_delivery_feedback": "fulfilled; v3",
            "cold_saved_replay": "zero semantic dispatch; no canonical writes",
            "current_revocation_restore": "403 then exact prior saved Request",
        },
        e,
    )


def test_live_request_gap_work_correction_learning_and_cold_native_read(
    operations_env, monkeypatch
):
    e = operations_env
    services, state, inputs, _ = install(e)
    intake = OperationalIntake()
    e.learning.propose_atomic_joint_batch = intake.propose_atomic_joint_batch
    work = services["work"]
    first, second = SocketApp(), SocketApp()
    try:
        app, tokens = profiles(e, e.app, first.url)
        auth = sessions(first, app, tokens)
        status, _, created = call(
            first,
            app,
            auth,
            0,
            "/capability-requests",
            {"command_id": "live-work-create", "terms": e.terms.model_dump(mode="json")},
        )
        assert status == 200
        r = created["request"]
        path = "/capability-requests/" + r["request_id"]
        status, _, assessed = call(
            first,
            app,
            auth,
            1,
            path + "/assess",
            {"command_id": "live-work-assess", "expected_version": r["version"]},
        )
        assert status == 200
        r = assessed["request"]
        assert r["status"] == "needs_information"
        inquiry = r["assessment"]["investigation_id"]
        answer = e.app.evidence.append_for_identity(
            e.stock.candidate.model_copy(
                update={
                    "source_item_key": "live-work-captured-answer",
                    "revision_key": "r1",
                    "content": "CementCo: "
                    + LABEL
                    + CONFIRMED
                    + " 120 tonnes allocated and booked.",
                    "author_locator": "person-object:" + str(e.actors["Maya"].object_id),
                    "source_locator": "fixture://synthetic/live-work-answer",
                }
            ),
            "capture-live-work-answer",
        ).evidence
        inputs.append(
            WorkInput(
                key="captured-original",
                kind="evidence",
                reference=str(answer.evidence_id),
                version=answer.stable_payload_digest,
                content_json=json.dumps({"text": answer.candidate.content}),
                access=answer.candidate.access,
            )
        )
        launch = {"command_id": "live-gap-work", "expected_version": r["version"], "purpose": "gap"}
        assert call(first, app, auth, 2, path + "/work", launch)[0] == 403
        status, _, launched = call(first, app, auth, 1, path + "/work", launch)
        assert status == 200
        work_id = launched["work"]["request"]["command_id"]
        state["grant"] = state["grant"].model_copy(
            update={"tenant_id": e.tenant, "principal_id": e.planner.principal_id}
        )
        work.runner.model = Script(
            [
                plan(),
                WorkDecision(
                    kind="invoke",
                    step_key="operate",
                    invocation=request('{"resource_id":"F-1"}', command="live-mistaken"),
                ),
                WorkDecision(
                    kind="invoke",
                    step_key="operate",
                    invocation=request('{"resource_id":"F-1","count":2}', command="live-corrected"),
                ),
                WorkDecision(kind="complete", evidence_commands=("live-corrected",)),
            ]
        )
        worker = WorkWorker(
            work,
            principal=lambda t, p: (
                e.planner if (t, p) == (e.tenant, e.planner.principal_id) else None
            ),
        )
        for ordinal in range(4):
            worker.run_once(limit=1)
            status, _, current = call(first, app, auth, 1, "/work/" + work_id)
            assert status == 200
            if ordinal == 1:
                assert current["work"]["results"][-1]["feedback"]["code"] == "invalid_arguments"
                assert not state["calls"]
        assert current["work"]["status"] == "completed" and len(state["calls"]) == 1
        command = {
            "command_id": "live-work-learn",
            "expected_version": r["version"],
            "work_id": work_id,
            "evidence_id": str(answer.evidence_id),
        }
        status, _, learned = call(first, app, auth, 1, path + "/work-learn", command)
        assert status == 200, learned
        assert learned["request"]["status"] == "ready"
        assert learned["request"]["assessment"]["investigation_id"] == inquiry
        assert learned["request"]["assessment"]["assessment"]["capability"]["version"] == 2
        assert call(first, app, auth, 1, path + "/work-learn", command)[2]["replayed"]
        before = counts(e)
        first.close()

        def forbidden(*args, **kwargs):
            raise AssertionError("Cold native Work/Request read must not invoke semantic work")

        services, cold_state, _, _ = install(e)
        cold_state["grant"] = cold_state["grant"].model_copy(
            update={"tenant_id": e.tenant, "principal_id": e.planner.principal_id}
        )
        services["work"].runner.model = SimpleForbidden(forbidden)
        monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", forbidden)
        monkeypatch.setattr(e.learning, "propose_atomic_joint_batch", forbidden)
        cold, tokens = profiles(e, e.app, second.url)
        auth = sessions(second, cold, tokens)
        status, _, saved = call(second, cold, auth, 1, "/work/" + work_id)
        assert status == 200, saved
        assert saved["work"]["status"] == "completed"
        source_path = path + f"/work-evidence?work_id={work_id}&evidence_id={answer.evidence_id}"
        assert LABEL in call(second, cold, auth, 1, source_path)[2]["content"]
        assert call(second, cold, auth, 1, path)[2]["request"]["status"] == "ready"
        with e.connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
                "WHERE evidence_id=%s",
                (str(answer.evidence_id),),
            )
        assert call(second, cold, auth, 1, source_path)[0] == 403
        assert call(second, cold, auth, 1, path)[0] == 403
        with e.connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE evidence_id=%s",
                (str(answer.evidence_id),),
            )
        assert call(second, cold, auth, 1, "/work/" + work_id)[2]["work"]["status"] == "completed"
        assert counts(e) == before
    finally:
        first.close()
        second.close()
    receipt(
        "request-work-loop",
        (first, second),
        {
            "gap": "same issued inquiry and synthetic Maya recipient",
            "work": "HTTP launch; explicit finite worker; invalid argument→corrected local tool"
            "→complete",
            "source_learning": "labelled original source→same inquiry→capability v2→ready",
            "local_tool_effect_count": len(state["calls"]),
            "cold_read": "forbidden semantic driver; complete Work and original source",
            "revocation_restore": "current source/Request denied, saved Work readable after restore",
        },
        e,
    )


class SimpleForbidden:
    def __init__(self, forbidden):
        self.next = forbidden
