"""Evaluation gold stays out of Ask; incomplete or foreign assessments fail closed."""

from copy import deepcopy

import pytest

from scripts.qualify_ask_completeness import (
    ask_payload,
    assessment_template,
    digest,
    summarize_assessment,
    validate_benchmark,
)


def fixture():
    records = [{"key": "source", "content": "Tags were reported; general policy was open."}]
    states = [{"statement": records[0]["content"]}]
    benchmark = {
        "alpen_records_sha256": digest(records),
        "alpen_state_sha256": digest(states),
        "synthetic_fixtures": [],
        "facts": {
            "pinning": {
                "fixture": "alpen",
                "meaning": "Keep the narrower reported tag practice.",
                "why_material": "Open policy does not erase the known practice.",
                "witnesses": [{"record_key": "source", "quote": "Tags were reported"}],
            }
        },
        "questions": [
            {
                "id": "overview",
                "fixture": "alpen",
                "question": "What is established?",
                "repetitions": 1,
                "max_words": 3,
                "critical": ["pinning"],
                "details": [],
            }
        ],
    }
    answers = [
        {
            "sample_id": "overview-1",
            "question_id": "overview",
            "status": "completed",
            "text": records[0]["content"],
        }
    ]
    return benchmark, [{"key": "alpen", "records": records, "states": states}], answers


def test_source_grounded_criteria_are_not_product_input():
    benchmark, fixtures, _ = fixture()
    validate_benchmark(benchmark, fixtures)
    assert ask_payload(benchmark["questions"][0], "request") == {
        "request_id": "request",
        "question": "What is established?",
        "mode": "quick_answer",
    }
    invalid = deepcopy(benchmark)
    invalid["facts"]["pinning"]["witnesses"][0]["quote"] = "Foreign source text"
    with pytest.raises(AssertionError, match="Foreign source witness"):
        validate_benchmark(invalid, fixtures)


def test_unassessed_or_missing_meaning_cannot_pass_despite_completed_short_answer():
    benchmark, _, answers = fixture()
    assessment = assessment_template(benchmark, answers)
    assert not summarize_assessment(benchmark, answers, assessment)["critical_completeness_passed"]
    assessment["samples"][0]["facts"][0].update(
        status="omitted", explanation="The reported practice was omitted."
    )
    assert not summarize_assessment(benchmark, answers, assessment)["critical_completeness_passed"]
    assessment["samples"][0]["facts"][0].update(
        status="retained", answer_quote="Tags were reported", explanation="Narrow report retained."
    )
    assessment["samples"][0]["unsupported_reviewed"] = True
    result = summarize_assessment(benchmark, answers, assessment)
    assert result["critical_completeness_passed"] and result["supported_accuracy_passed"]
    assert not result["length_passed"], "Length and material completeness are separate"


@pytest.mark.parametrize("tamper", ["rubric", "answer", "quote"])
def test_foreign_assessment_evidence_is_rejected(tamper):
    benchmark, _, answers = fixture()
    assessment = assessment_template(benchmark, answers)
    review = assessment["samples"][0]
    review["facts"][0].update(
        status="retained", answer_quote="Tags were reported", explanation="Recorded practice."
    )
    if tamper == "rubric":
        assessment["benchmark_sha256"] = "foreign"
    elif tamper == "answer":
        review["answer_sha256"] = "foreign"
    else:
        review["facts"][0]["answer_quote"] = "Not in the answer"
    with pytest.raises(AssertionError):
        summarize_assessment(benchmark, answers, assessment)
