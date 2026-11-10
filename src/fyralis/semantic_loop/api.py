from collections.abc import Callable
from typing import Annotated, Any, Literal, Protocol, runtime_checkable

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, EvidenceId
from fyralis.semantic_loop.types import (
    SemanticSearchResult,
    SemanticTurnRequest,
    SemanticTurnResponse,
)


class SemanticModel(Protocol):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse: ...


CallbackCapability = Literal["investigation_lookup", "goal_lookup", "proposal_validation"]


def supports_model_callback(
    model: object, request: SemanticTurnRequest, capability: CallbackCapability
) -> bool:
    """Ask the selected request path; unchanged providers retain their existing flags."""
    query = getattr(model, "supports_callback", None)
    if callable(query):
        return bool(query(request, capability))
    return bool(getattr(model, "supports_" + capability, False))


class InlineSearchQuestions(Contract):
    """The only model-controlled input accepted by an in-session Search callback."""

    breadth: Literal["focused", "expanded"] | None = Field(
        default=None,
        exclude_if=lambda value: value is None or value == "expanded",
    )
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

    @property
    def effective_breadth(self) -> Literal["focused", "expanded"]:
        # Calls and historical receipts created before breadth existed used the full budget.
        return self.breadth or "expanded"

    def budget_limits(self, max_results: int, max_characters: int) -> tuple[int, int]:
        if self.effective_breadth == "focused":
            return min(16, max_results), min(16_000, max_characters)
        return max_results, max_characters

    def question_keys(self) -> tuple[str, ...]:
        return tuple(
            f"{self.effective_breadth}:{' '.join(item.casefold().split())}"
            for item in self.questions
        )


class InlineSearchResult(Contract):
    """Compact, provider-visible result of one trusted Search execution."""

    search: SemanticSearchResult
    identity_object_ids: dict[str, str] = Field(default_factory=dict, exclude_if=lambda v: not v)
    identity_evidence_ids: dict[str, EvidenceId] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    remaining_search_rounds: Annotated[int, Field(ge=0, le=4)]
    request_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tool_result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    elapsed_milliseconds: Annotated[int, Field(ge=0)]


InlineSearchExecutor = Callable[[InlineSearchQuestions], InlineSearchResult]


class InlineCodeSearchToolNeedV2(Contract):
    """Model-visible code need scoped by opaque Evidence handles from this turn."""

    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_handles: Annotated[
        tuple[Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")], ...],
        Field(min_length=1, max_length=8),
    ]

    @field_validator("evidence_handles")
    @classmethod
    def evidence_handles_are_unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("code-context Evidence handles must be unique")
        return tuple(sorted(value))


class InlineCodeSearchToolRequestV2(Contract):
    schema_version: Literal["inline-code-search-tool-v2"] = "inline-code-search-tool-v2"
    needs: Annotated[tuple[InlineCodeSearchToolNeedV2, ...], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def needs_are_bounded_and_unique(self) -> "InlineCodeSearchToolRequestV2":
        normalized = tuple(" ".join(item.question.casefold().split()) for item in self.needs)
        if len(normalized) != len(set(normalized)):
            raise ValueError("code-context questions must be unique after normalization")
        if sum(len(item.question) for item in self.needs) > 2_048:
            raise ValueError("code-context question character budget exceeded")
        return self


class InlineCodeSearchNeedV2(Contract):
    """Trusted internal need after issued handles resolve to canonical Evidence identity."""

    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=8)]

    @field_validator("evidence_ids")
    @classmethod
    def evidence_handles_are_canonical(
        cls, value: tuple[EvidenceId, ...]
    ) -> tuple[EvidenceId, ...]:
        if any(not str(item).strip() for item in value) or len(value) != len(set(value)):
            raise ValueError("code-context Evidence IDs must be unique")
        return tuple(sorted(value))


class InlineCodeSearchRequestV2(Contract):
    """Internal PR-aware request after trusted model-handle resolution."""

    schema_version: Literal["inline-code-search-v2"] = "inline-code-search-v2"
    needs: Annotated[tuple[InlineCodeSearchNeedV2, ...], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def needs_are_bounded_and_unique(self) -> "InlineCodeSearchRequestV2":
        normalized = tuple(" ".join(item.question.casefold().split()) for item in self.needs)
        if len(normalized) != len(set(normalized)):
            raise ValueError("code-context questions must be unique after normalization")
        if sum(len(item.question) for item in self.needs) > 2_048:
            raise ValueError("code-context question character budget exceeded")
        return self


class InlineCodeSearchResultV2(Protocol):
    def model_dump(self, *, mode: str) -> dict[str, Any]: ...


InlineCodeSearchExecutorV2 = Callable[[InlineCodeSearchToolRequestV2], InlineCodeSearchResultV2]


@runtime_checkable
class InlineSearchCapableModel(Protocol):
    def supports_inline_search(self, request: SemanticTurnRequest) -> bool: ...

    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
        current_turn: Callable[[], SemanticTurnRequest],
    ) -> SemanticTurnResponse: ...


@runtime_checkable
class InvestigationLookupModel(Protocol):
    @property
    def supports_investigation_lookup(self) -> bool: ...


@runtime_checkable
class InvestigationSearchModel(InlineSearchCapableModel, InvestigationLookupModel, Protocol):
    def deliberate_with_search(
        self,
        request: SemanticTurnRequest,
        execute_search: InlineSearchExecutor,
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, object]], dict[str, object]] | None = None,
    ) -> SemanticTurnResponse: ...


@runtime_checkable
class PreflightModel(Protocol):
    def preflight(self, request: SemanticTurnRequest) -> object: ...


@runtime_checkable
class PromptRenderer(Protocol):
    def render_prompt(self, request: SemanticTurnRequest) -> str: ...


@runtime_checkable
class PayloadRenderer(Protocol):
    def render_payload(self, request: SemanticTurnRequest) -> dict[str, object]: ...


@runtime_checkable
class DeadlineModel(Protocol):
    @property
    def call_timeout_seconds(self) -> float: ...
