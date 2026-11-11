"""Provider-free media acceptance through actual byte and document boundaries."""

import base64
import hashlib
import io
import json
import wave
from datetime import UTC, datetime

import httpx2
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from fyralis.connectors.media import capture_media, inspect_media, media_document
from fyralis.connectors.openai_media import MediaReadError, OpenAIMediaReader
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId


def audio() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16000)
        stream.writeframes(b"\0\0" * 1600)
    return out.getvalue()


def image() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(out, format="PNG")
    return out.getvalue()


def pdf(pages: int = 2) -> bytes:
    out = io.BytesIO()
    canvas = Canvas(out, invariant=1)
    for n in range(pages):
        canvas.drawString(30, 500, f"Page {n + 1}")
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def capture(data: bytes, store=None, **overrides):
    store = store or InMemoryRawObjectStore()
    args = dict(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("media-test"),
        media_key="contribution-1/part-1",
        source_revision="original-1",
        title="Original contribution",
        source_locator="fyralis://media/contribution-1/part-1/original-1",
        uploader_locator="person:maya",
        captured_at=datetime(2026, 11, 11, tzinfo=UTC),
        access=AccessLabel(tenant_id=TenantId("tenant-a")),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("maya",),
            observed_at=datetime(2026, 11, 11, tzinfo=UTC),
        ),
    )
    args.update(overrides)
    return capture_media(data, objects=store, **args)


def test_voice_original_becomes_derived_document_without_inventing_scope():
    """Requirement: machine transcript retains original identity and known limitations."""
    data = audio()
    store = InMemoryRawObjectStore()
    occurrence = capture(data, store)
    requests = []

    def send(request):
        requests.append(request)
        assert request.url.path == "/v1/audio/transcriptions"
        assert data in request.content
        return httpx2.Response(
            200,
            json={
                "text": "I work on Line 2. Yesterday a batch stopped; I don't know which line.",
                "languages": [{"code": "en"}],
            },
            headers={"x-request-id": "speech-1"},
        )

    reader = OpenAIMediaReader(
        api_key="fake", client=httpx2.Client(transport=httpx2.MockTransport(send))
    )
    result = reader.read(occurrence, data)
    document = media_document(occurrence, result, revision_order=1)
    assert len(requests) == 1
    assert store.read(occurrence.raw_object_key) == data
    assert result.usage.audio_seconds == pytest.approx(0.1)
    assert result.usage.input_tokens is None
    assert result.units[0].position.kind == "whole"
    assert result.units[0].coverage == "limited"
    text = "\n".join(block.text for block in document.blocks)
    assert "don't know which line" in text
    assert "machine-derived" in text.lower()
    assert "uploader" in text.lower()
    assert document.author_locator is None
    assert document.raw_content_digest == hashlib.sha256(data).hexdigest()
    assert document.source_created_at is None
    assert dict(document.attributes)["media_interpretation_digest"] == result.digest


def visual_reply(pages=1):
    return {
        "id": "response-1",
        "model": "gpt-6-sol",
        "status": "completed",
        "usage": {"input_tokens": 123, "output_tokens": 60},
        "output": [
            {
                "type": "message",
                "content": [
                    {
                        "type": "output_text",
                        "text": json.dumps(
                            {
                                "units": [
                                    {
                                        "unit": n,
                                        "coverage": "limited",
                                        "limitations": ["Signature illegible"],
                                        "fragments": [
                                            {
                                                "kind": "table",
                                                "text": "Billed: 12 tonnes; USD 900. "
                                                "Payment unknown.",
                                            }
                                        ],
                                    }
                                    for n in range(1, pages + 1)
                                ]
                            }
                        ),
                    }
                ],
            }
        ],
    }


@pytest.mark.parametrize("data", [image(), pdf()])
def test_visual_transport_sends_original_and_requires_every_page(data):
    occurrence = capture(data)
    seen = []

    def send(request):
        body = json.loads(request.content)
        seen.append(body)
        part = body["input"][0]["content"][1]
        encoded = part.get("image_url", part.get("file_data"))
        assert base64.b64decode(encoded.split(",", 1)[1]) == data
        assert body["store"] is False
        assert body["text"]["format"]["strict"] is True
        return httpx2.Response(200, json=visual_reply(occurrence.inspection.unit_count))

    reader = OpenAIMediaReader(
        api_key="fake", client=httpx2.Client(transport=httpx2.MockTransport(send))
    )
    result = reader.read(occurrence, data)
    assert len(seen) == 1
    assert len(result.units) == occurrence.inspection.unit_count
    assert result.usage.input_tokens == 123
    assert all(unit.coverage == "limited" for unit in result.units)
    document = media_document(occurrence, result, revision_order=1)
    assert "Payment unknown" in "\n".join(block.text for block in document.blocks)


def test_capture_replay_reuses_bytes_without_merging_occurrences():
    store = InMemoryRawObjectStore()
    first = capture(image(), store)
    assert capture(image(), store) == first
    assert store.write_count == 1
    other = capture(image(), store, media_key="contribution-2/part-1")
    assert other.raw_object_key != first.raw_object_key
    assert other.digest != first.digest
    assert store.write_count == 2


@pytest.mark.parametrize("data", [b"", b"%PDF-not-a-document", b"ID3bad", b"hello.png"])
def test_bad_or_mislabeled_bytes_are_not_media(data):
    with pytest.raises(ValueError):
        inspect_media(data)


@pytest.mark.parametrize("bad", ["missing_page", "extra_field", "incomplete", "blank_text"])
def test_bad_reading_keeps_usage_without_automatic_retry_then_corrects(bad):
    occurrence = capture(pdf())
    response = visual_reply(2)
    reading = json.loads(response["output"][0]["content"][0]["text"])
    if bad == "missing_page":
        reading["units"].pop()
    elif bad == "extra_field":
        reading["units"][0]["verified_truth"] = True
    elif bad == "incomplete":
        response["status"] = "incomplete"
    else:
        reading["units"][0]["fragments"][0]["text"] = " "
    response["output"][0]["content"][0]["text"] = json.dumps(reading)
    calls = []

    def send(request):
        calls.append(request)
        return httpx2.Response(200, json=response if len(calls) == 1 else visual_reply(2))

    reader = OpenAIMediaReader(
        api_key="fake", client=httpx2.Client(transport=httpx2.MockTransport(send))
    )
    with pytest.raises(MediaReadError) as failed:
        reader.read(occurrence, pdf())
    assert len(calls) == 1
    assert failed.value.usage.input_tokens == 123
    # A distinct explicitly requested attempt can correct the reading. There is no hidden
    # provider retry, additional LLM reviewer or silent completion after invalid output.
    corrected = reader.read(occurrence, pdf())
    assert len(calls) == 2
    assert len(media_document(occurrence, corrected, revision_order=1).blocks) > 0


def test_changed_bytes_foreign_reading_and_access_cannot_cross_original_boundary():
    occurrence = capture(image())
    requests = []
    reader = OpenAIMediaReader(
        api_key="fake",
        client=httpx2.Client(transport=httpx2.MockTransport(lambda r: requests.append(r))),
    )
    with pytest.raises(ValueError, match="captured original"):
        reader.read(occurrence, audio())
    assert not requests
    with pytest.raises(ValueError, match="tenants"):
        capture(image(), access=AccessLabel(tenant_id=TenantId("other")))


def test_media_contracts_are_closed_and_no_invented_alignment_is_accepted():
    from fyralis.ingestion import MediaOccurrence, MediaPosition

    original = capture(image())
    assert MediaOccurrence.model_validate_json(original.model_dump_json()) == original
    for payload in ({"kind": "whole", "start_seconds": 3}, {"kind": "page", "page": None}):
        with pytest.raises(ValueError):
            MediaPosition.model_validate(payload)


def test_decoded_duration_pages_and_image_pixels_are_bounded(monkeypatch):
    from fyralis.connectors import media

    monkeypatch.setattr(media, "MAX_AUDIO_SECONDS", 0.01)
    monkeypatch.setattr(media, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ValueError):
        inspect_media(audio())
    with pytest.raises(ValueError):
        inspect_media(image())
    with pytest.raises(ValueError):
        inspect_media(pdf(9))


@pytest.mark.parametrize("status", [302, 429, 500])
def test_http_failure_is_redacted_and_never_retried(status):
    calls = []

    def send(request):
        calls.append(request)
        return httpx2.Response(
            status,
            json={"error": "secret/source text"},
            headers={"location": "https://untrusted.invalid"},
        )

    reader = OpenAIMediaReader(
        api_key="secret",
        client=httpx2.Client(transport=httpx2.MockTransport(send), follow_redirects=True),
    )
    with pytest.raises(MediaReadError) as failed:
        reader.read(capture(image()), image())
    assert len(calls) == 1
    assert "secret" not in str(failed.value)
    assert failed.value.usage is None


@pytest.mark.parametrize(
    "fmt,codec,extension",
    [
        ("mp4", "aac", "m4a"),
        ("webm", "libopus", "webm"),
        ("ogg", "libopus", "ogg"),
        ("mp3", "libmp3lame", "mp3"),
        ("flac", "flac", "flac"),
    ],
)
def test_encoded_phone_and_uploaded_audio_formats(fmt, codec, extension):
    import av

    out = io.BytesIO()
    with av.open(out, "w", format=fmt) as target:
        stream = target.add_stream(codec, rate=48000)
        stream.layout = "mono"
        resampler = av.AudioResampler(
            format=stream.codec_context.format.name, layout="mono", rate=48000
        )
        with av.open(io.BytesIO(audio())) as source:
            for frame in source.decode(audio=0):
                for converted in resampler.resample(frame):
                    for packet in stream.encode(converted):
                        target.mux(packet)
            for converted in resampler.resample(None):
                for packet in stream.encode(converted):
                    target.mux(packet)
            for packet in stream.encode(None):
                target.mux(packet)
    inspected = inspect_media(out.getvalue())
    assert inspected.kind == "audio"
    assert inspected.extension == extension
    assert inspected.audio_seconds == pytest.approx(0.1)


@pytest.mark.parametrize("fmt,mime", [("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_supported_compressed_image_decoding(fmt, mime):
    out = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(out, format=fmt)
    inspected = inspect_media(out.getvalue())
    assert inspected.mime_type == mime
    assert inspected.unit_count == 1


def test_plain_text_pdf_pages_do_not_merge_under_the_first_page_citation():
    from fyralis.connectors import normalize_document

    data = pdf()
    occurrence = capture(data)
    response = visual_reply(2)
    reading = json.loads(response["output"][0]["content"][0]["text"])
    for n, unit in enumerate(reading["units"], start=1):
        unit["fragments"] = [{"kind": "text", "text": f"Unique source text from page {n}."}]
    response["output"][0]["content"][0]["text"] = json.dumps(reading)
    reader = OpenAIMediaReader(
        api_key="fake",
        client=httpx2.Client(
            transport=httpx2.MockTransport(lambda _: httpx2.Response(200, json=response))
        ),
    )
    document = media_document(occurrence, reader.read(occurrence, data), revision_order=1)
    sections = normalize_document(document).sections
    for n in (1, 2):
        containing = [s for s in sections if f"Unique source text from page {n}" in s.content]
        assert containing
        assert all(s.source_locator.endswith(f"#page={n}") for s in containing)
