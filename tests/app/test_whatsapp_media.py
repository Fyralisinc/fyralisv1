import hashlib
from datetime import UTC, datetime
from io import BytesIO
from typing import Any, cast

import pytest
from PIL import Image

from fyralis.app.whatsapp_gateway import WhatsAppGatewayInboundV1, WhatsAppGatewayMediaV1
from fyralis.app.whatsapp_media import (
    WhatsAppGatewayMediaReplyV1,
    render_stored_media_evidence_v1,
    whatsapp_media_job_id_v1,
    whatsapp_media_reply_id_v1,
)
from fyralis.app.whatsapp_media_runtime import WhatsAppMediaWorkerV1
from fyralis.connectors import capture_media
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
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


def evidence(text: str, locator: str, ordinal: int) -> Evidence:
    candidate = EvidenceCandidate(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("whatsapp-media"),
        source_item_key=f"media:item:{ordinal}",
        revision_key="interpretation:one",
        revision_order=1,
        kind=EvidenceKind.DOCUMENT,
        content=text,
        source_locator=locator,
        access=AccessLabel(tenant_id=TenantId("tenant-a")),
    )
    return Evidence(
        evidence_id=EvidenceId(f"evidence-{ordinal}"),
        evidence_sequence=ordinal,
        source_descriptor_version=1,
        candidate=candidate,
        stable_payload_digest=hashlib.sha256(text.encode()).hexdigest(),
        recorded_at=datetime(2026, 11, 20, tzinfo=UTC),
    )


def test_reply_renderer_accepts_only_authorized_persisted_evidence() -> None:
    stored = (
        evidence("Invoice 41", "fyralis://whatsapp/event#page=1", 1),
        evidence("Payment status unreadable", "fyralis://whatsapp/event#page=2", 2),
    )
    expected = tuple(item.evidence_id for item in stored)
    rendered = render_stored_media_evidence_v1(
        media_kind="pdf", expected_evidence_ids=expected, evidence=stored
    )
    assert "Page 1: Invoice 41" in rendered
    assert "Page 2: Payment status unreadable" in rendered
    assert "machine-derived" in rendered
    with pytest.raises(ValueError, match="authorized Evidence"):
        render_stored_media_evidence_v1(
            media_kind="pdf", expected_evidence_ids=tuple(reversed(expected)), evidence=stored
        )
    with pytest.raises(ValueError, match="authorized Evidence"):
        render_stored_media_evidence_v1(media_kind="pdf", expected_evidence_ids=(), evidence=())


def test_media_reply_binds_job_reply_and_evidence_to_source_event() -> None:
    event_id = "b" * 64
    reply = WhatsAppGatewayMediaReplyV1(
        reply_id=whatsapp_media_reply_id_v1(event_id),
        media_job_id=whatsapp_media_job_id_v1(event_id),
        event_id=event_id,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-1",
        chat_jid="15550000000@s.whatsapp.net",
        reply_kind="stored_reading",
        media_kind="image",
        evidence_ids=(EvidenceId("evidence-1"),),
        reply_text="stored",
        produced_at=datetime(2026, 11, 20, tzinfo=UTC),
    )
    assert reply.evidence_ids == (EvidenceId("evidence-1"),)
    with pytest.raises(ValueError, match="only a stored reading"):
        reply.model_copy(update={"reply_kind": "unsupported"}).model_validate(
            reply.model_copy(update={"reply_kind": "unsupported"}).model_dump(), strict=True
        )


def test_zero_byte_inbound_remains_admissible_for_actionable_worker_reply() -> None:
    from fyralis.app.whatsapp_gateway import WhatsAppGatewayMediaV1

    media = WhatsAppGatewayMediaV1(
        object_key="whatsapp/v1/tenant/install/generation-1/event/digest",
        sha256="a" * 64,
        byte_count=0,
        mime_type="application/pdf",
    )
    assert media.byte_count == 0


def test_video_and_interrupted_visual_never_dispatch_media_reader() -> None:
    class Store:
        def __init__(self):
            self.advances = []

        def advance(self, event_id, owner, state, **values):
            self.advances.append((event_id, owner, state, values))

    class Never:
        def __getattr__(self, name):
            raise AssertionError(f"unsupported media dispatched {name}")

    store = Store()
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-a"),
        principal_id=PrincipalId("media-reader"),
        compartments=frozenset(),
        policy_version=1,
    )
    worker = WhatsAppMediaWorkerV1(
        cast(Any, store),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        principal,
        lambda: datetime(2026, 11, 20, tzinfo=UTC),
        max_visual_calls=1,
    )
    message = WhatsAppGatewayInboundV1(
        event_id="b" * 64,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-1",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="company",
        from_me=False,
        paired_account_digest="c" * 64,
        sender_identity_digest="d" * 64,
        received_at=datetime(2026, 11, 20, tzinfo=UTC),
        message_kind="video",
        media=WhatsAppGatewayMediaV1(
            object_key="whatsapp/v1/tenant-a/company-whatsapp/generation-1/"
            + "b" * 64
            + "/"
            + "e" * 64,
            sha256="e" * 64,
            byte_count=10,
            mime_type="video/mp4",
        ),
    )
    worker._process({"state": "received"}, message)
    assert store.advances[-1][2:] == ("terminal_failed", store.advances[-1][3])
    assert store.advances[-1][3]["failure_category"] == "unsupported_video"
    worker._process({"state": "interpreting"}, message)
    assert store.advances[-1][3]["failure_category"] == "visual_outcome_unknown"


def test_valid_media_caption_submits_ask_with_exact_stored_evidence_and_no_preview() -> None:
    class Store:
        def __init__(self) -> None:
            self.advances: list[tuple[Any, ...]] = []

        def advance(self, event_id: str, owner: str, state: str, **values: Any) -> None:
            self.advances.append((event_id, owner, state, values))

    class Ledger:
        def __init__(self, stored: Evidence) -> None:
            self.stored = stored

        def get(self, tenant_id: TenantId, evidence_id: EvidenceId, principal: Any) -> Evidence:
            assert tenant_id == TenantId("tenant-a")
            assert evidence_id == self.stored.evidence_id
            return self.stored

    class Questions:
        def __init__(self) -> None:
            self.requests: list[dict[str, Any]] = []
            self.submissions: list[tuple[Any, str]] = []

        def request(self, principal: Any, **values: Any) -> Any:
            self.requests.append(values)
            return values

        def submit(self, request: Any, *, body_digest: str) -> dict[str, str]:
            self.submissions.append((request, body_digest))
            return {"status": "pending"}

    output = BytesIO()
    Image.new("RGB", (1, 1), "white").save(output, format="PNG")
    content = output.getvalue()
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-a"),
        principal_id=PrincipalId("media-reader"),
        compartments=frozenset(),
        policy_version=1,
    )
    occurrence = capture_media(
        content,
        objects=InMemoryRawObjectStore(),
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("whatsapp:company-whatsapp"),
        media_key="b" * 64,
        source_revision=hashlib.sha256(content).hexdigest(),
        title="source.png",
        source_locator="fyralis://whatsapp/company-whatsapp/" + "b" * 64,
        captured_at=datetime(2026, 11, 20, tzinfo=UTC),
        access=AccessLabel(tenant_id=TenantId("tenant-a")),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("media-reader",),
            observed_at=datetime(2026, 11, 20, tzinfo=UTC),
        ),
    )
    interpretation = MediaInterpretation(
        occurrence_digest=occurrence.digest,
        profile_digest="c" * 64,
        processor="scripted",
        usage=MediaUsage(
            request_id="scripted",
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
                fragments=(MediaFragment(kind="text", text="Stored answer 37"),),
            ),
        ),
    )
    stored = evidence("Stored answer 37", occurrence.source_locator, 1)
    message = WhatsAppGatewayInboundV1(
        event_id="b" * 64,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-1",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="c" * 64,
        sender_identity_digest="d" * 64,
        received_at=datetime(2026, 11, 20, tzinfo=UTC),
        message_kind="file",
        caption="@ask-fyralis How many units are shown?",
        media=WhatsAppGatewayMediaV1(
            object_key="whatsapp/v1/tenant-a/company-whatsapp/generation-1/"
            + "b" * 64
            + "/"
            + hashlib.sha256(content).hexdigest(),
            sha256=hashlib.sha256(content).hexdigest(),
            byte_count=len(content),
            mime_type="image/png",
        ),
    )
    store, questions = Store(), Questions()
    worker = WhatsAppMediaWorkerV1(
        cast(Any, store),
        cast(Any, object()),
        cast(Any, object()),
        cast(Any, object()),
        cast(Any, Ledger(stored)),
        cast(Any, object()),
        principal,
        lambda: datetime(2026, 11, 20, tzinfo=UTC),
        questions=cast(Any, questions),
    )
    worker._process(
        {
            "state": "published",
            "occurrence": occurrence.model_dump(mode="json"),
            "interpretation": interpretation.model_dump(mode="json"),
            "evidence_ids": [str(stored.evidence_id)],
            "command_disposition": "question",
            "question": "How many units are shown?",
        },
        message,
    )
    assert questions.requests[0]["context_evidence_ids"] == (stored.evidence_id,)
    assert len(questions.submissions) == 1
    assert store.advances[-1][2] == "ask_submitted"
    assert "reply_payload" not in store.advances[-1][3]
