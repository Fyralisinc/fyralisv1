import unicodedata
from collections.abc import Sequence
from typing import Annotated, cast

from pydantic import Field, model_validator

from fyralis.evidence import Evidence, EvidenceReader
from fyralis.foundation import (
    AdmissionAccess,
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.memory import (
    MemoryEdit,
    MemoryEditBatch,
    MemoryRunContext,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import ObjectAccessDenied, ObjectGrounder, ObjectKind, ResolutionKind
from fyralis.retrieval import ContextReference
from fyralis.semantic_loop.citations import citation_tokens, strip_citations
from fyralis.semantic_loop.errors import (
    CitationAdmissionError,
    EquivalentCurrentPropositionAdmissionError,
    GroundingAdmissionError,
    HandleAdmissionError,
    LifecycleAuthorityAdmissionError,
    ReferenceAdmissionError,
    TargetAdmissionError,
)
from fyralis.semantic_loop.investigations import (
    InvestigationOpenEffect,
    normalize_investigation_question,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEffect,
    ObjectLocalStateEntryMutation,
    ObjectLocalStateFormationContext,
    ObjectLocalStateReviewOperation,
    ObjectLocalStateRevisionSupportMode,
    ObjectLocalStateSnapshot,
    ObjectLocalStateSupportMutation,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
    make_object_local_state_support_mutation,
    normalize_object_local_state_dimension,
    object_local_state_entry_id,
    object_local_state_entry_version_id,
    object_local_state_scope_allows,
    object_local_state_statement_digest,
)
from fyralis.semantic_loop.tools import (
    InvestigateCall,
    MemoryToolCall,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    StateEntryEpistemicForm,
    UpdateObjectStateCall,
)

MAX_MEANING_BYTES = 16_384


class IssuedEvidence(Contract):
    handle: RunHandle
    evidence_id: EvidenceId
    bound_object_ids: tuple[ObjectId, ...] = ()
    author_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    identity_support_evidence_ids: tuple[EvidenceId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    uncertain_references: tuple[ContextReference, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def evidence_handle(self) -> "IssuedEvidence":
        _is(self.handle, HandleKind.EVIDENCE, "Evidence")
        if len(self.bound_object_ids) != len(set(self.bound_object_ids)):
            raise ValueError("issued Evidence bound Object IDs must be unique")
        if len(self.identity_support_evidence_ids) != len(set(self.identity_support_evidence_ids)):
            raise ValueError("issued identity support Evidence must be unique")
        return self

    @property
    def full_support_evidence_ids(self) -> tuple[EvidenceId, ...]:
        """The source and the exact proofs behind its issued identity interpretation."""
        return tuple(dict.fromkeys((self.evidence_id, *self.identity_support_evidence_ids)))


class IssuedObject(Contract):
    handle: RunHandle
    object_id: ObjectId
    kind: ObjectKind
    canonical_name: str | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def object_handle(self) -> "IssuedObject":
        _is(self.handle, HandleKind.OBJECT, "Object")
        return self


class IssuedProposition(Contract):
    handle: RunHandle
    proposition_id: PropositionId
    proposition_version: Annotated[int, Field(ge=1)]
    meaning: Annotated[str, Field(min_length=1)]
    object_ids: tuple[ObjectId, ...]
    basis_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]
    is_current: bool

    @model_validator(mode="after")
    def proposition_handle(self) -> "IssuedProposition":
        _is(self.handle, HandleKind.PROPOSITION, "Proposition")
        if len(self.object_ids) != len(set(self.object_ids)):
            raise ValueError("issued Proposition Object IDs must be unique")
        if len(self.basis_evidence_ids) != len(set(self.basis_evidence_ids)):
            raise ValueError("issued Proposition basis Evidence IDs must be unique")
        return self


class AdmissionContext(Contract):
    tenant_id: TenantId
    semantic_run_id: RunId
    principal: PrincipalContext
    object_registry_version: Annotated[int, Field(ge=0)]
    current_binding_ids: tuple[Annotated[str, Field(min_length=1)], ...] = ()
    company_state_owner_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    evidence: tuple[IssuedEvidence, ...]
    objects: tuple[IssuedObject, ...]
    propositions: tuple[IssuedProposition, ...] = ()
    trigger_evidence_handles: tuple[RunHandle, ...] = ()
    mutable_proposition_handles: tuple[RunHandle, ...] = ()
    corroboration_proposition_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def normalize_singular_trigger(cls, value: object) -> object:
        if not isinstance(value, dict) or "trigger_evidence_handle" not in value:
            return value
        normalized = dict(value)
        singular = normalized.pop("trigger_evidence_handle")
        if singular is not None:
            if normalized.get("trigger_evidence_handles"):
                raise ValueError("use singular or plural trigger Evidence handles, not both")
            normalized["trigger_evidence_handles"] = (singular,)
        return normalized

    @model_validator(mode="after")
    def validate_issuance(self) -> "AdmissionContext":
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("Admission Principal and tenant must match")
        if len(self.current_binding_ids) != len(set(self.current_binding_ids)):
            raise ValueError("current binding IDs must be unique")
        _unique_issuance(self.evidence, "Evidence")
        _unique_issuance(self.objects, "Object")
        _unique_issuance(self.propositions, "Proposition")
        evidence_handles = {item.handle for item in self.evidence}
        issued_object_ids = {item.object_id for item in self.objects}
        if self.company_state_owner_object_id is not None and not any(
            item.object_id == self.company_state_owner_object_id
            and item.kind == ObjectKind.ORGANIZATION
            for item in self.objects
        ):
            raise ValueError("company State owner must be an issued organization")
        for item in self.evidence:
            if not set(item.bound_object_ids) <= issued_object_ids:
                raise ValueError("Evidence-bound Object IDs must be issued to the run")
        if len(self.trigger_evidence_handles) != len(set(self.trigger_evidence_handles)):
            raise ValueError("trigger Evidence handles must be unique")
        if not set(self.trigger_evidence_handles) <= evidence_handles:
            raise ValueError("trigger Evidence handles must be issued")
        proposition_by_handle = {item.handle: item for item in self.propositions}
        if len(self.mutable_proposition_handles) != len(set(self.mutable_proposition_handles)):
            raise ValueError("mutable Proposition handles must be unique")
        for handle in self.mutable_proposition_handles:
            proposition = proposition_by_handle.get(handle)
            if proposition is None or not proposition.is_current:
                raise ValueError("mutable handles must identify issued current Propositions")
        if len(self.corroboration_proposition_handles) != len(
            set(self.corroboration_proposition_handles)
        ):
            raise ValueError("corroboration Proposition handles must be unique")
        for handle in self.corroboration_proposition_handles:
            proposition = proposition_by_handle.get(handle)
            if proposition is None or not proposition.is_current:
                raise ValueError("corroboration handles must identify issued current Propositions")
        if not set(self.mutable_proposition_handles) <= set(self.corroboration_proposition_handles):
            raise ValueError("lifecycle targets must also be eligible corroboration targets")
        return self

    @property
    def trigger_evidence_handle(self) -> RunHandle | None:
        return self.trigger_evidence_handles[0] if len(self.trigger_evidence_handles) == 1 else None


class BoundMemoryRequest(Contract):
    batch: MemoryEditBatch
    context: MemoryRunContext


class TrustedAdmission:
    """Bind provider-visible calls into trusted canonical Memory edits or reject all of them."""

    def __init__(self, evidence_reader: EvidenceReader, object_grounder: ObjectGrounder) -> None:
        self._evidence_reader = evidence_reader
        self._object_grounder = object_grounder

    def bind(
        self, calls: tuple[MemoryToolCall, ...], context: AdmissionContext
    ) -> BoundMemoryRequest:
        if not calls:
            raise ValueError("trusted admission requires a nonempty runtime buffer")
        evidence_by_handle = {item.handle.token: item.evidence_id for item in context.evidence}
        evidence_by_id = {item.evidence_id: item for item in context.evidence}
        object_by_id = {item.object_id: item for item in context.objects}
        proposition_by_handle = {item.handle.token: item for item in context.propositions}
        visible_evidence: dict[EvidenceId, Evidence] = {}

        def admitted_evidence(evidence_id: EvidenceId) -> Evidence:
            existing = visible_evidence.get(evidence_id)
            if existing is not None:
                return existing
            evidence = self._evidence_reader.get(
                context.tenant_id,
                evidence_id,
                context.principal,
            )
            if evidence is None:
                raise CitationAdmissionError(
                    "cited Evidence is absent, inaccessible, or belongs to another tenant"
                )
            visible_evidence[evidence_id] = evidence
            return evidence

        def evidence_ids_from_statement(value: str) -> tuple[EvidenceId, ...]:
            result: list[EvidenceId] = []
            for token in citation_tokens(value):
                try:
                    evidence_id = evidence_by_handle[token]
                except KeyError as error:
                    raise CitationAdmissionError(
                        f"Evidence handle {token!r} was not issued to this run"
                    ) from error
                admitted_evidence(evidence_id)
                result.append(evidence_id)
            if not result:
                raise CitationAdmissionError("memory language requires issued Evidence citations")
            return tuple(result)

        mutable_handles = set(context.mutable_proposition_handles)
        corroboration_handles = set(context.corroboration_proposition_handles)

        def issued_current_target(handle: RunHandle) -> IssuedProposition:
            try:
                issued = proposition_by_handle[handle.token]
            except KeyError as error:
                raise HandleAdmissionError(
                    f"Proposition handle {handle.token!r} was not issued to this run"
                ) from error
            if not issued.is_current:
                raise TargetAdmissionError(handle.token)
            return issued

        def lifecycle_target(handle: RunHandle) -> IssuedProposition:
            issued = issued_current_target(handle)
            if handle not in mutable_handles:
                raise LifecycleAuthorityAdmissionError(handle.token)
            return issued

        def corroboration_target(handle: RunHandle) -> IssuedProposition:
            issued = issued_current_target(handle)
            if handle not in corroboration_handles:
                raise TargetAdmissionError(handle.token)
            return issued

        candidate_handles = tuple(
            RunHandle(kind=HandleKind.OBJECT, token=str(item.object_id))
            for item in sorted(context.objects, key=lambda issued: str(issued.object_id))
        )

        def ground_language(
            meaning: str,
            evidence_ids: tuple[EvidenceId, ...],
        ) -> tuple[ObjectId, ...]:
            grounding = self._object_grounder.ground(
                context.tenant_id,
                meaning,
                candidate_handles,
                principal=context.principal,
            )
            if grounding.object_registry_version != context.object_registry_version:
                raise GroundingAdmissionError("object_registry_changed")
            if not grounding.is_complete:
                ambiguous = tuple(
                    item.mention.text
                    for item in grounding.resolutions
                    if item.kind == ResolutionKind.AMBIGUOUS
                )
                unresolved = tuple(
                    item.mention.text
                    for item in grounding.resolutions
                    if item.kind == ResolutionKind.UNRESOLVED
                )
                if ambiguous:
                    raise GroundingAdmissionError("ambiguous_object", ambiguous)
                raise ReferenceAdmissionError(unresolved)
            object_ids: set[ObjectId] = set()
            for resolution in grounding.resolutions:
                if resolution.kind != ResolutionKind.RESOLVED:
                    raise GroundingAdmissionError("object_grounding_incomplete")
                object_id = ObjectId(resolution.object_handles[0].token)
                if object_id not in object_by_id:
                    raise GroundingAdmissionError("object_outside_issued_context")
                object_ids.add(object_id)
            authorized = {
                object_id
                for evidence_id in evidence_ids
                for object_id in evidence_by_id[evidence_id].bound_object_ids
            }
            unauthorized_people = tuple(
                sorted(
                    object_by_id[object_id].handle.token
                    for object_id in object_ids
                    if object_by_id[object_id].kind == ObjectKind.PERSON
                    and object_id not in authorized
                )
            )
            if unauthorized_people:
                raise GroundingAdmissionError(
                    "person_identity_not_authorized",
                    unauthorized_people,
                )
            return tuple(sorted(object_ids, key=str))

        def bind_meaning(
            statement: str,
        ) -> tuple[str, tuple[ObjectId, ...], tuple[EvidenceId, ...]]:
            evidence_ids = evidence_ids_from_statement(statement)
            meaning = _clean_language(statement, "Proposition meaning")
            return (
                meaning,
                ground_language(meaning, evidence_ids),
                evidence_ids,
            )

        def reject_equivalent_current(
            meaning: str,
            object_ids: tuple[ObjectId, ...],
        ) -> None:
            normalized = _normalize_meaning(meaning)
            object_set = frozenset(object_ids)
            matches = tuple(
                sorted(
                    item.handle.token
                    for item in context.propositions
                    if item.is_current
                    and _normalize_meaning(item.meaning) == normalized
                    and frozenset(item.object_ids) == object_set
                )
            )
            if matches:
                raise EquivalentCurrentPropositionAdmissionError(matches)

        edits: list[MemoryEdit] = []
        for call in calls:
            if isinstance(call, RememberCall):
                meaning, object_ids, evidence_ids = bind_meaning(call.statement)
                reject_equivalent_current(meaning, object_ids)
                edits.append(
                    Remember(
                        meaning=meaning,
                        object_ids=object_ids,
                        basis_evidence_ids=evidence_ids,
                    )
                )
            elif isinstance(call, ReplaceCall):
                issued_target = lifecycle_target(call.target)
                meaning, object_ids, evidence_ids = bind_meaning(call.statement)
                edits.append(
                    Replace(
                        target=issued_target.proposition_id,
                        expected_target_version=issued_target.proposition_version,
                        meaning=meaning,
                        object_ids=object_ids,
                        basis_evidence_ids=evidence_ids,
                    )
                )
            elif isinstance(call, SameAsCall):
                issued_target = issued_current_target(call.target)
                cited_handles = call.evidence_handles
                if not cited_handles:
                    if len(context.trigger_evidence_handles) != 1:
                        raise HandleAdmissionError(
                            "same_as requires explicit trigger Evidence in a plural-trigger run"
                        )
                    cited_handles = context.trigger_evidence_handles
                if not set(cited_handles) <= set(context.trigger_evidence_handles):
                    raise HandleAdmissionError(
                        "same_as may cite only issued trigger Evidence handles"
                    )
                trigger_evidence_ids = tuple(
                    evidence_by_handle[handle.token] for handle in cited_handles
                )
                trigger_evidence = tuple(
                    admitted_evidence(evidence_id) for evidence_id in trigger_evidence_ids
                )
                basis_evidence = tuple(
                    admitted_evidence(evidence_id)
                    for evidence_id in issued_target.basis_evidence_ids
                )
                basis_lineages = {
                    (item.candidate.source_instance_id, item.candidate.source_item_key)
                    for item in basis_evidence
                }
                source_lineage_matches = tuple(
                    (
                        item.candidate.source_instance_id,
                        item.candidate.source_item_key,
                    )
                    in basis_lineages
                    for item in trigger_evidence
                )
                if any(source_lineage_matches) and not all(source_lineage_matches):
                    raise CitationAdmissionError(
                        "same_as cannot mix replacement-lineage and independent Evidence"
                    )
                if all(source_lineage_matches):
                    lifecycle_target(call.target)
                    edits.append(
                        Replace(
                            target=issued_target.proposition_id,
                            expected_target_version=issued_target.proposition_version,
                            meaning=issued_target.meaning,
                            object_ids=issued_target.object_ids,
                            basis_evidence_ids=trigger_evidence_ids,
                        )
                    )
                else:
                    corroboration_target(call.target)
                    edits.append(
                        Support(
                            target=issued_target.proposition_id,
                            expected_target_version=issued_target.proposition_version,
                            corroborating_evidence_ids=trigger_evidence_ids,
                        )
                    )
            elif isinstance(call, RetireCall):
                issued_target = lifecycle_target(call.target)
                evidence_ids = evidence_ids_from_statement(call.reason)
                reason = _clean_language(call.reason, "retirement reason")
                ground_language(reason, evidence_ids)
                edits.append(
                    Retire(
                        target=issued_target.proposition_id,
                        expected_target_version=issued_target.proposition_version,
                        reason=reason,
                        reason_evidence_ids=evidence_ids,
                    )
                )
            else:
                raise TypeError(f"unsupported provider Memory call {type(call)!r}")

        return BoundMemoryRequest(
            batch=MemoryEditBatch(edits=tuple(edits)),
            context=MemoryRunContext(
                tenant_id=context.tenant_id,
                semantic_run_id=context.semantic_run_id,
                principal=context.principal,
                expected_object_registry_version=context.object_registry_version,
                expected_current_binding_ids=context.current_binding_ids,
            ),
        )

    def _admit_state_language(
        self,
        context: AdmissionContext,
        candidate_handles: tuple[RunHandle, ...],
        language: str,
        basis_handles: tuple[RunHandle, ...],
        *,
        issued_evidence_by_handle: dict[RunHandle, IssuedEvidence],
        retained_bound_object_ids: tuple[ObjectId, ...] = (),
    ) -> tuple[str, tuple[IssuedEvidence, ...], set[ObjectId]]:
        """Bind citations; lexical matches can add only source-bound links, never veto prose.

        A word in a State answer can be a literal, a common noun, or an Object
        name. The selected owner and issued Evidence are explicit. A mention is
        only a link hint when exactly one matching Object is already bound to
        the cited source; ambiguity or an unrelated name has no effect.
        """
        cleaned = _clean_language(language, "Object-local State entry")
        try:
            basis = tuple(issued_evidence_by_handle[handle] for handle in basis_handles)
        except KeyError as error:
            raise HandleAdmissionError(
                "State-entry basis Evidence handle was not issued to this run"
            ) from error
        source_bound = {object_id for item in basis for object_id in item.bound_object_ids}
        source_bound.update(retained_bound_object_ids)
        source_bound.update(
            item.author_object_id for item in basis if item.author_object_id is not None
        )
        if (
            self._object_grounder.object_registry_version(context.tenant_id)
            != context.object_registry_version
        ):
            raise GroundingAdmissionError("object_registry_changed")
        bound_handles = tuple(
            handle for handle in candidate_handles if ObjectId(handle.token) in source_bound
        )
        if not bound_handles:
            return cleaned, basis, set()
        try:
            grounding = self._object_grounder.ground(
                context.tenant_id,
                cleaned,
                bound_handles,
                principal=context.principal,
            )
        except ObjectAccessDenied as error:
            # Authority may be withdrawn after the model's read. Preserve the
            # denial as a native admission failure, with bounded repair/recovery.
            raise GroundingAdmissionError("object_state_basis_unavailable") from error
        if grounding.object_registry_version != context.object_registry_version:
            raise GroundingAdmissionError("object_registry_changed")
        linked: set[ObjectId] = set()
        for resolution in grounding.resolutions:
            candidates = {ObjectId(handle.token) for handle in resolution.object_handles}
            already_bound = candidates & source_bound
            if len(already_bound) == 1:
                linked.update(already_bound)
        return cleaned, basis, linked

    def bind_object_states(
        self,
        calls: tuple[UpdateObjectStateCall, ...],
        context: AdmissionContext,
        state_snapshot: ObjectLocalStateSnapshot,
        formation_context: ObjectLocalStateFormationContext,
    ) -> tuple[ObjectLocalStateEffect, ...]:
        """Bind Object-local State-entry deltas to their exact model-visible Evidence."""

        if not calls:
            return ()
        evidence_id_by_handle = {item.handle: item.evidence_id for item in context.evidence}
        visible_state_evidence: dict[EvidenceId, Evidence] = {}

        def state_evidence(evidence_id: EvidenceId) -> Evidence:
            existing = visible_state_evidence.get(evidence_id)
            if existing is not None:
                return existing
            item = self._evidence_reader.get(
                context.tenant_id,
                evidence_id,
                context.principal,
            )
            if item is None:
                raise GroundingAdmissionError("object_state_basis_unavailable")
            visible_state_evidence[evidence_id] = item
            return item

        if set(formation_context.model_evidence_ids) != {
            item.evidence_id for item in context.evidence
        }:
            raise ValueError("Object-state formation context must match issued model Evidence")
        if (
            tuple(evidence_id_by_handle[item] for item in context.trigger_evidence_handles)
            != formation_context.trigger_evidence_ids
        ):
            raise ValueError("Object-state formation triggers must match issued triggers")
        visible_history = tuple(
            (item.object_id, item.state_version, item.effect_digest)
            for window in state_snapshot.history_windows
            for item in window.versions
        )
        claimed_history = tuple(
            (item.object_id, item.state_version, item.effect_digest)
            for item in formation_context.historical_state_inputs
        )
        if claimed_history != visible_history:
            raise ValueError("Object-state formation history must match the frozen State snapshot")
        visible_synthesized = tuple(
            sorted(
                entry.entry_version_id
                for target in state_snapshot.targets
                if target.current is not None
                for entry in target.current.active_entries
                if entry.formation_mode == "synthesized"
            )
        )
        if formation_context.governing_synthesized_entry_version_ids != visible_synthesized:
            raise ValueError(
                "Object-state formation synthesized inputs must match the frozen State snapshot"
            )
        object_by_handle = {item.handle: item for item in context.objects}

        def contextual_ids(handles: tuple[RunHandle, ...]) -> tuple[ObjectId, ...]:
            try:
                return tuple(sorted((object_by_handle[h].object_id for h in handles), key=str))
            except KeyError as error:
                raise HandleAdmissionError(
                    "State contextual participant was not an issued visible Object"
                ) from error

        targets_by_id = {item.object_id: item for item in state_snapshot.targets}
        trigger_handles = set(context.trigger_evidence_handles)
        trigger_object_ids = {
            object_id
            for item in context.evidence
            if item.handle in trigger_handles
            for object_id in item.bound_object_ids
        }
        # Re-derive a grounded path from the frozen issued State, rather than trusting
        # candidate scope alone. An owner's self-reference cannot authorize its siblings.
        reached = set(trigger_object_ids)
        while True:
            following = {
                item.object_id
                for item in state_snapshot.targets
                if item.write_scope in {"direct", "affected_existing", "referenced_close_only"}
                and item.current is not None
                and any(
                    entry.formation_mode == "observed"
                    and (set(entry.full_support_grounded_object_ids) - {item.object_id}) & reached
                    for entry in item.current.active_entries
                )
            } - reached
            if not following:
                break
            reached.update(following)
        candidate_handles = tuple(
            RunHandle(kind=HandleKind.OBJECT, token=str(item.object_id))
            for item in sorted(context.objects, key=lambda issued: str(issued.object_id))
        )
        effects: list[ObjectLocalStateEffect] = []
        seen: set[ObjectId] = set()
        for call in calls:
            issued_target = object_by_handle.get(call.object)
            if issued_target is None:
                raise HandleAdmissionError(
                    f"Object handle {call.object.token!r} was not issued to this run"
                )
            target = targets_by_id.get(issued_target.object_id)
            if target is None:
                raise HandleAdmissionError(
                    f"Object handle {call.object.token!r} is not an Object-state target"
                )
            if target.object_id in seen:
                raise ValueError("one finalization may update one Object-local state only once")
            seen.add(target.object_id)

            if target.write_scope == "visible_support_only":
                raise GroundingAdmissionError("object_state_visible_target_support_only")

            for operation, values in (
                ("keep", call.keep),
                ("add", call.add),
                ("revise", call.revise),
                ("close", call.close),
            ):
                if values and not object_local_state_scope_allows(
                    target.write_scope,
                    cast(ObjectLocalStateReviewOperation, operation),
                ):
                    if target.write_scope == "referenced_close_only":
                        raise GroundingAdmissionError("object_state_referenced_target_close_only")
                    raise GroundingAdmissionError("object_state_affected_target_existing_only")

            current_entries = () if target.current is None else target.current.active_entries
            entry_by_token = {item.handle.token: item for item in current_entries}
            for review in call.keep:
                if review.reconsidered_evidence_handles:
                    issued = {item.handle: item for item in context.evidence}
                    if any(handle not in issued for handle in review.reconsidered_evidence_handles):
                        raise HandleAdmissionError("KEEP assessment Evidence was not issued")
                    for handle in review.reconsidered_evidence_handles:
                        state_evidence(issued[handle].evidence_id)
                entry = entry_by_token.get(review.entry.token)
                if entry is None:
                    raise HandleAdmissionError(
                        f"State-entry handle {review.entry.token!r} is not an issued active entry"
                    )
                if entry.formation_mode == "synthesized":
                    raise ValueError(
                        f"keep[{review.entry.token}]: "
                        "normal State cannot review a synthesized entry"
                    )
            active_ids = set(
                () if target.current is None else target.current.active_entry_version_ids
            )
            statement_digests = {
                item.entry_version_id: item.statement_digest
                for item in (
                    () if target.current is None else target.current.active_entry_conflicts
                )
            }
            statement_digests.update(
                (item.entry_version_id, object_local_state_statement_digest(item.statement))
                for item in current_entries
            )
            active_statements: dict[str, set[str]] = {}
            for version_id, statement_digest in statement_digests.items():
                active_statements.setdefault(statement_digest, set()).add(version_id)
            active_dimensions = {
                item.dimension: item.entry_version_id
                for item in (
                    () if target.current is None else target.current.active_entry_conflicts
                )
                if item.dimension is not None
            }
            active_dimensions.update(
                {
                    normalize_object_local_state_dimension(entry.dimension): entry.entry_version_id
                    for entry in current_entries
                    if entry.dimension is not None
                }
            )
            mutations: list[ObjectLocalStateEntryMutation] = []
            supporting_evidence_ids: list[EvidenceId] = []
            effect_grounded: set[ObjectId] = {target.object_id}
            evidence_by_handle = {item.handle: item for item in context.evidence}

            def admit_language(
                language: str,
                basis_handles: tuple[RunHandle, ...],
                *,
                issued_evidence_by_handle: dict[RunHandle, IssuedEvidence],
                retained_bound_object_ids: tuple[ObjectId, ...] = (),
            ) -> tuple[str, tuple[IssuedEvidence, ...], set[ObjectId]]:
                admitted = self._admit_state_language(
                    context,
                    candidate_handles,
                    language,
                    basis_handles,
                    issued_evidence_by_handle=issued_evidence_by_handle,
                    retained_bound_object_ids=retained_bound_object_ids,
                )
                for item in admitted[1]:
                    for evidence_id in item.full_support_evidence_ids:
                        state_evidence(evidence_id)
                return admitted

            admitted_additions = [
                admit_language(
                    addition.statement,
                    addition.basis_evidence_handles,
                    issued_evidence_by_handle=evidence_by_handle,
                )
                for addition in call.add
            ]
            operation_ordinal = 0
            for addition, admitted in zip(call.add, admitted_additions, strict=True):
                operation_ordinal += 1
                dimension = _clean_language(
                    addition.dimension,
                    "Object-local State dimension",
                )
                normalized_dimension = normalize_object_local_state_dimension(dimension)
                duplicate_dimension_id = active_dimensions.get(normalized_dimension)
                if duplicate_dimension_id is not None:
                    raise ValueError(
                        f"add[{operation_ordinal}].dimension {dimension!r}: "
                        "State dimension already has an active entry"
                    )
                if (
                    self._object_grounder.object_registry_version(context.tenant_id)
                    != context.object_registry_version
                ):
                    raise GroundingAdmissionError("object_registry_changed")
                statement, basis, entry_grounded = admitted
                statement = _admit_state_epistemic_form(addition.epistemic_form, statement)
                normalized = object_local_state_statement_digest(statement)
                if normalized in active_statements:
                    raise ValueError(
                        f"add[{operation_ordinal}].statement: State-entry statement already exists"
                    )
                entry_id = object_local_state_entry_id(
                    context.tenant_id,
                    context.semantic_run_id,
                    target.object_id,
                    operation_ordinal,
                )
                entry_version_id = object_local_state_entry_version_id(
                    context.tenant_id,
                    context.semantic_run_id,
                    target.object_id,
                    operation_ordinal,
                )
                mutation = make_object_local_state_entry_mutation(
                    operation_ordinal=operation_ordinal,
                    operation="add",
                    entry_id=entry_id,
                    entry_version=1,
                    entry_version_id=entry_version_id,
                    dimension=dimension,
                    lifecycle=addition.lifecycle,
                    statement=statement,
                    basis_evidence_ids=tuple(
                        dict.fromkeys(
                            evidence_id
                            for item in basis
                            for evidence_id in item.full_support_evidence_ids
                        )
                    ),
                    grounded_object_ids=tuple(sorted(entry_grounded, key=str)),
                    contextual_object_ids=contextual_ids(addition.contextual_objects),
                    predecessor_version_id=None,
                    close_disposition=None,
                    close_reason=None,
                )
                mutations.append(mutation)
                active_ids.add(entry_version_id)
                active_statements.setdefault(normalized, set()).add(entry_version_id)
                active_dimensions[normalized_dimension] = entry_version_id
                supporting_evidence_ids.extend(
                    evidence_id for item in basis for evidence_id in item.full_support_evidence_ids
                )
                effect_grounded.update(entry_grounded)

            for revision in call.revise:
                operation_ordinal += 1
                predecessor = entry_by_token.get(revision.entry.token)
                if predecessor is None:
                    raise HandleAdmissionError(
                        f"State-entry handle {revision.entry.token!r} is not an issued active entry"
                    )
                if predecessor.formation_mode == "synthesized":
                    raise ValueError(
                        f"revise[{revision.entry.token}]: "
                        "normal State cannot revise a synthesized entry"
                    )
                if predecessor.dimension is None:
                    raise ValueError(
                        f"revise[{revision.entry.token}]: "
                        "legacy dimensionless State entries must be closed before replacement"
                    )
                statement, basis, entry_grounded = admit_language(
                    revision.statement,
                    revision.basis_evidence_handles,
                    issued_evidence_by_handle=evidence_by_handle,
                    retained_bound_object_ids=(
                        predecessor.full_support_grounded_object_ids
                        if revision.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND
                        else ()
                    ),
                )
                statement = _admit_state_epistemic_form(revision.epistemic_form, statement)
                normalized = object_local_state_statement_digest(statement)
                prior_normalized = object_local_state_statement_digest(predecessor.statement)
                revised_contextual = set(contextual_ids(revision.contextual_objects))
                if revision.support_mode == ObjectLocalStateRevisionSupportMode.EXTEND:
                    revised_contextual.update(predecessor.contextual_object_ids)
                if (
                    normalized == prior_normalized
                    and revised_contextual == set(predecessor.contextual_object_ids)
                    and not (
                        revision.support_mode == ObjectLocalStateRevisionSupportMode.REPLACE
                        and _refreshes_source_revision_basis(
                            tuple(
                                state_evidence(eid) for eid in predecessor.full_support_evidence_ids
                            ),
                            tuple(
                                state_evidence(eid)
                                for item in basis
                                for eid in item.full_support_evidence_ids
                            ),
                            frozenset(
                                item.evidence_id for item in basis if item.handle in trigger_handles
                            ),
                        )
                    )
                ):
                    raise ValueError(
                        f"revise[{revision.entry.token}].statement: "
                        "State-entry revision changes neither statement nor participants"
                    )
                if active_statements.get(normalized, set()) - {predecessor.entry_version_id}:
                    raise ValueError(
                        f"revise[{revision.entry.token}].statement: "
                        "State-entry statement already exists"
                    )
                entry_version_id = object_local_state_entry_version_id(
                    context.tenant_id,
                    context.semantic_run_id,
                    target.object_id,
                    operation_ordinal,
                )
                mutation = make_object_local_state_entry_mutation(
                    operation_ordinal=operation_ordinal,
                    operation="revise",
                    entry_id=predecessor.entry_id,
                    entry_version=predecessor.entry_version + 1,
                    entry_version_id=entry_version_id,
                    dimension=predecessor.dimension,
                    lifecycle=predecessor.lifecycle,
                    support_mode=revision.support_mode,
                    statement=statement,
                    basis_evidence_ids=tuple(
                        dict.fromkeys(
                            evidence_id
                            for item in basis
                            for evidence_id in item.full_support_evidence_ids
                        )
                    ),
                    grounded_object_ids=tuple(sorted(entry_grounded, key=str)),
                    contextual_object_ids=tuple(sorted(revised_contextual, key=str)),
                    predecessor_version_id=predecessor.entry_version_id,
                    close_disposition=None,
                    close_reason=None,
                )
                mutations.append(mutation)
                active_ids.remove(predecessor.entry_version_id)
                active_ids.add(entry_version_id)
                active_statements[prior_normalized].discard(predecessor.entry_version_id)
                if not active_statements[prior_normalized]:
                    active_statements.pop(prior_normalized)
                active_statements.setdefault(normalized, set()).add(entry_version_id)
                supporting_evidence_ids.extend(
                    evidence_id for item in basis for evidence_id in item.full_support_evidence_ids
                )
                effect_grounded.update(entry_grounded)

            for closure in call.close:
                operation_ordinal += 1
                predecessor = entry_by_token.get(closure.entry.token)
                if predecessor is None:
                    raise HandleAdmissionError(
                        f"State-entry handle {closure.entry.token!r} is not an issued active entry"
                    )
                if predecessor.formation_mode == "synthesized":
                    raise ValueError(
                        f"close[{closure.entry.token}]: "
                        "normal State cannot close a synthesized entry"
                    )
                referenced_basis_ids = frozenset(
                    set(predecessor.full_support_grounded_object_ids)
                    & (
                        trigger_object_ids
                        if target.object_id in trigger_object_ids
                        else reached - {target.object_id}
                    )
                )
                if (
                    (
                        target.write_scope != "affected_existing"
                        and (target.write_scope == "referenced_close_only")
                    )
                    and not referenced_basis_ids
                    and not (
                        target.object_id == context.company_state_owner_object_id
                        and set(closure.basis_evidence_handles) & trigger_handles
                    )
                ):
                    raise GroundingAdmissionError("object_state_referenced_closure_not_authorized")
                reason, basis, reason_grounded = admit_language(
                    closure.reason,
                    closure.basis_evidence_handles,
                    issued_evidence_by_handle=evidence_by_handle,
                    retained_bound_object_ids=predecessor.full_support_grounded_object_ids,
                )
                closure_grounded = {
                    *(
                        set()
                        if target.write_scope
                        in {
                            "affected_existing",
                            "referenced_close_only",
                        }
                        else {target.object_id}
                    ),
                    *reason_grounded,
                    *referenced_basis_ids,
                }
                entry_version_id = object_local_state_entry_version_id(
                    context.tenant_id,
                    context.semantic_run_id,
                    target.object_id,
                    operation_ordinal,
                )
                mutation = make_object_local_state_entry_mutation(
                    operation_ordinal=operation_ordinal,
                    operation="close",
                    entry_id=predecessor.entry_id,
                    entry_version=predecessor.entry_version + 1,
                    entry_version_id=entry_version_id,
                    dimension=predecessor.dimension,
                    lifecycle=predecessor.lifecycle,
                    statement=None,
                    basis_evidence_ids=tuple(
                        dict.fromkeys(
                            evidence_id
                            for item in basis
                            for evidence_id in item.full_support_evidence_ids
                        )
                    ),
                    grounded_object_ids=tuple(sorted(closure_grounded, key=str)),
                    predecessor_version_id=predecessor.entry_version_id,
                    close_disposition=closure.disposition,
                    close_reason=reason,
                )
                mutations.append(mutation)
                active_ids.remove(predecessor.entry_version_id)
                prior_normalized = object_local_state_statement_digest(predecessor.statement)
                active_statements[prior_normalized].discard(predecessor.entry_version_id)
                if not active_statements[prior_normalized]:
                    active_statements.pop(prior_normalized)
                if predecessor.dimension is not None:
                    normalized_dimension = normalize_object_local_state_dimension(
                        predecessor.dimension
                    )
                    if active_dimensions.get(normalized_dimension) == predecessor.entry_version_id:
                        active_dimensions.pop(normalized_dimension)
                supporting_evidence_ids.extend(
                    evidence_id for item in basis for evidence_id in item.full_support_evidence_ids
                )
                effect_grounded.update(closure_grounded)

            if not mutations:
                continue
            effects.append(
                make_object_local_state_entry_effect(
                    effect_ordinal=len(effects) + 1,
                    object_id=target.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=(
                        0 if target.current is None else target.current.state_version
                    ),
                    expected_prior_effect_digest=(
                        None if target.current is None else target.current.effect_digest
                    ),
                    supporting_evidence_ids=tuple(dict.fromkeys(supporting_evidence_ids)),
                    grounded_object_ids=tuple(sorted(effect_grounded, key=str)),
                    entry_mutations=tuple(mutations),
                    active_entry_version_ids=tuple(active_ids),
                    access_scope_digest=state_snapshot.access_scope_digest,
                    formation_context=formation_context,
                )
            )
        return tuple(effects)

    def bind_object_state_supports(
        self,
        calls: tuple[UpdateObjectStateCall, ...],
        context: AdmissionContext,
        state_snapshot: ObjectLocalStateSnapshot,
    ) -> tuple[ObjectLocalStateSupportMutation, ...]:
        """Bind independent issued Evidence as optional support of exact active entries."""

        evidence_by_handle = {item.handle: item for item in context.evidence}
        object_by_handle = {item.handle: item for item in context.objects}
        targets_by_id = {item.object_id: item for item in state_snapshot.targets}
        result: list[ObjectLocalStateSupportMutation] = []
        for call in calls:
            if not call.support:
                continue
            issued_target = object_by_handle.get(call.object)
            if issued_target is None:
                raise HandleAdmissionError(
                    f"Object handle {call.object.token!r} was not issued to this run"
                )
            target = targets_by_id.get(issued_target.object_id)
            if target is None or target.current is None:
                raise HandleAdmissionError("State-entry support target has no active State")
            if not object_local_state_scope_allows(target.write_scope, "support"):
                raise GroundingAdmissionError("object_state_referenced_target_close_only")
            entry_by_token = {item.handle.token: item for item in target.current.active_entries}
            for item in call.support:
                entry = entry_by_token.get(item.entry.token)
                if entry is None:
                    raise HandleAdmissionError(
                        f"State-entry handle {item.entry.token!r} is not an issued active entry"
                    )
                if entry.formation_mode != "observed":
                    raise ValueError("normal Evidence cannot support a synthesized entry")
                evidence = evidence_by_handle.get(item.evidence_handle)
                if evidence is None:
                    raise HandleAdmissionError(
                        "State-entry support Evidence handle was not issued to this run"
                    )
                if evidence.evidence_id in {
                    *entry.full_support_evidence_ids,
                    *entry.corroborating_evidence_ids,
                }:
                    raise ValueError("State-entry support Evidence already belongs to the entry")
                candidate = self._evidence_reader.get(
                    context.tenant_id, evidence.evidence_id, context.principal
                )
                prior = tuple(
                    self._evidence_reader.get(context.tenant_id, evidence_id, context.principal)
                    for evidence_id in entry.full_support_evidence_ids
                )
                if candidate is None or any(value is None for value in prior):
                    raise GroundingAdmissionError("object_state_basis_unavailable")
                candidate_lineage = (
                    candidate.candidate.source_instance_id,
                    candidate.candidate.source_item_key,
                )
                if any(
                    prior_item is not None
                    and (
                        prior_item.candidate.source_instance_id,
                        prior_item.candidate.source_item_key,
                    )
                    == candidate_lineage
                    for prior_item in prior
                ):
                    raise ValueError("State-entry support must be independently sourced")
                result.append(
                    make_object_local_state_support_mutation(
                        operation_ordinal=len(result) + 1,
                        company_state_owner_object_id=context.company_state_owner_object_id,
                        object_id=target.object_id,
                        expected_object_version=target.object_version,
                        entry_version_id=entry.entry_version_id,
                        evidence_id=evidence.evidence_id,
                        access_scope_digest=(
                            target.state_access_scope_digest or state_snapshot.access_scope_digest
                        ),
                    )
                )
        return tuple(result)

    def bind_investigations(
        self,
        calls: tuple[InvestigateCall, ...],
        context: AdmissionContext,
    ) -> tuple[InvestigationOpenEffect, ...]:
        """Bind noncanonical questions without granting them canonical Memory authority."""

        if not calls:
            return ()
        evidence_by_handle = {item.handle: item for item in context.evidence}
        object_by_handle = {item.handle: item for item in context.objects}
        effects: list[InvestigationOpenEffect] = []
        identities: set[tuple[str, tuple[str, ...], tuple[ObjectId, ...], str]] = set()
        for ordinal, call in enumerate(calls, start=1):
            missing_focus = tuple(
                handle.token for handle in call.focus_objects if handle not in object_by_handle
            )
            if missing_focus:
                raise GroundingAdmissionError(
                    "investigation_focus_not_issued",
                    missing_focus,
                )
            seed_handles = set(call.seed_evidence_handles)
            if not seed_handles <= set(evidence_by_handle):
                raise HandleAdmissionError(
                    "investigation seed Evidence handle was not issued to this run"
                )
            seed_ids = tuple(
                evidence_by_handle[handle].evidence_id for handle in call.seed_evidence_handles
            )
            visible_evidence = []
            for evidence_id in seed_ids:
                evidence = self._evidence_reader.get(
                    context.tenant_id,
                    evidence_id,
                    context.principal,
                )
                if evidence is None:
                    raise CitationAdmissionError(
                        "investigation seed Evidence is absent or inaccessible"
                    )
                visible_evidence.append(evidence)

            def clean_investigation_field(value: str, label: str) -> str:
                clean = " ".join(unicodedata.normalize("NFKC", value).split())
                if "⟦" in clean or "⟧" in clean:
                    raise CitationAdmissionError(
                        f"investigation {label} cannot contain reserved citation markers"
                    )
                return clean

            if (
                self._object_grounder.object_registry_version(context.tenant_id)
                != context.object_registry_version
            ):
                raise GroundingAdmissionError("object_registry_changed")

            question = clean_investigation_field(call.question, "question")
            materiality = clean_investigation_field(call.materiality, "materiality")
            resolution_need = clean_investigation_field(
                call.resolution_need,
                "resolution need",
            )
            focus_ids = {object_by_handle[handle].object_id for handle in call.focus_objects}
            access = AdmissionAccess(
                labels=tuple(item.candidate.access for item in visible_evidence)
            ).derived_label()
            compartments = tuple(sorted(access.required_compartments))
            normalized = normalize_investigation_question(question)
            identity = (
                normalized,
                compartments,
                tuple(sorted(focus_ids, key=str)),
                resolution_need,
            )
            if identity in identities:
                raise ValueError("one finalization cannot open the same investigation twice")
            identities.add(identity)
            effects.append(
                InvestigationOpenEffect(
                    effect_ordinal=ordinal,
                    question=question,
                    normalized_question=normalized,
                    materiality=materiality,
                    resolution_need=resolution_need,
                    focus_object_ids=tuple(sorted(focus_ids, key=str)),
                    seed_evidence_ids=seed_ids,
                    access_compartments=compartments,
                    reviewed_investigation_ids=call.reviewed_investigation_ids,
                    novelty_reason=call.novelty_reason,
                    reuse_investigation_id=call.reuse_investigation_id,
                )
            )
        return tuple(effects)


def _clean_language(value: str, field: str) -> str:
    clean = strip_citations(value)
    if not clean.strip():
        raise CitationAdmissionError(f"{field} cannot consist only of citations")
    if "⟦" in clean or "⟧" in clean:
        raise CitationAdmissionError(f"{field} contains an untrusted reserved citation marker")
    if len(clean.encode("utf-8")) > MAX_MEANING_BYTES:
        raise CitationAdmissionError(f"{field} exceeds the configured byte budget")
    return clean


def _normalize_meaning(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _is(handle: RunHandle, expected: HandleKind, label: str) -> None:
    if handle.kind != expected:
        raise ValueError(f"{label} issuance requires a {expected.value} handle")


IssuedBinding = IssuedEvidence | IssuedObject | IssuedProposition


def _unique_issuance(
    values: Sequence[IssuedBinding],
    label: str,
) -> None:
    handles = [str(item.handle) for item in values]
    canonical = [_canonical_id(item) for item in values]
    if len(handles) != len(set(handles)):
        raise ValueError(f"{label} handles must be unique")
    if len(canonical) != len(set(canonical)):
        raise ValueError(f"{label} canonical bindings must be unique")


def _canonical_id(item: IssuedBinding) -> str:
    if isinstance(item, IssuedEvidence):
        return str(item.evidence_id)
    if isinstance(item, IssuedObject):
        return str(item.object_id)
    return str(item.proposition_id)


def _refreshes_source_revision_basis(
    previous: tuple[Evidence, ...],
    proposed: tuple[Evidence, ...],
    triggers: frozenset[EvidenceId],
) -> bool:
    """A fresh same-item snapshot can replace obsolete support, not add corroboration.

    Both sides have already passed native visibility. Require the complete same
    set of source lineages, with every changed basis a strictly later trigger.
    Unchanged support, independent sources and EXTEND remain subject to the no-op
    guard. This preserves the entry identity without retaining a superseded basis.
    """

    def lineage(item: Evidence) -> tuple[str, str]:
        return str(item.candidate.source_instance_id), item.candidate.source_item_key

    old = {lineage(item): item for item in previous}
    new = {lineage(item): item for item in proposed}
    if len(old) != len(previous) or len(new) != len(proposed) or old.keys() != new.keys():
        return False
    changed = False
    for key, prior in old.items():
        current = new[key]
        if current.evidence_id == prior.evidence_id:
            continue
        before, after = prior.candidate, current.candidate
        if (
            current.evidence_id not in triggers
            or current.historical_no_semantic_route
            or current.evidence_sequence <= prior.evidence_sequence
            or before.revision_order is None
            or after.revision_order is None
            or after.revision_order <= before.revision_order
            or after.kind != before.kind
        ):
            return False
        changed = True
    return changed


def _admit_state_epistemic_form(form: StateEntryEpistemicForm, statement: str) -> str:
    """Store the model's chosen qualification without source-type guesswork."""
    if form == StateEntryEpistemicForm.GOVERNING_FACT:
        return statement
    prefix = (
        "Qualified synthesis: "
        if form == StateEntryEpistemicForm.QUALIFIED_SYNTHESIS
        else "Attributed report: "
    )
    return statement if statement.casefold().startswith(prefix.casefold()) else prefix + statement
