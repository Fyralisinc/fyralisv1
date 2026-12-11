"""Gap proposals share the answer transport but have an independent rejection boundary."""

import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.providers.wire_references import IssuedReferenceError
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticToolName,
)
from fyralis.semantic_loop.types import QuestionUncertainty
from tests.support.providers_codex_cli import _request


def request(*, enabled=True, inquiries=()):
    base = _request()
    return base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
            "allow_goal_gap": enabled,
            "question_uncertainties": inquiries,
        }
    )


def test_execution_check_only_discloses_lookups_for_visible_originals():
    from fyralis.foundation import EvidenceId, HandleKind
    from fyralis.providers.codex_cli import _provider_payload
    from fyralis.retrieval.types import make_run_handle
    from fyralis.semantic_loop.goal_assessment import GoalAssessmentContext, GoalAssessmentSource
    from fyralis.semantic_loop.goals import GoalSuccessCriterion, GoalWorkReadProof
    from fyralis.tools import ToolInvocation, ToolRef

    turn = request()
    identifier = EvidenceId("visible-original")
    context = turn.context
    evidence = make_run_handle(context.tenant_id, context.snapshot, HandleKind.EVIDENCE, identifier)
    lookup = ToolInvocation(
        command_id="lookup",
        tool=ToolRef(tool_id="records.read", version=1),
        arguments_json='{"id":"saved-id","cursor":null}',
    )
    proof = GoalWorkReadProof(
        read_tool_id="records.read",
        read_tool_version=1,
        connection_id="records",
        resource_id="saved-id",
        fields={"/complete": True},
    )
    assessment = GoalAssessmentContext(
        pursuit_id="pursuit",
        goal_id="goal",
        goal_version="v1",
        execution_check=True,
        success_criteria=(
            GoalSuccessCriterion(
                key="record", statement="Record the current title.", work_proof=proof
            ),
            GoalSuccessCriterion(
                key="revision",
                statement="Verify the title's current revision.",
                work_proof=proof,
                requires_current_state=True,
            ),
        ),
        sources=(
            GoalAssessmentSource(evidence_id=EvidenceId("intent"), role="goal_intent"),
            GoalAssessmentSource(
                evidence_id=identifier, role="observation", verified_lookup=lookup
            ),
            GoalAssessmentSource(
                evidence_id=EvidenceId("hidden-original"),
                role="observation",
                verified_lookup=lookup.model_copy(update={"arguments_json": '{"id":"hidden-id"}'}),
            ),
        ),
    )
    turn = turn.model_copy(
        update={
            "goal_assessment_context": assessment,
            "model_evidence_handles": (evidence,),
            "context": context.model_copy(
                update={
                    "visible_evidence": (
                        context.visible_evidence[0].model_copy(update={"handle": evidence}),
                    )
                }
            ),
        }
    )
    assert _provider_payload(turn)["verified_work_lookups"] == [
        {
            "evidence": evidence.token,
            "tool": {"tool_id": "records.read", "version": 1},
            "arguments": {"id": "saved-id", "cursor": None},
        }
    ]
    assert "verified_work_lookups" not in _provider_payload(
        turn.model_copy(update={"allow_goal_gap": False})
    )
    assert "verified_lookup" not in assessment.sources[0].model_dump(mode="json")

    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from fyralis.semantic_loop import requires_originals

    question = (
        "Assess whether the declared outcome has been achieved from the supplied original records."
    )
    assert requires_originals(question)
    turn = turn.model_copy(
        update={
            "max_input_characters": 100_000,
            "context": turn.context.model_copy(
                update={
                    "trigger": turn.context.trigger.model_copy(update={"question": question}),
                }
            ),
        }
    )
    prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(turn)
    assert '"verified_work_lookups":[' in prompt
    assert '"id":"saved-id","cursor":null' in prompt
    assert "hidden-id" not in prompt
    assert "only for a criterion with requires_current_state=true" in prompt
    assert "A null resource revision does not by itself invalidate that read." in prompt
    assert "an original marked execution_record is not an eligible witness" in prompt
    criteria = assessment.model_dump(mode="json")["success_criteria"]
    assert "requires_current_state" not in criteria[0]
    assert criteria[1]["requires_current_state"] is True


def metadata():
    return {
        "brief": {
            "title": "Launch Atlas",
            "position": "Atlas approval is recorded.",
            "basis_evidence": ["e1"],
        },
        "conditions": [
            {
                "label": "Launch approval",
                "interventions": [],
                "summary": "The required approval has not yet been granted.",
                "status": "blocked",
                "basis_evidence": ["e1"],
            }
        ],
        "supporting_inquiries": [
            {
                "question": "Will the required certificate arrive before launch?",
                "materiality": "Its absence blocks the declared launch.",
                "resolution_need": "Original Procurement confirmation of issuance or timing.",
                "focus_objects": ["object-1"],
                "basis_evidence": ["e1"],
                "reviewed_investigation_ids": [],
                "novelty_reason": "No equivalent inquiry was issued.",
                "reuse_investigation_id": None,
            }
        ],
        "next_review_at": "2026-10-02T00:00:00Z",
        "review_reason": "The original source schedules the verification on October 2.",
        "review_basis_evidence": ["e1"],
    }


def answer(gap):
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {
                        "text": "Atlas is approved.",
                        "factual": True,
                        "citation_handles": ["e1"],
                    }
                ],
                "coverage_statement": "Visible sources only.",
                "goal_gap": gap,
            }
        ]
    }


def parsed(raw, turn=None):
    return _parse_transport_response(turn or request(), json.dumps(raw).encode()).calls[0]


def test_gap_branch_schema_and_parser_bind_only_issued_handles():
    turn = request()
    schema = _call_schema(turn, SemanticToolName.ANSWER)
    assert "goal_gap" in schema["required"]
    details = parsed(answer(metadata()))
    assert details.goal_gap.supporting_inquiries[0].focus_objects[0].token == "object-1"
    assert details.goal_gap.supporting_inquiries[0].basis_evidence[0].token == "e1"
    assert details.goal_gap.next_review_at.isoformat() == "2026-10-02T00:00:00+00:00"
    assert details.outcome().goal_gap == details.goal_gap
    assert details.goal_gap_rejection is None
    assert details.goal_gap.conditions[0].status == "blocked"
    assert details.goal_gap.brief.title == "Launch Atlas"
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    assert "goal-gap-v13" in prompt
    assert (
        "compare brief.position\nand each condition.summary with every later dated factual segment"
        in prompt
    )
    assert "counterpart's own confirm intervention" in prompt
    assert "Do not infer a\ncounterpart from title or merely being mentioned" in prompt
    assert "assess the input needed from each Person separately" in prompt
    assert "dated confirm\nintervention" in prompt
    assert "Older background citations cannot support a later reported change" in prompt
    assert "Aim for two complete sentences and at most 350 characters" in prompt
    assert "original Evidence source_created_at/source_updated_at" in prompt
    assert "recorded_at\nis arrival time" in prompt


def test_goal_completion_basis_survives_the_actual_gap_provider_decoder():
    value = metadata()
    value["completion_basis_digest"] = "a" * 64
    value["conditions"][0].update(
        completion_key="criterion:1", completion_statement="Complete the admitted original Goal."
    )
    details = parsed(answer(value)).goal_gap
    assert details.completion_basis_digest == "a" * 64
    assert details.conditions[0].completion_key == "criterion:1"
    assert details.conditions[0].completion_statement == "Complete the admitted original Goal."
    properties = _call_schema(request(), SemanticToolName.ANSWER)["properties"]["goal_gap"][
        "anyOf"
    ][0]["properties"]
    assert "completion_basis_digest" in properties
    assert "completion_key" in properties["conditions"]["items"]["properties"]


def test_business_achievement_survives_actual_provider_decode_and_rejects_unissued_basis():
    value = metadata()
    value["achievement"] = {
        "status": "not_achieved",
        "rationale": "Execution improved but conversion stayed at 18%.",
        "basis_evidence": value["brief"]["basis_evidence"],
    }
    details = parsed(answer(value)).goal_gap
    assert details.achievement.status == "not_achieved"
    value["achievement"]["basis_evidence"] = ["unissued"]
    assert parsed(answer(value)).goal_gap is None


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x.update(extra="unrecognized"),
        lambda x: x["brief"].update(title="Too long " * 14),
        lambda x: x["brief"].update(position="x" * 501),
        lambda x: x["brief"].update(basis_evidence=["unissued"]),
        lambda x: x.update(brief=None),
        lambda x: x["conditions"][0].update(basis_evidence=["unissued"]),
        lambda x: x["conditions"][0].update(status="invented"),
        lambda x: x.update(supporting_inquiries=x["supporting_inquiries"] * 4),
        lambda x: x["supporting_inquiries"][0].update(focus_objects=["unissued"]),
        lambda x: x["supporting_inquiries"][0].update(basis_evidence=["unissued"]),
        lambda x: x["supporting_inquiries"][0].update(reviewed_investigation_ids=["invented"]),
        lambda x: x["supporting_inquiries"][0].update(reuse_investigation_id="invented"),
        lambda x: x["supporting_inquiries"][0].update(novelty_reason=None),
        lambda x: x.update(next_review_at="2026-10-02T00:00:00"),
        lambda x: x.update(review_basis_evidence=[]),
        lambda x: x.update(next_review_at=None),
    ],
)
def test_malformed_gap_preserves_valid_answer_and_rejection_digest(change):
    value = metadata()
    change(value)
    call = parsed(answer(value))
    assert call.segments[0].text == "Atlas is approved."
    assert call.goal_gap is None
    assert call.goal_gap_rejection.error_code == "goal_gap_invalid"
    assert len(call.goal_gap_rejection.proposal_digest) == 64
    assert call.outcome().goal_gap_rejection == call.goal_gap_rejection
    assert parsed(answer(deepcopy(value))).goal_gap_rejection == call.goal_gap_rejection


@pytest.mark.parametrize(
    "path,kind",
    [
        (("brief", "basis_evidence"), "Evidence"),
        (("conditions", 0, "basis_evidence"), "Evidence"),
        (("conditions", 0, "interventions", 0, "basis_evidence"), "Evidence"),
        (("conditions", 0, "interventions", 0, "person"), "Person"),
        (("supporting_inquiries", 0, "basis_evidence"), "Evidence"),
        (("supporting_inquiries", 0, "focus_objects"), "Object"),
        (("review_basis_evidence",), "Evidence"),
    ],
)
def test_strict_gap_reference_feedback_names_kind_and_preserves_explicit_correction(path, kind):
    turn = request()
    person = turn.context.resolved_objects[0].model_copy(update={"kind": "person"})
    turn = turn.model_copy(
        update={"context": turn.context.model_copy(update={"resolved_objects": (person,)})}
    )
    value = metadata()
    value["conditions"][0]["interventions"] = [
        {
            "person": "object-1",
            "kind": "confirm",
            "reason": "Confirm the required approval.",
            "action": "Confirm the original approval status.",
            "intended_effect": "Resolve the approval uncertainty.",
            "priority": "uncertain",
            "priority_reason": "No current urgency is established.",
            "basis_evidence": ["e1"],
        }
    ]
    mistaken = deepcopy(value)
    target = mistaken
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = "h_653666f5c5c?" if path[-1] == "person" else ["h_653666f5c5c?"]
    with pytest.raises(IssuedReferenceError) as failure:
        _parse_transport_response(turn, json.dumps(answer(mistaken)).encode(), strict_goal_gap=True)
    issue = failure.value
    field = "goal_gap"
    for part in path:
        field += f"[{part}]" if isinstance(part, int) else "." + part
    assert issue.field == field
    assert issue.kind == kind
    assert issue.eligible == (("e1",) if kind == "Evidence" else ("object-1",))
    rejected = parsed(answer(mistaken), turn)
    assert rejected.goal_gap is None and rejected.goal_gap_rejection is not None
    corrected = _parse_transport_response(
        turn, json.dumps(answer(value)).encode(), strict_goal_gap=True
    ).calls[0]
    assert corrected.goal_gap is not None and corrected.goal_gap_rejection is None


def test_non_strict_gap_rejection_keeps_historical_digest():
    from fyralis.semantic_loop import reject_goal_gap

    value = metadata()
    value["brief"]["basis_evidence"] = ["unissued"]
    assert parsed(answer(value)).goal_gap_rejection == reject_goal_gap(value)


def test_ordinary_answer_has_no_gap_schema_prompt_or_serialized_fields():
    turn = request(enabled=False)
    assert "goal_gap" not in _call_schema(turn, SemanticToolName.ANSWER)["properties"]
    assert "goal-gap-v13" not in CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    raw = answer(None)
    del raw["calls"][0]["goal_gap"]
    call = parsed(raw, turn)
    assert "goal_gap" not in call.model_dump()
    assert "goal_gap_rejection" not in call.outcome().model_dump()
    rejected = parsed(answer(metadata()), turn)
    assert rejected.goal_gap is None
    assert rejected.goal_gap_rejection.error_code == "goal_gap_not_enabled"


def test_scoped_metadata_rejection_does_not_hide_invalid_answer():
    raw = answer({"bad": "branch"})
    raw["calls"][0]["segments"][0]["citation_handles"] = []
    with pytest.raises(ValidationError):
        parsed(raw)


def test_reuse_requires_explicitly_issued_reviewed_candidate():
    inquiry = QuestionUncertainty(
        investigation_id="inq-1",
        question="Certificate timing?",
        materiality="Blocks launch",
        resolution_need="Issuance record",
    )
    turn = request(inquiries=(inquiry,))
    value = metadata()
    value["supporting_inquiries"][0].update(
        reviewed_investigation_ids=["inq-1"], reuse_investigation_id="inq-1", novelty_reason=None
    )
    assert (
        parsed(answer(value), turn).goal_gap.supporting_inquiries[0].reuse_investigation_id
        == "inq-1"
    )


def test_no_material_inquiries_or_future_boundary_is_valid():
    value = {
        "brief": metadata()["brief"],
        "conditions": [],
        "supporting_inquiries": [],
        "next_review_at": None,
        "review_reason": None,
        "review_basis_evidence": [],
    }
    result = parsed(answer(value)).goal_gap
    assert result.conditions == ()
    assert result.supporting_inquiries == ()
    assert result.brief.title == "Launch Atlas"


def test_invalid_brief_can_be_explicitly_corrected_through_native_decoder_and_admission():
    from fyralis.semantic_loop.goal_gap_admission import validate_goal_gap

    value = metadata()
    value["brief"]["title"] = "This heading " * 20
    rejected = parsed(answer(value)).outcome()
    assert rejected.goal_gap is None
    assert rejected.goal_gap_rejection.error_code == "goal_gap_invalid"
    value["brief"]["title"] = "Launch Atlas"
    corrected = validate_goal_gap(parsed(answer(value)).outcome(), request())
    assert corrected.goal_gap.brief.title == "Launch Atlas"
    assert corrected.goal_gap_rejection is None


def test_historical_metadata_keeps_its_serialized_shape_without_a_brief():
    from fyralis.semantic_loop import GoalGapAnswerDetails

    original = {
        "conditions": [],
        "supporting_inquiries": [],
        "next_review_at": None,
        "review_reason": None,
        "review_basis_evidence": [],
    }
    saved = GoalGapAnswerDetails.model_validate_json(json.dumps(original))
    assert saved.brief is None
    assert saved.model_dump(mode="json") == original
