"""Provider-free CLI media -> typed readings -> existing document contracts."""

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


def test_voice_original_becomes_derived_document_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    data = audio()
    occurrence = capture(data)

    calls = []

    def reply(request):
        calls.append(request)
        assert request["files"][0][1].read_bytes() == data
        return {
            "units": [
                {
                    "unit": 1,
                    "coverage": "complete",
                    "limitations": [],
                    "fragments": [
                        {
                            "kind": "text",
                            "text": "I work on Line 2. A batch stopped; I don't know which line.",
                        }
                    ],
                }
            ]
        }

    transport = FakeMediaTransport(lambda _: pytest.fail("voice reached Codex"))
    reader = CliMediaReader(transport=transport, speech=FakeSpeechTransport(reply))
    result = reader.read(occurrence, data)
    document = media_document(occurrence, result, revision_order=1)
    assert len(transport.calls) == 0 and len(calls) == 1
    assert result.usage.audio_seconds == pytest.approx(0.1)
    assert result.usage.input_tokens == 0
    assert result.units[0].position.kind == "whole"
    assert result.units[0].coverage == "limited"
    text = "\n".join(b.text for b in document.blocks)
    assert "don't know which line" in text
    assert "machine-derived" in text.lower() and "uploader" in text.lower()
    assert document.author_locator is None and document.source_created_at is None
    assert document.raw_content_digest == hashlib.sha256(data).hexdigest()
    assert dict(document.attributes)["media_interpretation_digest"] == result.digest


@pytest.mark.parametrize("family", ["image", "pdf"])
def test_visual_cli_receives_original_or_every_rendered_page(family):
    data = image() if family == "image" else pdf()
    occurrence = capture(data)

    def reply(request):
        assert len(request["files"]) == occurrence.inspection.unit_count
        assert all(kind == "localImage" for kind, _ in request["files"])
        assert request["schema"]["additionalProperties"] is False
        if occurrence.inspection.kind == "image":
            assert request["files"][0][1].read_bytes() == data
        else:
            for _, path in request["files"]:
                with Image.open(path) as rendered:
                    assert rendered.width > 500
        return visual_reply(occurrence.inspection.unit_count)

    transport = FakeMediaTransport(reply)
    result = CliMediaReader(transport=transport).read(occurrence, data)
    assert len(transport.calls) == 1
    assert len(result.units) == occurrence.inspection.unit_count
    document = media_document(occurrence, result, revision_order=1)
    assert "Payment unknown" in "\n".join(b.text for b in document.blocks)


@pytest.mark.parametrize("bad", ["missing_page", "extra_field", "blank_text"])
def test_bad_cli_reading_keeps_usage_then_explicit_correction_completes(bad):
    data = pdf()
    occurrence = capture(data)
    calls = []

    def reply(request):
        calls.append(request)
        value = visual_reply(2)
        if len(calls) == 1:
            if bad == "missing_page":
                value["units"].pop()
            elif bad == "extra_field":
                value["units"][0]["verified_truth"] = True
            else:
                value["units"][0]["fragments"][0]["text"] = " "
        return value

    reader = CliMediaReader(transport=FakeMediaTransport(reply))
    with pytest.raises(MediaReadError) as failed:
        reader.read(occurrence, data)
    assert len(calls) == 1 and failed.value.usage.input_tokens == 123
    corrected = reader.read(occurrence, data)
    assert len(calls) == 2
    assert media_document(occurrence, corrected, revision_order=1).blocks


def test_changed_bytes_fail_before_cli_and_plain_text_pages_keep_citations():
    data = pdf()
    occurrence = capture(data)

    def reply(request):
        value = visual_reply(2)
        for n, unit in enumerate(value["units"], start=1):
            unit["fragments"] = [{"kind": "text", "text": f"Unique source text from page {n}."}]
        return value

    transport = FakeMediaTransport(reply)
    reader = CliMediaReader(transport=transport)
    with pytest.raises(ValueError, match="captured original"):
        reader.read(occurrence, audio())
    assert not transport.calls
    document = media_document(occurrence, reader.read(occurrence, data), revision_order=1)
    sections = normalize_document(document).sections
    for n in (1, 2):
        containing = [s for s in sections if f"Unique source text from page {n}" in s.content]
        assert containing and all(s.source_locator.endswith(f"#page={n}") for s in containing)


class FakeMediaTransport(CodexMediaTransport):
    def __init__(self, handler):
        super().__init__()
        self.handler = handler
        self.calls = []

    def read(self, **kwargs):
        self.calls.append(kwargs)
        value = self.handler(kwargs)
        if kwargs.get("receipt_sink"):
            kwargs["receipt_sink"](
                json.dumps({"transport": "fake-cli", "response": value}).encode()
            )
        return CliMediaResult(json.dumps(value), "cli-thread", self.config.model, 123, 60)


def visual_reply(pages=1):
    return {
        "units": [
            {
                "unit": n,
                "coverage": "limited",
                "limitations": ["Signature illegible"],
                "fragments": [
                    {"kind": "table", "text": "Billed: 12 tonnes; USD 900. Payment unknown."}
                ],
            }
            for n in range(1, pages + 1)
        ]
    }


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
    from faster_whisper.audio import decode_audio

    samples = decode_audio(io.BytesIO(out.getvalue()))
    assert samples.size >= 1600  # Real speech decoder, no weights or inference.
    inspected = inspect_media(out.getvalue())
    assert inspected.kind == "audio"
    assert inspected.extension == extension
    assert inspected.audio_seconds == pytest.approx(samples.size / 16000, abs=1 / 16000)
    assert 0.1 <= inspected.audio_seconds <= 0.1 + 1024 / 48000  # At most one AAC frame.


@pytest.mark.parametrize("fmt,mime", [("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_supported_compressed_image_decoding(fmt, mime):
    out = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(out, format=fmt)
    inspected = inspect_media(out.getvalue())
    assert inspected.mime_type == mime
    assert inspected.unit_count == 1


class FakeSpeechTransport:
    from fyralis.providers import LocalSpeechTransport

    profile_digest = LocalSpeechTransport.profile_digest
    model = LocalSpeechTransport.model

    def __init__(self, reply):
        self.reply = reply

    def read(self, *, original, workspace, receipt_sink=None):
        from fyralis.providers.local_speech import SpeechReading

        value = self.reply({"files": (("localAudio", original),), "prompt": "original language"})
        # Preserve malformed-output and explicit correction coverage through the typed boundary.
        unit = value["units"][0]
        return SpeechReading(
            text=" ".join(f["text"] for f in unit["fragments"]), language="en", uncertain_segments=0
        )
