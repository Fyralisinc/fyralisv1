import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle, TenantId
from fyralis.objects import (
    BindingResolutionBasis,
    EvidenceObjectBinding,
    Mention,
    Resolution,
    ResolutionKind,
    normalize_alias,
)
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
        "It is blocked. Atlas needs review.",
        (GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),),
    )

    assert tuple((item.text, item.object_ids) for item in matches) == (
        ("It", ()),
        ("Atlas", (ObjectId("atlas"),)),
    )


def test_grounding_does_not_carry_object_identity_across_a_sentence_boundary() -> None:
    matches = exact_grounding_matches(
        "Atlas is blocked. Its owner needs review.",
        (GroundingCandidate(object_id=ObjectId("atlas"), names=("Atlas",)),),
    )

    assert tuple((item.text, item.object_ids) for item in matches) == (
        ("Atlas", (ObjectId("atlas"),)),
        ("Its", ()),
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


def test_historical_binding_json_defaults_to_explicit_legacy_basis() -> None:
    historical = {
        "binding_id": "binding-old",
        "tenant_id": "tenant-a",
        "evidence_id": "evidence-old",
        "mention": {"text": "Atlas", "start": 0, "end": 5},
        "resolution_kind": "resolved",
        "object_ids": ["object-atlas"],
        "resolver_version": "legacy-exact-v1",
        "binding_sequence": 1,
        "object_registry_version": 1,
        "supersedes_binding_id": None,
        "superseded_by_binding_id": None,
        "created_at": datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    }

    binding = EvidenceObjectBinding.model_validate_json(json.dumps(historical))

    assert binding.tenant_id == TenantId("tenant-a")
    assert binding.evidence_id == EvidenceId("evidence-old")
    assert binding.object_ids == (ObjectId("object-atlas"),)
    assert binding.resolution_basis == BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS
    assert binding.decision_reason_codes == ()
