"""A new independently keyed business audit must reach an already waiting Goal."""

import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.foundation import HandleKind
from fyralis.product.work_assignments import read_assignment
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import AnswerSegment, GoalNextAnswer
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_goal_work_boundary_recovery import completed_approved_intervention
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.answer_basis import authored_answer


@pytest.mark.parametrize(
    "full_packet,paged",
    [(False, False), (True, False), (True, True)],
    ids=["ordinary", "full-packet", "paged-post-work"],
)
def test_company_audit_wakes_original_assignment_after_one_committed_effect(
    goal_company,
    tmp_path,
    full_packet,
    paged,
):
    runtime, host, p, goal, service, initial, model, effects, _ = completed_approved_intervention(
        goal_company, tmp_path
    )
    company = goal_company[5].company
    assignment = initial.pursuit_id
    if full_packet:
        baseline = tuple(
            commit_evidence(
                runtime.evidence,
                p.tenant_id,
                source="synthetic-crm",
                item=f"baseline-{index}",
                content=f"CRM baseline fact {index}: enterprise conversion was 18%.",
            ).evidence_id
            for index in range(7)
        )
        service.supply_pursuit_sources(
            p,
            assignment,
            command_id="full-baseline",
            evidence_ids=(*initial.required_source_ids, *baseline),
        )
    worker = host.worker(principal=lambda *_: p)
    model.recommendation = lambda *_: GoalNextAnswer(status="no_next")
    deliberate = model.deliberate
    offered = []

    def assess(request):
        response = deliberate(request)
        if not request.allow_goal_gap:
            return response
        if full_packet and request.goal_assessment_context.execution_check:
            assert len(request.goal_assessment_context.required_evidence_ids) >= 10
            assert request.remaining_search_rounds == 0
        audits = [
            item
            for item in request.context.visible_evidence
            if item.content.startswith("Independent CRM audit:")
        ]
        offered.extend(item.content for item in audits)
        target = next((item for item in audits if "cohort=enterprise;" in item.content), None)
        if target is None:
            return response
        conversion = int(target.content.split("conversion=")[1].split("%")[0])
        call = response.calls[0]
        basis = (target.handle,)
        declaration = make_run_handle(
            p.tenant_id,
            request.context.snapshot,
            HandleKind.EVIDENCE,
            str(goal.operation_evidence_ids[0]),
        )
        assert any(original.handle == declaration for original in request.context.visible_evidence)
        verdict_basis = (declaration, *basis) if conversion >= 25 else basis
        gap = call.goal_gap.model_copy(
            update={
                "brief": call.goal_gap.brief.model_copy(
                    update={
                        "position": target.content,
                        "basis_evidence": basis,
                    }
                ),
                "achievement": call.goal_gap.achievement.model_copy(
                    update={
                        "status": "achieved" if conversion >= 25 else "not_achieved",
                        "rationale": target.content,
                        "basis_evidence": verdict_basis,
                    }
                ),
            }
        )
        segment = AnswerSegment(text=target.content, factual=True, citation_handles=verdict_basis)
        return response.model_copy(
            update={
                "calls": (call.model_copy(update={"goal_gap": gap, "segments": (segment,)}),),
            }
        )

    model.deliberate = assess

    def poll_until_settled():
        before = service.read_pursuit(p, assignment).version
        for _ in range(12):
            worker.run_once(limit=8)
            state = service.read_pursuit(p, assignment)
            if state.status == "achieved" or (state.blocked_on_next and state.version > before):
                return state
        raise AssertionError((state.status, state.phase, state.message))

    def audit(item, cohort, *, conversion=26):
        original = commit_evidence(
            runtime.evidence,
            p.tenant_id,
            source="synthetic-crm",
            item=item,
            content=f"Independent CRM audit: cohort={cohort}; conversion={conversion}%; "
            f"qualified population=100; organization={company.canonical_name}.",
        )
        # Source grounding resolves a business name without knowledge of an assignment or Goal.
        bind_objects(runtime.objects, original, (company,), p)
        return original

    assert poll_until_settled().blocked_on_next
    history = service.operation_context(p, goal).assignment_history
    assert history.work_issued and history.confirmed_writes == 1 and history.unsettled_writes == 0
    effect = effects.read_bytes()
    assert len(json.loads(effect)) == 1
    if paged:
        contacts = []

        def runner(command, prompt, workspace, timeout):
            schema_path = Path(command[command.index("--output-schema") + 1])
            schema = json.loads(schema_path.read_text())
            assert len(prompt) + len(schema_path.read_text()) <= 65_000
            brief = json.JSONDecoder().raw_decode(prompt.split("CURRENT EXECUTION NEXT\n", 1)[1])[0]
            assert brief["current_goal_next"]["operations"]["assignment_history"] == {
                "work_issued": True,
                "confirmed_writes": 1,
                "unsettled_writes": 0,
            }
            (original,) = [
                item
                for item in brief["originals"]
                if item.get("content", "").startswith(
                    "Independent CRM audit: cohort=enterprise; conversion=22%;"
                )
            ]
            contacts.append(original["content"])
            answer = {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": original["content"],
                                "factual": True,
                                "basis": [original["handle"]],
                            }
                        ],
                        "coverage_statement": "The independent audit is below the target.",
                        "goal_next": {"status": "no_next", "recommendation": None},
                    }
                ]
            }
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps(authored_answer(answer, schema))
            )
            return CompletedProcess(command, 0, "", "")

        def reject_tool_session(*args):
            pytest.fail("Execution Next must stay in the bounded structured exchange")

        provider = CodexCliProvider(
            CodexCliConfig(executable="/providers-disabled/codex"),
            runner=runner,
            tool_runner=reject_tool_session,
        )
        runtime.goal_next._reasoner = GoalReasoningCoordinator(
            provider,
            runtime.answering,
            runtime.semantic_loop,
            runtime.goal_gaps,
            runtime.goal_next,
        ).resolve
        runtime.goal_next._config = runtime.goal_next._config.model_copy(
            update={"native_context_characters": 65_000}
        )
        missed = audit("below-target-enterprise-audit", "enterprise", conversion=22)
        waiting = poll_until_settled()
        assert waiting.blocked_on_next and waiting.pursuit_id == assignment
        assert contacts == [missed.candidate.content]
        worker.run_once(limit=8)
        assert service.read_pursuit(p, assignment).version == waiting.version
        assert contacts == [missed.candidate.content] and effects.read_bytes() == effect
    else:
        other = audit("separate-retail-audit", "retail")
        assert poll_until_settled().blocked_on_next
        assert other.candidate.content in offered
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).status == "active"

    expected = audit("separate-enterprise-audit", "enterprise")
    result = poll_until_settled()
    assert expected.candidate.content in offered
    assert result.status == "achieved", (result.phase, result.message)
    reopened = read_assignment(service, p, assignment)
    assert reopened.assignment.assignment_id == assignment
    assert reopened.observation.evidence_ids == (expected.evidence_id,)
    goal_reopened = runtime.goal_gaps.read_goal(p, goal.goal_id)
    assert goal_reopened.operation_evidence_ids == (expected.evidence_id,)
    assert set(goal.operation_evidence_ids) <= set(goal_reopened.supporting_evidence_ids)
    assert effects.read_bytes() == effect
