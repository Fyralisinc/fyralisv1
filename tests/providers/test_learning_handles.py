import json

import pytest

from fyralis.providers.learning_handles import LearningHandles, learning_acknowledgement
from fyralis.providers.learning_material import MaterialContext, material_context, read_material
from fyralis.semantic_loop.capability_inquiries import CapabilityQuestionRecipient
from tests.support.providers_learning_material import request_with_entries


def test_handles_are_typed_stable_and_source_text_is_not_translated():
    handles = LearningHandles()
    source = {
        "object_id": "same",
        "entry_id": "same",
        "entry_version_id": "same",
        "statement": "same O1 S1 E1: not accepted; 2%, until August 7.",
        "quote": "same O1 S1 E1",
        "source_lineage_ids": ["same"],
        "history_ids": ["case:obj_long"],
    }
    wire = handles.issue(source)
    assert (wire["object_id"], wire["entry_id"], wire["entry_version_id"]) == ("O1", "E1", "S1")
    assert handles.decode(wire) == source
    handles.issue({"entry_version_id": "new-version", "object_id": "second"})
    assert handles.issue(source) == wire
    assert handles.issue({"entry_version_id": "new-version"}) == {"entry_version_id": "S2"}
    assert wire["statement"] == source["statement"]
    assert wire["quote"] == source["quote"]
    assert wire["history_ids"] == source["history_ids"]


@pytest.mark.parametrize("bad", ["S999", "O1", "canonical-version"])
def test_decode_never_guesses_unknown_wrong_kind_or_canonical_input(bad):
    handles = LearningHandles()
    handles.issue({"entry_version_id": "canonical-version", "object_id": "owner"})
    with pytest.raises(ValueError, match="Unknown S reference handle"):
        handles.decode({"entry_version_id": bad})


def test_schema_enums_match_field_kind_and_do_not_rewrite_descriptions():
    handles = LearningHandles()
    handles.issue({"object_id": "same", "entry_version_id": "same"})
    schema = {
        "properties": {
            "focus_object_ids": {"items": {"enum": ["same"]}},
            "target_entry_version_id": {"anyOf": [{"enum": ["same"]}, {"type": "null"}]},
            "decision": {"enum": ["same"], "description": "same"},
        }
    }
    view = handles.schema(schema)["properties"]
    assert view["focus_object_ids"]["items"]["enum"] == ["O1"]
    assert view["target_entry_version_id"]["anyOf"][0]["enum"] == ["S1"]
    assert view["decision"] == schema["properties"]["decision"]


def test_real_material_types_round_trip_with_fallback_target_and_history():
    request = request_with_entries()
    request = request.model_copy(
        update={
            "question_recipients": (
                CapabilityQuestionRecipient(
                    object_id="engineer",
                    object_name="Engineer",
                    state_entry_version_ids=("entry-0",),
                ),
            ),
            "owner_candidates": (
                request.owner_candidates[0].model_copy(update={"is_company_fallback": True}),
            ),
        }
    )
    context = material_context(request).model_dump(mode="json")
    handles = LearningHandles()
    view = handles.issue(context)
    assert MaterialContext.model_validate_json(json.dumps(view)).model_dump(mode="json") == view
    assert view["owners"][0]["is_company_fallback"] is True
    assert view["question_recipients"][0]["object_id"].startswith("O")
    assert view["question_recipients"][0]["state_entry_version_ids"][0].startswith("S")
    assert view["target"]["kind"] == "synthesized"
    assert handles.decode(view) == context


def test_reference_repair_maps_reference_paths_but_never_quote_paths():
    handles = LearningHandles()
    handles.issue({"entry_version_id": "source", "owner_object_id": "company"})
    original = {
        "assessment": {
            "owner_object_id": "company",
            "cases": [
                {
                    "observations": [{"entry_version_id": "source", "quote": "source company S1"}],
                }
            ],
        }
    }
    repair = {
        "rejected_response_json": json.dumps(original),
        "issues": [
            {
                "path": "/assessment/cases/0/observations/0/entry_version_id",
                "rejected_reference": "bad",
                "issued_references": ["source"],
            },
            {
                "path": "/assessment/owner_object_id",
                "rejected_reference": "company",
                "issued_references": ["company"],
            },
            {
                "path": "/assessment/cases/0/observations/0/quote",
                "rejected_reference": "source",
                "issued_references": ["source", "company"],
            },
        ],
    }
    view = handles.display(repair)
    assert view["issues"][0]["issued_references"] == ["S1"]
    assert view["issues"][0]["rejected_reference"] == "bad"
    assert view["issues"][1]["issued_references"] == ["O1"]
    assert view["issues"][2] == repair["issues"][2]
    assert handles.decode(json.loads(view["rejected_response_json"])) == original
    with pytest.raises(ValueError):
        handles.decode({"entry_version_id": "bad"})


def test_acknowledgement_keeps_rejection_and_does_not_mutate_audit_receipt():
    receipt = {"status": "accepted", "outcome": {"disposition": "learned_belief", "audit": "full"}}
    assert learning_acknowledgement(receipt, "seed") == {
        "status": "accepted",
        "seed_id": "seed",
        "disposition": "learned_belief",
    }
    assert receipt["outcome"]["audit"] == "full"
    rejection = {"status": "rejected", "quote_issues": [{"source_statement": "Exact source."}]}
    assert learning_acknowledgement(rejection, "seed") == rejection


def test_malformed_fields_survive_for_existing_schema_validation():
    handles = LearningHandles()
    malformed = {"result": {"assessment": None, "unknown": True, "entry_version_id": 3}}
    assert handles.decode(malformed) == malformed


def test_pass_known_handle_does_not_grant_question_read_authority():
    handles = LearningHandles()
    question = request_with_entries()
    handles.issue(material_context(question).model_dump(mode="json"))
    other_question = handles.issue({"entry_version_ids": ["other-question-only"]})
    decoded = handles.decode(other_question)
    with pytest.raises(ValueError, match="Unissued entry version IDs") as rejected:
        read_material(question, tuple(decoded["entry_version_ids"]))
    assert str(rejected.value) == (
        "Unissued entry version IDs: ['other-question-only']; use known material handles"
    )


def test_tuple_read_feedback_uses_existing_handles_without_issuing_rejected_references():
    handles = LearningHandles()
    handles.issue({"entry_version_id": "cursor-version"})
    receipt = {
        "status": "needs_material",
        "pending_reads": (
            {"kind": "history", "entry_version_id": "cursor-version", "after_sequence": 12},
        ),
        "issues": ({"entry_version_ids": ("unknown-rejected-version",)},),
    }
    view = handles.display(receipt)
    assert view["pending_reads"][0]["entry_version_id"] == "S1"
    assert handles.decode({"entry_version_id": view["pending_reads"][0]["entry_version_id"]}) == {
        "entry_version_id": "cursor-version"
    }
    assert view["issues"][0]["entry_version_ids"] == ["unknown-rejected-version"]
    with pytest.raises(ValueError, match="Unknown S reference handle"):
        handles.decode({"entry_version_id": "unknown-rejected-version"})
