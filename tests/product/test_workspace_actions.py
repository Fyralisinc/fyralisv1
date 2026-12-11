"""The chat adapter reaches installed native review and record-command owners."""

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.app import MonitorConflict
from fyralis.product.goals import ProductGoalApiHttpApp
from fyralis.product.workspace_actions import WorkspaceActions
from tests.product.test_record_followups_http import _host
from tests.product.test_staff_workflow_presets import _CASES
from tests.support.staff_workflow_qualification_journey import records


def configured(host, role=None):
    return ProductGoalApiHttpApp(
        host.runtime,
        bearer_secret=SecretStr("fabricated-workspace-actions-test"),
        policy=host.policies[role or host.owner],
        staff_questions=host.mailbox,
        shaurya_workspace=True,
        record_followups_enabled=True,
        shaurya_follow_up_issuer=True,
    )


def test_native_review_activation_monitor_correction_and_cold_delivery(
    connection_factory, tmp_path
):
    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)
    from fyralis.product.availability import product_availability

    availability, _ = product_availability(host.runtime, host.policies[host.owner])
    assert availability["work"] and availability["ask"]
    assert not any(
        availability[name]
        for name in (
            "assessment_refresh",
            "next_resolve",
            "next_accept",
            "inquiry",
            "goal_create",
            "goal_revise",
            "outcome_observation",
            "outcome_evaluate",
            "decision_commit",
            "route_transition",
            "delegation_transition",
        )
    ), availability
    # The legacy catalog metadata is enabled, but this selected CEO profile
    # deliberately has no request/plan/execute/accept mutation role.
    assert availability["capability_requests"]
    policy = host.policies[host.owner]
    assert policy.capability_roles == frozenset()
    with pytest.raises(PermissionError):
        host.runtime.capability_requests.grant(
            principal, policy.capability_provider_object_id, "request"
        )
    actions = api.workspace_actions
    assert api.ask_application.workspace_actions is actions

    preview = actions.execute(
        principal, "preset.preview", {"preset": "collections"}, request_id="review"
    )
    actions.authorize(principal, "preset.preview", {"preset": "collections"}, preview)
    token = preview["result"]["token"]
    assert actions.presets.cases.subscriptions(principal) == ()
    for denied in (host.principals["finance"], principal.model_copy(update={"tenant_id": "other"})):
        with pytest.raises((PermissionError, LookupError)):
            actions.execute(denied, "preset.confirm", {"token": token}, request_id="denied")

    # The second transport turn retains the issued review token. Cold construction
    # uses the same native review/subscription rows, never an in-memory approval.
    cold = configured(host).workspace_actions
    accepted = cold.execute(principal, "preset.confirm", {"token": token}, request_id="confirm")
    assert cold.execute(principal, "preset.confirm", {"token": token}, request_id="duplicate") == {
        **accepted,
        "request_id": "duplicate",
    }
    assert actions.presets.cases.subscriptions(principal) == (token,)
    cold.authorize(principal, "preset.confirm", {"token": token}, accepted)
    assert accepted["staff_case_confirmation"]["plan"] == preview["result"]["plan"]
    assert accepted["staff_case_confirmation"]["activation_reused"] is False
    from copy import deepcopy

    altered = deepcopy(accepted)
    altered["staff_case_confirmation"]["plan"]["max_runs"] = 500
    with pytest.raises(PermissionError, match="display differs"):
        cold.authorize(principal, "preset.confirm", {"token": token}, altered)
    legacy = {key: value for key, value in accepted.items() if key != "staff_case_confirmation"}
    cold.authorize(principal, "preset.confirm", {"token": token}, legacy)

    current = cold.execute(
        principal, "monitor.read", {"subscription_id": token}, request_id="settings"
    )
    revision = current["result"]["revision"]
    args = {"subscription_id": token, "expected_revision": revision, "action": "pause"}
    paused = cold.execute(principal, "monitor.control", args, request_id="pause")
    assert paused["result"]["state"] == "paused"
    assert paused["result"]["settings"]["run_now_available"] is False
    assert paused["result"]["settings"]["next_check_at"] is None
    assert cold.execute(principal, "monitor.control", args, request_id="pause") == paused
    with pytest.raises(MonitorConflict):
        cold.execute(
            principal, "monitor.control", {**args, "action": "resume"}, request_id="bad-version"
        )
    with pytest.raises(PermissionError):
        cold.authorize(principal, "monitor.read", {"subscription_id": token}, current)
    resumed = cold.execute(
        principal,
        "monitor.control",
        {**args, "expected_revision": paused["result"]["revision"], "action": "resume"},
        request_id="corrected-version",
    )
    cold.authorize(principal, "monitor.control", {"subscription_id": token}, resumed)


def test_native_followup_issue_and_owner_acceptance_preserve_source_and_identity(
    connection_factory, tmp_path
):
    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    ceo = host.principals[host.owner]
    actions = configured(host).workspace_actions
    preview = actions.execute(ceo, "preset.preview", {"preset": "collections"}, request_id="review")
    sid = preview["result"]["token"]
    actions.execute(ceo, "preset.confirm", {"token": sid}, request_id="confirm")
    detail = actions.execute(
        ceo,
        "workspace.detail",
        {"kind": "collections", "subscription_id": sid},
        request_id="records",
    )
    row = next(row for row in detail["result"]["domain"]["records"] if "Reed" in row["key"])
    selection = {"workflow": "collections", "subscription_id": sid, "case_id": row["id"]}
    context = actions.execute(ceo, "follow_up.context", selection, request_id="context")["result"]
    args = {
        **selection,
        "snapshot_id": context["snapshot_id"],
        "owner_id": "finance",
        "due_date": "2026-12-08",
        "instruction": "Check the posting original.",
    }
    with pytest.raises(ValueError, match="owner"):
        actions.execute(
            ceo, "follow_up.issue", {**args, "owner_id": "nobody"}, request_id="mistake"
        )
    issued = actions.execute(ceo, "follow_up.issue", args, request_id="corrected-owner")
    fid = issued["result"]["id"]
    assert (
        actions.execute(ceo, "follow_up.issue", args, request_id="duplicate")["result"]["id"] == fid
    )
    with pytest.raises((PermissionError, LookupError)):
        actions.execute(ceo, "follow_up.accept", {"follow_up_id": fid}, request_id="wrong-actor")
    finance = configured(host, "finance").workspace_actions
    accepted = finance.execute(
        host.principals["finance"], "follow_up.accept", {"follow_up_id": fid}, request_id="accept"
    )
    assert accepted["result"]["status"] == "accepted"
    update = finance.execute(
        host.principals["finance"],
        "follow_up.update",
        {"follow_up_id": fid, "text": "The bank original has not arrived."},
        request_id="report",
    )
    assert update["result"]["updates"][0]["text"] == "The bank original has not arrived."
    status = actions.execute(ceo, "follow_up.read", {"follow_up_id": fid}, request_id="status")
    assert status["result"]["status"] == "accepted"
    assert status["result"]["updates"][0]["author_id"] == "finance"
    assert "verified" not in status["result"]["status"]
    actions.authorize(ceo, "follow_up.read", {"follow_up_id": fid}, status)


def test_uninstalled_or_unknown_actions_never_acquire_ambient_authority():
    principal = SimpleNamespace()
    actions = WorkspaceActions()
    for operation in ("work.control", "workflow.command", "preset.confirm", "follow_up.issue"):
        with pytest.raises(PermissionError, match="unavailable"):
            actions.execute(principal, operation, {}, request_id="denied")


@pytest.mark.parametrize("review_source", ["natural", "setup", "read"])
def test_same_chat_native_review_confirmation_and_monitor_outcome(
    connection_factory, tmp_path, review_source
):
    import json
    from datetime import UTC, datetime

    from fyralis.app.whatsapp_gateway import WhatsAppGatewayCoreV1, WhatsAppGatewayStoreV1
    from fyralis.app.whatsapp_questions import (
        WhatsAppQuestionBridgeV1,
        WhatsAppQuestionStoreV1,
        WhatsAppQuestionWorkerV1,
    )
    from fyralis.connectors.runtime import RawDeliveryV1
    from tests.app.test_whatsapp_questions_postgres import NOW, Publisher, inbound

    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)
    application, actions = api.ask_application, api.workspace_actions
    publisher = Publisher()
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
    )

    def worker():
        # Reconstructing transport workers must retain conversation and native state.
        return WhatsAppQuestionWorkerV1(
            links,
            application.questions,
            publisher,
            principal,
            clock=lambda: NOW,
            application=application,
            workspace_actions=actions,
            trusted_sender_identity_digest="e" * 64,
        )

    bridge = WhatsAppQuestionBridgeV1(
        links,
        application.questions,
        principal,
        clock=lambda: NOW,
        application=application,
        trusted_sender_identity_digest="e" * 64,
    )
    core = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(principal.tenant_id)),
        publisher,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        question_bridge=bridge,
    )

    def turn(event, text):
        from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs

        message = inbound(event, text, tenant_id=str(principal.tenant_id)).model_copy(
            update={"received_at": datetime.now(UTC)}
        )
        delivery = RawDeliveryV1(
            stream_name="fyralis.v1.raw.whatsapp",
            partition=0,
            offset=ord(event),
            message=message.model_dump_json().encode(),
        )
        core.process(delivery)
        for _ in range(5):
            worker().run_once()
            confirm_recorded_outputs(connection_factory, publisher)
        return message, delivery

    if review_source == "natural":
        first, _wire = turn("a", "Start collections")
        receipt = application.read(principal, "product-ask:whatsapp-ask:" + first.event_id)
        assert receipt.status == 200, receipt.payload
        preview = receipt.payload["staff_case_preview"]
    elif review_source == "setup":
        setup = actions.execute(
            principal, "preset.setup", {"preset": "collections"}, request_id="setup"
        )["result"]
        arguments = {
            "preset": "collections",
            "method": setup["method"],
            "sources": {source["key"]: source["reference"] for source in setup["sources"]},
        }
        first, _wire = turn("a", "/workspace preset.review_setup " + json.dumps(arguments))
        with connection_factory() as connection:
            state, preview = connection.execute(
                "SELECT status,workspace_outcome->'action_receipt'->'result' FROM connector_runtime.whatsapp_product_questions WHERE event_id=%s",
                (first.event_id,),
            ).fetchone()
        assert state == "reply_published"
    else:
        preview = actions.execute(
            principal, "preset.preview", {"preset": "collections"}, request_id="native-review"
        )["result"]
        first, _wire = turn(
            "a", "/workspace preset.read " + json.dumps({"token": preview["token"]})
        )
    assert actions.presets.cases.subscriptions(principal) == ()
    assert publisher.outputs
    # Explicit confirmation of exactly this native preview stays in the chat.
    confirmed, duplicate = turn("b", "Do it")
    assert actions.presets.cases.subscriptions(principal) == (preview["token"],)
    count = len(publisher.outputs)
    core.process(duplicate.model_copy(update={"offset": 900}))
    assert worker().run_once() == 0
    assert len(publisher.outputs) == count
    turn("c", "/workspace monitor.read " + json.dumps({"subscription_id": preview["token"]}))
    malformed, _ = turn("d", '/workspace workspace.detail {"kind":"collections","unexpected":1}')
    bad_type, _ = turn("e", '/workspace work.list {"cursor":123}')
    missing, _ = turn("f", '/workspace work.read {"work_id":"no-such-work"}')
    corrected, _ = turn("1", "/workspace workspace.index {}")
    replies = [json.loads(output.payload) for output, _ in publisher.outputs]
    by_event = {reply["event_id"]: reply for reply in replies}
    for invalid in (malformed, bad_type, missing):
        assert by_event[invalid.event_id]["reply_kind"] == "unavailable"
    assert "required fields" in by_event[malformed.event_id]["reply_text"]
    assert "cursor" in by_event[bad_type.event_id]["reply_text"]
    assert "unavailable" in by_event[missing.event_id]["reply_text"]
    assert "collections" in by_event[corrected.event_id]["reply_text"].casefold()
    assert actions.presets.cases.subscriptions(principal) == (preview["token"],)
    assert all(reply["chat_jid"] == first.chat_jid for reply in replies)
    assert all(reply["installation_generation"] == 1 for reply in replies)
    assert any(reply["event_id"] == confirmed.event_id for reply in replies)
    with connection_factory() as connection:
        outcome = connection.execute(
            "SELECT workspace_outcome FROM connector_runtime.whatsapp_product_questions "
            "WHERE tenant_id=%s AND event_id=%s",
            (str(principal.tenant_id), confirmed.event_id),
        ).fetchone()[0]
    assert outcome["action_receipt"]["result"]["subscription_id"] == preview["token"]
    for operation in ("shell.run", "sap.write", "goal.activate", "decision.approve"):
        with pytest.raises(ValueError, match="Unsupported"):
            actions.execute(principal, operation, {}, request_id="denied")
