import pytest

from fyralis.foundation import ObjectId
from fyralis.objects.resolution import GroundingCandidate, exact_grounding_matches


@pytest.mark.parametrize(
    "text",
    [
        "the authorization defect and its correction",
        "It remains unknown whether production was exposed.",
        "Investigate its cause.",
    ],
)
def test_grammatical_reference_does_not_invent_object_identity(text):
    assert exact_grounding_matches(text, ()) == ()


@pytest.mark.parametrize(
    "text", ["he approved deployment", "she approved deployment", "the former approved deployment"]
)
def test_person_and_ambiguous_references_remain_unresolved(text):
    matches = exact_grounding_matches(text, ())
    assert len(matches) == 1 and not matches[0].object_ids


def test_grammatical_reference_does_not_suppress_named_person():
    candidate = GroundingCandidate(ObjectId("zoe"), ("Zoe Hart",), is_person=True)
    matches = exact_grounding_matches(
        "Zoe Hart reported a defect and its correction.", (candidate,)
    )
    assert len(matches) == 1 and matches[0].object_ids == (ObjectId("zoe"),)
