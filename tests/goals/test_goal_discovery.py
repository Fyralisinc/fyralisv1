"""Prove discovery mechanics independently of semantic quality."""

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis_evaluation.goals.core import GoalQuestionCore
from fyralis_evaluation.goals.discovery import (
    DISCOVERY_MARKERS,
    DISCOVERY_QUESTION,
    discovery_config,
    seed_discovery,
)
from tests.retrieval.conftest import principal


class DiscoveryProvider:
    def __init__(self):
        self.requests = []

    def deliberate(self, request):
        self.requests.append(request)
        if not request.search_results:
            assert request.object_local_states
            packet = request.model_dump_json()
            assert all(marker not in packet for marker in DISCOVERY_MARKERS)
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("What is the current Atlas release readiness?",)),)
            )
        sources = tuple(
            item for result in request.search_results for item in result.results.visible_evidence
        )
        discovered = next(item for item in sources if "checkpoint fencing" in item.content)
        assert request.search_results[0].new_result_count > 0
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=discovered.content,
                            factual=True,
                            citation_handles=(discovered.handle,),
                        ),
                    ),
                    coverage_statement="ignored",
                ),
            )
        )


def test_search_discovers_evidence_absent_from_initial_packet(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, omitted, run_id = seed_discovery(app)
    answer = GoalQuestionCore(app.answering, app.evidence, app.objects).ask(
        goal,
        QuestionRequest(
            tenant_id=goal.tenant_id,
            principal=principal(goal.tenant_id),
            question_run_id=run_id,
            question=DISCOVERY_QUESTION,
            config=discovery_config(),
        ),
    )
    assert len(provider.requests) == 2
    assert answer.searches == 1
    assert answer.segments[0].citations[0].evidence_id == omitted
    assert all(marker in answer.rendered_text for marker in DISCOVERY_MARKERS)
