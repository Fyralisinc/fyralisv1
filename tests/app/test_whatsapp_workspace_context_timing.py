"""Only already-published native reviews/versions can authorize a later chat turn."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker
from fyralis.connectors import RawDeliveryV1
from fyralis.execution import WorkDecision, WorkWait
from fyralis.product.workspace_actions import WorkspaceActions
from tests.app.test_whatsapp_questions_postgres import Publisher, inbound
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.product.test_record_followups_http import _host
from tests.product.test_staff_workflow_presets import _CASES
from tests.product.test_workspace_actions import configured
from tests.support.staff_workflow_qualification_journey import records
from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs
from tests.tools.test_dispatch import NOW, P, request


class Chat:
    def __init__(self, connect, principal, application, actions):
        self.connect, self.principal = connect, principal
        self.application, self.actions = application, actions
        self.publisher = Publisher()
        self.sequence = 0
        self.delivery_state = "sent"
        self.edge_cursor = 0
        self.links = WhatsAppQuestionStoreV1(
            connect,
            tenant_id=str(principal.tenant_id),
            installation_id="company-whatsapp",
            installation_generation=1,
        )
        questions = getattr(application, "questions", None)
        bridge = WhatsAppQuestionBridgeV1(
            self.links,
            questions,
            principal,
            clock=lambda: datetime.now(UTC),
            application=application,
            trusted_sender_identity_digest="e" * 64,
        )
        self.core = WhatsAppGatewayCoreV1(
            WhatsAppGatewayStoreV1(connect, tenant_id=str(principal.tenant_id)),
            self.publisher,
            tenant_id=str(principal.tenant_id),
            installation_id="company-whatsapp",
            installation_generation=1,
            clock=lambda: datetime.now(UTC),
            question_bridge=bridge,
        )

    def capture(self, text, *, received_at=None):
        self.sequence += 1
        # Contextual turns use actual receipt time; retained legacy NOW fixtures stay unchanged.
        return inbound("a", text, tenant_id=str(self.principal.tenant_id)).model_copy(
            update={
                "event_id": f"{self.sequence:064x}",
                "provider_message_id": f"context-timing-{self.sequence}",
                "received_at": received_at if received_at is not None else datetime.now(UTC),
            }
        )

    def admit(self, message):
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=int(message.event_id, 16),
            message=message.model_dump_json().encode(),
        )
        self.core.process(delivery)
        return delivery

    def send(self, text, *, received_at=None):
        message = self.capture(text, received_at=received_at)
        self.admit(message)
        return message

    def worker(self):
        return WhatsAppQuestionWorkerV1(
            self.links,
            getattr(self.application, "questions", None),
            self.publisher,
            self.principal,
            clock=lambda: datetime.now(UTC),
            application=self.application,
            workspace_actions=self.actions,
            trusted_sender_identity_digest="e" * 64,
        )

    def confirm_deliveries(self, *, state=None):
        selected = state if state is not None else self.delivery_state
        if selected is None:
            return 0
        confirmed = confirm_recorded_outputs(
            self.connect, self.publisher, state=selected, start=self.edge_cursor
        )
        self.edge_cursor = len(self.publisher.outputs)
        return confirmed

    def drain(self):
        # Reconstruct the transport worker on every iteration, exercising durable bindings.
        for _ in range(20):
            processed = self.worker().run_once(limit=10)
            self.confirm_deliveries()
            if processed == 0:
                return
        raise AssertionError("The bounded chat did not settle")

    def row(self, message):
        with self.connect() as connection:
            result = connection.execute(
                "SELECT workspace_context,workspace_outcome,authority_cutoff_at,reply_published_at,status,reply_payload "
                "FROM connector_runtime.whatsapp_product_questions WHERE tenant_id=%s AND event_id=%s",
                (str(self.principal.tenant_id), message.event_id),
            ).fetchone()
        assert result is not None
        return SimpleNamespace(
            context=result[0],
            outcome=result[1],
            cutoff=result[2],
            published_at=result[3],
            status=result[4],
            payload=result[5],
        )


def test_native_preset_requires_publication_before_original_receipt_not_delayed_consumption(
    connection_factory, tmp_path
):
    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)
    chat = Chat(connection_factory, principal, api.ask_application, api.workspace_actions)
    preview_message = chat.send("Start collections")
    early = chat.send("Do it")
    future_clock = chat.send("Do it", received_at=datetime.now(UTC) + timedelta(days=1))
    delayed = chat.capture("Do it")
    assert not chat.publisher.outputs
    assert chat.actions.presets.cases.subscriptions(principal) == ()

    chat.drain()
    preview = chat.row(preview_message)
    assert preview.status == "reply_published" and preview.published_at is not None
    assert preview.outcome["pending_action"]["operation"] == "preset.confirm"
    token = preview.outcome["pending_action"]["arguments"]["token"]
    assert chat.actions.presets.cases.subscriptions(principal) == ()
    for refused in (early, future_clock):
        row = chat.row(refused)
        assert row.cutoff < preview.published_at
        assert row.context["selected_pending_action"] is None
        assert row.context["parent_request_id"] is None
        assert row.outcome is None  # unseen confirmation does not retire the later review
    # Provider clock skew cannot backdate permission into a future publication.
    assert chat.row(future_clock).cutoff < future_clock.received_at

    # This original was captured before the review, then consumed after the review published.
    assert delayed.received_at < preview.published_at
    chat.admit(delayed)
    chat.drain()
    delayed_row = chat.row(delayed)
    assert delayed_row.cutoff == delayed.received_at
    assert delayed_row.context["selected_pending_action"] is None
    assert chat.actions.presets.cases.subscriptions(principal) == ()

    # The real provider can report only whole seconds. A rounded same-second timestamp
    # remains conservatively earlier than the precise database publication instant.
    same_second = chat.send("Confirm", received_at=preview.published_at.replace(microsecond=0))
    chat.drain()
    assert chat.row(same_second).context["selected_pending_action"] is None
    assert chat.actions.presets.cases.subscriptions(principal) == ()

    fresh = chat.send("Confirm")
    chat.drain()
    accepted = chat.row(fresh)
    assert accepted.cutoff >= preview.published_at
    assert accepted.context["selected_pending_action"] == {
        "operation": "preset.confirm",
        "arguments": {"token": token},
    }
    assert chat.actions.presets.cases.subscriptions(principal) == (token,)
    assert accepted.outcome["action_receipt"]["result"]["subscription_id"] == token
    assert accepted.status == "reply_published"
    original_publication = accepted.published_at
    chat.admit(fresh)
    chat.drain()
    assert chat.row(fresh).published_at == original_publication
    assert chat.actions.presets.cases.subscriptions(principal) == (token,)


class RoutingApplication:
    """Only semantic routing is inert; Work reads/controls/dispatcher remain native."""

    def __init__(self, work):
        self.work = work
        self.turns = []
        self.saved = {}

    def accept(self, principal, ask):
        self.turns.append(ask)
        payload = {
            "status": "completed",
            "conversation_id": "product-ask:" + ask.request_id,
            "answer": "The selected record explains this question.",
        }
        if ask.work_id:
            payload["message_work_id"] = ask.work_id
        self.saved[payload["conversation_id"]] = payload
        return SimpleNamespace(status=200, payload=payload)

    def read(self, principal, request_id):
        return SimpleNamespace(status=200, payload=self.saved[request_id])


def work_chat(connect, decisions):
    work, state, model = service(connect, decisions)
    submitted = work.submit(P, frame(command_id="selected-chat-work").request)
    actions = WorkspaceActions(work=work)
    application = RoutingApplication(work)
    chat = Chat(connect, P, application, actions)
    initial = chat.send('/workspace work.read {"work_id":"selected-chat-work"}')
    chat.drain()
    row = chat.row(initial)
    assert row.status == "reply_published"
    assert row.outcome["work_id"] == submitted.request.command_id
    assert row.outcome["work_version"] == submitted.version
    return chat, work, state, model, submitted


def test_native_same_chat_status_stale_cancel_and_explicit_current_status_correction(
    connection_factory,
):
    chat, work, state, model, initial = work_chat(
        connection_factory,
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="selected-read"),
            ),
        ],
    )
    status = chat.send("Status")
    chat.drain()
    first = chat.row(status)
    assert first.context["selected_work_id"] == initial.request.command_id
    assert first.context["selected_work_version"] == initial.version
    assert first.outcome["action_command"]["operation"] == "work.read"
    assert not model.contexts

    progressed = work.tick(P, initial.request.command_id)
    assert progressed.version > initial.version and len(state["calls"]) == 1
    stale_cancel = chat.send("Cancel")
    chat.drain()
    denied = chat.row(stale_cancel)
    assert denied.context["selected_work_version"] == initial.version
    assert denied.outcome is None and denied.status == "reply_published"
    assert work.read(P, initial.request.command_id) == progressed

    fresh_status = chat.send("Work status")
    chat.drain()
    latest = chat.row(fresh_status)
    assert latest.outcome["work_version"] == progressed.version
    fresh_cancel = chat.send("Cancel it")
    chat.drain()
    saved = chat.row(fresh_cancel)
    assert saved.context["selected_work_version"] == progressed.version
    assert saved.outcome["action_command"]["arguments"]["expected_version"] == progressed.version
    cancelled = work.read(P, initial.request.command_id)
    assert cancelled.status == "cancelled" and cancelled.version > progressed.version
    assert saved.status == "reply_published"
    chat.admit(fresh_cancel)
    chat.drain()
    assert work.read(P, initial.request.command_id) == cancelled
    assert len(state["calls"]) == len(model.contexts) == 1


@pytest.mark.parametrize("notice_before_capture", [True, False])
def test_native_wait_notice_only_supplies_version_when_published_before_cancel_receipt(
    connection_factory, notice_before_capture
):
    chat, work, state, model, initial = work_chat(
        connection_factory,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Name the exact reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
        ],
    )
    waiting = work.tick(P, initial.request.command_id)
    assert waiting.status == "waiting" and waiting.version > initial.version
    notification = WhatsAppWorkspaceOutcomeWorker(
        store=chat.links,
        work=work,
        publisher=chat.publisher,
        principal=P,
        clock=lambda: datetime.now(UTC),
        trusted_sender_identity_digest="e" * 64,
    )
    queued_cancel = None
    if not notice_before_capture:
        queued_cancel = chat.capture("Cancel")
        chat.admit(queued_cancel)
    assert notification.run_once(limit=1) == 1
    chat.confirm_deliveries()
    if notice_before_capture:
        queued_cancel = chat.send("Cancel")
    chat.drain()
    row = chat.row(queued_cancel)
    with connection_factory() as connection:
        notice_published = connection.execute(
            "SELECT published_at FROM connector_runtime.whatsapp_workspace_outcomes"
        ).fetchone()[0]
    if notice_before_capture:
        assert notice_published <= row.cutoff
        assert row.context["selected_work_version"] == waiting.version
        assert work.read(P, initial.request.command_id).status == "cancelled"
    else:
        assert notice_published > row.cutoff
        assert row.context["selected_work_version"] == initial.version
        assert row.outcome is None
        assert work.read(P, initial.request.command_id) == waiting
        current_status = chat.send("Status")
        chat.drain()
        assert chat.row(current_status).outcome["work_version"] == waiting.version
        corrected = chat.send("Cancel")
        chat.drain()
        assert chat.row(corrected).context["selected_work_version"] == waiting.version
        assert work.read(P, initial.request.command_id).status == "cancelled"
    assert len(model.contexts) == 1 and not state["calls"]


def test_native_selected_work_why_scope_does_not_force_unrelated_question(connection_factory):
    chat, work, state, model, initial = work_chat(connection_factory, [])
    why = chat.send("Why?")
    chat.drain()
    assert chat.application.turns[-1].work_id == initial.request.command_id
    assert chat.row(why).context["selected_work_id"] == initial.request.command_id
    unrelated = chat.send("What changed in a different company metric?")
    chat.drain()
    assert chat.row(unrelated).context["selected_work_id"] == initial.request.command_id
    assert chat.application.turns[-1].work_id is None
    assert chat.application.turns[-1].question == unrelated.text
    assert work.read(P, initial.request.command_id) == initial
    assert not model.contexts and not state["calls"]


def test_unseen_new_status_cannot_amplify_an_older_delivered_wait_notice(connection_factory):
    chat, work, state, model, initial = work_chat(
        connection_factory,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Name the exact reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
        ],
    )
    waiting = work.tick(P, initial.request.command_id)
    notification = WhatsAppWorkspaceOutcomeWorker(
        store=chat.links,
        work=work,
        publisher=chat.publisher,
        principal=P,
        clock=lambda: datetime.now(UTC),
        trusted_sender_identity_digest="e" * 64,
    )
    assert notification.run_once(limit=1) == 1
    chat.confirm_deliveries()
    progressed = work.control(
        P,
        initial.request.command_id,
        command_id="native-reviewer-reply",
        expected_version=waiting.version,
        kind="reply",
        wait_key="review",
        message="Mira",
    )
    assert progressed.version > waiting.version
    status = chat.send("Status")
    assert chat.worker().run_once(limit=1) == 1  # exact newer native response is only staged
    assert chat.row(status).status == "reply_prepared"
    assert chat.row(status).outcome["work_version"] == progressed.version
    captured_cancel = chat.send("Cancel")
    chat.drain()  # newer status publishes after the cancellation was originally received
    assert chat.row(status).published_at > chat.row(captured_cancel).cutoff
    assert chat.row(captured_cancel).context["selected_work_version"] == waiting.version
    assert chat.row(captured_cancel).outcome is None
    assert work.read(P, initial.request.command_id) == progressed
    assert len(model.contexts) == 1 and not state["calls"]


def test_native_pending_ambiguous_and_later_edge_send_never_authorize_earlier_confirmation(
    connection_factory, tmp_path
):
    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)
    chat = Chat(connection_factory, principal, api.ask_application, api.workspace_actions)
    retained_previews = []
    for edge_state in ("pending", "ambiguous"):
        chat.delivery_state = edge_state
        preview = chat.send('/workspace preset.preview {"preset":"collections"}')
        chat.drain()
        review = chat.row(preview)
        assert review.status == "reply_published" and review.published_at is not None
        assert review.outcome["pending_action"]["operation"] == "preset.confirm"
        confirmation = chat.send("Do it")
        chat.drain()
        refused = chat.row(confirmation)
        assert review.published_at <= refused.cutoff  # Kafka alone would have admitted it
        assert refused.context["selected_pending_action"] is None
        assert refused.context["parent_request_id"] is None
        assert refused.outcome is None
        assert chat.actions.presets.cases.subscriptions(principal) == ()
        retained_previews.append((preview, edge_state))

    # A new review is published to Kafka, but no edge control has been sent yet.
    chat.delivery_state = None
    new_preview = chat.send('/workspace preset.preview {"preset":"collections"}')
    chat.drain()
    current = chat.row(new_preview)
    assert "pending_action" in current.outcome, (
        current.status,
        current.outcome,
        current.payload["reply_text"],
    )
    token = current.outcome["pending_action"]["arguments"]["token"]
    queued = chat.send("Confirm")
    assert current.published_at <= chat.row(queued).cutoff
    assert chat.confirm_deliveries(state="sent") == 1
    chat.delivery_state = "sent"
    chat.drain()  # consumption after edge send must not rewrite the original cutoff
    assert chat.row(queued).context["selected_pending_action"] is None
    assert chat.row(queued).outcome is None
    assert chat.actions.presets.cases.subscriptions(principal) == ()
    with connection_factory() as connection:
        sent_at = connection.execute(
            "SELECT sent_at FROM connector_runtime.whatsapp_gateway_ack_deliveries "
            "WHERE acknowledgement_id=%s",
            (current.payload["reply_id"],),
        ).fetchone()[0]
        for preview, state in retained_previews:
            retained = connection.execute(
                "SELECT state,sent_at FROM connector_runtime.whatsapp_gateway_ack_deliveries "
                "WHERE acknowledgement_id=%s",
                (chat.row(preview).payload["reply_id"],),
            ).fetchone()
            assert retained == (state, None)
    assert sent_at > chat.row(queued).cutoff
    fresh = chat.send("Confirm")
    chat.drain()
    assert chat.row(fresh).cutoff >= sent_at
    assert chat.row(fresh).context["selected_pending_action"]["arguments"] == {"token": token}
    assert chat.actions.presets.cases.subscriptions(principal) == (token,)
    assert chat.row(fresh).status == "reply_published"


def test_confirmed_delivery_requires_exact_native_wire_payload_scope_and_send_time(
    connection_factory,
):
    from psycopg.types.json import Jsonb

    chat, _work, _state, _model, _initial = work_chat(connection_factory, [])
    with connection_factory() as connection:
        payload, sent_at = connection.execute(
            "SELECT acknowledgement_payload,sent_at FROM connector_runtime.whatsapp_gateway_ack_deliveries"
        ).fetchone()
        assert chat.links.confirmed_delivery_before(connection, payload, sent_at)
        assert not chat.links.confirmed_delivery_before(
            connection, payload, sent_at - timedelta(microseconds=1)
        )
        assert not chat.links.confirmed_delivery_before(connection, payload, None)
        assert not chat.links.confirmed_delivery_before(
            connection, payload | {"schema_version": "unknown"}, sent_at
        )
        assert not chat.links.confirmed_delivery_before(
            connection, payload | {"installation_generation": "1"}, sent_at
        )
        assert not chat.links.confirmed_delivery_before(
            connection, payload | {"tenant_id": "other"}, sent_at
        )
        for column, changed in (
            ("payload_digest", "0" * 64),
            (
                "acknowledgement_payload",
                Jsonb(payload | {"reply_text": "A different native result."}),
            ),
        ):
            # Corrupt only isolated fixture custody, then roll it back for the next gate.
            with connection.transaction(force_rollback=True):
                from psycopg import sql

                connection.execute(
                    sql.SQL(
                        "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET {}=%s"
                    ).format(sql.Identifier(column)),
                    (changed,),
                )
                assert not chat.links.confirmed_delivery_before(connection, payload, sent_at)
        for state in ("pending", "ambiguous"):
            with connection.transaction(force_rollback=True):
                connection.execute(
                    "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET state=%s,sent_at=NULL",
                    (state,),
                )
                assert not chat.links.confirmed_delivery_before(connection, payload, sent_at)
