"""A pursuit consumes the compact provider wire through canonical Goal closure."""

import json

import jsonschema
import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_cli import _parse_transport_response, _strict_output_schema
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import AnswerCall
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_goal_work_boundary_recovery import read_assignment
from tests.retrieval.conftest import commit_evidence
from tests.support.goal_work_loop import advance_until, install_world


def test_compact_provider_reassessment_closes_from_current_evidence_on_original_link(
    goal_company, tmp_path
):
    runtime, _, principal, goal, service, initial, model, _ = install_world(goal_company, tmp_path)
    provider = ProductAskCliProvider(CodexCliConfig())
    seen = []
    corrected = []
    original_deliberate = model.deliberate

    def bind_condition(request, source, proposed):
        if request.repair_scope is None:
            return proposed
        assert {issue.code for issue in request.repair_scope.issues} == {
            "goal_next_condition_not_issued",
        }
        (condition,) = request.goal_next_context.gap_conditions
        corrected.append(condition.condition_id)
        return proposed.model_copy(
            update={
                "recommendation": proposed.recommendation.model_copy(
                    update={"target_condition_ids": (condition.condition_id,)},
                )
            }
        )

    model.recommendation = bind_condition

    def conclude(request):
        context = request.goal_assessment_context
        if not request.allow_goal_gap or context is None:
            return original_deliberate(request)
        assert context.execution_check, "Supplied current observations require a compact verdict"
        prompt = provider.render_prompt(
            request.model_copy(update={"max_input_characters": 100_000})
        )
        assert "Return one answer with goal_gap" in prompt
        assert "FINAL ANSWER CHECK" not in prompt
        assert "Every factual paragraph" not in prompt
        assert request.remaining_search_rounds == 0
        assert "search_memory" not in {tool.value for tool in request.allowed_tools}
        conversion = 26 if seen else 18
        source = next(
            e for e in request.context.visible_evidence if f"conversion={conversion}%" in e.content
        )
        basis = [source.handle.token]
        answer = {
            "calls": [
                {
                    "tool": "answer",
                    "goal_gap": {
                        "achievement": {
                            "status": "achieved" if seen else "not_achieved",
                            "rationale": f"Current conversion is {conversion}% against a 25% target.",
                            "basis_evidence": basis,
                        },
                        "brief": {
                            "title": "Meet the conversion target",
                            "position": f"Measured conversion is {conversion}%.",
                            "basis_evidence": basis,
                        },
                        "conditions": [
                            {
                                "label": "Conversion",
                                "summary": f"Independent CRM measurement shows {conversion}%.",
                                "status": "satisfied" if seen else "unsatisfied",
                                "basis_evidence": basis,
                            }
                        ],
                        "answered_inquiries": [],
                        "next_review_at": None,
                        "review_reason": None,
                        "review_basis_evidence": [],
                    },
                }
            ]
        }
        schema = _strict_output_schema(request)
        jsonschema.validate(answer, schema)
        unsupported = {**answer["calls"][0], "segments": []}
        with pytest.raises(ValueError, match="only tool and goal_gap"):
            _parse_transport_response(request, json.dumps({"calls": [unsupported]}).encode())
        response = _parse_transport_response(
            request, json.dumps(answer).encode(), strict_goal_gap=True
        )
        (call,) = response.calls
        assert isinstance(call, AnswerCall)
        assert all(segment.citation_handles == (source.handle,) for segment in call.segments)
        seen.append(request)
        return response

    model.deliberate = conclude
    observed = advance_until(service, principal, initial.pursuit_id, "observe")
    assert observed.phase == "observe", (
        observed.status,
        observed.message,
        [
            [issue.model_dump_json() for issue in turn.repair_scope.issues]
            for turn in model.requests
            if turn.repair_scope is not None
        ],
    )
    measurement = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="synthetic-crm",
        item="verified-current-measurement",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    service.supply_pursuit_sources(
        principal,
        initial.pursuit_id,
        command_id="observed-conversion",
        evidence_ids=(measurement.evidence_id,),
    )
    ready = advance_until(service, principal, initial.pursuit_id, "close")
    assert ready.status == "active", ready.message
    result = service.advance_pursuit(principal, initial.pursuit_id)
    assert result.status == "achieved", result.message
    assert len(seen) == 2
    assert len(corrected) == 1
    reassessment = seen[1].goal_assessment_context
    assert reassessment is not None
    assert measurement.evidence_id in reassessment.required_evidence_ids
    assert len(reassessment.sources) > 1
    reopened = read_assignment(service, principal, initial.pursuit_id)
    assert reopened.assignment.status == "achieved"
    assert reopened.observation.evidence_ids == (measurement.evidence_id,)
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"


def test_measured_goal_closes_with_an_advisory_unknown(goal_company, tmp_path):
    from fyralis.semantic_loop.goal_gap import GoalGapCondition

    runtime, _, principal, goal, service, initial, model, _ = install_world(goal_company, tmp_path)
    measurement = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="synthetic-crm",
        item="measured-cohort",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )

    def assess_scope(_turn, source, gap):
        return gap.model_copy(
            update={
                "conditions": (
                    GoalGapCondition(
                        label="Measured cohort",
                        summary="The measured 26% exceeds the 25% target.",
                        status="satisfied",
                        basis_evidence=(source.handle,),
                    ),
                    GoalGapCondition(
                        label="Long-term reliability",
                        summary="Future cohorts have not been measured.",
                        status="unknown",
                        basis_evidence=(source.handle,),
                    ),
                )
            }
        )

    model.achievement_for = assess_scope
    service.supply_pursuit_sources(
        principal,
        initial.pursuit_id,
        command_id="current-cohort",
        evidence_ids=(measurement.evidence_id,),
    )
    ready = advance_until(service, principal, initial.pursuit_id, "close")
    assert ready.status == "active" and ready.phase == "close", ready.message
    result = service.advance_pursuit(principal, initial.pursuit_id)
    assert result.status == "achieved", result.message
    closed = runtime.goal_gaps.read_goal(principal, goal.goal_id)
    assert closed.close_reason == "achieved"
    assert closed.operation_evidence_ids == (measurement.evidence_id,)


@pytest.mark.parametrize("matches", [True, False])
def test_goal_closure_uses_admitted_exact_readback_without_a_model_citation(
    goal_company, tmp_path, matches
):
    from fyralis.semantic_loop import GoalSuccessCriterion
    from fyralis.semantic_loop.goal_gap import GoalGapCondition

    criterion = GoalSuccessCriterion(
        key="crm-readback",
        statement="The exact update was independently read back.",
        proof_source="synthetic-readback",
        proof_item_key="operation-42",
        proof_fields={"/matches": True, "/revision": "42"},
    )
    runtime, _, p, goal, service, initial, model, _ = install_world(
        goal_company,
        tmp_path,
        success_criteria=(criterion,),
    )
    measurement = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="current-cohort",
        content="Synthetic CRM original: conversion=26%; qualified population=100.",
    )
    readback = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source=criterion.proof_source,
        item=criterion.proof_item_key,
        content=json.dumps({"matches": matches, "revision": "42"}),
    )

    def assess(_turn, source, gap):
        assert source.content == measurement.candidate.content
        return gap.model_copy(
            update={
                "conditions": (
                    GoalGapCondition(
                        label="Exact readback",
                        summary="The conversion target was met.",
                        status="satisfied",
                        basis_evidence=(source.handle,),
                        completion_key=criterion.key,
                        completion_statement=criterion.statement,
                    ),
                )
            }
        )

    model.achievement_for = assess
    service.supply_pursuit_sources(
        p,
        initial.pursuit_id,
        command_id="admit-exact-check",
        evidence_ids=(measurement.evidence_id, readback.evidence_id),
    )
    ready = advance_until(service, p, initial.pursuit_id, "close")
    assert ready.status == "active" and ready.phase == "close", ready.message
    calls = len(model.requests)
    result = service.advance_pursuit(p, initial.pursuit_id)
    assert len(model.requests) == calls
    reopened = read_assignment(service, p, initial.pursuit_id)
    canonical = runtime.goal_gaps.read_goal(p, goal.goal_id)
    assert reopened.assignment.assignment_id == initial.pursuit_id
    if matches:
        assert result.status == reopened.assignment.status == "achieved", result.message
        assert canonical.close_reason == "achieved"
        assert canonical.operation_evidence_ids == (readback.evidence_id,)
        assert measurement.evidence_id in reopened.observation.evidence_ids
        assert readback.evidence_id in reopened.observation.evidence_ids
    else:
        assert canonical.status == "active" and reopened.assignment.status != "achieved"
        assert "eligible independent evidence" in result.message


def test_live_basis_stop_names_the_required_read_in_next_on_the_same_assignment(
    goal_company, tmp_path, monkeypatch
):
    from dataclasses import replace

    from fyralis.tools import ToolRejected
    from tests.support.goal_work_loop import APPLY

    _, host, p, _, service, initial, model, effects = install_world(goal_company, tmp_path)
    apply = host.dispatcher._bindings[APPLY]
    rejection = "Refresh source.alarm.read on scoped-alarm before requesting a new approval."

    def reject(_ctx, _args):
        raise ToolRejected("live_basis_scope", rejection)

    monkeypatch.setitem(host.dispatcher._bindings, APPLY, replace(apply, invoke=reject))
    launched = advance_until(service, p, initial.pursuit_id, "execute")
    for _ in range(8):
        stopped = service.advance_pursuit(p, initial.pursuit_id)
        if stopped.status == "needs_attention":
            break
    assert stopped.status == "needs_attention" and rejection in stopped.message
    assert effects.read_text() == "{}"
    prior = read_assignment(service, p, initial.pursuit_id)
    assert prior.assignment.status == "needs_attention"

    native = model.deliberate
    supplied = []

    def capture_next(request):
        if request.goal_next_context is not None:
            supplied.append(request.goal_next_context.correction_feedback)
        return native(request)

    model.deliberate = capture_next
    recovered = service.replan_pursuit(
        p,
        initial.pursuit_id,
        command_id="refresh-live-basis",
        expected_version=stopped.version,
    )
    assert recovered.pursuit_id == initial.pursuit_id
    assert recovered.allowance == stopped.allowance
    assert recovered.correction_feedback and rejection in recovered.correction_feedback
    monkeypatch.setitem(host.dispatcher._bindings, APPLY, apply)
    verified = advance_until(service, p, initial.pursuit_id, "observe")
    assert verified.status == "active" and verified.work_id != launched.work_id, verified.message
    assert supplied and "Choose a read-only Next" in supplied[0]
    assert rejection in supplied[0]
    reopened = read_assignment(service, p, initial.pursuit_id)
    assert reopened.assignment.assignment_id == initial.pursuit_id
    assert {w.status for w in reopened.jobs} == {"cancelled", "completed"}
    assert len(json.loads(effects.read_text())) == 1
