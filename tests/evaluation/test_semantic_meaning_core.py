import json

from scripts.run_semantic_meaning_core import (
    FIXTURE,
    CoreResponse,
    mechanical_checks,
    prompt_for,
    strict_schema,
)


def test_frozen_fixture_covers_six_families_and_four_settings_without_gold_in_prompts():
    cases = [json.loads(line) for line in (FIXTURE / "cases.jsonl").read_text().splitlines()]
    assert len(cases) == 24
    assert len({case["family"] for case in cases}) == 6
    assert sum(case["split"] == "transfer" for case in cases) == 12
    for case in cases:
        prompt = prompt_for(case)
        assert "allowed_decisions" not in prompt
        assert "expected_owner" not in prompt
        assert "forbidden" not in prompt


def test_scorer_rejects_original_owner_and_duplicate_decisions_without_being_admission():
    assert mechanical_checks(
        {"expected_owner": "customer"}, {"assessment": {"owner_object_id": "vendor"}}
    ) == ["wrong_semantic_owner"]
    assert mechanical_checks(
        {"allowed_decisions": ["no_candidate"]}, {"decision": "learned_belief"}
    ) == ["unexpected_decision"]
    assert (
        mechanical_checks(
            {
                "allowed_decisions": ["learned_belief"],
                "expected_owner": "customer",
                "minimum_cases": 2,
            },
            {
                "decision": "learned_belief",
                "assessment": {
                    "owner_object_id": "customer",
                    "cases": [{"grounding": True}, {"grounding": True}],
                },
            },
        )
        == []
    )


def test_real_structured_schema_requires_explicit_semantic_fields():
    schema = strict_schema(CoreResponse)
    assessment = schema["$defs"]["LearningMeaningAssessment"]
    assert set(assessment["required"]) == set(assessment["properties"])
    assert {"comparison_unit", "cases", "contribution", "owner_object_id"} <= set(
        assessment["required"]
    )
    assert assessment["additionalProperties"] is False
