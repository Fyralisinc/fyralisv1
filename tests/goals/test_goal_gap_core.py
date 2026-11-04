"""Provider-free proof that all frozen G1 cases use selected Goal and actual Search."""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis_evaluation.goals.gap_cases import CASES, QUESTION, gap_config, seed_gap_case
from tests.retrieval.conftest import principal


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_gap_core_original_evidence_search(connection_factory, case):
    class Provider:
        def __init__(self):
            self.requests = []

        def deliberate(self, request):
            self.requests.append(request)
            if not request.search_results:
                assert case.marker not in request.model_dump_json()
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "What is known about Atlas readiness, performance "
                                "and remaining conditions?",
                            )
                        ),
                    )
                )
            source = next(
                item
                for result in request.search_results
                for item in result.results.visible_evidence
                if case.marker in item.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="ignored",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    goal, omitted, run = seed_gap_case(app, case)
    answer = app.answering.ask(
        QuestionRequest(
            tenant_id=goal.tenant_id,
            principal=principal(goal.tenant_id),
            question_run_id=run,
            question=QUESTION,
            goal_id=goal.goal_id,
            config=gap_config(),
        )
    )
    assert answer.goal_id == goal.goal_id
    assert answer.searches == 1
    assert len(provider.requests) == 2
    assert answer.segments[0].citations[0].evidence_id == omitted
    assert answer.goal_history_complete
