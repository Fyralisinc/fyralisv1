from datetime import UTC, datetime

from fyralis.entity_resolution import (
    CandidateGeneratorKind,
    CandidateHardConflictCode,
    ExtractionId,
    ExtractionMethod,
    MentionObservation,
    MentionObservationId,
    generate_candidates,
)
from fyralis.foundation import EvidenceId, ObjectId, SourceInstanceId, TenantId
from fyralis.objects import (
    Mention,
    ObjectIdentityAliasSnapshot,
    ObjectIdentitySnapshot,
    ObjectIdentitySnapshotItem,
    ObjectIdentitySourceReferenceSnapshot,
    ObjectKind,
    SourceReferenceInput,
)

_NOW = datetime(2026, 9, 3, tzinfo=UTC)
_TENANT = TenantId("tenant-a")


def _observation(
    text: str,
    *kinds: ObjectKind,
    native_reference: SourceReferenceInput | None = None,
) -> MentionObservation:
    method = ExtractionMethod.SOURCE_NATIVE if native_reference else ExtractionMethod.GENERIC
    return MentionObservation(
        observation_id=MentionObservationId("observation-a"),
        extraction_id=ExtractionId("extraction-a"),
        tenant_id=_TENANT,
        evidence_id=EvidenceId("evidence-a"),
        ordinal=0,
        mention=Mention(text=text, start=0, end=len(text)),
        extraction_method=method,
        extractor_id="test-extractor",
        extractor_version="1",
        candidate_kinds=tuple(sorted(kinds, key=lambda item: item.value)),
        native_reference=native_reference,
        source_rule_id="native-rule" if native_reference else None,
        source_annotation_digest="a" * 64 if native_reference else None,
        source_profile_id="test-profile",
        source_profile_version=1,
        source_profile_digest="b" * 64,
        created_at=_NOW,
    )


def _item(
    object_id: str,
    kind: ObjectKind,
    name: str,
    *,
    aliases: tuple[tuple[str, str], ...] = (),
    source_reference: SourceReferenceInput | None = None,
) -> ObjectIdentitySnapshotItem:
    references: tuple[ObjectIdentitySourceReferenceSnapshot, ...] = ()
    if source_reference is not None:
        references = (
            ObjectIdentitySourceReferenceSnapshot(
                source_reference_id=f"ref-{object_id}",
                source_instance_id=source_reference.source_instance_id,
                namespace=source_reference.namespace,
                value=source_reference.value,
                created_registry_version=1,
            ),
        )
    return ObjectIdentitySnapshotItem(
        object_id=ObjectId(object_id),
        representative_object_id=ObjectId(object_id),
        kind=kind,
        canonical_name=name,
        created_registry_version=1,
        aliases=tuple(
            ObjectIdentityAliasSnapshot(
                alias_id=alias_id,
                value=value,
                created_registry_version=1,
            )
            for alias_id, value in aliases
        ),
        source_references=references,
    )


def _snapshot(*objects: ObjectIdentitySnapshotItem) -> ObjectIdentitySnapshot:
    return ObjectIdentitySnapshot(
        tenant_id=_TENANT,
        object_registry_version=4,
        binding_cutoff=2,
        object_scan_limit=256,
        object_scan_truncated=False,
        objects=objects,
    )


def test_exact_native_identifier_is_first_and_surfaces_display_conflict() -> None:
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("slack-acme"),
        namespace="user_id",
        value="U123",
    )
    candidates, conflicts = generate_candidates(
        _observation("<@U123|Maya Singh>", ObjectKind.PERSON, native_reference=reference),
        _snapshot(
            _item("maya-chen", ObjectKind.PERSON, "Maya Chen", source_reference=reference),
            _item("maya-singh", ObjectKind.PERSON, "Maya Singh"),
        ),
        top_k=1,
    )

    assert tuple(item.object_id for item in candidates) == (ObjectId("maya-chen"),)
    assert candidates[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.EXACT_SOURCE_REFERENCE
    )
    assert {item.code for item in conflicts} == {
        CandidateHardConflictCode.AUTHORITATIVE_IDENTIFIER_SURFACE_DISAGREEMENT
    }


def test_exact_name_and_alias_union_is_ambiguous_stable_and_bounded() -> None:
    observation = _observation("Atlas", ObjectKind.PROJECT)
    first = _item("project-z", ObjectKind.PROJECT, "Atlas")
    second = _item(
        "project-a",
        ObjectKind.PROJECT,
        "Atlas Platform",
        aliases=(("alias-atlas", "Atlas"),),
    )

    forward, _ = generate_candidates(observation, _snapshot(first, second), top_k=2)
    reverse, _ = generate_candidates(observation, _snapshot(second, first), top_k=2)

    assert forward == reverse
    assert tuple(item.object_id for item in forward) == (
        ObjectId("project-z"),
        ObjectId("project-a"),
    )
    assert forward[0].rank == 1
    assert forward[1].rank == 2


def test_typed_initial_and_abbreviation_generators_do_not_cross_object_kinds() -> None:
    objects = _snapshot(
        _item("maya", ObjectKind.PERSON, "Maya Chen"),
        _item("mosaic", ObjectKind.ORGANIZATION, "Mosaic Cloud"),
        _item("olivia", ObjectKind.PERSON, "Olivia Hart"),
    )

    initial, _ = generate_candidates(
        _observation("M. Chen", ObjectKind.PERSON),
        objects,
    )
    abbreviation, _ = generate_candidates(
        _observation("MC", ObjectKind.PERSON),
        objects,
    )

    assert tuple(item.object_id for item in initial) == (ObjectId("maya"),)
    assert initial[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.INITIAL_SURNAME
    )
    assert tuple(item.object_id for item in abbreviation) == (ObjectId("maya"),)
    assert abbreviation[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.INITIALS_ABBREVIATION
    )


def test_native_identifier_kind_conflict_cannot_become_a_candidate() -> None:
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("jira-acme"),
        namespace="issue_key",
        value="SEC-1",
    )
    candidates, conflicts = generate_candidates(
        _observation("SEC-1", ObjectKind.PERSON, native_reference=reference),
        _snapshot(_item("sec-project", ObjectKind.PROJECT, "SEC", source_reference=reference)),
    )

    assert candidates == ()
    assert tuple(item.code for item in conflicts) == (
        CandidateHardConflictCode.AUTHORITATIVE_IDENTIFIER_KIND_CONFLICT,
    )


def test_exact_ambiguity_beyond_top_k_is_explicitly_incomplete() -> None:
    candidates, conflicts = generate_candidates(
        _observation("Phoenix", ObjectKind.PROJECT),
        _snapshot(
            _item("phoenix-a", ObjectKind.PROJECT, "Phoenix"),
            _item("phoenix-b", ObjectKind.PROJECT, "Phoenix"),
        ),
        top_k=1,
    )

    assert len(candidates) == 1
    assert tuple(item.code for item in conflicts) == (
        CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED,
    )
