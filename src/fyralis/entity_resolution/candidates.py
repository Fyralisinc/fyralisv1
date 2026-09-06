from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from fyralis.entity_resolution.api import (
    CandidateSetWriter,
    ExtractionReader,
    IdentityConstraintReader,
    IdentityDependencyWriter,
)
from fyralis.entity_resolution.errors import (
    CandidateSetCommandConflict,
    EvidenceNotAccessible,
)
from fyralis.entity_resolution.types import (
    CandidateEvidence,
    CandidateFilterKind,
    CandidateGeneratorEvidence,
    CandidateGeneratorKind,
    CandidateHardConflict,
    CandidateHardConflictCode,
    CandidateSet,
    GenerateCandidatesRequest,
    IdentityConstraint,
    IdentityConstraintKind,
    MentionObservation,
    RecordCandidateSetRequest,
)
from fyralis.objects import (
    ObjectIdentitySnapshot,
    ObjectIdentitySnapshotItem,
    ObjectIdentitySnapshotReader,
    normalize_alias,
)

_GENERATOR_VERSION = "bounded-lexical-v1"
_NORMALIZER_VERSION = "objects-normalize-alias-v1"
_GENERATOR_SCORES = {
    CandidateGeneratorKind.EXACT_SOURCE_REFERENCE: 1_000_000,
    CandidateGeneratorKind.EXACT_CANONICAL_NAME: 950_000,
    CandidateGeneratorKind.EXACT_APPROVED_ALIAS: 925_000,
    CandidateGeneratorKind.INITIAL_SURNAME: 700_000,
    CandidateGeneratorKind.INITIALS_ABBREVIATION: 650_000,
    CandidateGeneratorKind.REVIEWER_MUST_LINK: 1_000_000,
}
_EXACT_GENERATORS = frozenset(
    {
        CandidateGeneratorKind.EXACT_SOURCE_REFERENCE,
        CandidateGeneratorKind.EXACT_CANONICAL_NAME,
        CandidateGeneratorKind.EXACT_APPROVED_ALIAS,
    }
)
_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_SLACK_DISPLAY = re.compile(r"^<@[^>|]+\|(?P<label>[^>]+)>$")


@dataclass(frozen=True)
class _GeneratedMatch:
    item: ObjectIdentitySnapshotItem
    generator: CandidateGeneratorEvidence


class CandidateGenerationService:
    """Builds and stores one bounded, noncanonical candidate snapshot."""

    def __init__(
        self,
        extraction_reader: ExtractionReader,
        identity_reader: ObjectIdentitySnapshotReader,
        candidate_writer: CandidateSetWriter,
        *,
        generator_version: str = _GENERATOR_VERSION,
        constraint_reader: IdentityConstraintReader | None = None,
        dependency_writer: IdentityDependencyWriter | None = None,
    ) -> None:
        if not generator_version.strip():
            raise ValueError("generator_version cannot be blank")
        self._extraction_reader = extraction_reader
        self._identity_reader = identity_reader
        self._candidate_writer = candidate_writer
        self._generator_version = generator_version
        self._constraint_reader = constraint_reader
        self._dependency_writer = dependency_writer
        scores = {
            key.value: value
            for key, value in sorted(_GENERATOR_SCORES.items(), key=lambda item: item[0].value)
            if constraint_reader is not None or key != CandidateGeneratorKind.REVIEWER_MUST_LINK
        }
        configuration: dict[str, object] = {
            "generator_scores": scores,
            "generator_version": generator_version,
            "normalizer_version": _NORMALIZER_VERSION,
            "ranking": "max-score/kind/object-id-v1",
        }
        if constraint_reader is not None:
            configuration["review_constraints"] = "observation-object-direct-v1"
        self._configuration_digest = _digest(configuration)

    def generate(
        self,
        request: GenerateCandidatesRequest,
        command_id: str,
    ) -> CandidateSet:
        existing = self._candidate_writer.candidate_set_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if existing is not None:
            if (
                str(existing.observation_id) != request.observation_id
                or existing.top_k != request.top_k
                or existing.object_scan_limit != request.object_scan_limit
                or existing.generator_version != self._generator_version
                or existing.normalizer_version != _NORMALIZER_VERSION
                or existing.configuration_digest != self._configuration_digest
                or existing.principal_id != request.principal.principal_id
                or existing.principal_compartments != request.principal.compartments
                or existing.access_policy_version != request.principal.policy_version
            ):
                raise CandidateSetCommandConflict(
                    "command replay changed its candidate-generation request"
                )
            if self._dependency_writer is not None:
                constraints = self._constraints(request)
                self._dependency_writer.record_candidate_dependencies(existing, constraints)
            return existing
        observation = self._extraction_reader.get_observation(
            request.tenant_id,
            request.observation_id,
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible(
                "mention observation is absent or its Evidence is not visible"
            )
        constraints = self._constraints(request)
        snapshot = self._identity_reader.identity_snapshot(
            request.tenant_id,
            observation.mention.text,
            observation.native_reference,
            observation.candidate_kinds,
            request.object_scan_limit,
            request.principal,
            evidence_id=observation.evidence_id,
            hint_object_ids=tuple(
                sorted({item.object_id for item in constraints}, key=str)
            ),
        )
        candidates, conflicts = generate_candidates(
            observation,
            snapshot,
            top_k=request.top_k,
            generator_version=self._generator_version,
            constraints=constraints,
        )
        candidate_set = self._candidate_writer.record_candidate_set(
            RecordCandidateSetRequest(
                tenant_id=request.tenant_id,
                observation_id=request.observation_id,
                generator_version=self._generator_version,
                normalizer_version=_NORMALIZER_VERSION,
                configuration_digest=self._configuration_digest,
                identity_snapshot_digest=_digest(snapshot.model_dump(mode="json")),
                object_registry_version=snapshot.object_registry_version,
                binding_cutoff=snapshot.binding_cutoff,
                object_scan_limit=snapshot.object_scan_limit,
                object_scan_truncated=snapshot.object_scan_truncated,
                top_k=request.top_k,
                candidates=candidates,
                hard_conflicts=conflicts,
                principal=request.principal,
            ),
            command_id,
        )
        if self._dependency_writer is not None:
            self._dependency_writer.record_candidate_dependencies(candidate_set, constraints)
        return candidate_set

    def _constraints(
        self, request: GenerateCandidatesRequest
    ) -> tuple[IdentityConstraint, ...]:
        if self._constraint_reader is None:
            return ()
        return self._constraint_reader.constraints_for_observation(
            request.tenant_id, request.observation_id, request.principal
        )


def generate_candidates(
    observation: MentionObservation,
    snapshot: ObjectIdentitySnapshot,
    *,
    top_k: int = 5,
    generator_version: str = _GENERATOR_VERSION,
    constraints: tuple[IdentityConstraint, ...] = (),
) -> tuple[tuple[CandidateEvidence, ...], tuple[CandidateHardConflict, ...]]:
    """Pure exact/typed lexical candidate union over a frozen identity snapshot."""

    if observation.tenant_id != snapshot.tenant_id:
        raise ValueError("observation and Object identity snapshot tenant must match")
    if not 1 <= top_k <= 100:
        raise ValueError("top_k must be between 1 and 100")
    allowed_kinds = set(observation.candidate_kinds)
    lexical_surface = _lexical_surface(observation.mention.text)
    matches: list[_GeneratedMatch] = []
    authoritative_ids: set[str] = set()
    global_conflicts: list[CandidateHardConflict] = []
    must_link_ids = {
        str(item.object_id): item
        for item in constraints
        if item.constraint_kind == IdentityConstraintKind.MUST_LINK
    }
    cannot_link_ids = {
        str(item.object_id): item
        for item in constraints
        if item.constraint_kind == IdentityConstraintKind.CANNOT_LINK
    }
    conflicting_constraint_ids = set(must_link_ids) & set(cannot_link_ids)
    for object_id in sorted(conflicting_constraint_ids):
        global_conflicts.append(
            CandidateHardConflict(
                code=CandidateHardConflictCode.REVIEWER_CONSTRAINT_CONFLICT,
                object_id=must_link_ids[object_id].object_id,
                detail="reviewer must-link and cannot-link inputs conflict",
            )
        )

    for item in snapshot.objects:
        representative_id = str(item.representative_object_id)
        if representative_id in must_link_ids and item.kind in allowed_kinds:
            constraint = must_link_ids[representative_id]
            matches.append(
                _GeneratedMatch(
                    item=item,
                    generator=_generator_evidence(
                        CandidateGeneratorKind.REVIEWER_MUST_LINK,
                        generator_version,
                        identity_ids=(str(constraint.identity_constraint_id),),
                        values=(item.canonical_name,),
                        supporting_evidence_ids=(constraint.evidence_id,),
                    ),
                )
            )
        source_matches = _matching_source_reference_ids(observation, item)
        if source_matches:
            if item.kind not in allowed_kinds:
                global_conflicts.append(
                    CandidateHardConflict(
                        code=(CandidateHardConflictCode.AUTHORITATIVE_IDENTIFIER_KIND_CONFLICT),
                        object_id=item.representative_object_id,
                        detail=(
                            f"native identifier resolves to {item.kind.value}, outside declared "
                            "mention kinds"
                        ),
                    )
                )
            else:
                authoritative_ids.add(str(item.representative_object_id))
                matches.append(
                    _GeneratedMatch(
                        item=item,
                        generator=_generator_evidence(
                            CandidateGeneratorKind.EXACT_SOURCE_REFERENCE,
                            generator_version,
                            identity_ids=source_matches,
                            values=(observation.native_reference.value,)
                            if observation.native_reference is not None
                            else (),
                        ),
                    )
                )
        if item.kind not in allowed_kinds or lexical_surface is None:
            continue
        matches.extend(_lexical_matches(item, lexical_surface, generator_version))

    grouped: dict[str, list[_GeneratedMatch]] = defaultdict(list)
    for match in matches:
        grouped[str(match.item.representative_object_id)].append(match)
    authoritative_has_surface_match = any(
        representative_id in authoritative_ids
        and any(
            item.generator.generator_kind != CandidateGeneratorKind.EXACT_SOURCE_REFERENCE
            for item in candidate_matches
        )
        for representative_id, candidate_matches in grouped.items()
    )
    provisional: list[CandidateEvidence] = []
    for representative_id, candidate_matches in grouped.items():
        if representative_id in cannot_link_ids:
            global_conflicts.append(
                CandidateHardConflict(
                    code=CandidateHardConflictCode.REVIEWER_CANNOT_LINK,
                    object_id=cannot_link_ids[representative_id].object_id,
                    detail="reviewer cannot-link input excluded this candidate",
                )
            )
            continue
        if (
            authoritative_ids
            and authoritative_has_surface_match
            and representative_id not in authoritative_ids
        ):
            continue
        representative = _representative_item(snapshot, representative_id, candidate_matches)
        generator_evidence = _merge_generator_evidence(candidate_matches)
        conflicts: list[CandidateHardConflict] = []
        if (
            authoritative_ids
            and representative_id not in authoritative_ids
            and any(
                item.generator.generator_kind != CandidateGeneratorKind.EXACT_SOURCE_REFERENCE
                for item in candidate_matches
            )
        ):
            conflict = CandidateHardConflict(
                code=(CandidateHardConflictCode.AUTHORITATIVE_IDENTIFIER_SURFACE_DISAGREEMENT),
                object_id=representative.object_id,
                detail="surface candidate disagrees with an exact native identifier",
            )
            conflicts.append(conflict)
            global_conflicts.append(conflict)
        provisional.append(
            CandidateEvidence(
                object_id=representative.object_id,
                object_kind=representative.kind,
                canonical_name=representative.canonical_name,
                object_created_registry_version=representative.created_registry_version,
                rank=1,
                generator_evidence=generator_evidence,
                passed_filters=tuple(
                    sorted(
                        (
                            CandidateFilterKind.AUTHORITATIVE_CONFLICT_CHECK,
                            CandidateFilterKind.OBJECT_KIND_COMPATIBILITY,
                            CandidateFilterKind.TENANT_SCOPE,
                            *((CandidateFilterKind.REVIEWER_CONSTRAINT,) if constraints else ()),
                        ),
                        key=lambda item: item.value,
                    )
                ),
                hard_conflicts=_stable_conflicts(conflicts),
            )
        )

    exact_candidate_count = sum(
        not item.hard_conflicts
        and any(feature.generator_kind in _EXACT_GENERATORS for feature in item.generator_evidence)
        for item in provisional
    )
    if exact_candidate_count > top_k:
        global_conflicts.append(
            CandidateHardConflict(
                code=CandidateHardConflictCode.EXACT_CANDIDATE_OUTPUT_TRUNCATED,
                detail="exact candidate ambiguity exceeds the configured top-K output bound",
            )
        )
    ordered = sorted(
        provisional,
        key=lambda item: (
            -max(feature.raw_score_ppm for feature in item.generator_evidence),
            item.object_kind.value,
            str(item.object_id),
        ),
    )[:top_k]
    candidates = tuple(
        item.model_copy(update={"rank": rank}) for rank, item in enumerate(ordered, 1)
    )
    return candidates, _stable_conflicts(global_conflicts)


def _lexical_matches(
    item: ObjectIdentitySnapshotItem,
    surface: str,
    generator_version: str,
) -> tuple[_GeneratedMatch, ...]:
    normalized_surface = normalize_alias(surface)
    generated: list[_GeneratedMatch] = []
    if normalize_alias(item.canonical_name) == normalized_surface:
        generated.append(
            _GeneratedMatch(
                item=item,
                generator=_generator_evidence(
                    CandidateGeneratorKind.EXACT_CANONICAL_NAME,
                    generator_version,
                    identity_ids=(str(item.object_id),),
                    values=(item.canonical_name,),
                ),
            )
        )
    matching_aliases = tuple(
        alias for alias in item.aliases if normalize_alias(alias.value) == normalized_surface
    )
    if matching_aliases:
        generated.append(
            _GeneratedMatch(
                item=item,
                generator=_generator_evidence(
                    CandidateGeneratorKind.EXACT_APPROVED_ALIAS,
                    generator_version,
                    identity_ids=tuple(alias.alias_id for alias in matching_aliases),
                    values=tuple(alias.value for alias in matching_aliases),
                ),
            )
        )
    identity_values = (item.canonical_name, *(alias.value for alias in item.aliases))
    if any(_is_initial_surname(surface, value) for value in identity_values):
        generated.append(
            _GeneratedMatch(
                item=item,
                generator=_generator_evidence(
                    CandidateGeneratorKind.INITIAL_SURNAME,
                    generator_version,
                    identity_ids=(str(item.object_id),),
                    values=tuple(
                        value for value in identity_values if _is_initial_surname(surface, value)
                    ),
                ),
            )
        )
    if any(_is_initials_abbreviation(surface, value) for value in identity_values):
        generated.append(
            _GeneratedMatch(
                item=item,
                generator=_generator_evidence(
                    CandidateGeneratorKind.INITIALS_ABBREVIATION,
                    generator_version,
                    identity_ids=(str(item.object_id),),
                    values=tuple(
                        value
                        for value in identity_values
                        if _is_initials_abbreviation(surface, value)
                    ),
                ),
            )
        )
    return tuple(generated)


def _matching_source_reference_ids(
    observation: MentionObservation,
    item: ObjectIdentitySnapshotItem,
) -> tuple[str, ...]:
    expected = observation.native_reference
    if expected is None:
        return ()
    return tuple(
        reference.source_reference_id
        for reference in item.source_references
        if reference.source_instance_id == expected.source_instance_id
        and reference.namespace == expected.namespace
        and reference.value == expected.value
    )


def _merge_generator_evidence(
    matches: list[_GeneratedMatch],
) -> tuple[CandidateGeneratorEvidence, ...]:
    by_kind: dict[CandidateGeneratorKind, list[CandidateGeneratorEvidence]] = defaultdict(list)
    for match in matches:
        by_kind[match.generator.generator_kind].append(match.generator)
    merged = []
    for kind, values in by_kind.items():
        merged.append(
            CandidateGeneratorEvidence(
                generator_kind=kind,
                generator_version=values[0].generator_version,
                raw_score_ppm=max(item.raw_score_ppm for item in values),
                matched_identity_ids=tuple(
                    sorted({entry for item in values for entry in item.matched_identity_ids})
                ),
                matched_values=tuple(
                    sorted({entry for item in values for entry in item.matched_values})
                ),
                supporting_evidence_ids=tuple(
                    sorted(
                        {
                            entry
                            for item in values
                            for entry in item.supporting_evidence_ids
                        },
                        key=str,
                    )
                ),
            )
        )
    return tuple(sorted(merged, key=lambda item: item.generator_kind.value))


def _representative_item(
    snapshot: ObjectIdentitySnapshot,
    representative_id: str,
    matches: list[_GeneratedMatch],
) -> ObjectIdentitySnapshotItem:
    for item in snapshot.objects:
        if str(item.object_id) == representative_id:
            return item
    return min((match.item for match in matches), key=lambda item: str(item.object_id)).model_copy(
        update={"object_id": matches[0].item.representative_object_id}
    )


def _generator_evidence(
    kind: CandidateGeneratorKind,
    generator_version: str,
    *,
    identity_ids: tuple[str, ...],
    values: tuple[str, ...],
    supporting_evidence_ids: tuple[Any, ...] = (),
) -> CandidateGeneratorEvidence:
    return CandidateGeneratorEvidence(
        generator_kind=kind,
        generator_version=generator_version,
        raw_score_ppm=_GENERATOR_SCORES[kind],
        matched_identity_ids=tuple(sorted(set(identity_ids))),
        matched_values=tuple(sorted(set(values))),
        supporting_evidence_ids=tuple(sorted(set(supporting_evidence_ids), key=str)),
    )


def _lexical_surface(mention_text: str) -> str | None:
    match = _SLACK_DISPLAY.fullmatch(mention_text)
    if match is not None:
        return match.group("label")
    if mention_text.startswith("<@") and mention_text.endswith(">"):
        return None
    return mention_text


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(token.casefold() for token in _TOKEN.findall(value))


def _is_initial_surname(surface: str, identity: str) -> bool:
    surface_tokens = _tokens(surface)
    identity_tokens = _tokens(identity)
    return (
        len(surface_tokens) == 2
        and len(surface_tokens[0]) == 1
        and len(identity_tokens) >= 2
        and identity_tokens[0].startswith(surface_tokens[0])
        and identity_tokens[-1] == surface_tokens[-1]
    )


def _is_initials_abbreviation(surface: str, identity: str) -> bool:
    compact = "".join(character for character in surface if character.isalpha())
    identity_tokens = _tokens(identity)
    return (
        2 <= len(compact) <= 4
        and compact.isupper()
        and len(identity_tokens) == len(compact)
        and "".join(token[0] for token in identity_tokens) == compact.casefold()
    )


def _stable_conflicts(
    conflicts: list[CandidateHardConflict],
) -> tuple[CandidateHardConflict, ...]:
    unique = {
        (item.code.value, "" if item.object_id is None else str(item.object_id), item.detail): item
        for item in conflicts
    }
    return tuple(unique[key] for key in sorted(unique))


def _digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
