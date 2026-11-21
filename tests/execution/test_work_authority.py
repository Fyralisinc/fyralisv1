"""Native Work authority and recovered information-flow acceptance gates."""

import asyncio
import json
from dataclasses import replace

import pytest

from fyralis.execution import WorkDecision, WorkInput, WorkRunner
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import PostgresActionExecutor, ToolInvocation, ToolResource
from fyralis.tools.reconciliation import confirmed_readback
from tests.execution.test_runner import Script, frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, Output, P, request, setup


def http(app, method, path, payload=None):
    sent = []
    body = json.dumps(payload).encode() if payload is not None else b""

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(app({"type": "http", "method": method, "path": path, "headers": []}, receive, send))
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_operator_reconciliation_preserves_output_label_for_later_effect(work_database):
    class TextInput(Contract):
        resource_id: str
        text: str

    def case(prefix, lose_reply, destination="public", legacy=False):
        _, state, binding = setup("write")
        writes = []

        def resolve(context, value):
            return (
                ToolResource(
                    connection_id="jira",
                    resource_id=value.resource_id,
                    role="target",
                    label=AccessLabel(
                        tenant_id=P.tenant_id,
                        required_compartments=frozenset({"security"})
                        if value.resource_id == "private"
                        else frozenset(),
                    ),
                ),
            )

        def invoke(context, value):
            writes.append((value.resource_id, value.text))
            if value.resource_id == "private" and value.text == "update" and lose_reply:
                raise TimeoutError("private write happened; confirmation lost")
            return Output(text="private-secret" if value.resource_id == "private" else value.text)

        binding = replace(
            binding,
            input_type=TextInput,
            resolve=resolve,
            invoke=invoke,
            reconcile=confirmed_readback(lambda c, v: Output(text="private-secret")),
        )
        d = dispatcher(state, binding, PostgresActionExecutor(work_database))

        def operation(target, text):
            return ToolInvocation(
                command_id=target + ":" + text,
                tool=REF,
                arguments_json=json.dumps({"resource_id": target, "text": text}),
            )

        model = Script(
            [
                WorkDecision(kind="invoke", invocation=operation("private", "update")),
                WorkDecision(kind="invoke", invocation=operation(destination, "private-secret")),
            ]
        )
        from fyralis.execution import PostgresWorkStore, WorkService

        svc = WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(d, model, clock=FrozenClock(NOW)),
            authorize=lambda p, r: True,
        )
        req = frame(command_id=prefix).request
        svc.submit(P, req)
        first = svc.tick(P, req.command_id)
        if lose_reply:
            assert first.status == "needs_attention" and not first.labels
            recovered = svc.control(
                P,
                req.command_id,
                command_id="recover",
                expected_version=first.version,
                kind="reconcile",
            )
            assert recovered.results[0].access.required_compartments == frozenset({"security"})
            assert recovered.labels == (recovered.results[0].access,)
            if legacy:
                recovered = recovered.model_copy(update={"labels": ()})
                with work_database() as conn:
                    conn.execute(
                        "UPDATE tool_execution.work SET frame_json=%s WHERE work_id=%s",
                        (recovered.model_dump_json(), req.command_id),
                    )
            svc.control(
                P,
                req.command_id,
                command_id="continue",
                expected_version=recovered.version,
                kind="resume",
            )
        second = svc.tick(P, req.command_id)
        return second, writes

    normal, normal_writes = case("audit-label-normal", False)
    assert normal.results[-1].status == "rejected"
    assert normal.results[-1].feedback.code == "destination_denied"
    assert normal_writes == [("private", "update")]
    recovered, recovered_writes = case("audit-label-reconciled", True)
    assert recovered.results[-1].status == "rejected"
    assert recovered.results[-1].feedback.code == "destination_denied"
    assert recovered_writes == [("private", "update")]

    legacy, writes = case("legacy-recovered", True, legacy=True)
    assert legacy.results[-1].feedback.code == "destination_denied"
    assert writes == [("private", "update")]
    allowed, writes = case("permitted-recovered", True, destination="private", legacy=True)
    assert allowed.results[-1].status == "completed"
    assert writes == [("private", "update"), ("private", "private-secret")]


def test_control_response_redacts_revoked_source_and_preserves_stop_replay(work_database):
    svc, _, _ = service(work_database, [])
    visible = {"yes": True}
    svc.authorize_input = lambda p, item: visible["yes"]
    source = WorkInput(
        key="private-source",
        kind="evidence",
        reference="e1",
        version="1",
        content_json='{"private":"revocable-source-content"}',
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    req = frame(command_id="audit-revoked-control").request
    submitted = svc.submit(P, req, inputs=(source,))
    app = ProductWorkHttpApp(svc, authenticate=lambda headers: P)
    assert http(app, "GET", "/work/" + req.command_id)[0] == 200
    visible["yes"] = False
    assert http(app, "GET", "/work/" + req.command_id)[0] == 403
    status, result = http(
        app,
        "POST",
        "/work/" + req.command_id + "/control",
        {"command_id": "stop", "expected_version": submitted.version, "kind": "cancel"},
    )
    assert status == 200
    assert result["kind"] == "acknowledgement"
    assert result["command_id"] == "stop"
    assert result["committed_version"] == submitted.version + 1
    assert "work" not in result and "revocable-source-content" not in json.dumps(result)
    assert http(
        app,
        "POST",
        "/work/" + req.command_id + "/control",
        {"command_id": "stop", "expected_version": submitted.version, "kind": "cancel"},
    ) == (status, result)
    visible["yes"] = True
    restored = svc.read(P, req.command_id)
    assert restored.status == "cancelled" and restored.inputs == (source,)
    visible["yes"] = False
    assert http(app, "GET", "/work/" + req.command_id)[0] == 403


def test_completed_output_revocation_returns_only_committed_control_identity(work_database):
    svc, state, _ = service(work_database, [WorkDecision(kind="invoke", invocation=request())])
    req = frame(command_id="completed-output-revocation").request
    svc.submit(P, req)
    executed = svc.tick(P, req.command_id)
    assert executed.results[0].status == "completed"
    grant = state["grant"]
    state["grant"] = grant.model_copy(update={"revoked": True})
    result = svc.control_response(
        P, req.command_id, command_id="cancel", expected_version=executed.version, kind="cancel"
    )
    assert result.kind == "acknowledgement"
    with pytest.raises(PermissionError):
        svc.read(P, req.command_id)
    state["grant"] = grant
    restored = svc.read(P, req.command_id)
    assert restored.status == "cancelled" and restored.results == executed.results
    full = svc.control_response(
        P, req.command_id, command_id="cancel", expected_version=executed.version, kind="cancel"
    )
    assert full.kind == "work" and full.work == restored
    assert full.acknowledgement.committed_version == executed.version + 1


def test_owner_can_stop_after_compartment_revocation_without_disclosure(work_database):
    svc, _, _ = service(work_database, [])
    svc.authorize_input = lambda p, i: True
    source = WorkInput(
        key="private",
        kind="evidence",
        reference="revocable",
        version="1",
        content_json='{"private":"sensitive"}',
        access=AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"})),
    )
    req = frame(command_id="compartment-revoked-stop").request
    saved = svc.submit(P, req, inputs=(source,))
    revoked = P.model_copy(update={"compartments": frozenset()})
    result = svc.control_response(
        revoked, req.command_id, command_id="stop", expected_version=saved.version, kind="cancel"
    )
    assert result.kind == "acknowledgement" and "sensitive" not in result.model_dump_json()
    with pytest.raises(PermissionError):
        svc.control(
            revoked,
            req.command_id,
            command_id="stop",
            expected_version=saved.version,
            kind="cancel",
        )
    assert svc.read(P, req.command_id).status == "cancelled"
    other = P.model_copy(update={"principal_id": "another-actor"})
    with pytest.raises(KeyError):
        svc.control_response(
            other, req.command_id, command_id="stop", expected_version=saved.version, kind="cancel"
        )


def test_committed_steer_replay_redacts_then_restores_original_receipt(work_database):
    svc, _, _ = service(work_database, [])
    visible = {"yes": True}
    svc.authorize_input = lambda p, item: visible["yes"]
    source = WorkInput(
        key="source",
        kind="evidence",
        reference="source",
        version="1",
        content_json='{"private":"sensitive"}',
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    req = frame(command_id="steer-replay-revocation").request
    saved = svc.submit(P, req, inputs=(source,))
    command = dict(
        command_id="direction",
        expected_version=saved.version,
        kind="steer",
        message="Use the updated format",
    )
    first = svc.control_response(P, req.command_id, **command)
    assert first.kind == "work"
    visible["yes"] = False
    hidden = svc.control_response(P, req.command_id, **command)
    assert hidden.kind == "acknowledgement"
    visible["yes"] = True
    restored = svc.control_response(P, req.command_id, **command)
    assert restored == first
    assert restored.work.messages.count("Requester steer: Use the updated format") == 1


def test_conversational_replay_keeps_acknowledgement_after_source_revocation(work_database):
    svc, _, _ = service(work_database, [])
    authority = {"allowed": True}
    svc.authorize_input = lambda p, i: authority["allowed"]
    source = WorkInput(
        key="source",
        kind="evidence",
        reference="source",
        version="1",
        content_json='{"private":"secret"}',
        access=AccessLabel(tenant_id=P.tenant_id),
    )
    req = frame(command_id="conversation-replay-authority").request
    svc.submit(P, req, inputs=(source,))
    command = dict(command_id="direction", kind="steer", message="Use the updated format")
    first = svc.control_intent_response(P, req.command_id, **command)
    authority["allowed"] = False
    replay = svc.control_intent_response(P, req.command_id, **command)
    assert replay.kind == "acknowledgement" and "secret" not in replay.model_dump_json()
    authority["allowed"] = True
    assert svc.control_intent_response(P, req.command_id, **command) == first
