import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from itertools import pairwise
from typing import TYPE_CHECKING, Annotated, Any, Literal, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, model_validator

from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    SystemClock,
    TenantId,
)
from fyralis.objects import (
    ObjectKind,
    visible_identity_families,
    visible_identity_family_members,
    visible_identity_representatives,
    visible_identity_rows,
)
from fyralis.retrieval import EmbeddingTransport, RetrievalSnapshot

if TYPE_CHECKING:
    from fyralis.semantic_loop.state_entry_routing import StateEntryRoutingSignal


ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]
MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE = 64
MAX_OBJECT_STATE_BASIS_STATES = 64
MAX_SYNTHESIZED_STATE_EVIDENCE = (
    MAX_OBJECT_STATE_BASIS_STATES * MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE
)
MAX_QUESTION_STATE_OBJECTS = 128
MAX_QUESTION_STATE_ENTRIES = 256
MAX_QUESTION_STATE_CHARACTERS = 100_000
DEFAULT_QUESTION_STATE_OBJECTS = 20
DEFAULT_QUESTION_STATE_ENTRIES = 32
DEFAULT_QUESTION_STATE_CHARACTERS = 20_000
_QUESTION_STATE_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "current",
        "for",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "who",
        "why",
    }
)


class ObjectLocalStateEntryHandle(Contract):
    """Opaque stable reference to one active Object-local State entry."""

    token: NonEmpty


class ObjectLocalStateCloseDisposition(StrEnum):
    RESOLVED = "resolved"
    RETRACTED = "retracted"
    NO_LONGER_CURRENT = "no_longer_current"


class ObjectLocalStateRevisionSupportMode(StrEnum):
    """How one revision's current belief relates to its predecessor support."""

    REPLACE = "replace"
    EXTEND = "extend"


ObjectLocalStateWriteScope = Literal[
    "direct",
    "visible_support_only",
    "affected_existing",
    "referenced_close_only",
]
ObjectLocalStateReviewOperation = Literal["keep", "add", "revise", "close", "support"]


def object_local_state_scope_allows(
    write_scope: ObjectLocalStateWriteScope,
    operation: ObjectLocalStateReviewOperation,
) -> bool:
    """Return the single trusted operation matrix for one issued State target.

    ``referenced_close_only`` remains readable only for frozen pre-repair requests. New
    relationally affected targets use ``affected_existing``.
    """

    if write_scope == "direct":
        return True
    if write_scope == "visible_support_only":
        return operation == "support"
    if write_scope == "affected_existing":
        return True
    return operation in {"keep", "close"}


class ObjectLocalStateLifecycle(StrEnum):
    """Whether a belief persists until revised or represents a closable episode."""

    CONTINUOUS = "continuous"
    EPISODIC = "episodic"


def state_evidence_capacity(basis_state_entry_version_ids: tuple[str, ...] | list[str]) -> int:
    """A synthesized union is bounded by its observed inputs, each independently bounded."""
    return MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE * max(1, len(basis_state_entry_version_ids))


class CapabilityAssessment(Contract):
    """Learning's assessment of a scoped ability, independent of current availability."""

    strength: Literal["weak", "moderate", "strong"]
    confidence: Literal["low", "medium", "high"]


class ObjectLocalStateEntryMutation(Contract):
    """One trusted add, revision, or closure in an Object-level State delta."""

    operation_ordinal: Annotated[int, Field(ge=1)]
    operation: Literal["add", "revise", "close"]
    entry_id: NonEmpty
    entry_version: Annotated[int, Field(ge=1)]
    entry_version_id: NonEmpty
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS
    support_mode: ObjectLocalStateRevisionSupportMode = ObjectLocalStateRevisionSupportMode.REPLACE
    statement: Annotated[str, Field(min_length=1)] | None = None
    basis_evidence_ids: Annotated[
        tuple[EvidenceId, ...],
        Field(min_length=1, max_length=MAX_SYNTHESIZED_STATE_EVIDENCE),
    ]
    grounded_object_ids: tuple[ObjectId, ...] = ()
    contextual_object_ids: tuple[ObjectId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    formation_mode: Literal["observed", "synthesized"] = "observed"
    basis_state_entry_version_ids: Annotated[
        tuple[NonEmpty, ...], Field(max_length=MAX_OBJECT_STATE_BASIS_STATES)
    ] = ()
    learning_receipt_digest: Digest | None = None
    predecessor_version_id: str | None = None
    close_disposition: ObjectLocalStateCloseDisposition | None = None
    close_reason: Annotated[str, Field(min_length=1, max_length=1_000)] | None = None
    mutation_digest: Digest

    @model_validator(mode="after")
    def coherent_mutation(self) -> "ObjectLocalStateEntryMutation":
        limit = state_evidence_capacity(self.basis_state_entry_version_ids)
        if len(self.basis_evidence_ids) > limit:
            raise ValueError("State-entry Evidence exceeds its basis-derived capacity")
        if len(self.basis_evidence_ids) != len(set(self.basis_evidence_ids)):
            raise ValueError("State-entry basis Evidence must be unique")
        if len(self.grounded_object_ids) != len(set(self.grounded_object_ids)):
            raise ValueError("State-entry grounded Objects must be unique")
        if len(self.contextual_object_ids) != len(set(self.contextual_object_ids)):
            raise ValueError("State-entry contextual Objects must be unique")
        if len(self.basis_state_entry_version_ids) != len(set(self.basis_state_entry_version_ids)):
            raise ValueError("State-entry basis State versions must be unique")
        if self.basis_state_entry_version_ids != tuple(sorted(self.basis_state_entry_version_ids)):
            raise ValueError("State-entry basis State versions must be ordered")
        if self.capability is not None and self.formation_mode != "synthesized":
            raise ValueError("capability assessments require synthesized State")
        if self.formation_mode == "observed":
            if self.basis_state_entry_version_ids or self.learning_receipt_digest is not None:
                raise ValueError("observed State entries cannot carry synthesized lineage")
        elif len(self.basis_state_entry_version_ids) < 1 or self.learning_receipt_digest is None:
            raise ValueError(
                "synthesized State entries require observed State support and a Learning receipt"
            )
        if self.operation == "add":
            if self.entry_version != 1 or self.predecessor_version_id is not None:
                raise ValueError("added State entries must begin a new lineage")
            if self.statement is None:
                raise ValueError("added State entries require a statement")
            if self.close_disposition is not None or self.close_reason is not None:
                raise ValueError("added State entries cannot carry closure fields")
            if self.support_mode != ObjectLocalStateRevisionSupportMode.REPLACE:
                raise ValueError("added State entries cannot extend predecessor support")
        elif self.operation == "revise":
            if self.entry_version < 2 or self.predecessor_version_id is None:
                raise ValueError("revised State entries require a predecessor")
            if self.statement is None:
                raise ValueError("revised State entries require a statement")
            if self.close_disposition is not None or self.close_reason is not None:
                raise ValueError("revised State entries cannot carry closure fields")
        else:
            if self.entry_version < 2 or self.predecessor_version_id is None:
                raise ValueError("closed State entries require a predecessor")
            if self.statement is not None:
                raise ValueError("closed State entries do not repeat the active statement")
            if self.close_disposition is None or self.close_reason is None:
                raise ValueError("closed State entries require a disposition and reason")
            if self.support_mode != ObjectLocalStateRevisionSupportMode.REPLACE:
                raise ValueError("closed State entries cannot extend predecessor support")
        if self.mutation_digest != object_local_state_entry_mutation_digest(self):
            raise ValueError("State-entry mutation digest does not match")
        return self


class ObjectLocalStateEntryRecord(Contract):
    """One visible active version from a durable State-entry lineage."""

    handle: ObjectLocalStateEntryHandle
    entry_id: NonEmpty
    entry_version: Annotated[int, Field(ge=1)]
    entry_version_id: NonEmpty
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS
    support_mode: ObjectLocalStateRevisionSupportMode = ObjectLocalStateRevisionSupportMode.REPLACE
    statement: Annotated[str, Field(min_length=1)]
    basis_evidence_ids: Annotated[
        tuple[EvidenceId, ...],
        Field(min_length=1, max_length=MAX_SYNTHESIZED_STATE_EVIDENCE),
    ]
    grounded_object_ids: tuple[ObjectId, ...] = ()
    contextual_object_ids: tuple[ObjectId, ...] = ()
    support_evidence_ids: Annotated[
        tuple[EvidenceId, ...], Field(max_length=MAX_SYNTHESIZED_STATE_EVIDENCE)
    ] = ()
    support_grounded_object_ids: tuple[ObjectId, ...] = ()
    corroborating_evidence_ids: tuple[EvidenceId, ...] = ()
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    formation_mode: Literal["observed", "synthesized"] = "observed"
    basis_state_entry_version_ids: Annotated[
        tuple[NonEmpty, ...], Field(max_length=MAX_OBJECT_STATE_BASIS_STATES)
    ] = ()
    learning_receipt_digest: Digest | None = None
    predecessor_version_id: str | None = None
    entry_version_digest: Digest
    created_at: datetime
    effective_at: datetime | None = None
    basis_quality_flags: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def coherent_record(self) -> "ObjectLocalStateEntryRecord":
        limit = state_evidence_capacity(self.basis_state_entry_version_ids)
        if len(self.basis_evidence_ids) > limit:
            raise ValueError("State-entry Evidence exceeds its basis-derived capacity")
        if len(self.support_evidence_ids) > limit:
            raise ValueError("State-entry support exceeds its basis-derived capacity")
        if self.handle.token != self.entry_id:
            raise ValueError("State-entry handle must identify its durable lineage")
        if len(self.basis_evidence_ids) != len(set(self.basis_evidence_ids)):
            raise ValueError("State-entry basis Evidence must be unique")
        if len(self.grounded_object_ids) != len(set(self.grounded_object_ids)):
            raise ValueError("State-entry grounded Objects must be unique")
        if len(self.contextual_object_ids) != len(set(self.contextual_object_ids)):
            raise ValueError("State-entry contextual Objects must be unique")
        if len(self.support_evidence_ids) != len(set(self.support_evidence_ids)):
            raise ValueError("State-entry support Evidence must be unique")
        if len(self.support_grounded_object_ids) != len(set(self.support_grounded_object_ids)):
            raise ValueError("State-entry support Objects must be unique")
        if len(self.corroborating_evidence_ids) != len(set(self.corroborating_evidence_ids)):
            raise ValueError("State-entry corroborating Evidence must be unique")
        if set(self.corroborating_evidence_ids) & set(self.full_support_evidence_ids):
            raise ValueError("State-entry corroboration must be separate from establishing support")
        if self.support_evidence_ids and not set(self.basis_evidence_ids) <= set(
            self.support_evidence_ids
        ):
            raise ValueError("State-entry operation Evidence must belong to current support")
        if self.support_grounded_object_ids and not set(self.grounded_object_ids) <= set(
            self.support_grounded_object_ids
        ):
            raise ValueError("State-entry operation Objects must belong to current support")
        if self.support_mode == ObjectLocalStateRevisionSupportMode.REPLACE:
            if self.support_evidence_ids and set(self.support_evidence_ids) != set(
                self.basis_evidence_ids
            ):
                raise ValueError("replacement State support must equal its operation Evidence")
            if self.support_grounded_object_ids and set(self.support_grounded_object_ids) != set(
                self.grounded_object_ids
            ):
                raise ValueError("replacement State Objects must equal its operation Objects")
        if len(self.basis_state_entry_version_ids) != len(set(self.basis_state_entry_version_ids)):
            raise ValueError("State-entry basis State versions must be unique")
        if self.basis_state_entry_version_ids != tuple(sorted(self.basis_state_entry_version_ids)):
            raise ValueError("State-entry basis State versions must be ordered")
        if self.basis_quality_flags != tuple(sorted(set(self.basis_quality_flags))):
            raise ValueError("State-entry basis quality flags must be unique and ordered")
        if self.capability is not None and self.formation_mode != "synthesized":
            raise ValueError("capability assessments require synthesized State")
        if self.formation_mode == "observed":
            if self.basis_state_entry_version_ids or self.learning_receipt_digest is not None:
                raise ValueError("observed State entries cannot carry synthesized lineage")
        elif len(self.basis_state_entry_version_ids) < 1 or self.learning_receipt_digest is None:
            raise ValueError(
                "synthesized State entries require observed State support and a Learning receipt"
            )
        if (self.entry_version == 1) != (self.predecessor_version_id is None):
            raise ValueError("State-entry predecessor must agree with its version")
        if (
            self.entry_version == 1
            and self.support_mode != ObjectLocalStateRevisionSupportMode.REPLACE
        ):
            raise ValueError("initial State entry cannot extend predecessor support")
        return self

    @property
    def full_support_evidence_ids(self) -> tuple[EvidenceId, ...]:
        """Exact Evidence needed for the current fused statement."""

        return self.support_evidence_ids or self.basis_evidence_ids

    @property
    def full_support_grounded_object_ids(self) -> tuple[ObjectId, ...]:
        """Grounded identities authorized by the complete current support."""

        return self.support_grounded_object_ids or self.grounded_object_ids


class StoredStateAnswer(Contract):
    """A current, fully authorized answer candidate, never a similarity verdict."""

    object_id: ObjectId
    canonical_name: NonEmpty
    entry: ObjectLocalStateEntryRecord


class ObjectLocalStateError(RuntimeError):
    """Object-local working state could not be read or changed safely."""


class ObjectLocalStateConflict(ObjectLocalStateError):
    """A replay, identity change, or concurrent state effect disagreed with frozen input."""


class ObjectLocalStateVisibleProposition(Contract):
    proposition_id: PropositionId
    proposition_version: Annotated[int, Field(ge=1)]


class ObjectLocalStateHistoricalInput(Contract):
    """One immutable historical State interpretation shown to the model."""

    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    effect_digest: Digest


class ObjectLocalStateFormationContext(Contract):
    """Exact model-visible inputs present when one Object state version was formed."""

    turn_request_digest: Digest
    company_state_owner_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    formation_mode: Literal["observed", "synthesized"] = "observed"
    learning_receipt_digest: Digest | None = None
    model_evidence_ids: tuple[EvidenceId, ...]
    trigger_evidence_ids: tuple[EvidenceId, ...] = ()
    previous_evidence_id: EvidenceId | None = None
    reconciliation_evidence_ids: tuple[EvidenceId, ...] = ()
    search_evidence_ids: tuple[EvidenceId, ...] = ()
    visible_propositions: tuple[ObjectLocalStateVisibleProposition, ...] = ()
    investigation_context_digest: Digest | None = None
    historical_state_inputs: tuple[ObjectLocalStateHistoricalInput, ...] = ()
    governing_synthesized_entry_version_ids: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def exact_visible_inputs(self) -> "ObjectLocalStateFormationContext":
        roles = (
            self.trigger_evidence_ids,
            (() if self.previous_evidence_id is None else (self.previous_evidence_id,)),
            self.reconciliation_evidence_ids,
            self.search_evidence_ids,
        )
        for values in (self.model_evidence_ids, *roles):
            if len(values) != len(set(values)):
                raise ValueError("Object-local state formation Evidence must be unique")
        flattened = tuple(item for values in roles for item in values)
        if len(flattened) != len(set(flattened)):
            raise ValueError("Object-local state formation Evidence roles must be disjoint")
        if set(flattened) != set(self.model_evidence_ids):
            raise ValueError("Object-local state formation roles must cover model Evidence exactly")
        if self.formation_mode == "observed":
            if not self.model_evidence_ids:
                raise ValueError("observed State formation requires model Evidence")
            if self.learning_receipt_digest is not None:
                raise ValueError("observed State formation cannot carry a Learning receipt")
        else:
            if self.model_evidence_ids:
                raise ValueError("synthesized State formation cannot claim model Evidence")
            if self.learning_receipt_digest is None:
                raise ValueError("synthesized State formation requires a Learning receipt")
            if (
                self.visible_propositions
                or self.investigation_context_digest is not None
                or self.historical_state_inputs
            ):
                raise ValueError(
                    "synthesized State formation uses only its receipt-bound entry lineage"
                )
        proposition_ids = tuple(item.proposition_id for item in self.visible_propositions)
        if len(proposition_ids) != len(set(proposition_ids)):
            raise ValueError("Object-local state visible Propositions must be unique")
        historical_keys = tuple(
            (item.object_id, item.state_version) for item in self.historical_state_inputs
        )
        if historical_keys != tuple(
            sorted(set(historical_keys), key=lambda item: (str(item[0]), item[1]))
        ):
            raise ValueError("Object-local state historical inputs must be unique and ordered")
        if self.governing_synthesized_entry_version_ids != tuple(
            sorted(set(self.governing_synthesized_entry_version_ids))
        ):
            raise ValueError("governing synthesized State inputs must be unique and ordered")
        if self.formation_mode == "synthesized" and self.governing_synthesized_entry_version_ids:
            raise ValueError(
                "synthesized State formation cannot recursively consume synthesized State"
            )
        return self


class ObjectLocalStateEntryConflict(Contract):
    """Authorized current membership needed for duplicate admission, without a body."""

    entry_version_id: NonEmpty
    dimension: str | None = None
    statement_digest: Digest


class ObjectLocalStateRecord(Contract):
    object_id: ObjectId
    object_version: Annotated[int, Field(ge=1)]
    state_version: Annotated[int, Field(ge=1)]
    state_contract_version: Literal[1, 2] = 1
    summary: Annotated[str, Field(min_length=1)] | None = None
    supporting_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]
    active_entry_version_ids: tuple[NonEmpty, ...] = ()
    active_entry_set_digest: Digest | None = None
    active_entries: tuple[ObjectLocalStateEntryRecord, ...] = ()
    active_entry_conflicts: tuple[ObjectLocalStateEntryConflict, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    formation_context: ObjectLocalStateFormationContext | None = None
    formation_context_digest: Digest | None = None
    effect_digest: Digest
    created_at: datetime

    @model_validator(mode="after")
    def unique_support(self) -> "ObjectLocalStateRecord":
        if len(self.supporting_evidence_ids) != len(set(self.supporting_evidence_ids)):
            raise ValueError("Object-local state supporting Evidence must be unique")
        if len(self.active_entry_version_ids) != len(set(self.active_entry_version_ids)):
            raise ValueError("active State-entry versions must be unique")
        if self.active_entry_version_ids != tuple(sorted(self.active_entry_version_ids)):
            raise ValueError("active State-entry versions must be ordered")
        visible_ids = tuple(item.entry_version_id for item in self.active_entries)
        if len(visible_ids) != len(set(visible_ids)):
            raise ValueError("visible State entries must be unique")
        if not set(visible_ids) <= set(self.active_entry_version_ids):
            raise ValueError("visible State entries must belong to the full active set")
        conflict_ids = tuple(item.entry_version_id for item in self.active_entry_conflicts)
        if len(conflict_ids) != len(set(conflict_ids)):
            raise ValueError("current State conflict metadata must be unique")
        if not set(conflict_ids) <= set(self.active_entry_version_ids):
            raise ValueError("State conflict metadata must belong to the full active set")
        rendered = render_object_local_state_entries(self.active_entries)
        if self.state_contract_version == 1:
            if self.summary is None:
                raise ValueError("legacy Object-local State requires a summary")
            if self.active_entry_version_ids or self.active_entries:
                raise ValueError("legacy Object-local State cannot carry State entries")
            if self.active_entry_set_digest is not None:
                raise ValueError("legacy Object-local State cannot carry an active-entry digest")
        else:
            if self.active_entry_set_digest != object_local_state_active_entry_set_digest(
                self.active_entry_version_ids
            ):
                raise ValueError("active State-entry set digest does not match")
            if self.summary != rendered:
                raise ValueError("Object-local State summary must be derived from visible entries")
        if (self.formation_context is None) != (self.formation_context_digest is None):
            raise ValueError("Object-local state formation context and digest must agree")
        if (
            self.formation_context is not None
            and self.formation_context_digest
            != object_local_state_formation_context_digest(self.formation_context)
        ):
            raise ValueError("Object-local state formation context digest does not match")
        return self


class ObjectLocalStateTarget(Contract):
    object_id: ObjectId
    representative_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    object_version: Annotated[int, Field(ge=1)]
    object_kind: ObjectKind | None = None
    canonical_name: str | None = None
    aliases: tuple[str, ...] = ()
    write_scope: ObjectLocalStateWriteScope = "direct"
    state_access_scope_digest: Digest | None = None
    # Completeness concerns currently authorized entry bodies, never mutation scope.
    # Old receipts and discovery producers conservatively remain partial.
    state_complete: bool = Field(default=False, exclude_if=lambda value: not value)
    current: ObjectLocalStateRecord | None = None

    @model_validator(mode="after")
    def current_matches_target(self) -> "ObjectLocalStateTarget":
        if self.current is not None and self.current.object_id != self.object_id:
            raise ValueError("current Object-local state must match its target")
        return self


class ObjectLocalStateContextObject(Contract):
    """One authorized identity named by visible current State support."""

    object_id: ObjectId
    object_kind: ObjectKind
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()


class ObjectLocalStateHistoricalVersion(Contract):
    """One exact prior State version frozen for model-visible orientation."""

    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    summary: Annotated[str, Field(min_length=1)]
    effect_digest: Digest
    created_at: datetime


class ObjectLocalStateHistoryWindow(Contract):
    """One bounded trajectory window chosen from a touched Object's prior States."""

    object_id: ObjectId
    anchor_versions: Annotated[tuple[int, ...], Field(min_length=1, max_length=2)]
    versions: Annotated[
        tuple[ObjectLocalStateHistoricalVersion, ...], Field(min_length=1, max_length=8)
    ]
    selection_receipt_digest: Digest

    @model_validator(mode="after")
    def coherent_window(self) -> "ObjectLocalStateHistoryWindow":
        state_versions = tuple(item.state_version for item in self.versions)
        if state_versions != tuple(sorted(set(state_versions))):
            raise ValueError("Object-local State history versions must be unique and ordered")
        if any(item.object_id != self.object_id for item in self.versions):
            raise ValueError("Object-local State history window must belong to one Object")
        if self.anchor_versions != tuple(sorted(set(self.anchor_versions))):
            raise ValueError("Object-local State history anchors must be unique and ordered")
        if not set(self.anchor_versions) <= set(state_versions):
            raise ValueError("Object-local State history anchors must occur in their window")
        return self


class DiscoveredStateEntry(Contract):
    """An authorized current or historical entry; never grants mutation authority."""

    object_id: ObjectId
    entry: ObjectLocalStateEntryRecord
    is_current: bool
    neighboring_evidence_ids: tuple[EvidenceId, ...] = ()
    semantic_query_digests: tuple[Digest, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )


class ObjectLocalStateSnapshot(Contract):
    access_scope_digest: Digest
    # Known authorized omissions only; false is not exhaustive company coverage.
    selection_truncated: bool = Field(default=False, exclude_if=lambda value: not value)
    targets: tuple[ObjectLocalStateTarget, ...] = ()
    context_objects: tuple[ObjectLocalStateContextObject, ...] = ()
    discovered_entries: tuple[DiscoveredStateEntry, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    discovery_omissions: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)
    # Product retains selection order through owner grouping and later Search merges.
    entry_priority: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)
    # Recall-only questions/sources, excluded from selected State and Answer authority.
    discovery_leads: tuple[DiscoveredStateEntry, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    history_windows: Annotated[tuple[ObjectLocalStateHistoryWindow, ...], Field(max_length=2)] = ()

    @model_validator(mode="after")
    def unique_targets(self) -> "ObjectLocalStateSnapshot":
        object_ids = tuple(item.object_id for item in self.targets)
        if len(object_ids) != len(set(object_ids)):
            raise ValueError("Object-local state targets must be unique")
        context_object_ids = tuple(item.object_id for item in self.context_objects)
        if context_object_ids != tuple(sorted(set(context_object_ids), key=str)):
            raise ValueError("Object-local State context Objects must be unique and ordered")
        target_by_id = {item.object_id: item for item in self.targets}
        window_keys = tuple(
            (item.object_id, item.versions[0].state_version) for item in self.history_windows
        )
        if window_keys != tuple(sorted(set(window_keys), key=lambda item: (str(item[0]), item[1]))):
            raise ValueError("Object-local State history windows must be unique and ordered")
        historical_keys: list[tuple[ObjectId, int]] = []
        historical_characters = 0
        for window in self.history_windows:
            target = target_by_id.get(window.object_id)
            if target is None or target.current is None:
                raise ValueError("Object-local State history requires a current touched Object")
            if any(item.state_version >= target.current.state_version for item in window.versions):
                raise ValueError("Object-local State history must precede the frozen current State")
            historical_keys.extend((item.object_id, item.state_version) for item in window.versions)
            historical_characters += sum(len(item.summary) for item in window.versions)
        if len(historical_keys) != len(set(historical_keys)):
            raise ValueError("Object-local State history windows must not overlap")
        if len(historical_keys) > 8:
            raise ValueError("Object-local State history exceeds the version limit")
        if historical_characters > 8_000:
            raise ValueError("Object-local State history exceeds the character limit")
        return self


class ObjectLocalStateEffect(Contract):
    effect_ordinal: Annotated[int, Field(ge=1)]
    object_id: ObjectId
    expected_object_version: Annotated[int, Field(ge=1)]
    expected_state_version: Annotated[int, Field(ge=0)]
    expected_prior_effect_digest: Digest | None = None
    state_contract_version: Literal[1, 2] = 1
    summary: Annotated[str, Field(min_length=1)] | None = None
    supporting_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]
    grounded_object_ids: tuple[ObjectId, ...] = ()
    entry_mutations: tuple[ObjectLocalStateEntryMutation, ...] = ()
    active_entry_version_ids: tuple[NonEmpty, ...] = ()
    active_entry_set_digest: Digest | None = None
    access_scope_digest: Digest
    formation_context: ObjectLocalStateFormationContext
    formation_context_digest: Digest
    effect_digest: Digest

    @model_validator(mode="after")
    def coherent_effect(self) -> "ObjectLocalStateEffect":
        if len(self.supporting_evidence_ids) != len(set(self.supporting_evidence_ids)):
            raise ValueError("Object-local state supporting Evidence must be unique")
        if len(self.grounded_object_ids) != len(set(self.grounded_object_ids)):
            raise ValueError("Object-local state grounded Objects must be unique")
        if len(self.active_entry_version_ids) != len(set(self.active_entry_version_ids)):
            raise ValueError("active State-entry versions must be unique")
        if self.active_entry_version_ids != tuple(sorted(self.active_entry_version_ids)):
            raise ValueError("active State-entry versions must be ordered")
        mutation_ordinals = tuple(item.operation_ordinal for item in self.entry_mutations)
        if mutation_ordinals != tuple(range(1, len(self.entry_mutations) + 1)):
            raise ValueError("State-entry mutation ordinals must be contiguous")
        if self.state_contract_version == 1:
            if self.summary is None:
                raise ValueError("legacy Object-local State effects require a summary")
            if self.entry_mutations or self.active_entry_version_ids:
                raise ValueError("legacy Object-local State effects cannot carry State entries")
            if self.active_entry_set_digest is not None:
                raise ValueError("legacy Object-local State cannot carry an active-entry digest")
        else:
            if self.summary is not None:
                raise ValueError("State-entry effects do not persist an authoritative summary")
            if not self.entry_mutations:
                raise ValueError("State-entry effects require at least one mutation")
            if self.active_entry_set_digest != object_local_state_active_entry_set_digest(
                self.active_entry_version_ids
            ):
                raise ValueError("active State-entry set digest does not match")
            if any(
                mutation.formation_mode != self.formation_context.formation_mode
                for mutation in self.entry_mutations
            ):
                raise ValueError("State-entry formation modes must match their effect context")
            if self.formation_context.formation_mode == "synthesized" and any(
                mutation.learning_receipt_digest != self.formation_context.learning_receipt_digest
                for mutation in self.entry_mutations
            ):
                raise ValueError("synthesized State entries must share their effect receipt")
        if (self.expected_state_version == 0) != (self.expected_prior_effect_digest is None):
            raise ValueError("Object-local state prior version and digest must agree")
        if self.object_id not in self.grounded_object_ids:
            raise ValueError("Object-local state summary must explicitly name its target")
        if self.formation_context_digest != object_local_state_formation_context_digest(
            self.formation_context
        ):
            raise ValueError("Object-local state formation context digest does not match")
        if self.effect_digest != object_local_state_effect_digest(self):
            raise ValueError("Object-local state effect digest does not match its content")
        return self


class ObjectLocalStateUpdateReceipt(Contract):
    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    effect_digest: Digest


class ObjectLocalStateSupportMutation(Contract):
    """Optional corroboration of one exact active entry version."""

    operation_ordinal: Annotated[int, Field(ge=1)]
    object_id: ObjectId
    company_state_owner_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    expected_object_version: Annotated[int, Field(ge=1)]
    entry_version_id: NonEmpty
    evidence_id: EvidenceId
    access_scope_digest: Digest
    support_digest: Digest

    @model_validator(mode="after")
    def exact_digest(self) -> "ObjectLocalStateSupportMutation":
        if self.support_digest != object_local_state_support_digest(self):
            raise ValueError("State-entry support digest does not match")
        return self


class ObjectLocalStateSupportReceipt(Contract):
    object_id: ObjectId
    entry_version_id: NonEmpty
    evidence_id: EvidenceId
    support_digest: Digest


class ObjectLocalStateReceipt(Contract):
    updates: tuple[ObjectLocalStateUpdateReceipt, ...] = ()
    supports: tuple[ObjectLocalStateSupportReceipt, ...] = ()

    @model_validator(mode="after")
    def unique_updates(self) -> "ObjectLocalStateReceipt":
        if not self.updates and not self.supports:
            raise ValueError("Object-local State receipt requires an update or support")
        object_ids = tuple(item.object_id for item in self.updates)
        if len(object_ids) != len(set(object_ids)):
            raise ValueError("one run may update one Object-local state only once")
        support_keys = tuple((item.entry_version_id, item.evidence_id) for item in self.supports)
        if len(support_keys) != len(set(support_keys)):
            raise ValueError("Object-local State supports must be unique")
        return self


def _lexical_eligible_heads(
    rows: list[dict[str, Any]],
    visible_by_id: dict[str, ObjectLocalStateEntryRecord],
) -> tuple[
    dict[tuple[ObjectId, str, str], dict[str, Any]],
    list[tuple[tuple[ObjectId, str, str], list[ObjectLocalStateEntryRecord]]],
]:
    """Keep each question's original authorized owner/dimension selection."""
    ranked_by_head: dict[tuple[ObjectId, str, str], list[str]] = {}
    effect_by_head: dict[tuple[ObjectId, str, str], dict[str, Any]] = {}
    for row in rows:
        object_id = ObjectId(row["object_id"])
        head = (object_id, str(row["access_scope_digest"]), str(row["effect_id"]))
        effect_by_head.setdefault(head, row)
        ranked_by_head.setdefault(head, []).append(str(row["candidate_entry_version_id"]))

    # Establish authorized candidates before reporting omissions. Private rows must
    # never publish their names, dimensions or presence through coverage metadata.
    eligible: list[tuple[tuple[ObjectId, str, str], list[ObjectLocalStateEntryRecord]]] = []
    visible_object_ids: set[ObjectId] = set()
    # Authorize the recalled set once, including complete support closure. Loading
    # it separately for every owner made broad reads an unnecessary N+1 query loop.
    for head, entry_version_ids in ranked_by_head.items():
        if head[0] in visible_object_ids:
            continue
        dimensions: set[str] = set()
        entries: list[ObjectLocalStateEntryRecord] = []
        for version in entry_version_ids:
            entry = visible_by_id.get(version)
            if entry is None:
                continue
            dimension = " ".join((entry.dimension or "").casefold().split())
            if dimension in dimensions:
                continue
            dimensions.add(dimension)
            entries.append(entry)
        if entries:
            eligible.append((head, entries))
            visible_object_ids.add(head[0])

    return effect_by_head, eligible


@dataclass(frozen=True)
class _PreparedLexicalState:
    """Raw read owned by one canonically checked native preparation; never a global cache."""

    tenant_id: TenantId
    principal: PrincipalContext
    snapshot: RetrievalSnapshot
    questions: tuple[str, ...]
    seeds: tuple[ObjectId, ...]
    candidate_versions: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]
    identity_projection: dict[ObjectId, tuple[str, tuple[str, ...]] | None]
    loaded_versions: frozenset[str]
    entries: dict[str, ObjectLocalStateEntryRecord]
    representatives: dict[ObjectId, ObjectId]
    context_objects: dict[ObjectId, ObjectLocalStateContextObject]
    originals: dict[str, str | None]


@dataclass(frozen=True)
class _PreparedAssimilationState:
    """Compact recall owned by the canonically checked native workspace only."""

    tenant_id: TenantId
    principal: PrincipalContext
    snapshot: RetrievalSnapshot
    heads: tuple[dict[str, Any], ...]
    rows: dict[str, dict[str, Any]]
    words: dict[str, set[str]]
    owners: dict[ObjectId, set[str]]
    relationships: dict[ObjectId, set[str]]
    evidence: dict[EvidenceId, set[str]]
    handles: dict[str, str]
    loaded_versions: frozenset[str]
    entries: dict[str, ObjectLocalStateEntryRecord]
    full_entries: dict[str, ObjectLocalStateEntryRecord]
    representatives: dict[ObjectId, ObjectId]
    chosen_heads: dict[ObjectId, dict[str, Any]]
    selectable_versions: frozenset[str]
    header_cache: dict[tuple[ObjectId, str, str], ObjectLocalStateTarget]
    discovery_cache: dict[str, DiscoveredStateEntry]


def _extend_lexical_rows(
    previous: _PreparedLexicalState,
    questions: tuple[str, ...],
    seeds: tuple[ObjectId, ...],
    additions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Only newly seeded owners can move above a prior per-question shortlist.

    A previously excluded unchanged row cannot enter the top N when other rows only gain
    priority. Union the former raw top N with each added owner's raw top N, then rerank.
    Newly introduced questions already have a fresh full nomination in additions.
    """
    old_by_question = {
        question: [row for row in previous.rows if row["question_ordinal"] == ordinal]
        for ordinal, question in enumerate(previous.questions)
    }
    result: list[dict[str, Any]] = []
    for ordinal, question in enumerate(questions):
        unique = {
            (row["effect_id"], row["candidate_entry_version_id"]): {
                **row,
                "question_ordinal": ordinal,
                "seeded": ObjectId(row["object_id"]) in seeds,
            }
            for row in (
                *old_by_question.get(question, ()),
                *(row for row in additions if row["question_ordinal"] == ordinal),
            )
        }

        def rank(row: dict[str, Any]) -> tuple[Any, ...]:
            def descending(value: float | None) -> tuple[bool, float]:
                # Ordinary DESC ranks use PostgreSQL's default NULLS FIRST.
                return value is not None, -value if value is not None else 0

            source = row["source_time"]
            return (
                source is None,
                -source.timestamp() if source is not None else 0,
                not row["named"],
                not row["seeded"],
                descending(row["lexical_rank"]),
                descending(row["dimension_rank"]),
                -row["created_at"].timestamp(),
                row["access_scope_digest"],
                row["object_id"],
                row["candidate_entry_id"],
            )

        shortlisted = sorted(unique.values(), key=rank)[: MAX_QUESTION_STATE_ENTRIES * 4]
        for index, row in enumerate(shortlisted):
            result.append({**row, "question_rank": index + 1})
    return result


def _lexical_candidate_rows(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    questions: tuple[str, ...],
    seeds: tuple[ObjectId, ...],
    versions: tuple[str, ...],
    *,
    owner_object_ids: tuple[ObjectId, ...] | None = None,
) -> list[dict[str, Any]]:
    """One common authorized candidate preparation, exact SQL ranking per question."""
    from fyralis.semantic_loop.question_intent import recent_company_question

    queries = [
        {
            "ordinal": i,
            "phrases": _question_state_phrases(question),
            "query": _question_state_tsquery(question),
            "recent": recent_company_question(question),
        }
        for i, question in enumerate(questions)
    ]
    cursor.execute(
        r"""
        WITH query_inputs AS MATERIALIZED (
            SELECT ordinal,phrases,query,recent,
                   CASE WHEN query='' THEN NULL::tsquery
                        ELSE to_tsquery('english',query) END AS tsq,
                   ('''' || NULLIF(array_to_string(
                       tsvector_to_array(to_tsvector('english',query)),''' | '''),'')
                       || '''')::tsquery AS recall_tsq
            FROM jsonb_to_recordset(%s::jsonb)
                 AS q(ordinal integer,phrases text[],query text,recent boolean)
        ), latest AS MATERIALIZED (
            SELECT DISTINCT ON (effect.access_scope_digest,effect.object_id)
                   effect.tenant_id,effect.effect_id,effect.access_scope_digest,effect.object_id,
                   effect.created_at,effect.active_entry_version_ids
            FROM semantic_runs.object_local_state_effects effect
            WHERE effect.tenant_id=%s AND effect.created_at<=%s
              AND effect.state_contract_version=2 AND effect.object_version<=%s
              AND (%s::text[] IS NULL OR effect.object_id=ANY(%s::text[]))
            ORDER BY effect.access_scope_digest,effect.object_id,effect.state_version DESC
        ), active_memberships AS MATERIALIZED (
            SELECT latest.tenant_id,latest.effect_id,membership.entry_version_id FROM latest
            JOIN LATERAL unnest(latest.active_entry_version_ids)
                 AS membership(entry_version_id) ON TRUE
        ), name_candidates AS MATERIALIZED (
            SELECT object.object_id FROM objects.objects object CROSS JOIN query_inputs q
            WHERE object.tenant_id=%s AND object.created_registry_version<=%s
              AND object.normalized_name=ANY(q.phrases)
            UNION
            SELECT alias.object_id FROM objects.object_aliases alias CROSS JOIN query_inputs q
            WHERE alias.tenant_id=%s AND alias.created_registry_version<=%s
              AND alias.normalized_alias=ANY(q.phrases)
            UNION
            SELECT label.object_id FROM objects.native_identity_support label
            CROSS JOIN query_inputs q
            WHERE label.tenant_id=%s AND label.fact_kind='label'
              AND lower(regexp_replace(btrim(label.fact_key),'\s+',' ','g'))=ANY(q.phrases)
        ), identity_objects AS MATERIALIZED (
            SELECT object.*, objects.native_identity_display_name(
                object.tenant_id,object.object_id,%s,%s,%s) AS display_name
            FROM objects.objects object WHERE object.tenant_id=%s
              AND object.created_registry_version<=%s
              AND object.object_id IN (
                  SELECT object_id FROM latest UNION SELECT object_id FROM name_candidates
              )
        ), visible_objects AS MATERIALIZED (
            SELECT object.*,CASE WHEN display_name=canonical_name THEN normalized_name
                   ELSE lower(regexp_replace(btrim(display_name),'\s+',' ','g')) END
                   AS normalized_display_name,aliases.aliases AS authorized_aliases,
                   to_tsvector('english',concat_ws(' ',object.display_name,aliases.aliases))
                   AS name_vector
            FROM identity_objects object
            LEFT JOIN LATERAL (
                SELECT array_agg(alias.alias ORDER BY alias.normalized_alias) AS aliases
                FROM objects.object_aliases alias WHERE alias.tenant_id=object.tenant_id
                  AND alias.object_id=object.object_id AND alias.created_registry_version<=%s
                  AND objects.identity_alias_visible(alias.tenant_id,alias.object_id,
                    alias.normalized_alias,%s,%s::text[])
            ) aliases ON TRUE
            WHERE objects.identity_visible(object.tenant_id,object.object_id,%s,%s::text[])
        ), named_objects AS MATERIALIZED (
            SELECT q.ordinal,object.object_id FROM visible_objects object CROSS JOIN query_inputs q
            WHERE object.normalized_display_name=ANY(q.phrases)
            UNION
            SELECT q.ordinal,alias.object_id FROM objects.object_aliases alias
            CROSS JOIN query_inputs q
            WHERE alias.tenant_id=%s AND alias.created_registry_version<=%s
              AND alias.normalized_alias=ANY(q.phrases)
              AND objects.identity_alias_visible(alias.tenant_id,alias.object_id,
                    alias.normalized_alias,%s,%s::text[])
        ), queries AS MATERIALIZED (
            SELECT q.*,coalesce(array_agg(n.object_id) FILTER (WHERE n.object_id IS NOT NULL),
                                '{}'::text[]) AS named_ids
            FROM query_inputs q LEFT JOIN named_objects n ON n.ordinal=q.ordinal
            GROUP BY q.ordinal,q.phrases,q.query,q.recent,q.tsq,q.recall_tsq
        ), base AS MATERIALIZED (
            SELECT latest.effect_id,latest.access_scope_digest,latest.created_at,
                   latest.object_id AS owner_id,
                   object.object_kind,object.object_version AS target_object_version,
                   object.display_name AS canonical_name,
                   object.authorized_aliases AS object_aliases,
                   entry.entry_id AS candidate_entry_id,
                   entry.entry_version_id AS candidate_entry_version_id,
                   entry.grounded_object_ids AS entry_grounded,
                   entry.contextual_object_ids AS entry_contextual,
                   latest.object_id=ANY(%s::text[]) AS seeded,
                   to_tsvector('english',entry.dimension) AS dimension_vector,
                   to_tsvector('english',concat_ws(
                       ' ',object.display_name,object.authorized_aliases,
                       entry.dimension,entry.statement
                   )) AS lexical_vector,
                   CASE WHEN %s THEN (
                       SELECT max(coalesce(e.source_updated_at,e.source_created_at))
                       FROM evidence.items e
                       WHERE e.tenant_id=entry.tenant_id
                         AND e.evidence_id=ANY(entry.basis_evidence_ids)
                         AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(e.attributes) flag
                             WHERE flag->>0='quality.ambiguous_event_time'
                               AND lower(flag->>1) IN ('1','true','yes'))
                   ) END AS observed_time
            FROM latest JOIN active_memberships membership
              ON membership.tenant_id=latest.tenant_id AND membership.effect_id=latest.effect_id
            JOIN semantic_runs.object_local_state_entry_versions entry
              ON entry.tenant_id=latest.tenant_id
             AND entry.entry_version_id=membership.entry_version_id
            JOIN visible_objects object ON object.tenant_id=latest.tenant_id
             AND object.object_id=latest.object_id
            WHERE entry.dimension IS NOT NULL AND entry.statement IS NOT NULL
        ), candidate_ids AS MATERIALIZED (
            -- Recall compact IDs through each original eligibility pathway. Text
            -- indexes nominate a superset; the unchanged complete vector below
            -- still decides exact matching and ranking across field boundaries.
            SELECT q.ordinal,base.effect_id,base.candidate_entry_version_id
            FROM queries q JOIN base ON q.recent OR base.seeded
                 OR base.candidate_entry_version_id=ANY(%s::text[])
                 OR base.owner_id=ANY(q.named_ids)
                 OR base.entry_grounded && q.named_ids OR base.entry_contextual && q.named_ids
            UNION
            SELECT q.ordinal,base.effect_id,base.candidate_entry_version_id
            FROM queries q JOIN semantic_runs.object_local_state_entry_versions entry
              ON entry.tenant_id=%s AND entry.content_search_document @@ q.recall_tsq
            JOIN base ON base.candidate_entry_version_id=entry.entry_version_id
            UNION
            SELECT q.ordinal,base.effect_id,base.candidate_entry_version_id
            FROM queries q JOIN visible_objects object ON object.name_vector @@ q.recall_tsq
            JOIN base ON base.owner_id=object.object_id
        )
        , eligible_candidates AS MATERIALIZED (
            SELECT q.ordinal AS question_ordinal,base.effect_id,base.access_scope_digest,
                   base.created_at,base.owner_id AS object_id,base.candidate_entry_id,
                   base.candidate_entry_version_id,
                   CASE WHEN q.recent THEN base.observed_time END AS source_time,base.seeded,
                   base.owner_id=ANY(q.named_ids) AS named,
                   array_position(%s::text[],base.candidate_entry_version_id) AS retained_rank,
                   base.dimension_vector,base.lexical_vector
            FROM candidate_ids eligible JOIN base
              ON base.effect_id=eligible.effect_id
             AND base.candidate_entry_version_id=eligible.candidate_entry_version_id
            JOIN queries q ON q.ordinal=eligible.ordinal
            WHERE q.recent OR base.candidate_entry_version_id=ANY(%s::text[]) OR base.seeded
               OR base.owner_id=ANY(q.named_ids)
               OR base.entry_grounded && q.named_ids
               OR base.entry_contextual && q.named_ids
               OR (q.query<>'' AND base.lexical_vector @@ q.tsq)
        ), priority_candidates AS MATERIALIZED (
            -- Every row in the boundary peer group remains eligible. A lower
            -- leading-key group cannot enter top-N regardless of lexical score.
            SELECT eligible_candidates.*,rank() OVER (
                PARTITION BY question_ordinal ORDER BY source_time DESC NULLS LAST,
                retained_rank ASC NULLS LAST,named DESC,seeded DESC
            ) AS priority_rank FROM eligible_candidates
        ), scored_candidates AS MATERIALIZED (
            SELECT chosen.question_ordinal,chosen.effect_id,chosen.access_scope_digest,
                   chosen.created_at,chosen.object_id,chosen.candidate_entry_id,
                   chosen.candidate_entry_version_id,chosen.source_time,chosen.seeded,chosen.named,
                   CASE WHEN q.tsq IS NULL OR chosen.dimension_vector @@ q.tsq
                        THEN ts_rank_cd(chosen.dimension_vector,q.tsq)
                        ELSE 0::real END AS dimension_rank,
                   ts_rank_cd(chosen.lexical_vector,q.tsq) AS lexical_rank,chosen.retained_rank
            FROM priority_candidates chosen JOIN queries q ON q.ordinal=chosen.question_ordinal
            WHERE chosen.priority_rank<=%s
        ), ranked AS (
            SELECT scored_candidates.*,row_number() OVER (
                PARTITION BY question_ordinal ORDER BY
                source_time DESC NULLS LAST,retained_rank ASC NULLS LAST,
                named DESC,seeded DESC,lexical_rank DESC,dimension_rank DESC,created_at DESC,
                access_scope_digest,object_id,candidate_entry_id
            ) AS question_rank
            FROM scored_candidates
        )
        SELECT ranked.question_ordinal,ranked.effect_id,ranked.access_scope_digest,
               ranked.created_at,ranked.object_id,object.object_kind,
               object.object_version AS target_object_version,
               object.display_name AS canonical_name,object.authorized_aliases AS object_aliases,
               ranked.candidate_entry_id,ranked.candidate_entry_version_id,ranked.source_time,
               ranked.seeded,ranked.named,ranked.dimension_rank,ranked.lexical_rank,
               ranked.question_rank
        FROM ranked JOIN visible_objects object ON object.object_id=ranked.object_id
        WHERE question_rank<=%s
        ORDER BY question_ordinal,question_rank
        """,
        (
            json.dumps(queries),
            str(tenant_id),
            snapshot.frozen_at,
            snapshot.object_cutoff_version,
            None if owner_object_ids is None else list(owner_object_ids),
            None if owner_object_ids is None else list(owner_object_ids),
            str(tenant_id),
            snapshot.object_cutoff_version,
            str(tenant_id),
            snapshot.object_cutoff_version,
            str(tenant_id),
            str(principal.principal_id),
            sorted(principal.compartments),
            snapshot.evidence_cutoff_sequence,
            str(tenant_id),
            snapshot.object_cutoff_version,
            snapshot.object_cutoff_version,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            snapshot.object_cutoff_version,
            str(principal.principal_id),
            sorted(principal.compartments),
            [str(seed) for seed in seeds],
            any(q["recent"] for q in queries),
            list(versions),
            str(tenant_id),
            list(versions),
            list(versions),
            MAX_QUESTION_STATE_ENTRIES * 4,
            MAX_QUESTION_STATE_ENTRIES * 4,
        ),
    )
    rows = list(cursor.fetchall())
    if not rows:
        return []
    # Rank narrow entry/head references. A head can carry a large formation context;
    # copying it through every entry/question multiplies sorting and decoding work.
    # Hydrate each selected head once, then share its immutable values across rows.
    cursor.execute(
        "SELECT * FROM semantic_runs.object_local_state_effects "
        "WHERE tenant_id=%s AND effect_id=ANY(%s)",
        (str(tenant_id), list(dict.fromkeys(row["effect_id"] for row in rows))),
    )
    heads = {row["effect_id"]: row for row in cursor.fetchall()}
    return [{**heads[row["effect_id"]], **row} for row in rows]


class ObjectLocalStateAffectedVersion(Contract):
    object_id: ObjectId
    state_version: Annotated[int, Field(ge=1)]
    effect_digest: Digest
    is_current: bool


class ObjectLocalStateStore(Protocol):
    @property
    def semantic_search_enabled(self) -> bool: ...

    def load(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
    ) -> ObjectLocalStateSnapshot: ...

    def load_selected(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        *,
        entry_version_ids: tuple[str, ...],
        context_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateSnapshot: ...

    def prepare_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        signals: "tuple[StateEntryRoutingSignal, ...]",
        *,
        direct_object_ids: tuple[ObjectId, ...],
        protected_entry_handles: tuple[ObjectLocalStateEntryHandle, ...] = (),
        governing_object_ids: tuple[ObjectId, ...] = (),
        previous: _PreparedAssimilationState | None = None,
    ) -> tuple[ObjectLocalStateSnapshot, _PreparedAssimilationState]: ...

    def materialize_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        *,
        entry_version_ids: tuple[str, ...] = (),
        direct_object_ids: tuple[ObjectId, ...] = (),
        previous: _PreparedAssimilationState,
    ) -> tuple[ObjectLocalStateSnapshot, _PreparedAssimilationState]: ...

    def hydrate_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        entry_version_ids: tuple[str, ...],
        *,
        previous: _PreparedAssimilationState,
    ) -> tuple[tuple[ObjectLocalStateEntryRecord, ...], _PreparedAssimilationState]: ...

    def discover_referenced_active(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        referenced_object_ids: tuple[ObjectId, ...],
        *,
        exclude_object_ids: tuple[ObjectId, ...] = (),
    ) -> tuple[ObjectId, ...]: ...

    def load_referenced_active(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        referenced_object_ids: tuple[ObjectId, ...],
        *,
        exclude_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateSnapshot: ...

    def owners_for_entries(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        handles: tuple[ObjectLocalStateEntryHandle, ...],
        *,
        governing_object_ids: tuple[ObjectId, ...] = (),
        corrected_evidence_ids: tuple[EvidenceId, ...] = (),
    ) -> tuple[ObjectId, ...]: ...

    def search(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        question: str,
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        candidate_entry_version_ids: tuple[str, ...] = (),
        embedding_discovery: bool = True,
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
    ) -> ObjectLocalStateSnapshot: ...

    def search_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        questions: tuple[str, ...],
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        embedding_discovery: bool = True,
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
    ) -> tuple[ObjectLocalStateSnapshot, ...]: ...

    def apply_effects(
        self,
        tenant_id: TenantId,
        semantic_run_id: RunId,
        principal: PrincipalContext,
        effects: tuple[ObjectLocalStateEffect, ...],
        *,
        supports: tuple[ObjectLocalStateSupportMutation, ...] = (),
        write_authority: Literal["observed", "synthesized"] = "observed",
        observed_through_sequence: int | None = None,
        observed_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateReceipt: ...

    def load_version(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        object_id: ObjectId,
        state_version: int,
    ) -> ObjectLocalStateRecord | None: ...

    def load_history(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        current_state: ObjectLocalStateRecord,
        *,
        max_candidates: int = 256,
        before: datetime | None = None,
    ) -> tuple[ObjectLocalStateRecord, ...]: ...

    def affected_by_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
    ) -> tuple[ObjectLocalStateAffectedVersion, ...]: ...


class PostgresObjectLocalStateStore:
    """Append-only, access-scoped Object State with independently evidenced entries."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        embedding_transport: EmbeddingTransport | None = None,
        read_connect: ConnectionFactory | None = None,
        in_write_transaction: Callable[[], bool] | None = None,
    ) -> None:
        self._connect = connect
        self._read_connect = read_connect or connect
        self._clock = clock or SystemClock()
        self._embedding_transport = embedding_transport
        self._in_write_transaction = in_write_transaction or (lambda: False)

    def _prepare_read(self, cursor: Any) -> None:
        if not self._in_write_transaction():
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")

    @property
    def semantic_search_enabled(self) -> bool:
        return self._embedding_transport is not None

    def lookup_answers(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        question: str,
        *,
        entry_version_id: str | None = None,
        all_current: bool = False,
        entry_version_ids: tuple[str, ...] = (),
        object_ids: tuple[ObjectId, ...] = (),
    ) -> tuple[StoredStateAnswer, ...]:
        """Exact question/explicit-version lookup without retrieval or inference.

        Only current heads qualify. The normal State reader authorizes the complete
        establishing support (including synthesized ancestors) before exposing text.
        Multiple visible matches remain ambiguous; callers must not pick the first.
        """
        if (
            principal.tenant_id != tenant_id
            or _access_scope_digest(principal) != snapshot.access_scope_digest
        ):
            raise ObjectLocalStateConflict("State answer access scope changed")
        normalized = " ".join(re.findall(r"\w+", question.casefold()))
        if (
            not normalized
            and entry_version_id is None
            and not all_current
            and not entry_version_ids
        ):
            return ()
        selected_ids = entry_version_ids or (
            () if entry_version_id is None else (entry_version_id,)
        )
        with self._read_connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            self._prepare_read(cursor)
            scoped_ids: tuple[ObjectId, ...] = ()
            if object_ids:
                scoped_ids, representatives = visible_identity_families(
                    cursor,
                    tenant_id,
                    principal,
                    object_ids,
                    snapshot.object_cutoff_version,
                    snapshot.evidence_cutoff_sequence,
                )
                if not set(object_ids) <= representatives.keys():
                    raise ObjectLocalStateConflict("State question identity is inaccessible")
            cursor.execute(
                """
                WITH candidates AS MATERIALIZED (
                    SELECT entry_version_id, object_id, access_scope_digest
                    FROM semantic_runs.object_local_state_entry_versions
                    WHERE tenant_id=%s AND dimension IS NOT NULL AND statement IS NOT NULL
                      AND (%s::text[]='{}'::text[] OR object_id=ANY(%s))
                      AND CASE WHEN %s THEN TRUE
                        WHEN %s::text[] <> '{}'::text[] THEN entry_version_id=ANY(%s)
                        ELSE trim(regexp_replace(
                          lower(dimension),'[^[:alnum:]_]+',' ','g'))=%s END
                ), heads AS (
                    SELECT DISTINCT ON (object_id, access_scope_digest)
                           tenant_id,object_id,access_scope_digest,active_entry_version_ids,state_version
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id=%s AND created_at<=%s AND object_version<=%s
                      AND state_contract_version=2
                      AND (object_id,access_scope_digest) IN
                          (SELECT object_id,access_scope_digest FROM candidates)
                    ORDER BY object_id, access_scope_digest, state_version DESC
                )
                SELECT DISTINCT entry.entry_version_id, heads.object_id, object.canonical_name
                FROM heads
                JOIN candidates entry
                  ON entry.object_id=heads.object_id
                 AND entry.access_scope_digest=heads.access_scope_digest
                 AND entry.entry_version_id=ANY(heads.active_entry_version_ids)
                JOIN objects.objects object
                  ON object.tenant_id=heads.tenant_id AND object.object_id=heads.object_id
                WHERE objects.identity_visible(object.tenant_id,object.object_id,%s,%s::text[])
                  AND object.created_registry_version<=%s
                ORDER BY entry.entry_version_id
                """,
                (
                    str(tenant_id),
                    list(scoped_ids),
                    list(scoped_ids),
                    all_current,
                    list(selected_ids),
                    list(selected_ids),
                    normalized,
                    str(tenant_id),
                    snapshot.frozen_at,
                    snapshot.object_cutoff_version,
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    snapshot.object_cutoff_version,
                ),
            )
            rows = visible_identity_rows(
                cursor, cursor.fetchall(), tenant_id, principal, snapshot.evidence_cutoff_sequence
            )
            if not rows:
                return ()
            visible = _visible_entry_records_at_snapshot(
                cursor,
                tenant_id,
                principal,
                snapshot,
                tuple(row["entry_version_id"] for row in rows),
            )
            by_id = {entry.entry_version_id: entry for entry in visible}
            return tuple(
                StoredStateAnswer(
                    object_id=ObjectId(row["object_id"]),
                    canonical_name=row["canonical_name"],
                    entry=by_id[row["entry_version_id"]],
                )
                for row in rows
                if row["entry_version_id"] in by_id
            )

    def load(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        *,
        selected_entry_version_ids: tuple[str, ...] | None = None,
        context_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateSnapshot:
        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if len(object_ids) != len(set(object_ids)):
            raise ObjectLocalStateConflict("Object-local state target IDs must be unique")
        if not object_ids and not context_object_ids:
            return ObjectLocalStateSnapshot(access_scope_digest=snapshot.access_scope_digest)
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            requested = set(object_ids)
            object_ids, representatives = visible_identity_families(
                cursor, tenant_id, principal, object_ids, snapshot.object_cutoff_version
            )
            if not requested <= representatives.keys():
                raise ObjectLocalStateConflict("Object-local state identity is inaccessible")
            cursor.execute(
                """
                SELECT object.object_id, object.object_version, object.object_kind,
                       object.canonical_name,
                       COALESCE(aliases.aliases, ARRAY[]::text[]) AS aliases
                FROM objects.objects AS object
                LEFT JOIN LATERAL (
                    SELECT array_agg(alias.alias ORDER BY alias.normalized_alias) AS aliases
                    FROM objects.object_aliases AS alias
                    WHERE alias.tenant_id = object.tenant_id
                      AND alias.object_id = object.object_id
                      AND alias.created_registry_version <= %s
                ) AS aliases ON TRUE
                WHERE object.tenant_id = %s
                  AND object.object_id = ANY(%s)
                  AND object.object_version <= %s
                  AND object.created_registry_version <= %s
                ORDER BY object.object_id
                """,
                (
                    snapshot.object_cutoff_version,
                    str(tenant_id),
                    [str(item) for item in object_ids],
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                ),
            )
            object_rows = visible_identity_rows(
                cursor, cursor.fetchall(), tenant_id, principal, snapshot.evidence_cutoff_sequence
            )
            if len(object_rows) != len(object_ids):
                raise ObjectLocalStateConflict(
                    "Object-local state target is absent, merged, or outside the frozen snapshot"
                )
            cursor.execute(
                """SELECT DISTINCT ON (object_id) *
                   FROM semantic_runs.object_local_state_effects
                   WHERE tenant_id=%s AND object_id=ANY(%s)
                     AND access_scope_digest=%s AND created_at<=%s
                   ORDER BY object_id,state_version DESC""",
                (
                    str(tenant_id),
                    list(object_ids),
                    snapshot.access_scope_digest,
                    snapshot.frozen_at,
                ),
            )
            state_rows = {row["object_id"]: row for row in cursor.fetchall()}
            entry_ids = tuple(
                dict.fromkeys(
                    version
                    for row in state_rows.values()
                    if int(row.get("state_contract_version", 1)) == 2
                    for version in row["active_entry_version_ids"]
                )
            )
            conflicts = (
                _visible_entry_conflicts_at_snapshot(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    entry_ids,
                )
                if selected_entry_version_ids is not None
                else ()
            )
            selected_ids = (
                entry_ids
                if selected_entry_version_ids is None
                else tuple(
                    version for version in entry_ids if version in set(selected_entry_version_ids)
                )
            )
            visible_entries = {
                entry.entry_version_id: entry
                for entry in (
                    _visible_entry_records_at_snapshot(
                        cursor, tenant_id, principal, snapshot, selected_ids
                    )
                    if selected_ids
                    else ()
                )
            }
            targets: list[ObjectLocalStateTarget] = []
            for object_row in object_rows:
                object_id = ObjectId(object_row["object_id"])
                object_version = int(object_row["object_version"])
                state_row = state_rows.get(object_id)
                current = None
                write_scope: ObjectLocalStateWriteScope = "direct"
                if state_row is not None:
                    if int(state_row.get("state_contract_version", 1)) == 1:
                        evidence_ids = tuple(
                            EvidenceId(item) for item in state_row["supporting_evidence_ids"]
                        )
                        if _evidence_visible_at_snapshot(
                            cursor,
                            tenant_id,
                            principal,
                            snapshot,
                            evidence_ids,
                        ):
                            current = _state_record(state_row)
                    else:
                        current = _state_record(
                            state_row,
                            active_entries=tuple(
                                sorted(
                                    (
                                        visible_entries[version]
                                        for version in state_row["active_entry_version_ids"]
                                        if version in visible_entries
                                    ),
                                    key=lambda entry: entry.entry_id,
                                )
                            ),
                            active_entry_conflicts=(
                                tuple(
                                    item
                                    for item in conflicts
                                    if item.entry_version_id
                                    in state_row["active_entry_version_ids"]
                                )
                                if selected_entry_version_ids is not None
                                else None
                            ),
                        )
                else:
                    cursor.execute(
                        """
                        SELECT DISTINCT ON (access_scope_digest) *
                        FROM semantic_runs.object_local_state_effects
                        WHERE tenant_id = %s
                          AND object_id = %s
                          AND state_contract_version = 2
                          AND access_scope_digest <> %s
                          AND created_at <= %s
                        ORDER BY access_scope_digest, state_version DESC
                        """,
                        (
                            str(tenant_id),
                            str(object_id),
                            snapshot.access_scope_digest,
                            snapshot.frozen_at,
                        ),
                    )
                    candidates = sorted(
                        cursor.fetchall(), key=lambda row: row["created_at"], reverse=True
                    )
                    for candidate in candidates:
                        foreign_ids = tuple(candidate["active_entry_version_ids"])
                        candidate_conflicts = (
                            _visible_entry_conflicts_at_snapshot(
                                cursor,
                                tenant_id,
                                principal,
                                snapshot,
                                foreign_ids,
                            )
                            if selected_entry_version_ids is not None
                            else ()
                        )
                        selected_foreign = (
                            foreign_ids
                            if selected_entry_version_ids is None
                            else tuple(
                                version
                                for version in foreign_ids
                                if version in set(selected_entry_version_ids)
                            )
                        )
                        candidate_entries = (
                            _visible_entry_records_at_snapshot(
                                cursor,
                                tenant_id,
                                principal,
                                snapshot,
                                selected_foreign,
                            )
                            if selected_foreign
                            else ()
                        )
                        if candidate_entries or candidate_conflicts:
                            state_row = candidate
                            current = _state_record(
                                candidate,
                                active_entries=candidate_entries,
                                active_entry_conflicts=(
                                    candidate_conflicts
                                    if selected_entry_version_ids is not None
                                    else None
                                ),
                            )
                            write_scope = "visible_support_only"
                            break
                targets.append(
                    ObjectLocalStateTarget(
                        object_id=object_id,
                        representative_object_id=(
                            representatives[object_id]
                            if representatives[object_id] != object_id
                            else None
                        ),
                        object_version=object_version,
                        object_kind=ObjectKind(object_row["object_kind"]),
                        canonical_name=object_row["canonical_name"],
                        aliases=tuple(object_row["aliases"]),
                        write_scope=write_scope,
                        state_complete=selected_entry_version_ids is None,
                        state_access_scope_digest=(
                            None if state_row is None else state_row["access_scope_digest"]
                        ),
                        current=current,
                    )
                )
            frozen_targets = tuple(targets)
            return ObjectLocalStateSnapshot(
                access_scope_digest=snapshot.access_scope_digest,
                targets=frozen_targets,
                context_objects=_state_context_objects(
                    cursor,
                    tenant_id,
                    snapshot,
                    frozen_targets,
                    principal,
                    extra_object_ids=context_object_ids,
                ),
            )

    def load_selected(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        *,
        entry_version_ids: tuple[str, ...],
        context_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateSnapshot:
        """Read selected bodies plus all authorized current conflict metadata.

        Full membership remains a publication precondition. Untouched entries are
        represented only by exact conflict keys; they are never issued as handles.
        """
        return self.load(
            tenant_id,
            principal,
            snapshot,
            object_ids,
            selected_entry_version_ids=entry_version_ids,
            context_object_ids=context_object_ids,
        )

    def discover_referenced_active(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        referenced_object_ids: tuple[ObjectId, ...],
        *,
        exclude_object_ids: tuple[ObjectId, ...] = (),
    ) -> tuple[ObjectId, ...]:
        """Find readable origin owners without hydrating State during graph traversal.

        An owner is selected only through a matching entry in its frozen active head
        and that entry's complete current-authorized support. IDs do not grant write
        authority; callers load complete State after owner discovery reaches its fixed point.
        Exclusions name exact origin owners, preserving immutable family ownership.
        """
        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if not referenced_object_ids:
            return ()
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            references = visible_identity_family_members(
                cursor,
                tenant_id,
                principal,
                referenced_object_ids,
                snapshot.object_cutoff_version,
                snapshot.evidence_cutoff_sequence,
            )
            if not references:
                return ()
            cursor.execute(
                """
                WITH latest AS (
                    SELECT DISTINCT ON (effect.object_id)
                           effect.tenant_id, effect.object_id, effect.active_entry_version_ids
                    FROM semantic_runs.object_local_state_effects AS effect
                    WHERE effect.tenant_id = %s
                      AND effect.access_scope_digest = %s
                      AND effect.state_contract_version = 2
                      AND effect.created_at <= %s
                      AND NOT (effect.object_id = ANY(%s))
                    ORDER BY effect.object_id, effect.state_version DESC
                )
                SELECT membership.entry_version_id
                FROM latest
                JOIN objects.objects AS object
                  ON object.tenant_id = latest.tenant_id
                 AND object.object_id = latest.object_id
                 AND object.object_version <= %s
                 AND object.created_registry_version <= %s
                JOIN LATERAL unnest(latest.active_entry_version_ids)
                     AS membership(entry_version_id) ON TRUE
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id = latest.tenant_id
                 AND entry.entry_version_id = membership.entry_version_id
                 AND (entry.grounded_object_ids && %s::text[]
                      OR entry.contextual_object_ids && %s::text[])
                ORDER BY latest.object_id, membership.entry_version_id
                """,
                (
                    str(tenant_id),
                    snapshot.access_scope_digest,
                    snapshot.frozen_at,
                    [str(item) for item in exclude_object_ids],
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                    [str(item) for item in references],
                    [str(item) for item in references],
                ),
            )
            versions = tuple(dict.fromkeys(row["entry_version_id"] for row in cursor.fetchall()))
            return _visible_entry_owner_ids(cursor, tenant_id, principal, snapshot, versions)

    def owners_for_entries(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        handles: tuple[ObjectLocalStateEntryHandle, ...],
        *,
        governing_object_ids: tuple[ObjectId, ...] = (),
        corrected_evidence_ids: tuple[EvidenceId, ...] = (),
    ) -> tuple[ObjectId, ...]:
        """Find authorized retained/governing/correction owners without State text."""
        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if not handles and not governing_object_ids:
            return ()
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            governing = visible_identity_family_members(
                cursor,
                tenant_id,
                principal,
                governing_object_ids,
                snapshot.object_cutoff_version,
                snapshot.evidence_cutoff_sequence,
            )
            cursor.execute(
                """WITH heads AS (
                    SELECT DISTINCT ON (object_id,access_scope_digest)
                           tenant_id,object_id,active_entry_version_ids
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id=%s AND created_at<=%s AND state_contract_version=2
                    ORDER BY object_id,access_scope_digest,state_version DESC
                )
                SELECT DISTINCT entry.entry_version_id
                FROM heads
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id=heads.tenant_id
                 AND entry.entry_version_id=ANY(heads.active_entry_version_ids)
                JOIN objects.objects AS object
                  ON object.tenant_id=heads.tenant_id AND object.object_id=heads.object_id
                WHERE (entry.entry_id=ANY(%s) OR
                       (object.object_id=ANY(%s) AND
                        (entry.formation_mode='synthesized' OR %s)))
                  AND object.object_version<=%s AND object.created_registry_version<=%s
                ORDER BY entry.entry_version_id""",
                (
                    str(tenant_id),
                    snapshot.frozen_at,
                    [handle.token for handle in handles],
                    list(governing),
                    bool(corrected_evidence_ids),
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                ),
            )
            versions = tuple(row["entry_version_id"] for row in cursor.fetchall())
            return _visible_entry_owner_ids(
                cursor,
                tenant_id,
                principal,
                snapshot,
                versions,
                required_handles=handles,
                corrected_evidence_ids=corrected_evidence_ids,
            )

    def load_referenced_active(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        referenced_object_ids: tuple[ObjectId, ...],
        *,
        exclude_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateSnapshot:
        """Load all visible active beliefs that explicitly reference directly touched Objects."""

        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if not referenced_object_ids:
            return ObjectLocalStateSnapshot(access_scope_digest=snapshot.access_scope_digest)
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            referenced_object_ids = visible_identity_family_members(
                cursor,
                tenant_id,
                principal,
                referenced_object_ids,
                snapshot.object_cutoff_version,
            )
            if not referenced_object_ids:
                return ObjectLocalStateSnapshot(access_scope_digest=snapshot.access_scope_digest)
            cursor.execute(
                """
                WITH latest AS (
                    SELECT DISTINCT ON (effect.object_id) effect.*
                    FROM semantic_runs.object_local_state_effects AS effect
                    WHERE effect.tenant_id = %s
                      AND effect.access_scope_digest = %s
                      AND effect.state_contract_version = 2
                      AND effect.created_at <= %s
                      AND NOT (effect.object_id = ANY(%s))
                    ORDER BY effect.object_id, effect.state_version DESC
                )
                SELECT latest.*, object.object_kind, object.canonical_name,
                       object.object_version AS target_object_version,
                       membership.entry_version_id
                FROM latest
                JOIN objects.objects AS object
                  ON object.tenant_id = latest.tenant_id
                 AND object.object_id = latest.object_id
                 AND object.object_version <= %s
                JOIN LATERAL unnest(latest.active_entry_version_ids)
                     AS membership(entry_version_id) ON TRUE
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id = latest.tenant_id
                 AND entry.entry_version_id = membership.entry_version_id
                 AND (entry.grounded_object_ids && %s::text[]
                      OR entry.contextual_object_ids && %s::text[])
                WHERE object.created_registry_version <= %s
                ORDER BY latest.object_id, membership.entry_version_id
                """,
                (
                    str(tenant_id),
                    snapshot.access_scope_digest,
                    snapshot.frozen_at,
                    [str(item) for item in exclude_object_ids],
                    snapshot.object_cutoff_version,
                    [str(item) for item in referenced_object_ids],
                    [str(item) for item in referenced_object_ids],
                    snapshot.object_cutoff_version,
                ),
            )
            rows = visible_identity_rows(
                cursor, cursor.fetchall(), tenant_id, principal, snapshot.evidence_cutoff_sequence
            )
            grouped: dict[ObjectId, tuple[dict[str, Any], list[str]]] = {}
            for row in rows:
                object_id = ObjectId(row["object_id"])
                if object_id not in grouped:
                    grouped[object_id] = (row, [])
                grouped[object_id][1].append(row["entry_version_id"])
            selected_entry_ids = tuple(dict.fromkeys(row["entry_version_id"] for row in rows))
            visible_entries = {
                entry.entry_version_id: entry
                for entry in (
                    _visible_entry_records_at_snapshot(
                        cursor, tenant_id, principal, snapshot, selected_entry_ids
                    )
                    if selected_entry_ids
                    else ()
                )
            }
            representatives = visible_identity_representatives(
                cursor, tenant_id, principal, tuple(grouped), snapshot.object_cutoff_version
            )
            targets = []
            for object_id, (effect, entry_ids) in grouped.items():
                visible = tuple(
                    sorted(
                        (
                            visible_entries[version]
                            for version in entry_ids
                            if version in visible_entries
                        ),
                        key=lambda entry: entry.entry_id,
                    )
                )
                if not visible:
                    continue
                cursor.execute(
                    """
                    SELECT alias
                    FROM objects.object_aliases
                    WHERE tenant_id = %s AND object_id = %s
                      AND created_registry_version <= %s
                      AND objects.identity_alias_visible(
                          tenant_id,object_id,normalized_alias,%s,%s::text[])
                    ORDER BY normalized_alias
                    """,
                    (
                        str(tenant_id),
                        str(object_id),
                        snapshot.object_cutoff_version,
                        str(principal.principal_id),
                        sorted(principal.compartments),
                    ),
                )
                targets.append(
                    ObjectLocalStateTarget(
                        object_id=object_id,
                        representative_object_id=(
                            representatives[object_id]
                            if representatives[object_id] != object_id
                            else None
                        ),
                        object_version=int(effect["target_object_version"]),
                        object_kind=ObjectKind(effect["object_kind"]),
                        canonical_name=effect["canonical_name"],
                        aliases=tuple(row["alias"] for row in cursor.fetchall()),
                        write_scope="affected_existing",
                        state_access_scope_digest=effect["access_scope_digest"],
                        current=_state_record(effect, active_entries=visible),
                    )
                )
            frozen_targets = tuple(targets)
            return ObjectLocalStateSnapshot(
                access_scope_digest=snapshot.access_scope_digest,
                targets=frozen_targets,
                context_objects=_state_context_objects(
                    cursor, tenant_id, snapshot, frozen_targets, principal
                ),
            )

    def prepare_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        signals: "tuple[StateEntryRoutingSignal, ...]",
        *,
        direct_object_ids: tuple[ObjectId, ...],
        protected_entry_handles: tuple[ObjectLocalStateEntryHandle, ...] = (),
        governing_object_ids: tuple[ObjectId, ...] = (),
        previous: _PreparedAssimilationState | None = None,
    ) -> tuple[ObjectLocalStateSnapshot, _PreparedAssimilationState]:
        """Recall one exact candidate union; the existing final router selects once.

        Raw Unicode word overlap is a conservative superset of name-masked final
        matching. Compact support closure also recalls inherited provenance and
        corrections. Nothing is ranked or capped before authorization. In particular,
        a source's unrelated seeded entries cannot crowd out another source's winner.
        Preparation is only reusable inside the caller's freshly checked workspace;
        a changed canonical/authority dependency must discard ``previous``.
        """
        from fyralis.semantic_loop.state_entry_routing import _tokens

        if (
            principal.tenant_id != tenant_id
            or _access_scope_digest(principal) != snapshot.access_scope_digest
        ):
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if previous is not None and (
            previous.tenant_id != tenant_id
            or previous.principal != principal
            or previous.snapshot != snapshot
        ):
            previous = None
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            if previous is None:
                cursor.execute(
                    """SELECT DISTINCT ON (effect.object_id,effect.access_scope_digest)
                              effect.object_id,effect.access_scope_digest,effect.effect_id,
                              effect.active_entry_version_ids,effect.created_at
                       FROM semantic_runs.object_local_state_effects effect
                       JOIN objects.objects object ON object.tenant_id=effect.tenant_id
                            AND object.object_id=effect.object_id
                       WHERE effect.tenant_id=%s AND effect.created_at<=%s
                         AND effect.state_contract_version=2 AND effect.object_version<=%s
                         AND object.created_registry_version<=%s
                       ORDER BY effect.object_id,effect.access_scope_digest,
                                effect.state_version DESC""",
                    (
                        str(tenant_id),
                        snapshot.frozen_at,
                        snapshot.object_cutoff_version,
                        snapshot.object_cutoff_version,
                    ),
                )
                heads = tuple(cursor.fetchall())
                versions = tuple(
                    sorted(
                        {version for head in heads for version in head["active_entry_version_ids"]}
                    )
                )
                compact = _active_entry_rows(
                    cursor, tenant_id, versions, include_content=False, include_statement=True
                )
                rows = {row["entry_version_id"]: row for row in compact}
                words: dict[str, set[str]] = {}
                owners: dict[ObjectId, set[str]] = {}
                relationships: dict[ObjectId, set[str]] = {}
                evidence: dict[EvidenceId, set[str]] = {}
                for version, row in rows.items():
                    owners.setdefault(ObjectId(row["object_id"]), set()).add(version)
                    for word in _tokens(row["dimension"] or "", None) | _tokens(
                        row["statement"], None
                    ):
                        words.setdefault(word, set()).add(version)
                    for oid in (
                        *row["support_grounded_object_ids"],
                        *(row.get("contextual_object_ids") or ()),
                    ):
                        relationships.setdefault(ObjectId(oid), set()).add(version)
                    for eid in row["support_evidence_ids"]:
                        evidence.setdefault(EvidenceId(eid), set()).add(version)
                previous = _PreparedAssimilationState(
                    tenant_id,
                    principal,
                    snapshot,
                    heads,
                    rows,
                    words,
                    owners,
                    relationships,
                    evidence,
                    {row["entry_id"]: version for version, row in rows.items()},
                    frozenset(),
                    {},
                    {},
                    {},
                    {},
                    frozenset(),
                    {},
                    {},
                )
            nominated: set[str] = set()
            for signal in signals:
                for word in _tokens(signal.text, None):
                    nominated.update(previous.words.get(word, ()))
                for oid in signal.object_ids:
                    nominated.update(previous.owners.get(oid, ()))
                    nominated.update(previous.relationships.get(oid, ()))
                for eid in (*signal.evidence_ids, *signal.corrected_evidence_ids):
                    nominated.update(previous.evidence.get(eid, ()))
            for handle in protected_entry_handles:
                if (version := previous.handles.get(handle.token)) is not None:
                    nominated.add(version)
            governing = set(governing_object_ids)
            nominated.update(
                version
                for version, row in previous.rows.items()
                if row["object_id"] in governing and row["formation_mode"] == "synthesized"
            )
            missing = tuple(sorted(nominated - previous.loaded_versions))
            entries = dict(previous.entries)
            representatives = dict(previous.representatives)
            if missing:
                light, authorized = _visible_routing_entry_records(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    [previous.rows[version] for version in missing],
                )
                entries.update((entry.entry_version_id, entry) for entry in light)
                representatives.update(authorized)
            # Head choice is compact identity/scope metadata, not a request to
            # project every candidate owner's labels/conflicts into the model.
            missing_direct = tuple(oid for oid in direct_object_ids if oid not in representatives)
            if missing_direct:
                representatives.update(
                    visible_identity_representatives(
                        cursor,
                        tenant_id,
                        principal,
                        missing_direct,
                        snapshot.object_cutoff_version,
                        snapshot.evidence_cutoff_sequence,
                    )
                )
            eligible_heads = [
                head
                for head in previous.heads
                if head["object_id"] in representatives
                and (
                    head["object_id"] in direct_object_ids
                    or set(head["active_entry_version_ids"]) & nominated & entries.keys()
                )
            ]
            chosen: dict[ObjectId, dict[str, Any]] = {}
            for head in sorted(
                eligible_heads,
                key=lambda row: (
                    row["access_scope_digest"] != snapshot.access_scope_digest,
                    -row["created_at"].timestamp(),
                    row["effect_id"],
                ),
            ):
                chosen.setdefault(ObjectId(head["object_id"]), head)
            selectable = frozenset(
                version
                for head in chosen.values()
                for version in head["active_entry_version_ids"]
                if version in nominated and version in entries
            )
            discovery_cache = dict(previous.discovery_cache)
            for version in (nominated & entries.keys()) - discovery_cache.keys():
                discovery_cache[version] = DiscoveredStateEntry(
                    object_id=ObjectId(previous.rows[version]["object_id"]),
                    entry=entries[version],
                    is_current=True,
                )
            prepared = _PreparedAssimilationState(
                previous.tenant_id,
                previous.principal,
                previous.snapshot,
                previous.heads,
                previous.rows,
                previous.words,
                previous.owners,
                previous.relationships,
                previous.evidence,
                previous.handles,
                previous.loaded_versions | nominated,
                entries,
                previous.full_entries,
                representatives,
                chosen,
                selectable,
                previous.header_cache,
                discovery_cache,
            )
            protected_owners = {
                ObjectId(previous.rows[version]["object_id"])
                for handle in protected_entry_handles
                if (version := previous.handles.get(handle.token)) in entries
            }
            governing_synthesized = {
                ObjectId(previous.rows[version]["object_id"])
                for version in nominated & entries.keys()
                if previous.rows[version]["object_id"] in governing
                and previous.rows[version]["formation_mode"] == "synthesized"
            }
            header_owners = tuple(
                sorted(set(direct_object_ids) | protected_owners | governing_synthesized, key=str)
            )
            selected, prepared = self._materialize_assimilation_heads(
                cursor,
                tenant_id,
                principal,
                snapshot,
                header_owners,
                (),
                direct_object_ids,
                prepared,
            )
            discoveries = tuple(discovery_cache[v] for v in sorted(nominated) if v in entries)
            foreign = any(hit.entry.entry_version_id not in selectable for hit in discoveries)
            return selected.model_copy(
                update={
                    "discovered_entries": discoveries,
                    "selection_truncated": foreign,
                    "discovery_omissions": (
                        ("additional_authorized_state_scopes_not_in_current_mutation_head",)
                        if foreign
                        else ()
                    ),
                }
            ), prepared

    def materialize_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        *,
        entry_version_ids: tuple[str, ...] = (),
        direct_object_ids: tuple[ObjectId, ...] = (),
        previous: _PreparedAssimilationState,
    ) -> tuple[ObjectLocalStateSnapshot, _PreparedAssimilationState]:
        """Materialize only final selected owners, using the one authorized corpus."""
        if (
            previous.tenant_id != tenant_id
            or previous.principal != principal
            or previous.snapshot != snapshot
            or _access_scope_digest(principal) != snapshot.access_scope_digest
        ):
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if not set(entry_version_ids) <= previous.selectable_versions:
            raise ObjectLocalStateConflict("selected State version is outside its mutation head")
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            return self._materialize_assimilation_heads(
                cursor,
                tenant_id,
                principal,
                snapshot,
                object_ids,
                entry_version_ids,
                direct_object_ids,
                previous,
            )

    def _materialize_assimilation_heads(
        self,
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        object_ids: tuple[ObjectId, ...],
        entry_version_ids: tuple[str, ...],
        direct_object_ids: tuple[ObjectId, ...],
        previous: _PreparedAssimilationState,
    ) -> tuple[ObjectLocalStateSnapshot, _PreparedAssimilationState]:
        wanted = tuple(sorted(set(object_ids), key=str))
        if not wanted:
            return (
                ObjectLocalStateSnapshot(
                    access_scope_digest=snapshot.access_scope_digest,
                ),
                previous,
            )
        keys = {
            oid: (oid, str(head["access_scope_digest"]), str(head["effect_id"]))
            if (head := previous.chosen_heads.get(oid)) is not None
            else (oid, "", "")
            for oid in wanted
        }
        headers = dict(previous.header_cache)
        missing = tuple(oid for oid in wanted if keys[oid] not in headers)
        if missing:
            chosen = {
                oid: previous.chosen_heads[oid] for oid in missing if oid in previous.chosen_heads
            }
            cursor.execute(
                "SELECT * FROM semantic_runs.object_local_state_effects "
                "WHERE tenant_id=%s AND effect_id=ANY(%s)",
                (str(tenant_id), [head["effect_id"] for head in chosen.values()]),
            )
            effects = {row["effect_id"]: row for row in cursor.fetchall()}
            cursor.execute(
                """SELECT object.object_id,object.object_kind,object.canonical_name,
                          object.object_version,coalesce(aliases.aliases,'{}'::text[]) AS aliases
                   FROM objects.objects object LEFT JOIN LATERAL (
                       SELECT array_agg(alias.alias ORDER BY alias.normalized_alias) AS aliases
                       FROM objects.object_aliases alias WHERE alias.tenant_id=object.tenant_id
                         AND alias.object_id=object.object_id AND alias.created_registry_version<=%s
                   ) aliases ON TRUE WHERE object.tenant_id=%s AND object.object_id=ANY(%s)
                     AND object.created_registry_version<=%s
                   ORDER BY object.object_id""",
                (
                    snapshot.object_cutoff_version,
                    str(tenant_id),
                    list(missing),
                    snapshot.object_cutoff_version,
                ),
            )
            identities = {
                ObjectId(row["object_id"]): row
                for row in visible_identity_rows(
                    cursor,
                    cursor.fetchall(),
                    tenant_id,
                    principal,
                    snapshot.evidence_cutoff_sequence,
                )
            }
            if set(identities) != set(missing):
                raise ObjectLocalStateConflict(
                    "State target identity is outside the frozen snapshot"
                )
            unknown = tuple(oid for oid in missing if oid not in previous.representatives)
            representatives = dict(previous.representatives)
            if unknown:
                representatives.update(
                    visible_identity_representatives(
                        cursor,
                        tenant_id,
                        principal,
                        unknown,
                        snapshot.object_cutoff_version,
                        snapshot.evidence_cutoff_sequence,
                    )
                )
            versions = {v for head in chosen.values() for v in head["active_entry_version_ids"]}
            compact = [previous.rows[v] for v in versions]
            visible = _visible_evidence_ids(
                cursor,
                tenant_id,
                principal,
                tuple({EvidenceId(e) for row in compact for e in row["support_evidence_ids"]}),
                snapshot,
            )
            conflicts = {
                row["entry_version_id"]: _entry_conflict(
                    row["entry_version_id"],
                    row["dimension"],
                    row["statement"],
                )
                for row in compact
                if set(row["support_evidence_ids"]) <= visible
            }
            for oid in missing:
                identity = identities[oid]
                head = chosen.get(oid)
                current = (
                    None
                    if head is None
                    else _state_record(
                        effects[head["effect_id"]],
                        active_entry_conflicts=tuple(
                            conflicts[v]
                            for v in sorted(head["active_entry_version_ids"])
                            if v in conflicts
                        ),
                    )
                )
                headers[keys[oid]] = ObjectLocalStateTarget(
                    object_id=oid,
                    representative_object_id=(
                        representatives[oid] if representatives.get(oid, oid) != oid else None
                    ),
                    object_version=int(identity["object_version"]),
                    object_kind=ObjectKind(identity["object_kind"]),
                    canonical_name=identity["canonical_name"],
                    aliases=tuple(identity["aliases"] or ()),
                    state_access_scope_digest=None if head is None else head["access_scope_digest"],
                    current=current,
                    state_complete=head is None,
                )
            previous = replace(previous, representatives=representatives)
        direct = set(direct_object_ids)
        selected = set(entry_version_ids)
        targets = []
        for oid in wanted:
            header = headers[keys[oid]]
            current = header.current
            if current is not None:
                entries = tuple(
                    previous.full_entries.get(v, previous.entries[v])
                    for v in sorted(current.active_entry_version_ids)
                    if v in selected and v in previous.entries
                )
                current = current.model_copy(
                    update={
                        "active_entries": entries,
                        "summary": render_object_local_state_entries(entries),
                    }
                )
            targets.append(
                header.model_copy(
                    update={
                        "write_scope": (
                            "direct"
                            if oid in direct
                            and header.state_access_scope_digest
                            in {None, snapshot.access_scope_digest}
                            else "visible_support_only"
                        ),
                        "current": current,
                    }
                )
            )
        prepared = replace(previous, header_cache=headers)
        frozen = tuple(targets)
        # Selected owner labels have already been projected and authorized above.
        # Resolve only additional participants instead of re-reading those owners.
        context_ids = set(_state_context_object_ids(frozen))
        known_context = {
            target.object_id: ObjectLocalStateContextObject(
                object_id=target.object_id,
                object_kind=target.object_kind,
                canonical_name=target.canonical_name,
                aliases=target.aliases,
            )
            for target in frozen
            if target.object_id in context_ids
            and target.object_kind is not None
            and target.canonical_name is not None
        }
        known_context.update(
            (item.object_id, item)
            for item in _state_context_objects(
                cursor,
                tenant_id,
                snapshot,
                frozen,
                principal,
                exclude_object_ids=tuple(known_context),
            )
        )
        return ObjectLocalStateSnapshot(
            access_scope_digest=snapshot.access_scope_digest,
            targets=frozen,
            context_objects=tuple(known_context[oid] for oid in sorted(known_context, key=str)),
        ), prepared

    def hydrate_assimilation_state(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        entry_version_ids: tuple[str, ...],
        *,
        previous: _PreparedAssimilationState,
    ) -> tuple[tuple[ObjectLocalStateEntryRecord, ...], _PreparedAssimilationState]:
        """Replace internal selection projections with fully authorized actual bodies.

        Only the existing router's selected/required entries reach this read. No
        projection may cross the model or admission boundary before this succeeds.
        """
        if (
            previous.tenant_id != tenant_id
            or previous.principal != principal
            or previous.snapshot != snapshot
            or _access_scope_digest(principal) != snapshot.access_scope_digest
        ):
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if not set(entry_version_ids) <= previous.entries.keys():
            raise ObjectLocalStateConflict(
                "selected State candidate is absent from the authorized view"
            )
        full = dict(previous.full_entries)
        missing = tuple(sorted(set(entry_version_ids) - full.keys()))
        if missing:
            with (
                self._read_connect() as connection,
                connection.transaction(),
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                self._prepare_read(cursor)
                actual = _visible_entry_records_at_snapshot(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    missing,
                )
            if {entry.entry_version_id for entry in actual} != set(missing):
                raise ObjectLocalStateConflict("selected State support is no longer readable")
            for entry in actual:
                projection = previous.entries[entry.entry_version_id]
                if _routing_entry_signature(entry) != _routing_entry_signature(projection):
                    raise ObjectLocalStateConflict(
                        "selected State candidate changed before hydration"
                    )
                full[entry.entry_version_id] = entry
        return (
            tuple(full[version] for version in entry_version_ids),
            replace(previous, full_entries=full),
        )

    def search(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        question: str,
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        candidate_entry_version_ids: tuple[str, ...] = (),
        embedding_discovery: bool = True,
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
    ) -> ObjectLocalStateSnapshot:
        """Discover bounded State and historical source pointers at one frozen snapshot."""

        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if len(seed_object_ids) != len(set(seed_object_ids)):
            raise ObjectLocalStateConflict("question State seed Objects must be unique")
        if not 1 <= max_objects <= MAX_QUESTION_STATE_OBJECTS:
            raise ValueError("question State Object limit is outside the supported bound")
        if not 1 <= max_entries <= MAX_QUESTION_STATE_ENTRIES:
            raise ValueError("question State entry limit is outside the supported bound")
        if not 256 <= max_characters <= MAX_QUESTION_STATE_CHARACTERS:
            raise ValueError("question State character limit is outside the supported bound")
        from fyralis.semantic_loop.question_intent import (
            recent_company_question,
            state_retrieval_question,
        )

        question = state_retrieval_question(question)
        recent_company = recent_company_question(question)
        if (
            self._embedding_transport is not None
            and not candidate_entry_version_ids
            and embedding_discovery
            and not recent_company
        ):
            from fyralis.semantic_loop.state_discovery import discover_state

            return discover_state(
                self._connect,
                self._embedding_transport,
                tenant_id,
                principal,
                snapshot,
                question,
                seed_object_ids=seed_object_ids,
                max_objects=max_objects,
                max_entries=max_entries,
                max_characters=max_characters,
            )
        return self._search_lexical_many(
            tenant_id,
            principal,
            snapshot,
            (question,),
            seed_object_ids=seed_object_ids,
            candidate_entry_version_ids=candidate_entry_version_ids,
            include_discovery_leads=include_discovery_leads,
            max_objects=max_objects,
            max_entries=max_entries,
            max_characters=max_characters,
        )[0]

    def search_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        questions: tuple[str, ...],
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        embedding_discovery: bool = True,
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
    ) -> tuple[ObjectLocalStateSnapshot, ...]:
        """Independent native nominations share common reads, never relevance or budgets."""
        if not questions:
            return ()
        if not 1 <= max_objects <= MAX_QUESTION_STATE_OBJECTS:
            raise ValueError("question State Object limit is outside the supported bound")
        if not 1 <= max_entries <= MAX_QUESTION_STATE_ENTRIES:
            raise ValueError("question State entry limit is outside the supported bound")
        if not 256 <= max_characters <= MAX_QUESTION_STATE_CHARACTERS:
            raise ValueError("question State character limit is outside the supported bound")
        if self._embedding_transport is not None and embedding_discovery:
            from fyralis.semantic_loop.state_discovery import discovery_operation

            with discovery_operation():
                return tuple(
                    self.search(
                        tenant_id,
                        principal,
                        snapshot,
                        question,
                        seed_object_ids=seed_object_ids,
                        include_discovery_leads=include_discovery_leads,
                        max_objects=max_objects,
                        max_entries=max_entries,
                        max_characters=max_characters,
                    )
                    for question in questions
                )
        if (
            principal.tenant_id != tenant_id
            or _access_scope_digest(principal) != snapshot.access_scope_digest
        ):
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if len(seed_object_ids) != len(set(seed_object_ids)):
            raise ObjectLocalStateConflict("question State seed Objects must be unique")
        return self._search_lexical_many(
            tenant_id,
            principal,
            snapshot,
            questions,
            seed_object_ids=seed_object_ids,
            include_discovery_leads=include_discovery_leads,
            max_objects=max_objects,
            max_entries=max_entries,
            max_characters=max_characters,
        )

    def _search_lexical_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        questions: tuple[str, ...],
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        candidate_entry_version_ids: tuple[str, ...] = (),
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
    ) -> tuple[ObjectLocalStateSnapshot, ...]:
        return self._prepare_lexical_search_many(
            tenant_id,
            principal,
            snapshot,
            questions,
            seed_object_ids=seed_object_ids,
            candidate_entry_version_ids=candidate_entry_version_ids,
            include_discovery_leads=include_discovery_leads,
            max_objects=max_objects,
            max_entries=max_entries,
            max_characters=max_characters,
        )[0]

    def _prepare_lexical_search_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        questions: tuple[str, ...],
        *,
        seed_object_ids: tuple[ObjectId, ...] = (),
        candidate_entry_version_ids: tuple[str, ...] = (),
        include_discovery_leads: bool = False,
        max_objects: int = DEFAULT_QUESTION_STATE_OBJECTS,
        max_entries: int = DEFAULT_QUESTION_STATE_ENTRIES,
        max_characters: int = DEFAULT_QUESTION_STATE_CHARACTERS,
        previous: _PreparedLexicalState | None = None,
    ) -> tuple[tuple[ObjectLocalStateSnapshot, ...], _PreparedLexicalState]:
        from fyralis.semantic_loop.question_intent import (
            recent_company_question,
            state_retrieval_question,
        )

        normalized = tuple(state_retrieval_question(q) for q in questions)
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            seeds = visible_identity_family_members(
                cursor, tenant_id, principal, seed_object_ids, snapshot.object_cutoff_version
            )
            if previous is not None and (
                previous.tenant_id != tenant_id
                or previous.principal != principal
                or previous.snapshot != snapshot
                or not set(previous.seeds) <= set(seeds)
                or previous.candidate_versions
                or candidate_entry_version_ids
            ):
                previous = None
            if previous is None:
                rows = _lexical_candidate_rows(
                    cursor,
                    tenant_id,
                    principal,
                    snapshot,
                    normalized,
                    seeds,
                    candidate_entry_version_ids,
                )
            else:
                added_seeds = tuple(oid for oid in seeds if oid not in previous.seeds)
                rows = []
                for old in (True, False):
                    selected = tuple(
                        (i, q) for i, q in enumerate(normalized) if (q in previous.questions) == old
                    )
                    if not selected or (old and not added_seeds):
                        continue
                    added = _lexical_candidate_rows(
                        cursor,
                        tenant_id,
                        principal,
                        snapshot,
                        tuple(q for _, q in selected),
                        seeds,
                        (),
                        **({"owner_object_ids": added_seeds} if old else {}),
                    )
                    rows.extend(
                        {**row, "question_ordinal": selected[row["question_ordinal"]][0]}
                        for row in added
                    )
            if previous is not None:
                rows = _extend_lexical_rows(previous, normalized, seeds, rows)
            # Keep the SQL shortlist BEFORE the later cutoff-safe identity projection.
            # An unreadable identity still occupied a raw top-N slot; filtering before
            # reranking could let a formerly excluded row move into that slot on reuse.
            raw_rows = tuple(rows)
            identity_projection = dict(previous.identity_projection) if previous else {}
            unknown = [row for row in rows if row["object_id"] not in identity_projection]
            if unknown:
                identity_projection.update((ObjectId(row["object_id"]), None) for row in unknown)
                identity_projection.update(
                    (
                        ObjectId(row["object_id"]),
                        (
                            row["canonical_name"],
                            tuple(row["object_aliases"] or ()),
                        ),
                    )
                    for row in visible_identity_rows(
                        cursor,
                        unknown,
                        tenant_id,
                        principal,
                        snapshot.evidence_cutoff_sequence,
                        alias_field="object_aliases",
                    )
                )
            rows = [
                {**row, "canonical_name": identity[0], "object_aliases": identity[1]}
                for row in raw_rows
                if (identity := identity_projection[ObjectId(row["object_id"])]) is not None
            ]
            versions = frozenset(row["candidate_entry_version_id"] for row in rows)
            loaded = previous.loaded_versions if previous is not None else frozenset()
            visible_by_id = dict(previous.entries) if previous is not None else {}
            missing_versions = tuple(sorted(versions - loaded))
            if missing_versions:
                visible_by_id.update(
                    (entry.entry_version_id, entry)
                    for entry in _visible_entry_records_at_snapshot(
                        cursor,
                        tenant_id,
                        principal,
                        snapshot,
                        missing_versions,
                    )
                )
            question_rows = tuple(
                [row for row in rows if row["question_ordinal"] == ordinal]
                for ordinal in range(len(normalized))
            )
            candidate_groups = tuple(
                _lexical_eligible_heads(group, visible_by_id) for group in question_rows
            )
            effects = {head: row for group, _ in candidate_groups for head, row in group.items()}
            entries_by_head: dict[
                tuple[ObjectId, str, str], dict[str, ObjectLocalStateEntryRecord]
            ] = {}
            for _, eligible in candidate_groups:
                for head, entries in eligible:
                    entries_by_head.setdefault(head, {}).update(
                        (entry.entry_version_id, entry) for entry in entries
                    )
            representatives = dict(previous.representatives) if previous is not None else {}
            missing_owners = tuple(
                dict.fromkeys(head[0] for head in entries_by_head if head[0] not in representatives)
            )
            if missing_owners:
                representatives.update(
                    visible_identity_representatives(
                        cursor,
                        tenant_id,
                        principal,
                        missing_owners,
                        snapshot.object_cutoff_version,
                    )
                )
            # Project the union once inside this governed read. Relevance, dimensions,
            # budgets and the final context subset remain independently per question.
            context_targets = tuple(
                ObjectLocalStateTarget(
                    object_id=head[0],
                    representative_object_id=(
                        representatives[head[0]] if representatives[head[0]] != head[0] else None
                    ),
                    object_version=int(effects[head]["target_object_version"]),
                    current=_state_record(effects[head], active_entries=tuple(entries.values())),
                )
                for head, entries in entries_by_head.items()
            )
            context_by_id = dict(previous.context_objects) if previous is not None else {}
            context_by_id.update(
                (item.object_id, item)
                for item in _state_context_objects(
                    cursor,
                    tenant_id,
                    snapshot,
                    context_targets,
                    principal,
                    exclude_object_ids=tuple(context_by_id),
                )
            )
            recent = tuple(recent_company_question(question) for question in normalized)
            originals = dict(previous.originals) if previous is not None else {}
            if any(recent):
                evidence_ids = sorted(
                    {
                        str(evidence_id)
                        for use_recent, (_, eligible) in zip(recent, candidate_groups, strict=True)
                        if use_recent
                        for _, entries in eligible
                        for entry in entries
                        for evidence_id in entry.full_support_evidence_ids
                        if str(evidence_id) not in originals
                    }
                )
                if evidence_ids:
                    cursor.execute(
                        "SELECT evidence_id,source_locator FROM evidence.items "
                        "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                        (str(tenant_id), evidence_ids),
                    )
                    originals.update(
                        {row["evidence_id"]: row["source_locator"] for row in cursor.fetchall()}
                    )
            prepared = _PreparedLexicalState(
                tenant_id,
                principal,
                snapshot,
                normalized,
                seeds,
                candidate_entry_version_ids,
                raw_rows,
                identity_projection,
                loaded | versions,
                visible_by_id,
                representatives,
                context_by_id,
                originals,
            )
            return tuple(
                self._pack_lexical_rows(
                    snapshot,
                    question,
                    group,
                    candidates[0],
                    candidates[1],
                    representatives,
                    context_by_id,
                    originals,
                    recent_company=use_recent,
                    include_discovery_leads=include_discovery_leads,
                    max_objects=max_objects,
                    max_entries=max_entries,
                    max_characters=max_characters,
                )
                for question, group, candidates, use_recent in zip(
                    normalized, question_rows, candidate_groups, recent, strict=True
                )
            ), prepared

    def _pack_lexical_rows(
        self,
        snapshot: RetrievalSnapshot,
        question: str,
        rows: list[dict[str, Any]],
        effect_by_head: dict[tuple[ObjectId, str, str], dict[str, Any]],
        eligible: list[tuple[tuple[ObjectId, str, str], list[ObjectLocalStateEntryRecord]]],
        representatives: dict[ObjectId, ObjectId],
        context_by_id: dict[ObjectId, ObjectLocalStateContextObject],
        originals: dict[str, str | None],
        *,
        recent_company: bool,
        include_discovery_leads: bool,
        max_objects: int,
        max_entries: int,
        max_characters: int,
    ) -> ObjectLocalStateSnapshot:
        if not rows:
            return ObjectLocalStateSnapshot(
                access_scope_digest=snapshot.access_scope_digest,
                discovery_omissions=("lexical_candidate_recall_is_bounded",),
            )

        selected_by_head: dict[tuple[ObjectId, str, str], list[ObjectLocalStateEntryRecord]] = {}
        selected_entries = 0
        selected_characters = 0
        selection_truncated = False
        discovery_leads: list[DiscoveredStateEntry] = []
        # Derive soft subjects from authorized candidate identities. Generic source
        # containers without their own State (e.g. a channel named "product") do not
        # turn ordinary query words into an entity constraint.
        from fyralis.semantic_loop.question_state_selection import question_state_focus

        # The governed preparation already validates each eligible head and its
        # union of authorized entries once. Subject names need only those refs;
        # constructing another full State record for every question repeats that
        # validation without contributing any selected content.
        names = {
            head[0]: (
                effect_by_head[head]["canonical_name"],
                *(effect_by_head[head]["object_aliases"] or ()),
            )
            for head, _ in eligible
            if effect_by_head[head]["canonical_name"] is not None
        }
        context_ids = {
            object_id
            for _, entries in eligible
            for entry in entries
            for object_id in (*entry.grounded_object_ids, *entry.contextual_object_ids)
        } | {
            representatives[head[0]] for head, _ in eligible if representatives[head[0]] != head[0]
        }
        names.update(
            (item.object_id, (item.canonical_name, *item.aliases))
            for item in (context_by_id[oid] for oid in sorted(context_ids, key=str))
            if item.object_kind != ObjectKind.OTHER
        )
        subjects, subject_pattern = question_state_focus(question, names)
        authorized_entries = {
            str(entry.entry_version_id): (head, entry)
            for head, entries in eligible
            for entry in entries
        }

        def subject_priority(row: dict[str, Any]) -> bool:
            pair = authorized_entries.get(str(row["candidate_entry_version_id"]))
            if pair is None:
                return False
            head, entry = pair
            return (
                head[0] in subjects
                or bool(subjects.intersection(entry.grounded_object_ids))
                or bool(
                    subject_pattern
                    and subject_pattern.search(f"{entry.dimension or ''} {entry.statement}")
                )
            )

        # Topical nominations precede other entries about the same explicit subject;
        # matching a company name alone must not displace the requested topic.
        # A subject prioritizes its linked neighborhood, never removes other topical
        # candidates. Comparisons and implicit company dependencies need that recall.
        if recent_company:
            # Source time describes the learned observation. Assimilation/processing
            # time and similarity to the word "recent" cannot establish recency.
            rows.sort(
                key=lambda row: (
                    (
                        authorized_entries[str(row["candidate_entry_version_id"])][1].effective_at
                        or datetime.min.replace(tzinfo=UTC)
                    )
                    if str(row["candidate_entry_version_id"]) in authorized_entries
                    else datetime.min.replace(tzinfo=UTC)
                ),
                reverse=True,
            )
            # One large recently captured document is not many independent company
            # developments. Cover distinct originals before adding their other facets.
            seen: dict[str | None, int] = {}
            breadth_order: dict[str, int] = {}
            for row in rows:
                version = str(row["candidate_entry_version_id"])
                pair = authorized_entries.get(version)
                if pair is None:
                    continue
                sources = {originals.get(str(e), str(e)) for e in pair[1].full_support_evidence_ids}
                breadth_order[version] = max((seen.get(s, 0) for s in sources), default=0)
                for source in sources:
                    seen[source] = seen.get(source, 0) + 1
            rows.sort(
                key=lambda row: breadth_order.get(str(row["candidate_entry_version_id"]), len(rows))
            )
        else:
            from fyralis.semantic_loop.question_intent import comparison_question

            if comparison_question(question):
                # A broad question title can accumulate a material update in its
                # answer. Cover both question facets and answer content, without
                # letting either consume the other's coverage. Keep the incoming
                # lexical order for ties and remaining candidates: a canonical
                # subject's whole neighborhood must not bury the other topic.
                terms = set(_question_state_tsquery(question).split(" | "))
                query_words = re.findall(r"[a-z0-9]+(?:-[0-9]+)?", question.casefold())
                query_pairs = {pair for pair in pairwise(query_words) if set(pair) <= terms}

                def coverage_terms(dimension: str | None) -> set[str]:
                    words = re.findall(r"[a-z0-9]+(?:-[0-9]+)?", (dimension or "").casefold())
                    # Adjacent terms preserve a requested phrase that a nearby
                    # topic may mention only as separated words.
                    return terms.intersection(words) | {
                        " ".join(pair) for pair in pairwise(words) if pair in query_pairs
                    }

                matched = {
                    version: (
                        coverage_terms(entry.dimension),
                        coverage_terms(f"{entry.dimension or ''} {entry.statement}"),
                    )
                    for version, (_, entry) in authorized_entries.items()
                }
                pending = [row for row in rows if str(row["candidate_entry_version_id"]) in matched]
                covered: tuple[set[str], set[str]] = (set(), set())
                rows = []
                while pending and len(rows) < max_entries:
                    progressed = False
                    for index in range(2):
                        if not pending or len(rows) >= max_entries:
                            break
                        best = max(
                            pending,
                            key=lambda row: len(
                                matched[str(row["candidate_entry_version_id"])][index]
                                - covered[index]
                            ),
                        )
                        coverage = matched[str(best["candidate_entry_version_id"])]
                        if not coverage[index] - covered[index]:
                            continue
                        rows.append(best)
                        pending.remove(best)
                        covered[0].update(coverage[0])
                        covered[1].update(coverage[1])
                        progressed = True
                    if not progressed:
                        break
                rows.extend(pending)
            else:
                rows.sort(key=subject_priority, reverse=True)
        # Pack individual entries in their ranked order. A second relevant dimension
        # must not lose to unrelated owners merely to distribute the context evenly.
        for row in rows:
            pair = authorized_entries.get(str(row["candidate_entry_version_id"]))
            if pair is None:
                continue
            head, entry = pair
            cost = len(entry.dimension or "") + len(entry.statement)
            if entry.capability is not None:
                cost += len(entry.capability.model_dump_json())
            if (
                selected_entries >= max_entries
                or selected_characters + cost > max_characters
                or (head not in selected_by_head and len(selected_by_head) >= max_objects)
            ):
                selection_truncated = True
                if include_discovery_leads:
                    discovery_leads.append(
                        DiscoveredStateEntry(
                            object_id=head[0],
                            entry=entry,
                            is_current=True,
                        )
                    )
                continue
            selected_by_head.setdefault(head, []).append(entry)
            selected_entries += 1
            selected_characters += cost

        targets: list[ObjectLocalStateTarget] = []
        for head, selected in selected_by_head.items():
            effect = effect_by_head[head]
            targets.append(
                ObjectLocalStateTarget(
                    object_id=head[0],
                    representative_object_id=(
                        representatives[head[0]] if representatives[head[0]] != head[0] else None
                    ),
                    object_version=int(effect["target_object_version"]),
                    object_kind=ObjectKind(effect["object_kind"]),
                    canonical_name=effect["canonical_name"],
                    aliases=tuple(effect["object_aliases"] or ()),
                    state_access_scope_digest=effect["access_scope_digest"],
                    current=_state_record(effect, active_entries=tuple(selected)),
                )
            )
        frozen_targets = tuple(targets)
        return ObjectLocalStateSnapshot(
            access_scope_digest=snapshot.access_scope_digest,
            selection_truncated=selection_truncated,
            discovery_omissions=("lexical_candidate_recall_is_bounded",),
            entry_priority=tuple(
                dict.fromkeys(
                    str(row["candidate_entry_version_id"])
                    for row in rows
                    if str(row["candidate_entry_version_id"]) in authorized_entries
                )
            )
            if include_discovery_leads
            else (),
            discovery_leads=tuple(discovery_leads),
            targets=frozen_targets,
            context_objects=tuple(
                context_by_id[object_id] for object_id in _state_context_object_ids(frozen_targets)
            ),
        )

    def apply_effects(
        self,
        tenant_id: TenantId,
        semantic_run_id: RunId,
        principal: PrincipalContext,
        effects: tuple[ObjectLocalStateEffect, ...],
        *,
        supports: tuple[ObjectLocalStateSupportMutation, ...] = (),
        write_authority: Literal["observed", "synthesized"] = "observed",
        observed_through_sequence: int | None = None,
        observed_object_ids: tuple[ObjectId, ...] = (),
    ) -> ObjectLocalStateReceipt:
        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if not effects and not supports:
            raise ValueError("Object-local state apply requires an effect or support")
        if tuple(item.effect_ordinal for item in effects) != tuple(range(1, len(effects) + 1)):
            raise ObjectLocalStateConflict("Object-local state effect ordinals must be contiguous")
        if len({item.object_id for item in effects}) != len(effects):
            raise ObjectLocalStateConflict("one run may update one Object-local state only once")
        if tuple(item.operation_ordinal for item in supports) != tuple(range(1, len(supports) + 1)):
            raise ObjectLocalStateConflict("Object-local state support ordinals must be contiguous")
        support_keys = tuple((item.entry_version_id, item.evidence_id) for item in supports)
        if len(support_keys) != len(set(support_keys)):
            raise ObjectLocalStateConflict("Object-local state supports must be unique")
        mutations = tuple(mutation for effect in effects for mutation in effect.entry_mutations)
        if write_authority == "synthesized" and any(
            effect.state_contract_version != 2 for effect in effects
        ):
            raise ObjectLocalStateConflict("synthesized authority requires State-entry effects")
        if any(mutation.formation_mode != write_authority for mutation in mutations):
            raise ObjectLocalStateConflict(
                "Object-local state write authority does not match entry formation mode"
            )
        scope_digest = _access_scope_digest(principal)
        if any(item.access_scope_digest != scope_digest for item in effects):
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"object-local-state:{tenant_id}:{semantic_run_id}",),
            )
            cursor.execute(
                """
                SELECT *
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s AND semantic_run_id = %s
                ORDER BY effect_ordinal
                """,
                (str(tenant_id), str(semantic_run_id)),
            )
            replay_rows = cursor.fetchall()
            cursor.execute(
                """
                SELECT support.*, entry.object_id
                FROM semantic_runs.object_local_state_entry_support_edges AS support
                JOIN semantic_runs.object_local_state_entry_versions AS entry
                  ON entry.tenant_id = support.tenant_id
                 AND entry.entry_version_id = support.entry_version_id
                WHERE support.tenant_id = %s AND support.semantic_run_id = %s
                ORDER BY support.operation_ordinal
                """,
                (str(tenant_id), str(semantic_run_id)),
            )
            replay_support_rows = cursor.fetchall()
            if replay_rows or replay_support_rows:
                if tuple(row["effect_digest"] for row in replay_rows) != tuple(
                    item.effect_digest for item in effects
                ) or tuple(row["support_digest"] for row in replay_support_rows) != tuple(
                    item.support_digest for item in supports
                ):
                    raise ObjectLocalStateConflict(
                        "semantic run replay changed its Object-local state writes"
                    )
                return _receipt(replay_rows, replay_support_rows)

            # Match Objects' registry lock so chained merges cannot change identity
            # between authorization and publication. Model work holds no such lock.
            cursor.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
                (f"registry:{tenant_id}",),
            )
            # Serialize observed publication with frontier capture so a lower sequence cannot
            # commit after a worker has frozen a higher watermark. No model call holds this lock.
            if write_authority == "observed":
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (f"observed-state-frontier:{tenant_id}",),
                )
            # Canonical ordering includes read dependencies. Locks last only for publication,
            # never for model calls, and are shared by Assimilation and Learning writers.
            locked_ids = sorted({item.object_id for item in effects} | set(observed_object_ids))
            for object_id in locked_ids:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (f"state-object:{tenant_id}:{object_id}",),
                )
            if observed_through_sequence is not None:
                cursor.execute(
                    """SELECT 1 FROM semantic_runs.object_local_state_entry_versions
                       WHERE tenant_id=%s AND access_scope_digest=%s
                         AND formation_mode='observed' AND object_id=ANY(%s)
                         AND learning_sequence>%s LIMIT 1""",
                    (
                        str(tenant_id),
                        scope_digest,
                        list(observed_object_ids),
                        observed_through_sequence,
                    ),
                )
                if cursor.fetchone() is not None:
                    raise ObjectLocalStateConflict(
                        "Learning observed context changed before publication"
                    )
            now = self._clock.now()
            inserted: list[dict[str, Any]] = []
            for effect in effects:
                cursor.execute(
                    """
                    SELECT object.object_version, object.object_kind
                    FROM objects.objects AS object
                    WHERE object.tenant_id = %s AND object.object_id = %s
                    FOR SHARE
                    """,
                    (str(tenant_id), str(effect.object_id)),
                )
                object_row = cursor.fetchone()
                if (
                    object_row is None
                    or int(object_row["object_version"]) != effect.expected_object_version
                ):
                    raise ObjectLocalStateConflict("Object-local state target identity changed")
                cursor.execute(
                    """
                    SELECT state_version, effect_digest, state_contract_version,
                           active_entry_version_ids
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id = %s AND object_id = %s AND access_scope_digest = %s
                    ORDER BY state_version DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    (str(tenant_id), str(effect.object_id), effect.access_scope_digest),
                )
                prior = cursor.fetchone()
                actual_version = 0 if prior is None else int(prior["state_version"])
                actual_digest = None if prior is None else prior["effect_digest"]
                if (
                    actual_version != effect.expected_state_version
                    or actual_digest != effect.expected_prior_effect_digest
                ):
                    raise ObjectLocalStateConflict("Object-local state version changed")
                representatives = visible_identity_representatives(
                    cursor, tenant_id, principal, (effect.object_id,)
                )
                if effect.object_id not in representatives:
                    raise ObjectLocalStateConflict("State target identity is inaccessible")
                if representatives[effect.object_id] != effect.object_id and (
                    prior is None
                    or int(prior["state_contract_version"]) != 2
                    or effect.state_contract_version != 2
                    or any(m.operation == "add" for m in effect.entry_mutations)
                ):
                    raise ObjectLocalStateConflict(
                        "Merged State origins permit existing-entry revision or closure only; "
                        "add new entries on the current representative"
                    )
                if effect.state_contract_version == 1:
                    if prior is not None and int(prior["state_contract_version"]) == 2:
                        raise ObjectLocalStateConflict(
                            "legacy State replacement cannot follow State-entry history"
                        )
                    _validate_current_evidence(cursor, tenant_id, principal, effect)
                else:
                    _validate_entry_effect_transition(
                        cursor,
                        tenant_id,
                        principal,
                        effect,
                        write_authority=write_authority,
                        prior_active_entry_version_ids=(
                            ()
                            if prior is None or int(prior["state_contract_version"]) == 1
                            else tuple(prior["active_entry_version_ids"])
                        ),
                    )
                state_version = effect.expected_state_version + 1
                effect_id = _effect_id(tenant_id, semantic_run_id, effect.effect_ordinal)
                cursor.execute(
                    """
                    INSERT INTO semantic_runs.object_local_state_effects (
                        tenant_id, semantic_run_id, effect_ordinal, effect_id,
                        object_id, access_scope_digest, state_version,
                        prior_state_version, object_version, state_contract_version, summary,
                        supporting_evidence_ids, prior_effect_digest,
                        active_entry_version_ids, active_entry_set_digest,
                        formation_context, formation_context_digest,
                        effect_digest, created_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s
                    )
                    RETURNING *
                    """,
                    (
                        str(tenant_id),
                        str(semantic_run_id),
                        effect.effect_ordinal,
                        effect_id,
                        str(effect.object_id),
                        effect.access_scope_digest,
                        state_version,
                        effect.expected_state_version,
                        effect.expected_object_version,
                        effect.state_contract_version,
                        effect.summary,
                        [str(item) for item in effect.supporting_evidence_ids],
                        effect.expected_prior_effect_digest,
                        (
                            None
                            if effect.state_contract_version == 1
                            else list(effect.active_entry_version_ids)
                        ),
                        effect.active_entry_set_digest,
                        json.dumps(
                            _object_local_state_formation_context_payload(effect.formation_context)
                        ),
                        effect.formation_context_digest,
                        effect.effect_digest,
                        now,
                    ),
                )
                row = cursor.fetchone()
                assert row is not None
                for mutation in effect.entry_mutations:
                    cursor.execute(
                        """
                        INSERT INTO semantic_runs.object_local_state_entry_versions (
                            tenant_id, entry_id, entry_version, entry_version_id,
                            object_id, access_scope_digest, operation_ordinal, dimension,
                            lifecycle, support_mode,
                            operation, statement, basis_evidence_ids,
                            grounded_object_ids, formation_mode,
                            contextual_object_ids,
                            basis_state_entry_version_ids, learning_receipt_digest, capability,
                            predecessor_version_id,
                            close_disposition, close_reason, formation_effect_id,
                            entry_version_digest, created_at
                        ) VALUES (
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                        )
                        """,
                        (
                            str(tenant_id),
                            mutation.entry_id,
                            mutation.entry_version,
                            mutation.entry_version_id,
                            str(effect.object_id),
                            effect.access_scope_digest,
                            mutation.operation_ordinal,
                            mutation.dimension,
                            mutation.lifecycle.value,
                            mutation.support_mode.value,
                            mutation.operation,
                            mutation.statement,
                            [str(item) for item in mutation.basis_evidence_ids],
                            [str(item) for item in mutation.grounded_object_ids],
                            mutation.formation_mode,
                            [str(item) for item in mutation.contextual_object_ids],
                            list(mutation.basis_state_entry_version_ids),
                            mutation.learning_receipt_digest,
                            (
                                mutation.capability.model_dump_json()
                                if mutation.capability is not None
                                else None
                            ),
                            mutation.predecessor_version_id,
                            (
                                None
                                if mutation.close_disposition is None
                                else mutation.close_disposition.value
                            ),
                            mutation.close_reason,
                            effect_id,
                            mutation.mutation_digest,
                            now,
                        ),
                    )
                inserted.append(row)
            inserted_supports: list[dict[str, Any]] = []
            for support in supports:
                _validate_state_support(
                    cursor,
                    tenant_id,
                    principal,
                    support,
                )
                cursor.execute(
                    """
                    INSERT INTO semantic_runs.object_local_state_entry_support_edges (
                        tenant_id, support_edge_id, entry_version_id, evidence_id,
                        semantic_run_id, operation_ordinal, support_digest, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        str(tenant_id),
                        object_local_state_support_edge_id(
                            tenant_id, semantic_run_id, support.operation_ordinal
                        ),
                        support.entry_version_id,
                        str(support.evidence_id),
                        str(semantic_run_id),
                        support.operation_ordinal,
                        support.support_digest,
                        now,
                    ),
                )
                support_row = cursor.fetchone()
                assert support_row is not None
                support_row["object_id"] = str(support.object_id)
                inserted_supports.append(support_row)
            return _receipt(inserted, inserted_supports)

    def load_version(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        object_id: ObjectId,
        state_version: int,
    ) -> ObjectLocalStateRecord | None:
        """Inspect one authorized historical State version and its formation inputs."""

        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if state_version < 1:
            raise ValueError("Object-local state version must be positive")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                  AND object_id = %s
                  AND access_scope_digest = %s
                  AND state_version = %s
                """,
                (
                    str(tenant_id),
                    str(object_id),
                    _access_scope_digest(principal),
                    state_version,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if int(row.get("state_contract_version", 1)) == 1:
                return _state_record(row)
            return _state_record(
                row,
                active_entries=_visible_entry_records_current(
                    cursor,
                    tenant_id,
                    principal,
                    tuple(row["active_entry_version_ids"]),
                ),
            )

    def load_history(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        current_state: ObjectLocalStateRecord,
        *,
        max_candidates: int = 256,
        before: datetime | None = None,
    ) -> tuple[ObjectLocalStateRecord, ...]:
        """Load prior States after snapshot/access checks and optional inclusive time bound.

        The bound filters candidate rows before expensive entry hydration. It does not change
        which supplied current head must pass snapshot and source authorization. With a bound,
        latest creation time (then version) determines the limited candidate window; returned
        versions keep their normal ascending version order. An unreadable bounded candidate
        is omitted, not replaced by an unbounded historical search.
        """

        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        if _access_scope_digest(principal) != snapshot.access_scope_digest:
            raise ObjectLocalStateConflict("Object-local state access scope changed")
        if not 1 <= max_candidates <= 256:
            raise ValueError("Object-local State history candidate limit must be between 1 and 256")
        if before is not None and before.tzinfo is None:
            raise ValueError("Object-local State history time bound must be timezone-aware")
        candidate_cutoff = (
            min(before, snapshot.frozen_at) if before is not None else snapshot.frozen_at
        )
        candidate_order = (
            "created_at DESC,state_version DESC" if before is not None else "state_version DESC"
        )
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._prepare_read(cursor)
            cursor.execute(
                """
                SELECT object.object_version
                FROM objects.objects AS object
                WHERE object.tenant_id = %s
                  AND object.object_id = %s
                  AND object.object_version <= %s
                  AND object.created_registry_version <= %s
                """,
                (
                    str(tenant_id),
                    str(current_state.object_id),
                    snapshot.object_cutoff_version,
                    snapshot.object_cutoff_version,
                ),
            )
            object_row = cursor.fetchone()
            # State records retain the Object version at formation. New source references
            # may advance registry metadata without invalidating that State. The query
            # validates snapshot identity; the head check below validates State freshness.
            if object_row is None:
                raise ObjectLocalStateConflict(
                    "Object-local state target is absent, merged, or outside the frozen snapshot"
                )
            cursor.execute(
                """
                SELECT *
                FROM semantic_runs.object_local_state_effects
                WHERE tenant_id = %s
                  AND object_id = %s
                  AND access_scope_digest = %s
                  AND created_at <= %s
                ORDER BY state_version DESC
                LIMIT 1
                """,
                (
                    str(tenant_id),
                    str(current_state.object_id),
                    snapshot.access_scope_digest,
                    snapshot.frozen_at,
                ),
            )
            head_row = cursor.fetchone()
            if head_row is None:
                raise ObjectLocalStateConflict("current Object-local state is outside the snapshot")
            head_contract_version = int(head_row.get("state_contract_version", 1))
            # The head is a freshness envelope, not a returned history candidate. Its
            # hydrated v2 entries were discarded after comparing version/digest. Only
            # the bounded returned candidates need entry/source authorization below.
            head = _state_record(head_row)
            if (
                head.state_version != current_state.state_version
                or head.effect_digest != current_state.effect_digest
                or (
                    head_contract_version == 1
                    and not _evidence_visible_at_snapshot(
                        cursor,
                        tenant_id,
                        principal,
                        snapshot,
                        head.supporting_evidence_ids,
                    )
                )
            ):
                raise ObjectLocalStateConflict("current Object-local state changed at the snapshot")
            cursor.execute(
                f"""
                SELECT *
                FROM (
                    SELECT *
                    FROM semantic_runs.object_local_state_effects
                    WHERE tenant_id = %s
                      AND object_id = %s
                      AND access_scope_digest = %s
                      AND state_version < %s
                      AND created_at <= %s
                    ORDER BY {candidate_order}
                    LIMIT %s
                ) AS bounded_history
                ORDER BY state_version
                """,
                (
                    str(tenant_id),
                    str(current_state.object_id),
                    snapshot.access_scope_digest,
                    current_state.state_version,
                    candidate_cutoff,
                    max_candidates,
                ),
            )
            rows = cursor.fetchall()
            # Historical States share most entry versions. Reauthorize that union once in
            # this same repeatable-read transaction instead of repeating every entry read
            # for each candidate. No visibility decision survives this call.
            entry_ids = tuple(
                sorted(
                    {
                        entry_id
                        for row in rows
                        if int(row.get("state_contract_version", 1)) != 1
                        for entry_id in row["active_entry_version_ids"]
                    }
                )
            )
            entries_by_version = {
                entry.entry_version_id: entry
                for entry in (
                    _visible_entry_records_at_snapshot(
                        cursor, tenant_id, principal, snapshot, entry_ids
                    )
                    if entry_ids
                    else ()
                )
            }
            history: list[ObjectLocalStateRecord] = []
            for row in rows:
                contract_version = int(row.get("state_contract_version", 1))
                if contract_version == 1:
                    record = _state_record(row)
                    visible = _evidence_visible_at_snapshot(
                        cursor,
                        tenant_id,
                        principal,
                        snapshot,
                        record.supporting_evidence_ids,
                    )
                else:
                    record = _state_record(
                        row,
                        active_entries=tuple(
                            sorted(
                                (
                                    entries_by_version[entry_id]
                                    for entry_id in row["active_entry_version_ids"]
                                    if entry_id in entries_by_version
                                ),
                                key=lambda entry: entry.entry_id,
                            )
                        ),
                    )
                    visible = record.summary is not None
                if visible:
                    history.append(record)
            return tuple(history)

    def affected_by_evidence(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
    ) -> tuple[ObjectLocalStateAffectedVersion, ...]:
        """Find authorized State versions whose formation context contained one Evidence item."""

        if principal.tenant_id != tenant_id:
            raise ObjectLocalStateConflict("Object-local state Principal and tenant must match")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT effect.object_id, effect.state_version, effect.effect_digest,
                       NOT EXISTS (
                           SELECT 1
                           FROM semantic_runs.object_local_state_effects AS newer
                           WHERE newer.tenant_id = effect.tenant_id
                             AND newer.object_id = effect.object_id
                             AND newer.access_scope_digest = effect.access_scope_digest
                             AND newer.state_version > effect.state_version
                       ) AS is_current
                FROM semantic_runs.object_local_state_effects AS effect
                WHERE effect.tenant_id = %s
                  AND effect.access_scope_digest = %s
                  AND (
                      (
                          effect.formation_context IS NOT NULL
                          AND (effect.formation_context -> 'model_evidence_ids') ? %s
                      )
                      OR (
                          effect.formation_context IS NULL
                          AND %s = ANY(effect.supporting_evidence_ids)
                      )
                  )
                ORDER BY effect.object_id, effect.state_version
                """,
                (
                    str(tenant_id),
                    _access_scope_digest(principal),
                    str(evidence_id),
                    str(evidence_id),
                ),
            )
            return tuple(
                ObjectLocalStateAffectedVersion(
                    object_id=ObjectId(row["object_id"]),
                    state_version=int(row["state_version"]),
                    effect_digest=row["effect_digest"],
                    is_current=bool(row["is_current"]),
                )
                for row in cursor.fetchall()
            )


def object_local_state_effect_digest(effect: ObjectLocalStateEffect) -> str:
    payload: dict[str, Any] = {
        "effect_ordinal": effect.effect_ordinal,
        "object_id": str(effect.object_id),
        "expected_object_version": effect.expected_object_version,
        "expected_state_version": effect.expected_state_version,
        "expected_prior_effect_digest": effect.expected_prior_effect_digest,
        "summary": effect.summary,
        "supporting_evidence_ids": sorted(str(item) for item in effect.supporting_evidence_ids),
        "grounded_object_ids": sorted(str(item) for item in effect.grounded_object_ids),
        "access_scope_digest": effect.access_scope_digest,
        "formation_context_digest": effect.formation_context_digest,
    }
    if effect.state_contract_version == 2:
        payload.update(
            {
                "state_contract_version": 2,
                "entry_mutation_digests": [item.mutation_digest for item in effect.entry_mutations],
                "active_entry_version_ids": list(effect.active_entry_version_ids),
                "active_entry_set_digest": effect.active_entry_set_digest,
            }
        )
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def make_object_local_state_effect(
    *,
    effect_ordinal: int,
    object_id: ObjectId,
    expected_object_version: int,
    expected_state_version: int,
    expected_prior_effect_digest: str | None,
    summary: str,
    supporting_evidence_ids: tuple[EvidenceId, ...],
    grounded_object_ids: tuple[ObjectId, ...],
    access_scope_digest: str,
    formation_context: ObjectLocalStateFormationContext,
) -> ObjectLocalStateEffect:
    formation_context_digest = object_local_state_formation_context_digest(formation_context)
    provisional = ObjectLocalStateEffect.model_construct(
        effect_ordinal=effect_ordinal,
        object_id=object_id,
        expected_object_version=expected_object_version,
        expected_state_version=expected_state_version,
        expected_prior_effect_digest=expected_prior_effect_digest,
        state_contract_version=1,
        summary=summary,
        supporting_evidence_ids=supporting_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(),
        active_entry_version_ids=(),
        active_entry_set_digest=None,
        access_scope_digest=access_scope_digest,
        formation_context=formation_context,
        formation_context_digest=formation_context_digest,
        effect_digest="0" * 64,
    )
    return ObjectLocalStateEffect(
        effect_ordinal=effect_ordinal,
        object_id=object_id,
        expected_object_version=expected_object_version,
        expected_state_version=expected_state_version,
        expected_prior_effect_digest=expected_prior_effect_digest,
        state_contract_version=1,
        summary=summary,
        supporting_evidence_ids=supporting_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=(),
        active_entry_version_ids=(),
        active_entry_set_digest=None,
        access_scope_digest=access_scope_digest,
        formation_context=formation_context,
        formation_context_digest=formation_context_digest,
        effect_digest=object_local_state_effect_digest(provisional),
    )


def make_object_local_state_entry_mutation(
    *,
    operation_ordinal: int,
    operation: Literal["add", "revise", "close"],
    entry_id: str,
    entry_version: int,
    entry_version_id: str,
    dimension: str | None = None,
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS,
    support_mode: ObjectLocalStateRevisionSupportMode = (
        ObjectLocalStateRevisionSupportMode.REPLACE
    ),
    statement: str | None,
    basis_evidence_ids: tuple[EvidenceId, ...],
    grounded_object_ids: tuple[ObjectId, ...],
    contextual_object_ids: tuple[ObjectId, ...] = (),
    capability: CapabilityAssessment | None = None,
    formation_mode: Literal["observed", "synthesized"] = "observed",
    basis_state_entry_version_ids: tuple[str, ...] = (),
    learning_receipt_digest: str | None = None,
    predecessor_version_id: str | None,
    close_disposition: ObjectLocalStateCloseDisposition | None,
    close_reason: str | None,
) -> ObjectLocalStateEntryMutation:
    provisional = ObjectLocalStateEntryMutation.model_construct(
        operation_ordinal=operation_ordinal,
        operation=operation,
        entry_id=entry_id,
        entry_version=entry_version,
        entry_version_id=entry_version_id,
        dimension=dimension,
        lifecycle=lifecycle,
        support_mode=support_mode,
        statement=statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        contextual_object_ids=contextual_object_ids,
        capability=capability,
        formation_mode=formation_mode,
        basis_state_entry_version_ids=tuple(sorted(basis_state_entry_version_ids)),
        learning_receipt_digest=learning_receipt_digest,
        predecessor_version_id=predecessor_version_id,
        close_disposition=close_disposition,
        close_reason=close_reason,
        mutation_digest="0" * 64,
    )
    return ObjectLocalStateEntryMutation(
        operation_ordinal=operation_ordinal,
        operation=operation,
        entry_id=entry_id,
        entry_version=entry_version,
        entry_version_id=entry_version_id,
        dimension=dimension,
        lifecycle=lifecycle,
        support_mode=support_mode,
        statement=statement,
        basis_evidence_ids=basis_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        contextual_object_ids=contextual_object_ids,
        capability=capability,
        formation_mode=formation_mode,
        basis_state_entry_version_ids=tuple(sorted(basis_state_entry_version_ids)),
        learning_receipt_digest=learning_receipt_digest,
        predecessor_version_id=predecessor_version_id,
        close_disposition=close_disposition,
        close_reason=close_reason,
        mutation_digest=object_local_state_entry_mutation_digest(provisional),
    )


def make_object_local_state_entry_effect(
    *,
    effect_ordinal: int,
    object_id: ObjectId,
    expected_object_version: int,
    expected_state_version: int,
    expected_prior_effect_digest: str | None,
    supporting_evidence_ids: tuple[EvidenceId, ...],
    grounded_object_ids: tuple[ObjectId, ...],
    entry_mutations: tuple[ObjectLocalStateEntryMutation, ...],
    active_entry_version_ids: tuple[str, ...],
    access_scope_digest: str,
    formation_context: ObjectLocalStateFormationContext,
) -> ObjectLocalStateEffect:
    formation_context_digest = object_local_state_formation_context_digest(formation_context)
    ordered_active = tuple(sorted(active_entry_version_ids))
    active_digest = object_local_state_active_entry_set_digest(ordered_active)
    provisional = ObjectLocalStateEffect.model_construct(
        effect_ordinal=effect_ordinal,
        object_id=object_id,
        expected_object_version=expected_object_version,
        expected_state_version=expected_state_version,
        expected_prior_effect_digest=expected_prior_effect_digest,
        state_contract_version=2,
        summary=None,
        supporting_evidence_ids=supporting_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=entry_mutations,
        active_entry_version_ids=ordered_active,
        active_entry_set_digest=active_digest,
        access_scope_digest=access_scope_digest,
        formation_context=formation_context,
        formation_context_digest=formation_context_digest,
        effect_digest="0" * 64,
    )
    return ObjectLocalStateEffect(
        effect_ordinal=effect_ordinal,
        object_id=object_id,
        expected_object_version=expected_object_version,
        expected_state_version=expected_state_version,
        expected_prior_effect_digest=expected_prior_effect_digest,
        state_contract_version=2,
        summary=None,
        supporting_evidence_ids=supporting_evidence_ids,
        grounded_object_ids=grounded_object_ids,
        entry_mutations=entry_mutations,
        active_entry_version_ids=ordered_active,
        active_entry_set_digest=active_digest,
        access_scope_digest=access_scope_digest,
        formation_context=formation_context,
        formation_context_digest=formation_context_digest,
        effect_digest=object_local_state_effect_digest(provisional),
    )


def object_local_state_entry_mutation_digest(
    mutation: ObjectLocalStateEntryMutation,
) -> str:
    payload = mutation.model_dump(mode="json", exclude={"mutation_digest"})
    if mutation.dimension is None:
        payload.pop("dimension")
    if mutation.lifecycle == ObjectLocalStateLifecycle.CONTINUOUS:
        payload.pop("lifecycle")
    if mutation.support_mode == ObjectLocalStateRevisionSupportMode.REPLACE:
        payload.pop("support_mode")
    if mutation.formation_mode == "observed":
        payload.pop("formation_mode")
        payload.pop("basis_state_entry_version_ids")
        payload.pop("learning_receipt_digest")
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def make_object_local_state_support_mutation(
    *,
    operation_ordinal: int,
    object_id: ObjectId,
    expected_object_version: int,
    entry_version_id: str,
    evidence_id: EvidenceId,
    access_scope_digest: str,
    company_state_owner_object_id: ObjectId | None = None,
) -> ObjectLocalStateSupportMutation:
    provisional = ObjectLocalStateSupportMutation.model_construct(
        operation_ordinal=operation_ordinal,
        company_state_owner_object_id=company_state_owner_object_id,
        object_id=object_id,
        expected_object_version=expected_object_version,
        entry_version_id=entry_version_id,
        evidence_id=evidence_id,
        access_scope_digest=access_scope_digest,
        support_digest="0" * 64,
    )
    return ObjectLocalStateSupportMutation(
        **provisional.model_dump(exclude={"support_digest"}),
        support_digest=object_local_state_support_digest(provisional),
    )


def object_local_state_support_digest(support: ObjectLocalStateSupportMutation) -> str:
    payload = support.model_dump(mode="json", exclude={"support_digest"})
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def object_local_state_support_edge_id(
    tenant_id: TenantId,
    semantic_run_id: RunId,
    operation_ordinal: int,
) -> str:
    payload = f"{tenant_id}:{semantic_run_id}:support:{operation_ordinal}".encode()
    return f"olss_{hashlib.sha256(payload).hexdigest()[:32]}"


def object_local_state_active_entry_set_digest(entry_version_ids: tuple[str, ...]) -> str:
    encoded = json.dumps(sorted(entry_version_ids), separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def object_local_state_entry_id(
    tenant_id: TenantId,
    semantic_run_id: RunId,
    object_id: ObjectId,
    operation_ordinal: int,
) -> str:
    payload = f"{tenant_id}:{semantic_run_id}:{object_id}:entry:{operation_ordinal}".encode()
    return f"olste_{hashlib.sha256(payload).hexdigest()[:32]}"


def normalize_object_local_state_dimension(value: str) -> str:
    """Return the deliberately small exact-duplicate identity floor for a dimension label."""

    return " ".join(value.casefold().split())


def object_local_state_entry_version_id(
    tenant_id: TenantId,
    semantic_run_id: RunId,
    object_id: ObjectId,
    operation_ordinal: int,
) -> str:
    payload = f"{tenant_id}:{semantic_run_id}:{object_id}:version:{operation_ordinal}".encode()
    return f"olstev_{hashlib.sha256(payload).hexdigest()[:32]}"


def render_object_local_state_entries(
    entries: tuple[ObjectLocalStateEntryRecord, ...],
) -> str | None:
    statements = tuple(item.statement.strip() for item in entries)
    if not statements:
        return None
    rendered = "\n".join(statements)
    return rendered


def object_local_state_formation_context_digest(
    context: ObjectLocalStateFormationContext,
) -> str:
    encoded = json.dumps(
        _object_local_state_formation_context_payload(context),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _object_local_state_formation_context_payload(
    context: ObjectLocalStateFormationContext,
) -> dict[str, Any]:
    payload = context.model_dump(mode="json")
    if context.formation_mode == "observed":
        payload.pop("formation_mode")
        payload.pop("learning_receipt_digest")
    if "historical_state_inputs" not in context.model_fields_set:
        payload.pop("historical_state_inputs", None)
    if not context.governing_synthesized_entry_version_ids:
        payload.pop("governing_synthesized_entry_version_ids", None)
    return payload


def _validate_current_evidence(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    effect: ObjectLocalStateEffect,
) -> None:
    evidence_ids = [str(item) for item in effect.supporting_evidence_ids]
    cursor.execute(
        """
        SELECT item.evidence_id
        FROM evidence.items AS item
        WHERE item.tenant_id = %s
          AND item.evidence_id = ANY(%s)
          AND item.access_compartments <@ %s::text[]
          AND evidence.current_document_evidence_visible(
              item.tenant_id, item.evidence_id, %s, %s::text[]
          )
        """,
        (
            str(tenant_id),
            evidence_ids,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    if {row["evidence_id"] for row in cursor.fetchall()} != set(evidence_ids):
        raise ObjectLocalStateConflict("Object-local state Evidence is no longer visible")
    cursor.execute(
        """
        SELECT DISTINCT binding.evidence_id, object.object_id
        FROM objects.current_evidence_bindings AS binding
        JOIN objects.evidence_binding_decisions AS decision
          ON decision.tenant_id = binding.tenant_id
         AND decision.binding_id = binding.binding_id
         AND decision.resolution_kind = 'resolved'
        JOIN objects.evidence_binding_objects AS object
          ON object.tenant_id = binding.tenant_id
         AND object.binding_id = binding.binding_id
        WHERE binding.tenant_id = %s
          AND binding.evidence_id = ANY(%s)
          AND object.object_id = ANY(%s)
        """,
        (
            str(tenant_id),
            evidence_ids,
            [str(item) for item in effect.grounded_object_ids],
        ),
    )
    bindings = {
        (EvidenceId(row["evidence_id"]), ObjectId(row["object_id"])) for row in cursor.fetchall()
    }
    if not any(object_id == effect.object_id for _, object_id in bindings):
        raise ObjectLocalStateConflict(
            "Object-local state target is no longer bound to supporting Evidence"
        )
    cursor.execute(
        """
        SELECT object_id
        FROM objects.objects
        WHERE tenant_id = %s
          AND object_id = ANY(%s)
          AND object_kind = 'person'
        """,
        (str(tenant_id), [str(item) for item in effect.grounded_object_ids]),
    )
    people = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    authorized = {object_id for _, object_id in bindings}
    if not people <= authorized:
        raise ObjectLocalStateConflict("Object-local state Person identity authorization changed")


def _validate_entry_effect_transition(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    effect: ObjectLocalStateEffect,
    *,
    write_authority: Literal["observed", "synthesized"],
    prior_active_entry_version_ids: tuple[str, ...],
) -> None:
    """Recheck entry lineage, membership, and operation-local Evidence in the write transaction."""

    prior_rows: list[dict[str, Any]] = []
    if prior_active_entry_version_ids:
        # Untouched membership requires scope/dimension checks, not historical
        # statements, capability decoding, source clocks or support reconstruction.
        cursor.execute(
            """SELECT entry_version_id,object_id,access_scope_digest,operation,dimension
               FROM semantic_runs.object_local_state_entry_versions
               WHERE tenant_id=%s AND entry_version_id=ANY(%s)
               ORDER BY entry_id""",
            (str(tenant_id), list(prior_active_entry_version_ids)),
        )
        prior_rows = list(cursor.fetchall())
        touched_ids = tuple(
            sorted(
                {
                    mutation.predecessor_version_id
                    for mutation in effect.entry_mutations
                    if mutation.predecessor_version_id is not None
                }
                & set(prior_active_entry_version_ids)
            )
        )
        touched = (
            {
                row["entry_version_id"]: row
                for row in _active_entry_rows(cursor, tenant_id, touched_ids)
            }
            if touched_ids
            else {}
        )
        prior_rows = [touched.get(row["entry_version_id"], row) for row in prior_rows]
    if len(prior_rows) != len(prior_active_entry_version_ids):
        raise ObjectLocalStateConflict("active State-entry membership is incomplete")
    working = {row["entry_version_id"]: row for row in prior_rows}
    if any(
        row["object_id"] != str(effect.object_id)
        or row["access_scope_digest"] != effect.access_scope_digest
        or row["operation"] == "close"
        for row in prior_rows
    ):
        raise ObjectLocalStateConflict("active State-entry membership crossed its Object scope")

    contributed_evidence: set[EvidenceId] = set()
    contributed_objects: set[ObjectId] = {effect.object_id}
    for mutation in effect.entry_mutations:
        predecessor = (
            None
            if mutation.predecessor_version_id is None
            else working.get(mutation.predecessor_version_id)
        )
        if write_authority == "observed":
            _validate_current_entry_evidence(
                cursor,
                tenant_id,
                principal,
                mutation,
                predecessor=predecessor,
                company_state_owner_object_id=effect.formation_context.company_state_owner_object_id,
            )
        else:
            if mutation.support_mode != ObjectLocalStateRevisionSupportMode.REPLACE:
                raise ObjectLocalStateConflict(
                    "synthesized State revisions require complete fresh trajectory support"
                )
            _validate_synthesized_entry_basis(
                cursor, tenant_id, principal, effect.object_id, effect.access_scope_digest, mutation
            )
        if mutation.contextual_object_ids:
            cursor.execute(
                """SELECT object_id FROM objects.objects
                WHERE tenant_id=%s AND object_id=ANY(%s::text[])
                  AND objects.identity_visible(tenant_id,object_id,%s,%s::text[])""",
                (
                    str(tenant_id),
                    [str(item) for item in mutation.contextual_object_ids],
                    str(principal.principal_id),
                    sorted(principal.compartments),
                ),
            )
            if {row["object_id"] for row in cursor.fetchall()} != {
                str(item) for item in mutation.contextual_object_ids
            }:
                raise ObjectLocalStateConflict("State contextual participant is not visible")
        contributed_evidence.update(mutation.basis_evidence_ids)
        contributed_objects.update(mutation.grounded_object_ids)
        if mutation.operation == "add":
            if mutation.dimension is None or not normalize_object_local_state_dimension(
                mutation.dimension
            ):
                raise ObjectLocalStateConflict("new State-entry lineage requires a dimension")
            cursor.execute(
                """
                SELECT 1
                FROM semantic_runs.object_local_state_entry_versions
                WHERE tenant_id = %s
                  AND object_id = %s
                  AND access_scope_digest = %s
                  AND entry_id = %s
                """,
                (
                    str(tenant_id),
                    str(effect.object_id),
                    effect.access_scope_digest,
                    mutation.entry_id,
                ),
            )
            if cursor.fetchone() is not None:
                raise ObjectLocalStateConflict("new State-entry lineage already exists")
        else:
            if predecessor is None:
                raise ObjectLocalStateConflict(
                    "State-entry predecessor is not active in the expected State version"
                )
            if (
                predecessor["entry_id"] != mutation.entry_id
                or int(predecessor["entry_version"]) + 1 != mutation.entry_version
            ):
                raise ObjectLocalStateConflict("State-entry revision changed lineage")
            if predecessor.get("formation_mode", "observed") != mutation.formation_mode:
                raise ObjectLocalStateConflict("State-entry revision changed formation authority")
            if (
                mutation.operation == "revise"
                and predecessor.get("capability") is not None
                and mutation.capability is None
            ):
                raise ObjectLocalStateConflict("capability revision requires its full assessment")
            predecessor_dimension = predecessor.get("dimension")
            if mutation.dimension != predecessor_dimension:
                raise ObjectLocalStateConflict("State-entry revision changed its dimension")
            if mutation.lifecycle.value != (
                predecessor.get("lifecycle") or ObjectLocalStateLifecycle.CONTINUOUS.value
            ):
                raise ObjectLocalStateConflict("State-entry revision changed its lifecycle")
            if mutation.operation == "revise" and predecessor_dimension is None:
                raise ObjectLocalStateConflict(
                    "legacy dimensionless State entries must be closed before replacement"
                )
            del working[mutation.predecessor_version_id]
        if mutation.operation != "close":
            if mutation.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND:
                assert predecessor is not None
                support_evidence = {
                    *predecessor["support_evidence_ids"],
                    *(str(item) for item in mutation.basis_evidence_ids),
                }
                support_objects = {
                    *predecessor["support_grounded_object_ids"],
                    *(str(item) for item in mutation.grounded_object_ids),
                }
            else:
                support_evidence = {str(item) for item in mutation.basis_evidence_ids}
                support_objects = {str(item) for item in mutation.grounded_object_ids}
            limit = state_evidence_capacity(mutation.basis_state_entry_version_ids)
            if len(support_evidence) > limit:
                raise ObjectLocalStateConflict(
                    f"fused State support exceeds the {limit}-Evidence limit"
                )
            working[mutation.entry_version_id] = {
                "entry_version_id": mutation.entry_version_id,
                "entry_id": mutation.entry_id,
                "entry_version": mutation.entry_version,
                "dimension": mutation.dimension,
                "lifecycle": mutation.lifecycle.value,
                "support_mode": mutation.support_mode.value,
                "statement": mutation.statement,
                "basis_evidence_ids": [str(item) for item in mutation.basis_evidence_ids],
                "grounded_object_ids": [str(item) for item in mutation.grounded_object_ids],
                "contextual_object_ids": [str(item) for item in mutation.contextual_object_ids],
                "support_evidence_ids": sorted(support_evidence),
                "support_grounded_object_ids": sorted(support_objects),
                "object_id": str(effect.object_id),
                "access_scope_digest": effect.access_scope_digest,
                "operation": mutation.operation,
                "formation_mode": mutation.formation_mode,
                "capability": (
                    mutation.capability.model_dump(mode="json")
                    if mutation.capability is not None
                    else None
                ),
            }

    if contributed_evidence != set(effect.supporting_evidence_ids):
        raise ObjectLocalStateConflict("State-entry effect Evidence does not match its operations")
    if contributed_objects != set(effect.grounded_object_ids):
        raise ObjectLocalStateConflict("State-entry effect Objects do not match its operations")
    if tuple(sorted(working)) != effect.active_entry_version_ids:
        raise ObjectLocalStateConflict("State-entry effect active membership does not match")
    dimensions = tuple(
        normalize_object_local_state_dimension(str(row["dimension"]))
        for row in working.values()
        if row.get("dimension") is not None
    )
    if len(dimensions) != len(set(dimensions)):
        raise ObjectLocalStateConflict(
            "one Object cannot hold two active entries for the same State dimension"
        )


def _validate_current_entry_evidence(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    mutation: ObjectLocalStateEntryMutation,
    *,
    predecessor: dict[str, Any] | None,
    company_state_owner_object_id: ObjectId | None = None,
) -> None:
    evidence_ids = [str(item) for item in mutation.basis_evidence_ids]
    cursor.execute(
        """
        SELECT item.evidence_id
        FROM evidence.items AS item
        WHERE item.tenant_id = %s
          AND item.evidence_id = ANY(%s)
          AND item.access_compartments <@ %s::text[]
          AND evidence.current_document_evidence_visible(
              item.tenant_id, item.evidence_id, %s, %s::text[]
          )
        """,
        (
            str(tenant_id),
            evidence_ids,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    basis_rows = cursor.fetchall()
    if {row["evidence_id"] for row in basis_rows} != set(evidence_ids):
        raise ObjectLocalStateConflict("State-entry Evidence is no longer visible")
    predecessor_rows: list[dict[str, Any]] = []
    if predecessor is not None:
        predecessor_evidence_ids = list(predecessor["support_evidence_ids"])
        cursor.execute(
            """
            SELECT evidence_id
            FROM evidence.items
            WHERE tenant_id = %s AND evidence_id = ANY(%s)
            """,
            (str(tenant_id), predecessor_evidence_ids),
        )
        predecessor_rows = cursor.fetchall()
        if {row["evidence_id"] for row in predecessor_rows} != set(predecessor_evidence_ids):
            raise ObjectLocalStateConflict("State-entry predecessor Evidence is incomplete")
        if (
            mutation.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND
            and not _current_evidence_visible(
                cursor,
                tenant_id,
                principal,
                tuple(EvidenceId(item) for item in predecessor_evidence_ids),
            )
        ):
            raise ObjectLocalStateConflict(
                "retained predecessor State support is no longer visible"
            )
    # Source times and quality flags remain readback metadata. They cannot decide
    # whether a qualified historical report or uncertainty belongs in the answer.
    grounded_family = visible_identity_family_members(
        cursor, tenant_id, principal, mutation.grounded_object_ids
    )
    cursor.execute(
        """
        SELECT DISTINCT binding.evidence_id, object.object_id
        FROM objects.current_evidence_bindings AS binding
        JOIN objects.evidence_binding_decisions AS decision
          ON decision.tenant_id = binding.tenant_id
         AND decision.binding_id = binding.binding_id
         AND decision.resolution_kind = 'resolved'
        JOIN objects.evidence_binding_objects AS object
          ON object.tenant_id = binding.tenant_id
         AND object.binding_id = binding.binding_id
        WHERE binding.tenant_id = %s
          AND binding.evidence_id = ANY(%s)
          AND object.object_id = ANY(%s)
        """,
        (
            str(tenant_id),
            evidence_ids,
            [str(item) for item in grounded_family],
        ),
    )
    bindings = {
        (EvidenceId(row["evidence_id"]), ObjectId(row["object_id"])) for row in cursor.fetchall()
    }
    authorized = {object_id for _, object_id in bindings}
    cursor.execute(
        """
        SELECT object_id
        FROM objects.objects
        WHERE tenant_id = %s
          AND object_id = ANY(%s)
          AND object_kind = 'person'
        """,
        (str(tenant_id), [str(item) for item in mutation.grounded_object_ids]),
    )
    people = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    if (
        predecessor is not None
        and mutation.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND
    ):
        authorized.update(ObjectId(item) for item in predecessor["support_grounded_object_ids"])
    if predecessor is not None and mutation.operation == "close":
        authorized.update(ObjectId(item) for item in predecessor["support_grounded_object_ids"])
    authorized.update(_registered_evidence_authors(cursor, tenant_id, evidence_ids))
    representatives = visible_identity_representatives(
        cursor, tenant_id, principal, tuple(people | authorized)
    )
    authorized_representatives = {
        representatives[item] for item in authorized if item in representatives
    }
    if any(
        item not in representatives or representatives[item] not in authorized_representatives
        for item in people
    ):
        raise ObjectLocalStateConflict("State-entry Person identity authorization changed")


def _registered_evidence_authors(
    cursor: Any, tenant_id: TenantId, evidence_ids: list[str]
) -> set[ObjectId]:
    """Registered authorship grounds reporter attribution, not owning-subject identity."""
    return set().union(
        *_registered_evidence_authors_by_evidence(cursor, tenant_id, evidence_ids).values()
    )


def _registered_evidence_authors_by_evidence(
    cursor: Any, tenant_id: TenantId, evidence_ids: list[str]
) -> dict[str, set[ObjectId]]:
    """Batch immutable support membership without sharing one source's author authority."""
    cursor.execute(
        """WITH RECURSIVE authors(evidence_id,object_id) AS (
            SELECT item.evidence_id,ref.object_id FROM evidence.items item
            JOIN objects.object_source_refs ref
              ON ref.tenant_id=item.tenant_id
             AND ref.source_instance_id=item.source_instance_id
             AND ref.reference_namespace='author' AND ref.reference_value=item.author_locator
            WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s::text[])
            UNION
            SELECT authors.evidence_id,merge.target_object_id FROM authors
            JOIN objects.object_merges merge ON merge.source_object_id=authors.object_id
            WHERE merge.tenant_id=%s
        ) SELECT evidence_id,object_id FROM authors""",
        (str(tenant_id), evidence_ids, str(tenant_id)),
    )
    result: dict[str, set[ObjectId]] = {}
    for row in cursor.fetchall():
        result.setdefault(row["evidence_id"], set()).add(ObjectId(row["object_id"]))
    return result


def _validate_state_support(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    support: ObjectLocalStateSupportMutation,
) -> None:
    """Recheck optional corroboration without changing State truth or visibility."""

    cursor.execute(
        """
        SELECT object.object_version, entry.*
        FROM objects.objects AS object
        JOIN semantic_runs.object_local_state_entry_versions AS entry
          ON entry.tenant_id = object.tenant_id
         AND entry.object_id = object.object_id
        WHERE object.tenant_id = %s
          AND object.object_id = %s
          AND entry.entry_version_id = %s
          AND entry.access_scope_digest = %s
        FOR SHARE OF object, entry
        """,
        (
            str(tenant_id),
            str(support.object_id),
            support.entry_version_id,
            support.access_scope_digest,
        ),
    )
    entry = cursor.fetchone()
    if entry is None or int(entry["object_version"]) != support.expected_object_version:
        raise ObjectLocalStateConflict("State-entry support target identity changed")
    if entry["operation"] == "close" or entry.get("formation_mode", "observed") != "observed":
        raise ObjectLocalStateConflict("State-entry support requires an active observed entry")
    cursor.execute(
        """
        SELECT active_entry_version_ids
        FROM semantic_runs.object_local_state_effects
        WHERE tenant_id = %s AND object_id = %s AND access_scope_digest = %s
        ORDER BY state_version DESC
        LIMIT 1
        FOR UPDATE
        """,
        (str(tenant_id), str(support.object_id), support.access_scope_digest),
    )
    head = cursor.fetchone()
    if head is None or support.entry_version_id not in tuple(
        head["active_entry_version_ids"] or ()
    ):
        raise ObjectLocalStateConflict("State-entry support target is no longer active")

    establishing_ids, _ = _entry_support_closure(cursor, tenant_id, entry)
    if support.evidence_id in establishing_ids:
        raise ObjectLocalStateConflict("State-entry support duplicates establishing Evidence")
    cursor.execute(
        """
        SELECT 1
        FROM semantic_runs.object_local_state_entry_support_edges
        WHERE tenant_id = %s AND entry_version_id = %s AND evidence_id = %s
        """,
        (str(tenant_id), support.entry_version_id, str(support.evidence_id)),
    )
    if cursor.fetchone() is not None:
        raise ObjectLocalStateConflict("State-entry support already exists")

    comparison_ids = [str(item) for item in (*establishing_ids, support.evidence_id)]
    cursor.execute(
        """
        SELECT evidence_id, source_instance_id, source_item_key, attributes
        FROM evidence.items AS item
        WHERE item.tenant_id = %s
          AND item.evidence_id = ANY(%s)
          AND item.access_compartments <@ %s::text[]
          AND evidence.current_document_evidence_visible(
              item.tenant_id, item.evidence_id, %s, %s::text[]
          )
        """,
        (
            str(tenant_id),
            comparison_ids,
            sorted(principal.compartments),
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    evidence_rows = cursor.fetchall()
    evidence_by_id = {row["evidence_id"]: row for row in evidence_rows}
    if set(evidence_by_id) != set(comparison_ids):
        raise ObjectLocalStateConflict("State-entry support Evidence is no longer visible")
    candidate = evidence_by_id[str(support.evidence_id)]
    candidate_lineage = (candidate["source_instance_id"], candidate["source_item_key"])
    if any(
        (
            evidence_by_id[str(evidence_id)]["source_instance_id"],
            evidence_by_id[str(evidence_id)]["source_item_key"],
        )
        == candidate_lineage
        for evidence_id in establishing_ids
    ):
        raise ObjectLocalStateConflict("State-entry support must be independently sourced")


def _reliable_effective_at(rows: list[dict[str, Any]]) -> datetime | None:
    values = [
        effective_at
        for row in rows
        if "ambiguous_event_time" not in _quality_flags(row)
        and (effective_at := row["source_updated_at"] or row["source_created_at"]) is not None
    ]
    return max(values, default=None)


def _validate_synthesized_entry_basis(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    target_object_id: ObjectId,
    access_scope_digest: str,
    mutation: ObjectLocalStateEntryMutation,
) -> None:
    """Recheck exact observed State bases instead of fabricating target Evidence ownership."""

    basis_ids = list(mutation.basis_state_entry_version_ids)
    cursor.execute(
        """
        SELECT *
        FROM semantic_runs.object_local_state_entry_versions
        WHERE tenant_id = %s
          AND entry_version_id = ANY(%s)
        """,
        (str(tenant_id), basis_ids),
    )
    rows = cursor.fetchall()
    if {row["entry_version_id"] for row in rows} != set(basis_ids):
        raise ObjectLocalStateConflict("synthesized State basis is incomplete")
    if any(row["access_scope_digest"] != access_scope_digest for row in rows):
        raise ObjectLocalStateConflict("synthesized State basis crossed its access scope")
    if any(row["operation"] == "close" for row in rows):
        raise ObjectLocalStateConflict("synthesized State basis contains a closed entry version")
    if any(row.get("formation_mode", "observed") != "observed" for row in rows):
        raise ObjectLocalStateConflict("synthesized State basis must use observed entries")
    support = tuple(_entry_support_closure(cursor, tenant_id, row) for row in rows)
    expected_evidence = {evidence_id for evidence, _ in support for evidence_id in evidence}
    if expected_evidence != set(mutation.basis_evidence_ids):
        raise ObjectLocalStateConflict("synthesized State Evidence does not match its State bases")
    if not _current_evidence_visible(
        cursor, tenant_id, principal, tuple(sorted(expected_evidence))
    ):
        raise ObjectLocalStateConflict("synthesized State basis Evidence is no longer visible")
    expected_objects = {
        target_object_id,
        *(object_id for _, objects in support for object_id in objects),
    }
    if expected_objects != set(mutation.grounded_object_ids):
        raise ObjectLocalStateConflict("synthesized State Objects do not match its State bases")
    cursor.execute(
        """
        SELECT DISTINCT object.object_id
        FROM objects.current_evidence_bindings AS binding
        JOIN objects.evidence_binding_decisions AS decision
          ON decision.tenant_id = binding.tenant_id
         AND decision.binding_id = binding.binding_id
         AND decision.resolution_kind = 'resolved'
        JOIN objects.evidence_binding_objects AS object
          ON object.tenant_id = binding.tenant_id
         AND object.binding_id = binding.binding_id
        WHERE binding.tenant_id = %s
          AND binding.evidence_id = ANY(%s)
          AND object.object_id = ANY(%s)
        """,
        (
            str(tenant_id),
            [str(item) for item in expected_evidence],
            [str(item) for item in expected_objects],
        ),
    )
    authorized = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    cursor.execute(
        """
        SELECT object_id
        FROM objects.objects
        WHERE tenant_id = %s
          AND object_id = ANY(%s)
          AND object_kind = 'person'
        """,
        (str(tenant_id), [str(item) for item in expected_objects]),
    )
    people = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    # Match observed-State attribution authority. Inherited reporters need not also
    # be mentioned in the body of their own messages. Do not extend owner authority.
    inherited = {object_id for _, objects in support for object_id in objects}
    authors = _registered_evidence_authors(
        cursor, tenant_id, [str(item) for item in expected_evidence]
    )
    authorized.update((authors & inherited) - {target_object_id})
    if not people <= authorized:
        raise ObjectLocalStateConflict("synthesized State Person identity authorization changed")


def _visible_evidence_ids(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_ids: tuple[EvidenceId, ...],
    snapshot: RetrievalSnapshot | None = None,
) -> set[str]:
    tenant = str(tenant_id)
    ids = list(evidence_ids)
    groups = sorted(principal.compartments)
    viewer = str(principal.principal_id)
    parameters: tuple[Any, ...]
    if snapshot is not None:
        visibility = (
            "evidence.document_evidence_visible_at("
            "item.tenant_id,item.evidence_id,%s,%s::text[],%s,%s) "
            "AND item.evidence_sequence<=%s"
        )
        parameters = (
            viewer,
            groups,
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            snapshot.evidence_cutoff_sequence,
        )
    elif len(ids) > 1:
        cursor.execute(
            """
            WITH readable AS MATERIALIZED (
                SELECT evidence_id FROM evidence.current_document_evidence_visible_ids(
                    %s,%s,%s,%s::text[]
                ) visible(evidence_id)
            )
            SELECT item.evidence_id FROM readable
            JOIN LATERAL (
                SELECT item.evidence_id FROM evidence.items item
                WHERE item.tenant_id=%s AND item.evidence_id=readable.evidence_id
                  AND item.access_compartments <@ %s::text[]
                LIMIT 1
            ) item ON true
            """,
            (tenant, ids, viewer, groups, tenant, groups),
        )
        return {row["evidence_id"] for row in cursor.fetchall()}
    else:
        visibility = "evidence.current_document_evidence_visible(item.tenant_id,item.evidence_id,%s,%s::text[])"
        parameters = (viewer, groups)
    cursor.execute(
        "SELECT item.evidence_id FROM evidence.items AS item "
        "WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s) "
        "AND item.access_compartments <@ %s::text[] AND " + visibility,
        (tenant, ids, groups, *parameters),
    )
    return {row["evidence_id"] for row in cursor.fetchall()}


def _visible_evidence_ids_now_and_at(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_ids: tuple[EvidenceId, ...],
    snapshot: RetrievalSnapshot,
) -> set[str]:
    if len(evidence_ids) > 1:
        tenant = str(tenant_id)
        groups = sorted(principal.compartments)
        viewer = str(principal.principal_id)
        # Intersect both authority epochs in the same MVCC statement. Current
        # originals are also visible at an identical document epoch.
        cursor.execute(
            """
            WITH epoch AS MATERIALIZED (
                SELECT COALESCE((
                    SELECT last_catalog_version FROM evidence.document_catalog_versions
                    WHERE tenant_id=%s
                ),0)=%s AND COALESCE((
                    SELECT last_entitlement_version FROM evidence.document_entitlement_versions
                    WHERE tenant_id=%s
                ),0)=%s AS same_document_epoch
            ), readable AS MATERIALIZED (
                SELECT evidence_id FROM evidence.current_document_evidence_visible_ids(
                    %s,%s,%s,%s::text[]
                ) visible(evidence_id)
            )
            SELECT item.evidence_id FROM readable
            JOIN LATERAL (
                SELECT evidence_id FROM evidence.items
                WHERE tenant_id=%s AND evidence_id=readable.evidence_id
                  AND access_compartments <@ %s::text[] AND evidence_sequence<=%s
                LIMIT 1
            ) item ON true
            CROSS JOIN epoch
            WHERE epoch.same_document_epoch OR evidence.document_evidence_visible_at(
                %s,item.evidence_id,%s,%s::text[],%s,%s
            )
            """,
            (
                tenant,
                snapshot.document_catalog_version,
                tenant,
                snapshot.document_entitlement_version,
                tenant,
                list(evidence_ids),
                viewer,
                groups,
                tenant,
                groups,
                snapshot.evidence_cutoff_sequence,
                tenant,
                viewer,
                groups,
                snapshot.document_catalog_version,
                snapshot.document_entitlement_version,
            ),
        )
        return {row["evidence_id"] for row in cursor.fetchall()}
    return _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids) & (
        _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids, snapshot)
    )


def _evidence_visible_at_snapshot(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    evidence_ids: tuple[EvidenceId, ...],
) -> bool:
    return _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids, snapshot) == set(
        evidence_ids
    )


def _current_evidence_visible(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_ids: tuple[EvidenceId, ...],
) -> bool:
    return _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids) == set(evidence_ids)


def _mark_pending_learning_support(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    rows: list[dict[str, Any]],
) -> None:
    """Project current operational review status, never change a State version or its basis.

    This warning describes outstanding work at read time, not an assertion about the
    historical snapshot. Only already authorized synthesized entries can receive it.
    """
    targets = [row["entry_id"] for row in rows if row.get("formation_mode") == "synthesized"]
    if not targets:
        return
    cursor.execute(
        """
        SELECT DISTINCT target_entry_id FROM semantic_runs.learning_pending_work
        WHERE tenant_id = %s AND access_scope_digest = %s
          AND work_kind = 'maintenance' AND target_entry_id = ANY(%s)
        """,
        (str(tenant_id), _access_scope_digest(principal), targets),
    )
    pending = {row["target_entry_id"] for row in cursor.fetchall()}
    for row in rows:
        if row["entry_id"] in pending:
            row["basis_quality_flags"] = sorted(
                set(row.get("basis_quality_flags") or ()) | {"learning_support_review_pending"}
            )


def _visible_entry_owner_ids(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    entry_version_ids: tuple[str, ...],
    *,
    required_handles: tuple[ObjectLocalStateEntryHandle, ...] | None = None,
    corrected_evidence_ids: tuple[EvidenceId, ...] = (),
) -> tuple[ObjectId, ...]:
    """Apply the active entry's same support closure without reading its content."""
    if not entry_version_ids:
        return ()
    rows = _active_entry_rows(cursor, tenant_id, entry_version_ids, include_content=False)
    if required_handles is not None:
        retained = {handle.token for handle in required_handles}
        corrected = set(corrected_evidence_ids)
        rows = [
            row
            for row in rows
            if row["entry_id"] in retained
            or row["formation_mode"] == "synthesized"
            or corrected.intersection(row["support_evidence_ids"])
        ]
        if not rows:
            return ()
    owners = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        tuple({ObjectId(row["object_id"]) for row in rows}),
        snapshot.object_cutoff_version,
        snapshot.evidence_cutoff_sequence,
    )
    rows = [row for row in rows if row["object_id"] in owners]
    support = tuple({EvidenceId(item) for row in rows for item in row["support_evidence_ids"]})
    visible = _visible_evidence_ids(cursor, tenant_id, principal, support, snapshot)
    return tuple(
        sorted(
            {
                ObjectId(row["object_id"])
                for row in rows
                if set(row["support_evidence_ids"]) <= visible
            },
            key=str,
        )
    )


def _routing_entry_signature(entry: ObjectLocalStateEntryRecord) -> tuple[Any, ...]:
    """Every routing/cost/authority field; source presentation is hydrated later."""
    return (
        entry.handle,
        entry.entry_id,
        entry.entry_version,
        entry.entry_version_id,
        entry.dimension,
        entry.statement,
        entry.lifecycle,
        entry.formation_mode,
        entry.support_mode,
        entry.full_support_evidence_ids,
        entry.full_support_grounded_object_ids,
        entry.contextual_object_ids,
        entry.capability,
        entry.basis_state_entry_version_ids,
        entry.learning_receipt_digest,
        entry.predecessor_version_id,
        entry.entry_version_digest,
        entry.created_at,
    )


def _visible_routing_entry_records(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    rows: list[dict[str, Any]],
) -> tuple[tuple[ObjectLocalStateEntryRecord, ...], dict[ObjectId, ObjectId]]:
    """Authorize compact candidates before ranking; never issue their partial DTOs.

    These immutable storage fields are only an internal adapter to the existing
    selector. Full selected hydration validates actual records and checks every
    selector input before a model-visible snapshot can be rendered.
    """
    identities = {ObjectId(row["object_id"]) for row in rows} | {
        ObjectId(oid) for row in rows for oid in row.get("contextual_object_ids") or ()
    }
    representatives = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        tuple(sorted(identities, key=str)),
        snapshot.object_cutoff_version,
        snapshot.evidence_cutoff_sequence,
    )
    owner_rows = [row for row in rows if row["object_id"] in representatives]
    visible = _visible_evidence_ids(
        cursor,
        tenant_id,
        principal,
        tuple({EvidenceId(e) for row in owner_rows for e in row["support_evidence_ids"]}),
        snapshot,
    )
    projected = tuple(
        ObjectLocalStateEntryRecord.model_construct(
            handle=ObjectLocalStateEntryHandle(token=row["entry_id"]),
            entry_id=row["entry_id"],
            entry_version=int(row["entry_version"]),
            entry_version_id=row["entry_version_id"],
            dimension=row["dimension"],
            lifecycle=ObjectLocalStateLifecycle(row.get("lifecycle") or "continuous"),
            support_mode=ObjectLocalStateRevisionSupportMode(row.get("support_mode") or "replace"),
            statement=row["statement"],
            basis_evidence_ids=tuple(EvidenceId(e) for e in row["basis_evidence_ids"]),
            grounded_object_ids=tuple(ObjectId(oid) for oid in row["grounded_object_ids"]),
            contextual_object_ids=tuple(
                ObjectId(oid)
                for oid in row.get("contextual_object_ids") or ()
                if oid in representatives
            ),
            support_evidence_ids=tuple(EvidenceId(e) for e in row["support_evidence_ids"]),
            support_grounded_object_ids=tuple(
                ObjectId(oid) for oid in row["support_grounded_object_ids"]
            ),
            capability=(
                None
                if row.get("capability") is None
                else CapabilityAssessment.model_validate(row["capability"])
            ),
            formation_mode=row["formation_mode"],
            basis_state_entry_version_ids=tuple(
                sorted(row.get("basis_state_entry_version_ids") or ())
            ),
            learning_receipt_digest=row.get("learning_receipt_digest"),
            predecessor_version_id=row["predecessor_version_id"],
            entry_version_digest=row["entry_version_digest"],
            created_at=row["created_at"],
        )
        for row in owner_rows
        if set(row["support_evidence_ids"]) <= visible
    )
    return projected, representatives


def _visible_entry_conflicts_at_snapshot(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    entry_version_ids: tuple[str, ...],
) -> tuple[ObjectLocalStateEntryConflict, ...]:
    if not entry_version_ids:
        return ()
    rows = _active_entry_rows(
        cursor, tenant_id, entry_version_ids, include_content=False, include_statement=True
    )
    owners = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        tuple(sorted({ObjectId(row["object_id"]) for row in rows}, key=str)),
        snapshot.object_cutoff_version,
        snapshot.evidence_cutoff_sequence,
    )
    rows = [row for row in rows if row["object_id"] in owners]
    visible = _visible_evidence_ids(
        cursor,
        tenant_id,
        principal,
        tuple({EvidenceId(e) for row in rows for e in row["support_evidence_ids"]}),
        snapshot,
    )
    return tuple(
        _entry_conflict(row["entry_version_id"], row["dimension"], row["statement"])
        for row in rows
        if set(row["support_evidence_ids"]) <= visible
    )


def _visible_entry_records_at_snapshot(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    snapshot: RetrievalSnapshot,
    entry_version_ids: tuple[str, ...],
) -> tuple[ObjectLocalStateEntryRecord, ...]:
    return _visible_entry_records_current(cursor, tenant_id, principal, entry_version_ids, snapshot)


def _visible_entry_records_current(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    entry_version_ids: tuple[str, ...],
    snapshot: RetrievalSnapshot | None = None,
) -> tuple[ObjectLocalStateEntryRecord, ...]:
    rows = _active_entry_rows(cursor, tenant_id, entry_version_ids)
    cutoff = None if snapshot is None else snapshot.object_cutoff_version
    identities = {ObjectId(row["object_id"]) for row in rows} | {
        ObjectId(item) for row in rows for item in row.get("contextual_object_ids") or ()
    }
    visible_identities = visible_identity_representatives(
        cursor,
        tenant_id,
        principal,
        tuple(sorted(identities, key=str)),
        cutoff,
        None if snapshot is None else snapshot.evidence_cutoff_sequence,
    )
    rows = [row for row in rows if row["object_id"] in visible_identities]
    for row in rows:
        row["contextual_object_ids"] = [
            item for item in row.get("contextual_object_ids") or () if item in visible_identities
        ]
    _mark_pending_learning_support(cursor, tenant_id, principal, rows)
    cursor.execute(
        "SELECT entry_version_id,evidence_id,created_at "
        "FROM semantic_runs.object_local_state_entry_support_edges "
        "WHERE tenant_id=%s AND entry_version_id=ANY(%s) ORDER BY created_at,evidence_id",
        (str(tenant_id), [row["entry_version_id"] for row in rows]),
    )
    edges = [
        edge
        for edge in cursor.fetchall()
        if snapshot is None or edge["created_at"] <= snapshot.frozen_at
    ]
    evidence_ids = {EvidenceId(item) for row in rows for item in row["support_evidence_ids"]}
    evidence_ids.update(EvidenceId(edge["evidence_id"]) for edge in edges)
    visible = _visible_evidence_ids(cursor, tenant_id, principal, tuple(evidence_ids), snapshot)
    corroboration: dict[str, list[EvidenceId]] = {}
    for edge in edges:
        if edge["evidence_id"] in visible:
            corroboration.setdefault(edge["entry_version_id"], []).append(
                EvidenceId(edge["evidence_id"])
            )
    return tuple(
        _entry_record(row).model_copy(
            update={
                "corroborating_evidence_ids": tuple(corroboration.get(row["entry_version_id"], ())),
            }
        )
        for row in rows
        if set(row["support_evidence_ids"]) <= visible
    )


def _active_entry_rows(
    cursor: Any,
    tenant_id: TenantId,
    entry_version_ids: tuple[str, ...],
    *,
    include_content: bool = True,
    include_statement: bool = False,
) -> list[dict[str, Any]]:
    if not entry_version_ids:
        return []
    columns = (
        _ENTRY_RECORD_COLUMNS
        if include_content
        else _ENTRY_SUPPORT_COLUMNS
        + (
            (
                ", statement, contextual_object_ids, entry_version, entry_version_digest, "
                "created_at, lifecycle, capability, learning_receipt_digest"
            )
            if include_statement
            else ""
        )
    )
    cursor.execute(
        f"""
        SELECT {columns}
        FROM semantic_runs.object_local_state_entry_versions
        WHERE tenant_id = %s
          AND entry_version_id = ANY(%s)
        ORDER BY entry_id
        """,
        (str(tenant_id), list(entry_version_ids)),
    )
    rows = cursor.fetchall()
    if len(rows) != len(entry_version_ids):
        raise ObjectLocalStateConflict("active State-entry membership is incomplete")
    if any(
        row["operation"] == "close"
        or (row["statement"] is None if include_content else not row["has_statement"])
        for row in rows
    ):
        raise ObjectLocalStateConflict("closed State-entry version was marked active")
    ancestors = _support_ancestors(cursor, tenant_id, rows)
    for row in rows:
        support_evidence, support_objects = _entry_support_closure(
            cursor, tenant_id, row, ancestors
        )
        row["support_evidence_ids"] = [str(item) for item in support_evidence]
        row["support_grounded_object_ids"] = [str(item) for item in support_objects]
    if not include_content:
        return cast(list[dict[str, Any]], rows)
    evidence_ids = sorted(
        {evidence_id for row in rows for evidence_id in row["support_evidence_ids"]}
    )
    cursor.execute(
        """
        SELECT evidence_id, source_created_at, source_updated_at, attributes
        FROM evidence.items
        WHERE tenant_id = %s AND evidence_id = ANY(%s)
        """,
        (str(tenant_id), evidence_ids),
    )
    evidence = {row["evidence_id"]: row for row in cursor.fetchall()}
    if set(evidence) != set(evidence_ids):
        raise ObjectLocalStateConflict("active State-entry Evidence metadata is incomplete")
    for row in rows:
        basis = [evidence[evidence_id] for evidence_id in row["support_evidence_ids"]]
        flags = tuple(sorted({flag for item in basis for flag in _quality_flags(item)}))
        effective_times = [
            effective_at
            for item in basis
            if "ambiguous_event_time" not in _quality_flags(item)
            and (effective_at := item["source_updated_at"] or item["source_created_at"]) is not None
        ]
        row["basis_quality_flags"] = flags
        row["effective_at"] = max(effective_times, default=None)
    return cast(list[dict[str, Any]], rows)


def _state_context_object_ids(
    targets: tuple[ObjectLocalStateTarget, ...],
) -> tuple[ObjectId, ...]:
    return tuple(
        sorted(
            {
                object_id
                for target in targets
                if target.current is not None
                for entry in target.current.active_entries
                for object_id in (*entry.grounded_object_ids, *entry.contextual_object_ids)
            }
            | {
                target.representative_object_id
                for target in targets
                if target.representative_object_id is not None
            },
            key=str,
        )
    )


def _state_context_objects(
    cursor: Any,
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    targets: tuple[ObjectLocalStateTarget, ...],
    principal: PrincipalContext,
    *,
    exclude_object_ids: tuple[ObjectId, ...] = (),
    extra_entries: tuple[ObjectLocalStateEntryRecord, ...] = (),
    extra_object_ids: tuple[ObjectId, ...] = (),
) -> tuple[ObjectLocalStateContextObject, ...]:
    """Load exact frozen identities already named by visible active State."""

    context_ids = (
        set(_state_context_object_ids(targets))
        | set(extra_object_ids)
        | {
            oid
            for entry in extra_entries
            for oid in (*entry.grounded_object_ids, *entry.contextual_object_ids)
        }
    )
    object_ids = tuple(oid for oid in sorted(context_ids, key=str) if oid not in exclude_object_ids)
    if not object_ids:
        return ()
    cursor.execute(
        """
        SELECT object.object_id, object.object_kind, object.canonical_name,
               COALESCE(aliases.aliases, ARRAY[]::text[]) AS aliases
        FROM objects.objects AS object
        LEFT JOIN LATERAL (
            SELECT array_agg(alias.alias ORDER BY alias.normalized_alias) AS aliases
            FROM objects.object_aliases AS alias
            WHERE alias.tenant_id = object.tenant_id
              AND alias.object_id = object.object_id
              AND alias.created_registry_version <= %s
        ) AS aliases ON TRUE
        WHERE object.tenant_id = %s
          AND object.object_id = ANY(%s)
          AND object.created_registry_version <= %s
        ORDER BY object.object_id
        """,
        (
            snapshot.object_cutoff_version,
            str(tenant_id),
            [str(item) for item in object_ids],
            snapshot.object_cutoff_version,
        ),
    )
    rows = visible_identity_rows(
        cursor, cursor.fetchall(), tenant_id, principal, snapshot.evidence_cutoff_sequence
    )
    if {ObjectId(row["object_id"]) for row in rows} != set(object_ids):
        raise ObjectLocalStateConflict(
            "visible State identity is outside the frozen Object snapshot"
        )
    return tuple(
        ObjectLocalStateContextObject(
            object_id=ObjectId(row["object_id"]),
            object_kind=ObjectKind(row["object_kind"]),
            canonical_name=row["canonical_name"],
            aliases=tuple(row["aliases"]),
        )
        for row in rows
    )


# Canonical entry content/support projection. Rebuildable search columns do not
# belong in ordinary authorized hydration or recursive ancestry reads.
_ENTRY_RECORD_FIELDS = (
    "tenant_id",
    "entry_id",
    "entry_version",
    "entry_version_id",
    "object_id",
    "access_scope_digest",
    "operation_ordinal",
    "operation",
    "dimension",
    "statement",
    "basis_evidence_ids",
    "grounded_object_ids",
    "predecessor_version_id",
    "close_disposition",
    "close_reason",
    "formation_effect_id",
    "entry_version_digest",
    "created_at",
    "support_mode",
    "formation_mode",
    "basis_state_entry_version_ids",
    "capability",
    "contextual_object_ids",
    "lifecycle",
    "learning_sequence",
    "learning_receipt_digest",
)
_ENTRY_RECORD_COLUMNS = ", ".join(_ENTRY_RECORD_FIELDS)


# Projection shared by graph discovery and its EXTEND predecessors. No statement,
# rendered State, capability, quality metadata or corroboration is fetched.
_ENTRY_SUPPORT_FIELDS = (
    "tenant_id",
    "entry_id",
    "entry_version_id",
    "object_id",
    "access_scope_digest",
    "operation",
    "dimension",
    "basis_state_entry_version_ids",
    "basis_evidence_ids",
    "grounded_object_ids",
    "predecessor_version_id",
    "support_mode",
    "formation_mode",
)
_ENTRY_SUPPORT_COLUMNS = ", ".join(
    (*_ENTRY_SUPPORT_FIELDS, "statement IS NOT NULL AS has_statement")
)


def _support_ancestors(
    cursor: Any,
    tenant_id: TenantId,
    rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    roots = [row["entry_version_id"] for row in rows if row.get("support_mode") == "extend"]
    if not roots:
        return {}
    columns = ", ".join(
        (
            *("entry." + field for field in _ENTRY_SUPPORT_FIELDS),
            "entry.statement IS NOT NULL AS has_statement",
        )
    )
    # Traverse identity refs, not the storage row shape. UNION must retain its
    # cycle/dedup semantics even when a rebuildable projection adds a non-hashable
    # column (such as tsvector) to entry storage. Hydrate the exact union once.
    cursor.execute(
        f"""WITH RECURSIVE lineage(tenant_id,entry_version_id,predecessor_version_id,support_mode)
           AS (
               SELECT tenant_id,entry_version_id,predecessor_version_id,support_mode
               FROM semantic_runs.object_local_state_entry_versions
               WHERE tenant_id=%s AND entry_version_id=ANY(%s)
               UNION
               SELECT predecessor.tenant_id,predecessor.entry_version_id,
                      predecessor.predecessor_version_id,predecessor.support_mode
               FROM semantic_runs.object_local_state_entry_versions predecessor
               JOIN lineage child ON predecessor.tenant_id=child.tenant_id
                    AND predecessor.entry_version_id=child.predecessor_version_id
               WHERE child.support_mode='extend'
           ) SELECT {columns} FROM lineage
           JOIN semantic_runs.object_local_state_entry_versions entry
             ON entry.tenant_id=lineage.tenant_id
            AND entry.entry_version_id=lineage.entry_version_id""",
        (str(tenant_id), roots),
    )
    return {item["entry_version_id"]: item for item in cursor.fetchall()}


def _entry_support_closure(
    cursor: Any,
    tenant_id: TenantId,
    row: dict[str, Any],
    ancestors: dict[str, dict[str, Any]] | None = None,
) -> tuple[tuple[EvidenceId, ...], tuple[ObjectId, ...]]:
    """Follow only explicit extend revisions to recover the bounded current support."""

    limit = state_evidence_capacity(row.get("basis_state_entry_version_ids", ()))
    evidence = {EvidenceId(item) for item in row["basis_evidence_ids"]}
    objects = {ObjectId(item) for item in row["grounded_object_ids"]}
    if ancestors is None:
        ancestors = _support_ancestors(cursor, tenant_id, [row])
    current = row
    visited = {str(row["entry_version_id"])}
    while (
        current.get("support_mode") or ObjectLocalStateRevisionSupportMode.REPLACE.value
    ) == ObjectLocalStateRevisionSupportMode.EXTEND.value:
        predecessor_id = current.get("predecessor_version_id")
        if predecessor_id is None or predecessor_id in visited:
            raise ObjectLocalStateConflict("extended State support lineage is invalid")
        predecessor = ancestors.get(predecessor_id)
        if (
            predecessor is None
            or predecessor["entry_id"] != row["entry_id"]
            or predecessor["object_id"] != row["object_id"]
            or predecessor["access_scope_digest"] != row["access_scope_digest"]
            or predecessor["operation"] == "close"
            or predecessor.get("dimension") != row.get("dimension")
        ):
            raise ObjectLocalStateConflict("extended State support changed its lineage")
        visited.add(predecessor_id)
        evidence.update(EvidenceId(item) for item in predecessor["basis_evidence_ids"])
        objects.update(ObjectId(item) for item in predecessor["grounded_object_ids"])
        if len(evidence) > limit:
            raise ObjectLocalStateConflict(
                f"fused State support exceeds the {limit}-Evidence limit"
            )
        current = predecessor
    return tuple(sorted(evidence, key=str)), tuple(sorted(objects, key=str))


def _entry_record(row: dict[str, Any]) -> ObjectLocalStateEntryRecord:
    return ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token=row["entry_id"]),
        entry_id=row["entry_id"],
        entry_version=int(row["entry_version"]),
        entry_version_id=row["entry_version_id"],
        dimension=row.get("dimension"),
        lifecycle=ObjectLocalStateLifecycle(
            row.get("lifecycle") or ObjectLocalStateLifecycle.CONTINUOUS
        ),
        support_mode=ObjectLocalStateRevisionSupportMode(
            row.get("support_mode") or ObjectLocalStateRevisionSupportMode.REPLACE
        ),
        statement=row["statement"],
        basis_evidence_ids=tuple(EvidenceId(item) for item in row["basis_evidence_ids"]),
        grounded_object_ids=tuple(ObjectId(item) for item in row["grounded_object_ids"]),
        contextual_object_ids=tuple(
            ObjectId(item) for item in row.get("contextual_object_ids") or ()
        ),
        support_evidence_ids=tuple(
            EvidenceId(item) for item in row.get("support_evidence_ids") or ()
        ),
        support_grounded_object_ids=tuple(
            ObjectId(item) for item in row.get("support_grounded_object_ids") or ()
        ),
        capability=row.get("capability"),
        formation_mode=row.get("formation_mode", "observed"),
        basis_state_entry_version_ids=tuple(sorted(row.get("basis_state_entry_version_ids") or ())),
        learning_receipt_digest=row.get("learning_receipt_digest"),
        predecessor_version_id=row["predecessor_version_id"],
        entry_version_digest=row["entry_version_digest"],
        created_at=row["created_at"],
        effective_at=row.get("effective_at"),
        basis_quality_flags=tuple(row.get("basis_quality_flags") or ()),
    )


def _quality_flags(row: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        sorted(
            str(key).removeprefix("quality.")
            for key, value in row["attributes"]
            if str(key).startswith("quality.") and str(value).casefold() in {"1", "true", "yes"}
        )
    )


def _question_state_tsquery(question: str) -> str:
    terms = tuple(
        dict.fromkeys(
            term
            for term in re.findall(r"[a-z0-9]+(?:-[0-9]+)?", question.casefold())
            if len(term) >= 2 and term not in _QUESTION_STATE_STOP_WORDS
        )
    )
    return " | ".join(terms)


def _question_state_phrases(question: str) -> tuple[str, ...]:
    words = [
        item
        for item in re.findall(r"[\w@.:+%-]+", unicodedata.normalize("NFKC", question).casefold())
        if item
    ]
    return tuple(
        dict.fromkeys(
            " ".join(words[start:end])
            for start in range(len(words))
            for end in range(start + 1, min(len(words), start + 6) + 1)
        )
    )


def _access_scope_digest(principal: PrincipalContext) -> str:
    payload = json.dumps(
        [
            str(principal.tenant_id),
            str(principal.principal_id),
            principal.policy_version,
            sorted(principal.compartments),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def _effect_id(tenant_id: TenantId, run_id: RunId, ordinal: int) -> str:
    payload = f"{tenant_id}:{run_id}:{ordinal}".encode()
    return f"olse_{hashlib.sha256(payload).hexdigest()[:32]}"


def object_local_state_statement_digest(statement: str) -> str:
    return hashlib.sha256(" ".join(statement.casefold().split()).encode()).hexdigest()


def _entry_conflict(
    entry_version_id: str,
    dimension: str | None,
    statement: str,
) -> ObjectLocalStateEntryConflict:
    return ObjectLocalStateEntryConflict(
        entry_version_id=entry_version_id,
        dimension=(
            None if dimension is None else normalize_object_local_state_dimension(dimension)
        ),
        statement_digest=object_local_state_statement_digest(statement),
    )


def _state_record(
    row: dict[str, Any],
    *,
    active_entries: tuple[ObjectLocalStateEntryRecord, ...] = (),
    active_entry_conflicts: tuple[ObjectLocalStateEntryConflict, ...] | None = None,
) -> ObjectLocalStateRecord:
    formation_payload = row.get("formation_context")
    contract_version = cast(Literal[1, 2], int(row.get("state_contract_version", 1)))
    active_ids = (
        () if contract_version == 1 else tuple(sorted(row.get("active_entry_version_ids") or ()))
    )
    return ObjectLocalStateRecord(
        object_id=ObjectId(row["object_id"]),
        object_version=int(row["object_version"]),
        state_version=int(row["state_version"]),
        state_contract_version=contract_version,
        summary=(
            row["summary"]
            if contract_version == 1
            else render_object_local_state_entries(active_entries)
        ),
        supporting_evidence_ids=tuple(EvidenceId(item) for item in row["supporting_evidence_ids"]),
        active_entry_version_ids=active_ids,
        active_entry_set_digest=(None if contract_version == 1 else row["active_entry_set_digest"]),
        active_entries=active_entries,
        active_entry_conflicts=(
            tuple(
                _entry_conflict(entry.entry_version_id, entry.dimension, entry.statement)
                for entry in active_entries
            )
            if active_entry_conflicts is None
            else active_entry_conflicts
        ),
        formation_context=(
            None
            if formation_payload is None
            else ObjectLocalStateFormationContext.model_validate_json(json.dumps(formation_payload))
        ),
        formation_context_digest=row.get("formation_context_digest"),
        effect_digest=row["effect_digest"],
        created_at=row["created_at"],
    )


def _receipt(
    rows: list[dict[str, Any]],
    support_rows: list[dict[str, Any]] | None = None,
) -> ObjectLocalStateReceipt:
    return ObjectLocalStateReceipt(
        updates=tuple(
            ObjectLocalStateUpdateReceipt(
                object_id=ObjectId(row["object_id"]),
                state_version=int(row["state_version"]),
                effect_digest=row["effect_digest"],
            )
            for row in rows
        ),
        supports=tuple(
            ObjectLocalStateSupportReceipt(
                object_id=ObjectId(row["object_id"]),
                entry_version_id=row["entry_version_id"],
                evidence_id=EvidenceId(row["evidence_id"]),
                support_digest=row["support_digest"],
            )
            for row in support_rows or ()
        ),
    )
