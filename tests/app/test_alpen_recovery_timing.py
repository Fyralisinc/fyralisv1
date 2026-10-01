import json
import os

import pytest

from scripts.alpen_recovery_timing import summarize


def bundle(root, name, launch, end, *, failure, route="r1"):
    path = root / name
    folder = path / "batch-0001"
    folder.mkdir(parents=True)
    (path / "launch.json").write_text(json.dumps({"unix_time": launch}))
    (path / "manifest.json").write_text(
        json.dumps({"batches": [{"ordinal": 1, "route_event_ids": [route], "evidence_ids": ["e"]}]})
    )
    data = {"physical_calls": 0, "repair_requests": 0, "wall_seconds": 5}
    if failure:
        data.update(type="ObjectLocalStateConflict", message="embedding unavailable")
    else:
        data.update(status="complete", published_routes=1, expected_routes=1)
    receipt = folder / ("failure.json" if failure else "execution-summary.json")
    receipt.write_text(json.dumps(data))
    os.utime(receipt, (end, end))
    # The reporter must never try to parse semantic content.
    (folder / "call-1-response.json").write_text("not JSON; do not inspect answers")
    return path


def test_metadata_distinguishes_failed_work_replay_and_recovery_gap(tmp_path):
    stopped = bundle(tmp_path, "v1", 100, 105, failure=True)
    resumed = bundle(tmp_path, "v2", 165, 170, failure=False)
    report = summarize([resumed, stopped])
    assert report["failed_attempt_seconds"] == 5
    assert report["successful_batch_seconds"] == 5
    assert report["stop_to_next_launch_seconds"] == 60
    assert report["attempts"][0]["published_routes"] is None
    assert report["attempts"][0]["expected_routes"] == 1
    assert report["attempts"][1]["physical_calls"] == 0
    assert report["live_provider_calls_made_by_report"] == 0


def test_report_rejects_changed_frozen_membership(tmp_path):
    a = bundle(tmp_path, "v1", 100, 105, failure=True)
    b = bundle(tmp_path, "v2", 165, 170, failure=False, route="different")
    with pytest.raises(ValueError, match="frozen membership"):
        summarize([a, b])


def test_report_does_not_hide_overlapping_timestamps(tmp_path):
    a = bundle(tmp_path, "v1", 100, 205, failure=True)
    b = bundle(tmp_path, "v2", 165, 170, failure=False)
    with pytest.raises(ValueError, match="overlapping"):
        summarize([a, b])
