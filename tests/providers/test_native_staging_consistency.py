"""One native mutation law across staging, amendments and interrupted custody."""

import asyncio
import copy
import json

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import parse_belief_reconciliation_response
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.native_joint_repair import apply_targets, check_candidate_scope
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import SemanticToolName, compile_reconciliation
from tests.providers.test_interaction_contracts import sdk_client
from tests.providers.test_native_joint_wire import _schema
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.providers_question_review import fixture


def proposal():
    request, _ = fixture()
    compact = {
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": request.objects[0].object.token,
                    "beliefs": [
                        {
                            "decision": "current",
                            "stable_question": "What limits release?",
                            "current_answer": "Capacity is 14 jobs; approval remains unknown.",
                            "admission_path": "direct_durable",
                            "consequence": "Limits release.",
                            "basis_evidence_handles": [request.trigger_evidence_handles[0].token],
                            "contextual_objects": [],
                        }
                    ],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
        }
    }
    return request, compact


def test_compact_full_stage_accepted_pending_and_cold_amendments_have_one_meaning():
    request, compact = proposal()
    full, _ = _schema(request)
    contexts, validations, checkpoints = [], [], []
    revoked = [False]

    def current():
        contexts.append(request)
        return request

    def validate(value, _):
        validations.append(copy.deepcopy(value))
        answer = value["response"]["objects"][0]["beliefs"][0]["current_answer"]
        return ("revoked",) if revoked[0] else ("unsupported",) if answer == "bad" else ()

    def session(restored=None):
        return StateReviewSession(
            current,
            normalize=expand,
            schema=full,
            validator=validate,
            checkpoint=checkpoints.append,
            restored=restored,
        )

    review = session()
    first = review.stage(compact)
    assert first["settled"] and len(contexts) == 2 and len(validations) == 1
    path = ["response", "objects", 0, "beliefs", 0, "current_answer"]
    changed = review.amend(
        {
            **first["amendment"],
            "replacements": [
                {"path": path, "value": "Capacity is 15 jobs; approval remains unknown."}
            ],
        }
    )
    assert changed["settled"] and len(contexts) == 4 and len(validations) == 2
    settled = review.finalize({"result": {"reviewed_draft": changed["draft_digest"]}})
    bad = review.amend({**changed["amendment"], "replacements": [{"path": path, "value": "bad"}]})
    assert not bad["settled"]
    saved = copy.deepcopy(checkpoints[-1])
    assert (
        saved["last_settled"]["payload"]["response"]["objects"][0]["beliefs"][0]["current_answer"]
        == "Capacity is 15 jobs; approval remains unknown."
    )
    cold = session(saved)
    with pytest.raises(ValueError, match="pending"):
        cold.finalize({"result": {"reviewed_draft": changed["draft_digest"]}})
    selected = cold.read({"candidate": "last_settled"})
    with pytest.raises(ValueError, match="without evidence filtering"):
        cold.read({"candidate": "last_settled", "evidence": []})
    revoked[0] = True
    denied = cold.amend(selected["amendment"])
    assert not denied["settled"] and denied["admission_errors"] == ("revoked",)
    revoked[0] = False
    selected = cold.read({"candidate": "last_settled"})
    accepted = cold.amend(selected["amendment"])
    assert accepted["settled"]
    assert cold.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}}) == settled
    original_answer = compact["response"]["objects"][0]["beliefs"][0]["current_answer"]
    assert original_answer.startswith("Capacity is 14")


def test_malformed_compact_amendment_is_cheap_and_explicit_removal_can_complete():
    request, compact = proposal()
    full, _ = _schema(request)
    calls = []
    review = StateReviewSession(
        lambda: calls.append("context") or request, normalize=expand, schema=full
    )
    first = review.stage(compact)
    calls.clear()
    path = ["response", "objects", 0, "beliefs", 0]
    null = review.amend({**first["amendment"], "replacements": [{"path": path, "value": None}]})
    assert not null["settled"] and calls == []
    assert review.read({})["last_settled_available"]
    corrected = review.amend(
        {**null["amendment"], "replacements": [{"path": path, "remove": True}]}
    )
    assert corrected["settled"]
    result = review.finalize({"result": {"reviewed_draft": corrected["draft_digest"]}})
    assert result["response"]["objects"][0]["beliefs"] == []


def test_native_nested_schema_feedback_precedes_context_and_corrected_stage_completes():
    request, compact = proposal()
    full, wire = _schema(request)
    calls = []
    review = StateReviewSession(
        lambda: calls.append("context") or request, normalize=expand, schema=full
    )
    server = CodexSearchMcpServer(
        lambda _: None, state_review_tools=review.tools, state_review_schema=wire
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            invalid = copy.deepcopy(compact)
            invalid["response"]["objects"][0]["beliefs"][0]["current_answer"] = []
            rejected = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": invalid})
            )
            assert rejected.is_error and calls == []
            assert rejected.structured_content["issues"]
            accepted = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": compact})
            )
            assert not accepted.is_error and accepted.structured_content["settled"]
            # Current direct issuance offers semantic selections; historical readers remain.
            contracts = {t.name: t.input_schema for t in (await sdk.list_tools()).tools}
            amendment = contracts["amend_state_changes"]["properties"]["amendment"]
            assert set(amendment["properties"]) == {"updates", "additions", "removals", "candidate"}
            assert amendment["properties"]["candidate"]["enum"] == ["last_settled"]
            update = amendment["properties"]["updates"]["items"]
            assert set(update["properties"]) == {"target", "fields", "remove_fields"}
            assert "path" not in update["properties"]
            return accepted.structured_content

    with server:
        accepted = asyncio.run(exercise())
    result = review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    assert result == expand(compact)


def test_additional_context_preserves_original_acknowledgement_without_revalidation():
    request, compact = proposal()
    current = [request]
    review = StateReviewSession(lambda: current[0], normalize=expand)
    accepted = review.stage(compact)
    current[0] = request.model_copy(update={"protocol_issue_codes": ("new-context",)})
    assert review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}}) == expand(
        compact
    )
    amended = review.amend(accepted["amendment"])
    assert amended["settled"] and amended["draft_digest"] == accepted["draft_digest"]
    result = review.finalize({"result": {"reviewed_draft": amended["draft_digest"]}})
    assert result == expand(compact)


def test_native_bad_evidence_corrects_before_validator_and_late_read_preserves_ack():
    request, compact = proposal()
    full, wire = _schema(request)
    current, validations = [request], []
    late = request.evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_late_original"),
            "content": "An older original records that review was requested.",
        }
    )

    def read_contents(handles):
        assert handles == (late.handle.token,)
        current[0] = current[0].model_copy(
            update={
                "evidence": (*current[0].evidence, late),
            }
        )
        return {late.handle.token: late.content}

    def source_payload():
        return {
            "evidence": [
                {"handle": e.handle.token, "content": e.content} for e in current[0].evidence
            ],
            # This original can be read from issued Goal support without making
            # it initial model Evidence, matching the late-read failure shape.
            "goals": [{"basis_evidence": [late.handle.token]}],
        }

    navigation = EvidenceNavigation(source_payload(), source_payload, read_contents=read_contents)
    review = StateReviewSession(
        lambda: current[0],
        normalize=expand,
        schema=full,
        validator=lambda p, _: validations.append(copy.deepcopy(p)) or (),
    )
    server = CodexSearchMcpServer(
        lambda _: None,
        state_review_tools=review.tools,
        state_review_schema=wire,
        evidence_navigation=navigation,
    )

    async def exercise():
        async with sdk_client(server) as sdk:
            wrong = copy.deepcopy(compact)
            good_basis = wrong["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"]
            wrong["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                good_basis[0][:-1]
            ]
            rejected = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": wrong})
            )
            feedback = rejected.structured_content
            assert not rejected.is_error and not feedback["settled"]
            assert "issued Evidence" in str(feedback["admission_errors"])
            assert feedback["canonical_feedback"]["targets"] == [
                {
                    "path": "/response/objects/0/beliefs/0",
                    "kind": "state_belief",
                }
            ]
            assert validations == [], "an issued-reference typo must precede costly validation"
            corrected = await assess_fixture_support(
                sdk,
                await sdk.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "updates": [
                                {
                                    "target": draft_choice(feedback, fields=("current_answer",)),
                                    "fields": {"basis_evidence_handles": good_basis},
                                }
                            ],
                        }
                    },
                ),
            )
            accepted = corrected.structured_content
            assert not corrected.is_error and accepted["settled"]
            assert validations == [expand(compact)]
            read = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [
                        {
                            "evidence": late.handle.token,
                            "part": "full",
                        }
                    ]
                },
            )
            assert not read.is_error
            assert read.structured_content["reads"][0]["passages"][0]["text"] == late.content
            assert len(current[0].evidence) == len(request.evidence) + 1
            assert current[0].objects == request.objects
            return accepted

    with server:
        accepted = asyncio.run(exercise())
    assert review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}}) == expand(
        compact
    )
    assert validations == [expand(compact)]


def test_current_missing_evidence_denies_without_poisoning_accepted_proposal():
    request, compact = proposal()
    current = [request]
    review = StateReviewSession(lambda: current[0], normalize=expand)
    accepted = review.stage(compact)
    current[0] = request.model_copy(update={"evidence": ()})
    with pytest.raises(ValueError, match="issued Evidence"):
        review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    # The failed fresh check does not mutate accepted work. Restored current
    # source visibility permits that exact acknowledgement to complete.
    current[0] = request
    assert review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}}) == expand(
        compact
    )


def test_current_capability_change_still_denies_accepted_response_fields():
    request, compact = proposal()
    request = request.model_copy(
        update={
            "allowed_tools": (*request.allowed_tools, SemanticToolName.OPEN_INVESTIGATION),
        }
    )
    compact["response"]["investigation_assessment"] = {
        "disposition": "none",
        "reason": "The capacity update does not require a new investigation.",
        "covered_investigation": None,
    }
    # Establish that capability freshness is exercised with a canonically valid
    # proposal, independently of the staging acknowledgment under test.
    canonical = expand(compact)
    parsed = parse_belief_reconciliation_response(
        request,
        json.dumps({"response": canonical["response"]}).encode(),
    )
    compiled = compile_reconciliation(request, parsed)
    assert compiled.calls and compiled.goal_rejection is None
    current = [request]
    review = StateReviewSession(lambda: current[0], normalize=expand)
    accepted = review.stage(compact)
    assert accepted["settled"]
    current[0] = request.model_copy(
        update={
            "allowed_tools": tuple(
                t for t in request.allowed_tools if t != SemanticToolName.OPEN_INVESTIGATION
            ),
        }
    )
    with pytest.raises(ValueError, match="current capabilities"):
        review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}})
    current[0] = request
    assert review.finalize({"result": {"reviewed_draft": accepted["draft_digest"]}}) == expand(
        compact
    )


def test_selected_withdrawal_and_later_edit_keep_original_indices_and_unselected_siblings():
    rows = [
        {
            "operation": "add",
            "goal": None,
            "owner": "company",
            "desired_state": desired,
            "standing": "inferred",
            "basis_evidence": ["E1"],
            "grounded_objects": [],
            "contextual_objects": [],
        }
        for desired in ("Unsupported completed work", "Launch region A", "Launch region B")
    ]
    previous = {"response": {"goal_updates": rows, "objects": [{"preserve": "capacity 14"}]}}
    feedback = {
        "code": "core_goal_participation_gap",
        "targets": [
            {"kind": "goal_row", "path": "/response/goal_updates/0"},
            {"kind": "goal_row", "path": "/response/goal_updates/1"},
        ],
    }
    edits = [
        {"path": "/response/goal_updates/0", "remove": True},
        {
            "path": "/response/goal_updates/1",
            "replacement": {**rows[1], "contextual_objects": ["reviewer"]},
        },
    ]
    for ordered in (edits, list(reversed(edits))):
        changed = apply_targets(
            previous,
            {"full_repair_required": False, "edits": ordered},
            feedback=feedback,
            readable_evidence={"E1"},
        )
        check_candidate_scope(previous, changed, feedback=feedback, readable_evidence={"E1"})
        assert changed["response"]["objects"] == previous["response"]["objects"]
        assert changed["response"]["goal_updates"] == [edits[1]["replacement"], rows[2]]
        changed["response"]["goal_updates"][1]["desired_state"] = "Silently changed sibling"
        with pytest.raises(ValueError, match="unselected sibling"):
            check_candidate_scope(previous, changed, feedback=feedback, readable_evidence={"E1"})
    appended = {**rows[1], "desired_state": "Launch region C"}
    feedback["targets"].append(
        {
            "kind": "goal_appends",
            "path": "/response/goal_updates",
            "goals": [None],
            "max_items": 1,
            "current_goals": [],
        }
    )
    edits.append({"path": "/response/goal_updates", "replacement": [appended]})
    for ordered in (edits, list(reversed(edits))):
        changed = apply_targets(
            previous,
            {"full_repair_required": False, "edits": ordered},
            feedback=feedback,
            readable_evidence={"E1"},
        )
        check_candidate_scope(previous, changed, feedback=feedback, readable_evidence={"E1"})
        assert changed["response"]["goal_updates"] == [edits[1]["replacement"], rows[2], appended]


def test_selected_scope_uses_same_codec_for_retained_defaults_without_allowing_sibling_edits():
    previous = {
        "response": {
            "kind": "finalize",
            "objects": [
                {
                    "object": "unissued-owner",
                    "beliefs": [{"belief": "old-entry", "decision": "unaffected"}],
                    "remove": [],
                }
            ],
            "open_investigations": [],
            "investigation_decisions": [],
        }
    }
    feedback = {
        "code": "joint_response_invalid",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    candidate = expand(
        apply_targets(
            previous,
            {
                "full_repair_required": False,
                "edits": [{"path": "/response/objects/0/object", "replacement": "issued-owner"}],
            },
            feedback=feedback,
            readable_evidence=set(),
        )
    )
    check_candidate_scope(previous, candidate, feedback=feedback, readable_evidence=set())
    candidate["response"]["objects"][0]["beliefs"][0]["current_answer"] = "Invented sibling fact"
    with pytest.raises(ValueError, match="unselected sibling"):
        check_candidate_scope(previous, candidate, feedback=feedback, readable_evidence=set())
