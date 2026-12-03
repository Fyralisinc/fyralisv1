"""Provider-free media Ask binding and release proof over the practical fixtures."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from fyralis.app.whatsapp_gateway import WhatsAppGatewayInboundV1, WhatsAppGatewayMediaV1
from fyralis.app.whatsapp_media_runtime import WhatsAppMediaWorkerV1
from fyralis.connectors import capture_media
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
)
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.ingestion import (
    MediaFragment,
    MediaInterpretation,
    MediaPosition,
    MediaUnitReading,
    MediaUsage,
)
from tests.support.whatsapp_media_ask_fixtures import fixture

NOW = datetime(2026, 11, 20, 15, tzinfo=UTC)
ASSETS = Path(__file__).parents[1] / "fixtures" / "whatsapp_media_ask"
PRINCIPAL = PrincipalContext(
    tenant_id=TenantId("tenant-media-ask"),
    principal_id=PrincipalId("whatsapp-reader"),
    policy_version=1,
)


class Store:
    def __init__(self) -> None:
        self.advances: list[tuple[str, str, str, dict[str, Any]]] = []
        self.published_replies: list[Any] = []

    def advance(self, event_id: str, owner: str, state: str, **values: Any) -> None:
        self.advances.append((event_id, owner, state, values))

    def published(self, reply: Any, _receipt: Any) -> None:
        self.published_replies.append(reply)

    def release(self, *_args: Any) -> None:
        raise AssertionError("a completed scripted Ask must not be released back to the queue")


class EvidenceReader:
    def __init__(self, values: tuple[Evidence, ...]) -> None:
        self.values = {value.evidence_id: value for value in values}
        self.reads: list[EvidenceId] = []

    def get(self, _tenant: TenantId, evidence_id: EvidenceId, _principal: Any) -> Evidence | None:
        self.reads.append(evidence_id)
        return self.values.get(evidence_id)


class Questions:
    def __init__(self, answer: str) -> None:
        self.answer_text = answer
        self.requests: list[dict[str, Any]] = []
        self.submissions: list[tuple[Any, str]] = []
        self.runs: list[str] = []

    def request(self, _principal: Any, **values: Any) -> dict[str, Any]:
        self.requests.append(values)
        return values

    def submit(self, request: Any, *, body_digest: str) -> dict[str, str]:
        self.submissions.append((request, body_digest))
        return {"status": "pending"}

    def run(self, _principal: Any, request_id: str) -> None:
        self.runs.append(request_id)

    def read(self, _principal: Any, request_id: str) -> dict[str, str]:
        return {"status": "completed", "request_id": request_id}

    def answer(self, _principal: Any, _row: Any) -> Any:
        return SimpleNamespace(rendered_text=self.answer_text, answer_origin="synthesized")


class Publisher:
    def __init__(self) -> None:
        self.outputs: list[Any] = []

    def publish_output_confirmed(self, output: Any, *, partition_key: str) -> Any:
        self.outputs.append((output, partition_key))
        return NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=0,
            offset=1,
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


class Never:
    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"provider-free post-publication proof unexpectedly called {name}")


def _stored_evidence(answer: str, count: int) -> tuple[Evidence, ...]:
    values = []
    for ordinal in range(1, count + 1):
        text = answer if ordinal == count else "The requested record continues on the next page."
        candidate = EvidenceCandidate(
            tenant_id=PRINCIPAL.tenant_id,
            source_instance_id=SourceInstanceId("whatsapp:company-whatsapp"),
            source_item_key=f"media:item:{ordinal}",
            revision_key="interpretation:fixture",
            revision_order=1,
            kind=EvidenceKind.DOCUMENT,
            content=text,
            source_locator=f"fyralis://whatsapp/company/event#page={ordinal}",
            access=AccessLabel(tenant_id=PRINCIPAL.tenant_id),
        )
        values.append(
            Evidence(
                evidence_id=EvidenceId(f"media-evidence-{ordinal}"),
                evidence_sequence=ordinal,
                source_descriptor_version=1,
                candidate=candidate,
                stable_payload_digest=hashlib.sha256(text.encode()).hexdigest(),
                recorded_at=NOW,
            )
        )
    return tuple(values)


@pytest.mark.parametrize(
    ("fixture_id", "asset_name", "mime_type", "voice"),
    (
        ("audio_document", "audio_document.wav", "audio/wav", False),
        ("audio_document", "audio_document.wav", "audio/wav", True),
        ("image", "image.png", "image/png", False),
        ("bounded_pdf", "bounded.pdf", "application/pdf", False),
    ),
)
@pytest.mark.parametrize("caption_style", ("legacy", "plain", "absent"))
def test_exact_persisted_media_ids_bind_ask_and_one_final_release(
    fixture_id: str,
    asset_name: str,
    mime_type: str,
    voice: bool,
    caption_style: str,
    outcome: str = "answer",
) -> None:
    item = fixture(fixture_id)
    content = (ASSETS / asset_name).read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    event_id = hashlib.sha256(fixture_id.encode()).hexdigest()
    self_chat = outcome == "self_chat"
    message = WhatsAppGatewayInboundV1(
        event_id=event_id,
        tenant_id=str(PRINCIPAL.tenant_id),
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id=f"provider-{fixture_id}",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="company" if outcome == "company" else "self-chat" if self_chat else "bot",
        from_me=self_chat,
        paired_account_digest="a" * 64,
        sender_identity_digest=("a" if self_chat else "b") * 64,
        received_at=NOW,
        message_kind="audio" if voice else "file",
        voice_note=voice,
        caption=(
            None
            if voice or caption_style == "absent"
            else item.question
            if caption_style == "plain"
            else item.caption
        ),
        media=WhatsAppGatewayMediaV1(
            object_key=(
                f"whatsapp/v1/{PRINCIPAL.tenant_id}/company-whatsapp/generation-1/"
                f"{event_id}/{digest}"
            ),
            sha256=digest,
            byte_count=len(content),
            mime_type=mime_type,
            file_name=asset_name,
        ),
    )
    occurrence = capture_media(
        content,
        objects=InMemoryRawObjectStore(),
        tenant_id=PRINCIPAL.tenant_id,
        source_instance_id=SourceInstanceId("whatsapp:company-whatsapp"),
        media_key=event_id,
        source_revision=digest,
        title=asset_name,
        source_locator=f"fyralis://whatsapp/company-whatsapp/{event_id}",
        captured_at=NOW,
        access=AccessLabel(tenant_id=PRINCIPAL.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(str(PRINCIPAL.principal_id),),
            observed_at=NOW,
        ),
    )
    units = tuple(
        MediaUnitReading(
            position=(
                MediaPosition(kind="page", page=ordinal)
                if occurrence.inspection.kind == "pdf"
                else MediaPosition(kind="whole")
            ),
            coverage="empty" if outcome == "empty" else "limited",
            limitations=("machine transcription may be incomplete",),
            fragments=()
            if outcome == "empty"
            else (
                MediaFragment(
                    kind="text",
                    text=(
                        (item.question if voice else item.answer)
                        if ordinal == occurrence.inspection.unit_count
                        else "The requested record continues on the next page."
                    ),
                ),
            ),
        )
        for ordinal in range(1, occurrence.inspection.unit_count + 1)
    )
    interpretation = MediaInterpretation(
        occurrence_digest=occurrence.digest,
        profile_digest="c" * 64,
        processor="scripted-provider-free-fixture",
        usage=MediaUsage(
            request_id="scripted",
            model="scripted",
            reported_model="scripted",
            input_tokens=0,
            output_tokens=0,
            audio_seconds=occurrence.inspection.audio_seconds or 0,
            image_count=1 if occurrence.inspection.kind == "image" else 0,
            pdf_pages=(
                occurrence.inspection.unit_count if occurrence.inspection.kind == "pdf" else 0
            ),
        ),
        units=units,
    )
    stored = _stored_evidence(item.answer, occurrence.inspection.unit_count)
    ids = tuple(value.evidence_id for value in stored)
    store, evidence, questions, publisher = (
        Store(),
        EvidenceReader(stored),
        Questions(item.answer),
        Publisher(),
    )
    if outcome == "source_revoked":
        evidence.values.clear()
    if outcome == "revoked":

        def denied(*_args: Any) -> Any:
            raise PermissionError("access revoked before answer release")

        questions.answer = denied
    worker = WhatsAppMediaWorkerV1(
        cast(Any, store),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, evidence),
        cast(Any, publisher),
        PRINCIPAL,
        lambda: NOW,
        questions=cast(Any, questions) if outcome != "disabled" else None,
        max_visual_calls=1,
    )
    base = {
        "occurrence": occurrence.model_dump(mode="json"),
        "interpretation": interpretation.model_dump(mode="json"),
        "evidence_ids": [str(value) for value in ids],
        "command_disposition": "non_command" if caption_style == "absent" else "question",
        "question": None if caption_style == "absent" else item.question,
    }

    worker._process({**base, "state": "interpreted" if voice else "published"}, message)
    if outcome in {"company", "source_revoked"}:
        assert questions.submissions == []
        reply = store.advances[-1][3]["reply_payload"]
        assert reply["reply_kind"] == (
            "unavailable" if outcome == "source_revoked" else "stored_reading"
        )
        if outcome == "source_revoked":
            assert item.answer not in reply["reply_text"]
        return
    if outcome in {"empty", "disabled"}:
        assert store.advances[-1][2] == "terminal_failed"
        assert questions.submissions == []
        assert evidence.reads == []
        assert "reply_payload" in store.advances[-1][3]
        return
    assert store.advances[-1][2] == "ask_submitted"
    ask_values = store.advances[-1][3]
    assert questions.requests == [
        {
            "request_id": "whatsapp-ask:" + event_id,
            "question": (
                ask_values["question"] if caption_style == "absent" and not voice else item.question
            ),
            **({} if voice else {"context_evidence_ids": ids}),
        }
    ]
    if caption_style == "absent" and not voice:
        assert "Summarize the attached media" in ask_values["question"]
    assert len(questions.submissions) == 1
    assert tuple(evidence.reads) == (() if voice else ids)

    worker._process(
        {
            **base,
            "state": "ask_submitted",
            "product_ask_request_id": ask_values["product_ask_request_id"],
            "ask_body_digest": ask_values["ask_body_digest"],
        },
        message,
    )
    assert questions.runs == ["whatsapp-ask:" + event_id]
    assert store.advances[-1][2] == (
        "terminal_failed" if outcome == "revoked" else "reply_prepared"
    )
    reply_payload = store.advances[-1][3]["reply_payload"]
    assert reply_payload["schema_version"] == "whatsapp-gateway-reply-v1"
    assert reply_payload["product_ask_request_id"] == "whatsapp-ask:" + event_id
    if outcome == "revoked":
        assert reply_payload["reply_kind"] == "unavailable"
        assert item.answer not in reply_payload["reply_text"]
    else:
        assert item.answer in reply_payload["reply_text"]

    worker._process({"state": "reply_prepared", "reply_payload": reply_payload}, message)
    assert len(publisher.outputs) == 1
    assert len(store.published_replies) == 1
    assert len(questions.submissions) == 1


@pytest.mark.parametrize("outcome", ("empty", "disabled", "revoked", "self_chat"))
def test_voice_note_does_not_ask_on_unclear_speech_or_disabled_questions(outcome: str) -> None:
    test_exact_persisted_media_ids_bind_ask_and_one_final_release(
        "audio_document", "audio_document.wav", "audio/wav", True, "legacy", outcome
    )


@pytest.mark.parametrize(
    "fixture_id,asset_name,mime_type",
    (
        ("audio_document", "audio_document.wav", "audio/wav"),
        ("image", "image.png", "image/png"),
        ("bounded_pdf", "bounded.pdf", "application/pdf"),
    ),
)
@pytest.mark.parametrize("outcome", ("self_chat", "source_revoked", "revoked", "company"))
def test_no_caption_media_respects_source_and_answer_authority(
    fixture_id, asset_name, mime_type, outcome
):
    test_exact_persisted_media_ids_bind_ask_and_one_final_release(
        fixture_id,
        asset_name,
        mime_type,
        False,
        "absent",
        outcome,
    )
