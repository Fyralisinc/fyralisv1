from typing import Protocol

from fyralis.semantic_loop.types import SemanticTurnRequest, SemanticTurnResponse


class SemanticModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...
