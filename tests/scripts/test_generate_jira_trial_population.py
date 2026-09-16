import csv
import json
from pathlib import Path

from scripts.generate_jira_trial_population import PopulationProfileV1, generate_population


def _rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream))


def test_population_is_deterministic_separate_and_contains_no_user_fields(tmp_path: Path) -> None:
    profile = PopulationProfileV1(
        canary_issues_per_project=2,
        canary_comments_per_issue=2,
        load_issues_per_project=3,
        load_comments_per_issue=2,
        pagination_comment_count=5,
    )
    first = generate_population(tmp_path / "first", profile=profile)
    second = generate_population(tmp_path / "second", profile=profile)

    assert first == second
    assert first["schema_version"] == "jira-trial-population-manifest-v1"
    assert first["projects"] == [
        {"key": "ATL", "name": "Atlas Engineerings"},
        {"key": "OPS", "name": "Atlas Operations"},
    ]
    assert first["canary_issue_count"] == 4
    assert first["canary_comment_count"] == 8
    assert first["load_issue_count"] == 6
    assert first["load_comment_count"] == 18

    manifest = json.loads((tmp_path / "first" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == first
    assert all("content_sha256" in item for item in manifest["files"])

    for item in manifest["files"]:
        first_bytes = (tmp_path / "first" / item["name"]).read_bytes()
        second_bytes = (tmp_path / "second" / item["name"]).read_bytes()
        assert first_bytes == second_bytes
        rows = _rows(tmp_path / "first" / item["name"])
        header = rows[0]
        assert len(rows) == item["issue_count"] + 1
        assert header[:5] == ["Summary", "Description", "Work Type", "Labels", "Labels"]
        assert header.count("Comment Body") == item["maximum_comments_per_issue"]
        assert not ({"Assignee", "Reporter", "Email", "Created", "Updated"} & set(header))
        assert all(len(row) == len(header) for row in rows)


def test_population_exercises_long_unicode_multiline_and_comment_pagination(tmp_path: Path) -> None:
    profile = PopulationProfileV1(
        canary_issues_per_project=1,
        canary_comments_per_issue=1,
        load_issues_per_project=2,
        load_comments_per_issue=2,
        pagination_comment_count=101,
        long_description_characters=4_000,
    )

    manifest = generate_population(tmp_path, profile=profile)
    load = _rows(tmp_path / "jira-load-atl.csv")
    header, first_issue, second_issue = load

    assert manifest["load_comment_count"] == 206
    assert header.count("Comment Body") == 101
    assert "Atlas release readiness" in first_issue[0]
    assert "\n" in first_issue[1]
    assert "café" in first_issue[1]
    assert "✅" in first_issue[1]
    assert len(first_issue[1]) >= 4_000
    assert sum(bool(value) for value in first_issue[5:]) == 101
    assert sum(bool(value) for value in second_issue[5:]) == 2


def test_profile_rejects_a_pagination_case_not_larger_than_normal_comments() -> None:
    try:
        PopulationProfileV1(load_comments_per_issue=10, pagination_comment_count=10)
    except ValueError as error:
        assert "pagination_comment_count" in str(error)
    else:
        raise AssertionError("invalid pagination profile was accepted")
