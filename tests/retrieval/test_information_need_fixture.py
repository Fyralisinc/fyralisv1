import json
from pathlib import Path


def test_information_need_fixture_is_reviewable_and_bounded() -> None:
    fixture = Path(__file__).parent / "fixtures" / "information_needs_v1.json"
    payload = json.loads(fixture.read_text())

    assert payload["fixture_version"] == "retrieval-needs-v1"
    assert 20 <= len(payload["cases"]) <= 30
    ids = [item["id"] for item in payload["cases"]]
    assert len(ids) == len(set(ids))
    for case in payload["cases"]:
        assert 1 <= len(case["questions"]) <= 4
        assert "lexical" in case["required_pathways"]
        assert set(case) == {
            "id",
            "questions",
            "required_pathways",
            "hard",
            "soft",
            "gold_concepts",
            "hidden_distractors",
            "coverage",
        }
