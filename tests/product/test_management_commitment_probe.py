"""Probe forwarding, source custody and signed Ask on the installed intake profile."""

import asyncio
import hashlib
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.media_reading import CliMediaReader
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_intake_review import WhatsAppIntakeReviewApi
from fyralis.app.whatsapp_media_runtime import (
    WhatsAppMediaBridgeV1,
    WhatsAppMediaJobStoreV1,
    WhatsAppMediaWorkerV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.foundation import PrincipalContext, PrincipalId
from fyralis.providers.ask_turn import AskTurnIntent
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from tests.support.analytics_host import mount, signed_analytics_session

PLUGIN = "management-commitment-live"
NOW = datetime(2026, 12, 2, 10, tzinfo=UTC)
PREVIEW = (
    "From the forwarded meeting note you just received, summarize the explicit commitments "
    "with owner, action, due date, follow-up and independent proof of completion. Keep tentative "
    "ideas separate. Give me a review preview; leave assignment and sending for later."
)
VOICE_PREFIX = (
    "This is a machine transcript of a forwarded voice message. Summarize the explicit "
    "commitments with owner, action, due date and proof needed. Identify tentative items "
    "separately. Give me a review preview.\n\n"
)
CLAIM = (
    "Maya now says it is done. The signed supplier register and the dated upload receipt are "
    "still missing. What can we verify, and what should I follow up on?"
)
INPUT_DIR = "FYRALIS_COMMITMENT_PROBE_INPUT"


class FixtureModel:
    def interpret_ask_turn(self, *, message, context):
        return AskTurnIntent(route="answer")

    def deliberate(self, request):
        message = request.question_user_message or request.context.trigger.question or ""
        if not any(token in message for token in (PREVIEW, VOICE_PREFIX, CLAIM)):
            text = "I have the meeting note."
        elif CLAIM in message:
            text = (
                "Maya reported completion. Obtain the signed supplier register and upload receipt."
            )
        else:
            text = (
                "Maya committed to uploading the signed supplier register by Friday, December 4. "
                "Follow up then for the dated upload receipt. Liam suggested a price-list review."
            )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    message_interpretation=(
                        MessageInterpretation()
                        if request.question_user_message is not None
                        else None
                    ),
                    segments=(AnswerSegment(text=text, factual=False),),
                    coverage_statement="Synthetic meeting source only.",
                ),
            )
        )

    next = deliberate


def _intake(installation, reads, voice, note, capture, receipt_dir, *, return_review=False):
    tenant = installation.issuer.tenant_id
    name = "commitment-intake"
    audience = frozenset({str(installation.issuer.principal_id)})
    worker_principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("commitment-media-worker"),
        policy_version=1,
    )
    jobs = WhatsAppMediaJobStoreV1(
        reads,
        tenant_id=str(tenant),
        installation_id=name,
        generation=1,
        intake_audience=audience,
    )
    voice_id = "1" * 64
    digest = hashlib.sha256(voice).hexdigest()
    common = dict(
        tenant_id=str(tenant),
        installation_id=name,
        installation_generation=1,
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="a" * 64,
        sender_identity_digest="b" * 64,
        received_at=NOW,
    )
    audio = WhatsAppGatewayInboundV1(
        **common,
        event_id=voice_id,
        provider_message_id="forwarded-audio",
        message_kind="audio",
        media=WhatsAppGatewayMediaV1(
            object_key=f"whatsapp/v1/{tenant}/{name}/generation-1/{voice_id}/{digest}",
            sha256=digest,
            byte_count=len(voice),
            mime_type="audio/wav",
            file_name="meeting.wav",
        ),
    )
    forwarded = WhatsAppGatewayInboundV1(
        **common,
        event_id="2" * 64,
        provider_message_id="forwarded-note",
        message_kind="text",
        text=note,
    )

    class Objects:
        def read_verified(self, message):
            assert message == audio
            return voice

    class NoOutbound:
        def publish_output_confirmed(self, *args, **kwargs):
            raise AssertionError("Intake must not send a WhatsApp message")

    gateway = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(reads, tenant_id=str(tenant)),
        NoOutbound(),
        tenant_id=str(tenant),
        installation_id=name,
        installation_generation=1,
        clock=lambda: NOW,
        intake_allowed_senders=frozenset({"15550000000"}),
        media_bridge=WhatsAppMediaBridgeV1(jobs, worker_principal),
    )

    def deliver(message, offset):
        return gateway.process(
            RawDeliveryV1(
                stream_name=WHATSAPP_INBOUND_TOPIC_V1,
                partition=0,
                offset=offset,
                message=message.model_dump_json().encode(),
            )
        ).outcome

    assert deliver(forwarded, 1) == "NO_ROUTE_COMPLETE"
    assert deliver(audio, 2) == "WORK_STORED_PENDING_EXECUTION"
    ledger = installation.roles[0][2].evidence
    speech = CliMediaReader(
        receipt_sink=lambda raw: (receipt_dir / "offline-speech.json").write_bytes(raw),
    )
    worker = WhatsAppMediaWorkerV1(
        jobs,
        Objects(),
        InMemoryRawObjectStore(),
        speech,
        ledger,
        NoOutbound(),
        worker_principal,
        lambda: NOW,
        intake_audience=audience,
    )
    for _ in range(8):
        if not worker.run_once():
            break
    else:
        raise AssertionError("The real local audio reader never reached a terminal intake state")
    review = WhatsAppIntakeReviewApi(jobs, ledger, Objects(), audience, lambda _p, _key: False)
    (item,) = review.list_items(installation.issuer)
    assert item["event_id"] == voice_id and item["state"] == "intake_complete"
    assert item["current_review"] is None and item["readings"]
    derived = [
        reading["text"].partition("\nDerived text:\n")[2].strip() for reading in item["readings"]
    ]
    assert all(derived), item["readings"]
    transcript = "\n".join(derived)
    for word in ("maya", "supplier register", "receipt", "liam"):
        assert word in transcript.casefold(), transcript
    capture(transcript)
    if return_review:
        return VOICE_PREFIX + transcript, item["event_id"], review
    return VOICE_PREFIX + transcript, item["event_id"]


def test_forwarded_management_commitments_in_current_ask(
    tmp_path, postgres_database_url, pytestconfig
):
    if INPUT_DIR not in os.environ:
        pytest.skip("Use the opt-in management commitment rehearsal with synthetic media.")
    source = Path(os.environ[INPUT_DIR])
    note = (source / "meeting-note.txt").read_text().strip()
    voice = (source / "meeting.wav").read_bytes()
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)
    model = live.model if live else FixtureModel()

    async def journey(voice_prompt):
        browser = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            model.interpret_ask_turn,
        )
        sequence = 0

        async def ask(text, thread, prior=None):
            nonlocal sequence
            sequence += 1
            answer, _ = await browser(
                "POST",
                "/api/ask",
                {
                    "thread_id": thread,
                    "request_id": f"commitment-probe-{sequence}",
                    "question": text,
                    "message_text": text,
                    **({"parent_request_id": prior["conversation_id"]} if prior else {}),
                },
                status=(200, 202),
            )
            for _ in range(600):
                if answer["status"] not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.2)
                answer, _ = await browser(
                    "GET", f"/api/ask/{answer['conversation_id']}", status=(200, 202)
                )
            if answer["status"] != "completed":
                with pool.connection() as db:
                    failure = db.execute(
                        "SELECT semantic_run_id, terminal_outcome ->> 'error_code' FROM semantic_runs.runs"
                    ).fetchall()
                    repairs = db.execute(
                        "SELECT semantic_run_id, error_code FROM semantic_runs.attempts "
                        "WHERE error_code IS NOT NULL"
                    ).fetchall()
                pytest.fail(f"{answer!r}; native outcomes: {failure!r}; repairs: {repairs!r}")
            assert not answer.get("work") and answer.get("goal_id") is None, answer
            return answer

        raw = await ask(note, "forwarded-meeting")
        text = await ask(PREVIEW, "forwarded-meeting", raw)
        transcribed = await ask(voice_prompt, "forwarded-voice")
        claimed = await ask(CLAIM, "forwarded-voice", transcribed)
        if live:
            live.save_answers(
                {
                    "plain_note": raw["answer"],
                    "note_preview": text["answer"],
                    "voice_preview": transcribed["answer"],
                    "claimed_completion": claimed["answer"],
                    "audio_intake_event": audio_id,
                }
            )
        for result in (text, transcribed):
            response = result["answer"].casefold()
            assert (
                "maya" in response and "supplier register" in response and "receipt" in response
            ), result
            assert "friday" in response or "december 4" in response or "dec 4" in response, result
        assert "receipt" in claimed["answer"].casefold()

    receipt_dir = Path(os.environ["FYRALIS_COMMITMENT_PROBE_OUTPUT"])

    def capture(value):
        (receipt_dir / "voice-transcript.txt").write_text(value)
        if live:
            live.pin_transcript(value)

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(
            pool.connection,
            tmp_path,
            clock=SimpleNamespace(now=lambda: NOW),
            ask_model=model,
        )
        voice_prompt, audio_id = _intake(
            installation, pool.connection, voice, note, capture, receipt_dir
        )
        asyncio.run(journey(voice_prompt))
        with pool.connection() as db:
            for table in ("tool_execution.work", "tool_execution.analytics_preference_events"):
                assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert installation.model_calls == 0
