from collections.abc import Callable
from typing import Annotated, Any, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.semantic_loop.types import (
    SemanticSearchResult,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class SemanticModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


class InlineSearchQuestions(Contract):
    """The only model-controlled input accepted by an in-session Search callback."""

    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
        Field(min_length=1, max_length=4),
    ]

    @model_validator(mode="after")
    def bounded_unique_questions(self) -> "InlineSearchQuestions":
        normalized = tuple(" ".join(item.casefold().split()) for item in self.questions)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Search questions must be unique after normalization")
        if sum(len(item) for item in self.questions) > 4_000:
            raise ValueError("Search question character budget exceeded")
        return self


class InlineSearchResult(Contract):
    """Compact, provider-visible result of one trusted Search execution."""

    search: SemanticSearchResult
    remaining_search_rounds: Annotated[int, Field(ge=0, le=4)]
    request_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tool_result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    elapsed_milliseconds: Annotated[int, Field(ge=0)]


InlineSearchExecutor = Callable[[InlineSearchQuestions], InlineSearchResult]


class InlineCodeSearchQuestions(Contract):
    """The bounded model-controlled input for noncanonical code context."""

    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=512)], ...],
        Field(min_length=1, max_length=4),
    ]

    @model_validator(mode="after")
    def bounded_unique_questions(self) -> "InlineCodeSearchQuestions":
        normalized = tuple(" ".join(item.casefold().split()) for item in self.questions)
        if len(normalized) != len(set(normalized)):
            raise ValueError("code-context questions must be unique after normalization")
        if sum(len(item) for item in self.questions) > 2_048:
            raise ValueError("code-context question character budget exceeded")
        return self


class InlineCodeSearchResult(Protocol):
    def model_dump(self, *, mode: str) -> dict[str, Any]: ...


InlineCodeSearchExecutor = Callable[[InlineCodeSearchQuestions], InlineCodeSearchResult]


class InlineSearchCapableModel(Protocol):
    def supports_inline_search(self, request: SemanticTurnRequest) -> bool: ...

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
    ) -> SemanticTurnResponse: ...
