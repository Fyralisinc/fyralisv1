"""Deterministic oracles and visual assets for WhatsApp media-backed Ask proof."""

from __future__ import annotations

import io
import json
import wave
from dataclasses import asdict, dataclass

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas


@dataclass(frozen=True)
class AskFixture:
    fixture_id: str
    medium: str
    question: str
    answer: str
    caption: str


FIXTURES = (
    AskFixture(
        fixture_id="database_fact",
        medium="database",
        question="What is the approved maintenance window for Project Juniper?",
        answer="04:40 UTC on Tuesdays",
        caption="@ask-fyralis What is the approved maintenance window for Project Juniper?",
    ),
    AskFixture(
        fixture_id="audio_document",
        medium="audio",
        question="What access phrase is stated in the attached audio document?",
        answer="Lumen four one eight",
        caption="@ask-fyralis What access phrase is stated in the attached audio document?",
    ),
    AskFixture(
        fixture_id="image",
        medium="image",
        question="What inventory variance is shown in the attached image?",
        answer="37 units",
        caption="@ask-fyralis What inventory variance is shown in the attached image?",
    ),
    AskFixture(
        fixture_id="bounded_pdf",
        medium="pdf",
        question="What renewal date is stated in the attached PDF?",
        answer="17 February 2027",
        caption="@ask-fyralis What renewal date is stated in the attached PDF?",
    ),
)


def fixture(fixture_id: str) -> AskFixture:
    return next(item for item in FIXTURES if item.fixture_id == fixture_id)


def assert_oracles_absent_from_captions() -> None:
    for item in FIXTURES:
        if item.medium != "database":
            assert item.answer.casefold() not in item.caption.casefold()
            assert item.caption == "@ask-fyralis " + item.question


def image_bytes() -> bytes:
    item = fixture("image")
    image = Image.new("RGB", (1280, 720), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=42)
    draw.text((90, 100), "WAREHOUSE CYCLE COUNT", fill="black", font=font)
    draw.text((90, 260), "Recorded inventory variance", fill="black", font=font)
    draw.text((90, 370), item.answer, fill=(15, 62, 110), font=font)
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=False, compress_level=9)
    return output.getvalue()


def pdf_bytes() -> bytes:
    item = fixture("bounded_pdf")
    output = io.BytesIO()
    canvas = Canvas(output, pagesize=letter, invariant=1, pageCompression=0)
    canvas.setTitle("Supplier renewal note")
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(72, 720, "Supplier renewal note")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 680, "The renewal record continues on the next page.")
    canvas.showPage()
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(72, 720, "Approved renewal")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 680, f"Renewal date: {item.answer}")
    canvas.showPage()
    canvas.save()
    return output.getvalue()


def provider_free_audio_bytes() -> bytes:
    """A valid bounded audio container for scripted mechanics, not a fidelity oracle."""

    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16_000)
        stream.writeframes(b"\0\0" * 16_000)
    return output.getvalue()


def manifest() -> dict[str, object]:
    assert_oracles_absent_from_captions()
    return {
        "schema_version": "whatsapp-media-ask-fixtures-v1",
        "fixtures": [asdict(item) for item in FIXTURES],
        "constraints": {
            "answers_present_in_captions": False,
            "media_question_trigger": "explicit caption only",
            "provider_free_audio_is_fidelity_evidence": False,
            "maximum_media_bytes": 12_000_000,
            "maximum_audio_seconds": 180,
            "maximum_pdf_pages": 8,
        },
    }


def manifest_bytes() -> bytes:
    return (json.dumps(manifest(), indent=2, sort_keys=True) + "\n").encode()


__all__ = [
    "FIXTURES",
    "AskFixture",
    "assert_oracles_absent_from_captions",
    "fixture",
    "image_bytes",
    "manifest",
    "manifest_bytes",
    "pdf_bytes",
    "provider_free_audio_bytes",
]
