from __future__ import annotations

import base64
import binascii
import hashlib
import json
import math
import unicodedata
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic import ValidationError

from .client import fireflies_transcript_query_digest_v1
from .errors import FirefliesNormalizationError
from .types import (
    FirefliesMeetingAttendanceV1,
    FirefliesMeetingAttendeeV1,
    FirefliesMeetingDossierV1,
    FirefliesMeetingHeaderV1,
    FirefliesMeetingSentenceV1,
    FirefliesMeetingSpeakerV1,
    FirefliesNormalizationLimitsV1,
    FirefliesProviderAnalysisV1,
    FirefliesTranscriptSectionV1,
)

_CAPTURE_FIELDS = frozenset(
    {
        "authority_sha256",
        "discovered_created_at_milliseconds",
        "installation_generation",
        "operation_name",
        "provider_response_base64",
        "provider_response_sha256",
        "query_sha256",
        "schema_version",
        "transcript_id",
        "variables",
    }
)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _closed_json(raw: bytes, *, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise FirefliesNormalizationError(f"invalid {label} JSON") from error
    if type(value) is not dict:
        raise FirefliesNormalizationError(f"invalid {label} object")
    return value


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise FirefliesNormalizationError(f"invalid {label}")
    return value


def _array(value: object, *, label: str) -> list[object]:
    if type(value) is not list:
        raise FirefliesNormalizationError(f"invalid {label}")
    return value


def _optional_array(value: object, *, label: str) -> list[object]:
    if value is None:
        return []
    return _array(value, label=label)


def _text(value: object, *, label: str, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if type(value) is not str:
        raise FirefliesNormalizationError(f"invalid {label}")
    normalized = unicodedata.normalize("NFC", value)
    if not optional and not normalized.strip():
        raise FirefliesNormalizationError(f"invalid {label}")
    return normalized


def _texts(value: object, *, label: str) -> tuple[str, ...]:
    result: list[str] = []
    for raw in _optional_array(value, label=label):
        item = _text(raw, label=label)
        assert item is not None
        result.append(item)
    return tuple(result)


def _number(value: object, *, label: str) -> float:
    if type(value) not in {int, float}:
        raise FirefliesNormalizationError(f"invalid {label}")
    result = float(cast(int | float, value))
    if not math.isfinite(result) or result < 0:
        raise FirefliesNormalizationError(f"invalid {label}")
    return result


def _integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise FirefliesNormalizationError(f"invalid {label}")
    return value


def _boolean(value: object, *, label: str) -> bool:
    if type(value) is not bool:
        raise FirefliesNormalizationError(f"invalid {label}")
    return value


def _optional_boolean(value: object, *, label: str) -> bool | None:
    if value is None:
        return None
    return _boolean(value, label=label)


def _timestamp(value: object) -> datetime:
    raw = _text(value, label="meeting dateString")
    assert raw is not None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise FirefliesNormalizationError("invalid meeting dateString") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FirefliesNormalizationError("invalid meeting dateString")
    return parsed.astimezone(UTC)


def _optional_object(value: object, *, label: str) -> dict[str, object] | None:
    if value is None:
        return None
    return _object(value, label=label)


def _attendees(value: object) -> tuple[FirefliesMeetingAttendeeV1, ...]:
    return tuple(
        FirefliesMeetingAttendeeV1(
            display_name=_text(
                item.get("displayName"), label="attendee display name", optional=True
            ),
            email=_text(item.get("email"), label="attendee email", optional=True),
            phone_number=_text(item.get("phoneNumber"), label="attendee phone", optional=True),
            name=_text(item.get("name"), label="attendee name", optional=True),
            location=_text(item.get("location"), label="attendee location", optional=True),
        )
        for item in (
            _object(raw, label="meeting attendee")
            for raw in _optional_array(value, label="meeting attendees")
        )
    )


def _attendance(value: object) -> tuple[FirefliesMeetingAttendanceV1, ...]:
    result: list[FirefliesMeetingAttendanceV1] = []
    for raw in _optional_array(value, label="meeting attendance"):
        item = _object(raw, label="meeting attendance item")
        joined = _number(item.get("join_time"), label="attendance join time")
        left = _number(item.get("leave_time"), label="attendance leave time")
        if left < joined:
            raise FirefliesNormalizationError("invalid attendance interval")
        result.append(
            FirefliesMeetingAttendanceV1(
                name=_text(item.get("name"), label="attendance name", optional=True),
                join_time_seconds=joined,
                leave_time_seconds=left,
            )
        )
    return tuple(result)


def _speakers(value: object) -> tuple[FirefliesMeetingSpeakerV1, ...]:
    result: list[FirefliesMeetingSpeakerV1] = []
    seen: set[int] = set()
    for raw in _optional_array(value, label="speakers"):
        item = _object(raw, label="speaker")
        raw_id = item.get("id")
        speaker_id = None if raw_id is None else _integer(raw_id, label="speaker ID")
        if speaker_id is not None and speaker_id in seen:
            raise FirefliesNormalizationError("duplicate speaker ID")
        if speaker_id is not None:
            seen.add(speaker_id)
        result.append(
            FirefliesMeetingSpeakerV1(
                speaker_id=speaker_id,
                name=_text(item.get("name"), label="speaker name", optional=True),
            )
        )
    return tuple(result)


def _sentences(
    value: object, limits: FirefliesNormalizationLimitsV1
) -> tuple[FirefliesMeetingSentenceV1, ...]:
    # Fireflies returns null while a transcript has no sentence body yet.
    raw_values = _optional_array(value, label="sentences")
    if len(raw_values) > limits.max_sentences:
        raise FirefliesNormalizationError("sentence bound exceeded")
    result: list[FirefliesMeetingSentenceV1] = []
    prior_index = -1
    prior_start = 0.0
    for raw in raw_values:
        item = _object(raw, label="sentence")
        index = _integer(item.get("index"), label="sentence index")
        if index <= prior_index:
            raise FirefliesNormalizationError("sentence index is not strictly increasing")
        start = _number(item.get("start_time"), label="sentence start time")
        end = _number(item.get("end_time"), label="sentence end time")
        if end < start or (result and start < prior_start):
            raise FirefliesNormalizationError("sentence time is invalid")
        raw_speaker_id = item.get("speaker_id")
        result.append(
            FirefliesMeetingSentenceV1(
                index=index,
                speaker_id=(
                    None
                    if raw_speaker_id is None
                    else _integer(raw_speaker_id, label="sentence speaker ID")
                ),
                speaker_name=_text(
                    item.get("speaker_name"), label="sentence speaker name", optional=True
                ),
                text=cast(str, _text(item.get("text"), label="sentence text")),
                raw_text=_text(item.get("raw_text"), label="sentence raw text", optional=True),
                start_time_seconds=start,
                end_time_seconds=end,
            )
        )
        prior_index = index
        prior_start = start
    return tuple(result)


def _clock(seconds: float) -> str:
    milliseconds = round(seconds * 1_000)
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1_000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}.{millis:03d}"


def _line(sentence: FirefliesMeetingSentenceV1, *, raw: bool = False) -> str:
    speaker = sentence.speaker_name or "Unknown speaker"
    text = sentence.raw_text if raw else sentence.text
    if text is None:
        text = sentence.text
    return f"[{_clock(sentence.start_time_seconds)}] {speaker}: {text}"


def _sections(
    transcript_id: str,
    sentences: tuple[FirefliesMeetingSentenceV1, ...],
    limits: FirefliesNormalizationLimitsV1,
) -> tuple[FirefliesTranscriptSectionV1, ...]:
    if not sentences:
        return ()
    spans: list[tuple[FirefliesMeetingSentenceV1, ...]] = []
    current: list[FirefliesMeetingSentenceV1] = []
    current_length = 0
    target_minimum = limits.max_section_characters // 2
    for sentence in sentences:
        rendered = _line(sentence)
        if len(rendered) > limits.max_section_characters:
            raise FirefliesNormalizationError("single sentence exceeds section bound")
        if (
            sentence.end_time_seconds - sentence.start_time_seconds
            > limits.max_section_duration_seconds
        ):
            raise FirefliesNormalizationError("single sentence exceeds section duration bound")
        addition = len(rendered) + (1 if current else 0)
        speaker_changed = bool(current) and (
            current[-1].speaker_id,
            current[-1].speaker_name,
        ) != (sentence.speaker_id, sentence.speaker_name)
        duration_exceeded = bool(current) and (
            sentence.end_time_seconds - current[0].start_time_seconds
            > limits.max_section_duration_seconds
        )
        if current and (
            current_length + addition > limits.max_section_characters
            or duration_exceeded
            or (speaker_changed and current_length >= target_minimum)
        ):
            spans.append(tuple(current))
            current = []
            current_length = 0
            addition = len(rendered)
        current.append(sentence)
        current_length += addition
    if current:
        spans.append(tuple(current))
    if len(spans) > limits.max_sections:
        raise FirefliesNormalizationError("transcript section bound exceeded")

    identities = [
        "fireflies-section-v1-"
        + hashlib.sha256(
            f"{transcript_id}\0{span[0].index}\0{span[-1].index}".encode()
        ).hexdigest()[:32]
        for span in spans
    ]
    result: list[FirefliesTranscriptSectionV1] = []
    for ordinal, span in enumerate(spans):
        displayed_lines = tuple(_line(sentence) for sentence in span)
        content = "\n".join(displayed_lines)
        raw_lines = tuple(_line(sentence, raw=True) for sentence in span)
        raw_content = "\n".join(raw_lines) if raw_lines != displayed_lines else None
        labels = tuple(
            dict.fromkeys(sentence.speaker_name or "Unknown speaker" for sentence in span)
        )
        revision_basis = [item.model_dump(mode="json") for item in span]
        result.append(
            FirefliesTranscriptSectionV1(
                ordinal=ordinal,
                section_id=identities[ordinal],
                section_revision_digest=_digest(revision_basis),
                first_sentence_index=span[0].index,
                last_sentence_index=span[-1].index,
                start_time_seconds=span[0].start_time_seconds,
                end_time_seconds=span[-1].end_time_seconds,
                speaker_labels=labels,
                content=content,
                raw_content=raw_content,
                previous_section_id=identities[ordinal - 1] if ordinal else None,
                next_section_id=identities[ordinal + 1] if ordinal + 1 < len(spans) else None,
            )
        )
    return tuple(result)


def _analysis(
    value: object, *, transcript_revision_digest: str
) -> FirefliesProviderAnalysisV1 | None:
    item = _optional_object(value, label="summary")
    if item is None:
        return None
    return FirefliesProviderAnalysisV1(
        derived_from_transcript_revision_digest=transcript_revision_digest,
        keywords=_texts(item.get("keywords"), label="summary keywords"),
        action_items=_text(item.get("action_items"), label="summary action items", optional=True),
        outline=_text(item.get("outline"), label="summary outline", optional=True),
        overview=_text(item.get("overview"), label="summary overview", optional=True),
        shorthand_bullet=_text(
            item.get("shorthand_bullet"), label="summary shorthand bullet", optional=True
        ),
        notes=_text(item.get("notes"), label="summary notes", optional=True),
        gist=_text(item.get("gist"), label="summary gist", optional=True),
        bullet_gist=_text(item.get("bullet_gist"), label="summary bullet gist", optional=True),
        short_summary=_text(
            item.get("short_summary"), label="summary short summary", optional=True
        ),
        short_overview=_text(
            item.get("short_overview"), label="summary short overview", optional=True
        ),
        meeting_type=_text(item.get("meeting_type"), label="summary meeting type", optional=True),
        topics_discussed=_texts(item.get("topics_discussed"), label="summary topics"),
        transcript_chapters=_texts(item.get("transcript_chapters"), label="summary chapters"),
    )


def normalize_fireflies_transcript_capture_v1(
    raw_capture: bytes,
    *,
    limits: FirefliesNormalizationLimitsV1 | None = None,
    approved_from_date: datetime | None = None,
    approved_to_date: datetime | None = None,
) -> FirefliesMeetingDossierV1:
    if (approved_from_date is None) != (approved_to_date is None):
        raise FirefliesNormalizationError("incomplete approved Fireflies window")
    if (
        approved_from_date is not None
        and approved_to_date is not None
        and (
            approved_from_date.tzinfo is None
            or approved_from_date.utcoffset() is None
            or approved_to_date.tzinfo is None
            or approved_to_date.utcoffset() is None
            or approved_from_date >= approved_to_date
        )
    ):
        raise FirefliesNormalizationError("invalid approved Fireflies window")
    limits = limits or FirefliesNormalizationLimitsV1()
    capture = _closed_json(raw_capture, label="Fireflies raw capture")
    if (
        frozenset(capture) != _CAPTURE_FIELDS
        or capture.get("schema_version") != "fireflies-raw-transcript-capture-v1"
    ):
        raise FirefliesNormalizationError("invalid Fireflies raw capture fields")
    if capture.get("operation_name") != "FyralisFirefliesTranscriptV1":
        raise FirefliesNormalizationError("invalid Fireflies operation")
    if capture.get("query_sha256") != fireflies_transcript_query_digest_v1():
        raise FirefliesNormalizationError("Fireflies query digest mismatch")
    transcript_id = _text(capture.get("transcript_id"), label="capture transcript ID")
    assert transcript_id is not None
    authority_digest = _text(capture.get("authority_sha256"), label="capture authority digest")
    assert authority_digest is not None
    if len(authority_digest) != 64 or any(
        character not in "0123456789abcdef" for character in authority_digest
    ):
        raise FirefliesNormalizationError("invalid capture authority digest")
    variables = _object(capture.get("variables"), label="capture variables")
    if variables != {"transcriptId": transcript_id}:
        raise FirefliesNormalizationError("Fireflies variables do not match transcript")
    encoded = _text(capture.get("provider_response_base64"), label="provider response")
    assert encoded is not None
    try:
        provider_raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise FirefliesNormalizationError("invalid provider response encoding") from error
    provider_digest = hashlib.sha256(provider_raw).hexdigest()
    if capture.get("provider_response_sha256") != provider_digest:
        raise FirefliesNormalizationError("Fireflies provider response digest mismatch")

    provider = _closed_json(provider_raw, label="Fireflies provider response")
    if frozenset(provider) != {"data"}:
        raise FirefliesNormalizationError("invalid Fireflies provider response fields")
    data = _object(provider.get("data"), label="provider data")
    if frozenset(data) != {"transcript"}:
        raise FirefliesNormalizationError("invalid Fireflies provider data")
    transcript = _object(data.get("transcript"), label="provider transcript")
    if _text(transcript.get("id"), label="provider transcript ID") != transcript_id:
        raise FirefliesNormalizationError("provider transcript ID mismatch")

    meeting_info = _object(transcript.get("meeting_info"), label="meeting info")
    summary_status = _text(meeting_info.get("summary_status"), label="summary status")
    if summary_status not in {"processing", "processed", "failed", "skipped"}:
        raise FirefliesNormalizationError("unknown summary status")
    user = _optional_object(transcript.get("user"), label="provider user")
    channels = tuple(
        cast(str, _text(_object(item, label="channel").get("id"), label="channel ID"))
        for item in _optional_array(transcript.get("channels"), label="channels")
    )
    meeting_started_at = _timestamp(transcript.get("dateString"))
    provider_date = _number(transcript.get("date"), label="meeting date")
    discovered_date = _integer(
        capture.get("discovered_created_at_milliseconds"), label="discovered created time"
    )
    if not provider_date.is_integer() or int(provider_date) != discovered_date:
        raise FirefliesNormalizationError("meeting date does not match discovery date")
    if approved_from_date is None or approved_to_date is None:
        precise_start_milliseconds = round(meeting_started_at.timestamp() * 1_000)
        if abs(precise_start_milliseconds - discovered_date) > 5 * 60 * 1_000:
            raise FirefliesNormalizationError("meeting date does not match discovery date")
    else:
        discovered_at = datetime.fromtimestamp(discovered_date / 1_000, tz=UTC)
        if not (
            approved_from_date <= discovered_at < approved_to_date
            and approved_from_date <= meeting_started_at < approved_to_date
        ):
            raise FirefliesNormalizationError("meeting date is outside the approved window")
    header = FirefliesMeetingHeaderV1(
        title=cast(str, _text(transcript.get("title"), label="meeting title")),
        organizer_email=_text(
            transcript.get("organizer_email"), label="organizer email", optional=True
        ),
        provider_user_id=(
            _text(user.get("user_id"), label="provider user ID", optional=True) if user else None
        ),
        provider_user_email=(
            _text(user.get("email"), label="provider user email", optional=True) if user else None
        ),
        provider_user_name=(
            _text(user.get("name"), label="provider user name", optional=True) if user else None
        ),
        participant_emails=_texts(transcript.get("participants"), label="participants"),
        fireflies_user_emails=_texts(transcript.get("fireflies_users"), label="Fireflies users"),
        workspace_user_emails=_texts(transcript.get("workspace_users"), label="workspace users"),
        attendees=_attendees(transcript.get("meeting_attendees")),
        attendance=_attendance(transcript.get("meeting_attendance")),
        meeting_started_at=meeting_started_at,
        duration_minutes=_number(transcript.get("duration"), label="meeting duration"),
        calendar_series_id=_text(
            transcript.get("calendar_id"), label="calendar series ID", optional=True
        ),
        calendar_occurrence_id=_text(
            transcript.get("cal_id"), label="calendar occurrence ID", optional=True
        ),
        calendar_type=_text(transcript.get("calendar_type"), label="calendar type", optional=True),
        meeting_link=_text(transcript.get("meeting_link"), label="meeting link", optional=True),
        transcript_url=_text(
            transcript.get("transcript_url"), label="transcript URL", optional=True
        ),
        channel_ids=channels,
        privacy=_text(transcript.get("privacy"), label="privacy", optional=True),
        summary_status=cast(
            Literal["processing", "processed", "failed", "skipped"], summary_status
        ),
        fred_joined=_optional_boolean(meeting_info.get("fred_joined"), label="Fred joined"),
        silent_meeting=_boolean(meeting_info.get("silent_meeting"), label="silent meeting"),
        is_live=_boolean(transcript.get("is_live"), label="live meeting state"),
    )
    speakers = _speakers(transcript.get("speakers"))
    if "sentences" not in transcript:
        raise FirefliesNormalizationError("invalid sentences")
    sentences = _sentences(transcript["sentences"], limits)
    sections = _sections(transcript_id, sentences, limits)
    transcript_basis = {
        "header": header.model_dump(mode="json", exclude={"privacy", "summary_status"}),
        "sentences": [item.model_dump(mode="json") for item in sentences],
        "speakers": [item.model_dump(mode="json") for item in speakers],
        "transcript_id": transcript_id,
    }
    transcript_digest = _digest(transcript_basis)
    analysis = _analysis(transcript.get("summary"), transcript_revision_digest=transcript_digest)
    analysis_digest = _digest(analysis.model_dump(mode="json")) if analysis else None
    dossier_digest = _digest(
        {
            "analysis_revision_digest": analysis_digest,
            "privacy": header.privacy,
            "summary_status": header.summary_status,
            "transcript_revision_digest": transcript_digest,
        }
    )
    try:
        return FirefliesMeetingDossierV1(
            transcript_id=transcript_id,
            installation_generation=_integer(
                capture.get("installation_generation"), label="installation generation"
            ),
            discovered_created_at_milliseconds=discovered_date,
            authority_digest=authority_digest,
            provider_response_digest=provider_digest,
            raw_capture_digest=hashlib.sha256(raw_capture).hexdigest(),
            header=header,
            speakers=speakers,
            sentences=sentences,
            transcript_sections=sections,
            provider_analysis=analysis,
            transcript_revision_digest=transcript_digest,
            analysis_revision_digest=analysis_digest,
            dossier_digest=dossier_digest,
        )
    except ValidationError as error:
        raise FirefliesNormalizationError("invalid Fireflies meeting dossier") from error
