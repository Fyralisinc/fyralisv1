"""Delivered native record scopes continue through WhatsApp Ask with fresh source fencing."""

import json
from copy import deepcopy
from types import SimpleNamespace

from fyralis.product.workspace_actions import WorkspaceActions
from tests.app.test_whatsapp_conversation_reset import harness
from tests.product.test_record_followups_http import _host
from tests.product.test_staff_workflow_presets import _CASES
from tests.product.test_workspace_actions import configured
from tests.support.staff_workflow_qualification_journey import records
from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs


def selected_host(connect, tmp_path):
    case = _CASES["collections"]
    host = _host(connect, tmp_path, {"collections": case})
    originals = {
        name: host.source("company-records", name, records(table))
        for name, table in case["fresh"].items()
    }
    principal = host.principals[host.owner]
    api = configured(host)
    app, actions = api.ask_application, api.workspace_actions
    preview = actions.execute(
        principal, "preset.preview", {"preset": "collections"}, request_id="selection-review"
    )
    sid = preview["result"]["token"]
    actions.execute(principal, "preset.confirm", {"token": sid}, request_id="selection-activate")
    actions.presets.cases.poll(principal)
    overview = actions.workspace.detail(principal, "collections", subscription_id=sid)
    selected = next(row for row in overview.domain.records if "Reed" in row.key)
    args = {"kind": "collections", "subscription_id": sid, "case_id": selected.id}
    turns = []

    def interpret(*, message, context):
        turns.append(context)
        data = context["selected_data"]
        assert data["domain"] == "collections"
        facts = data["facts"]
        assert facts.get("records") or facts.get("case")
        return {
            "route": "data",
            "reply": "The selected native Finance record explains this balance.",
        }

    app._interpret_turn = interpret
    env = harness(
        SimpleNamespace(app=SimpleNamespace(_app=SimpleNamespace(_ask=app)), viewer=principal),
        connect,
    )
    original_worker = env.worker

    def worker():
        current = original_worker()
        current.workspace_actions = actions
        return current

    def drain(*, delivery_state="sent"):
        for _ in range(12):
            processed = worker().run_once(limit=10)
            confirm_recorded_outputs(connect, env.publisher, state=delivery_state)
            if not processed:
                return
        raise AssertionError("The native selected-record fixture must settle")

    env.worker, env.drain = worker, drain
    return SimpleNamespace(
        env=env,
        app=app,
        actions=actions,
        args=args,
        turns=turns,
        host=host,
        originals=originals,
        fixture=case,
    )


def read_command(args):
    return "/workspace workspace.detail " + json.dumps(args)


def test_actual_native_record_why_stale_source_then_explicit_read_correction(
    connection_factory, tmp_path
):
    scene = selected_host(connection_factory, tmp_path)
    env = scene.env
    first = env.admit("selected-original", read_command(scene.args))
    env.drain()
    row = env.row(first)
    assert row["status"] == "reply_published", row["reply_payload"]
    scope = row["workspace_outcome"].get("workspace_scope")
    assert scope is not None, row["reply_payload"]["reply_text"]
    assert scope["case_id"] == scene.args["case_id"]
    why = env.admit("selected-why", "why")
    env.drain()
    why_row = env.row(why)
    assert why_row["workspace_context"]["selected_workspace_scope"] == scope
    assert why_row["status"] == "reply_published", why_row["reply_payload"]
    assert "selected native Finance record" in why_row["reply_payload"]["reply_text"]
    assert len(scene.turns) == 1
    native = scene.app.questions.read(
        env.principal, "product-ask:" + why_row["product_ask_request_id"]
    )
    assert native["question_request"]["workspace_scope"] == scope
    assert native["question_request"].get("message_work_id") is None
    filename, movement = scene.fixture["revisions"][0]
    updated = deepcopy(scene.fixture["fresh"][filename])
    updated.append(movement)
    old = scene.originals[filename]
    replacement = scene.host.source(
        old.resource_id, old.artifact_id, records(updated), old.logical_revision
    )
    stale = env.admit("selected-stale-why", "why")
    env.drain()
    stale_row = env.row(stale)
    assert stale_row["status"] == "reply_published", stale_row["reply_payload"]
    assert (
        "Repeat your /workspace workspace.detail command"
        in stale_row["reply_payload"]["reply_text"]
    )
    assert len(scene.turns) == 1
    scene.actions.presets.cases.poll(env.principal)
    reread = env.admit("selected-current-read", read_command(scene.args))
    env.drain()
    fresh = env.row(reread)["workspace_outcome"]["workspace_scope"]
    assert fresh["snapshot_id"] != scope["snapshot_id"]
    assert fresh["case_id"] == scope["case_id"]
    corrected = env.admit("selected-corrected-why", "why")
    env.drain()
    corrected_row = env.row(corrected)
    assert corrected_row["status"] == "reply_published", corrected_row["reply_payload"]
    assert corrected_row["workspace_context"]["selected_workspace_scope"] == fresh
    assert "selected native Finance record" in corrected_row["reply_payload"]["reply_text"]
    assert len(scene.turns) == 2
    canonical = scene.app.questions.read(
        env.principal, "product-ask:" + corrected_row["product_ask_request_id"]
    )
    source_reply = canonical["control_request"]["ask_data_reply"]
    assert source_reply["request"]["workspace_scope"] == fresh
    assert replacement.evidence_id in {
        source["evidence_id"]
        for source in env.row(reread)["workspace_outcome"]["action_receipt"]["result"]["sources"]
    }


def test_only_delivered_native_scope_selects_record_and_reset_clears_it(
    connection_factory, tmp_path
):
    scene = selected_host(connection_factory, tmp_path)
    env = scene.env
    read = env.admit("unseen-selected-read", read_command(scene.args))
    env.drain(delivery_state="ambiguous")
    assert env.row(read)["status"] == "reply_published"
    unobserved = env.admit("before-selected-send", "why")
    bound = env.links().bind_workspace_context(env.row(unobserved))
    assert "selected_workspace_scope" not in bound
    assert bound["parent_request_id"] is None
    assert not scene.turns
    # A full dictionary with the native detail's shape is not an issued scope.
    detail = scene.actions.workspace.detail(env.principal, **scene.args)
    fake = WorkspaceActions(
        workspace=SimpleNamespace(detail=lambda principal, **args: detail.model_dump(mode="json"))
    )
    assert "workspace_scope" not in fake.execute(
        env.principal, "workspace.detail", scene.args, request_id="dict-is-not-native"
    )
    # A separate explicit read supplies a new confirmed-delivery identity.
    current = env.admit("delivered-selected-read", read_command(scene.args))
    # The earlier unobserved why is only an ingress/context witness; cancel it
    # at its existing transport owner before dispatching the explicit correction.
    from datetime import UTC, datetime

    from fyralis.app.whatsapp_questions import final_reply_for_message_v1

    env.links().stage_reply(
        unobserved,
        final_reply_for_message_v1(
            unobserved,
            request_id=env.row(unobserved)["product_ask_request_id"],
            kind="unavailable",
            text="No selected record was delivered.",
            now=datetime.now(UTC),
        ),
    )
    env.drain()
    assert env.row(current)["workspace_outcome"]["workspace_scope"] is not None
    reset = env.admit("selected-scope-reset", "/ask new")
    env.drain()
    following = env.admit("after-selected-scope-reset", "why")
    fresh = env.links().bind_workspace_context(env.row(following))
    assert fresh["thread_id"] == env.row(reset)["workspace_context"]["thread_id"]
    assert "selected_workspace_scope" not in fresh and "selected_work_id" not in fresh
    assert not scene.turns
