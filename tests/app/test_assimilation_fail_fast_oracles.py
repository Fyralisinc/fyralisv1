"""Oracle custody and structural counterexamples; no model or application truth judgments."""

import copy
import json
from pathlib import Path

import pytest

from scripts.support.assimilation_fail_fast_oracles import (
    account_index,
    load_oracle,
    semantic_receipt,
    structural_receipt,
)


def test_current_account_index_matches_actual_canonical_fixture_membership_and_closed_goal():
    fixture = json.loads(
        (
            Path(__file__).parents[1] / "fixtures/assimilation_fail_fast/canonical-baseline.json"
        ).read_text()
    )
    rows, case = fixture["rows"], fixture["case"]
    check = structural_receipt("L1", rows, rows, objects=case["objects"], goals=case["goals"])
    assert check["structural_pass"], check
    indexed = account_index(rows)
    state_table = "semantic_runs.object_local_state_entry_versions"
    expected_state = {
        value
        for effect in rows["semantic_runs.object_local_state_effects"]
        for value in effect["active_entry_version_ids"]
    }
    assert {key.split(":", 1)[1] for key in indexed if key.startswith(state_table + ":")} == (
        expected_state
    )
    goal_table = "semantic_runs.goal_versions"
    inspection = [row for row in rows[goal_table] if row["goal_id"] == case["goals"]["inspection"]]
    assert len(inspection) == 2  # Actual ADD and canonical CLOSE, not a fabricated DTO.
    old, latest = sorted(inspection, key=lambda row: row["version"])
    assert f"{goal_table}:{old['version_id']}" not in indexed
    current_inspection = json.loads(indexed[f"{goal_table}:{latest['version_id']}"])
    assert current_inspection["record"]["status"] == "closed"

    withdrawn = copy.deepcopy(rows)
    head = withdrawn["semantic_runs.object_local_state_effects"][0]
    removed = head["active_entry_version_ids"].pop()
    assert f"{state_table}:{removed}" not in account_index(withdrawn)
    # The historical entry still exists; history cannot stand in for current membership.
    assert any(row["entry_version_id"] == removed for row in withdrawn[state_table])
    incomplete = copy.deepcopy(rows)
    del incomplete["semantic_runs.object_local_state_effects"][0]["active_entry_version_ids"]
    with pytest.raises(KeyError, match="active_entry_version_ids"):
        account_index(incomplete)


OBJECTS = {
    "company": "co",
    "kiln": "ka",
    "mill": "mb",
    "engineer": "rao",
    "namesake": "roy",
    "release_owner": "mira",
}
GOALS = {"commissioning": "commission", "dispatch": "dispatch", "inspection": "inspection"}


def canonical_rows():
    return {
        "objects.objects": [
            {"object_id": "rao", "canonical_name": "Arun Rao", "kind": "person"},
            {"object_id": "roy", "canonical_name": "Arun Roy", "kind": "person"},
        ],
        "objects.object_source_refs": [
            {"object_id": "rao", "value": "URAO"},
            {"object_id": "roy", "value": "UROY"},
        ],
        "evidence.items": [{"evidence_id": "e1", "content": "Historical supporting original."}],
        "semantic_runs.object_local_state_effects": [{"effect_id": "effect-old"}],
        "semantic_runs.object_local_state_entry_versions": [
            {"entry_version_id": "old", "object_id": "ka", "basis_evidence_ids": ["e1"]}
        ],
        "semantic_runs.goal_versions": [
            {
                "goal_id": oid,
                "version_id": oid + "-v1",
                "version": 1,
                "record": {
                    "status": "closed" if name == "inspection" else "active",
                    "supporting_evidence_ids": ["e1"],
                },
            }
            for name, oid in GOALS.items()
        ],
        "semantic_runs.investigations": [],
    }


@pytest.mark.parametrize("fault", ["lost_prior", "wrong_goal", "inspection_reopened", "namesake"])
def test_structural_oracle_rejects_actual_scope_history_and_identity_counterexamples(fault):
    before = canonical_rows()
    after = copy.deepcopy(before)
    if fault == "lost_prior":
        after["evidence.items"] = []
    elif fault == "wrong_goal":
        row = copy.deepcopy(after["semantic_runs.goal_versions"][1])
        row.update(version=2, version_id="dispatch-v2")
        after["semantic_runs.goal_versions"].append(row)
    elif fault == "inspection_reopened":
        row = copy.deepcopy(after["semantic_runs.goal_versions"][2])
        row.update(version=2, version_id="inspection-v2")
        row["record"]["status"] = "active"
        after["semantic_runs.goal_versions"].append(row)
    else:
        after["objects.object_source_refs"][1]["object_id"] = "rao"
    assert structural_receipt("L1", before, before, objects=OBJECTS, goals=GOALS)["structural_pass"]
    receipt = structural_receipt("L1", before, after, objects=OBJECTS, goals=GOALS)
    assert not receipt["structural_pass"] and receipt["errors"]


def test_semantic_receipt_requires_complete_explicit_judgments_and_real_quote_custody():
    source = "Kiln A QA moves to November 6; Arun Rao reviews it; commissioning stays November 20."
    account = (
        '{"statement":"Kiln A QA is November 6; Arun Rao reviews; commissioning November 20."}'
    )
    # Deliberate source adjudication is supplied separately from runtime/model decisions.
    judgments = [
        {
            "distinction_id": item["id"],
            "status": "supported",
            "reason": "Both retain QA date, named reviewer and distinct commissioning date.",
            "sources": [{"id": "source-real", "quote": source}],
            "accounts": [{"id": "entry-real", "quote": "Arun Rao reviews"}],
        }
        for item in load_oracle("L1")["distinctions"]
    ]
    inputs = {"source_texts": {"source-real": source}, "published_texts": {"entry-real": account}}
    assert semantic_receipt("L1", judgments, **inputs)["source_adjudication_pass"]
    assert not semantic_receipt("L1", judgments[:-1], **inputs)["source_adjudication_pass"]
    wrong_source = copy.deepcopy(judgments)
    wrong_source[0]["sources"][0]["quote"] = "Arun Roy owns the release."
    assert not semantic_receipt("L1", wrong_source, **inputs)["source_adjudication_pass"]
    unpublished = copy.deepcopy(judgments)
    unpublished[0]["accounts"][0]["id"] = "draft-without-canonical-record"
    assert not semantic_receipt("L1", unpublished, **inputs)["source_adjudication_pass"]
    omitted = copy.deepcopy(judgments)
    omitted[0]["status"] = "omitted"
    assert not semantic_receipt("L1", omitted, **inputs)["source_adjudication_pass"]
