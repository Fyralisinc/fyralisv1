"""Provider-free semantic-quality contracts for structured long documents."""

from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class LongDocumentShape(StrEnum):
    STRATEGY_PLAN = "strategy_project_plan"
    MEETING_TRANSCRIPT = "meeting_transcript"
    OPERATING_REVIEW = "board_operating_review"
    POLICY = "policy_playbook"
    INCIDENT = "incident_postmortem"
    FINANCIAL_PLAN = "financial_operating_plan"
    CUSTOMER = "customer_case_proposal"
    TECHNICAL_DESIGN = "technical_design"


class LongDocumentFact(Contract):
    fact_id: Annotated[str, Field(min_length=1)]
    meaning: Annotated[str, Field(min_length=1)]
    required_section_keys: Annotated[tuple[str, ...], Field(min_length=1)]
    required_fragments: Annotated[tuple[str, ...], Field(min_length=1)]
    required_qualifiers: tuple[str, ...] = ()
    attributed_to: str | None = None


class LongDocumentFixture(Contract):
    shape: LongDocumentShape
    sections: dict[str, Annotated[str, Field(min_length=1)]]
    facts: Annotated[tuple[LongDocumentFact, ...], Field(min_length=1)]
    changed_section_key: Annotated[str, Field(min_length=1)]
    removed_section_key: Annotated[str, Field(min_length=1)]
    narrow_query_section_keys: Annotated[tuple[str, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def closed_references(self) -> "LongDocumentFixture":
        known = set(self.sections)
        referenced = {key for fact in self.facts for key in fact.required_section_keys} | {
            self.changed_section_key,
            self.removed_section_key,
            *self.narrow_query_section_keys,
        }
        if not referenced <= known:
            raise ValueError("long-document fixture references an unknown section")
        return self


class LongDocumentFactObservation(Contract):
    fact_id: Annotated[str, Field(min_length=1)]
    meaning: Annotated[str, Field(min_length=1)]
    cited_section_keys: Annotated[tuple[str, ...], Field(min_length=1)]


class LongDocumentSemanticReport(Contract):
    shape: LongDocumentShape
    fact_coverage_passed: bool
    qualifier_preservation_passed: bool
    attribution_passed: bool
    citation_closure_passed: bool
    revision_locality_passed: bool
    removed_support_passed: bool
    narrow_retrieval_passed: bool
    passed: bool


def evaluate_long_document_fixture(
    fixture: LongDocumentFixture,
    observations: tuple[LongDocumentFactObservation, ...],
    *,
    changed_fact_ids: frozenset[str],
    retired_fact_ids: frozenset[str],
    retrieved_section_keys: tuple[str, ...],
) -> LongDocumentSemanticReport:
    """Score exact semantic invariants without asking a model to grade itself."""

    by_id = {item.fact_id: item for item in observations}
    if len(by_id) != len(observations):
        raise ValueError("long-document observation fact IDs must be unique")
    expected = {item.fact_id: item for item in fixture.facts}
    coverage = set(by_id) == set(expected)
    qualifier_passed = True
    attribution_passed = True
    citation_passed = True
    for fact_id, fact in expected.items():
        observation = by_id.get(fact_id)
        if observation is None:
            qualifier_passed = attribution_passed = citation_passed = False
            continue
        normalized = " ".join(observation.meaning.casefold().split())
        qualifier_passed &= all(
            item.casefold() in normalized
            for item in (*fact.required_fragments, *fact.required_qualifiers)
        )
        attribution_passed &= (
            fact.attributed_to is None or fact.attributed_to.casefold() in normalized
        )
        citation_passed &= set(fact.required_section_keys) <= set(observation.cited_section_keys)
    facts_by_section = {
        section: {fact.fact_id for fact in fixture.facts if section in fact.required_section_keys}
        for section in fixture.sections
    }
    expected_changed = facts_by_section[fixture.changed_section_key]
    expected_retired = facts_by_section[fixture.removed_section_key]
    revision_locality = changed_fact_ids == expected_changed
    removed_support = retired_fact_ids == expected_retired
    narrow = set(retrieved_section_keys) == set(fixture.narrow_query_section_keys)
    passed = all(
        (
            coverage,
            qualifier_passed,
            attribution_passed,
            citation_passed,
            revision_locality,
            removed_support,
            narrow,
        )
    )
    return LongDocumentSemanticReport(
        shape=fixture.shape,
        fact_coverage_passed=coverage,
        qualifier_preservation_passed=qualifier_passed,
        attribution_passed=attribution_passed,
        citation_closure_passed=citation_passed,
        revision_locality_passed=revision_locality,
        removed_support_passed=removed_support,
        narrow_retrieval_passed=narrow,
        passed=passed,
    )
