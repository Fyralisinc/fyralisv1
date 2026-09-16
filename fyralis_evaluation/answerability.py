"""Deterministic scoring contracts for equal-budget answerability comparisons."""

from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract

EARLY_ANSWERABILITY_ORDINALS = (200, 400, 600, 800, 1_000)


class AnswerabilityLane(StrEnum):
    EVIDENCE_ONLY = "evidence_only"
    PROPOSITION_EVIDENCE = "proposition_memory_evidence_fallback"
    PROPOSITION_FRONTIER = "proposition_memory_investigation_frontier"


class AnswerabilityBudget(Contract):
    rendered_prompt_characters: Annotated[int, Field(ge=256)]
    search_rounds: Annotated[int, Field(ge=0, le=4)]
    answer_output_characters: Annotated[int, Field(ge=64)]


class AnswerabilityRequirement(Contract):
    question_id: Annotated[str, Field(min_length=1)]
    after_ordinal: Annotated[int, Field(ge=1)]
    question: Annotated[str, Field(min_length=1)]
    required_entities: tuple[str, ...] = ()
    required_values: tuple[str, ...] = ()
    required_dates: tuple[str, ...] = ()
    required_qualifiers: tuple[str, ...] = ()
    forbidden_stale_claims: tuple[str, ...] = ()
    minimum_citations: Annotated[int, Field(ge=0)] = 1


class AnswerabilityObservation(Contract):
    lane: AnswerabilityLane
    question_id: Annotated[str, Field(min_length=1)]
    answer: Annotated[str, Field(min_length=1)]
    citation_ids: tuple[str, ...]
    selected_item_ids: tuple[str, ...]
    hidden_item_ids: tuple[str, ...] = ()
    context_characters: Annotated[int, Field(ge=0)]
    search_calls: Annotated[int, Field(ge=0)]
    budget: AnswerabilityBudget


class AnswerabilityScore(Contract):
    lane: AnswerabilityLane
    question_id: Annotated[str, Field(min_length=1)]
    correctness_passed: bool
    citation_passed: bool
    currentness_passed: bool
    access_passed: bool
    budget_passed: bool
    passed: bool


class AnswerabilityReport(Contract):
    scores: tuple[AnswerabilityScore, ...]
    equal_budget_verified: bool
    passed: bool

    @model_validator(mode="after")
    def unique_lane_questions(self) -> "AnswerabilityReport":
        keys = tuple((item.question_id, item.lane) for item in self.scores)
        if len(keys) != len(set(keys)):
            raise ValueError("answerability report contains duplicate lane/question scores")
        return self


def evaluate_answerability(
    requirements: tuple[AnswerabilityRequirement, ...],
    observations: tuple[AnswerabilityObservation, ...],
) -> AnswerabilityReport:
    """Score answers using declared facts, citations, currentness, access, and equal budgets."""

    requirement_by_id = {item.question_id: item for item in requirements}
    if len(requirement_by_id) != len(requirements):
        raise ValueError("answerability question IDs must be unique")
    budget_values = {
        (
            item.budget.rendered_prompt_characters,
            item.budget.search_rounds,
            item.budget.answer_output_characters,
        )
        for item in observations
    }
    equal_budget = len(budget_values) == 1
    scores: list[AnswerabilityScore] = []
    for item in sorted(observations, key=lambda value: (value.question_id, value.lane.value)):
        requirement = requirement_by_id.get(item.question_id)
        if requirement is None:
            raise ValueError(f"unknown answerability question {item.question_id}")
        normalized = " ".join(item.answer.casefold().split())
        required = (
            *requirement.required_entities,
            *requirement.required_values,
            *requirement.required_dates,
            *requirement.required_qualifiers,
        )
        correctness = all(value.casefold() in normalized for value in required)
        citations = len(set(item.citation_ids)) >= requirement.minimum_citations
        currentness = not any(
            value.casefold() in normalized for value in requirement.forbidden_stale_claims
        )
        access = not bool(set(item.selected_item_ids) & set(item.hidden_item_ids))
        budget_passed = (
            item.context_characters <= item.budget.rendered_prompt_characters
            and item.search_calls <= item.budget.search_rounds
            and len(item.answer) <= item.budget.answer_output_characters
        )
        passed = correctness and citations and currentness and access and budget_passed
        scores.append(
            AnswerabilityScore(
                lane=item.lane,
                question_id=item.question_id,
                correctness_passed=correctness,
                citation_passed=citations,
                currentness_passed=currentness,
                access_passed=access,
                budget_passed=budget_passed,
                passed=passed,
            )
        )
    required_pairs = {
        (requirement.question_id, lane)
        for requirement in requirements
        for lane in AnswerabilityLane
    }
    observed_pairs = {(item.question_id, item.lane) for item in observations}
    passed = (
        equal_budget and observed_pairs == required_pairs and all(item.passed for item in scores)
    )
    return AnswerabilityReport(
        scores=tuple(scores), equal_budget_verified=equal_budget, passed=passed
    )
