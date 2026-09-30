from datetime import UTC, datetime

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.retrieval import BootstrapMode, SearchAnchorSet
from fyralis.retrieval.query import (
    ActorLexiconEntry,
    ConstraintState,
    ObjectLexiconEntry,
    QueryHint,
    SourceLexiconEntry,
    TimeRole,
    compile_questions,
)

FROZEN = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def test_compiler_preserves_full_text_and_is_byte_stable() -> None:
    anchors = SearchAnchorSet(mode=BootstrapMode.ANSWER)
    question = "  What changed for Atlas?  "

    first = compile_questions((question,), anchors, frozen_at=FROZEN)[0]
    second = compile_questions((question,), anchors, frozen_at=FROZEN)[0]

    assert first.full_text == question
    assert first == second
    assert first.frame_digest == second.frame_digest


def test_only_named_objects_are_soft_without_explicit_scope() -> None:
    atlas = _handle(HandleKind.OBJECT, "atlas")
    nebula = _handle(HandleKind.OBJECT, "nebula")
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        object_handles=(atlas, nebula),
        shown_handles=(atlas, nebula),
    )

    frame = compile_questions(
        ("What is the Atlas launch status?",),
        anchors,
        frozen_at=FROZEN,
        objects=(
            ObjectLexiconEntry("object-atlas", atlas, ("Atlas", "Project Atlas")),
            ObjectLexiconEntry("object-nebula", nebula, ("Nebula",)),
        ),
    )[0]

    assert frame.hard_object_ids == ()
    assert frame.soft_object_ids == ("object-atlas",)
    assert frame.constraint_state == ConstraintState.ABSENT


def test_ambiguous_object_never_guesses() -> None:
    first = _handle(HandleKind.OBJECT, "apollo-one")
    second = _handle(HandleKind.OBJECT, "apollo-two")
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        object_handles=(first, second),
        shown_handles=(first, second),
    )

    frame = compile_questions(
        ("What is Apollo's status?",),
        anchors,
        frozen_at=FROZEN,
        objects=(
            ObjectLexiconEntry("apollo-one", first, ("Apollo",)),
            ObjectLexiconEntry("apollo-two", second, ("Apollo",)),
        ),
    )[0]

    assert frame.hard_object_ids == ()
    assert frame.constraint_state == ConstraintState.AMBIGUOUS
    assert frame.unresolved == ("ambiguous_object:apollo",)
    assert frame.soft_object_ids == ()


def test_object_matching_prefers_the_longest_non_overlapping_name() -> None:
    atlas = _handle(HandleKind.OBJECT, "atlas")
    atlas_program = _handle(HandleKind.OBJECT, "atlas-program")
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        object_handles=(atlas, atlas_program),
        shown_handles=(atlas, atlas_program),
    )

    frame = compile_questions(
        ("What changed for Atlas Program?",),
        anchors,
        frozen_at=FROZEN,
        objects=(
            ObjectLexiconEntry("atlas", atlas, ("Atlas",)),
            ObjectLexiconEntry("atlas-program", atlas_program, ("Atlas Program",)),
        ),
    )[0]

    assert frame.hard_object_ids == ()
    assert frame.soft_object_ids == ("atlas-program",)


def test_only_issued_handle_literals_bind() -> None:
    issued = _handle(HandleKind.EVIDENCE, "issued")
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        shown_evidence_handles=(issued,),
        shown_handles=(issued,),
    )

    frame = compile_questions(
        ("Compare evidence:issued with evidence:not-issued",),
        anchors,
        frozen_at=FROZEN,
    )[0]

    assert frame.explicit_evidence_handles == (issued,)
    assert frame.unresolved == ("unissued_handle:evidence:not-issued",)


def test_time_source_actor_and_hints_compile_without_model_interpretation() -> None:
    source = _handle(HandleKind.SOURCE_INSTANCE, "roadmap")
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        source_handles=(source,),
        shown_handles=(source,),
    )

    frame = compile_questions(
        (
            "According to roadmap, what did alice@example.com publish after 2026-08-01 "
            "and what changed?",
        ),
        anchors,
        frozen_at=FROZEN,
        sources=(SourceLexiconEntry("roadmap", source, "official roadmap"),),
        actors=(ActorLexiconEntry("alice@example.com"),),
    )[0]

    assert frame.hard_source_ids == ("roadmap",)
    assert frame.hard_actor_locators == ("alice@example.com",)
    assert frame.time_constraints[0].role == TimeRole.SOURCE_CREATED
    assert frame.time_constraints[0].start == datetime(2026, 8, 1, tzinfo=UTC)
    assert QueryHint.SOURCE_ACTOR in frame.hints
    assert QueryHint.HISTORY in frame.hints
    assert QueryHint.REVISION in frame.hints


def test_source_descriptor_text_binds_an_opaque_source_id() -> None:
    source = _handle(HandleKind.SOURCE_INSTANCE, "opaque-source")
    frame = compile_questions(
        ("According to Slack, what changed?",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
        sources=(
            SourceLexiconEntry(
                "opaque-source-42",
                source,
                "Slack official workspace messages",
                ("Slack",),
            ),
        ),
    )[0]

    assert frame.hard_source_ids == ("opaque-source-42",)


def test_bare_business_date_is_not_misclassified_as_evidence_time() -> None:
    frame = compile_questions(
        ("What is the planned launch date on 2026-09-01?",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
    )[0]

    assert frame.time_constraints == ()
    assert frame.unresolved == ("semantic_or_event_time_not_hard_filtered",)
    assert frame.full_text == "What is the planned launch date on 2026-09-01?"


@pytest.mark.parametrize(
    "question",
    (
        "What is the modified launch date 2026-09-01?",
        "What revenue was recorded for 2026-09-01?",
        "What data was stored for the 2026-09-01 forecast?",
    ),
)
def test_business_language_near_a_date_does_not_imply_evidence_time(question: str) -> None:
    frame = compile_questions(
        (question,),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
    )[0]

    assert frame.time_constraints == ()
    assert frame.unresolved == ("semantic_or_event_time_not_hard_filtered",)


@pytest.mark.parametrize(
    ("question", "role"),
    (
        ("What was source modified at 2026-09-01?", TimeRole.SOURCE_UPDATED),
        ("What Evidence was recorded at 2026-09-01?", TimeRole.RECORDED),
        ("What source was published at 2026-09-01?", TimeRole.SOURCE_CREATED),
    ),
)
def test_explicit_evidence_time_phrases_still_hard_bind(
    question: str,
    role: TimeRole,
) -> None:
    frame = compile_questions(
        (question,),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
    )[0]

    assert len(frame.time_constraints) == 1
    assert frame.time_constraints[0].role == role
    assert frame.unresolved == ()


def test_relative_time_anchors_only_to_frozen_snapshot() -> None:
    frame = compile_questions(
        ("What arrived in the last 7 days?",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
    )[0]

    interval = frame.time_constraints[0]
    assert interval.role == TimeRole.ANY_EVIDENCE_TIME
    assert interval.start == datetime(2026, 8, 3, 12, 0, tzinfo=UTC)
    assert interval.end == FROZEN


@pytest.mark.parametrize(
    "question",
    (
        "Compare Project Alder and Project Birch approval durations.",
        "Compare Project Alder and Birch approval durations.",
        "Compare Projects Alder, Birch and Cedar approval durations.",
        "Compare other projects with Project Alder approval durations.",
    ),
)
def test_partial_name_recognition_never_creates_exhaustive_scope(question: str) -> None:
    frame = compile_questions(
        (question,),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=FROZEN,
        objects=tuple(
            ObjectLexiconEntry(name, _handle(HandleKind.OBJECT, name), ("Project " + name,))
            for name in ("Alder", "Birch", "Cedar")
        ),
    )[0]
    assert frame.hard_object_ids == ()
    assert frame.full_text == question


def test_explicit_scope_is_not_widened_by_natural_language_names() -> None:
    alder = _handle(HandleKind.OBJECT, "alder")
    birch = _handle(HandleKind.OBJECT, "birch")
    frame = compile_questions(
        ("Compare Project Birch using object:alder",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER, shown_handles=(alder,)),
        frozen_at=FROZEN,
        objects=(
            ObjectLexiconEntry("alder", alder, ("Project Alder",)),
            ObjectLexiconEntry("birch", birch, ("Project Birch",)),
        ),
        trusted_hard_object_ids=("cedar",),
    )[0]
    assert frame.hard_object_ids == ("alder", "cedar")
    assert frame.soft_object_ids == ("birch",)
    assert frame.constraint_state == ConstraintState.RESOLVED_NONEMPTY


@pytest.mark.parametrize("catalog_size", [0, 1, 20, 100])
@pytest.mark.parametrize("question", ["What changed for Atlas?", "What changed recently?"])
def test_unrelated_visible_objects_do_not_change_query_programs(catalog_size, question):
    from fyralis.retrieval.algebra import generate_programs

    target = ObjectLexiconEntry("atlas", _handle(HandleKind.OBJECT, "atlas"), ("Atlas",))
    unrelated = tuple(
        ObjectLexiconEntry(
            str(i), _handle(HandleKind.OBJECT, f"other-{i}"), (f"Other company {i}",)
        )
        for i in range(catalog_size)
    )

    def frame(objects):
        handles = tuple(item.handle for item in objects)
        return compile_questions(
            (question,),
            SearchAnchorSet(
                mode=BootstrapMode.ANSWER,
                object_handles=handles,
                shown_handles=handles,
            ),
            frozen_at=FROZEN,
            objects=objects,
        )[0]

    original, expanded = frame((target,)), frame((target, *unrelated))
    assert original == expanded
    assert generate_programs(original, vector_available=False) == generate_programs(
        expanded, vector_available=False
    )


def test_frozen_v7_keeps_its_original_anchor_and_receipt_contract():
    atlas = ObjectLexiconEntry("atlas", _handle(HandleKind.OBJECT, "atlas"), ("Atlas",))
    other = ObjectLexiconEntry("other", _handle(HandleKind.OBJECT, "other"), ("Other",))
    anchors = SearchAnchorSet(
        mode=BootstrapMode.ANSWER,
        object_handles=(atlas.handle, other.handle),
        shown_handles=(atlas.handle, other.handle),
    )
    old = compile_questions(
        ("Atlas status",),
        anchors,
        frozen_at=FROZEN,
        objects=(atlas, other),
        compiler_version="deterministic-query-v7",
    )[0]
    new = compile_questions(("Atlas status",), anchors, frozen_at=FROZEN, objects=(atlas, other))[0]
    assert old.soft_object_ids == ("atlas", "other")
    assert new.soft_object_ids == ("atlas",)
    assert old.compiler_version == "deterministic-query-v7"
    assert new.compiler_version == "deterministic-query-v8"
    assert old.frame_digest != new.frame_digest
    with pytest.raises(ValueError, match="compiler version is unavailable"):
        compile_questions(("Atlas",), anchors, frozen_at=FROZEN, compiler_version="unknown")
