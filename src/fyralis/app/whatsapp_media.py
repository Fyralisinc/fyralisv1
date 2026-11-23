"""Stored-Evidence rendering and final control contracts for WhatsApp media."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.evidence import Evidence
from fyralis.foundation import Contract, EvidenceId, PrincipalContext

Sha256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=8_192, pattern=r"\S")]


def whatsapp_media_job_id_v1(event_id: str) -> str:
    return hashlib.sha256(
        b"fyralis-whatsapp-media-job-v1\x00" + event_id.encode("ascii")
    ).hexdigest()


def whatsapp_media_reply_id_v1(event_id: str) -> str:
    return hashlib.sha256(
        b"fyralis-whatsapp-media-reply-v1\x00" + event_id.encode("ascii")
    ).hexdigest()


def whatsapp_media_question_body_digest_v1(
    *,
    message_caption: str,
    question: str,
    evidence_ids: tuple[EvidenceId, ...],
    principal: PrincipalContext,
) -> str:
    """Bind one media Ask submission to its exact caption, authority and stored Evidence."""

    canonical = json.dumps(
        {
            "caption": message_caption,
            "question": question,
            "context_evidence_ids": list(evidence_ids),
            "principal": principal.model_dump(mode="json"),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


class WhatsAppGatewayMediaReplyV1(Contract):
    """One final reply whose readable content was reread from native Evidence."""

    schema_version: Literal["whatsapp-gateway-media-reply-v1"] = "whatsapp-gateway-media-reply-v1"
    reply_id: Sha256
    media_job_id: Sha256
    event_id: Sha256
    tenant_id: NonBlank
    installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    provider_message_id: NonBlank
    chat_jid: NonBlank
    reply_kind: Literal["stored_reading", "unsupported", "unavailable"]
    media_kind: Literal["audio", "image", "pdf", "video", "unknown"]
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(max_length=272)] = ()
    reply_text: Annotated[str, Field(min_length=1, max_length=8_192)]
    produced_at: datetime

    @field_validator("produced_at")
    @classmethod
    def produced_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("produced_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def identities_and_source_match(self) -> WhatsAppGatewayMediaReplyV1:
        if self.reply_id != whatsapp_media_reply_id_v1(self.event_id):
            raise ValueError("reply_id does not match the source event")
        if self.media_job_id != whatsapp_media_job_id_v1(self.event_id):
            raise ValueError("media_job_id does not match the source event")
        if (self.reply_kind == "stored_reading") != bool(self.evidence_ids):
            raise ValueError("only a stored reading carries Evidence IDs")
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("media Evidence IDs must be unique")
        return self


def render_stored_media_evidence_v1(
    *,
    media_kind: Literal["audio", "image", "pdf"],
    expected_evidence_ids: tuple[EvidenceId, ...],
    evidence: tuple[Evidence, ...],
) -> str:
    """Render only authorized persisted Evidence; provider output is not accepted."""

    if not evidence or tuple(item.evidence_id for item in evidence) != expected_evidence_ids:
        raise ValueError("stored media rendering requires authorized Evidence")
    fragments: list[str] = []
    for item in evidence:
        text = item.candidate.content.replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            continue
        label = ""
        locator = item.candidate.source_locator
        if media_kind == "pdf" and "#page=" in locator:
            label = f"Page {locator.rsplit('#page=', 1)[1]}: "
        fragments.append(label + text)
    if not fragments:
        raise ValueError("authorized Evidence contains no readable media content")
    heading = {"audio": "Audio", "image": "Image", "pdf": "PDF"}[media_kind]
    prefix = f"Fyralis processed the {heading.lower()} and stored this reading:\n"
    suffix = "\n\nThis is a machine-derived source reading and may be incomplete."
    available = 8_192 - len(prefix) - len(suffix)
    body = "\n\n".join(fragments)
    if len(body) > available:
        body = body[: max(0, available - 1)].rstrip() + "…"
    return prefix + body + suffix


__all__ = [
    "WhatsAppGatewayMediaReplyV1",
    "render_stored_media_evidence_v1",
    "whatsapp_media_job_id_v1",
    "whatsapp_media_question_body_digest_v1",
    "whatsapp_media_reply_id_v1",
]
