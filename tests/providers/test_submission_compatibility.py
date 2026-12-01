"""Retained omission defaults do not loosen current issuance or semantic repair scope."""

import asyncio
import copy
import json

import pytest

from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.native_joint_repair import apply_targets, check_candidate_scope
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import (
    StateReviewSession,
    compatible_submission_schema,
    submission_schema_error,
)
from tests.providers.test_interaction_contracts import sdk_client
from tests.providers.test_native_joint_wire import _schema
from tests.providers.test_native_staging_consistency import proposal
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice


def old_draft():
    request, compact = proposal()
    full, wire = _schema(request)
    retained = expand(compact)
    retained["response"]["objects"][0]["beliefs"][0].pop("contextual_objects")
    return request, full, wire, retained


def test_compatibility_copies_only_omission_default_and_resolves_real_nested_references():
    _, current, _, retained = old_draft()
    historical = copy.deepcopy(current)
    before = copy.deepcopy((current, historical))
    reader = compatible_submission_schema(current, historical)
    assert submission_schema_error(current, retained)
    assert submission_schema_error(reader, retained) is None
    identity = {
        "sources": [
            {
                "source": "S1",
                "withdrawal_reason": None,
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "mention": {
                                "text": "Person",
                                "passage": "S1/P1",
                                "quote": None,
                                "occurrence": 1,
                            },
                            "targets": [],
                            "local_id": "N1",
                            "name": "Person",
                            "kind": "person",
                            "support": [],
                            "reason": "Explicit person.",
                            "author_fallback": False,
                            "distinct_from": [],
                        }
                    ]
                },
            }
        ],
        "finish": True,
    }
    assert submission_schema_error(reader, {**retained, "identity_batch": identity}) is None
    assert (current, historical) == before  # Current issuance stays strict, no schema mutation.
    identity["sources"][0]["decisions"]["proposals"][0]["kind"] = "invented_kind"
    assert submission_schema_error(reader, {**retained, "identity_batch": identity})


@pytest.mark.parametrize("fault", ["explicit_null", "extra", "missing_answer", "wrong_basis"])
def test_retained_reader_rejects_malformed_meaning_and_permits_explicit_correction(fault):
    _, current, _, retained = old_draft()
    reader = compatible_submission_schema(current, current)
    invalid = copy.deepcopy(retained)
    row = invalid["response"]["objects"][0]["beliefs"][0]
    if fault == "explicit_null":
        row["contextual_objects"] = None
    elif fault == "extra":
        row["grant_execution_authority"] = True
    elif fault == "missing_answer":
        row.pop("current_answer")
    else:
        row["basis_evidence_handles"] = None
    assert submission_schema_error(reader, invalid)
    assert submission_schema_error(reader, retained) is None
    assert "Capacity is 14" in retained["response"]["objects"][0]["beliefs"][0]["current_answer"]


def test_native_cold_reader_requires_current_authority_and_explicit_null_correction():
    request, current, wire, retained = old_draft()
    compatible = compatible_submission_schema(current, current)
    contexts, validations = [], []
    revoked = [True]
    saved = {
        "payload": copy.deepcopy(retained),
        "feedback": {
            "settled": True,
            "draft_digest": "historical-approval-is-not-authority",
        },
    }

    def context():
        contexts.append(True)
        return request

    def validate(value, current_request):
        validations.append(copy.deepcopy(value))
        if revoked[0]:
            return ("Current original source access denied",)
        _parse_belief_reconciliation_response(
            current_request, json.dumps({"response": value["response"]}).encode()
        )
        return ()

    review = StateReviewSession(
        context, normalize=expand, schema=compatible, validator=validate, restored=saved
    )
    with pytest.raises(ValueError, match="pending"):
        review.finalize({"result": {"reviewed_draft": saved["feedback"]["draft_digest"]}})
    server = CodexSearchMcpServer(
        lambda _: None, state_review_tools=review.tools, state_review_schema=wire
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            omitted = copy.deepcopy(proposal()[1])
            omitted["response"]["objects"][0]["beliefs"][0].pop("contextual_objects")
            refused = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": omitted})
            )
            assert refused.is_error and not contexts and not validations
            view = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
            assert (
                "contextual_objects"
                not in view["submission"]["response"]["objects"][0]["beliefs"][0]
            )
            denied = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not denied["settled"] and "access denied" in str(denied)
            revoked[0] = False
            before = (len(contexts), len(validations))
            explicit_null = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(denied, fields=("current_answer",)),
                                        "fields": {"contextual_objects": None},
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not explicit_null["settled"] and (len(contexts), len(validations)) == before
            accepted = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(
                                            explicit_null, fields=("current_answer",)
                                        ),
                                        "fields": {"contextual_objects": []},
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert accepted["settled"], accepted
            return accepted

    with server:
        accepted = asyncio.run(exercise())
    result = review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    row = result["response"]["objects"][0]["beliefs"][0]
    assert row["contextual_objects"] == []
    assert row["current_answer"] == "Capacity is 14 jobs; approval remains unknown."
    assert saved["payload"] == retained  # Recovery never rewrites saved caller bytes.


def test_goal_alignment_uses_fixed_defaults_without_accepting_unselected_semantic_change():
    rows = [
        {
            "operation": "add",
            "owner": "h_owner",
            "desired_state": desired,
            "standing": "declared",
            "grounded_objects": [],
            "contextual_objects": [],
            "basis_evidence": ["h_e"],
            "reason": "Pursuit remains pending.",
        }
        for desired in ("Release region A", "Release region B")
    ]
    previous = {
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": rows,
        }
    }
    original = copy.deepcopy(previous)
    feedback = {
        "code": "core_goal_participation_gap",
        "targets": [{"kind": "goal_row", "path": "/response/goal_updates/0"}],
    }
    changed = apply_targets(
        previous,
        {
            "full_repair_required": False,
            "edits": [
                {
                    "path": "/response/goal_updates/0",
                    "replacement": {**rows[0], "contextual_objects": ["h_person"]},
                }
            ],
        },
        feedback=feedback,
        readable_evidence={"h_e"},
    )
    candidate = expand(changed)
    check_candidate_scope(previous, candidate, feedback=feedback, readable_evidence={"h_e"})
    assert previous == original
    for key, value in (
        ("desired_state", "Silently changed pursuit"),
        ("contextual_objects", ["h_other_person"]),
        ("contextual_objects", None),
    ):
        wrong = copy.deepcopy(candidate)
        wrong["response"]["goal_updates"][1][key] = value
        with pytest.raises(ValueError, match="unselected sibling"):
            check_candidate_scope(previous, wrong, feedback=feedback, readable_evidence={"h_e"})
