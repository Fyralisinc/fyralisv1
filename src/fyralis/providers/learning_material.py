"""Ephemeral, typed delivery views over an already-issued Learning question."""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from fyralis.semantic_loop import (
    CapabilityAssessment,
    LearningHypothesisRequest,
    LearningInvestigationContext,
    LearningOwnerCandidate,
)


class MaterialIndexEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    entry_version_id: str
    kind: Literal["observed", "synthesized"]
    object_id: str
    dimension: str | None
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    state_version: int | None = None
    history_ids: tuple[str, ...] = ()
    observation_preview: str | None = None
    relevance: str | None = None


class MaterialEntry(MaterialIndexEntry):
    statement: str
    source_lineage_ids: tuple[str, ...] = ()


class MaterialContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    seed_id: str
    question: str
    why_useful: str
    target: MaterialEntry | None
    inquiry: LearningInvestigationContext | None
    owners: tuple[LearningOwnerCandidate, ...]
    open_inquiry_candidates: tuple[dict[str, Any], ...] = ()
    index: tuple[MaterialIndexEntry, ...]
    truncated_history_ids: tuple[str, ...]
    search_used: bool
    maintenance_source_entry_version_ids: tuple[str, ...] = ()
    prior_assessed_clauses: tuple[dict[str, Any], ...] = ()
    index_update: Literal["replace", "merge"] = "replace"
    eligible_entry_version_ids: tuple[str, ...] = ()


class MaterialRead(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    seed_id: str
    entries: tuple[MaterialEntry, ...]
    remaining_entry_version_ids: tuple[str, ...] = ()


def material_entries(request: LearningHypothesisRequest) -> dict[str, MaterialEntry]:
    entries: dict[str, MaterialEntry] = {}
    for history in request.trajectories:
        for entry in history.entries:
            prior = entries.get(entry.entry_version_id)
            histories = tuple(
                sorted({*(prior.history_ids if prior else ()), history.trajectory_id})
            )
            entries[entry.entry_version_id] = MaterialEntry(
                entry_version_id=entry.entry_version_id,
                kind="observed",
                object_id=str(entry.object_id),
                dimension=entry.dimension,
                state_version=entry.state_version,
                history_ids=histories,
                statement=entry.statement,
                observation_preview=entry.statement[:220],
                relevance=(
                    "Changed support: compare its complete answer with assessed clauses."
                    if entry.entry_version_id in request.maintenance_source_entry_version_ids
                    else "Observed candidate: inspect scope, outcome and possible exceptions."
                ),
                source_lineage_ids=entry.source_lineage_ids,
            )
    for synthesized in request.active_synthesized_entries:
        entries[synthesized.entry_version_id] = MaterialEntry(
            entry_version_id=synthesized.entry_version_id,
            kind="synthesized",
            object_id=str(synthesized.owner_object_id),
            dimension=synthesized.dimension,
            statement=synthesized.statement,
            capability=synthesized.capability,
        )
    return entries


def material_context(
    request: LearningHypothesisRequest, previous: LearningHypothesisRequest | None = None
) -> MaterialContext:
    entries = material_entries(request)
    before = material_entries(previous) if previous else {}
    index = tuple(
        MaterialIndexEntry.model_validate(
            entry.model_dump(exclude={"statement", "source_lineage_ids"})
        )
        for key, entry in sorted(entries.items())
        if before.get(key) != entry
    )
    return MaterialContext(
        seed_id=request.seed_id,
        question=request.hypothesis,
        why_useful=request.why_useful,
        target=entries.get(request.target_entry_version_id or ""),
        inquiry=request.investigation,
        owners=request.owner_candidates,
        open_inquiry_candidates=request.open_inquiry_candidates,
        index=index,
        truncated_history_ids=tuple(
            history.trajectory_id for history in request.trajectories if history.context_truncated
        ),
        search_used=bool(request.search_rounds),
        maintenance_source_entry_version_ids=request.maintenance_source_entry_version_ids,
        prior_assessed_clauses=request.prior_assessed_clauses,
        index_update="merge" if previous else "replace",
    )


def read_material(request: LearningHypothesisRequest, ids: tuple[str, ...]) -> MaterialRead:
    if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids):
        raise ValueError("Request one to six distinct issued entry version IDs")
    available = material_entries(request)
    if any(key not in available for key in ids):
        raise ValueError("Read only entry versions issued to this question")
    result = MaterialRead(seed_id=request.seed_id, entries=())
    for position, key in enumerate(ids):
        candidate = result.model_copy(update={"entries": (*result.entries, available[key])})
        remaining = ids[position + 1 :]
        candidate = candidate.model_copy(update={"remaining_entry_version_ids": remaining})
        # Bound complete records, never split or rewrite exact statements.
        if len(json.dumps(candidate.model_dump(mode="json"), ensure_ascii=False)) > 24000:
            if not result.entries:
                raise ValueError("One issued record exceeds the material delivery envelope")
            return result.model_copy(update={"remaining_entry_version_ids": ids[position:]})
        result = candidate
    return result


class LearningMaterialDelivery:
    """Reuse index text within one conversation, without sharing question authority."""

    def __init__(self) -> None:
        self._index: dict[str, MaterialIndexEntry] = {}

    def context(self, request: LearningHypothesisRequest) -> MaterialContext:
        current = material_context(request)
        changed = tuple(
            entry for entry in current.index if self._index.get(entry.entry_version_id) != entry
        )
        self._index.update((entry.entry_version_id, entry) for entry in changed)
        return current.model_copy(
            update={
                "index": changed,
                "index_update": "merge",
                "eligible_entry_version_ids": tuple(
                    entry.entry_version_id for entry in current.index
                ),
            }
        )
