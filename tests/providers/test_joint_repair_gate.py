"""Exercise schema/admission agreement at edit-count boundaries."""

import copy

import jsonschema
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fyralis.providers.codex_cli import _belief_reconciliation_output_schema
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.native_joint_repair import apply, apply_targets, schema
from fyralis.semantic_loop.question_review import direct_schema
from tests.providers.test_goal_reconciliation import request as goal_request
from tests.support.providers_shared_identity_core import final


def test_local_object_review_can_remove_one_selected_state_row_and_preserve_siblings():
    previous = {"identity_batch": None, **final()}
    section = previous["response"]["objects"][0]
    first = copy.deepcopy(section["beliefs"][0])
    section["beliefs"] = [first, {**first, "topic": "Other question?"}]
    sibling = {**copy.deepcopy(section), "object": "h_sibling"}
    previous["response"]["objects"].append(sibling)
    feedback = {
        "code": "canonical_admission_rejected",
        "semantic_rows": {
            "object_sections": [{"index": 0}],
            "goal_rows": [],
            "opening_rows": [],
            "decision_rows": [],
        },
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
        "object_edits": [{"index": 0, "replacement": {**section, "beliefs": [first]}}],
        "opening_edits": [],
        "decision_edits": [],
    }
    updated = apply(previous, repair, feedback=feedback, readable_evidence={"e2", "h_trigger"})
    assert updated["response"]["objects"][0]["beliefs"] == [first]
    assert updated["response"]["objects"][1] == sibling
    assert len(previous["response"]["objects"][0]["beliefs"]) == 2


def test_support_only_review_can_remove_the_selected_object_section():
    previous = {"identity_batch": None, **final()}
    section = previous["response"]["objects"][0]
    section["beliefs"].append({**section["beliefs"][0], "topic": "Another question?"})
    sibling = {**copy.deepcopy(section), "object": "h_sibling"}
    previous["response"]["objects"].append(sibling)
    feedback = {
        "code": "canonical_admission_rejected",
        "errors": ["semantic_repair[5]|call_5:object_state_visible_target_support_only"],
        "semantic_rows": {
            "object_sections": [{"index": 0}],
            "goal_rows": [],
            "opening_rows": [],
            "decision_rows": [],
        },
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
        "object_edits": [{"index": 0, "replacement": {**section, "beliefs": []}}],
        "opening_edits": [],
        "decision_edits": [],
    }
    updated = apply(previous, repair, feedback=feedback, readable_evidence={"e2", "h_trigger"})
    assert updated["response"]["objects"] == [sibling]
    assert previous["response"]["objects"][0]["beliefs"]
    with pytest.raises(ValueError, match="sibling rows"):
        apply(
            previous,
            repair,
            feedback={**feedback, "errors": ["unrelated_rejection"]},
            readable_evidence={"e2", "h_trigger"},
        )


@pytest.mark.parametrize("count", [1, 7, 8, 9, 20])
@pytest.mark.parametrize("kind", ["state", "goal", "object", "opening", "decision"])
def test_selected_rows_can_all_be_repaired_without_rewriting_siblings(count, kind):
    request = goal_request()
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request,
                dynamic_identity=True,
                contextual_participants=True,
            ),
            selector_mode=True,
        ),
        request,
    )
    previous = {"identity_batch": None, **final()}
    response = previous["response"]
    belief = response["objects"][0]["beliefs"][0]
    belief.update(contextual_objects=[], basis_evidence_handles=["e2"])
    section = response["objects"][0]
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_created_1",
        "desired_state": "Finish the milestone.",
        "standing": "declared",
        "grounded_objects": ["h_created_1"],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "Explicit pursuit.",
    }
    opening = {
        "materiality": "This changes the launch plan.",
        "question": "What blocks launch?",
        "resolution_need": "Find remaining blockers.",
        "focus_objects": ["h_created_1"],
        "seed_evidence_handles": ["e2"],
        "reviewed_investigation_ids": [],
        "novelty_reason": "Distinct uncertainty.",
        "reuse_investigation_id": None,
    }
    decision = {
        "investigation": "ih_inquiry",
        "disposition": "keep_open",
        "reason": "Still open.",
        "evidence_handles": [],
        "working_state": None,
        "next_needed": "Find the blocker.",
        "durability": None,
    }
    field, row = {
        "state": ("objects", section),
        "object": ("objects", section),
        "goal": ("goal_updates", goal),
        "opening": ("open_investigations", opening),
        "decision": ("investigation_decisions", decision),
    }[kind]
    response[field] = [copy.deepcopy(row) for _ in range(count + 1)]
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
    }
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {"object": "h_created_1", "belief": "h_existing", "topic": "Existing context?"},
        ],
    }
    if kind in {"state", "goal"}:
        response[field][-1] = {**row, "object" if kind == "state" else "owner": "h_unrelated"}
    else:
        repair.update(object_edits=[], opening_edits=[], decision_edits=[])
        feedback = {
            "code": "canonical_semantic_repair",
            "semantic_rows": {
                "object_sections": [],
                "goal_rows": [],
                "opening_rows": [],
                "decision_rows": [],
            },
        }
        feedback["semantic_rows"][{"object": "object_sections"}.get(kind, kind + "_rows")] = [
            {"index": i} for i in range(count)
        ]
    for i in range(count):
        if kind == "state":
            edit = {
                "object_index": i,
                "belief_index": 0,
                "replacement": {**belief, "current_answer": "Reviewed answer."},
            }
        elif kind == "object":
            edit = {
                "index": i,
                "replacement": {
                    **section,
                    "beliefs": [
                        {**belief, "current_answer": "Reviewed answer."},
                    ],
                },
            }
        else:
            edit = {
                "index": i,
                "replacement": {
                    **row,
                    {
                        "goal": "reason",
                        "opening": "novelty_reason",
                        "decision": "reason",
                    }[kind]: "Reviewed with the newly delivered context.",
                },
            }
        repair[kind + "_edits"].append(edit)
    before = copy.deepcopy(previous)
    jsonschema.validate(repair, schema(joint, previous, feedback))
    updated = apply(previous, repair, feedback=feedback, readable_evidence={"e2", "h_trigger"})
    assert updated["response"][field][-1] == before["response"][field][-1]
    assert all(updated["response"][field][i] != before["response"][field][i] for i in range(count))
    assert previous == before
    duplicated = copy.deepcopy(repair)
    duplicated[kind + "_edits"].append(repair[kind + "_edits"][0])
    with pytest.raises(ValueError, match=r"repeated|contract"):
        apply(previous, duplicated, feedback=feedback, readable_evidence={"e2", "h_trigger"})


@settings(max_examples=100, deadline=None, derandomize=True)
@given(selected=st.sets(st.integers(min_value=0, max_value=23), min_size=1))
def test_local_repairs_preserve_siblings_and_are_independent_of_edit_order(selected):
    """Generate different affected-row combinations, including multiple owners."""
    previous = {"identity_batch": None, **final()}
    row = previous["response"]["objects"][0]["beliefs"][0]
    previous["response"]["objects"] = [
        {
            "object": f"h_owner_{owner}",
            "remove": [],
            "beliefs": [
                {**row, "stable_question": f"Question {owner * 6 + index}?"} for index in range(6)
            ],
        }
        for owner in range(4)
    ]
    targets = [
        {"path": f"/response/objects/{i // 6}/beliefs/{i % 6}", "kind": "state_belief"}
        for i in sorted(selected)
    ]
    feedback = {"targets": targets}
    edits = [
        {
            "path": target["path"],
            "replacement": {
                **previous["response"]["objects"][i // 6]["beliefs"][i % 6],
                "current_answer": f"Corrected answer {i}.",
            },
        }
        for i, target in zip(sorted(selected), targets, strict=True)
    ]
    repair = {"full_repair_required": False, "edits": edits}
    before = copy.deepcopy(previous)
    forward = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    backward = apply_targets(
        previous,
        {**repair, "edits": list(reversed(edits))},
        feedback=feedback,
        readable_evidence={"h_trigger"},
    )
    assert forward == backward
    for i in range(24):
        old = before["response"]["objects"][i // 6]["beliefs"][i % 6]
        new = forward["response"]["objects"][i // 6]["beliefs"][i % 6]
        assert (new != old) == (i in selected)
    invalid = {**repair, "edits": [*edits, {"path": "/response/objects/4", "replacement": {}}]}
    with pytest.raises(ValueError):
        apply_targets(previous, invalid, feedback=feedback, readable_evidence={"h_trigger"})
    assert previous == before


@pytest.mark.parametrize("count", [0, 1, 8, 9, 100])
def test_identity_repairs_cover_only_selected_source_decisions(count):
    request = goal_request()
    joint = joint_identity_schema(
        _belief_reconciliation_output_schema(request, dynamic_identity=True),
        selector_mode=True,
    )
    row = {
        "action": "match",
        "decision_key": "I1",
        "subject": "Lantern",
        "targets": ["S1/C1"],
        "local_id": None,
        "name": None,
        "kind": None,
        "support": [],
        "reason": "Existing candidate.",
        "author_fallback": False,
    }
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {**copy.deepcopy(row), "decision_key": f"I{i + 1}"}
                            for i in range(count)
                        ]
                    },
                }
            ]
        },
        **final(),
    }
    previous["identity_batch"]["sources"].append(
        {"source": "S2", "decisions": {"proposals": [copy.deepcopy(row)]}}
    )
    feedback = {
        "code": "identity_rejected",
        "issues": [
            {
                "source": "S1",
                "path": [
                    "identity_batch",
                    "sources",
                    0,
                    "decisions",
                    "proposals",
                    index,
                    "targets",
                ],
            }
            for index in range(count)
        ],
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [
            {
                "source_index": 0,
                "proposal_index": index,
                "replacement": {**row, "decision_key": f"I{index + 1}", "targets": ["S1/C2"]},
            }
            for index in range(count)
        ],
        "state_edits": [],
        "goal_edits": [],
    }
    jsonschema.validate(repair, schema(joint, previous, feedback))
    before = copy.deepcopy(previous)
    updated = apply(previous, repair, feedback=feedback, readable_evidence=set())
    assert updated["response"] == before["response"]
    rows = updated["identity_batch"]["sources"][0]["decisions"]["proposals"]
    assert all(row["targets"] == ["S1/C2"] for row in rows[:count])
    assert updated["identity_batch"]["sources"][1] == before["identity_batch"]["sources"][1]
    assert previous == before
    repair["identity_edits"].append(
        {"source_index": 1, "proposal_index": 0, "replacement": {**row, "targets": ["S2/C2"]}}
    )
    with pytest.raises(ValueError, match="unrelated"):
        apply(previous, repair, feedback=feedback, readable_evidence=set())
