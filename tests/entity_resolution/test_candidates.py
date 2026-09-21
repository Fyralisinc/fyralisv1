from datetime import UTC, datetime

from fyralis.entity_resolution import (
    CandidateGeneratorKind,
    CandidateHardConflictCode,
    ExtractionId,
    ExtractionMethod,
    MentionObservation,
    MentionObservationId,
    generate_candidates,
    generate_similarity_evidence,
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


def test_hybrid_similarity_adds_typed_lexical_and_fuzzy_candidates() -> None:
    snapshot = _snapshot(
        _item("repository", ObjectKind.SYSTEM, "Fyralis Backend"),
        _item("person", ObjectKind.PERSON, "Fyralis Backend"),
        _item("unrelated", ObjectKind.SYSTEM, "Payments Gateway"),
    )

    lexical = generate_similarity_evidence(
        _observation("backend fyralis", ObjectKind.SYSTEM),
        snapshot,
    )
    fuzzy = generate_similarity_evidence(
        _observation("Fyralis Backemd", ObjectKind.SYSTEM),
        snapshot,
    )

    assert tuple((item[0], item[1].generator_kind) for item in lexical) == (
        (ObjectId("repository"), CandidateGeneratorKind.TOKEN_LEXICAL),
    )
    assert tuple((item[0], item[1].generator_kind) for item in fuzzy) == (
        (ObjectId("repository"), CandidateGeneratorKind.FUZZY_STRING),
    )


def test_hybrid_fuzzy_matching_restrains_short_surfaces() -> None:
    evidence = generate_similarity_evidence(
        _observation("AI", ObjectKind.SYSTEM),
        _snapshot(_item("aid", ObjectKind.SYSTEM, "A1")),
    )

    assert evidence == ()


class _SemanticEmbeddingTransport:
    model_id = "semantic-test"
    model_digest = "c" * 64
    dimensions = 2

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors = []
        for text in texts:
            if "authentication owner" in text or "Maya Chen" in text:
                vectors.append((1.0, 0.0))
            else:
                vectors.append((0.0, 1.0))
        return tuple(vectors)


def test_embedding_similarity_recovers_nonlexical_candidate_with_stable_order() -> None:
    observation = _observation("service custodian", ObjectKind.PERSON)
    first = _snapshot(
        _item("unrelated", ObjectKind.PERSON, "Jordan Lee"),
        _item("maya", ObjectKind.PERSON, "Maya Chen"),
    )
    second = _snapshot(*reversed(first.objects))

    def evidence(snapshot: ObjectIdentitySnapshot) -> tuple[
        tuple[ObjectId, CandidateGeneratorKind, int, str], ...
    ]:
        generated = generate_similarity_evidence(
            observation,
            snapshot,
            current_evidence_content="The authentication owner is the service custodian.",
            embedding_transport=_SemanticEmbeddingTransport(),
        )
        return tuple(
            (
                object_id,
                item.generator_kind,
                item.raw_score_ppm,
                item.generator_version,
            )
            for object_id, item in generated
            if item.generator_kind == CandidateGeneratorKind.EMBEDDING_SIMILARITY
        )

    assert evidence(first) == evidence(second) == (
        (
            ObjectId("maya"),
            CandidateGeneratorKind.EMBEDDING_SIMILARITY,
            1_000_000,
            "hybrid-candidates-v3",
        ),
    )


def test_similarity_evidence_joins_candidate_union_without_authority() -> None:
    observation = _observation("Fyralis Backemd", ObjectKind.SYSTEM)
    snapshot = _snapshot(_item("repository", ObjectKind.SYSTEM, "Fyralis Backend"))
    supplemental = generate_similarity_evidence(observation, snapshot)

    candidates, conflicts = generate_candidates(
        observation,
        snapshot,
        generator_version="hybrid-candidates-v3",
        supplemental_generator_evidence=supplemental,
    )

    assert conflicts == ()
    assert tuple(item.object_id for item in candidates) == (ObjectId("repository"),)
    assert tuple(
        item.generator_kind for item in candidates[0].generator_evidence
    ) == (CandidateGeneratorKind.FUZZY_STRING,)
