"""Bounded deterministic Retrieval programs generated from compiled query frames."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Annotated, Any, cast

from pydantic import Field, model_validator

from fyralis.foundation import Contract, RunHandle
from fyralis.retrieval.query import CompiledQueryFrame, ConstraintState, QueryHint, TimeConstraint

PROGRAM_VERSION = "retrieval-algebra-v3"
MAX_PROGRAMS_PER_NEED = 24


class CandidateDomain(StrEnum):
    EVIDENCE = "evidence"
    PROPOSITION = "proposition"


class RetrievalPathway(StrEnum):
    EXACT = "exact"
    LEXICAL = "lexical"
    VECTOR = "vector"
    OBJECT = "object"
    SOURCE = "source"
    ACTOR = "actor"
    TIME = "time"
    PROVENANCE = "provenance"
    LIFECYCLE = "lifecycle"
    REVISION = "revision"


class RelaxationLevel(StrEnum):
    ALL_ANCHORS = "all_anchors"
    PRIMARY_OBJECT = "primary_object"
    HARD_ONLY = "hard_only"
    STRUCTURAL = "structural"


class RetrievalProgram(Contract):
    program_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    need_id: Annotated[str, Field(pattern=r"^need-[1-4]$")]
    candidate_domain: CandidateDomain
    pathway: RetrievalPathway
    full_text: str | None = None
    descriptor_text: str | None = None
    exact_handles: tuple[RunHandle, ...] = ()
    hard_object_ids: tuple[str, ...] = ()
    hard_source_ids: tuple[str, ...] = ()
    hard_actor_locators: tuple[str, ...] = ()
    time_constraints: tuple[TimeConstraint, ...] = ()
    soft_object_ids: tuple[str, ...] = ()
    soft_source_ids: tuple[str, ...] = ()
    include_historical: bool = False
    input_state: ConstraintState = ConstraintState.ABSENT
    relaxation: RelaxationLevel
    program_version: str = PROGRAM_VERSION

    @model_validator(mode="after")
    def digest_matches_payload(self) -> RetrievalProgram:
        payload = self.model_dump(mode="json", exclude={"program_id"})
        if self.program_id != _digest(payload):
            raise ValueError("Retrieval program digest does not match its payload")
        if self.pathway in (RetrievalPathway.LEXICAL, RetrievalPathway.VECTOR):
            if self.full_text is None or not self.full_text.strip():
                raise ValueError("text Retrieval programs require the full information need")
        elif self.full_text is not None:
            raise ValueError("structural Retrieval programs cannot contain text")
        if self.descriptor_text is not None and self.pathway != RetrievalPathway.SOURCE:
            raise ValueError("source descriptor text belongs only to source programs")
        return self

    @property
    def short_circuits(self) -> bool:
        return self.input_state == ConstraintState.RESOLVED_EMPTY


class ProgramSet(Contract):
    need_id: Annotated[str, Field(pattern=r"^need-[1-4]$")]
    frame_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    programs: Annotated[tuple[RetrievalProgram, ...], Field(max_length=MAX_PROGRAMS_PER_NEED)]
    capped: bool = False

    @model_validator(mode="after")
    def unique_programs(self) -> ProgramSet:
        ids = tuple(item.program_id for item in self.programs)
        if len(ids) != len(set(ids)):
            raise ValueError("Retrieval programs must be unique")
        if any(item.need_id != self.need_id for item in self.programs):
            raise ValueError("Retrieval program need IDs must match their set")
        return self


def build_program(**spec: object) -> RetrievalProgram:
    """Build one digest-bound trusted program from deterministic internal inputs."""

    typed_spec = cast(Any, {"program_version": PROGRAM_VERSION, **spec})
    draft = RetrievalProgram.model_construct(program_id="0" * 64, **typed_spec)
    payload = draft.model_dump(mode="json", exclude={"program_id"})
    return RetrievalProgram(**typed_spec, program_id=_digest(payload))


def generate_programs(
    frame: CompiledQueryFrame,
    *,
    vector_available: bool,
) -> ProgramSet:
    """Generate a stable precision-to-recall program lattice, capped before execution."""

    specs: list[dict[str, object]] = []
    include_historical = QueryHint.HISTORY in frame.hints
    common: dict[str, object] = {
        "need_id": frame.need_id,
        "hard_object_ids": frame.hard_object_ids,
        "hard_source_ids": frame.hard_source_ids,
        "hard_actor_locators": frame.hard_actor_locators,
        "time_constraints": frame.time_constraints,
        "include_historical": include_historical,
        "input_state": (
            ConstraintState.RESOLVED_NONEMPTY
            if (
                frame.hard_object_ids
                or frame.hard_source_ids
                or frame.hard_actor_locators
                or frame.time_constraints
            )
            else ConstraintState.ABSENT
        ),
        "program_version": PROGRAM_VERSION,
    }
    relaxation = (
        (
            RelaxationLevel.ALL_ANCHORS,
            frame.soft_object_ids,
            frame.soft_source_ids,
        ),
        (
            RelaxationLevel.PRIMARY_OBJECT,
            frame.soft_object_ids[:1],
            (),
        ),
        (RelaxationLevel.HARD_ONLY, (), ()),
    )
    text_paths = [RetrievalPathway.LEXICAL]
    if vector_available:
        text_paths.append(RetrievalPathway.VECTOR)
    seen_relaxations: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    for level, soft_objects, soft_sources in relaxation:
        filter_key = (soft_objects, soft_sources)
        if filter_key in seen_relaxations:
            continue
        seen_relaxations.add(filter_key)
        for pathway in text_paths:
            for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
                specs.append(
                    {
                        **common,
                        "candidate_domain": domain,
                        "pathway": pathway,
                        "full_text": frame.full_text,
                        "soft_object_ids": soft_objects,
                        "soft_source_ids": soft_sources,
                        "relaxation": level,
                    }
                )

    exact_by_domain = (
        (CandidateDomain.EVIDENCE, frame.explicit_evidence_handles),
        (CandidateDomain.PROPOSITION, frame.explicit_proposition_handles),
    )
    for domain, handles in exact_by_domain:
        if handles or frame.constraint_state == ConstraintState.RESOLVED_EMPTY:
            specs.append(
                {
                    **common,
                    "candidate_domain": domain,
                    "pathway": RetrievalPathway.EXACT,
                    "exact_handles": handles,
                    "input_state": (
                        ConstraintState.RESOLVED_NONEMPTY
                        if handles
                        else ConstraintState.RESOLVED_EMPTY
                    ),
                    "relaxation": RelaxationLevel.STRUCTURAL,
                }
            )

    structural = (
        (
            bool(frame.hard_object_ids),
            RetrievalPathway.OBJECT,
            (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION),
        ),
        (
            bool(frame.hard_source_ids),
            RetrievalPathway.SOURCE,
            (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION),
        ),
        (bool(frame.hard_actor_locators), RetrievalPathway.ACTOR, (CandidateDomain.EVIDENCE,)),
        (
            bool(frame.time_constraints),
            RetrievalPathway.TIME,
            (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION),
        ),
        (
            QueryHint.PROVENANCE in frame.hints
            and not (frame.explicit_evidence_handles or frame.explicit_proposition_handles),
            RetrievalPathway.PROVENANCE,
            (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION),
        ),
        (
            QueryHint.HISTORY in frame.hints or QueryHint.CURRENT in frame.hints,
            # An explicit Proposition gets its own bounded lifecycle traversal below.
            RetrievalPathway.LIFECYCLE,
            (CandidateDomain.PROPOSITION,),
        ),
        (
            QueryHint.REVISION in frame.hints,
            RetrievalPathway.REVISION,
            (CandidateDomain.EVIDENCE,),
        ),
    )
    for enabled, pathway, domains in structural:
        if pathway == RetrievalPathway.LIFECYCLE and frame.explicit_proposition_handles:
            enabled = False
        if pathway == RetrievalPathway.REVISION and frame.explicit_evidence_handles:
            enabled = False
        if not enabled:
            continue
        for domain in domains:
            specs.append(
                {
                    **common,
                    "candidate_domain": domain,
                    "pathway": pathway,
                    "soft_object_ids": (),
                    "soft_source_ids": (),
                    "relaxation": RelaxationLevel.STRUCTURAL,
                }
            )

    if QueryHint.PROVENANCE in frame.hints:
        provenance_traversals = (
            (CandidateDomain.EVIDENCE, frame.explicit_proposition_handles),
            (CandidateDomain.PROPOSITION, frame.explicit_evidence_handles),
        )
        for domain, handles in provenance_traversals:
            if not handles:
                continue
            specs.append(
                {
                    **common,
                    "candidate_domain": domain,
                    "pathway": RetrievalPathway.PROVENANCE,
                    "exact_handles": handles,
                    "soft_object_ids": (),
                    "soft_source_ids": (),
                    "relaxation": RelaxationLevel.STRUCTURAL,
                }
            )

    if frame.explicit_proposition_handles and (
        QueryHint.HISTORY in frame.hints or QueryHint.CURRENT in frame.hints
    ):
        specs.append(
            {
                **common,
                "candidate_domain": CandidateDomain.PROPOSITION,
                "pathway": RetrievalPathway.LIFECYCLE,
                "exact_handles": frame.explicit_proposition_handles,
                "soft_object_ids": (),
                "soft_source_ids": (),
                "relaxation": RelaxationLevel.STRUCTURAL,
            }
        )

    if frame.explicit_evidence_handles and QueryHint.REVISION in frame.hints:
        specs.append(
            {
                **common,
                "candidate_domain": CandidateDomain.EVIDENCE,
                "pathway": RetrievalPathway.REVISION,
                "exact_handles": frame.explicit_evidence_handles,
                "soft_object_ids": (),
                "soft_source_ids": (),
                "relaxation": RelaxationLevel.STRUCTURAL,
            }
        )

    if QueryHint.AUTHORITY in frame.hints:
        for domain in (CandidateDomain.EVIDENCE, CandidateDomain.PROPOSITION):
            specs.append(
                {
                    **common,
                    "candidate_domain": domain,
                    "pathway": RetrievalPathway.SOURCE,
                    "descriptor_text": "authoritative",
                    "soft_object_ids": (),
                    "soft_source_ids": (),
                    "relaxation": RelaxationLevel.STRUCTURAL,
                }
            )

    unique: dict[str, RetrievalProgram] = {}
    for spec in specs:
        program = build_program(**spec)
        unique.setdefault(program.program_id, program)
    required = sorted(
        (program for program in unique.values() if _is_required(program)),
        key=_program_priority,
    )
    if len(required) > MAX_PROGRAMS_PER_NEED:
        raise ValueError("required Retrieval programs exceed the per-need execution cap")
    optional = sorted(
        (program for program in unique.values() if not _is_required(program)),
        key=_program_priority,
    )
    available_optional = MAX_PROGRAMS_PER_NEED - len(required)
    selected = tuple((*required, *optional[:available_optional]))
    capped = len(unique) > len(selected)
    return ProgramSet(
        need_id=frame.need_id,
        frame_digest=frame.frame_digest,
        programs=selected,
        capped=capped,
    )


def plan_digest(program_sets: tuple[ProgramSet, ...]) -> str:
    return _digest([item.model_dump(mode="json") for item in program_sets])


def _is_required(program: RetrievalProgram) -> bool:
    return (
        program.pathway == RetrievalPathway.EXACT
        or program.relaxation == RelaxationLevel.STRUCTURAL
        or (
            program.pathway in (RetrievalPathway.LEXICAL, RetrievalPathway.VECTOR)
            and not program.soft_object_ids
            and not program.soft_source_ids
        )
    )


def _program_priority(program: RetrievalProgram) -> tuple[int, int, int, str]:
    pathway_priority = {
        RetrievalPathway.EXACT: 0,
        RetrievalPathway.PROVENANCE: 1,
        RetrievalPathway.LIFECYCLE: 2,
        RetrievalPathway.REVISION: 3,
        RetrievalPathway.OBJECT: 4,
        RetrievalPathway.SOURCE: 5,
        RetrievalPathway.ACTOR: 6,
        RetrievalPathway.TIME: 7,
        RetrievalPathway.LEXICAL: 8,
        RetrievalPathway.VECTOR: 9,
    }
    relaxation_priority = {
        RelaxationLevel.STRUCTURAL: 0,
        RelaxationLevel.HARD_ONLY: 1,
        RelaxationLevel.PRIMARY_OBJECT: 2,
        RelaxationLevel.ALL_ANCHORS: 3,
    }
    domain_priority = {
        CandidateDomain.EVIDENCE: 0,
        CandidateDomain.PROPOSITION: 1,
    }
    return (
        relaxation_priority[program.relaxation],
        pathway_priority[program.pathway],
        domain_priority[program.candidate_domain],
        program.program_id,
    )


def _jsonable(value: object) -> object:
    if isinstance(value, Contract):
        return value.model_dump(mode="json")
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    return value


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            _jsonable(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
