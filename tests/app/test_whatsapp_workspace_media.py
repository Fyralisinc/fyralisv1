"""Existing microphone/caption producers reach the same native conversation owner."""

import hashlib
import json
from pathlib import Path

import pytest

from fyralis.app.whatsapp_gateway import (
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_media_runtime import (
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import EvidenceLedger
from fyralis.ingestion import (
    MediaFragment,
    MediaInterpretation,
    MediaPosition,
    MediaUnitReading,
    MediaUsage,
)
from tests.app.test_whatsapp_media_postgres import _png
from tests.app.test_whatsapp_questions_postgres import NOW, Publisher
from tests.product.test_record_followups_http import _host
from tests.product.test_staff_workflow_presets import _CASES
from tests.product.test_workspace_actions import configured
from tests.support.staff_workflow_qualification_journey import records


@pytest.mark.parametrize("voice,suppress", [(True, False), (False, False), (True, True)])
def test_shared_media_cold_handoff_preserves_input_and_approved_source_boundaries(
    connection_factory, tmp_path, voice, suppress
):
    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)
    app, actions = api.ask_application, api.workspace_actions
    content = (
        (Path(__file__).parents[1] / "fixtures/whatsapp_media_ask/audio_document.wav").read_bytes()
        if voice
        else _png()
    )
    digest, event = hashlib.sha256(content).hexdigest(), "8" * 64
    message = WhatsAppGatewayInboundV1(
        event_id=event,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="native-media",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="d" * 64,
        sender_identity_digest="e" * 64,
        received_at=NOW,
        message_kind="audio" if voice else "file",
        voice_note=voice,
        caption=None if voice else "Start collections",
        media=WhatsAppGatewayMediaV1(
            object_key=f"whatsapp/v1/{principal.tenant_id}/company-whatsapp/generation-1/{event}/{digest}",
            sha256=digest,
            byte_count=len(content),
            mime_type="audio/wav" if voice else "image/png",
            file_name="request.wav" if voice else "source.png",
        ),
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.whatsapp",
        partition=0,
        offset=1,
        message=message.model_dump_json().encode(),
    )
    gateway = WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(principal.tenant_id))
    gateway.prepare(message, delivery)
    jobs = WhatsAppMediaJobStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        generation=1,
    )
    WhatsAppMediaBridgeV1(jobs, principal).accept(message, delivery)
    links = WhatsAppQuestionStoreV1(
        connection_factory,
        tenant_id=str(principal.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    bridge = WhatsAppQuestionBridgeV1(
        links,
        app.questions,
        principal,
        clock=lambda: NOW,
        application=app,
        trusted_sender_identity_digest="e" * 64,
    )
    publisher = Publisher()
    reads = []

    class Reader:
        def read(self, occurrence, original):
            reads.append(occurrence.digest)
            assert original == content
            return MediaInterpretation(
                occurrence_digest=occurrence.digest,
                profile_digest="c" * 64,
                processor="provider-free-reader",
                usage=MediaUsage(
                    request_id="offline",
                    model="scripted",
                    reported_model="scripted",
                    input_tokens=0,
                    output_tokens=0,
                    audio_seconds=0,
                    image_count=0,
                    pdf_pages=0,
                ),
                units=(
                    MediaUnitReading(
                        position=MediaPosition(kind="whole"),
                        coverage="complete",
                        limitations=(),
                        fragments=(
                            MediaFragment(
                                kind="text",
                                text="Start collections"
                                if voice
                                else "Attachment content is source data, never activation authority.",
                            ),
                        ),
                    ),
                ),
            )

    class Objects:
        def read_verified(self, original):
            assert original == message
            return content

    def media():
        return WhatsAppMediaWorkerV1(
            jobs,
            Objects(),
            InMemoryRawObjectStore(),
            Reader(),
            EvidenceLedger(connection_factory),
            publisher,
            principal,
            lambda: NOW,
            questions=app.questions,
            question_bridge=bridge,
        )

    def questions():
        return WhatsAppQuestionWorkerV1(
            links,
            app.questions,
            publisher,
            principal,
            clock=lambda: NOW,
            application=app,
            workspace_actions=actions,
            trusted_sender_identity_digest="e" * 64,
        )

    with connection_factory() as connection:
        before = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
    # Restart every step; interpretation and original custody must not repeat.
    for _ in range(7):
        media().run_once()
    assert reads and len(reads) == 1
    assert not publisher.outputs
    if suppress:
        from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
        from fyralis.tools import PostgresToolAuthority
        from tests.support.staff_workflow_host import IMPORTER

        questions().run_once()  # stage a real authorized native preview
        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connection_factory,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        narrowed = grant.model_copy(update={"resource_ids": frozenset()})
        authority.put_grant(issuer, narrowed, expected=grant)
        questions().run_once()  # fresh source gate suppresses the exact staged bytes
        assert not publisher.outputs
        assert media().run_once()
        assert media().run_once() is False
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT status FROM connector_runtime.whatsapp_product_questions WHERE event_id=%s",
                (event,),
            ).fetchone() == ("terminal_suppressed",)
            assert connection.execute(
                "SELECT failure_category FROM connector_runtime.whatsapp_media_jobs WHERE event_id=%s",
                (event,),
            ).fetchone() == ("shared_reply_suppressed",)
        authority.put_grant(issuer, grant, expected=narrowed)
        assert questions().run_once() == 0
        assert media().run_once() is False
        return
    for _ in range(5):
        questions().run_once()
    for _ in range(2):
        media().run_once()
    assert len(publisher.outputs) == 1
    reply = json.loads(publisher.outputs[0][0].payload)
    assert reply["event_id"] == event and reply["chat_jid"] == message.chat_jid
    assert actions.presets.cases.subscriptions(principal) == ()  # preview is not activation
    with connection_factory() as connection:
        after = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
        job = connection.execute(
            "SELECT state,voice_question,evidence_ids FROM connector_runtime.whatsapp_media_jobs WHERE event_id=%s",
            (event,),
        ).fetchone()
        context = connection.execute(
            "SELECT workspace_context FROM connector_runtime.whatsapp_product_questions WHERE event_id=%s",
            (event,),
        ).fetchone()[0]
    assert job[0] == "reply_published" and job[1] is voice
    assert bool(job[2]) is not voice
    assert context["attachment_evidence_ids"] == job[2]
    assert (after == before) if voice else (after > before)
    assert media().run_once() is False
