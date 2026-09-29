"""Compact native output removes fixed fields without choosing semantic values."""

import copy
import json

import jsonschema
import pytest

from fyralis.providers.codex_cli import (
    _belief_reconciliation_output_schema,
    _parse_belief_reconciliation_response,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.native_joint_wire import expand, schema
from fyralis.semantic_loop.belief_reconciliation import (
    JointResponsePathError,
    compile_reconciliation,
)
from fyralis.semantic_loop.question_review import direct_schema
from tests.providers.test_goal_reconciliation import request as goal_request
from tests.support.providers_question_review import fixture


def _schema(request):
    full = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    return full, schema(full)


def test_native_identity_requires_a_specific_passage_occurrence() -> None:
    request, _ = fixture()
    full, _ = _schema(request)
    mention = full["$defs"]["IdentityWireMention"]
    assert mention["properties"]["occurrence"] == {"type": "integer", "minimum": 1}
    assert "occurrence" in mention["required"]


def test_native_investigation_opening_requires_one_semantic_choice() -> None:
    request, _ = fixture()
    _, compact = _schema(request)
    final = next(
        item
        for item in compact["properties"]["response"]["anyOf"]
        if "open_investigations" in item["properties"]
    )
    opening_schema = final["properties"]["open_investigations"]["items"]
    opening = {
        "focus_objects": ["h_object"],
        "question": "What blocks access?",
        "materiality": "Access affects a planned launch.",
        "resolution_need": "A decision about access.",
        "reviewed_investigation_ids": [],
        "novelty_reason": None,
        "reuse_investigation_id": None,
        "seed_evidence_handles": ["h_source"],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(opening, opening_schema)
    jsonschema.validate(
        {**opening, "novelty_reason": "A distinct access decision."}, opening_schema
    )
    jsonschema.validate({**opening, "reuse_investigation_id": "inq-existing"}, opening_schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            {
                **opening,
                "novelty_reason": "A distinct access decision.",
                "reuse_investigation_id": "inq-existing",
            },
            opening_schema,
        )


def test_unissued_inquiry_keep_open_without_active_target_is_inert() -> None:
    request, _ = fixture()
    assert not request.activated_investigations
    decision = {
        "investigation": "ih_unissued",
        "disposition": "keep_open",
        "reason": "Still unresolved.",
        "evidence_handles": [],
        "working_state": "A possible update.",
        "next_needed": "A decision.",
        "durability": None,
    }
    response = {
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [decision],
        }
    }
    parsed = _parse_belief_reconciliation_response(request, json.dumps(response).encode())
    assert parsed.investigation_decisions == ()

    response["response"]["investigation_decisions"][0]["disposition"] = "resolved"
    with pytest.raises(JointResponsePathError) as caught:
        _parse_belief_reconciliation_response(request, json.dumps(response).encode())
    assert caught.value.path == "/response/investigation_decisions/0"
    assert caught.value.kind == "unissued_investigation_decision"


def test_new_state_compact_wire_expands_to_full_canonical_shape() -> None:
    request, _ = fixture()
    full, compact = _schema(request)
    owner = request.objects[0].object.token
    evidence = request.trigger_evidence_handles[0].token
    proposal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": owner,
                    "beliefs": [
                        {
                            "decision": "current",
                            "stable_question": "What is the release condition?",
                            "current_answer": "Atlas needs release verification.",
                            "admission_path": "direct_durable",
                            "consequence": "Defines the release condition.",
                            "basis_evidence_handles": [evidence],
                            "contextual_objects": [],
                        }
                    ],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
        },
    }
    jsonschema.validate(proposal, compact)
    expanded = expand(proposal)
    jsonschema.validate(expanded, full)
    belief = expanded["response"]["objects"][0]["beliefs"][0]
    assert belief["belief"] is None
    assert belief["inherit_prior_support"] is False
    assert belief["current_answer"] == "Atlas needs release verification."
    parsed = _parse_belief_reconciliation_response(
        request, json.dumps({"response": expanded["response"]}).encode()
    )
    assert compile_reconciliation(request, parsed).calls
    bad = copy.deepcopy(proposal)
    del bad["response"]["objects"][0]["beliefs"][0]["current_answer"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, compact)


def test_goal_add_omits_only_fixed_fields() -> None:
    request = goal_request()
    full, compact = _schema(request)
    goal = {
        "operation": "add",
        "owner": request.objects[0].object.token,
        "desired_state": "Launch Atlas after release verification.",
        "standing": "inferred",
        "grounded_objects": [request.objects[0].object.token],
        "contextual_objects": [],
        "basis_evidence": ["h_e2"],
        "reason": "The source describes a continuing launch pursuit.",
    }
    proposal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [goal],
        },
    }
    jsonschema.validate(proposal, compact)
    expanded = expand(proposal)
    jsonschema.validate(expanded, full)
    assert expanded["response"]["goal_updates"][0]["goal"] is None
    assert expanded["response"]["goal_updates"][0]["inherit_prior_support"] is False
    assert expanded["response"]["goal_updates"][0]["desired_state"] == goal["desired_state"]


def test_native_wire_deduplicates_set_like_object_and_evidence_references() -> None:
    request = goal_request()
    owner = request.objects[0].object.token
    proposal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [
                {
                    "operation": "add",
                    "owner": owner,
                    "desired_state": "Launch Atlas.",
                    "standing": "inferred",
                    "grounded_objects": [owner, owner],
                    "contextual_objects": [owner, owner],
                    "basis_evidence": ["h_e2", "h_e2"],
                    "reason": "The source describes the launch.",
                }
            ],
        },
    }
    goal = expand(proposal)["response"]["goal_updates"][0]
    assert goal["grounded_objects"] == [owner]
    assert goal["contextual_objects"] == [owner]
    assert goal["basis_evidence"] == ["h_e2"]


def test_identity_match_omits_create_fields_but_retains_referent_choice() -> None:
    request, _ = fixture()
    full, compact = _schema(request)
    proposal = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Atlas",
                                    "passage": "S1/P1",
                                    "occurrence": 1,
                                },
                                "targets": ["S1/C1"],
                                "support": [],
                                "reason": "The source refers to the issued Atlas project.",
                                "author_fallback": False,
                            }
                        ]
                    },
                    "withdrawal_reason": None,
                }
            ],
            "finish": True,
        },
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
        },
    }
    jsonschema.validate(proposal, compact)
    expanded = expand(proposal)
    jsonschema.validate(expanded, full)
    row = expanded["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
    assert row["targets"] == ["S1/C1"]
    assert row["mention"]["quote"] is None
    assert row["local_id"] is None
    bad = copy.deepcopy(proposal)
    del bad["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["targets"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, compact)


def test_other_identity_actions_expand_only_their_fixed_fields() -> None:
    request, _ = fixture()
    full, compact = _schema(request)
    common = {
        "mention": {"text": "Atlas", "passage": "S1/P1", "occurrence": 1},
        "support": [],
        "reason": "The source context distinguishes the reference.",
        "author_fallback": False,
    }
    rows = [
        {"action": "create", **common, "local_id": "N1", "name": "Atlas", "kind": "project"},
        {"action": "ambiguous", **common, "targets": ["S1/C1", "S1/C2"]},
        {"action": "unresolved", **common},
        {"action": "not_entity", **common},
    ]
    proposal = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {"proposals": rows},
                    "withdrawal_reason": None,
                }
            ],
            "finish": True,
        },
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
        },
    }
    jsonschema.validate(proposal, compact)
    expanded = expand(proposal)
    jsonschema.validate(expanded, full)
    completed = expanded["identity_batch"]["sources"][0]["decisions"]["proposals"]
    assert completed[0]["targets"] == []
    assert completed[1]["targets"] == ["S1/C1", "S1/C2"]
    assert completed[2]["targets"] == completed[3]["targets"] == []
    assert all(row["mention"]["quote"] is None for row in completed)


def test_goal_lifecycle_wire_expands_without_changing_meaning() -> None:
    request = goal_request()
    full, compact = _schema(request)
    basis = ["h_e2"]
    proposal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [
                {
                    "operation": "revise",
                    "goal": "h_goal",
                    "desired_state": "Deliver Atlas after release verification.",
                    "standing": "inferred",
                    "grounded_objects": ["atlas"],
                    "contextual_objects": [],
                    "basis_evidence": basis,
                    "inherit_prior_support": True,
                    "reason": "The target condition changed.",
                },
                {
                    "operation": "close",
                    "goal": "h_goal",
                    "standing": "inferred",
                    "basis_evidence": basis,
                    "close_reason": "achieved",
                    "reason": "The outcome was verified.",
                },
                {
                    "operation": "reopen",
                    "goal": "h_goal",
                    "standing": "inferred",
                    "basis_evidence": basis,
                    "reason": "New evidence shows the outcome was not durable.",
                },
            ],
        },
    }
    jsonschema.validate(proposal, compact)
    completed = expand(proposal)
    jsonschema.validate(completed, full)
    rows = completed["response"]["goal_updates"]
    assert rows[0]["desired_state"] == proposal["response"]["goal_updates"][0]["desired_state"]
    assert rows[0]["owner"] is None
    assert rows[1]["desired_state"] is None
    assert rows[1]["inherit_prior_support"] is True
    assert rows[2]["close_reason"] is None


def test_existing_state_support_and_required_review_expand_structurally() -> None:
    request, _ = fixture()
    full, compact = _schema(request)
    proposal = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": request.objects[0].object.token,
                    "beliefs": [
                        {
                            "decision": "current",
                            "belief": "h_existing",
                            "basis_evidence_handles": [request.evidence[0].handle.token],
                        },
                        {"decision": "unaffected", "belief": "h_review"},
                    ],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
        },
    }
    jsonschema.validate(proposal, compact)
    completed = expand(proposal)
    jsonschema.validate(completed, full)
    support, review = completed["response"]["objects"][0]["beliefs"]
    assert support["current_answer"] is None
    assert support["basis_evidence_handles"] == [request.evidence[0].handle.token]
    assert review["basis_evidence_handles"] == []
    assert review["admission_path"] is None
