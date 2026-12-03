"""Qualification mechanics only; no backend or profile qualification claims."""

from copy import deepcopy

import pytest

from scripts.qualify_erp_core import (
    QualificationFailure,
    assert_pins_equal,
    compare_profiles,
    hash_inventory,
    read_junit,
)


def semantic_profile():
    traces = [
        {
            "capture_id": f"{i:032x}",
            "normalization": {
                "raw_partition": i % 3,
                "publish_receipts": [{"partition": i % 3}],
            },
        }
        for i in range(28)
    ]
    wire = [
        {
            "capture_id": f"{i:032x}",
            "raw_partition": i % 3,
            "raw_offset": i // 3,
            "digest": "a" * 64,
        }
        for i in range(28)
    ]
    return {
        "profile": "semantic",
        "transport_affinity": {
            "observed_raw_partitions": [0, 1, 2],
            "resource_lane_groups": [{"pages": 4 if index < 4 else 3} for index in range(8)],
        },
        "raw_pages": 28,
        "raw_objects": 28,
        "snapshot_revisions": 18,
        "normalized_outputs": 24,
        "controls": 2,
        "dlqs": 2,
        "models_called": 0,
        "manifest_sha256": "a" * 64,
        "raw_input_digest": "b" * 64,
        "canonical_material_digest": "c" * 64,
        "raw_coordinates": deepcopy(wire),
        "full_lineage_wire": wire,
        "traces": traces,
        "observed_raw_lag_before_drain": 28,
        "observed_normalized_pending_outputs": 1,
        "operational_counters": [
            {"resource_kind": "parties", "lane": "live", "event": "captured", "count": 28},
            {"resource_kind": "invoices", "lane": "live", "event": "dlq", "count": 2},
        ],
        "resource_health": [
            {
                "provider_attempts_for_cursor": 0,
                "eligible_work_age_seconds": None,
                "cursor_progress_age_seconds": 0.1,
            }
            for _ in range(8)
        ],
        "reconciliation_observations": [
            {
                "condition": "healthy",
                "missing_captures": 0,
                "unexpected_captures": 0,
                "changed_captures": 0,
                "snapshot_revision_delta": 0,
            }
            for _ in range(2)
        ],
        "reconciliation_drift": {"raw_pages": 0, "snapshot_revisions": 0, "raw_objects": 0},
        "pins": {"publication_schedule": [row["capture_id"] for row in wire]},
    }


def test_mandatory_skip_rejects_otherwise_successful_stage(tmp_path):
    path = tmp_path / "tests.xml"
    path.write_text(
        '<testsuites><testsuite skipped="0"><testcase classname="tests.erp" name="test_native"/></testsuite></testsuites>'
    )
    assert read_junit(path)[0]["node"] == "tests/erp.py::test_native"
    path.write_text(
        '<testsuites><testsuite skipped="1"><testcase classname="tests.erp" name="test_native"><skipped message="missing native service"/></testcase></testsuite></testsuites>'
    )
    with pytest.raises(QualificationFailure, match="mandatory test skipped"):
        read_junit(path)


def test_retained_lineage_mismatch_fails_matching_material_counts():
    cloud = semantic_profile()
    edge = deepcopy(cloud)
    compare_profiles(cloud, edge, kind="semantic")
    edge["full_lineage_wire"][0]["raw_offset"] = 9
    assert cloud["raw_coordinates"] == edge["raw_coordinates"]
    with pytest.raises(QualificationFailure, match="full retained coordinates/wire differ"):
        compare_profiles(cloud, edge, kind="semantic")


def test_source_mutation_invalidates_frozen_candidate(tmp_path):
    path = tmp_path / "runtime.py"
    path.write_text("result = 1\n")
    frozen = {"files": hash_inventory([path])}
    assert_pins_equal(frozen, {"files": hash_inventory([path])})
    path.write_text("result = 2\n")
    with pytest.raises(QualificationFailure, match="pins changed"):
        assert_pins_equal(frozen, {"files": hash_inventory([path])})


def test_actual_nested_runtime_metadata_rejects_earlier_model_substitution(tmp_path):
    import json

    from scripts.qualify_erp_core import EXPECTED_AGENTS, runtime_facts

    sessions = []
    for index, (agent, effort) in enumerate(EXPECTED_AGENTS.items()):
        rollout = tmp_path / f"agent-{index}.jsonl"
        records = [
            {
                "type": "session_meta",
                "payload": {"source": {"subagent": {"thread_spawn": {"agent_path": agent}}}},
            },
            {"type": "turn_context", "payload": {"model": "gpt-6.1-sol", "effort": effort}},
            {"type": "event_msg", "payload": {"private_body": "SENTINEL_DO_NOT_COPY"}},
        ]
        rollout.write_text("".join(json.dumps(row) + "\n" for row in records))
        sessions.append(
            {
                "agent_path": agent,
                "model": "gpt-6.1-sol",
                "effort": effort,
                "session_id": f"fake-{index}",
                "rollout_path": str(rollout),
            }
        )
    evidence = tmp_path / "runtime.json"
    evidence.write_text(
        json.dumps({"schema_version": "erp-agent-runtime-evidence-v1", "sessions": sessions})
    )
    expected = runtime_facts(evidence)
    assert "SENTINEL_DO_NOT_COPY" not in json.dumps(expected)
    rollout = __import__("pathlib").Path(sessions[0]["rollout_path"])
    with rollout.open("a") as stream:
        stream.write(
            json.dumps(
                {"type": "turn_context", "payload": {"model": "gpt-6.1-sol", "effort": "high"}}
            )
            + "\n"
        )
    assert runtime_facts(evidence) == expected
    with rollout.open("a") as stream:
        stream.write(
            json.dumps(
                {
                    "type": "turn_context",
                    "payload": {"model": "unapproved-substitute", "effort": "high"},
                }
            )
            + "\n"
        )
        stream.write(
            json.dumps(
                {"type": "turn_context", "payload": {"model": "gpt-6.1-sol", "effort": "high"}}
            )
            + "\n"
        )
    with pytest.raises(QualificationFailure, match="actual model/effort differs"):
        runtime_facts(evidence)


@pytest.mark.parametrize("mutation", ["single_partition", "escaped_output"])
def test_actual_affinity_required_by_matching_profile_gate(mutation):
    cloud = semantic_profile()
    edge = deepcopy(cloud)
    if mutation == "single_partition":
        edge["transport_affinity"]["observed_raw_partitions"] = [0]
    else:
        edge["traces"][0]["normalization"]["publish_receipts"][0]["partition"] = 2
    with pytest.raises(QualificationFailure, match="affinity"):
        compare_profiles(cloud, edge, kind="semantic")
