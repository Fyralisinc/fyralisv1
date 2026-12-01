from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import resource
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.connectors import (
    FirefliesCoverageModeV1,
    FirefliesInstallationConfigV1,
    adapt_fireflies_analysis_v1,
    adapt_fireflies_meeting_v1,
    fireflies_transcript_query_digest_v1,
    normalize_document,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors.fireflies import fireflies_authority_digest_v1
from fyralis.connectors.http import EnvironmentSecretReferenceV1

ROOT = Path(__file__).parents[2]
FIXTURE = ROOT / "tests/connectors/fixtures/fireflies/contracts_v1/transcript_full.json"
RECEIPT = ROOT / "artifacts/evaluation/fireflies-representative-load-v1/local.json"


def _capture(provider: dict[str, object], *, authority_digest: str) -> bytes:
    provider_raw = json.dumps(
        provider,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    transcript_id = transcript["id"]  # type: ignore[index]
    return json.dumps(
        {
            "authority_sha256": authority_digest,
            "discovered_created_at_milliseconds": transcript["date"],  # type: ignore[index]
            "installation_generation": 3,
            "operation_name": "FyralisFirefliesTranscriptV1",
            "provider_response_base64": base64.b64encode(provider_raw).decode(),
            "provider_response_sha256": hashlib.sha256(provider_raw).hexdigest(),
            "query_sha256": fireflies_transcript_query_digest_v1(),
            "schema_version": "fireflies-raw-transcript-capture-v1",
            "transcript_id": transcript_id,
            "variables": {"transcriptId": transcript_id},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _provider(
    base: dict[str, object],
    *,
    meeting_index: int,
    sentence_count: int,
    summary_ready: bool,
) -> dict[str, object]:
    provider = copy.deepcopy(base)
    transcript = provider["data"]["transcript"]  # type: ignore[index]
    meeting_time = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=meeting_index)
    transcript["id"] = f"representative-meeting-{meeting_index:06d}"  # type: ignore[index]
    transcript["date"] = int(meeting_time.timestamp() * 1_000)  # type: ignore[index]
    transcript["dateString"] = meeting_time.isoformat().replace("+00:00", "Z")  # type: ignore[index]
    transcript["cal_id"] = f"representative-calendar-event-{meeting_index:06d}"  # type: ignore[index]
    transcript["sentences"] = [  # type: ignore[index]
        {
            "index": sentence_index,
            "speaker_name": "Speaker Alpha" if sentence_index % 2 == 0 else "Speaker Beta",
            "speaker_id": sentence_index % 2,
            "text": (
                f"Meeting {meeting_index} statement {sentence_index} records a bounded "
                "synthetic decision and its supporting context."
            ),
            "raw_text": None,
            "start_time": float(sentence_index * 6),
            "end_time": float(sentence_index * 6 + 5),
        }
        for sentence_index in range(sentence_count)
    ]
    if not summary_ready:
        transcript["summary"] = None  # type: ignore[index]
        transcript["meeting_info"]["summary_status"] = "processing"  # type: ignore[index]
    return provider


def _exercise(*, meetings: int, sentences_per_meeting: int) -> dict[str, object]:
    base = json.loads(FIXTURE.read_bytes())
    configuration = FirefliesInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="fireflies:synthetic",
        connector_installation_id="fireflies-installation-synthetic",
        installation_generation=3,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_API_TOKEN"
        ),
        expected_user_id="user-1042",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    )
    authority_digest = fireflies_authority_digest_v1(configuration)
    started = time.perf_counter()
    raw_bytes = 0
    sentences = 0
    sections = 0
    dossier_revisions = 0
    evidence_revisions: set[tuple[str, str, str]] = set()
    digests: list[str] = []
    summary_later_updates = 0
    long_transcripts = 0
    for meeting_index in range(meetings):
        sentence_count = 600 if meeting_index % 200 == 0 else sentences_per_meeting
        if sentence_count == 600:
            long_transcripts += 1
        pending_summary = meeting_index % 10 == 0
        variants = (False, True) if pending_summary else (True,)
        final = None
        for variant_index, summary_ready in enumerate(variants):
            capture = _capture(
                _provider(
                    base,
                    meeting_index=meeting_index,
                    sentence_count=sentence_count,
                    summary_ready=summary_ready,
                ),
                authority_digest=authority_digest,
            )
            raw_bytes += len(capture)
            dossier = normalize_fireflies_transcript_capture_v1(capture)
            dossier_revisions += 1
            digests.append(dossier.dossier_digest)
            revision_order = meeting_index * 2 + variant_index
            transcript_document = adapt_fireflies_meeting_v1(
                dossier,
                configuration,
                revision_order=revision_order,
            )
            normalized_transcript = normalize_document(transcript_document.occurrence)
            for section in normalized_transcript.sections:
                evidence_revisions.add(
                    (
                        transcript_document.occurrence.document_key,
                        section.section_key,
                        section.content_digest,
                    )
                )
            analysis_document = adapt_fireflies_analysis_v1(
                dossier,
                configuration,
                revision_order=revision_order,
            )
            if analysis_document is not None:
                normalized_analysis = normalize_document(analysis_document.occurrence)
                for section in normalized_analysis.sections:
                    evidence_revisions.add(
                        (
                            analysis_document.occurrence.document_key,
                            section.section_key,
                            section.content_digest,
                        )
                    )
            final = dossier
        assert final is not None
        if pending_summary:
            summary_later_updates += 1
        sentences += len(final.sentences)
        sections += len(final.transcript_sections)
    elapsed = time.perf_counter() - started
    aggregate_digest = hashlib.sha256("".join(digests).encode()).hexdigest()
    return {
        "aggregate_digest": aggregate_digest,
        "dossier_revisions": dossier_revisions,
        "elapsed_milliseconds": round(elapsed * 1_000),
        "evidence_revisions": len(evidence_revisions),
        "long_transcripts": long_transcripts,
        "maximum_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1_024,
        "maximum_processing_lag_milliseconds": round(elapsed * 1_000),
        "meetings": meetings,
        "raw_bytes": raw_bytes,
        "retry_count": 0,
        "sections": sections,
        "sentences": sentences,
        "summary_later_updates": summary_later_updates,
    }


def test_representative_generator_is_replay_stable() -> None:
    first = _exercise(meetings=20, sentences_per_meeting=12)
    second = _exercise(meetings=20, sentences_per_meeting=12)

    for volatile in (
        "elapsed_milliseconds",
        "maximum_processing_lag_milliseconds",
        "maximum_rss_bytes",
    ):
        first.pop(volatile)
        second.pop(volatile)
    assert first == second
    assert first["meetings"] == 20
    assert first["summary_later_updates"] == 2
    assert first["long_transcripts"] == 1


@pytest.mark.skipif(
    os.environ.get("FYRALIS_FIREFLIES_LOAD") != "1",
    reason="set FYRALIS_FIREFLIES_LOAD=1 for the representative Fireflies load gate",
)
def test_representative_fireflies_load_stays_within_local_resource_ceiling() -> None:
    observed = _exercise(meetings=2_000, sentences_per_meeting=40)

    assert observed["aggregate_digest"] == (
        "6cc8067041e05925e4ff57bc5f4452faac4b64b844faa22784a486d888dd0a6d"
    )
    assert observed["meetings"] == 2_000
    assert observed["summary_later_updates"] == 200
    assert observed["long_transcripts"] == 10
    assert observed["sentences"] == 85_600
    assert observed["elapsed_milliseconds"] < 120_000
    assert observed["maximum_rss_bytes"] < 1_073_741_824


def test_committed_load_receipt_is_content_free_and_narrow() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    receipt_digest = receipt.pop("receipt_digest")

    assert (
        receipt_digest
        == hashlib.sha256(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    assert receipt["schema_version"] == "fireflies-representative-load-receipt-v1"
    assert receipt["provider_free"] is True
    assert receipt["network_access_performed"] is False
    assert receipt["physical_model_calls"] == 0
    assert receipt["authorizes_live_fireflies"] is False
    assert receipt["authorizes_production_capacity"] is False
    assert receipt["workload"] == {"meetings": 2_000, "sentences_per_meeting": 40}
    assert receipt["observed"]["meetings"] == 2_000
    assert receipt["observed"]["summary_later_updates"] == 200
    assert receipt["observed"]["long_transcripts"] == 10
    serialized = json.dumps(receipt, sort_keys=True)
    assert "Synthetic launch review" not in serialized
    assert "statement" not in serialized
