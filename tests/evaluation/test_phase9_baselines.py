import pytest

from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis_evaluation.baselines import (
    BaselineCase,
    BaselineItem,
    PropositionMemoryAnswerBaseline,
    RawEvidenceRagBaseline,
    RollingObjectSummaryBaseline,
)


class RecordingAnswerModel:
    def __init__(self) -> None:
        self.contexts: list[tuple[str, ...]] = []

    def answer(self, question: str, context: tuple[str, ...]) -> str:
        self.contexts.append(context)
        return f"{question}: {' | '.join(context)}"


def test_all_baselines_hold_model_access_and_character_budgets_constant() -> None:
    tenant = TenantId("tenant-a")
    open_label = AccessLabel(tenant_id=tenant)
    restricted = AccessLabel(tenant_id=tenant, required_compartments=frozenset({"board"}))
    case = BaselineCase(
        question="What is current?",
        raw_evidence=(
            BaselineItem(text="raw-current", access=open_label),
            BaselineItem(text="raw-secret", access=restricted),
        ),
        rolling_summary=(BaselineItem(text="summary-current", access=open_label),),
        proposition_memory=(BaselineItem(text="memory-current", access=open_label),),
    )

    def reader(requested_tenant: TenantId, question: str) -> BaselineCase:
        assert requested_tenant == tenant
        assert question == case.question
        return case

    model = RecordingAnswerModel()
    kwargs = {
        "cases": reader,
        "model": model,
        "max_input_characters": 100,
        "max_output_characters": 100,
    }
    baselines = (
        RawEvidenceRagBaseline(**kwargs),
        RollingObjectSummaryBaseline(**kwargs),
        PropositionMemoryAnswerBaseline(**kwargs),
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reader"),
        policy_version=1,
    )

    answers = tuple(item.answer(tenant, principal, case.question) for item in baselines)

    assert [item.context_items for item in answers] == [1, 1, 1]
    assert all(item.physical_model_calls == 1 for item in answers)
    assert all(item.input_characters <= 100 and item.output_characters <= 100 for item in answers)
    assert all("secret" not in " ".join(context) for context in model.contexts)


def test_baseline_fails_closed_when_question_or_answer_exceeds_budget() -> None:
    tenant = TenantId("tenant-a")
    case = BaselineCase(
        question="oversized question",
        raw_evidence=(),
        rolling_summary=(),
        proposition_memory=(),
    )
    baseline = RawEvidenceRagBaseline(
        lambda _tenant, _question: case,
        RecordingAnswerModel(),
        max_input_characters=4,
        max_output_characters=4,
    )
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reader"),
        policy_version=1,
    )

    with pytest.raises(RuntimeError, match="question alone"):
        baseline.answer(tenant, principal, case.question)
