from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors import (
    FirefliesNormalizationError,
    FirefliesNormalizationLimitsV1,
    fireflies_transcript_query_digest_v1,
    normalize_fireflies_transcript_capture_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"


def _provider() -> dict[str, object]:
    return json.loads((FIXTURES / "transcript_full.json").read_bytes())


def _capture(provider: dict[str, object]) -> bytes:
    raw = json.dumps(provider, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    return json.dumps(
        {
            "authority_sha256": "a" * 64,
            "discovered_created_at_milliseconds": transcript["date"],  # type: ignore[index]
            "installation_generation": 3,
            "operation_name": "FyralisFirefliesTranscriptV1",
            "provider_response_base64": base64.b64encode(raw).decode("ascii"),
            "provider_response_sha256": hashlib.sha256(raw).hexdigest(),
            "query_sha256": fireflies_transcript_query_digest_v1(),
            "schema_version": "fireflies-raw-transcript-capture-v1",
            "transcript_id": transcript["id"],  # type: ignore[index]
            "variables": {"transcriptId": transcript["id"]},  # type: ignore[index]
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def test_normalization_builds_typed_dossier_and_attributed_analysis() -> None:
    result = normalize_fireflies_transcript_capture_v1(_capture(_provider()))

    assert result.transcript_id == "meeting-synthetic-001"
    assert result.header.title == "Synthetic launch review"
    assert result.header.calendar_series_id == "calendar-series-synthetic"
    assert result.header.calendar_occurrence_id == "calendar-event-synthetic-001"
    assert result.header.summary_status == "processed"
    assert result.header.privacy == "participants"
    assert result.header.channel_ids == ("channel-synthetic",)
    assert result.header.participant_emails == (
        "operator@example.invalid",
        "guest@example.invalid",
    )
    assert len(result.sentences) == 1
    assert result.sentences[0].text == "We approved the synthetic launch checkpoint."
    assert result.sentences[0].raw_text == result.sentences[0].text
    assert len(result.transcript_sections) == 1
    assert "Synthetic Operator: We approved" in result.transcript_sections[0].content
    assert result.provider_analysis is not None
    assert result.provider_analysis.content_authority == "provider_generated_analysis"
    assert result.provider_analysis.generated_by == "fireflies"
    assert (
        result.provider_analysis.derived_from_transcript_revision_digest
        == result.transcript_revision_digest
    )
    assert result.provider_analysis.action_items is not None
    assert "Synthetic Operator will publish" in result.provider_analysis.action_items
    assert result.transcript_revision_digest != result.analysis_revision_digest
    assert len(result.dossier_digest) == 64
    assert result.authority_digest == "a" * 64
    assert result.provider_response_digest != result.raw_capture_digest


def test_normalization_accepts_distinct_precise_start_inside_approved_window() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["dateString"] = "2026-10-28T19:02:17.000Z"  # type: ignore[index]
    start = datetime(2026, 10, 28, tzinfo=UTC)
    end = datetime(2026, 10, 29, tzinfo=UTC)

    result = normalize_fireflies_transcript_capture_v1(
        _capture(provider), approved_from_date=start, approved_to_date=end
    )

    assert result.header.meeting_started_at == datetime(2026, 10, 28, 19, 2, 17, tzinfo=UTC)

    transcript["dateString"] = "2026-10-29T00:00:00.000Z"  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="approved window"):
        normalize_fireflies_transcript_capture_v1(
            _capture(provider), approved_from_date=start, approved_to_date=end
        )


def test_normalization_accepts_bounded_provider_start_time_skew() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["dateString"] = "2026-10-28T18:58:11.000Z"  # type: ignore[index]

    result = normalize_fireflies_transcript_capture_v1(_capture(provider))

    assert result.header.meeting_started_at == datetime(
        2026, 10, 28, 18, 58, 11, tzinfo=UTC
    )

    transcript["dateString"] = "2026-10-28T18:53:59.000Z"  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="meeting date"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


def test_normalization_preserves_nullable_fred_joined_without_coercion() -> None:
    present = normalize_fireflies_transcript_capture_v1(_capture(_provider()))
    provider = _provider()
    meeting_info = provider["data"]["transcript"]["meeting_info"]  # type: ignore[index]
    meeting_info["fred_joined"] = None  # type: ignore[index]

    unknown = normalize_fireflies_transcript_capture_v1(_capture(provider))

    assert present.header.fred_joined is True
    assert unknown.header.fred_joined is None
    assert unknown.header.model_dump(mode="json")["fred_joined"] is None
    assert unknown.transcript_revision_digest != present.transcript_revision_digest

    meeting_info["fred_joined"] = "false"  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="Fred joined"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


def test_normalization_preserves_keyword_list_and_rejects_scalar_keyword_shape() -> None:
    provider = _provider()
    summary = provider["data"]["transcript"]["summary"]  # type: ignore[index]
    summary["keywords"] = ["launch", "checkpoint"]  # type: ignore[index]

    listed = normalize_fireflies_transcript_capture_v1(_capture(provider))

    assert listed.provider_analysis is not None
    assert listed.provider_analysis.keywords == ("launch", "checkpoint")

    summary["keywords"] = None  # type: ignore[index]
    absent = normalize_fireflies_transcript_capture_v1(_capture(provider))
    assert absent.provider_analysis is not None
    assert absent.provider_analysis.keywords == ()

    summary["keywords"] = "launch, checkpoint"  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="summary keywords"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


def test_long_unicode_transcript_sections_are_bounded_ordered_and_replay_stable() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": index,
            "speaker_name": "Ásha" if index % 2 == 0 else "李雷",
            "speaker_id": index % 2,
            "text": f"Café 🚀 decision {index}: " + ("λ" * 90),
            "raw_text": f"Cafe decision {index}: " + ("l" * 90),
            "start_time": float(index * 5),
            "end_time": float(index * 5 + 4),
        }
        for index in range(120)
    ]
    limits = FirefliesNormalizationLimitsV1(
        max_sentences=1_000,
        max_sections=1_000,
        max_section_characters=700,
    )

    first = normalize_fireflies_transcript_capture_v1(_capture(provider), limits=limits)
    second = normalize_fireflies_transcript_capture_v1(_capture(provider), limits=limits)

    assert first == second
    assert len(first.transcript_sections) > 20
    assert all(len(section.content) <= 700 for section in first.transcript_sections)
    assert [section.ordinal for section in first.transcript_sections] == list(
        range(len(first.transcript_sections))
    )
    assert first.transcript_sections[0].previous_section_id is None
    assert first.transcript_sections[-1].next_section_id is None
    for left, right in zip(first.transcript_sections, first.transcript_sections[1:], strict=False):
        assert left.next_section_id == right.section_id
        assert right.previous_section_id == left.section_id


def test_section_duration_is_bounded_independently_from_character_count() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": index,
            "speaker_name": "Speaker A",
            "speaker_id": 1,
            "text": f"Statement {index}.",
            "raw_text": None,
            "start_time": float(index * 600),
            "end_time": float(index * 600 + 30),
        }
        for index in range(5)
    ]
    result = normalize_fireflies_transcript_capture_v1(
        _capture(provider),
        limits=FirefliesNormalizationLimitsV1(
            max_section_characters=8_000,
            max_section_duration_seconds=900,
        ),
    )

    assert [
        (item.first_sentence_index, item.last_sentence_index) for item in result.transcript_sections
    ] == [
        (0, 1),
        (2, 3),
        (4, 4),
    ]

    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": 0,
            "speaker_name": "Speaker A",
            "speaker_id": 1,
            "text": "One overlong statement.",
            "raw_text": None,
            "start_time": 0.0,
            "end_time": 901.0,
        }
    ]
    with pytest.raises(FirefliesNormalizationError, match="section duration"):
        normalize_fireflies_transcript_capture_v1(
            _capture(provider),
            limits=FirefliesNormalizationLimitsV1(max_section_duration_seconds=900),
        )


def test_semantic_digest_is_stable_while_exact_custody_digest_tracks_raw_bytes() -> None:
    provider = _provider()
    compact_capture = _capture(provider)
    raw_provider = json.dumps(provider, ensure_ascii=False, indent=2).encode()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    expanded_capture = json.dumps(
        {
            "authority_sha256": "a" * 64,
            "discovered_created_at_milliseconds": transcript["date"],  # type: ignore[index]
            "installation_generation": 3,
            "operation_name": "FyralisFirefliesTranscriptV1",
            "provider_response_base64": base64.b64encode(raw_provider).decode("ascii"),
            "provider_response_sha256": hashlib.sha256(raw_provider).hexdigest(),
            "query_sha256": fireflies_transcript_query_digest_v1(),
            "schema_version": "fireflies-raw-transcript-capture-v1",
            "transcript_id": transcript["id"],  # type: ignore[index]
            "variables": {"transcriptId": transcript["id"]},  # type: ignore[index]
        },
        indent=2,
    ).encode()

    compact = normalize_fireflies_transcript_capture_v1(compact_capture)
    expanded = normalize_fireflies_transcript_capture_v1(expanded_capture)

    assert compact.transcript_revision_digest == expanded.transcript_revision_digest
    assert compact.analysis_revision_digest == expanded.analysis_revision_digest
    assert compact.dossier_digest == expanded.dossier_digest
    assert compact.provider_response_digest != expanded.provider_response_digest
    assert compact.raw_capture_digest != expanded.raw_capture_digest


def test_edit_changes_only_affected_section_revision_when_boundaries_are_stable() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": index,
            "speaker_name": "Speaker A",
            "speaker_id": 1,
            "text": f"Stable sentence {index}." + (" x" * 18),
            "raw_text": f"Raw sentence {index}.",
            "start_time": float(index * 10),
            "end_time": float(index * 10 + 8),
        }
        for index in range(12)
    ]
    limits = FirefliesNormalizationLimitsV1(max_section_characters=300)
    before = normalize_fireflies_transcript_capture_v1(_capture(provider), limits=limits)
    transcript["sentences"][5]["text"] = "Corrected sentence 5." + (" y" * 18)  # type: ignore[index]
    after = normalize_fireflies_transcript_capture_v1(_capture(provider), limits=limits)

    assert [item.section_id for item in before.transcript_sections] == [
        item.section_id for item in after.transcript_sections
    ]
    changed = [
        index
        for index, (left, right) in enumerate(
            zip(before.transcript_sections, after.transcript_sections, strict=True)
        )
        if left.section_revision_digest != right.section_revision_digest
    ]
    assert changed == [1]
    assert before.sentences[5].raw_text == after.sentences[5].raw_text == "Raw sentence 5."
    assert before.transcript_revision_digest != after.transcript_revision_digest
    assert before.analysis_revision_digest != after.analysis_revision_digest


def test_recurring_occurrences_remain_distinct_meetings() -> None:
    first_provider = _provider()
    second_provider = _provider()
    second = second_provider["data"]["transcript"]  # type: ignore[index]
    second["id"] = "meeting-synthetic-002"  # type: ignore[index]
    second["cal_id"] = "calendar-event-synthetic-002"  # type: ignore[index]
    second["date"] = 1_793_300_400_000  # type: ignore[index]
    second["dateString"] = "2026-10-29T19:00:00.000Z"  # type: ignore[index]

    first = normalize_fireflies_transcript_capture_v1(_capture(first_provider))
    other = normalize_fireflies_transcript_capture_v1(_capture(second_provider))

    assert first.header.calendar_series_id == other.header.calendar_series_id
    assert first.header.calendar_occurrence_id != other.header.calendar_occurrence_id
    assert first.transcript_id != other.transcript_id
    assert first.transcript_sections[0].section_id != other.transcript_sections[0].section_id


def test_timezone_equivalence_and_summary_only_revision_are_separated() -> None:
    provider = _provider()
    equivalent = _provider()
    equivalent_transcript = equivalent["data"]["transcript"]  # type: ignore[index]
    equivalent_transcript["dateString"] = "2026-10-29T00:45:00.000+05:45"  # type: ignore[index]

    first = normalize_fireflies_transcript_capture_v1(_capture(provider))
    same_time = normalize_fireflies_transcript_capture_v1(_capture(equivalent))
    assert first.header.meeting_started_at == same_time.header.meeting_started_at
    assert first.transcript_revision_digest == same_time.transcript_revision_digest

    changed_summary = _provider()
    summary = changed_summary["data"]["transcript"]["summary"]  # type: ignore[index]
    summary["overview"] = "A regenerated provider summary."  # type: ignore[index]
    updated = normalize_fireflies_transcript_capture_v1(_capture(changed_summary))
    assert first.transcript_revision_digest == updated.transcript_revision_digest
    assert first.analysis_revision_digest != updated.analysis_revision_digest
    assert first.dossier_digest != updated.dossier_digest


def test_missing_speaker_is_preserved_unresolved_and_duplicate_index_fails() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": 0,
            "speaker_name": None,
            "speaker_id": None,
            "text": "Unknown speaker statement.",
            "raw_text": None,
            "start_time": 1.0,
            "end_time": 2.0,
        }
    ]
    result = normalize_fireflies_transcript_capture_v1(_capture(provider))
    assert result.sentences[0].speaker_name is None
    assert result.sentences[0].speaker_id is None
    assert "Unknown speaker: Unknown speaker statement." in result.transcript_sections[0].content

    transcript["sentences"].append(dict(transcript["sentences"][0]))  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="sentence index"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


@pytest.mark.parametrize("status", ["processing", "failed", "skipped"])
def test_incomplete_or_failed_summary_does_not_invalidate_transcript(status: str) -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["meeting_info"]["summary_status"] = status  # type: ignore[index]
    transcript["summary"] = None  # type: ignore[index]

    result = normalize_fireflies_transcript_capture_v1(_capture(provider))

    assert result.header.summary_status == status
    assert result.provider_analysis is None
    assert result.analysis_revision_digest is None
    assert result.transcript_sections


def test_capture_lineage_and_provider_digest_are_reverified() -> None:
    capture = json.loads(_capture(_provider()))
    capture["provider_response_sha256"] = "f" * 64
    with pytest.raises(FirefliesNormalizationError, match="provider response digest"):
        normalize_fireflies_transcript_capture_v1(
            json.dumps(capture, sort_keys=True, separators=(",", ":")).encode()
        )

    capture = json.loads(_capture(_provider()))
    capture["query_sha256"] = "f" * 64
    with pytest.raises(FirefliesNormalizationError, match="query digest"):
        normalize_fireflies_transcript_capture_v1(
            json.dumps(capture, sort_keys=True, separators=(",", ":")).encode()
        )

    capture = json.loads(_capture(_provider()))
    capture["authority_sha256"] = "not-a-digest"
    with pytest.raises(FirefliesNormalizationError, match="authority digest"):
        normalize_fireflies_transcript_capture_v1(
            json.dumps(capture, sort_keys=True, separators=(",", ":")).encode()
        )

    capture = json.loads(_capture(_provider()))
    capture["discovered_created_at_milliseconds"] += 1
    with pytest.raises(FirefliesNormalizationError, match="discovery date"):
        normalize_fireflies_transcript_capture_v1(
            json.dumps(capture, sort_keys=True, separators=(",", ":")).encode()
        )

    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript["dateString"] = "2026-10-28T20:00:00.000Z"  # type: ignore[index]
    with pytest.raises(FirefliesNormalizationError, match="meeting date"):
        normalize_fireflies_transcript_capture_v1(_capture(provider))


def test_nullable_optional_provider_collections_normalize_to_empty_tuples() -> None:
    provider = _provider()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    for field in (
        "participants",
        "fireflies_users",
        "workspace_users",
        "meeting_attendees",
        "meeting_attendance",
        "speakers",
        "channels",
    ):
        transcript[field] = None  # type: ignore[index]
    summary = transcript["summary"]  # type: ignore[index]
    summary["topics_discussed"] = None  # type: ignore[index]
    summary["transcript_chapters"] = None  # type: ignore[index]

    result = normalize_fireflies_transcript_capture_v1(_capture(provider))

    assert result.header.participant_emails == ()
    assert result.header.attendees == ()
    assert result.header.attendance == ()
    assert result.header.channel_ids == ()
    assert result.speakers == ()
    assert result.provider_analysis is not None
    assert result.provider_analysis.topics_discussed == ()
