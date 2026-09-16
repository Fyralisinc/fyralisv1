from typing import Annotated, Protocol

from pydantic import Field

from fyralis.foundation import AccessLabel, Contract, PrincipalContext, TenantId

NonEmpty = Annotated[str, Field(min_length=1)]


class BaselineItem(Contract):
    """One access-labelled piece of comparable evaluation context."""

    text: NonEmpty
    access: AccessLabel


class BaselineCase(Contract):
    """Frozen inputs shared by all three Phase 9 baselines."""

    question: NonEmpty
    raw_evidence: tuple[BaselineItem, ...]
    rolling_summary: tuple[BaselineItem, ...]
    proposition_memory: tuple[BaselineItem, ...]


class BaselineAnswer(Contract):
    text: str
    input_characters: int
    output_characters: int
    physical_model_calls: Annotated[int, Field(ge=0)] = 1
    context_items: Annotated[int, Field(ge=0)] = 0


class BaselineAnswerModel(Protocol):
    def answer(self, question: str, context: tuple[str, ...]) -> str: ...


class RawEvidenceBaseline(Protocol):
    def answer(
        self, tenant_id: TenantId, principal: PrincipalContext, question: str
    ) -> BaselineAnswer: ...


class RollingSummaryBaseline(Protocol):
    def answer(
        self, tenant_id: TenantId, principal: PrincipalContext, question: str
    ) -> BaselineAnswer: ...


class PropositionMemoryBaseline(Protocol):
    def answer(
        self, tenant_id: TenantId, principal: PrincipalContext, question: str
    ) -> BaselineAnswer: ...
