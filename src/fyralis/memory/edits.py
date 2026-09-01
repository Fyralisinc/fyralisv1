import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId, PropositionId

NonEmpty = Annotated[str, Field(min_length=1)]


class Remember(Contract):
    """A trusted, canonically bound create effect; never a provider tool schema."""

    edit: Literal["remember"] = "remember"
    meaning: NonEmpty
    object_ids: tuple[ObjectId, ...]
    basis_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_sets(self) -> "Remember":
        _unique(self.object_ids, "object_ids")
        _unique(self.basis_evidence_ids, "basis_evidence_ids")
        return self


class Support(Contract):
    """A trusted, canonically bound corroboration effect."""

    edit: Literal["support"] = "support"
    target: PropositionId
    expected_target_version: Annotated[int, Field(ge=1)]
    corroborating_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_sets(self) -> "Support":
        _unique(self.corroborating_evidence_ids, "corroborating_evidence_ids")
        return self


class Replace(Contract):
    """A trusted, canonically bound supersession effect."""

    edit: Literal["replace"] = "replace"
    target: PropositionId
    expected_target_version: Annotated[int, Field(ge=1)]
    meaning: NonEmpty
    object_ids: tuple[ObjectId, ...]
    basis_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_sets(self) -> "Replace":
        _unique(self.object_ids, "object_ids")
        _unique(self.basis_evidence_ids, "basis_evidence_ids")
        return self


class Retire(Contract):
    """A trusted, canonically bound retirement effect."""

    edit: Literal["retire"] = "retire"
    target: PropositionId
    expected_target_version: Annotated[int, Field(ge=1)]
    reason: NonEmpty
    reason_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_sets(self) -> "Retire":
        _unique(self.reason_evidence_ids, "reason_evidence_ids")
        return self


MemoryEdit = Annotated[Remember | Support | Replace | Retire, Field(discriminator="edit")]
_EDIT_ADAPTER: TypeAdapter[MemoryEdit] = TypeAdapter(MemoryEdit)


class MemoryEditBatch(Contract):
    """An atomic, order-independent set of trusted bound Memory effects."""

    edits: Annotated[tuple[MemoryEdit, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_as_atomic_set(self) -> "MemoryEditBatch":
        targets: set[str] = set()
        remember_keys: set[tuple[str, frozenset[str]]] = set()
        for edit in self.edits:
            if isinstance(edit, Remember):
                key = (
                    _normal_meaning(edit.meaning),
                    frozenset(str(object_id) for object_id in edit.object_ids),
                )
                if key in remember_keys:
                    raise ValueError("batch contains duplicate remember semantics")
                remember_keys.add(key)
            else:
                target = str(edit.target)
                if target in targets:
                    raise ValueError("a target may be affected at most once per batch")
                targets.add(target)
        return self

    def canonical_edits(self) -> tuple[MemoryEdit, ...]:
        return tuple(sorted(self.edits, key=_canonical_edit_json))

    def digest(self) -> str:
        payload = [_canonical_edit_value(edit) for edit in self.canonical_edits()]
        return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()

    @classmethod
    def parse_edit(cls, value: object) -> MemoryEdit:
        return _EDIT_ADAPTER.validate_python(value)


def _normal_meaning(value: str) -> str:
    return " ".join(value.casefold().split())


def _canonical_edit_value(edit: MemoryEdit) -> dict[str, object]:
    value = edit.model_dump(mode="json")
    for field in (
        "object_ids",
        "basis_evidence_ids",
        "corroborating_evidence_ids",
        "reason_evidence_ids",
    ):
        if field in value:
            raw = value[field]
            if not isinstance(raw, list):
                raise TypeError(f"{field} must serialize as a list")
            value[field] = sorted(raw)
    return value


def _canonical_edit_json(edit: MemoryEdit) -> str:
    return json.dumps(_canonical_edit_value(edit), sort_keys=True, separators=(",", ":"))


def _unique(values: tuple[object, ...], field: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{field} cannot contain duplicates")
