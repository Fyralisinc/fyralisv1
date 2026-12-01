"""The shared qualifier must not mistake State support for complete conversation input."""

import copy
import hashlib
import json

import pytest

from scripts.support.alpen_inquiry_inputs import phase_membership, verified_packet


def packet():
    return {
        "sources": [
            {
                "evidence_id": f"e{i}",
                "source_instance_id": "slack:one",
                "source_locator": f"slack://workspace/channel/{i}",
                "attributes": [
                    ["slack_channel_id", "channel"],
                    ["slack_thread_timestamp", "1" if i < 3 else "3"],
                ],
            }
            for i in range(1, 4)
        ],
        "phase_original_ids": {"initial": ["e1", "e2"], "later": ["e3"]},
        "complete_threads": [
            {
                "phase": "initial",
                "source_instance_id": "slack:one",
                "channel": "channel",
                "thread": "1",
                "complete": True,
                "original_ids": ["e1", "e2"],
            },
            {
                "phase": "later",
                "source_instance_id": "slack:one",
                "channel": "channel",
                "thread": "3",
                "complete": True,
                "original_ids": ["e3"],
            },
        ],
        "support_closures": {"old-state": ["e1"]},
    }


def test_complete_membership_is_independent_of_state_support():
    data = packet()
    assert phase_membership(data)["initial"] == {"e1", "e2"}
    data["support_closures"] = {}
    assert phase_membership(data)["initial"] == {"e1", "e2"}
    legacy = copy.deepcopy(data)
    del legacy["phase_original_ids"]
    with pytest.raises(PermissionError, match="Explicit phase"):
        phase_membership(legacy)
    data["phase_original_ids"]["initial"] = ["e1"]
    with pytest.raises(PermissionError, match="Actual phase originals"):
        phase_membership(data)


def test_source_verified_packet_rejects_stale_or_false_completeness(tmp_path):
    source, receipt = tmp_path / "packet.json", tmp_path / "source-check.json"
    source.write_text(json.dumps(packet()))
    proof = {
        "passed": True,
        "read_only": True,
        "threads_complete": True,
        "phase_counts": {"initial": 2, "later": 1},
        "packet_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }
    receipt.write_text(json.dumps(proof))
    assert verified_packet(source, receipt) == packet()
    proof["threads_complete"] = False
    receipt.write_text(json.dumps(proof))
    with pytest.raises(PermissionError, match="source-bound"):
        verified_packet(source, receipt)
    proof["threads_complete"] = True
    receipt.write_text(json.dumps(proof))
    source.write_text(json.dumps({**packet(), "changed": True}))
    with pytest.raises(PermissionError, match="source-bound"):
        verified_packet(source, receipt)


def test_shared_live_runner_refuses_incomplete_input_before_allowance(tmp_path, monkeypatch):
    from scripts import run_alpen_human_inquiry as study

    source = tmp_path / "legacy.json"
    source.write_text(json.dumps({"sources": [], "support_closures": {}}))
    monkeypatch.setattr(study, "PACKET", source)
    monkeypatch.setattr(study, "SOURCE_CHECK", tmp_path / "missing-check.json")
    monkeypatch.setattr(study, "STUDY_KIND", "historical_withholding")
    calls = []
    monkeypatch.setattr(study, "HumanInquiryDispatchGate", lambda *a: lambda: None)
    monkeypatch.setattr(study, "Calls", lambda *a: calls.append(a))
    with pytest.raises(PermissionError, match="Explicit phase"):
        study.run(tmp_path / "run", tmp_path / "missing-preflight.json")
    assert calls == [] and not (tmp_path / "run").exists()
