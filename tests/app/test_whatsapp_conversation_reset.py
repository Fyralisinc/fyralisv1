"""A delivered explicit reset starts a fresh native thread without acquiring old authority."""

import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from psycopg.rows import dict_row

from fyralis.app.whatsapp_gateway import (
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
    whatsapp_workspace_thread_v1,
)
from fyralis.connectors import RawDeliveryV1
from fyralis.execution import PostgresWorkStore
from tests.app.test_whatsapp_questions_postgres import Publisher
from tests.execution.test_runner import frame
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs


def harness(scene, connect):
    app = scene.app._app._ask
    principal = scene.viewer
    publisher = Publisher()

    def links():
        return WhatsAppQuestionStoreV1(
            connect,
            tenant_id=str(principal.tenant_id),
            installation_id="reset-whatsapp",
            installation_generation=1,
        )

    def worker():
        return WhatsAppQuestionWorkerV1(
            links(),
            app.questions,
            publisher,
            principal,
            clock=lambda: datetime.now(UTC),
            application=app,
            trusted_sender_identity_digest="e" * 64,
        )

    bridge = WhatsAppQuestionBridgeV1(
        links(),
        app.questions,
        principal,
        clock=lambda: datetime.now(UTC),
        application=app,
        trusted_sender_identity_digest="e" * 64,
    )
    core = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connect, tenant_id=str(principal.tenant_id)),
        publisher,
        tenant_id=str(principal.tenant_id),
        installation_id="reset-whatsapp",
        installation_generation=1,
        clock=lambda: datetime.now(UTC),
        question_bridge=bridge,
    )

    def admit(key, text, *, chat="15550000000@s.whatsapp.net", at=None):
        if at is None:
            with connect() as connection:
                at = connection.execute("SELECT clock_timestamp()").fetchone()[0]
        message = WhatsAppGatewayInboundV1(
            event_id=hashlib.sha256(key.encode()).hexdigest(),
            tenant_id=str(principal.tenant_id),
            installation_id="reset-whatsapp",
            installation_generation=1,
            provider_message_id=key,
            chat_jid=chat,
            sender_jid=chat,
            admission_mode="bot",
            from_me=False,
            paired_account_digest="d" * 64,
            sender_identity_digest="e" * 64,
            received_at=at,
            message_kind="text",
            text=text,
        )
        delivery = RawDeliveryV1(
            stream_name="fyralis.v1.raw.whatsapp",
            partition=0,
            offset=len(publisher.outputs) + 1,
            message=message.model_dump_json().encode(),
        )
        core.process(delivery)
        return message

    def row(message):
        with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                "SELECT * FROM connector_runtime.whatsapp_product_questions WHERE event_id=%s",
                (message.event_id,),
            ).fetchone()

    def drain():
        for _ in range(12):
            processed = worker().run_once(limit=10)
            confirm_recorded_outputs(connect, publisher)
            if not processed:
                return
        raise AssertionError("The bounded native fixture must settle")

    return SimpleNamespace(
        app=app,
        principal=principal,
        publisher=publisher,
        admit=admit,
        row=row,
        drain=drain,
        worker=worker,
        links=links,
    )


def test_native_64_turn_limit_explicit_reset_then_cold_grounded_query_preserves_work(
    scene, connection_factory
):
    env = harness(scene, connection_factory)
    orientation = env.admit("orientation", "/ask new")
    # This first row is intentionally not dispatched; seed the native original
    # deterministic thread to its real unchanged turn limit.
    base = whatsapp_workspace_thread_v1(orientation, env.principal)
    store = env.app.questions.store
    for index in range(64):
        request = env.app.questions.request(
            env.principal,
            request_id=f"reset-seed:{index}",
            question="Earlier private turn",
            display_message="Earlier private turn",
            thread_id=base,
            parent_request_id=f"reset-seed:{index - 1}" if index else None,
        )
        store.record_control(
            request,
            hashlib.sha256(str(index).encode()).hexdigest(),
            {"ask_clarification": "Earlier authorized conversation context."},
        )
    # Remove only the unexecuted transport probe through its native terminal
    # reply path, so the actual reset below is independently explicit.
    env.worker().run_once(limit=1)
    env.links().suppress_reply(env.row(orientation))
    old_work_store = PostgresWorkStore(connection_factory)
    old_work = old_work_store.submit(
        env.principal, frame(command_id="reset-keeps-native-work").request
    )
    blocked = env.admit("at-capacity", "What does Atlas need?")
    env.drain()
    failure = env.row(blocked)
    assert failure["status"] == "reply_published"
    assert "/ask new" in failure["reply_payload"]["reply_text"]
    assert len(store.thread(env.principal, base)["request_ids"]) == 64
    assert not scene.author.turns
    reset = env.admit("explicit-new", "/ask new")
    reset_context = env.row(reset)["workspace_context"]
    assert reset_context["thread_id"] != base and len(reset_context["thread_id"]) <= 160
    assert reset_context["parent_request_id"] is None
    assert reset_context["selected_pending_action"] is None
    assert "selected_work_id" not in reset_context
    assert env.worker().run_once(limit=1) == 1  # stage, then cold publication
    assert env.row(reset)["status"] == "reply_prepared"
    env.drain()
    assert env.row(reset)["status"] == "reply_published"
    assert not scene.author.turns
    confirm = env.admit("new-confirm", "yes")
    env.drain()
    assert "no delivered pending review" in env.row(confirm)["reply_payload"]["reply_text"]
    corrected = env.admit("after-reset", "What does Atlas need?")
    env.drain()
    reply = env.row(corrected)
    assert reply["status"] == "reply_published", reply["reply_payload"]
    assert "scope confirmation" in reply["reply_payload"]["reply_text"]
    assert reply["workspace_context"]["thread_id"] == reset_context["thread_id"]
    assert reply["workspace_context"]["parent_request_id"] is None
    assert len(store.thread(env.principal, reset_context["thread_id"])["request_ids"]) == 1
    assert len(store.thread(env.principal, base)["request_ids"]) == 64
    assert old_work_store.read(env.principal, old_work.request.command_id) == old_work
    calls, outputs = len(scene.author.turns), len(env.publisher.outputs)
    env.admit("explicit-new", "/ask new", at=reset.received_at)
    env.admit("after-reset", "What does Atlas need?", at=corrected.received_at)
    env.drain()
    assert len(scene.author.turns) == calls and len(env.publisher.outputs) == outputs


def test_reset_epoch_requires_published_receipt_before_original_ingress_cutoff(
    scene, connection_factory
):
    env = harness(scene, connection_factory)
    reset = env.admit("reset-pending", "/ask new")
    future = datetime.now(UTC) + timedelta(days=1)
    early = env.admit("queued-before-reset", "What does Atlas need?", at=future)
    early_before = env.row(early)
    base = whatsapp_workspace_thread_v1(reset, env.principal)
    assert early_before["workspace_context"]["thread_id"] == base
    assert early_before["authority_cutoff_at"] < future
    env.drain()
    reset_row = env.row(reset)
    assert reset_row["status"] == "reply_published"
    assert early_before["authority_cutoff_at"] < reset_row["reply_published_at"]
    # A cold duplicate with a postdated provider clock cannot acquire a reset
    # which had not yet been published when that original message was admitted.
    env.admit("queued-before-reset", "What does Atlas need?", at=future)
    assert env.row(early)["workspace_context"]["thread_id"] == base
    after = env.admit("observed-reset", "What does Atlas need?")
    assert (
        env.row(after)["workspace_context"]["thread_id"]
        == reset_row["workspace_context"]["thread_id"]
    )
    elsewhere = env.admit("other-chat", "What does Atlas need?", chat="15550000001@s.whatsapp.net")
    assert env.row(elsewhere)["workspace_context"]["thread_id"] == whatsapp_workspace_thread_v1(
        elsewhere, env.principal
    )
    assert (
        env.row(elsewhere)["workspace_context"]["thread_id"]
        != reset_row["workspace_context"]["thread_id"]
    )


def test_queued_and_ambiguous_resets_require_new_confirmed_delivery_and_exact_wire_digest(
    scene, connection_factory
):
    env = harness(scene, connection_factory)
    reset_events = []
    for state in ("pending", "ambiguous"):
        reset = env.admit("unconfirmed-reset-" + state, "/ask new")
        reset_events.append(reset)
        assert env.worker().run_once(limit=1) == 1
        assert env.worker().run_once(limit=1) == 1
        assert env.row(reset)["status"] == "reply_published"
        confirm_recorded_outputs(connection_factory, env.publisher, state=state)
        next_message = env.admit("after-unconfirmed-" + state, "What does Atlas need?")
        assert env.row(next_message)["workspace_context"][
            "thread_id"
        ] == whatsapp_workspace_thread_v1(next_message, env.principal)
        env.drain()
    # Automatic fixture confirmation must preserve retained pending/ambiguous
    # records, rather than inventing a provider retry or promoting unknown sends.
    with connection_factory() as connection:
        for reset, state in zip(reset_events, ("pending", "ambiguous"), strict=True):
            assert connection.execute(
                "SELECT state,sent_at FROM connector_runtime.whatsapp_gateway_ack_deliveries WHERE event_id=%s",
                (reset.event_id,),
            ).fetchone() == (state, None)
    corrected = env.admit("confirmed-reset-correction", "/ask new")
    env.drain()
    visible = env.admit("after-confirmed-reset", "What does Atlas need?")
    assert (
        env.row(visible)["workspace_context"]["thread_id"]
        == env.row(corrected)["workspace_context"]["thread_id"]
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET payload_digest=%s WHERE event_id=%s",
            ("0" * 64, corrected.event_id),
        )
    corrupted = env.admit("after-invalid-reset-wire", "What does Atlas need?")
    assert env.row(corrupted)["workspace_context"]["thread_id"] == whatsapp_workspace_thread_v1(
        corrupted, env.principal
    )
    # A new explicit, exactly recorded confirmed reset is the successful
    # correction; the invalid or ambiguous identities are never retried.
    final_reset = env.admit("fresh-confirmed-reset", "/ask new")
    env.drain()
    final = env.admit("after-fresh-confirmed-reset", "What does Atlas need?")
    assert (
        env.row(final)["workspace_context"]["thread_id"]
        == env.row(final_reset)["workspace_context"]["thread_id"]
    )
