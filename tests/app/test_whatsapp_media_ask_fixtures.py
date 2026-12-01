"""Provider-free fixture gates for the practical media-backed Ask matrix."""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from fyralis.connectors import inspect_media
from tests.support.whatsapp_media_ask_fixtures import (
    FIXTURES,
    assert_oracles_absent_from_captions,
    fixture,
    image_bytes,
    manifest,
    pdf_bytes,
    provider_free_audio_bytes,
)

ASSETS = Path(__file__).parents[1] / "fixtures" / "whatsapp_media_ask"


def test_media_ask_oracles_are_not_present_in_captions() -> None:
    assert_oracles_absent_from_captions()
    assert {item.medium for item in FIXTURES} == {"database", "audio", "image", "pdf"}
    assert manifest()["constraints"]["answers_present_in_captions"] is False


def test_image_oracle_exists_only_in_visual_bytes() -> None:
    content = image_bytes()
    inspection = inspect_media(content)
    item = fixture("image")
    assert inspection.kind == "image" and inspection.unit_count == 1
    assert item.answer.encode() not in content
    assert item.answer.casefold() not in item.caption.casefold()


def test_pdf_oracle_is_on_second_page_and_within_the_runtime_bound() -> None:
    content = pdf_bytes()
    inspection = inspect_media(content)
    pages = PdfReader(BytesIO(content), strict=True).pages
    item = fixture("bounded_pdf")
    assert inspection.kind == "pdf" and inspection.unit_count == len(pages) == 2
    assert item.answer not in (pages[0].extract_text() or "")
    assert item.answer in (pages[1].extract_text() or "")
    assert item.answer.casefold() not in item.caption.casefold()


def test_scripted_audio_container_is_bounded_but_not_fidelity_evidence() -> None:
    inspection = inspect_media(provider_free_audio_bytes())
    assert inspection.kind == "audio"
    assert 0 < (inspection.audio_seconds or 0) <= 180
    assert manifest()["constraints"]["provider_free_audio_is_fidelity_evidence"] is False


def test_committed_practical_assets_match_the_auditable_manifest() -> None:
    saved = json.loads((ASSETS / "manifest.json").read_text())
    assert saved["schema_version"] == "whatsapp-media-ask-fixtures-v1"
    assert saved["audio_inspection"]["kind"] == "audio"
    assert saved["audio_inspection"]["audio_seconds"] <= 180
    assert saved["constraints"]["answers_present_in_captions"] is False
    for item in saved["files"].values():
        content = (ASSETS / item["path"]).read_bytes()
        assert len(content) == item["byte_count"]
        assert hashlib.sha256(content).hexdigest() == item["sha256"]
