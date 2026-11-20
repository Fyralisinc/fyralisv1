"""Provider-free media capture, reading, and document-adaptation proofs."""

import hashlib
import io
import json
import wave
from datetime import UTC, datetime

import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from fyralis.app.media_reading import CliMediaReader, MediaReadError
from fyralis.connectors import capture_media, inspect_media, media_document, normalize_document
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.providers import CliMediaResult, CodexMediaTransport


class FakeMediaTransport(CodexMediaTransport):
    def __init__(self, handler):
        super().__init__()
        self.handler, self.calls = handler, []

    def read(self, **kwargs):
        self.calls.append(kwargs)
        value = self.handler(kwargs)
        return CliMediaResult(json.dumps(value), "fixture-thread", self.config.model, 123, 60)


def visual_reply(pages=1):
    return {
        "units": [
            {
                "unit": unit,
                "coverage": "limited",
                "limitations": ["Signature illegible"],
                "fragments": [{"kind": "table", "text": "Billed: 12 tonnes; payment unknown."}],
            }
            for unit in range(1, pages + 1)
        ]
    }


def image() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(output, format="PNG")
    return output.getvalue()


def pdf(pages=2) -> bytes:
    output = io.BytesIO()
    canvas = Canvas(output, invariant=1)
    for unit in range(pages):
        canvas.drawString(30, 500, f"Page {unit + 1}")
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def audio() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16000)
        stream.writeframes(b"\0\0" * 1600)
    return output.getvalue()


def capture(data: bytes, store=None, **overrides):
    arguments = dict(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("whatsapp:company"),
        media_key="event-1",
        source_revision=hashlib.sha256(data).hexdigest(),
        title="WhatsApp original",
        source_locator="fyralis://whatsapp/company/event-1",
        captured_at=datetime(2026, 11, 20, tzinfo=UTC),
        access=AccessLabel(tenant_id=TenantId("tenant-a")),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("media-reader",),
            observed_at=datetime(2026, 11, 20, tzinfo=UTC),
        ),
    )
    arguments.update(overrides)
    return capture_media(data, objects=store or InMemoryRawObjectStore(), **arguments)


@pytest.mark.parametrize("family", ["image", "pdf"])
def test_visual_reader_uses_original_or_every_pdf_page_and_preserves_citations(family):
    data = image() if family == "image" else pdf()
    occurrence = capture(data)

    def reply(request):
        assert len(request["files"]) == occurrence.inspection.unit_count
        assert all(kind == "localImage" for kind, _ in request["files"])
        if family == "image":
            assert request["files"][0][1].read_bytes() == data
        return visual_reply(occurrence.inspection.unit_count)

    interpretation = CliMediaReader(transport=FakeMediaTransport(reply)).read(occurrence, data)
    document = media_document(occurrence, interpretation, revision_order=1)
    sections = normalize_document(document).sections
    assert "payment unknown" in "\n".join(section.content for section in sections)
    if family == "pdf":
        assert {section.source_locator.rsplit("#", 1)[-1] for section in sections} == {
            "page=1",
            "page=2",
        }


def test_changed_bytes_fail_before_cli_and_malformed_output_is_not_retried():
    data = pdf()
    occurrence = capture(data)
    transport = FakeMediaTransport(lambda _: {"units": []})
    reader = CliMediaReader(transport=transport)
    with pytest.raises(ValueError, match="captured original"):
        reader.read(occurrence, image())
    assert transport.calls == []
    with pytest.raises(MediaReadError) as failed:
        reader.read(occurrence, data)
    assert len(transport.calls) == 1
    assert failed.value.usage is not None and failed.value.usage.input_tokens == 123


def test_capture_is_idempotent_per_occurrence_but_does_not_merge_equal_uploads():
    store = InMemoryRawObjectStore()
    data = image()
    first = capture(data, store)
    assert capture(data, store) == first
    assert store.write_count == 1
    other = capture(data, store, media_key="event-2")
    assert other.raw_object_key != first.raw_object_key
    assert other.digest != first.digest
    assert store.write_count == 2


@pytest.mark.parametrize("data", [b"", b"%PDF-not-a-document", b"ID3bad", b"hello.png"])
def test_bad_or_mislabeled_bytes_are_rejected(data):
    with pytest.raises(ValueError):
        inspect_media(data)


def test_media_bounds_are_enforced_before_reading(monkeypatch):
    from fyralis.connectors import media

    monkeypatch.setattr(media, "MAX_AUDIO_SECONDS", 0.01)
    monkeypatch.setattr(media, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ValueError):
        inspect_media(audio())
    with pytest.raises(ValueError):
        inspect_media(image())
    with pytest.raises(ValueError):
        inspect_media(pdf(9))
