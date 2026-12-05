from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from PIL import Image

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    WhatsAppGatewayReplyV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_media_runtime import (
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.ingestion import (
    MediaFragment,
    MediaInterpretation,
    MediaOccurrence,
    MediaPosition,
    MediaUnitReading,
    MediaUsage,
)
from fyralis.product import ProductQuestionCoordinator
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import SemanticExecutionConfig

NOW = datetime(2026, 11, 20, tzinfo=UTC)


def _png() -> bytes:
    output = BytesIO()
    Image.new("RGB", (8, 8), "white").save(output, format="PNG")
    return output.getvalue()


@pytest.mark.postgres
@pytest.mark.parametrize(
    "mode,caption_style,chat_mode",
    [
        (kind, style, "bot")
        for kind in ("image", "upload", "pdf")
        for style in ("legacy", "plain", "absent", "ask_disabled")
    ]
    + [("voice", "legacy", "bot")]
    + [
        (kind, style, "self-chat")
        for kind in ("image", "upload", "pdf")
        for style in ("plain", "absent")
    ],
)
def test_media_job_recovers_to_authorized_stored_evidence_reply(
    connection_factory: Any, mode: str, caption_style: str, chat_mode: str
) -> None:
    voice = mode == "voice"
    ask_disabled = caption_style == "ask_disabled"
    content = (
        (Path(__file__).parents[1] / "fixtures/whatsapp_media_ask/bounded.pdf").read_bytes()
        if mode == "pdf"
        else _png()
        if mode == "image"
        else (
            Path(__file__).parents[1] / "fixtures/whatsapp_media_ask/audio_document.wav"
        ).read_bytes()
    )
    digest = hashlib.sha256(content).hexdigest()
    event_id = "9" * 64
    tenant = "tenant-whatsapp-media"
    message = WhatsAppGatewayInboundV1(
        event_id=event_id,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-media-1",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode=chat_mode,
        from_me=chat_mode == "self-chat",
        paired_account_digest="a" * 64,
        sender_identity_digest=("a" if chat_mode == "self-chat" else "b") * 64,
        received_at=NOW,
        message_kind="audio" if voice else "file",
        voice_note=voice,
        caption=(
            None
            if voice or caption_style in {"absent", "ask_disabled"}
            else ("@ask-fyralis " if caption_style == "legacy" else "")
            + "What value is stored in the attachment?"
        ),
        media=WhatsAppGatewayMediaV1(
            object_key=(f"whatsapp/v1/{tenant}/company-whatsapp/generation-1/{event_id}/{digest}"),
            sha256=digest,
            byte_count=len(content),
            mime_type="application/pdf"
            if mode == "pdf"
            else "image/png"
            if mode == "image"
            else "audio/wav",
            file_name="source.png",
        ),
    )
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=1,
        message=message.model_dump_json().encode(),
    )
    gateway = WhatsAppGatewayStoreV1(connection_factory, tenant_id=tenant)
    assert gateway.prepare(message, delivery) == (None, False)
    principal = PrincipalContext(
        tenant_id=TenantId(tenant),
        principal_id=PrincipalId("media-reader"),
        compartments=frozenset(),
        policy_version=1,
    )
    jobs = WhatsAppMediaJobStoreV1(
        connection_factory,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        generation=1,
    )
    WhatsAppMediaBridgeV1(jobs, principal).accept(message, delivery)

    class Objects:
        def __init__(self) -> None:
            self.reads = 0

        def read_verified(self, _message: WhatsAppGatewayInboundV1) -> bytes:
            self.reads += 1
            return content

    class Reader:
        def __init__(self) -> None:
            self.calls = 0

        def read(self, occurrence: MediaOccurrence, original: bytes) -> MediaInterpretation:
            self.calls += 1
            assert original == content
            return MediaInterpretation(
                occurrence_digest=occurrence.digest,
                profile_digest="c" * 64,
                processor="scripted-provider-free-image-reader",
                usage=MediaUsage(
                    request_id="scripted-1",
                    model="scripted",
                    reported_model="scripted",
                    input_tokens=0,
                    output_tokens=0,
                    audio_seconds=0,
                    image_count=1,
                    pdf_pages=0,
                ),
                units=tuple(
                    MediaUnitReading(
                        position=MediaPosition(kind="page", page=page)
                        if mode == "pdf"
                        else MediaPosition(kind="whole"),
                        coverage="complete",
                        limitations=(),
                        fragments=(
                            MediaFragment(
                                kind="text",
                                text=(
                                    "Where should my immediate focus be?"
                                    if voice
                                    else "Stored invoice 41"
                                ),
                            ),
                        ),
                    )
                    for page in range(1, occurrence.inspection.unit_count + 1)
                ),
            )

    class Publisher:
        def __init__(self) -> None:
            self.outputs: list[Any] = []

        def publish_output_confirmed(self, output: Any, *, partition_key: str | None = None) -> Any:
            self.outputs.append((output, partition_key))
            return NormalizationPublishReceiptV1(
                stream_name=output.stream_name,
                partition=0,
                offset=len(self.outputs),
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=output.message_key,
                message_digest=hashlib.sha256(output.payload).hexdigest(),
            )

    objects, reader, publisher = Objects(), Reader(), Publisher()

    class FrozenAnswering:
        def __init__(self) -> None:
            self.product_requests = PostgresProductRequests(connection_factory)
            self.product_config = SemanticExecutionConfig(
                provider_id="provider-free-media-ask", model_version="scripted-v1"
            )

        def freeze_product_request(self, request: Any) -> RetrievalSnapshot:
            return RetrievalSnapshot(
                scope_id=RunId(str(request.question_run_id)),
                frozen_at=NOW,
                evidence_cutoff_sequence=10_000,
                semantic_cutoff_version=0,
                object_cutoff_version=0,
                binding_cutoff_sequence=0,
                access_policy_version=request.principal.policy_version,
                access_scope_digest="a" * 64,
                candidate_backend_omission="provider-free fixture",
            )

    class ScriptedQuestions:
        def __init__(self) -> None:
            self.coordinator = ProductQuestionCoordinator(cast(Any, FrozenAnswering()))
            self.submissions = 0
            self.completed = False

        def request(self, *args: Any, **kwargs: Any) -> Any:
            return self.coordinator.request(*args, **kwargs)

        def submit(self, *args: Any, **kwargs: Any) -> Any:
            self.submissions += 1
            result = self.coordinator.submit(*args, **kwargs)
            if not ask_disabled and self.submissions == 1:
                raise RuntimeError("crash after durable submission")
            return result

        def run(self, principal: Any, request_id: str) -> None:
            self.completed = True

        def read(self, principal: Any, request_id: str) -> dict[str, str]:
            return {"status": "completed" if self.completed else "pending"}

        def answer(self, principal: Any, row: Any) -> Any:
            return SimpleNamespace(
                rendered_text="The stored attachment says invoice 41.",
                answer_origin="synthesis",
            )

    questions = ScriptedQuestions()

    def worker() -> WhatsAppMediaWorkerV1:
        return WhatsAppMediaWorkerV1(
            jobs,
            cast(Any, objects),
            InMemoryRawObjectStore(),
            cast(Any, reader),
            EvidenceLedger(connection_factory),
            cast(Any, publisher),
            principal,
            lambda: NOW,
            questions=None if ask_disabled else cast(Any, questions),
            max_visual_calls=1,
        )

    assert worker().run_once()  # received -> captured
    assert worker().run_once()  # captured -> interpreted, one reserved call
    assert reader.calls == 1
    if voice:
        with pytest.raises(RuntimeError, match="crash after durable submission"):
            worker().run_once()
    assert worker().run_once()  # restart: persisted interpretation -> Evidence or Ask
    if not voice:
        if not ask_disabled:
            with pytest.raises(RuntimeError, match="crash after durable submission"):
                worker().run_once()
        assert worker().run_once()  # authorized reread -> Ask or stored-reading reply
    assert reader.calls == 1
    if not ask_disabled:
        assert worker().run_once()  # scripted Ask release -> final reply outbox
    assert worker().run_once()  # exact existing final-reply outbox -> control publication
    assert reader.calls == 1 and len(publisher.outputs) == 1
    WhatsAppMediaBridgeV1(jobs, principal).accept(
        message, delivery
    )  # exact duplicate after completion
    changed = message.model_copy(update={"caption": "different request"})
    with pytest.raises(ValueError, match="duplicate differs"):
        WhatsAppMediaBridgeV1(jobs, principal).accept(
            changed, delivery.model_copy(update={"message": changed.model_dump_json().encode()})
        )
    if ask_disabled:
        import json

        payload = json.loads(publisher.outputs[0][0].payload)
        assert payload["schema_version"] == "whatsapp-gateway-media-reply-v1"
        assert "Stored invoice 41" in payload["reply_text"]
        assert questions.submissions == 0
        return
    reply = WhatsAppGatewayReplyV1.model_validate_json(publisher.outputs[0][0].payload)
    assert reply.reply_text == "The stored attachment says invoice 41."
    assert questions.submissions == 2
    assert worker().run_once() is False

    with connection_factory() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
        row = connection.execute(
            """SELECT state,interpretation_digest,interpretation_profile_digest,usage_json,
              evidence_ids,provider_usage_may_have_occurred,product_ask_request_id
              FROM connector_runtime.whatsapp_media_jobs WHERE tenant_id=%s AND event_id=%s""",
            (tenant, event_id),
        ).fetchone()
    assert row is not None
    assert row[0] == "reply_published" and row[1] and row[2] == "c" * 64
    assert row[3]["model"] == "scripted"
    assert len(row[4]) == (0 if voice else 2 if mode == "pdf" else 1)
    assert row[5] is (mode in {"image", "pdf"})
    assert row[6] == "whatsapp-ask:" + event_id
    stored_ids = tuple(EvidenceId(value) for value in row[4])
    evidence = EvidenceLedger(connection_factory)
    assert all(
        evidence.get(TenantId(tenant), evidence_id, principal) is not None
        for evidence_id in stored_ids
    )
    with connection_factory() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
        ask_rows = connection.execute(
            """SELECT question_request FROM semantic_runs.product_ask_requests
            WHERE tenant_id=%s AND request_id=%s""",
            (tenant, "whatsapp-ask:" + event_id),
        ).fetchall()
    assert len(ask_rows) == 1
    assert tuple(ask_rows[0][0].get("context_evidence_ids", ())) == tuple(map(str, stored_ids))
    if not voice and caption_style == "absent":
        assert "Summarize the attached media" in ask_rows[0][0]["question"]
    if not voice and caption_style == "plain":
        assert ask_rows[0][0]["question"] == "What value is stored in the attachment?"
    # Both independently developed mode families share the convergence migration.
    # Reapply it over a completed real job and preserve every durable field.
    convergence = Path(
        "migrations/connector_runtime/063_whatsapp_combined_media_modes.sql"
    ).read_text()
    with connection_factory() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
        before = connection.execute(
            "SELECT to_jsonb(job) FROM connector_runtime.whatsapp_media_jobs job WHERE tenant_id=%s AND event_id=%s",
            (tenant, event_id),
        ).fetchone()
        for _ in range(2):
            connection.execute(convergence)
            assert (
                connection.execute(
                    "SELECT to_jsonb(job) FROM connector_runtime.whatsapp_media_jobs job WHERE tenant_id=%s AND event_id=%s",
                    (tenant, event_id),
                ).fetchone()
                == before
            )
    if voice:
        migration = Path(
            "migrations/connector_runtime/061_whatsapp_voice_questions.sql"
        ).read_text()
        with connection_factory() as connection:
            connection.execute(migration)
            connection.execute(migration)
        assert ask_rows[0][0]["question"] == "Where should my immediate focus be?"
        return
    if mode == "upload":
        return  # local speech spends no visual allowance
    grant_id = hashlib.sha256(b"test-media-allowance-grant").hexdigest()
    assert jobs.grant_visual_calls(grant_id=grant_id, increment=2) == (1, 3)
    assert jobs.grant_visual_calls(grant_id=grant_id, increment=2) == (1, 3)
    with pytest.raises(ValueError, match="replay differs"):
        jobs.grant_visual_calls(grant_id=grant_id, increment=1)
    with connection_factory() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
        allowance = connection.execute(
            """SELECT maximum_visual_calls,reserved_visual_calls
            FROM connector_runtime.whatsapp_media_allowances
            WHERE tenant_id=%s AND installation_id=%s AND installation_generation=1""",
            (tenant, "company-whatsapp"),
        ).fetchone()
    assert allowance == (3, 1)


@pytest.mark.postgres
@pytest.mark.parametrize("kind", ("video", "preflight"))
def test_pre_evidence_failure_publishes_and_does_not_starve_next_job(connection_factory, kind):
    from psycopg.errors import CheckViolation

    from fyralis.providers.codex_media import CodexMediaUnsupportedInput
    from tests.app.test_whatsapp_media_ask_provider_free import Publisher
    from tests.app.test_whatsapp_media_runtime import inbound

    content = _png()
    message = inbound(content, kind="video" if kind == "video" else "file")
    principal = PrincipalContext(
        tenant_id=TenantId(message.tenant_id), principal_id=PrincipalId("reader"), policy_version=1
    )
    jobs = WhatsAppMediaJobStoreV1(
        connection_factory,
        tenant_id=message.tenant_id,
        installation_id=message.installation_id,
        generation=1,
    )
    gateway = WhatsAppGatewayStoreV1(connection_factory, tenant_id=message.tenant_id)

    def admit(item):
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=1,
            message=item.model_dump_json().encode(),
        )
        gateway.prepare(item, delivery)
        WhatsAppMediaBridgeV1(jobs, principal).accept(item, delivery)

    admit(message)

    class Objects:
        def read_verified(self, _message):
            return content

    class Reader:
        calls = 0

        def read(self, *_args):
            self.calls += 1
            raise CodexMediaUnsupportedInput("model preflight rejected")

    reader, publisher = Reader(), Publisher()

    def corrected_read(occurrence, _content):
        return MediaInterpretation(
            occurrence_digest=occurrence.digest,
            profile_digest="d" * 64,
            processor="scripted-correction",
            usage=MediaUsage(
                request_id="corrected",
                model="scripted",
                reported_model="scripted",
                input_tokens=0,
                output_tokens=0,
                audio_seconds=0,
                image_count=1,
                pdf_pages=0,
            ),
            units=(
                MediaUnitReading(
                    position=MediaPosition(kind="whole"),
                    coverage="complete",
                    limitations=(),
                    fragments=(MediaFragment(kind="text", text="Corrected image shows 37 units."),),
                ),
            ),
        )

    def worker():
        return WhatsAppMediaWorkerV1(
            jobs,
            Objects(),
            InMemoryRawObjectStore(),
            reader,
            EvidenceLedger(connection_factory),
            publisher,
            principal,
            lambda: NOW,
            max_visual_calls=2,
        )

    assert worker().run_once()
    if kind == "preflight":
        assert worker().run_once()
    assert worker().run_once()  # terminal failure -> durable published failure receipt
    assert worker().run_once() is False
    assert len(publisher.outputs) == 1 and reader.calls == (1 if kind == "preflight" else 0)
    from fyralis.app.whatsapp_media import WhatsAppGatewayMediaReplyV1

    output = publisher.outputs[0][0]
    reply = WhatsAppGatewayMediaReplyV1.model_validate_json(output.payload)
    receipt = NormalizationPublishReceiptV1(
        stream_name=output.stream_name,
        partition=0,
        offset=1,
        kind=output.kind,
        message_key=output.message_key,
        message_digest=hashlib.sha256(output.payload).hexdigest(),
    )
    jobs.published(reply, receipt)  # repeated durable acknowledgement is idempotent
    with connection_factory() as c:
        c.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (message.tenant_id,))
        row = c.execute(
            "SELECT state,evidence_ids,reply_offset FROM connector_runtime.whatsapp_media_jobs WHERE event_id=%s",
            (message.event_id,),
        ).fetchone()
        assert row[0] == "terminal_reply_published" and row[1] == [] and row[2] is not None
        migration = Path(
            "migrations/connector_runtime/062_whatsapp_terminal_reply_receipts.sql"
        ).read_text()
        c.execute(migration)
        c.execute(migration)
    with pytest.raises(CheckViolation), connection_factory() as c:
        c.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (message.tenant_id,))
        c.execute(
            "UPDATE connector_runtime.whatsapp_media_jobs SET state='reply_published' WHERE event_id=%s",
            (message.event_id,),
        )
    # Explicitly corrected new event completes ordinary media capture/publication/reply natively.
    corrected = message.model_copy(
        update={"event_id": "c" * 64, "provider_message_id": "corrected", "message_kind": "file"}
    )
    corrected = corrected.model_copy(
        update={
            "media": corrected.media.model_copy(
                update={
                    "object_key": corrected.media.object_key.replace(
                        message.event_id, corrected.event_id
                    )
                }
            )
        }
    )
    reader.read = corrected_read
    admit(corrected)
    for _ in range(5):
        assert worker().run_once()
    assert worker().run_once() is False
    assert len(publisher.outputs) == 2
    assert "37 units" in publisher.outputs[-1][0].payload.decode()
    with connection_factory() as c:
        c.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (message.tenant_id,))
        assert (
            c.execute(
                "SELECT state FROM connector_runtime.whatsapp_media_jobs WHERE event_id=%s",
                (corrected.event_id,),
            ).fetchone()[0]
            == "reply_published"
        )
