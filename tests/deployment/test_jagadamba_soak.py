import json
from datetime import UTC, datetime, timedelta

import pytest

from tests.support.jagadamba_soak import (
    FULL_SOAK_SECONDS,
    SoakJournal,
    SoakSamples,
    verify_journal,
)


def test_short_or_interrupted_proof_cannot_pass_the_real_soak(tmp_path):
    start = datetime(2026, 12, 2, tzinfo=UTC)
    samples = SoakSamples(start, 0, 60)
    for offset in (0, 60):
        samples.round(start + timedelta(seconds=offset), offset, {"ask": [0.4] * 5})
    assert samples.verdict(start + timedelta(seconds=60), 60)["complete"] is False
    samples.round(start + timedelta(seconds=360), 360, {"ask": [0.4] * 5})
    verdict = samples.verdict(start + timedelta(seconds=FULL_SOAK_SECONDS), FULL_SOAK_SECONDS)
    assert verdict["complete"] is False
    assert verdict["cadence_gaps"] > 0


def test_soak_requires_72_hours_with_healthy_cadence_and_measured_thresholds():
    start = datetime(2026, 12, 2, tzinfo=UTC)
    samples = SoakSamples(start, 0, 60)
    for offset in range(0, FULL_SOAK_SECONDS + 1, 60):
        samples.round(
            start + timedelta(seconds=offset),
            offset,
            {"overview": [0.2] * 5, "query": [0.3] * 5, "ask": [0.4] * 5},
        )
    samples.observe_refresh(3.5)
    verdict = samples.verdict(start + timedelta(seconds=FULL_SOAK_SECONDS), FULL_SOAK_SECONDS)
    assert verdict["complete"] is True
    assert verdict["p95_seconds"] == {"ask": 0.4, "overview": 0.2, "query": 0.3}
    samples.observe_refresh(301)
    assert (
        samples.verdict(start + timedelta(seconds=FULL_SOAK_SECONDS), FULL_SOAK_SECONDS)["complete"]
        is False
    )


def test_soak_receipt_keeps_prior_events_and_links_their_hashes(tmp_path):
    path = tmp_path / "events.jsonl"
    with SoakJournal(path) as events:
        first = events.write("begin", {"manifest_sha256": "a" * 64})
        snapshot = path.read_bytes()
        second = events.write("probe", {"revision": 2})
        assert path.read_bytes().startswith(snapshot)
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [item["sequence"] for item in records] == [1, 2]
    assert records[1]["previous_sha256"] == first
    assert records[1]["sha256"] == second
    assert verify_journal(path) == tuple(records)
    path.write_bytes(path.read_bytes().replace(b'"revision":2', b'"revision":7'))
    with pytest.raises(ValueError, match="observation chain"):
        verify_journal(path)
