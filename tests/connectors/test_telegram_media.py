from __future__ import annotations

import hashlib

import pytest

from fyralis.connectors import (
    TelegramMediaCaptureStateV1,
    TelegramMediaCaptureV1,
    TelegramMediaLimitsV1,
    TelegramMediaStatusV1,
    adapt_telegram_media_v1,
    adapt_telegram_message_v1,
)
from fyralis.connectors.telegram import normalize_telegram_raw_page_v1
from tests.connectors.test_telegram_normalization import _bundle, _configuration, _provider


def _parent(provider=None):  # type: ignore[no-untyped-def]
    configuration = _configuration()
    dossier = normalize_telegram_raw_page_v1(_bundle(provider), configuration)
    return (
        dossier,
        adapt_telegram_message_v1(dossier, 7002, configuration, revision_order=1),
    )


def _capture(content: bytes, *, state=TelegramMediaCaptureStateV1.AVAILABLE):  # type: ignore[no-untyped-def]
    dossier, _ = _parent()
    descriptor = dossier.messages[1].media[0]
    return TelegramMediaCaptureV1(
        descriptor=descriptor,
        state=state,
        content=content,
        content_sha256=hashlib.sha256(content).hexdigest(),
    )


def _text_pdf() -> bytes:
    stream = b"BT /F1 12 Tf 72 720 Td (Telegram release notes) Tj ET"
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
        ),
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    )
    body = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, item in enumerate(objects, start=1):
        offsets.append(len(body))
        body.extend(f"{number} 0 obj\n".encode() + item + b"\nendobj\n")
    xref = len(body)
    body.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    body.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        body.extend(f"{offset:010d} 00000 n \n".encode())
    body.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
        ).encode()
    )
    return bytes(body)


def test_safe_text_media_becomes_a_separate_exact_child_document() -> None:
    provider = _provider()
    provider["messages"][0]["media"][0].update(  # type: ignore[index,union-attr]
        {"file_name": "runbook.txt", "mime_type": "text/plain", "size_bytes": 18}
    )
    dossier, parent = _parent(provider)
    descriptor = dossier.messages[1].media[0]
    content = "Café release plan".encode()
    capture = TelegramMediaCaptureV1(
        descriptor=descriptor,
        state=TelegramMediaCaptureStateV1.AVAILABLE,
        content=content,
        content_sha256=hashlib.sha256(content).hexdigest(),
    )

    adapted = adapt_telegram_media_v1(capture, parent, revision_order=1)

    assert adapted.status is TelegramMediaStatusV1.SELECTED
    assert adapted.occurrence is not None
    assert adapted.occurrence.document_key.startswith("telegram:media:v1:")
    assert adapted.occurrence.raw_content_digest == hashlib.sha256(content).hexdigest()
    assert adapted.parent_document_key == parent.occurrence.document_key
    assert adapted.media_ordinal == 0
    assert "Café release plan" in adapted.occurrence.model_dump_json()
    assert adapted.occurrence.entitlement.allowed_principal_ids == (parent.grounding_principal_id,)


def test_protected_unavailable_unsupported_and_over_limit_media_park_without_content() -> None:
    dossier, parent = _parent()
    descriptor = dossier.messages[1].media[0]

    protected_provider = _provider()
    protected_provider["messages"][0]["has_protected_content"] = True  # type: ignore[index]
    protected_dossier, protected_parent = _parent(protected_provider)
    protected_descriptor = protected_dossier.messages[1].media[0]
    protected = adapt_telegram_media_v1(
        TelegramMediaCaptureV1(
            descriptor=protected_descriptor,
            state=TelegramMediaCaptureStateV1.UNAVAILABLE,
            content=b"",
            content_sha256=hashlib.sha256(b"").hexdigest(),
        ),
        protected_parent,
        revision_order=1,
    )
    unavailable = adapt_telegram_media_v1(
        TelegramMediaCaptureV1(
            descriptor=descriptor,
            state=TelegramMediaCaptureStateV1.UNAVAILABLE,
            content=b"",
            content_sha256=hashlib.sha256(b"").hexdigest(),
        ),
        parent,
        revision_order=1,
    )
    unsupported_provider = _provider()
    unsupported_provider["messages"][0]["media"][0].update(  # type: ignore[index,union-attr]
        {"kind": "video", "mime_type": "video/mp4"}
    )
    unsupported_dossier, unsupported_parent = _parent(unsupported_provider)
    unsupported_descriptor = unsupported_dossier.messages[1].media[0]
    unsupported = adapt_telegram_media_v1(
        TelegramMediaCaptureV1(
            descriptor=unsupported_descriptor,
            state=TelegramMediaCaptureStateV1.AVAILABLE,
            content=b"video",
            content_sha256=hashlib.sha256(b"video").hexdigest(),
        ),
        unsupported_parent,
        revision_order=1,
    )
    limited = adapt_telegram_media_v1(
        _capture(b"too large"),
        parent,
        revision_order=1,
        limits=TelegramMediaLimitsV1(max_bytes=2),
    )

    assert [item.status for item in (protected, unavailable, unsupported, limited)] == [
        TelegramMediaStatusV1.PROTECTED,
        TelegramMediaStatusV1.UNAVAILABLE,
        TelegramMediaStatusV1.UNSUPPORTED,
        TelegramMediaStatusV1.LIMIT_EXCEEDED,
    ]
    assert all(item.occurrence is None for item in (protected, unavailable, unsupported, limited))

    with pytest.raises(ValueError, match="protected media bytes"):
        adapt_telegram_media_v1(
            TelegramMediaCaptureV1(
                descriptor=protected_descriptor,
                state=TelegramMediaCaptureStateV1.AVAILABLE,
                content=b"must-not-enter",
                content_sha256=hashlib.sha256(b"must-not-enter").hexdigest(),
            ),
            protected_parent,
            revision_order=1,
        )


def test_text_bearing_pdf_is_selected_without_ocr() -> None:
    _, parent = _parent()
    content = _text_pdf()
    adapted = adapt_telegram_media_v1(
        TelegramMediaCaptureV1(
            descriptor=parent.media_descriptors[0],
            state=TelegramMediaCaptureStateV1.AVAILABLE,
            content=content,
            content_sha256=hashlib.sha256(content).hexdigest(),
        ),
        parent,
        revision_order=1,
    )

    assert adapted.status is TelegramMediaStatusV1.SELECTED
    assert adapted.occurrence is not None
    assert "Telegram release notes" in adapted.occurrence.model_dump_json()


def test_media_capture_and_parent_lineage_are_strict() -> None:
    _, parent = _parent()
    with pytest.raises(ValueError, match="digest"):
        TelegramMediaCaptureV1(
            descriptor=parent.media_descriptors[0],
            state=TelegramMediaCaptureStateV1.AVAILABLE,
            content=b"changed",
            content_sha256="0" * 64,
        )

    substituted = _capture(b"hello").model_copy(
        update={
            "descriptor": parent.media_descriptors[0].model_copy(
                update={"provider_file_id": "other"}
            )
        }
    )
    with pytest.raises(ValueError, match="lineage"):
        adapt_telegram_media_v1(substituted, parent, revision_order=1)

    changed_parent = parent.model_copy(
        update={
            "media_descriptors": (
                parent.media_descriptors[0].model_copy(update={"provider_file_id": "other"}),
            )
        }
    )
    with pytest.raises(ValueError, match="exact source claims"):
        type(parent).model_validate(changed_parent.model_dump(mode="python"), strict=True)
