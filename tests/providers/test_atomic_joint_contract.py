"""Only lookup tools and the versioned direct wire are exposed to the atomic model."""

import copy
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import (
    _atomic_joint_prompt,
    _atomic_joint_repair_payload,
    _atomic_joint_repair_prompt,
    _atomic_joint_target_payload,
    _atomic_joint_target_prompt,
    _belief_reconciliation_output_schema,
    _belief_reconciliation_payload,
    _mcp_command_config,
    _native_joint_payload,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.native_joint_repair import apply as apply_context_repair
from fyralis.providers.native_joint_repair import apply_targets, editable_rows, target_schema
from fyralis.providers.native_joint_repair import schema as context_repair_schema
from fyralis.semantic_loop import reconciliation_request
from fyralis.semantic_loop.question_review import direct_schema
from tests.providers.shared_identity_fixture import SharedFixture
from tests.providers.test_goal_reconciliation import request as goal_request
from tests.support.providers_question_review import fixture
from tests.support.providers_shared_identity_core import final


def test_atomic_tool_configuration_has_lookup_without_identity_write() -> None:
    config = _mcp_command_config(
        "http://localhost/search",
        "TOKEN",
        600,
        identity_lookup_enabled=True,
        goal_lookup_enabled=True,
        evidence_read_enabled=True,
    )
    rendered = " ".join(config)
    assert "lookup_objects" in rendered
    assert "lookup_goals" in rendered
    assert "read_evidence" in rendered
    assert "apply_identity_decisions" not in rendered
    assert "stage_state_changes" not in rendered


def test_exhausted_search_budget_removes_callable_search() -> None:
    config = _mcp_command_config(
        "http://localhost/search",
        "TOKEN",
        600,
        identity_lookup_enabled=True,
        evidence_read_enabled=True,
        search_enabled=False,
    )
    assert "search_memory" not in " ".join(config)
    prompt = _atomic_joint_prompt(
        reconciliation_request(SharedFixture().turn, identity_pending=True),
        [{"source": "S1", "passages": []}],
        goal_lookup_enabled=False,
        investigation_lookup_enabled=False,
        repair_feedback={"code": "proposal_review_requires_full_repair"},
        search_enabled=False,
    )
    assert "Callable tools: read_evidence, lookup_objects." in prompt


def test_native_prompt_has_one_tool_inventory_and_correct_basis_contract() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    prompt = _atomic_joint_prompt(
        request,
        [{"source": "S1", "passages": [{"handle": "S1/P1", "text": "Lantern"}]}],
        goal_lookup_enabled=True,
        investigation_lookup_enabled=True,
        repair_feedback=None,
    )
    assert "Use no tools" not in prompt
    assert "PURSUITS BEFORE STAGING" not in prompt
    assert (
        "Callable tools: search_memory, read_evidence, lookup_objects, lookup_goals, "
        "lookup_investigations." in prompt
    )
    assert "State and Goal basis fields cite issued Evidence handles, not passage handles" in prompt
    assert "identity_sources=" in prompt
    assert "copy the exact short surface text from that passage without paraphrasing" in prompt
    assert "## Investigations" in prompt


def test_complete_investigation_catalog_is_available_on_first_joint_call() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    catalog = {
        "complete": True,
        "total": 1,
        "items": [
            {
                "investigation_id": "inquiry-existing",
                "question": "What blocks access?",
                "resolution_need": "An access decision",
                "access_compartments": (),
            }
        ],
    }
    prompt = _atomic_joint_prompt(
        request,
        [{"source": "S1", "passages": []}],
        goal_lookup_enabled=False,
        investigation_lookup_enabled=True,
        initial_investigation_catalog=catalog,
        repair_feedback=None,
    )
    assert "OPEN_INVESTIGATION_CATALOG_JSON_BEGIN" in prompt
    assert '"investigation_id":"inquiry-existing"' in prompt
    assert "Never leave both fields null on an opening" in prompt


def test_native_payload_defines_each_object_and_evidence_once() -> None:
    request, _ = fixture()
    original = _belief_reconciliation_payload(request)
    native = _native_joint_payload(request)
    definitions = {item["handle"]: item for item in native["object_catalog"]}
    assert definitions
    assert native["evidence"] == original["evidence"]
    for owner in native["objects"]:
        assert owner["object"] in definitions
        assert not {"kind", "canonical_name", "aliases"} & owner.keys()
        for belief in owner["current_beliefs"]:
            assert "basis_preview" not in belief
            assert set(belief.get("basis_evidence_handles", ())) <= {
                item["handle"] for item in native["evidence"]
            }


def test_atomic_wire_requires_passage_and_contextual_fields() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    schema = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    mention = schema["$defs"]["IdentityWireMention"]
    assert "passage" in mention["properties"]
    assert mention["properties"]["passage"] == {"type": "string", "minLength": 1}
    assert mention["properties"]["quote"] == {"type": "null"}
    response = next(
        item
        for item in schema["properties"]["response"]["anyOf"]
        if "objects" in item["properties"]
    )
    belief = response["properties"]["objects"]["items"]["properties"]["beliefs"]["items"]
    assert "contextual_objects" in belief["properties"]


def test_atomic_provider_renders_one_lookup_only_turn() -> None:
    fixture = SharedFixture()
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append((command, prompt))
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"identity_batch": None, **final()}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    result = provider.propose_atomic_joint_batch(
        fixture.turn,
        [{"source": "S1", "passages": [{"handle": "S1/P1", "start": 0, "end": 20}]}],
        fixture.search,
        lambda _: {},
        lambda: fixture.turn,
    )
    assert result["identity_batch"] is None
    assert len(calls) == 1
    command, prompt = calls[0]
    enabled = next(part for part in command if "enabled_tools=" in part)
    assert "lookup_objects" in enabled
    assert "apply_identity_decisions" not in enabled + prompt
    assert "stage_state_changes" not in enabled + prompt
    assert "identity_sources=" in prompt


def test_context_review_keeps_unchanged_rows_and_rejects_bad_edits() -> None:
    previous = {"identity_batch": None, **final()}
    first = previous["response"]["objects"][0]["beliefs"][0]
    first["contextual_objects"] = []
    previous["response"]["objects"][0]["beliefs"].append(
        {**first, "stable_question": "Who owns the rollout?", "current_answer": "Nora."}
    )
    previous["response"]["objects"].append(
        {"object": "h_unrelated", "beliefs": [{**first}], "remove": []}
    )
    feedback = {
        "new_state": [{"object": "h_created_1", "topic": first["stable_question"]}],
        "new_goals": [],
    }
    read = {"h_trigger"}
    assert (
        apply_context_repair(
            previous,
            {
                "full_repair_required": False,
                "identity_edits": [],
                "state_edits": [],
                "goal_edits": [],
            },
            feedback=feedback,
            readable_evidence=read,
        )
        == previous
    )
    assert (
        apply_context_repair(
            previous,
            {
                "full_repair_required": True,
                "identity_edits": [],
                "state_edits": [],
                "goal_edits": [],
            },
            feedback=feedback,
            readable_evidence=read,
        )
        is None
    )
    replacement = {**first, "current_answer": "Project Lantern's milestone is August 9."}
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": replacement}],
        "goal_edits": [],
    }
    changed = apply_context_repair(previous, repair, feedback=feedback, readable_evidence=read)
    assert changed is not None
    assert changed["response"]["objects"][0]["beliefs"][0]["current_answer"].endswith("August 9.")
    assert previous["response"]["objects"][0]["beliefs"][0]["current_answer"].endswith("August 7.")
    assert (
        changed["response"]["objects"][0]["beliefs"][1]
        == previous["response"]["objects"][0]["beliefs"][1]
    )
    assert changed["response"]["objects"][1] == previous["response"]["objects"][1]
    revealed_feedback = {
        **feedback,
        "new_state": [{**feedback["new_state"][0], "belief": "h_existing_belief"}],
    }
    revision = {**replacement, "belief": "h_existing_belief"}
    revised = apply_context_repair(
        previous,
        {
            **repair,
            "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": revision}],
        },
        feedback=revealed_feedback,
        readable_evidence=read,
    )
    assert revised is not None
    assert revised["response"]["objects"][0]["beliefs"][0]["belief"] == "h_existing_belief"
    for bad, message in (
        (
            {
                **repair,
                "state_edits": [{"object_index": 0, "belief_index": 1, "replacement": replacement}],
            },
            "unrelated",
        ),
        (
            {
                **repair,
                "state_edits": [{"object_index": 1, "belief_index": 0, "replacement": replacement}],
            },
            "unrelated",
        ),
        ({**repair, "state_edits": [repair["state_edits"][0]] * 2}, "repeated"),
        (
            {
                **repair,
                "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": None}],
            },
            "complete replacement",
        ),
        (
            {
                **repair,
                "state_edits": [
                    {
                        "object_index": 0,
                        "belief_index": 0,
                        "replacement": {**replacement, "basis_evidence_handles": ["h_unread"]},
                    }
                ],
            },
            "not delivered",
        ),
        (
            {
                **repair,
                "state_edits": [
                    {
                        "object_index": 0,
                        "belief_index": 0,
                        "replacement": {**replacement, "belief": "h_other"},
                    }
                ],
            },
            "revealed belief",
        ),
        ({"full_repair_required": False, "object_edits": [], "goal_edits": []}, "invalid shape"),
    ):
        with pytest.raises(ValueError, match=message):
            apply_context_repair(previous, bad, feedback=feedback, readable_evidence=read)


def test_late_state_review_can_compare_differently_worded_questions_on_its_owner() -> None:
    previous = {"identity_batch": None, **final()}
    first = previous["response"]["objects"][0]["beliefs"][0]
    second = {**first, "stable_question": "Who can authorize the checkpoint?"}
    previous["response"]["objects"][0]["beliefs"].append(second)
    previous["response"]["objects"].append(
        {"object": "h_unrelated", "beliefs": [{**first}], "remove": []}
    )
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {
                "object": "h_created_1",
                "belief": {"token": "h_revealed"},
                "topic": "Which actor decides the checkpoint?",
            }
        ],
        "new_goals": [],
    }
    assert editable_rows(previous, feedback)["state_rows"] == [
        {"object_index": 0, "belief_index": 0},
        {"object_index": 0, "belief_index": 1},
    ]
    amended = apply_context_repair(
        previous,
        {
            "full_repair_required": False,
            "identity_edits": [],
            "state_edits": [
                {
                    "object_index": 0,
                    "belief_index": 1,
                    "replacement": {**second, "belief": "h_revealed", "stable_question": None},
                }
            ],
            "goal_edits": [],
        },
        feedback=feedback,
        readable_evidence={"h_trigger"},
    )
    assert amended is not None
    assert amended["response"]["objects"][0]["beliefs"][0] == first
    assert amended["response"]["objects"][0]["beliefs"][1]["belief"] == "h_revealed"
    assert amended["response"]["objects"][1] == previous["response"]["objects"][1]


def test_late_state_review_selects_rows_on_related_objects_only() -> None:
    previous = {"identity_batch": None, **final()}
    first = previous["response"]["objects"][0]["beliefs"][0]
    previous["response"]["objects"].append(
        {"object": "h_unrelated", "beliefs": [{**first}], "remove": []}
    )
    previous["response"]["goal_updates"] = [
        {
            "operation": "add",
            "goal": None,
            "owner": "h_unrelated",
            "desired_state": "Ship unrelated work.",
            "standing": "declared",
            "grounded_objects": [],
            "contextual_objects": ["h_related"],
            "basis_evidence": ["h_trigger"],
            "inherit_prior_support": False,
            "close_reason": None,
            "reason": "Source support.",
        },
        {
            "operation": "add",
            "goal": None,
            "owner": "h_unrelated",
            "desired_state": "Ship other work.",
            "standing": "declared",
            "grounded_objects": [],
            "contextual_objects": [],
            "basis_evidence": ["h_trigger"],
            "inherit_prior_support": False,
            "close_reason": None,
            "reason": "Source support.",
        },
    ]
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {
                "object": "h_hidden_owner",
                "belief": {"token": "h_revealed"},
                "topic": "Existing question",
                "contextual_object_handles": ["h_created_1", "h_related"],
                "grounded_object_handles": [],
            }
        ],
        "new_goals": [],
    }
    assert editable_rows(previous, feedback)["state_rows"] == [
        {"object_index": 0, "belief_index": 0}
    ]
    assert editable_rows(previous, feedback)["goal_rows"] == [{"index": 0}]
    payload = _atomic_joint_repair_payload(
        reconciliation_request(SharedFixture().turn, identity_pending=True),
        previous,
        feedback,
    )
    assert "previous_proposal" not in payload
    assert payload["affected_state_rows"] == [
        {"object_index": 0, "belief_index": 0, "object": "h_created_1", "proposal": first}
    ]
    assert payload["affected_goal_rows"] == [
        {"index": 0, "proposal": previous["response"]["goal_updates"][0]}
    ]
    assert "Ship other work." not in json.dumps(payload)
    amended = apply_context_repair(
        previous,
        {
            "full_repair_required": False,
            "identity_edits": [],
            "state_edits": [
                {
                    "object_index": 0,
                    "belief_index": 0,
                    "replacement": {**first, "current_answer": "Updated answer."},
                }
            ],
            "goal_edits": [
                {
                    "index": 0,
                    "replacement": {
                        **previous["response"]["goal_updates"][0],
                        "reason": "Updated source support.",
                    },
                }
            ],
        },
        feedback=feedback,
        readable_evidence={"h_trigger"},
    )
    assert amended is not None
    assert amended["response"]["objects"][1] == previous["response"]["objects"][1]
    assert amended["response"]["goal_updates"][0]["reason"] == "Updated source support."
    assert amended["response"]["goal_updates"][1] == previous["response"]["goal_updates"][1]


def test_context_review_goal_edits_are_scoped_and_keep_siblings() -> None:
    previous = {"identity_batch": None, **final()}
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_created_1",
        "desired_state": "Complete the Lantern checkpoint.",
        "standing": "declared",
        "grounded_objects": ["h_created_1"],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The source names this pursuit.",
    }
    unrelated = {
        **goal,
        "owner": "h_unrelated",
        "grounded_objects": ["h_unrelated"],
        "desired_state": "Ship another project.",
    }
    previous["response"]["goal_updates"] = [goal, unrelated]
    feedback = {
        "new_state": [],
        "new_goals": [
            {
                "handle": "h_existing_goal",
                "owner": "h_created_1",
                "desired_state": "Complete the Lantern checkpoint.",
            }
        ],
    }
    replacement = {
        **goal,
        "operation": "revise",
        "goal": "h_existing_goal",
        "owner": None,
    }
    request = goal_request()
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    goal_schema = context_repair_schema(joint, previous, feedback)["properties"]["goal_edits"]
    assert goal_schema["maxItems"] == 1
    for canonical_row in (goal, replacement):
        jsonschema.validate(canonical_row, goal_schema["items"]["properties"]["replacement"])
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [{"index": 0, "replacement": replacement}],
    }
    changed = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert changed is not None
    assert changed["response"]["goal_updates"] == [replacement, unrelated]
    assert previous["response"]["goal_updates"][0] == goal
    differently_worded = {
        **feedback,
        "code": "new_context_requires_review",
        "new_goals": [{**feedback["new_goals"][0], "desired_state": "Reach the milestone."}],
    }
    assert editable_rows(previous, differently_worded)["goal_rows"] == [{"index": 0}]
    assert (
        apply_context_repair(
            previous, repair, feedback=differently_worded, readable_evidence={"h_trigger"}
        )["response"]["goal_updates"][0]
        == replacement
    )
    with pytest.raises(ValueError, match="unrelated"):
        apply_context_repair(
            previous,
            {**repair, "goal_edits": [{"index": 1, "replacement": replacement}]},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    distinct = {**goal, "reason": "Reviewed the existing pursuit; this outcome is distinct."}
    kept = apply_context_repair(
        previous,
        {**repair, "goal_edits": [{"index": 0, "replacement": distinct}]},
        feedback=feedback,
        readable_evidence={"h_trigger"},
    )
    assert kept["response"]["goal_updates"] == [distinct, unrelated]
    with pytest.raises(ValueError, match="revealed Goal"):
        apply_context_repair(
            previous,
            {
                **repair,
                "goal_edits": [
                    {
                        "index": 0,
                        "replacement": {
                            **distinct,
                            "owner": "h_unrelated",
                        },
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    wrong_goal_feedback = {
        **feedback,
        "new_goals": [
            *feedback["new_goals"],
            {
                "handle": "h_wrong_goal",
                "owner": "h_unrelated",
                "desired_state": "Ship another project.",
            },
        ],
    }
    with pytest.raises(ValueError, match="revealed Goal"):
        apply_context_repair(
            previous,
            {
                **repair,
                "goal_edits": [
                    {
                        "index": 0,
                        "replacement": {
                            **replacement,
                            "goal": "h_wrong_goal",
                        },
                    }
                ],
            },
            feedback=wrong_goal_feedback,
            readable_evidence={"h_trigger"},
        )


def test_atomic_provider_reviews_new_context_without_resending_batch() -> None:
    fixture = SharedFixture()
    calls = []
    previous = {"identity_batch": None, **final()}
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [{"object": "h_created_1", "topic": "What changed?"}],
        "new_goals": [],
    }

    def runner(command, prompt, workspace, timeout):
        schema_path = Path(command[command.index("--output-schema") + 1])
        calls.append((prompt, json.loads(schema_path.read_text())))
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "full_repair_required": False,
                    "identity_edits": [],
                    "state_edits": [],
                    "goal_edits": [],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) == previous
    assert len(calls) == 1
    prompt, schema = calls[0]
    assert "PROPOSAL_REVIEW_JSON_BEGIN" in prompt
    assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
    assert "identity_sources=" not in prompt
    assert "full_repair_required" in schema["properties"]
    assert "editable_rows" in prompt
    assert len(prompt) < len(
        _atomic_joint_prompt(
            reconciliation_request(fixture.turn, identity_pending=True),
            [{"source": "S1", "passages": []}],
            goal_lookup_enabled=False,
            investigation_lookup_enabled=False,
            repair_feedback=feedback,
        )
    )


def test_canonical_investigation_repair_edits_one_opening_and_preserves_siblings() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {"identity_batch": None, **final()}
    opening = {
        "question": "What blocks launch?",
        "resolution_need": "Find the remaining blocker.",
        "focus_objects": ["h_created_1"],
        "seed_evidence_handles": ["h_trigger"],
        "reviewed_investigation_ids": [],
        "novelty_reason": "Distinct unresolved launch risk.",
        "reuse_investigation_id": None,
    }
    previous["response"]["open_investigations"] = [opening]
    feedback = {
        "code": "canonical_admission_rejected",
        "errors": ["semantic_repair[2]|call_2:invalid_investigation_request"],
        "semantic_rows": {
            "object_sections": [],
            "goal_rows": [],
            "opening_rows": [{"index": 0}],
            "decision_rows": [],
        },
        "investigation_candidates": [
            {
                "index": 0,
                "items": [{"investigation_id": "inquiry-1", "question": "What blocks launch?"}],
            }
        ],
    }
    replacement = {**opening, "reviewed_investigation_ids": ["inquiry-1"]}
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
        "object_edits": [],
        "opening_edits": [{"index": 0, "replacement": replacement}],
        "decision_edits": [],
    }
    amended = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert amended["response"]["open_investigations"] == [replacement]
    assert amended["response"]["objects"] == previous["response"]["objects"]
    with pytest.raises(ValueError, match="underlying question"):
        apply_context_repair(
            previous,
            {
                **repair,
                "opening_edits": [
                    {
                        "index": 0,
                        "replacement": {**replacement, "question": "A different question?"},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    schema = context_repair_schema(joint, previous, feedback)
    assert schema["properties"]["opening_edits"]["maxItems"] == 1
    assert schema["properties"]["object_edits"]["maxItems"] == 0
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert payload["affected_openings"] == [{"index": 0, "proposal": opening}]
    assert payload["investigation_candidates"] == feedback["investigation_candidates"]
    assert payload["affected_source_evidence"][0]["handle"] == "h_trigger"
    assert "previous_proposal" not in payload
    prompts = []

    def runner(command, prompt, workspace, timeout):
        prompts.append(prompt)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(repair))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    assert (
        provider.review_atomic_joint_proposal(SharedFixture().turn, previous, feedback) == amended
    )
    assert len(prompts) == 1
    assert "affected_openings" in prompts[0]
    assert "previous_proposal" not in prompts[0]


def test_canonical_repair_freezes_other_state_rows_and_investigations() -> None:
    previous = {"identity_batch": None, **final()}
    section = previous["response"]["objects"][0]
    section["beliefs"].append(
        {
            **section["beliefs"][0],
            "stable_question": "What is the second milestone?",
            "current_answer": "The second milestone is September 1.",
        }
    )
    previous["response"]["investigation_decisions"] = [
        {
            "investigation": "h_inquiry",
            "disposition": "keep_open",
            "reason": "Still open",
            "evidence_handles": [],
            "working_state": None,
            "next_needed": "Find a decision",
            "durability": None,
        }
    ]
    feedback = {
        "code": "canonical_semantic_repair",
        "issues": ["call_1:invalid_object_state_update", "call_2:invalid_investigation_request"],
        "semantic_rows": {
            "object_sections": [{"index": 0}],
            "goal_rows": [],
            "opening_rows": [],
            "decision_rows": [{"index": 0}],
        },
    }
    revised_section = copy.deepcopy(section)
    revised_section["beliefs"][0]["current_answer"] = "The first milestone is August 8."
    revised_decision = {
        **previous["response"]["investigation_decisions"][0],
        "reason": "The question remains unresolved.",
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [],
        "object_edits": [{"index": 0, "replacement": revised_section}],
        "opening_edits": [],
        "decision_edits": [{"index": 0, "replacement": revised_decision}],
    }
    amended = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert amended["response"]["objects"][0]["beliefs"][1] == section["beliefs"][1]
    assert amended["response"]["investigation_decisions"] == [revised_decision]
    assert previous["response"]["objects"][0] == section
    with pytest.raises(ValueError, match="exactly one row"):
        changed_two = copy.deepcopy(revised_section)
        changed_two["beliefs"][1]["current_answer"] = "A changed second milestone."
        apply_context_repair(
            previous,
            {**repair, "object_edits": [{"index": 0, "replacement": changed_two}]},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    with pytest.raises(ValueError, match="must change an affected row"):
        apply_context_repair(
            previous,
            {**repair, "object_edits": [], "decision_edits": []},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


def test_context_review_schema_reuses_active_native_row_contract() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    previous = {"identity_batch": None, **final()}
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [{"object": "h_created_1", "topic": "What is the checkpoint milestone?"}],
        "new_goals": [],
    }
    schema = context_repair_schema(joint, previous, feedback)
    row = schema["properties"]["state_edits"]["items"]["properties"]["replacement"]
    jsonschema.validate(previous["response"]["objects"][0]["beliefs"][0], row)
    assert schema["properties"]["state_edits"]["maxItems"] == 1
    assert schema["properties"]["goal_edits"]["maxItems"] == 0
    invalid_compact = copy.deepcopy(previous["response"]["objects"][0]["beliefs"][0])
    del invalid_compact["contextual_objects"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid_compact, row)
    prompt = _atomic_joint_repair_prompt(
        request,
        previous,
        feedback,
    )
    assert "Return only the specified response schema" in prompt


def test_atomic_provider_context_review_applies_valid_row_and_falls_back_on_unread_basis() -> None:
    fixture = SharedFixture()
    previous = {"identity_batch": None, **final()}
    row = previous["response"]["objects"][0]["beliefs"][0]
    row["contextual_objects"] = []
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {
                "object": "h_created_1",
                "topic": row["stable_question"],
                "belief": {"token": "h_existing_belief"},
            }
        ],
        "new_goals": [],
    }
    replacement = {
        **row,
        "belief": "h_existing_belief",
        "stable_question": None,
        "current_answer": "The checkpoint is August 9.",
    }
    proposed_edit = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": replacement}],
        "goal_edits": [],
    }
    result = proposed_edit

    def runner(command, prompt, workspace, timeout):
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    amended = provider.review_atomic_joint_proposal(fixture.turn, previous, feedback)
    assert amended is not None
    assert amended["response"]["objects"][0]["beliefs"][0] == replacement
    assert previous["response"]["objects"][0]["beliefs"][0] == row
    result = {
        **proposed_edit,
        "state_edits": [
            {
                "object_index": 0,
                "belief_index": 0,
                "replacement": {**replacement, "basis_evidence_handles": ["h_unread"]},
            }
        ],
    }
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) is None


def test_context_review_sources_include_contextual_participants_and_predecessors() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {"identity_batch": None, **final()}
    previous["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = []
    previous["response"]["goal_updates"] = [
        {
            "operation": "add",
            "goal": None,
            "owner": "h_other",
            "desired_state": "Complete the launch.",
            "basis_evidence": ["h_trigger"],
            "grounded_objects": [],
            "contextual_objects": ["h_context"],
        }
    ]
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {
                "object": "h_created_1",
                "contextual_object_handles": ["h_context"],
                "basis_evidence_handles": [],
            }
        ],
        "new_goals": [],
    }
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    previous["response"]["goal_updates"] = []
    feedback["new_state"][0]["basis_evidence_handles"] = ["h_trigger"]
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    feedback["new_state"][0]["basis_evidence_handles"] = []
    previous["response"]["objects"][0]["object"] = "h_other"
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = ["h_context"]
    previous["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = ["h_trigger"]
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]


def test_identity_locator_repair_changes_only_one_issued_mention() -> None:
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S3",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Alpen",
                                    "passage": "S3/P1",
                                    "quote": None,
                                    "occurrence": None,
                                },
                                "targets": ["S3/C1"],
                                "support": [],
                                "reason": "The chain.",
                                "author_fallback": False,
                            },
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Other",
                                    "passage": "S3/P1",
                                    "quote": None,
                                    "occurrence": 1,
                                },
                                "targets": ["S3/C2"],
                                "support": [],
                                "reason": "Another subject.",
                                "author_fallback": False,
                            },
                        ]
                    },
                }
            ],
            "finish": True,
        },
        **final(),
    }
    feedback = {
        "code": "identity_rejected",
        "issues": [
            {
                "source": "S3",
                "path": ["identity_batch", "sources", 0, "decisions", "proposals", 0, "mention"],
                "text": "Alpen",
                "error": "surface ambiguous; choose occurrence 1..2",
            }
        ],
    }
    payload = _atomic_joint_repair_payload(
        reconciliation_request(SharedFixture().turn, identity_pending=True), previous, feedback
    )
    assert payload["editable_rows"]["identity_rows"] == [{"source_index": 0, "proposal_index": 0}]
    assert "response" not in payload
    repair = {
        "full_repair_required": False,
        "identity_edits": [
            {
                "source_index": 0,
                "proposal_index": 0,
                "mention": {"text": "Alpen", "passage": "S3/P1", "quote": None, "occurrence": 2},
            }
        ],
        "state_edits": [],
        "goal_edits": [],
    }
    changed = apply_context_repair(previous, repair, feedback=feedback, readable_evidence=set())
    assert changed is not None
    assert (
        changed["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
            "occurrence"
        ]
        == 2
    )
    assert (
        changed["identity_batch"]["sources"][0]["decisions"]["proposals"][1]
        == (previous["identity_batch"]["sources"][0]["decisions"]["proposals"][1])
    )
    assert changed["response"] == previous["response"]
    with pytest.raises(ValueError, match="subject"):
        apply_context_repair(
            previous,
            {
                **repair,
                "identity_edits": [
                    {
                        **repair["identity_edits"][0],
                        "mention": {**repair["identity_edits"][0]["mention"], "text": "Other"},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence=set(),
        )


def test_goal_row_repair_keeps_sibling_goal_and_requires_delivered_evidence() -> None:
    previous = {"identity_batch": None, **final()}
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_unbound",
        "desired_state": "Ship the system.",
        "standing": "inferred",
        "grounded_objects": ["h_system"],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The source describes the outcome.",
    }
    sibling = {**goal, "owner": "h_company", "desired_state": "Support partners."}
    previous["response"]["goal_updates"] = [goal, sibling]
    feedback = {
        "code": "canonical_semantic_repair",
        "semantic_rows": {
            "object_sections": [],
            "goal_rows": [{"index": 0}],
            "opening_rows": [],
            "decision_rows": [],
        },
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [{"index": 0, "replacement": {**goal, "owner": "h_company"}}],
        "object_edits": [],
        "opening_edits": [],
        "decision_edits": [],
    }
    changed = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert changed is not None
    assert changed["response"]["goal_updates"][0]["owner"] == "h_company"
    assert changed["response"]["goal_updates"][1] == sibling
    with pytest.raises(ValueError, match="not delivered"):
        apply_context_repair(
            previous,
            {
                **repair,
                "goal_edits": [
                    {
                        "index": 0,
                        "replacement": {
                            **goal,
                            "owner": "h_company",
                            "basis_evidence": ["h_unread"],
                        },
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


def test_identity_target_review_receives_affected_source_text() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "mention": {
                                    "text": "missing surface",
                                    "passage": "S1/P1",
                                    "quote": None,
                                    "occurrence": 1,
                                }
                            }
                        ]
                    },
                }
            ]
        }
    }
    feedback = {
        "code": "identity_rejected",
        "targets": [
            {
                "path": "/identity_batch/sources/0/decisions/proposals/0/mention",
                "kind": "identity_mention",
            }
        ],
        "source_cards": [
            {
                "source": "S1",
                "trigger": {"text_from_evidence": {"kind": "evidence", "token": "h_trigger"}},
                "passages": [{"handle": "S1/P1", "start": 0, "end": 20}],
            }
        ],
    }
    payload = _atomic_joint_target_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == [
        "h_trigger"
    ]
    assert payload["affected_source_evidence"][0]["content"]
    assert payload["targets"][0]["source_surface_absent"] is True
    assert "previous_proposal" not in payload
    assert "copy an exact surface" in _atomic_joint_target_prompt(payload)
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": feedback["targets"][0]["path"],
                "replacement": {
                    "text": "corrected surface",
                    "passage": "S1/P1",
                    "quote": None,
                    "occurrence": 1,
                },
            }
        ],
    }
    with pytest.raises(ValueError, match="changed the mention subject"):
        apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    selected_feedback = {**feedback, "targets": payload["targets"]}
    changed = apply_targets(
        previous, repair, feedback=selected_feedback, readable_evidence={"h_trigger"}
    )
    assert changed is not None
    assert (
        changed["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
            "text"
        ]
        == "corrected surface"
    )

    def runner(command, prompt, workspace, timeout):
        assert "source_surface_absent" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(repair)
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    assert (
        provider.review_atomic_joint_proposal(SharedFixture().turn, previous, feedback)
        == changed
    )


def test_atomic_provider_reviews_exact_path_without_resending_batch() -> None:
    fixture = SharedFixture()
    previous = {"identity_batch": None, **final("unissued_local")}
    feedback = {
        "code": "joint_response_invalid",
        "error": "joint State requires an accepted new Object with empty State",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    answer = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0/object",
                "replacement": "S1/N1",
            }
        ],
    }
    calls = []

    def runner(command, prompt, workspace, timeout):
        schema_path = Path(command[command.index("--output-schema") + 1])
        calls.append((prompt, json.loads(schema_path.read_text())))
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(answer))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    changed = provider.review_atomic_joint_proposal(fixture.turn, previous, feedback)
    assert changed is not None
    assert changed["response"]["objects"][0]["object"] == "S1/N1"
    assert previous["response"]["objects"][0]["object"] == "unissued_local"
    assert len(calls) == 1
    prompt, schema = calls[0]
    assert "PROPOSAL_TARGET_REVIEW_JSON_BEGIN" in prompt
    assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
    assert "edits" in schema["properties"]
    answer = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/1/object",
                "replacement": "S1/N1",
            }
        ],
    }
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) is None


def test_unissued_inquiry_decision_can_be_deleted_locally() -> None:
    previous = {"identity_batch": None, **final()}
    decisions = [
        {"investigation": "ih_unissued", "disposition": "resolved", "evidence_handles": []},
        {"investigation": "ih_sibling", "disposition": "keep_open", "evidence_handles": []},
    ]
    previous["response"]["investigation_decisions"] = copy.deepcopy(decisions)
    feedback = {
        "code": "joint_response_invalid",
        "targets": [
            {
                "path": "/response/investigation_decisions/0",
                "kind": "unissued_investigation_decision",
            }
        ],
    }
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/investigation_decisions/0",
                "replacement": None,
            }
        ],
    }
    jsonschema.validate(repair, target_schema(joint, feedback))
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence=set())
    assert changed is not None
    assert changed["response"]["investigation_decisions"] == [decisions[1]]
    assert previous["response"]["investigation_decisions"] == decisions


def test_path_repair_changes_only_selected_state_owner() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {"identity_batch": None, **final("N1")}
    previous["response"]["objects"].append(
        {
            "object": "h_sibling",
            "beliefs": [copy.deepcopy(previous["response"]["objects"][0]["beliefs"][0])],
            "remove": [],
        }
    )
    feedback = {
        "code": "joint_response_invalid",
        "error": "joint State requires an accepted new Object with empty State",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0/object",
                "replacement": "S1/N1",
            }
        ],
    }
    jsonschema.validate(repair, target_schema(joint, feedback))
    payload = _atomic_joint_target_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    assert "saved atomic proposal" in _atomic_joint_target_prompt(payload)
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert changed["response"]["objects"][0]["object"] == "S1/N1"
    assert changed["response"]["objects"][1] == previous["response"]["objects"][1]
    assert previous["response"]["objects"][0]["object"] == "N1"
    with pytest.raises(ValueError, match="unrelated"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        "path": "/response/objects/1/object",
                        "replacement": "S1/N1",
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    assert (
        apply_targets(
            previous,
            {"full_repair_required": True, "edits": []},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
        is None
    )


def test_path_repair_opening_keeps_sibling_and_rejects_unread_support() -> None:
    previous = {"identity_batch": None, **final()}
    opening = {
        "focus_objects": ["h_created_1"],
        "question": "What blocks access?",
        "materiality": "Access matters.",
        "resolution_need": "A partner decision.",
        "reviewed_investigation_ids": [],
        "novelty_reason": "Distinct decision.",
        "reuse_investigation_id": None,
        "seed_evidence_handles": ["h_trigger"],
    }
    previous["response"]["open_investigations"] = [opening, {**opening, "question": "Other?"}]
    feedback = {
        "code": "canonical_admission_rejected",
        "targets": [
            {
                "path": "/response/open_investigations/0",
                "kind": "opening_row",
            }
        ],
    }
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/open_investigations/0",
                "replacement": {
                    **opening,
                    "novelty_reason": "Unlike the existing question, this needs access.",
                },
            }
        ],
    }
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert (
        changed["response"]["open_investigations"][1]
        == previous["response"]["open_investigations"][1]
    )
    with pytest.raises(ValueError, match="not delivered"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**opening, "seed_evidence_handles": ["h_unread"]},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    with pytest.raises(ValueError, match="changed the question"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**opening, "question": "A shorter question?"},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


def test_path_repair_object_row_cannot_drop_sibling_belief() -> None:
    previous = {"identity_batch": None, **final()}
    owner = previous["response"]["objects"][0]
    owner["beliefs"].append(
        {
            **owner["beliefs"][0],
            "stable_question": "Who owns the work?",
            "current_answer": "Nora owns the work.",
        }
    )
    feedback = {"targets": [{"path": "/response/objects/0", "kind": "object_row"}]}
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0",
                "replacement": {
                    **owner,
                    "beliefs": [
                        {**owner["beliefs"][0], "current_answer": "August 9."},
                        owner["beliefs"][1],
                    ],
                },
            }
        ],
    }
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert changed["response"]["objects"][0]["beliefs"][1] == owner["beliefs"][1]
    with pytest.raises(ValueError, match="sibling"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**owner, "beliefs": [owner["beliefs"][0]]},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
