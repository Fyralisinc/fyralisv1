from collections import deque

from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningModelOutput,
    LearningModelRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class ScriptedProvider:
    """Provider-free fake that records requests and returns strict scripted contracts."""

    def __init__(
        self,
        responses: tuple[SemanticTurnResponse, ...],
        *,
        learning_responses: tuple[LearningModelOutput, ...] = (),
        learning_discovery_responses: tuple[LearningDiscoveryOutput, ...] = (),
        learning_hypothesis_responses: tuple[LearningHypothesisOutput, ...] = (),
    ) -> None:
        self._responses = deque(responses)
        self._learning_responses = deque(learning_responses)
        self._learning_discovery_responses = deque(learning_discovery_responses)
        self._learning_hypothesis_responses = deque(learning_hypothesis_responses)
        self.requests: list[SemanticTurnRequest] = []
        self.learning_requests: list[LearningModelRequest] = []
        self.learning_discovery_requests: list[LearningDiscoveryRequest] = []
        self.learning_hypothesis_requests: list[LearningHypothesisRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if not self._responses:
            raise RuntimeError("scripted provider exhausted")
        return self._responses.popleft()

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.learning_requests.append(request)
        if not self._learning_responses:
            raise RuntimeError("scripted learning provider exhausted")
        return self._learning_responses.popleft()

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
