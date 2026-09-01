from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evaluation.obligations import SemanticObligationResult
from fyralis.evaluation.scenarios import ExpectedEffect
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]
TOPOLOGY_EVALUATOR_VERSION = "semantic-topology-v1"


class SemanticTopicPolicy(Contract):
    label: NonEmpty
    requirement_labels: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    max_current_propositions: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def unique_requirements(self) -> "SemanticTopicPolicy":
        if len(self.requirement_labels) != len(set(self.requirement_labels)):
            raise ValueError("topic requirement labels must be unique")
        return self


class FactHomePolicy(Contract):
    label: NonEmpty
    all_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    max_current_homes: Annotated[int, Field(ge=1)] = 1

    @model_validator(mode="after")
    def unique_fragments(self) -> "FactHomePolicy":
        if len(self.all_fragments) != len(set(self.all_fragments)):
            raise ValueError("fact-home fragments must be unique")
        return self


class ReadabilityPattern(Contract):
    label: NonEmpty
    all_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]


class TopologyPolicy(Contract):
    topics: tuple[SemanticTopicPolicy, ...] = ()
    fact_homes: tuple[FactHomePolicy, ...] = ()
    readability_patterns: tuple[ReadabilityPattern, ...] = ()

    @model_validator(mode="after")
    def unique_labels(self) -> "TopologyPolicy":
        for collection in (self.topics, self.fact_homes, self.readability_patterns):
            labels = [item.label for item in collection]
            if len(labels) != len(set(labels)):
                raise ValueError("topology policy labels must be unique within each family")
        return self


class TopicTopologyMetric(Contract):
    label: NonEmpty
    requirement_labels: tuple[NonEmpty, ...]
    proposition_indexes: tuple[Annotated[int, Field(ge=0)], ...]
    current_proposition_count: Annotated[int, Field(ge=0)]
    semantic_obligation_count: Annotated[int, Field(ge=0)]
    reconstruction_word_count: Annotated[int, Field(ge=0)]
    within_declared_limit: bool


class FactHomeMetric(Contract):
    label: NonEmpty
    proposition_indexes: tuple[Annotated[int, Field(ge=0)], ...]
    overlapping_home_count: Annotated[int, Field(ge=0)]
    within_declared_limit: bool


class ReadabilityFinding(Contract):
    label: NonEmpty
    proposition_indexes: tuple[Annotated[int, Field(ge=0)], ...]


class TopologyWarning(Contract):
    code: NonEmpty
    label: NonEmpty
    detail: NonEmpty


class TopologyEvaluationResult(Contract):
    topics: tuple[TopicTopologyMetric, ...]
    fact_homes: tuple[FactHomeMetric, ...]
    obligations_per_proposition: tuple[Annotated[int, Field(ge=0)], ...]
    readability_findings: tuple[ReadabilityFinding, ...]
    overlapping_fact_count: Annotated[int, Field(ge=0)]
    warnings: tuple[TopologyWarning, ...]


def evaluate_topology(
    policy: TopologyPolicy,
    obligations: SemanticObligationResult,
    current_meanings: tuple[str, ...],
) -> TopologyEvaluationResult:
    """Measure predeclared topology properties without changing semantic pass/fail authority."""

    normalized = tuple(_normalize(item) for item in current_meanings)
    matches_by_label = {
        item.requirement_label: item.proposition_indexes for item in obligations.matches
    }
    obligations_per_proposition = [0 for _ in current_meanings]
    for match in obligations.matches:
        for index in match.proposition_indexes:
            obligations_per_proposition[index] += 1

    warnings: list[TopologyWarning] = []
    topic_metrics: list[TopicTopologyMetric] = []
    for topic in policy.topics:
        unknown = set(topic.requirement_labels) - set(matches_by_label)
        if unknown:
            raise ValueError(f"topology topic {topic.label} names unknown requirements: {unknown}")
        indexes = tuple(
            sorted(
                {index for label in topic.requirement_labels for index in matches_by_label[label]}
            )
        )
        within_limit = len(indexes) <= topic.max_current_propositions
        if not within_limit:
            warnings.append(
                TopologyWarning(
                    code="topic_proposition_limit_exceeded",
                    label=topic.label,
                    detail=(
                        f"expected at most {topic.max_current_propositions} current homes, "
                        f"observed {len(indexes)}"
                    ),
                )
            )
        topic_metrics.append(
            TopicTopologyMetric(
                label=topic.label,
                requirement_labels=topic.requirement_labels,
                proposition_indexes=indexes,
                current_proposition_count=len(indexes),
                semantic_obligation_count=len(topic.requirement_labels),
                reconstruction_word_count=sum(
                    len(current_meanings[index].split()) for index in indexes
                ),
                within_declared_limit=within_limit,
            )
        )

    fact_metrics: list[FactHomeMetric] = []
    for fact in policy.fact_homes:
        fragments = tuple(_normalize(item) for item in fact.all_fragments)
        indexes = tuple(
            index
            for index, meaning in enumerate(normalized)
            if all(fragment in meaning for fragment in fragments)
        )
        overlapping = max(0, len(indexes) - fact.max_current_homes)
        if overlapping:
            warnings.append(
                TopologyWarning(
                    code="semantic_fact_multiple_current_homes",
                    label=fact.label,
                    detail=(
                        f"expected at most {fact.max_current_homes} current homes, "
                        f"observed {len(indexes)}"
                    ),
                )
            )
        fact_metrics.append(
            FactHomeMetric(
                label=fact.label,
                proposition_indexes=indexes,
                overlapping_home_count=overlapping,
                within_declared_limit=not overlapping,
            )
        )

    readability_findings: list[ReadabilityFinding] = []
    for pattern in policy.readability_patterns:
        fragments = tuple(_normalize(item) for item in pattern.all_fragments)
        indexes = tuple(
            index
            for index, meaning in enumerate(normalized)
            if all(fragment in meaning for fragment in fragments)
        )
        if indexes:
            warnings.append(
                TopologyWarning(
                    code="canonical_readability_pattern",
                    label=pattern.label,
                    detail=f"readability pattern occurs in {len(indexes)} current Proposition(s)",
                )
            )
            readability_findings.append(
                ReadabilityFinding(label=pattern.label, proposition_indexes=indexes)
            )

    return TopologyEvaluationResult(
        topics=tuple(topic_metrics),
        fact_homes=tuple(fact_metrics),
        obligations_per_proposition=tuple(obligations_per_proposition),
        readability_findings=tuple(readability_findings),
        overlapping_fact_count=sum(item.overlapping_home_count for item in fact_metrics),
        warnings=tuple(warnings),
    )


class SemanticTopologyFixture(Contract):
    case_id: NonEmpty
    purpose: NonEmpty
    evidence: tuple[NonEmpty, ...]
    existing_memory: tuple[NonEmpty, ...] = ()
    required_effects: frozenset[ExpectedEffect]
    forbidden_effects: frozenset[ExpectedEffect]
    preferred_propositions: tuple[NonEmpty, ...]
    forbidden_proposition_patterns: tuple[NonEmpty, ...] = ()
    policy_focus: tuple[NonEmpty, ...]

    @model_validator(mode="after")
    def noncontradictory_effects(self) -> "SemanticTopologyFixture":
        overlap = self.required_effects & self.forbidden_effects
        if overlap:
            raise ValueError(f"fixture effects cannot be both required and forbidden: {overlap}")
        return self


class SemanticTopologyFixtureSuite(Contract):
    version: Annotated[int, Field(ge=1)]
    cases: Annotated[tuple[SemanticTopologyFixture, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_case_ids(self) -> "SemanticTopologyFixtureSuite":
        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("semantic-topology fixture case IDs must be unique")
        return self

    @classmethod
    def load(cls, path: Path) -> "SemanticTopologyFixtureSuite":
        return cls.model_validate_json(path.read_text())


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())
