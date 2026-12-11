"""Confirmed routines notify their own native Work, with fresh source authority."""

from copy import deepcopy

import pytest

from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.tools import PostgresToolAuthority
from tests.app.test_whatsapp_workspace_context_timing import Chat
from tests.product.test_record_followups_http import _host
from tests.product.test_workspace_actions import configured
from tests.support.sap_six_workflow_scenario import rows, scenario
from tests.support.staff_workflow_host import IMPORTER


def pending_routine(connect, tmp_path):
    example = scenario()["cases"]["collections"]
    host = _host(connect, tmp_path, {"collections": example})
    for file, table in example["fresh"].items():
        values = rows(table)
        # Two eligible invoice groups share a routine but have independent Work.
        if file == "aged-bills.csv":
            values.append({**values[0], "bill": "F-74"})
        else:
            values.append({**values[0], "bill": "F-74", "posting": "Z-new"})
        host.source("company-records", file, values)
    principal = host.principals[host.owner]
    api = configured(host)
    chat = Chat(connect, principal, api.ask_application, api.workspace_actions)
    chat.send("Start collections")
    chat.drain()
    confirmation = chat.send("Confirm")
    chat.drain()
    sid = chat.row(confirmation).outcome["action_receipt"]["result"]["subscription_id"]
    host.work.staff_cases.poll(principal)
    cases = host.work.staff_cases.cases(principal, sid)
    work_ids = [wid for case in cases for wid in case.work_ids]
    assert len(work_ids) == 2
    for wid in work_ids:
        for _ in range(30):
            current = host.work.work.tick(principal, wid)
            if current.status == "waiting":
                break
        assert current.status == "waiting"
    worker = WhatsAppWorkspaceOutcomeWorker.from_question_worker(chat.worker())
    assert worker is not None
    return host, chat, worker


def retain_unsent(worker, chat):
    original = chat.publisher.publish_output_confirmed

    def uncertain(*args, **kwargs):
        raise RuntimeError("fabricated broker acknowledgement loss")

    chat.publisher.publish_output_confirmed = uncertain
    assert worker.run_once() == 0
    chat.publisher.publish_output_confirmed = original
    return worker._sources(worker._rows(10)[0])


def test_subscription_revocation_suppresses_pending_notices_before_release(
    connection_factory, tmp_path
):
    host, chat, worker = pending_routine(connection_factory, tmp_path)
    retain_unsent(worker, chat)
    issuer = host.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(chat.principal, RECORDS_CHECK)
    narrowed = grant.model_copy(update={"resource_ids": frozenset()})
    authority.put_grant(issuer, narrowed, expected=grant)
    before = len(chat.publisher.outputs)
    assert worker.run_once() == 0
    assert len(chat.publisher.outputs) == before
    with connection_factory() as db:
        assert (
            db.execute(
                "SELECT suppression_reason,published_at FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchall()
            == [("native_authority_denied", None)] * 2
        )


def test_multiple_work_membership_and_version_suppression_remain_separate(
    connection_factory, tmp_path
):
    _, chat, worker = pending_routine(connection_factory, tmp_path)
    sources = retain_unsent(worker, chat)
    assert len(sources) == 2
    first, second = sources
    _, frame = worker._read(first)
    foreign = deepcopy(first)
    foreign["workspace_outcome"]["work_id"] = "foreign-work"
    with pytest.raises(PermissionError, match="belongs"):
        worker._read(foreign)
    altered = deepcopy(first)
    altered["workspace_outcome"]["action_receipt"]["staff_case_confirmation"]["plan"][
        "max_runs"
    ] = 500
    with pytest.raises(PermissionError, match="plan changed"):
        worker._read(altered)
    worker._suppress_prior_versions(first, frame.version + 1)
    with connection_factory() as db:
        states = dict(
            db.execute(
                "SELECT reply_payload->>'work_id',suppression_reason "
                "FROM connector_runtime.whatsapp_workspace_outcomes"
            ).fetchall()
        )
    assert states[first["workspace_outcome"]["work_id"]] == "native_version_changed"
    assert states[second["workspace_outcome"]["work_id"]] is None
    assert worker.run_once() == 1
    assert worker.run_once() == 0


def test_unreadable_review_requires_fresh_display_before_exact_confirmation(
    connection_factory, tmp_path, monkeypatch
):
    from fyralis.app import whatsapp_staff_messages as messages

    example = scenario()["cases"]["collections"]
    host = _host(connection_factory, tmp_path, {"collections": example})
    for file, table in example["fresh"].items():
        host.source("company-records", file, rows(table))
    principal = host.principals[host.owner]
    api = configured(host)
    chat = Chat(connection_factory, principal, api.ask_application, api.workspace_actions)
    with monkeypatch.context() as patch:
        patch.setattr(
            messages, "render_staff_message", lambda _: messages.UNDISPLAYABLE_STAFF_REVIEW_REPLY
        )
        unreadable = chat.send("Start collections")
        chat.drain()
    reply = chat.row(unreadable)
    assert reply.payload["reply_text"] == messages.UNDISPLAYABLE_STAFF_REVIEW_REPLY
    assert "pending_action" not in reply.outcome
    chat.send("Confirm")
    chat.drain()
    assert host.work.staff_cases.subscriptions(principal) == ()
    corrected = chat.send("Start collections")
    chat.drain()
    review = chat.row(corrected)
    assert "Open a case when invoices" in review.payload["reply_text"]
    token = review.outcome["pending_action"]["arguments"]["token"]
    confirmation = chat.send("Confirm")
    chat.drain()
    assert chat.row(confirmation).outcome["action_receipt"]["result"]["subscription_id"] == token
    assert host.work.staff_cases.subscriptions(principal) == (token,)
