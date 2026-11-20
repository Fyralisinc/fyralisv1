"""Industry-neutral source readings. These values confer no processing/read authority."""

import hashlib
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.evidence import DocumentEntitlement
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonEmpty = Annotated[str, Field(min_length=1, max_length=4096)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class MediaInspection(Contract):
    kind: Literal["audio", "image", "pdf"]
    mime_type: NonEmpty
    extension: NonEmpty
    content_digest: Digest
    content_length: Annotated[int, Field(ge=1, le=12_000_000)]
    unit_count: Annotated[int, Field(ge=1, le=8)]
    audio_seconds: Annotated[float, Field(gt=0, le=180, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def coherent(self) -> "MediaInspection":
        if (self.kind == "audio") != (self.audio_seconds is not None):
            raise ValueError("only audio has decoded audio duration")
        if self.kind != "pdf" and self.unit_count != 1:
            raise ValueError("image and audio use one whole-original source unit")
        return self


class MediaOccurrence(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    media_key: NonEmpty
    source_revision: NonEmpty
    title: NonEmpty
    source_locator: NonEmpty
    uploader_locator: NonEmpty | None = None
    parent_locator: NonEmpty | None = None
    captured_at: datetime
    source_created_at: datetime | None = None
    access: AccessLabel
    entitlement: DocumentEntitlement
    raw_object_key: Annotated[str, Field(pattern=r"^raw/v3/[a-f0-9]{64}$")]
    inspection: MediaInspection

    @model_validator(mode="after")
    def coherent(self) -> "MediaOccurrence":
        if self.tenant_id != self.access.tenant_id:
            raise ValueError("media and access tenants must agree")
        if any(
            t is not None and t.tzinfo is None for t in (self.captured_at, self.source_created_at)
        ):
            raise ValueError("media timestamps must be timezone-aware")
        return self

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


class MediaPosition(Contract):
    """No guessed word timestamps or image boxes: whole original or exact PDF page."""

    kind: Literal["whole", "page"]
    page: Annotated[int, Field(ge=1, le=8)] | None = None

    @model_validator(mode="after")
    def coherent(self) -> "MediaPosition":
        if (self.kind == "page") != (self.page is not None):
            raise ValueError("only page positions have a page number")
        return self


class MediaFragment(Contract):
    kind: Literal["text", "table", "observation"]
    text: Annotated[str, Field(min_length=1, max_length=16000)]

    @model_validator(mode="after")
    def nonblank(self) -> "MediaFragment":
        if not self.text.strip():
            raise ValueError("media fragments cannot be blank")
        return self


class MediaUnitReading(Contract):
    position: MediaPosition
    coverage: Literal["complete", "limited", "unreadable", "empty"]
    limitations: Annotated[tuple[NonEmpty, ...], Field(max_length=16)]
    fragments: Annotated[tuple[MediaFragment, ...], Field(max_length=32)]

    @model_validator(mode="after")
    def coherent(self) -> "MediaUnitReading":
        if self.coverage in {"limited", "unreadable"} and not self.limitations:
            raise ValueError("limited/unreadable readings must disclose limitations")
        if self.coverage in {"unreadable", "empty"} and self.fragments:
            raise ValueError("unreadable/empty units cannot claim readable fragments")
        if self.coverage in {"complete", "limited"} and not self.fragments:
            raise ValueError("readable units require fragments")
        return self


class MediaUsage(Contract):
    request_id: NonEmpty | None
    model: NonEmpty
    reported_model: NonEmpty | None
    input_tokens: Annotated[int, Field(ge=0)] | None
    output_tokens: Annotated[int, Field(ge=0)] | None
    audio_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    image_count: Annotated[int, Field(ge=0)]
    pdf_pages: Annotated[int, Field(ge=0)]


class MediaInterpretation(Contract):
    occurrence_digest: Digest
    profile_digest: Digest
    processor: NonEmpty
    usage: MediaUsage
    units: Annotated[tuple[MediaUnitReading, ...], Field(min_length=1, max_length=8)]

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def validate_original(self, occurrence: MediaOccurrence) -> None:
        if occurrence.digest != self.occurrence_digest:
            raise ValueError("interpretation belongs to another original occurrence")
        expected = (
            tuple(
                MediaPosition(kind="page", page=n)
                for n in range(1, occurrence.inspection.unit_count + 1)
            )
            if occurrence.inspection.kind == "pdf"
            else (MediaPosition(kind="whole"),)
        )
        if tuple(u.position for u in self.units) != expected:
            raise ValueError("interpretation must account for each original unit exactly once")
        if sum(len(f.text) for u in self.units for f in u.fragments) > 64000:
            raise ValueError("media reading exceeds bounded total output")
