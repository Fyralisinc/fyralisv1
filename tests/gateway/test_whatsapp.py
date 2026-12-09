"""Retained full native review journeys run through the installed channel/core binding."""

from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.gateway_runtime import bind_whatsapp_application
from fyralis.app.whatsapp_questions import WhatsAppQuestionWorkerV1
from fyralis.gateway.contracts.channel import ChannelOutput, DeliveryEvidence
from tests.product.test_workspace_actions import (
    test_same_chat_native_review_confirmation_and_monitor_outcome as native_review_journey,
)


@pytest.mark.parametrize("review_source", ["natural", "setup", "read"])
def test_plugin_core_preserves_full_native_review_and_cold_delivery_journey(
    connection_factory, tmp_path, monkeypatch, review_source
):
    original = WhatsAppQuestionWorkerV1.__init__
    bindings = []

    def installed(self, store, questions, publisher, principal, **kwargs):
        native = kwargs["application"]
        binding = bind_whatsapp_application(
            native,
            principal,
            installation_id=store._installation_id,
            installation_generation=store._installation_generation,
            workspace_actions=kwargs["workspace_actions"],
            sender_reference="e" * 64,
        )
        binding.bind_delivery(store, publisher)
        bindings.append(binding)
        kwargs.update(
            application=binding, workspace_actions=binding.workspace_actions, delivery=binding
        )
        original(self, store, questions, publisher, principal, **kwargs)

    monkeypatch.setattr(WhatsAppQuestionWorkerV1, "__init__", installed)
    native_review_journey(connection_factory, tmp_path, review_source)
    assert len(bindings) >= 2, "The retained journey must reconstruct a cold native worker"
    assert all(binding.binding.port.plugin_id == "whatsapp" for binding in bindings)


def test_configured_native_runtime_uses_one_application_binding_without_provider_setup(monkeypatch):
    from fyralis.app import whatsapp_gateway_runtime as runtime

    native = SimpleNamespace(answering=object(), questions=object(), workspace_actions=None)
    transport_core = SimpleNamespace(intake_allowed_senders=None)
    publisher = object()
    monkeypatch.setattr(
        runtime,
        "compose_environment_whatsapp_gateway_core_v1",
        lambda: (transport_core, object(), publisher),
    )
    values = {
        "FYRALIS_WHATSAPP_MODE": "bot",
        "FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST": "e" * 64,
        "FYRALIS_TENANT_ID": "tenant-a",
        "FYRALIS_WHATSAPP_INSTALLATION_ID": "company-whatsapp",
        "FYRALIS_WHATSAPP_INSTALLATION_GENERATION": "1",
        "FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID": "ceo",
        "FYRALIS_WHATSAPP_ASK_POLICY_VERSION": "1",
        "FYRALIS_DATABASE_URL": "postgresql://unused",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    _, _, _, worker = runtime.compose_environment_whatsapp_question_gateway_v1(
        native.answering, application=native
    )
    assert worker.application.native_application is native
    assert worker.delivery is worker.application is transport_core.question_bridge.application
    assert worker.application.answering is native.answering


def test_matching_core_evidence_still_requires_actual_native_edge_sent_receipt(connection_factory):
    from dataclasses import replace
    from datetime import UTC, datetime

    from fyralis.app.whatsapp_gateway import WhatsAppGatewayStoreV1
    from fyralis.app.whatsapp_questions import WhatsAppQuestionStoreV1, final_reply_for_message_v1
    from fyralis.connectors.runtime import RawDeliveryV1
    from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
    from tests.app.test_whatsapp_questions_postgres import NOW, Publisher, inbound
    from tests.support.whatsapp_workspace_delivery import confirm_recorded_outputs

    principal = PrincipalContext(
        tenant_id=TenantId("tenant-core-edge"), principal_id=PrincipalId("ceo"), policy_version=1
    )
    message = inbound("a", "/ask question", tenant_id=str(principal.tenant_id))
    message = message.model_copy(update={"received_at": datetime.now(UTC)})
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.whatsapp",
        partition=0,
        offset=1,
        message=message.model_dump_json().encode(),
    )
    WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(principal.tenant_id)).prepare(
        message, delivery
    )
    store = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id=message.installation_id,
        installation_generation=1,
    )
    from fyralis.app.whatsapp_gateway import WhatsAppAskCommandV1

    store.receive(
        message,
        delivery,
        WhatsAppAskCommandV1(disposition="question", question="question"),
        principal,
    )
    publisher = Publisher()
    binding = bind_whatsapp_application(
        SimpleNamespace(),
        principal,
        installation_id=message.installation_id,
        installation_generation=1,
        sender_reference="e" * 64,
    )
    binding.bind_delivery(store, publisher)
    reply = final_reply_for_message_v1(
        message,
        request_id="whatsapp-ask:" + message.event_id,
        kind="answer",
        text="Exact review",
        now=NOW,
    )
    store.stage_reply(message, reply)
    plan = binding.core.render(binding.binding, ChannelOutput(reply))
    broker = binding.core.deliver_now(binding.binding, plan)
    from fyralis.connectors import NormalizationPublishReceiptV1

    store.record_published(
        reply,
        NormalizationPublishReceiptV1.model_validate_json(
            broker.native_receipt_reference, strict=True
        ),
    )
    cutoff = datetime.now(UTC) + timedelta(seconds=1)
    forged = DeliveryEvidence(
        plan.installation,
        plan.response_id,
        plan.destination,
        plan.payload_sha256,
        "sent",
        "native_edge_sent",
        "whatsapp-edge:" + plan.response_id,
        cutoff - timedelta(milliseconds=1),
    )
    assert not binding.core.presented(binding.binding, plan, broker, cutoff)
    assert not binding.core.presented(binding.binding, plan, forged, cutoff)
    confirm_recorded_outputs(connection_factory, publisher, state="ambiguous")
    assert not binding.core.presented(binding.binding, plan, forged, cutoff)
    # A native correction records confirmed sent custody; the generic fields alone never grant it.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.whatsapp_gateway_ack_deliveries SET state='sent',provider_message_id='native-corrected-send',sent_at=clock_timestamp() WHERE tenant_id=%s AND acknowledgement_id=%s",
            (str(principal.tenant_id), reply.reply_id),
        )
    assert binding.core.presented(binding.binding, plan, forged, cutoff)
    assert not binding.core.presented(
        binding.binding, plan, replace(forged, payload_sha256="f" * 64), cutoff
    )
