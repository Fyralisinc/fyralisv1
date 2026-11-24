"""Pinned originals precede accumulated leads without expanding delivery or authority."""

import pytest

from fyralis.answering import PostgresGoalGapStore, QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.goal_gaps import GoalGapService
from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis_evaluation.goals.gap_cases import CASES, seed_gap_case
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.retrieval.conftest import commit_evidence, principal


def test_original_goal_terms_precede_derived_criteria_and_preserve_access(
    goal_company,
    connection_factory,
    monkeypatch,
):
    from fyralis.app.goal_work import goal_completion_context

    runtime, host, viewer, goal, service, *_ = goal_company
    source = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="derived-criterion",
        item="handover",
        content="Current handover instructions are required.",
    )
    original = service.basis(viewer, goal.goal_id)
    derived = original.model_copy(
        update={
            "criteria": tuple(
                criterion.model_copy(update={"evidence_ids": (str(source.evidence_id),)})
                for criterion in original.criteria
            )
        }
    )
    monkeypatch.setattr(service, "basis", lambda p, g: derived)
    frame = service.start(
        viewer, "derived-criterion-start", "Complete this goal.", goal.goal_id, goal.version_id
    )
    assert frame.request.goal_completion == derived

    def context():
        return goal_completion_context(
            connection_factory, viewer, goal.goal_id, goal.version_id, read_work=host.work.read
        )

    text, sources = context()
    declared = tuple(
        dict.fromkeys(map(str, (*goal.operation_evidence_ids, *goal.supporting_evidence_ids)))
    )
    assert sources[: len(declared)] == declared
    assert str(source.evidence_id) in sources
    assert "goal.verify checks this assessment afterwards" in text
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (declared[0],),
        )
    with pytest.raises(PermissionError):
        context()
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (declared[0],),
        )
    assert context() == (text, sources)
    assert host.work.read(viewer, frame.request.command_id) == frame


def test_goal_work_originals_are_issued_bounded_replayed_and_reauthorized(connection_factory):
    required = ("Original operations reply", "Original security reply", "Exact consumed approval")

    class Provider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            assert not request.search_results, "Pinned originals must not need lexical rescue"
            context = request.context
            contents = {e.content for e in context.visible_evidence}
            assert set(required) <= contents
            assert context.budget_report.consumed_results <= 10
            assert context.budget_report.consumed_characters <= 8000
            assert context.budget_report.truncated
            source = next(e for e in context.visible_evidence if e.content == required[0])
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="Controlled issuance check, not autonomous qualification.",
                        goal_gap=GoalGapAnswerDetails(),
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    goal, _, _ = seed_gap_case(app, CASES[0])
    viewer = principal(goal.tenant_id)
    originals = tuple(
        commit_evidence(
            app.evidence, goal.tenant_id, source="work-originals", item=str(i), content=text
        ).evidence_id
        for i, text in enumerate(required)
    )
    noise = tuple(
        commit_evidence(
            app.evidence,
            goal.tenant_id,
            source="prior-leads",
            item=str(i),
            content="Earlier optional lead " + str(i),
        ).evidence_id
        for i in range(14)
    )

    def reopen():
        runtime = compose_runtime(connection_factory, provider)
        service = GoalGapService(
            connection_factory,
            answering=runtime.answering,
            retrieval=runtime.retrieval,
            goals=runtime.goals,
            store=PostgresGoalGapStore(connection_factory),
            config=SemanticExecutionConfig(max_search_rounds=0, bootstrap_max_characters=8000),
            authorizer=lambda p, g: p == viewer,
        )
        service.completion_context_reader = lambda p, g, v: ("", (*originals, *noise))
        return runtime, service

    app, service = reopen()
    first = service.refresh(viewer, goal.goal_id, "bounded-originals")
    assert first.status == "completed" and provider.calls == 1
    assessment = service._store.get_assessment(viewer, first.assessment_id)
    request = assessment.released.receipt.request
    assert request.priority_evidence_ids == (*originals, *noise)
    assert set(request.priority_evidence_ids) <= set(request.context_evidence_ids)
    assert set(originals) <= set(assessment.released.receipt.evidence_ids)
    assert not assessment.released.answer.searches
    # A priority cannot introduce an unbound source or escape the selected Goal boundary.
    for updates in (
        {"context_evidence_ids": ()},
        {"goal_id": None},
        {"priority_evidence_ids": (*originals, originals[0])},
    ):
        with pytest.raises(ValueError):
            QuestionRequest.model_validate_json(
                request.model_copy(update=updates).model_dump_json()
            )
    app, service = reopen()
    assert service.refresh(viewer, goal.goal_id, "bounded-originals") == first
    assert provider.calls == 1
    # Even an uncited original is in the frozen closure and must stay authorized.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(originals[1]),),
        )
    with pytest.raises((QuestionNotAnswered, RetrievalHandleError)):
        app.answering.reauthorize(viewer, assessment.released)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(originals[1]),),
        )
    app.answering.reauthorize(viewer, assessment.released)
    corrected = service.refresh(viewer, goal.goal_id, "restored-originals")
    assert corrected.status == "completed" and provider.calls == 2
