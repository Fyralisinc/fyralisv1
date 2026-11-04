import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, ObjectId, RunHandle
from fyralis.objects import Mention, Resolution, ResolutionKind, normalize_alias
from fyralis.objects.resolution import GroundingCandidate, exact_grounding_matches


def test_alias_normalization_is_unicode_case_and_whitespace_stable() -> None:
    assert normalize_alias("  \uff21\uff34\uff2c\uff21\uff33\tProject ") == "atlas project"


def test_resolution_rejects_non_object_handles() -> None:
    with pytest.raises(ValidationError, match="only Object handles"):
        Resolution(
            mention=Mention(text="Atlas", start=0, end=5),
            kind=ResolutionKind.RESOLVED,
            object_handles=(RunHandle(kind=HandleKind.PROPOSITION, token="p1"),),
            explanation="invalid fixture",
        )


def test_grounding_treats_a_local_pronoun_as_grammar_not_a_new_identity() -> None:
    matches = exact_grounding_matches(
        "Atlas is blocked and it needs review.",
        (
            GroundingCandidate(
                object_id=ObjectId("atlas"),
                names=("Atlas", "Project Atlas"),
            ),
        ),
    )
    assert tuple((item.text, item.object_ids) for item in matches) == (
        ("Atlas", (ObjectId("atlas"),)),
    )


def test_grounding_rejects_a_reference_without_a_prior_local_name() -> None:
    matches = exact_grounding_matches(
        "She is blocked. Atlas needs review.",
        (GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),),
    )

    assert tuple((item.text, item.object_ids) for item in matches) == (
        ("She", ()),
        ("Atlas", (ObjectId("atlas"),)),
    )


def test_a_named_project_does_not_close_a_person_pronoun():
    matches = exact_grounding_matches(
        "Atlas exists; she approved it.",
        (GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),),
    )
    assert [m.text for m in matches if not m.object_ids] == ["she"]


def test_a_local_person_pronoun_grants_no_additional_identity():
    matches = exact_grounding_matches(
        "Maya Chen says she reviewed Atlas.",
        (
            GroundingCandidate(object_id=ObjectId("maya"), names=("Maya Chen",), is_person=True),
            GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),
        ),
    )
    assert [m.text for m in matches] == ["Maya Chen", "Atlas"]


def test_grounding_does_not_carry_object_identity_across_a_sentence_boundary() -> None:
    matches = exact_grounding_matches(
        "Atlas is blocked. Their owner needs review.",
        (GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),),
    )

    assert tuple((item.text, item.object_ids) for item in matches) == (
        ("Atlas", (ObjectId("atlas"),)),
        ("Their", ()),
    )


def test_grounding_never_treats_former_or_latter_as_locally_closed() -> None:
    matches = exact_grounding_matches(
        "Maya Chen and Ravi Shah reviewed Atlas; the former approved it.",
        (
            GroundingCandidate(object_id=ObjectId("maya"), names=("Maya Chen",)),
            GroundingCandidate(object_id=ObjectId("ravi"), names=("Ravi Shah",)),
            GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),
        ),
    )

    unresolved = tuple(item.text for item in matches if not item.object_ids)
    assert unresolved == ("former",)


def test_same_exact_name_preserves_ambiguity() -> None:
    matches = exact_grounding_matches(
        "Atlas changed.",
        (
            GroundingCandidate(object_id=ObjectId("one"), names=("Atlas",)),
            GroundingCandidate(object_id=ObjectId("two"), names=("Atlas",)),
        ),
    )
    assert len(matches) == 1
    assert matches[0].object_ids == (ObjectId("one"), ObjectId("two"))


def test_longest_exact_name_wins_over_a_contained_shorter_alias() -> None:
    matches = exact_grounding_matches(
        "Project Atlas changed.",
        (
            GroundingCandidate(object_id=ObjectId("project"), names=("Project Atlas",)),
            GroundingCandidate(object_id=ObjectId("short"), names=("Atlas",)),
        ),
    )
    assert len(matches) == 1
    assert matches[0].text == "Project Atlas"
    assert matches[0].object_ids == (ObjectId("project"),)
