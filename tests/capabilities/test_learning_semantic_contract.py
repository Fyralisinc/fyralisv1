"""Independent known-case semantics plus authoring-contract delivery; no paid inference."""

import copy
import json

import pytest

from fyralis.foundation import ObjectId
from fyralis.providers.capability_wire import capability_publication_schema
from fyralis.semantic_loop.capabilities import (
    CAPABILITY_GUIDANCE,
    CapabilityDefinition,
    CapabilityRecord,
    apply_capability_changes,
    normalize_capability_publication,
)
from tests.support.blockscout_semantics import (
    assert_blockscout_meaning,
    blockscout_issues,
    case,
    operating_publication,
)


def program():
    payload = operating_publication("provider", "S78")
    publication = normalize_capability_publication(payload, ())
    return apply_capability_changes(
        publication,
        publication_id="semantic-test",
        current={},
        issued={},
        statements={
            "S78": next(
                x["statement"] for x in case()["observations"] if x["entry_version_id"] == "S78"
            )
        },
        owner_ids=frozenset({ObjectId("provider")}),
    )[0]


def test_known_progress_and_operating_function_are_explicit_in_the_authoring_contract():
    schema = CapabilityDefinition.model_json_schema()
    assert "operating function" in schema["properties"]["name"]["description"]
    assert "partial progress" in schema["properties"]["unknowns"]["description"]
    assert "episode" in schema["properties"]["outcome"]["description"]
    wire = json.dumps(capability_publication_schema())
    assert "operating function" in wire and "partial progress" in wire
    assert "Operating function, episode, evidence status" in CAPABILITY_GUIDANCE
    assert "public exposure" in CAPABILITY_GUIDANCE
    assert "reporting itself is the supported function" in CAPABILITY_GUIDANCE


def test_saved_bad_output_decodes_but_fails_independent_blockscout_semantics():
    record = CapabilityRecord.model_validate_json(json.dumps(case()["saved_bad_record"]))
    assert {"known_partial_progress", "underlying_work"} <= blockscout_issues(record)
    with pytest.raises(AssertionError, match="known_partial_progress"):
        assert_blockscout_meaning(record)


def test_source_qualified_partial_work_keeps_known_progress_and_specific_unknowns():
    record = program()
    assert not blockscout_issues(record)
    assert_blockscout_meaning(record)


@pytest.mark.parametrize(
    "mutation,issue",
    [
        ("omit_progress", "known_partial_progress"),
        ("reporting_substitute", "underlying_work"),
        ("invent_success", "unsupported_completion"),
        ("invent_macro", "unrelated_composition"),
        ("erase_functional_unknown", "functional_validation_unknown"),
        ("erase_link_unknown", "handoff_link_unknown"),
        ("deny_report", "contradicts_known_progress"),
        ("misattribute_progress", "progress_attribution"),
    ],
)
def test_semantic_oracle_rejects_well_formed_bad_meaning(mutation, issue):
    value = copy.deepcopy(program().model_dump(mode="json"))
    if mutation == "omit_progress":
        value["episodes"][0]["summary"] = "The database change and setup handoff were reported."
    elif mutation == "reporting_substitute":
        for step in value["definition"]["steps"]:
            step["action"] = "Report that the participant did this work"
    elif mutation == "invent_success":
        value["definition"]["outcome"] = (
            "Fully functional verified deployment caused the public exposure"
        )
    elif mutation == "invent_macro":
        value["definition"]["steps"][0]["action"] += " and restart bitcoin-fullnode"
    elif mutation == "erase_functional_unknown":
        value["definition"]["unknowns"] = value["definition"]["unknowns"][1:]
    elif mutation == "erase_link_unknown":
        del value["definition"]["unknowns"][1]
    elif mutation == "deny_report":
        value["definition"]["unknowns"].append(
            "The supplied records contain no report of Blockscout or Checkpoints public exposure."
        )
    else:
        value["episodes"][0]["summary"] = value["episodes"][0]["summary"].replace(
            "another participant", "the database-change author"
        )
    record = CapabilityRecord.model_validate_json(json.dumps(value))
    assert issue in blockscout_issues(record)


def test_meaning_preserving_paraphrase_does_not_require_the_authored_program_name():
    value = program().model_dump(mode="json")
    value["definition"]["name"] = "Provision explorer database backing and transfer setup work"
    value["definition"]["steps"][1]["action"] = (
        "Pass remaining Blockscout setup to another participant"
    )
    value["episodes"][0]["summary"] = (
        "A colleague reported public routes for Blockscout and Checkpoints in mainnet0. "
        "Functional validation and causal handoff completion remain unverified."
    )
    record = CapabilityRecord.model_validate_json(json.dumps(value))
    assert not blockscout_issues(record)


def test_reporting_function_is_still_expressible_without_a_keyword_ban():
    value = operating_publication("provider", "S73")
    change = value["changes"][0]
    change["definition"].update(
        name="Produce a mainnet0 deployment status report",
        outcome="A communicated service-status and blocker report",
        inputs=["Service observations and unresolved blockers"],
        outputs=["Service and blocker status report"],
        handoffs=[],
        unknowns=["Correct service operation and later deployment completion are unverified."],
        steps=[
            {
                "key": "report",
                "action": "Report observed service status and blockers",
                "role": "Status-report author",
                "support": [{"entry_version_id": "S73"}],
            }
        ],
    )
    change["assessment"].update(
        scope="One mainnet0 service-status and blocker report",
        limits=["Reported status does not verify operation or requested deployment completion."],
    )
    change["episode"]["summary"] = (
        "The participant reported OL/EE and bridge/Mosaic status, a wallet-sync blocker "
        "and remaining user-facing deployment work."
    )
    change["episode"]["step_status"] = {"report": "reported_done"}
    publication = normalize_capability_publication(value, ())
    (record,) = apply_capability_changes(
        publication,
        publication_id="real-report-function",
        current={},
        issued={},
        statements={
            "S73": next(
                x["statement"] for x in case()["observations"] if x["entry_version_id"] == "S73"
            )
        },
        owner_ids=frozenset({ObjectId("provider")}),
    )
    assert record.definition.steps[0].action.startswith("Report")
