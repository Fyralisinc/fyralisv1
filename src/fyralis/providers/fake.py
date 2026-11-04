from collections import deque
from collections.abc import Callable

from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    NativeLearningQuestion,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class ScriptedProvider:
    """Provider-free fake that records requests and returns strict scripted contracts."""

    def __init__(
        self,
        responses: tuple[SemanticTurnResponse, ...],
        *,
        learning_discovery_responses: tuple[LearningDiscoveryOutput, ...] = (),
        learning_hypothesis_responses: tuple[LearningHypothesisOutput, ...] = (),
    ) -> None:
        self._responses = deque(responses)
        self._learning_discovery_responses = deque(learning_discovery_responses)
        self._learning_hypothesis_responses = deque(learning_hypothesis_responses)
        self.requests: list[SemanticTurnRequest] = []
        self.learning_discovery_requests: list[LearningDiscoveryRequest] = []
        self.learning_hypothesis_requests: list[LearningHypothesisRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if not self._responses:
            raise RuntimeError("scripted provider exhausted")
        return self._responses.popleft()

    def discover_learning(self, request: LearningDiscoveryRequest) -> LearningDiscoveryOutput:
        self.learning_discovery_requests.append(request)
        if not self._learning_discovery_responses:
            raise RuntimeError("scripted Learning discovery provider exhausted")
        return self._learning_discovery_responses.popleft()

    def test_learning_hypothesis(
        self, request: LearningHypothesisRequest
    ) -> LearningHypothesisOutput:
        self.learning_hypothesis_requests.append(request)
        if not self._learning_hypothesis_responses:
            raise RuntimeError("scripted Learning hypothesis provider exhausted")
        return self._learning_hypothesis_responses.popleft()

    def run_learning_pass_with_tools(
        self,
        request: LearningDiscoveryRequest,
        select_questions: Callable[[LearningDiscoveryOutput], tuple[str, ...]],
        prepare_question: Callable[[str], NativeLearningQuestion],
        *,
        resume_seed_ids: tuple[str, ...] | None = None,
    ) -> None:
        selected = (
            resume_seed_ids
            if resume_seed_ids is not None
            else select_questions(self.discover_learning(request))
        )
        for seed_id in selected:
            question = prepare_question(seed_id)
            while True:
                output = self.test_learning_hypothesis(question.current())
                if output.decision == "search":
                    question.search(output.search_questions, rationale=output.reason)
                else:
                    assert question.explain is not None
                    question.explain(output.reason)
                    question.submit(output)
                    break
