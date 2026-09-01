from collections.abc import Callable

from fyralis.evaluation.baselines.api import (
    BaselineAnswer,
    BaselineAnswerModel,
    BaselineCase,
    BaselineItem,
)
from fyralis.foundation import PrincipalContext, TenantId, can_read

CaseReader = Callable[[TenantId, str], BaselineCase]


class _ComparableBaseline:
    """Apply one context policy while holding access, budget, and answer model constant."""

    def __init__(
        self,
        cases: CaseReader,
        model: BaselineAnswerModel,
        *,
        lane: str,
        max_input_characters: int,
        max_output_characters: int,
    ) -> None:
        if max_input_characters <= 0 or max_output_characters <= 0:
            raise ValueError("baseline character budgets must be positive")
        self._cases = cases
        self._model = model
        self._lane = lane
        self._max_input_characters = max_input_characters
        self._max_output_characters = max_output_characters

    def answer(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        question: str,
    ) -> BaselineAnswer:
        if principal.tenant_id != tenant_id:
            raise ValueError("baseline principal and requested tenant differ")
        case = self._cases(tenant_id, question)
        if case.question != question:
            raise ValueError("baseline case reader returned a different question")
        items = _visible_items(getattr(case, self._lane), principal)
        context = _fit_context(items, self._max_input_characters - len(question))
        input_characters = len(question) + sum(len(item) for item in context)
        if input_characters > self._max_input_characters:
            raise RuntimeError("baseline context exceeded its declared input budget")
        text = self._model.answer(question, context)
        if len(text) > self._max_output_characters:
            raise RuntimeError("baseline answer exceeded its declared output budget")
        return BaselineAnswer(
            text=text,
            input_characters=input_characters,
            output_characters=len(text),
            context_items=len(context),
        )


class RawEvidenceRagBaseline(_ComparableBaseline):
    def __init__(
        self,
        cases: CaseReader,
        model: BaselineAnswerModel,
        *,
        max_input_characters: int,
        max_output_characters: int,
    ) -> None:
        super().__init__(
            cases,
            model,
            lane="raw_evidence",
            max_input_characters=max_input_characters,
            max_output_characters=max_output_characters,
        )


class RollingObjectSummaryBaseline(_ComparableBaseline):
    def __init__(
        self,
        cases: CaseReader,
        model: BaselineAnswerModel,
        *,
        max_input_characters: int,
        max_output_characters: int,
    ) -> None:
        super().__init__(
            cases,
            model,
            lane="rolling_summary",
            max_input_characters=max_input_characters,
            max_output_characters=max_output_characters,
        )


class PropositionMemoryAnswerBaseline(_ComparableBaseline):
    def __init__(
        self,
        cases: CaseReader,
        model: BaselineAnswerModel,
        *,
        max_input_characters: int,
        max_output_characters: int,
    ) -> None:
        super().__init__(
            cases,
            model,
            lane="proposition_memory",
            max_input_characters=max_input_characters,
            max_output_characters=max_output_characters,
        )


def _visible_items(items: tuple[BaselineItem, ...], principal: PrincipalContext) -> tuple[str, ...]:
    return tuple(item.text for item in items if can_read(item.access, principal))


def _fit_context(items: tuple[str, ...], available: int) -> tuple[str, ...]:
    if available < 0:
        raise RuntimeError("the question alone exceeds the baseline input budget")
    selected: list[str] = []
    used = 0
    for item in items:
        if used + len(item) > available:
            continue
        selected.append(item)
        used += len(item)
    return tuple(selected)
