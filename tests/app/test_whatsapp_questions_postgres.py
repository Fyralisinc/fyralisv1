from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
    parse_whatsapp_ask_command_v1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
    final_reply_for_message_v1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.foundation import PrincipalContext, RunId
from fyralis.product import ProductQuestionCoordinator
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.inspect_whatsapp_gateway import database as inspect_database

NOW = datetime(2026, 11, 19, tzinfo=UTC)


class FrozenAnswering:
    def __init__(self, connection_factory: Any) -> None:
        self.product_requests = PostgresProductRequests(connection_factory)
        self.product_config = SemanticExecutionConfig(
            provider_id="provider-free-whatsapp-test", model_version="scripted-v1"
        )
        self.freeze_calls = 0

    def freeze_product_request(self, request: Any) -> RetrievalSnapshot:
        self.freeze_calls += 1
        return RetrievalSnapshot(
            scope_id=RunId(str(request.question_run_id)),
            frozen_at=NOW,
            evidence_cutoff_sequence=0,
            semantic_cutoff_version=0,
            object_cutoff_version=0,
            binding_cutoff_sequence=0,
            access_policy_version=request.principal.policy_version,
            access_scope_digest="a" * 64,
            candidate_backend_omission="provider-free fixture",
        )


class Publisher:
    def __init__(self) -> None:
        self.outputs: list[Any] = []

    def publish_output_confirmed(self, output: Any, *, partition_key: str | None = None) -> Any:
        self.outputs.append((output, partition_key))
        return NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=2,
            offset=len(self.outputs),
            kind=output.kind,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


def inbound(
    event: str,
    text: str,
    *,
    tenant_id: str = "tenant-whatsapp-question",
    installation_id: str = "company-whatsapp",
) -> WhatsAppGatewayInboundV1:
    return WhatsAppGatewayInboundV1(
        event_id=event * 64,
        tenant_id=tenant_id,
        installation_id=installation_id,
        installation_generation=1,
        provider_message_id=f"provider-{event}",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="d" * 64,
        sender_identity_digest="e" * 64,
        received_at=NOW,
        message_kind="text",
        text=text,
    )


def test_postgres_link_product_submission_outbox_and_replay(
    connection_factory: Any,
    postgres_database_url: str,
    monkeypatch: Any,
) -> None:
    tenant = "tenant-whatsapp-question"
    principal = PrincipalContext(tenant_id=tenant, principal_id="whatsapp-reader", policy_version=1)
    answering = FrozenAnswering(connection_factory)
    questions = ProductQuestionCoordinator(cast(Any, answering))
    metadata = WhatsAppGatewayStoreV1(connection_factory, tenant_id=tenant)
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    bridge = WhatsAppQuestionBridgeV1(links, questions, principal, clock=lambda: NOW)
    publisher = Publisher()
    core = WhatsAppGatewayCoreV1(
        metadata,
        cast(Any, publisher),
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        question_bridge=bridge,
    )
    first = inbound("a", "What is blocking F-77?")
    wire = first.model_dump_json().encode()
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=1,
        message=wire,
    )

    assert core.process(delivery).outcome == "WORK_STORED_PENDING_EXECUTION"
    assert core.process(delivery.model_copy(update={"offset": 99})).outcome == (
        "WORK_STORED_PENDING_EXECUTION"
    )
    assert answering.freeze_calls == 1
    request_id = f"whatsapp-ask:{first.event_id}"
    assert questions.read(principal, request_id)["status"] == "pending"

    answer = final_reply_for_message_v1(
        first,
        request_id=request_id,
        kind="answer",
        text="F-77 is blocked by the missing supplier report.\n\nSources:\n- [1] Release status",
        now=NOW,
    )
    links.stage_reply(first, answer)
    # This transport fixture does not run synthesis. Supply its explicit authorized
    # release projection; real answer/source authorization is covered by native Ask tests.
    from types import SimpleNamespace

    monkeypatch.setattr(
        questions, "answer", lambda *_: SimpleNamespace(rendered_text=answer.reply_text)
    )
    worker = WhatsAppQuestionWorkerV1(
        links,
        questions,
        cast(Any, publisher),
        principal,
        clock=lambda: NOW,
        owner="postgres-worker",
    )
    assert worker.run_once(limit=1) == 1
    assert publisher.outputs[-1][0].stream_name == WHATSAPP_ACK_TOPIC_V1
    assert publisher.outputs[-1][0].kind is NormalizationOutputKindV1.CONTROL

    for event, text, outcome in (
        ("b", "   ", "WORK_STORED_PENDING_EXECUTION"),
        ("c", "@ask-fyralis", "WORK_STORED_PENDING_EXECUTION"),
        ("d", "@ask-fyralis " + "x" * 4_001, "WORK_STORED_PENDING_EXECUTION"),
    ):
        value = inbound(event, text)
        zero_call_delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=10 + ord(event),
            message=value.model_dump_json().encode(),
        )
        assert core.process(zero_call_delivery).outcome == outcome
    while worker.run_once(limit=1):
        pass
    assert answering.freeze_calls == 1

    with connection_factory() as connection, connection.transaction():
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
        counts = connection.execute(
            """
            SELECT
              (SELECT count(*) FROM connector_runtime.whatsapp_product_questions),
              (SELECT count(*) FROM semantic_runs.product_ask_requests),
              (SELECT count(*) FROM connector_runtime.whatsapp_product_questions
               WHERE status='reply_published')
            """
        ).fetchone()
        assert counts == (4, 1, 4)
        copied_inbound = connection.execute(
            """
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema='connector_runtime'
              AND table_name='whatsapp_product_questions'
              AND column_name IN ('inbound_payload','provider_message_id','chat_jid')
            """
        ).fetchone()
        assert copied_inbound == (0,)

    replay = links.receive(
        first,
        delivery.model_copy(update={"offset": 100}),
        bridge.accepts(first),
        principal,
    )
    assert replay["status"] == "reply_published"
    assert worker.run_once(limit=1) == 0

    monkeypatch.setenv("FYRALIS_TENANT_ID", tenant)
    monkeypatch.setenv("FYRALIS_WHATSAPP_INSTALLATION_ID", "company-whatsapp")
    monkeypatch.setenv("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", "1")
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    inspected = inspect_database(NOW - timedelta(seconds=1), "provider-free-test", None)
    question = next(row for row in inspected if row["event_id"] == first.event_id)["question"]
    assert question == {
        "link_state": "reply_published",
        "command_disposition": "question",
        "product_ask_request_id": request_id,
        "product_ask_state": "pending",
        "reply_kind": "answer",
        "semantic_calls": None,
        "searches": None,
    }


def test_question_worker_claim_is_fenced_to_one_installation(
    connection_factory: Any,
) -> None:
    tenant = "tenant-whatsapp-installation-fence"
    principal = PrincipalContext(tenant_id=tenant, principal_id="whatsapp-reader", policy_version=1)
    metadata = WhatsAppGatewayStoreV1(connection_factory, tenant_id=tenant)
    stores = {
        installation: WhatsAppQuestionStoreV1(
            connection_factory,
            tenant_id=tenant,
            installation_id=installation,
            installation_generation=1,
        )
        for installation in ("company-whatsapp-a", "company-whatsapp-b")
    }
    for ordinal, installation in enumerate(stores, start=1):
        value = inbound(
            chr(96 + ordinal),
            "@ask-fyralis",
            tenant_id=tenant,
            installation_id=installation,
        )
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=ordinal,
            offset=ordinal,
            message=value.model_dump_json().encode(),
        )
        assert metadata.prepare(value, delivery) == (None, False)
        stores[installation].receive(
            value,
            delivery,
            parse_whatsapp_ask_command_v1(value.text or ""),
            principal,
        )

    first = stores["company-whatsapp-a"].claim(owner="worker-a", limit=10)
    second = stores["company-whatsapp-b"].claim(owner="worker-b", limit=10)
    assert [row["installation_id"] for row in first] == ["company-whatsapp-a"]
    assert [row["installation_id"] for row in second] == ["company-whatsapp-b"]


def test_shared_workspace_context_recovery_chat_isolation_and_release_fence(
    connection_factory: Any,
) -> None:
    """Native transport store plus an inert application proves transport ownership only."""
    from types import SimpleNamespace

    principal = PrincipalContext(
        tenant_id="tenant-whatsapp-question", principal_id="reader", policy_version=1
    )
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    metadata = WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(principal.tenant_id))
    publisher = Publisher()

    class Application:
        def __init__(self):
            self.accepted = {}
            self.parents = []
            self.revoked = False
            self.runs = []

        def accept(self, p, ask):
            if ask.request_id not in self.accepted:
                self.parents.append(ask.parent_request_id)
                self.accepted[ask.request_id] = ask
            return SimpleNamespace(status=202, payload={"status": "pending"})

        def run(self, p, request_id):
            self.runs.append(request_id)
            return SimpleNamespace(
                status=200,
                payload={
                    "status": "completed",
                    "conversation_id": request_id,
                    "answer": "Review exact native revision 7 before confirming.",
                    "pending_action": "native-review:7",
                },
            )

        def read(self, p, request_id):
            if self.revoked:
                raise PermissionError("revoked native source")
            return SimpleNamespace(
                status=200,
                payload={
                    "status": "completed",
                    "answer": "Review exact native revision 7 before confirming.",
                },
            )

    app = Application()
    bridge = WhatsAppQuestionBridgeV1(
        links,
        cast(Any, None),
        principal,
        clock=lambda: NOW,
        application=cast(Any, app),
        trusted_sender_identity_digest="e" * 64,
    )
    core = WhatsAppGatewayCoreV1(
        metadata,
        cast(Any, publisher),
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        question_bridge=bridge,
    )
    worker = WhatsAppQuestionWorkerV1(
        links,
        cast(Any, None),
        cast(Any, publisher),
        principal,
        clock=lambda: NOW,
        application=cast(Any, app),
        trusted_sender_identity_digest="e" * 64,
    )

    def send(event, text, chat=None):
        from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs

        confirm_recorded_outputs(connection_factory, publisher)
        message = inbound(event, text).model_copy(update={"received_at": datetime.now(UTC)})
        if chat:
            message = message.model_copy(update={"chat_jid": chat})
        wire = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=ord(event),
            message=message.model_dump_json().encode(),
        )
        core.process(wire)
        return message, wire

    _first, wire = send("a", "Build a workflow")
    # Intake persists a turn without model/native dispatch.
    assert app.accepted == {}
    assert worker.run_once() == 1
    assert app.parents == [None]
    app.revoked = True
    assert worker.run_once() == 0
    assert not publisher.outputs
    app.revoked = False
    second, _ = send("b", "Show current workflow")
    assert worker.run_once() == 1  # suppressed first reply is never republished
    assert app.parents == [None, None]
    assert worker.run_once() == 1
    core.process(wire.model_copy(update={"offset": 999}))
    assert worker.run_once() == 0
    assert len(app.runs) == 2
    assert len(publisher.outputs) == 1
    send("d", "Explain this current workflow")
    assert worker.run_once() == 1
    assert app.parents[-1] == "product-ask:whatsapp-ask:" + second.event_id
    assert worker.run_once() == 1
    send("c", "What is pending?", "15550000001@s.whatsapp.net")
    assert worker.run_once() == 1
    assert app.parents[-1] is None
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT workspace_context,workspace_outcome FROM connector_runtime.whatsapp_product_questions ORDER BY created_at,event_id"
        ).fetchall()
    assert rows[1][0]["selected_pending_action"] is None
    assert rows[1][0]["parent_request_id"] is None
    # Only native references live in context. The rendered text stays in the existing outbox.
    assert set(rows[0][1]) == {"conversation_id", "pending_action"}


def test_shared_workspace_rejects_unbound_bot_before_native_submission(
    connection_factory: Any,
) -> None:
    import pytest

    principal = PrincipalContext(
        tenant_id="tenant-whatsapp-question", principal_id="reader", policy_version=1
    )
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    bridge = WhatsAppQuestionBridgeV1(
        links, cast(Any, None), principal, clock=lambda: NOW, application=cast(Any, object())
    )
    message = inbound("a", "Start Work as CEO")
    wire = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=0,
        message=message.model_dump_json().encode(),
    )
    with pytest.raises(PermissionError, match="principal-to-sender"):
        bridge.accept(message, wire, bridge.accepts(message))
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.whatsapp_product_questions"
        ).fetchone() == (0,)


def test_workspace_action_receipt_survives_crash_without_reexecuting_native_owner(
    connection_factory: Any, monkeypatch: Any
) -> None:
    import pytest

    principal = PrincipalContext(
        tenant_id="tenant-whatsapp-question", principal_id="reader", policy_version=1
    )
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    metadata = WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(principal.tenant_id))
    publisher = Publisher()

    class Actions:
        def __init__(self):
            self.calls = []
            self.revoked = False

        def execute(self, p, operation, arguments, *, request_id):
            self.calls.append((operation, arguments, request_id))
            return {
                "operation": operation,
                "request_id": request_id,
                "result": {"work_id": "native-w1", "version": 7, "status": "running"},
            }

        def authorize(self, p, operation, arguments, result):
            assert result["result"]["work_id"] == "native-w1"
            if self.revoked:
                raise PermissionError("native access revoked")

    actions = Actions()
    bridge = WhatsAppQuestionBridgeV1(
        links,
        cast(Any, None),
        principal,
        clock=lambda: NOW,
        application=cast(Any, object()),
        trusted_sender_identity_digest="e" * 64,
    )
    core = WhatsAppGatewayCoreV1(
        metadata,
        cast(Any, publisher),
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        question_bridge=bridge,
    )
    worker = WhatsAppQuestionWorkerV1(
        links,
        cast(Any, None),
        cast(Any, publisher),
        principal,
        clock=lambda: NOW,
        application=cast(Any, object()),
        workspace_actions=actions,
        trusted_sender_identity_digest="e" * 64,
    )
    message = inbound(
        "a", '/workspace work.control {"work_id":"native-w1","expected_version":7,"action":"pause"}'
    )
    wire = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=0,
        message=message.model_dump_json().encode(),
    )
    core.process(wire)
    original = links.stage_reply

    def crash(*args, **kwargs):
        raise RuntimeError("crash after durable native receipt")

    monkeypatch.setattr(links, "stage_reply", crash)
    with pytest.raises(RuntimeError, match="crash"):
        worker.run_once()
    monkeypatch.setattr(links, "stage_reply", original)
    assert worker.run_once() == 1
    assert len(actions.calls) == 1
    actions.revoked = True
    assert worker.run_once() == 0
    assert publisher.outputs == []
    actions.revoked = False
    assert worker.run_once() == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,suppression_reason FROM connector_runtime.whatsapp_product_questions"
        ).fetchone() == ("terminal_suppressed", "authorization_or_projection_changed")
    # A new explicit current-status request corrects the suppressed stale response.
    corrected = inbound("b", '/workspace work.read {"work_id":"native-w1"}')
    core.process(
        wire.model_copy(update={"offset": 1, "message": corrected.model_dump_json().encode()})
    )
    assert worker.run_once() == 1
    assert worker.run_once() == 1
    assert len(publisher.outputs) == 1
    assert len(actions.calls) == 2
    core.process(wire)
    assert worker.run_once() == 0
