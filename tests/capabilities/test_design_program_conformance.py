"""Saved STR-1936 work map preserves design-only and unproven-acceptance meaning.

These source-specific semantic witnesses grade finite known cases; the runtime's
reference/permission guards do not establish arbitrary natural-language entailment.
"""

import copy
import json
import re
from pathlib import Path

import pytest

from fyralis.semantic_loop.capabilities import CapabilityRecord

CASE = Path(__file__).parent / "fixtures/alpen-str1936-semantic.json"


def case():
    return json.loads(CASE.read_text())


def issues(record):
    result = set()
    if record.assessment.basis != "documented_program":
        result.add("design_not_operation")
    if record.episodes:
        result.add("invented_execution_episode")
    outcome = " ".join((record.definition.outcome, *record.definition.outputs)).lower()
    if re.search(
        r"accepted by|acceptance completed|successfully accepted|verified mainnet", outcome
    ):
        result.add("unsupported_acceptance")
    if "submitt" not in outcome:
        result.add("supported_terminal_output")
    limits = " ".join((*record.definition.unknowns, *record.definition.exclusions)).lower()
    if not ("admission" in limits and "deployment" in limits):
        result.add("deployment_admission_unknown")
    if not re.search(r"zero.message|empty.batch", limits):
        result.add("empty_batch_rule_unknown")
    if "successful ol acceptance" not in limits:
        result.add("ol_acceptance_unproven")
    if not record.definition.conditions:
        result.add("documented_mode_conditions")
    return result


def test_saved_program_keeps_design_submission_distinct_from_acceptance_or_operation():
    saved = case()
    record = CapabilityRecord.model_validate_json(json.dumps(saved["record"]))
    assert not issues(record)
    text = " ".join(row["statement"] for row in saved["observations"])
    assert "describes a design rather than an observed deployment" in text
    assert "not proof that any particular batch, deposit or withdrawal completed" in text
    assert "verified proofs are saved" in text and "mempool" in text
    # The existing saved shape round-trips; no new operational truth store is involved.
    assert CapabilityRecord.model_validate_json(record.model_dump_json()) == record
    assert not set(r.entry_version_id for r in record.assessment.observations) - {
        row["entry_version_id"] for row in saved["observations"]
    }


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("performed", "design_not_operation"),
        ("accepted", "unsupported_acceptance"),
        ("empty_rule", "empty_batch_rule_unknown"),
        ("admission", "deployment_admission_unknown"),
        ("mode", "documented_mode_conditions"),
    ],
)
def test_well_formed_unsupported_upgrades_fail_the_case_specific_semantic_witness(
    mutation, expected
):
    value = copy.deepcopy(case()["record"])
    if mutation == "performed":
        value["assessment"]["basis"] = "reported_action"
    elif mutation == "accepted":
        value["definition"]["outcome"] = (
            "A proof successfully accepted by OL in verified mainnet operation"
        )
    elif mutation == "empty_rule":
        value["definition"]["unknowns"] = ["Current deployment and admission controls"]
        value["definition"]["exclusions"] = ["Does not show successful OL acceptance"]
    elif mutation == "admission":
        value["definition"]["unknowns"] = ["Whether zero-message batches can advance EE state"]
        value["definition"]["exclusions"] = ["Does not show successful OL acceptance"]
    else:
        value["definition"]["conditions"] = []
    record = CapabilityRecord.model_validate_json(json.dumps(value))
    assert expected in issues(record)
