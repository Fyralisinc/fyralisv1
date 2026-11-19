"""Environment composition for the phase-one WhatsApp gateway core worker."""

from __future__ import annotations

import os
import signal
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Event
from typing import Any

import psycopg

from fyralis.answering import QuestionAnsweringService
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_DLQ_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
)
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.product import ProductQuestionCoordinator


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _positive(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer") from error
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _connect_factory(url: str) -> Callable[[], Any]:
    return lambda: psycopg.connect(url)


def compose_environment_whatsapp_gateway_core_v1() -> tuple[
    WhatsAppGatewayCoreV1, KafkaManualConsumer, KafkaConfirmedPublisher
]:
    tenant_id = _required("FYRALIS_TENANT_ID")
    installation_id = _required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    generation = _positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1)
    protocol = os.environ.get("FYRALIS_KAFKA_SECURITY_PROTOCOL", "SSL")
    allow_plaintext = os.environ.get("FYRALIS_KAFKA_ALLOW_INSECURE_PLAINTEXT", "false") == "true"
    config = KafkaRuntimeConfig(
        bootstrap_servers=_required("FYRALIS_KAFKA_BOOTSTRAP_SERVERS"),
        client_id=f"fyralis-whatsapp-core-{installation_id}",
        security_protocol=protocol,  # type: ignore[arg-type]
        allow_insecure_plaintext=allow_plaintext,
        sasl_mechanism=os.environ.get("FYRALIS_KAFKA_SASL_MECHANISM", "PLAIN"),
        sasl_username=os.environ.get("FYRALIS_KAFKA_SASL_USERNAME") or None,
        ssl_ca_location=os.environ.get("FYRALIS_KAFKA_SSL_CA_LOCATION") or None,
        ssl_certificate_location=os.environ.get("FYRALIS_KAFKA_SSL_CERTIFICATE_LOCATION") or None,
        ssl_key_location=os.environ.get("FYRALIS_KAFKA_SSL_KEY_LOCATION") or None,
        poll_timeout_seconds=1,
    )
    password = os.environ.get("FYRALIS_KAFKA_SASL_PASSWORD") or None
    publisher = KafkaConfirmedPublisher(config, sasl_password=password)
    consumer = KafkaManualConsumer(
        config,
        topics=(WHATSAPP_INBOUND_TOPIC_V1,),
        group_id=f"fyralis-whatsapp-core-{tenant_id}-{installation_id}-v1",
        accepted_stages=("raw",),
        sasl_password=password,
    )
    store = WhatsAppGatewayStoreV1(
        _connect_factory(_required("FYRALIS_DATABASE_URL")), tenant_id=tenant_id
    )
    return (
        WhatsAppGatewayCoreV1(
            store,
            publisher,
            tenant_id=tenant_id,
            installation_id=installation_id,
            installation_generation=generation,
            clock=lambda: datetime.now(UTC),
        ),
        consumer,
        publisher,
    )


def compose_environment_whatsapp_question_gateway_v1(
    answering: QuestionAnsweringService,
) -> tuple[
    WhatsAppGatewayCoreV1,
    KafkaManualConsumer,
    KafkaConfirmedPublisher,
    WhatsAppQuestionWorkerV1,
]:
    """Attach WhatsApp to one existing, fully configured Product Ask runtime."""

    core, consumer, publisher = compose_environment_whatsapp_gateway_core_v1()
    tenant_id = _required("FYRALIS_TENANT_ID")
    principal = PrincipalContext(
        tenant_id=TenantId(tenant_id),
        principal_id=PrincipalId(_required("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID")),
        compartments=frozenset(
            value.strip()
            for value in os.environ.get("FYRALIS_WHATSAPP_ASK_COMPARTMENTS", "").split(",")
            if value.strip()
        ),
        policy_version=_positive("FYRALIS_WHATSAPP_ASK_POLICY_VERSION", 1),
    )
    questions = ProductQuestionCoordinator(answering)
    question_store = WhatsAppQuestionStoreV1(
        _connect_factory(_required("FYRALIS_DATABASE_URL")),
        tenant_id=tenant_id,
        installation_id=_required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
        installation_generation=_positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1),
    )

    def clock() -> datetime:
        return datetime.now(UTC)

    bridge = WhatsAppQuestionBridgeV1(question_store, questions, principal, clock=clock)
    core.question_bridge = bridge
    worker = WhatsAppQuestionWorkerV1(
        question_store,
        questions,
        publisher,
        principal,
        clock=clock,
        owner=(os.environ.get("FYRALIS_WHATSAPP_ASK_WORKER_ID") or None),
    )
    return core, consumer, publisher, worker


def run_whatsapp_gateway_core_v1(
    core: WhatsAppGatewayCoreV1,
    consumer: KafkaManualConsumer,
    publisher: KafkaConfirmedPublisher,
    *,
    question_worker: WhatsAppQuestionWorkerV1 | None = None,
) -> None:
    """Run raw intake and bounded background Ask work in separate loop iterations."""

    publisher.check_ready(topics=(WHATSAPP_ACK_TOPIC_V1, WHATSAPP_DLQ_TOPIC_V1))
    consumer.check_ready()
    stop = Event()

    def requested(*_args: object) -> None:
        stop.set()

    signal.signal(signal.SIGINT, requested)
    signal.signal(signal.SIGTERM, requested)
    try:
        while not stop.is_set():
            delivery = consumer.poll()
            if delivery is not None:
                receipt = core.process(delivery)
                consumer.commit_durable(receipt)
            if question_worker is not None:
                question_worker.run_once(limit=1)
    finally:
        consumer.close()
        publisher.close()


def main() -> None:
    core, consumer, publisher = compose_environment_whatsapp_gateway_core_v1()
    run_whatsapp_gateway_core_v1(core, consumer, publisher)


__all__ = [
    "compose_environment_whatsapp_gateway_core_v1",
    "compose_environment_whatsapp_question_gateway_v1",
    "main",
    "run_whatsapp_gateway_core_v1",
]
