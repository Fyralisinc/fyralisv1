from fyralis.evaluation.long_document_semantics import (
    LongDocumentFact,
    LongDocumentFactObservation,
    LongDocumentFixture,
    LongDocumentShape,
    evaluate_long_document_fixture,
)


def _fixture(shape: LongDocumentShape) -> LongDocumentFixture:
    return LongDocumentFixture(
        shape=shape,
        sections={
            "decision": "The board approved Atlas launch on November 17.",
            "condition": "Approval is conditional on completing privacy review by October 30.",
            "perspective": "Maya Chen expects the review to finish by October 24.",
        },
        facts=(
            LongDocumentFact(
                fact_id="approval",
                meaning=(
                    "The board approved Atlas launch on November 17, conditional on completing "
                    "privacy review by October 30."
                ),
                required_section_keys=("decision", "condition"),
                required_fragments=("November 17", "privacy review", "October 30"),
                required_qualifiers=("conditional",),
            ),
            LongDocumentFact(
                fact_id="maya-expectation",
                meaning="Maya Chen expects the privacy review to finish by October 24.",
                required_section_keys=("perspective",),
                required_fragments=("privacy review", "October 24"),
                attributed_to="Maya Chen",
            ),
        ),
        changed_section_key="condition",
        removed_section_key="perspective",
        narrow_query_section_keys=("decision", "condition"),
    )


def test_all_eight_document_shapes_preserve_semantics_and_revision_locality() -> None:
    reports = []
    for shape in LongDocumentShape:
        fixture = _fixture(shape)
        observations = tuple(
            LongDocumentFactObservation(
                fact_id=fact.fact_id,
                meaning=fact.meaning,
                cited_section_keys=fact.required_section_keys,
            )
            for fact in fixture.facts
        )
        reports.append(
            evaluate_long_document_fixture(
                fixture,
                observations,
                changed_fact_ids=frozenset({"approval"}),
                retired_fact_ids=frozenset({"maya-expectation"}),
                retrieved_section_keys=("decision", "condition"),
            )
        )

    assert {item.shape for item in reports} == set(LongDocumentShape)
    assert all(item.passed for item in reports)


def test_cross_section_claim_requires_every_supporting_section() -> None:
    fixture = _fixture(LongDocumentShape.STRATEGY_PLAN)
    observations = (
        LongDocumentFactObservation(
            fact_id="approval",
            meaning=fixture.facts[0].meaning,
            cited_section_keys=("decision",),
        ),
        LongDocumentFactObservation(
            fact_id="maya-expectation",
            meaning=fixture.facts[1].meaning,
            cited_section_keys=("perspective",),
        ),
    )

    report = evaluate_long_document_fixture(
        fixture,
        observations,
        changed_fact_ids=frozenset({"approval"}),
        retired_fact_ids=frozenset({"maya-expectation"}),
        retrieved_section_keys=("decision", "condition"),
    )

    assert not report.citation_closure_passed
    assert not report.passed
