from pathlib import Path

from scripts.check_architecture import check_file, check_tree

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_SOURCE = ROOT / "tests" / "architecture" / "fixtures" / "fyralis"


def test_repository_has_no_dependency_violations() -> None:
    assert check_tree() == []


def test_positive_and_negative_architecture_fixtures() -> None:
    allowed = FIXTURE_SOURCE / "memory" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "evidence" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    violations = check_file(forbidden, FIXTURE_SOURCE)
    assert {item.message for item in violations} == {
        "evidence cannot import later/unapproved component memory",
        "cross-component import must use public package fyralis.memory",
    }
