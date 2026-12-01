"""Bounded byte capture and deterministic document adaptation; never invokes a model."""

import hashlib
import json
import warnings
from datetime import datetime
from io import BytesIO
from urllib.parse import quote

from pypdf import PdfReader

from fyralis.connectors.runtime.custody import RawCustodyConflict, RawObjectStore
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import MediaInspection, MediaInterpretation, MediaOccurrence

MAX_MEDIA_BYTES = 12_000_000
MAX_AUDIO_SECONDS = 180
MAX_PDF_PAGES = 8
MAX_IMAGE_PIXELS = 20_000_000


def inspect_media(content: bytes) -> MediaInspection:
    if not content or len(content) > MAX_MEDIA_BYTES:
        raise ValueError("media must contain 1 to 12000000 bytes")
    content_digest = hashlib.sha256(content).hexdigest()
    if content.startswith(b"%PDF-"):
        try:
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise ValueError("encrypted PDFs are unsupported")
            count = len(reader.pages)
            if not 1 <= count <= MAX_PDF_PAGES:
                raise ValueError("PDF must have 1 to 8 pages")
            # Reading page dictionaries does not decompress text or images. The actual visual
            # interpretation receives original PDF bytes, including every page image.
            return MediaInspection(
                kind="pdf",
                mime_type="application/pdf",
                extension="pdf",
                unit_count=count,
                content_digest=content_digest,
                content_length=len(content),
            )
        except Exception as error:
            raise ValueError("invalid, encrypted or oversized PDF") from error
    if content.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF")):
        from PIL import Image

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(content)) as image:
                    if image.format not in {"PNG", "JPEG", "WEBP"}:
                        raise ValueError("unsupported image")
                    if (
                        image.width * image.height > MAX_IMAGE_PIXELS
                        or getattr(image, "n_frames", 1) != 1
                    ):
                        raise ValueError("image exceeds pixel limit or is animated")
                    fmt = image.format
                    image.verify()
                # verify() checks structure; load() also checks actual decoding.
                with Image.open(BytesIO(content)) as image:
                    image.load()
            ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[fmt]
            return MediaInspection(
                kind="image",
                mime_type=Image.MIME[fmt],
                extension=ext,
                unit_count=1,
                content_digest=content_digest,
                content_length=len(content),
            )
        except Exception as error:
            # RIFF also carries WAV. Continue only for its explicit WAVE subtype.
            if content[8:12] != b"WAVE":
                raise ValueError("invalid or unsupported image") from error

    import av  # type: ignore[import-not-found]

    try:
        with av.open(BytesIO(content), mode="r", options={"protocol_whitelist": "pipe"}) as stream:
            formats = set(stream.format.name.split(","))
            choices = (
                ({"wav"}, "audio/wav", "wav"),
                ({"mp3"}, "audio/mpeg", "mp3"),
                ({"mov", "mp4", "m4a"}, "audio/mp4", "m4a"),
                ({"matroska", "webm"}, "audio/webm", "webm"),
                ({"ogg"}, "audio/ogg", "ogg"),
                ({"flac"}, "audio/flac", "flac"),
            )
            match = next((c for c in choices if c[0] & formats), None)
            if match is None or len(stream.streams.audio) != 1 or stream.streams.video:
                raise ValueError("require one audio stream and no video")
            seconds = 0.0
            for frames, frame in enumerate(stream.decode(audio=0), start=1):
                if frame.sample_rate <= 0 or len(frame.layout.channels) > 2:
                    raise ValueError("unsupported audio layout")
                seconds += frame.samples / frame.sample_rate
                if seconds > MAX_AUDIO_SECONDS or frames > 50000:
                    raise ValueError("audio exceeds 180 seconds")
            if seconds <= 0:
                raise ValueError("audio contains no decoded samples")
            return MediaInspection(
                kind="audio",
                mime_type=match[1],
                extension=match[2],
                unit_count=1,
                audio_seconds=seconds,
                content_digest=content_digest,
                content_length=len(content),
            )
    except Exception as error:
        raise ValueError("invalid, oversized or unsupported audio") from error


def capture_media(
    content: bytes,
    *,
    objects: RawObjectStore,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    media_key: str,
    source_revision: str,
    title: str,
    source_locator: str,
    captured_at: datetime,
    access: AccessLabel,
    entitlement: DocumentEntitlement,
    uploader_locator: str | None = None,
    parent_locator: str | None = None,
    source_created_at: datetime | None = None,
) -> MediaOccurrence:
    inspection = inspect_media(content)
    # Identity-scoped, not globally content-addressed: two identical attachments do not
    # merge permissions, provenance or independent occurrence identities.
    identity = json.dumps(
        ["media-original-v1", str(tenant_id), str(source_instance_id), media_key, source_revision],
        separators=(",", ":"),
    )
    key = "raw/v3/" + hashlib.sha256(identity.encode()).hexdigest()
    occurrence = MediaOccurrence(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        media_key=media_key,
        source_revision=source_revision,
        title=title,
        source_locator=source_locator,
        uploader_locator=uploader_locator,
        parent_locator=parent_locator,
        captured_at=captured_at,
        source_created_at=source_created_at,
        access=access,
        entitlement=entitlement,
        raw_object_key=key,
        inspection=inspection,
    )
    receipt = objects.put_if_absent(key, content, inspection.content_digest)
    if (receipt.object_key, receipt.content_digest, receipt.content_length) != (
        key,
        inspection.content_digest,
        len(content),
    ):
        raise RawCustodyConflict("media byte-store receipt does not match captured original")
    return occurrence


def media_document(
    occurrence: MediaOccurrence,
    interpretation: MediaInterpretation,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
) -> DocumentOccurrence:
    """Adapt an already completed reading. No persistence, authority grant or model work."""
    interpretation.validate_original(occurrence)
    if not any(unit.fragments for unit in interpretation.units):
        raise ValueError("no readable media fragments; retain original without source admission")
    blocks = []
    for index, unit in enumerate(interpretation.units, start=1):
        locator = occurrence.source_locator + (
            f"#page={index}" if unit.position.kind == "page" else ""
        )
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                heading_level=1,
                text=(
                    f"Machine-derived media: {unit.position.kind} {unit.position.page or ''}"
                ).strip(),
                native_block_id=f"media:unit:{index}:heading",
                source_locator=locator,
            )
        )
        header = (
            "Machine-derived reading of original media. Fallible source interpretation, "
            "not verified truth or independent corroboration. Uploader identity does not "
            "identify a speaker or performer. Work context does not establish incident scope.\n"
            f"Source unit: {unit.position.kind} {unit.position.page or ''}; "
            f"coverage: {unit.coverage}."
        )
        if unit.limitations:
            header += "\nLimitations: " + "; ".join(unit.limitations)
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.CALLOUT,
                text=header,
                native_block_id=f"media:unit:{index}:coverage",
                source_locator=locator,
            )
        )
        for ordinal, fragment in enumerate(unit.fragments, start=1):
            blocks.append(
                DocumentBlock(
                    kind=DocumentBlockKind.TABLE
                    if fragment.kind == "table"
                    else DocumentBlockKind.PARAGRAPH,
                    text=f"Derived {fragment.kind}:\n{fragment.text}",
                    native_block_id=f"media:unit:{index}:fragment:{ordinal}",
                    source_locator=locator,
                )
            )
    attrs = [
        ("media_occurrence_digest", occurrence.digest),
        ("media_original_digest", occurrence.inspection.content_digest),
        ("media_source_revision", occurrence.source_revision),
        ("media_interpretation_digest", interpretation.digest),
        ("media_profile_digest", interpretation.profile_digest),
        ("media_processor", interpretation.processor),
        ("media_provenance", "machine-derived; not human-authored text or independent witness"),
        ("media_original_locator", occurrence.source_locator),
    ]
    if occurrence.uploader_locator:
        attrs.append(("media_uploader_locator", occurrence.uploader_locator))
    if occurrence.parent_locator:
        attrs.append(("media_parent_locator", occurrence.parent_locator))
    return DocumentOccurrence(
        tenant_id=occurrence.tenant_id,
        source_instance_id=occurrence.source_instance_id,
        document_key="media/" + quote(occurrence.media_key, safe=""),
        revision_key="interpretation:" + interpretation.digest,
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=occurrence.title,
        source_locator=occurrence.source_locator,
        mime_type=occurrence.inspection.mime_type,
        source_created_at=occurrence.source_created_at,
        # Capture/extraction time must not become a source/event date. A clip may have
        # several speakers; uploader attribution is kept separately from authorship.
        author_locator=None,
        access=occurrence.access,
        entitlement=occurrence.entitlement,
        raw_content_digest=occurrence.inspection.content_digest,
        blocks=tuple(blocks),
        attributes=tuple(attrs),
    )
