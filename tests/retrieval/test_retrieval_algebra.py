from datetime import UTC, datetime

from fyralis.foundation import HandleKind, RunHandle
from fyralis.retrieval import BootstrapMode, SearchAnchorSet
from fyralis.retrieval.algebra import (
    MAX_PROGRAMS_PER_NEED,
    CandidateDomain,
    RelaxationLevel,
    RetrievalPathway,
    generate_programs,
)
from fyralis.retrieval.query import (
    ActorLexiconEntry,
    ObjectLexiconEntry,
    SourceLexiconEntry,
    compile_questions,
)


def _frame(question: str = "What is Atlas status?"):
    handle = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    return compile_questions(
        (question,),
        SearchAnchorSet(
            mode=BootstrapMode.ANSWER,
            object_handles=(handle,),
            shown_handles=(handle,),
        ),
        frozen_at=datetime(2026, 8, 10, tzinfo=UTC),
        objects=(ObjectLexiconEntry("atlas", handle, ("Atlas",)),),
    )[0]


def test_lexical_baselines_are_always_present_and_vector_is_conditional() -> None:
    without_vector = generate_programs(_frame(), vector_available=False)
    with_vector = generate_programs(_frame(), vector_available=True)

    hard_lexical = {
        item.candidate_domain
        for item in without_vector.programs
        if item.pathway == RetrievalPathway.LEXICAL
        and not item.soft_object_ids
        and not item.soft_source_ids
    }
    assert hard_lexical == {CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION}
    assert all(item.pathway != RetrievalPathway.VECTOR for item in without_vector.programs)
    assert any(item.pathway == RetrievalPathway.VECTOR for item in with_vector.programs)


def test_hard_constraints_survive_every_relaxation_and_programs_are_bounded() -> None:
    programs = generate_programs(
        _frame("What evidence changed for object:atlas after 2026-08-01 according to the source?"),
        vector_available=True,
    )

    assert len(programs.programs) <= MAX_PROGRAMS_PER_NEED
    assert len({item.program_id for item in programs.programs}) == len(programs.programs)
    assert all(item.hard_object_ids == ("atlas",) for item in programs.programs)


def test_unissued_exact_handle_short_circuits_only_exact_programs() -> None:
    frame = compile_questions(
        ("Explain evidence:not-issued",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=datetime(2026, 8, 10, tzinfo=UTC),
    )[0]
    programs = generate_programs(frame, vector_available=False)

    exact = tuple(item for item in programs.programs if item.pathway == RetrievalPathway.EXACT)
    lexical = tuple(item for item in programs.programs if item.pathway == RetrievalPathway.LEXICAL)
    assert exact and all(item.short_circuits for item in exact)
    assert lexical and all(not item.short_circuits for item in lexical)


def test_program_cap_preserves_exact_structural_and_hard_text_programs() -> None:
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    source_handle = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="status-v1")
    evidence_handle = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-1")
    proposition_handle = RunHandle(kind=HandleKind.PROPOSITION, token="proposition-1")
    shown = (object_handle, source_handle, evidence_handle, proposition_handle)
    frame = compile_questions(
        (
            "official Atlas evidence:evidence-1 proposition:proposition-1 "
            "source_instance:status-v1 according to person@example.com changed history "
            "after 2026-08-01 because evidence is authoritative",
        ),
        SearchAnchorSet(
            mode=BootstrapMode.ANSWER,
            object_handles=(object_handle,),
            source_handles=(source_handle,),
            shown_evidence_handles=(evidence_handle,),
            current_proposition_handles=(proposition_handle,),
            shown_handles=shown,
        ),
        frozen_at=datetime(2026, 8, 10, tzinfo=UTC),
        objects=(ObjectLexiconEntry("atlas", object_handle, ("Atlas",)),),
        sources=(SourceLexiconEntry("status", source_handle, "official status"),),
        actors=(ActorLexiconEntry("person@example.com"),),
    )[0]

    first = generate_programs(frame, vector_available=True)
    second = generate_programs(frame, vector_available=True)
    required = tuple(
        item
        for item in first.programs
        if item.pathway == RetrievalPathway.EXACT
        or item.relaxation == RelaxationLevel.STRUCTURAL
        or (not item.soft_object_ids and not item.soft_source_ids)
    )

    assert first == second
    assert len(first.programs) <= MAX_PROGRAMS_PER_NEED
    assert first.programs[0].pathway == RetrievalPathway.EXACT
    assert {
        item.candidate_domain for item in first.programs if item.pathway == RetrievalPathway.EXACT
    } == {
        CandidateDomain.EVIDENCE,
        CandidateDomain.PROPOSITION,
    }
    assert {
        (item.pathway, item.candidate_domain)
        for item in first.programs
        if item.pathway in (RetrievalPathway.LEXICAL, RetrievalPathway.VECTOR)
        and not item.soft_object_ids
        and not item.soft_source_ids
    } == {
        (RetrievalPathway.LEXICAL, CandidateDomain.EVIDENCE),
        (RetrievalPathway.LEXICAL, CandidateDomain.PROPOSITION),
        (RetrievalPathway.VECTOR, CandidateDomain.EVIDENCE),
        (RetrievalPathway.VECTOR, CandidateDomain.PROPOSITION),
    }
    assert required
