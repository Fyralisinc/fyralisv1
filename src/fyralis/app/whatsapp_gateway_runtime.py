"""Environment composition for the phase-one WhatsApp gateway core worker."""

from __future__ import annotations

import os
import re
import signal
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from typing import Any, Literal

import psycopg

from fyralis.answering import QuestionAnsweringService
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.media_reading import CliMediaReader
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_DLQ_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_intake_review import WhatsAppIntakeReviewApi, WhatsAppTextReportProfile
from fyralis.app.whatsapp_media_runtime import (
    S3WhatsAppObjectReaderV1,
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.connectors import (
    Boto3AwsSdkV1,
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.product import ProductQuestionCoordinator
from fyralis.providers import CodexCliConfig, CodexMediaTransport, LocalSpeechTransport
from fyralis.app.release_profile import WHATSAPP_INTAKE_ONLY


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


def _intake_senders() -> frozenset[str] | None:
    default = "true" if WHATSAPP_INTAKE_ONLY else "false"
    intake_only = os.environ.get("FYRALIS_WHATSAPP_INTAKE_ONLY", default).strip().lower()
    if intake_only == "false":
        if WHATSAPP_INTAKE_ONLY:
            raise ValueError("This release requires intake-only WhatsApp")
        return None
    if (
        intake_only != "true"
        or os.environ.get("FYRALIS_WHATSAPP_MODE", "").strip() != "bot"
        or os.environ.get("FYRALIS_WHATSAPP_ASK_ENABLED", "false").strip().lower() != "false"
        or os.environ.get("FYRALIS_WHATSAPP_MEDIA_ENABLED") != "true"
    ):
        raise ValueError("Intake-only WhatsApp requires bot admission, media, and Ask disabled")
    allowed = frozenset(
        filter(
            None,
            (
                re.sub(r"[^0-9]", "", item)
                for item in _required("FYRALIS_WHATSAPP_ALLOWED_USERS").split(",")
            ),
        )
    )
    if not allowed:
        raise ValueError("Intake-only WhatsApp requires at least one allowed sender")
    return allowed


def _intake_reviewers() -> frozenset[str]:
    audience = frozenset(
        filter(
            None, (value.strip() for value in _required("FYRALIS_WHATSAPP_REVIEWERS").split(","))
        )
    )
    if not audience:
        raise ValueError("Intake-only WhatsApp requires a reviewer roster")
    return audience


def _intake_audience(reviewers: frozenset[str]) -> frozenset[str]:
    readers = os.environ.get("FYRALIS_WHATSAPP_READERS", "").split(",")
    return reviewers | frozenset(filter(None, (value.strip() for value in readers)))


def whatsapp_tenant_connection_factory(url: str, tenant_id: str) -> Callable[[], Any]:
    def connect() -> Any:
        connection = psycopg.connect(url)
        try:
            bind_tenant_session(connection, tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    return connect


def compose_environment_whatsapp_gateway_core_v1() -> tuple[
    WhatsAppGatewayCoreV1, KafkaManualConsumer, KafkaConfirmedPublisher
]:
    tenant_id = _required("FYRALIS_TENANT_ID")
    installation_id = _required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    generation = _positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1)
    intake_senders = _intake_senders()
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
        whatsapp_tenant_connection_factory(_required("FYRALIS_DATABASE_URL"), tenant_id),
        tenant_id=tenant_id,
    )
    return (
        WhatsAppGatewayCoreV1(
            store,
            publisher,
            tenant_id=tenant_id,
            installation_id=installation_id,
            installation_generation=generation,
            clock=lambda: datetime.now(UTC),
            intake_allowed_senders=intake_senders,
        ),
        consumer,
        publisher,
    )


def compose_environment_whatsapp_question_gateway_v1(
    answering: QuestionAnsweringService,
    *,
    application: Any = None,
    workspace_actions: Any = None,
) -> tuple[
    WhatsAppGatewayCoreV1,
    KafkaManualConsumer,
    KafkaConfirmedPublisher,
    WhatsAppQuestionWorkerV1,
]:
    """Attach WhatsApp to one existing, fully configured Product Ask runtime."""

    if application is not None and application.answering is not answering:
        raise ValueError("WhatsApp and shared Ask must use the exact configured answering owner")
    if application is not None and os.environ.get("FYRALIS_WHATSAPP_MODE") == "bot":
        sender_digest = _required("FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST")
        if re.fullmatch(r"[a-f0-9]{64}", sender_digest) is None:
            raise ValueError("WhatsApp workspace sender digest must be an exact identity digest")
    core, consumer, publisher = compose_environment_whatsapp_gateway_core_v1()
    if core.intake_allowed_senders is not None:
        raise ValueError("Intake-only WhatsApp cannot attach Product Ask")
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
    if workspace_actions is None and application is not None:
        workspace_actions = application.workspace_actions
    if application is not None:
        from fyralis.app.gateway_runtime import bind_whatsapp_application

        application = bind_whatsapp_application(
            application,
            principal,
            installation_id=_required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
            installation_generation=_positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1),
            workspace_actions=workspace_actions,
            sender_reference=os.environ.get(
                "FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST", "self-chat-pairing"
            ),
        )
        workspace_actions = application.workspace_actions
    questions = (
        application.questions if application is not None else ProductQuestionCoordinator(answering)
    )
    question_store = WhatsAppQuestionStoreV1(
        whatsapp_tenant_connection_factory(_required("FYRALIS_DATABASE_URL"), tenant_id),
        tenant_id=tenant_id,
        installation_id=_required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
        installation_generation=_positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1),
    )

    def clock() -> datetime:
        return datetime.now(UTC)

    if application is not None:
        application.bind_delivery(question_store, publisher)

    bridge = WhatsAppQuestionBridgeV1(
        question_store,
        questions,
        principal,
        clock=clock,
        application=application,
        trusted_sender_identity_digest=os.environ.get("FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST"),
    )
    core.question_bridge = bridge
    worker = WhatsAppQuestionWorkerV1(
        question_store,
        questions,
        publisher,
        principal,
        clock=clock,
        owner=(os.environ.get("FYRALIS_WHATSAPP_ASK_WORKER_ID") or None),
        application=application,
        workspace_actions=workspace_actions,
        trusted_sender_identity_digest=os.environ.get("FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST"),
        delivery=application,
    )
    return core, consumer, publisher, worker


def attach_environment_whatsapp_media_v1(
    core: WhatsAppGatewayCoreV1,
    publisher: KafkaConfirmedPublisher,
    *,
    questions: ProductQuestionCoordinator | None = None,
) -> WhatsAppMediaWorkerV1 | None:
    """Attach media when enabled and optionally bind it to the same Product Ask authority."""

    if os.environ.get("FYRALIS_WHATSAPP_MEDIA_ENABLED", "false") != "true":
        return None
    tenant_id = _required("FYRALIS_TENANT_ID")
    installation_id = _required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    generation = _positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1)
    database_url = _required("FYRALIS_DATABASE_URL")
    intake_audience = (
        _intake_audience(_intake_reviewers()) if core.intake_allowed_senders is not None else None
    )
    principal = PrincipalContext(
        tenant_id=TenantId(tenant_id),
        principal_id=PrincipalId(_required("FYRALIS_WHATSAPP_MEDIA_PRINCIPAL_ID")),
        compartments=frozenset(
            value.strip()
            for value in os.environ.get("FYRALIS_WHATSAPP_MEDIA_COMPARTMENTS", "").split(",")
            if value.strip()
        ),
        policy_version=_positive("FYRALIS_WHATSAPP_MEDIA_POLICY_VERSION", 1),
    )
    if questions is not None:
        ask_principal = PrincipalContext(
            tenant_id=TenantId(tenant_id),
            principal_id=PrincipalId(_required("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID")),
            compartments=frozenset(
                value.strip()
                for value in os.environ.get("FYRALIS_WHATSAPP_ASK_COMPARTMENTS", "").split(",")
                if value.strip()
            ),
            policy_version=_positive("FYRALIS_WHATSAPP_ASK_POLICY_VERSION", 1),
        )
        if ask_principal != principal:
            raise ValueError("WhatsApp media-backed Ask requires one exact shared principal")
    objects, raw_config = _whatsapp_s3_objects()
    raw_objects = S3RawObjectStore(raw_config, client=objects.client)
    store = WhatsAppMediaJobStoreV1(
        whatsapp_tenant_connection_factory(database_url, tenant_id),
        tenant_id=tenant_id,
        installation_id=installation_id,
        generation=generation,
        intake_audience=intake_audience,
    )
    core.media_bridge = WhatsAppMediaBridgeV1(store, principal)
    return WhatsAppMediaWorkerV1(
        store,
        objects,
        raw_objects,
        CliMediaReader(
            transport=CodexMediaTransport(
                CodexCliConfig(
                    model=_required("FYRALIS_WHATSAPP_MEDIA_MODEL"),
                    reasoning_effort=_required("FYRALIS_WHATSAPP_MEDIA_REASONING_EFFORT"),
                    timeout_seconds=float(_required("FYRALIS_WHATSAPP_MEDIA_TIMEOUT_SECONDS")),
                    executable=_required("CODEX_CLI_PATH"),
                )
            ),
            speech=LocalSpeechTransport(
                directory=Path(_required("FYRALIS_WHATSAPP_MEDIA_SPEECH_MODEL_PATH"))
            ),
        ),
        EvidenceLedger(whatsapp_tenant_connection_factory(database_url, tenant_id)),
        publisher,
        principal,
        lambda: datetime.now(UTC),
        questions=questions,
        question_bridge=core.question_bridge
        if getattr(core.question_bridge, "application", None) is not None
        else None,
        intake_audience=intake_audience,
        owner=os.environ.get("FYRALIS_WHATSAPP_MEDIA_WORKER_ID", "whatsapp-media-worker"),
        max_visual_calls=_positive("FYRALIS_WHATSAPP_MEDIA_MAX_VISUAL_CALLS", 0),
    )


def _whatsapp_s3_objects() -> tuple[S3WhatsAppObjectReaderV1, S3RawObjectStoreConfig]:
    from fyralis.connectors import create_s3_client

    bucket = _required("FYRALIS_WHATSAPP_S3_BUCKET")
    endpoint = os.environ.get("FYRALIS_WHATSAPP_S3_ENDPOINT") or None
    region = os.environ.get("FYRALIS_WHATSAPP_S3_REGION", "us-east-1")
    style: Literal["path", "auto"] = (
        "path"
        if os.environ.get("FYRALIS_WHATSAPP_S3_FORCE_PATH_STYLE", "true") == "true"
        else "auto"
    )
    raw_config = S3RawObjectStoreConfig(
        bucket=bucket,
        endpoint_url=endpoint,
        allow_insecure_http=os.environ.get("FYRALIS_WHATSAPP_S3_ALLOW_INSECURE_HTTP") == "true",
        region=region,
        addressing_style=style,
        retention_class="whatsapp-media",
    )
    client = create_s3_client(raw_config, sdk_defaults=True)
    return S3WhatsAppObjectReaderV1(client, bucket=bucket), raw_config


def compose_environment_whatsapp_intake_review_v1(
    tenant_id: str,
    resolve_invoice: Callable[[PrincipalContext, str], bool],
    *,
    text_report_profile: WhatsAppTextReportProfile | None = None,
    text_only: bool = False,
) -> WhatsAppIntakeReviewApi:
    if tenant_id != _required("FYRALIS_TENANT_ID") or _intake_senders() is None:
        raise ValueError("The review API requires an intake-only installation in the same tenant")
    reviewers = _intake_reviewers()
    connect = whatsapp_tenant_connection_factory(_required("FYRALIS_DATABASE_URL"), tenant_id)
    store = WhatsAppMediaJobStoreV1(
        connect,
        tenant_id=tenant_id,
        installation_id=_required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
        generation=_positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", 1),
        intake_audience=_intake_audience(reviewers),
    )
    objects = None if text_only else _whatsapp_s3_objects()[0]
    return WhatsAppIntakeReviewApi(
        store,
        EvidenceLedger(connect),
        objects,
        reviewers,
        resolve_invoice,
        text_report_profile=text_report_profile,
    )


def run_whatsapp_gateway_core_v1(
    core: WhatsAppGatewayCoreV1,
    consumer: KafkaManualConsumer,
    publisher: KafkaConfirmedPublisher,
    *,
    question_worker: WhatsAppQuestionWorkerV1 | None = None,
    media_worker: WhatsAppMediaWorkerV1 | None = None,
    outcome_worker: Any = None,
) -> None:
    """Run raw intake and bounded background Ask work in separate loop iterations."""

    topics: tuple[str, ...] = (WHATSAPP_DLQ_TOPIC_V1,)
    if core.intake_allowed_senders is None:
        topics += (WHATSAPP_ACK_TOPIC_V1,)
    publisher.check_ready(topics=topics)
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
            if outcome_worker is not None:
                outcome_worker.run_once(limit=1)
            if media_worker is not None:
                media_worker.run_once()
    finally:
        consumer.close()
        publisher.close()


def main() -> None:
    core, consumer, publisher = compose_environment_whatsapp_gateway_core_v1()
    media_worker = attach_environment_whatsapp_media_v1(core, publisher)
    run_whatsapp_gateway_core_v1(core, consumer, publisher, media_worker=media_worker)


__all__ = [
    "attach_environment_whatsapp_media_v1",
    "compose_environment_whatsapp_gateway_core_v1",
    "compose_environment_whatsapp_intake_review_v1",
    "compose_environment_whatsapp_question_gateway_v1",
    "main",
    "run_whatsapp_gateway_core_v1",
]
